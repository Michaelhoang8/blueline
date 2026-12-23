"""Measure every element of an IFC building model and roll it up into bid items.

Quantities come from the element's own geometry (closed-mesh volume, thickness, length), not from
the numbers typed into the file. Where the authoring tool also exported an area, volume or length,
`check` compares the two so a reviewer can see where the model and its paperwork disagree.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as elem
import ifcopenshell.util.unit
import numpy as np
from shapely import Polygon, unary_union

# (division, item, unit) by IFC class and type name; first match wins.
RULES = [
    ("IfcFooting", "", "03 Concrete", "Strip footings", "m3"),
    ("IfcWall", "Foundation - Concrete", "03 Concrete", "Foundation walls", "m3"),
    ("IfcSlab", "Slab on Grade", "03 Concrete", "Slabs on grade", "m3"),
    ("IfcWall", "Party Wall - CMU", "04 Masonry", "Party wall, concrete block", "m2"),
    ("IfcWall", "Brick on Block", "04 Masonry", "Exterior wall, brick on block", "m2"),
    ("IfcBeam", "W-Wide Flange", "05 Metals", "Structural steel beams", "kg"),
    ("IfcRailing", "", "05 Metals", "Handrails and guards", "m"),
    ("IfcStairFlight", "", "06 Wood", "Stair flights", "ea"),
    ("IfcMember", "Stair", "06 Wood", "Stair stringers", "ea"),
    ("IfcFurnishingElement", "Cabinet", "06 Wood", "Cabinets and vanities", "ea"),
    ("IfcFurnishingElement", "Counter", "06 Wood", "Countertops", "ea"),
    ("IfcSlab", "Roof", "07 Roofing", "Live roof assembly", "m2"),
    ("IfcSlab", "Wood Joist", "06 Wood", "Floor framing with subfloor", "m2"),
    ("IfcDoor", "", "08 Openings", "Doors", "ea"),
    ("IfcWindow", "", "08 Openings", "Windows and skylights", "ea"),
    ("IfcWall", "Partition", "09 Finishes", "Stud partitions", "m2"),
    ("IfcWall", "Plumbing", "09 Finishes", "Plumbing walls", "m2"),
    ("IfcWall", "Furring", "09 Finishes", "Furring", "m2"),
    ("IfcCovering", "Gypsum", "09 Finishes", "Gypsum board ceilings", "m2"),
    ("IfcSlab", "Wood", "09 Finishes", "Wood finish floor", "m2"),
    ("IfcSlab", "Ceramic", "09 Finishes", "Ceramic tile floor", "m2"),
    ("IfcFurnishingElement", "", "12 Furnishings", "Loose furniture", "ea"),
    ("IfcFlowSegment", "Duct", "23 HVAC", "Round duct", "m"),
    ("IfcFlowSegment", "Mechanical Pipe", "23 HVAC", "Hydronic pipe", "m"),
    ("IfcFlowSegment", "Hot Water", "22 Plumbing", "Domestic hot water pipe", "m"),
    ("IfcFlowSegment", "Cold Water", "22 Plumbing", "Domestic cold water pipe", "m"),
    ("IfcFlowSegment", "", "22 Plumbing", "Waste and drain pipe", "m"),
    ("IfcFlowFitting", "", "MEP", "Pipe and duct fittings", "ea"),
    ("", "Radiator", "23 HVAC", "Radiators", "ea"),
    ("", "Boiler", "23 HVAC", "Boilers", "ea"),
    ("", "Pump", "23 HVAC", "Circulator pumps", "ea"),
    ("", "Fan", "23 HVAC", "Rooftop fans", "ea"),
    ("", "Valve", "22 Plumbing", "Ball valves", "ea"),
    ("", "Backflow", "22 Plumbing", "Backflow preventers", "ea"),
    ("", "Faucet", "22 Plumbing", "Faucets and trim", "ea"),
    ("IfcFlowController", "Smoke", "28 Safety", "Smoke detectors", "ea"),
    ("", "Fire Alarm", "28 Safety", "Fire alarm panel", "ea"),
    ("", "Refrigerator", "11 Equipment", "Appliances", "ea"),
    ("", "Range", "11 Equipment", "Appliances", "ea"),
    ("", "Microwave", "11 Equipment", "Appliances", "ea"),
    ("", "Receptacle", "26 Electrical", "Duplex receptacles", "ea"),
    ("", "Switches", "26 Electrical", "Light switches", "ea"),
    ("", "Light -", "26 Electrical", "Light fixtures", "ea"),
    ("", "Panelboard", "26 Electrical", "Panelboards", "ea"),
    ("", "Thermostat", "23 HVAC", "Thermostats", "ea"),
    ("", "Telephone", "27 Communications", "Telephone outlets and boards", "ea"),
    ("IfcFlowTerminal", "", "22 Plumbing", "Plumbing fixtures", "ea"),
]
# Containers whose parts are measured separately; counting both would double up.
CONTAINERS = ("IfcStair", "IfcRoof", "IfcOpeningElement")


@dataclass
class Element:
    model: str
    guid: str
    ifc_class: str
    type: str
    storey: str
    division: str
    item: str
    unit: str
    quantity: float
    measures: dict = field(default_factory=dict)
    stated: dict = field(default_factory=dict)
    centre: tuple = (0, 0, 0)
    size: str = ""
    duplicate_of: str = ""
    verts: np.ndarray = None
    faces: np.ndarray = None


def classify(ifc_class, name):
    if ifc_class in CONTAINERS:
        return None
    for cls, text, division, item, unit in RULES:
        if ifc_class.startswith(cls) and text.lower() in name.lower():
            if item == "Pipe and duct fittings":
                division = "22-23 MEP"
            return division, item, unit
    return None


def mesh_volume(v, f):
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    return abs(float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) / 6)


def is_solid(f):
    """True when the mesh is watertight and consistently oriented.

    Each directed edge must appear once and be matched by its reverse. Without that, the signed
    volume formula returns a number that depends on where the origin happens to be.
    """
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    forward = {tuple(e) for e in edges.tolist()}
    return len(forward) == len(edges) and all((b, a) in forward for a, b in forward)


def silhouette(points, f):
    """Net area of a mesh flattened onto a plane, with openings left out and overlaps counted once."""
    tri = points[f]
    ab, ac = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    keep = np.abs(ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]) > 1e-9
    return float(unary_union([Polygon(t) for t in tri[keep]]).area) if keep.any() else 0.0


def wall_face(v):
    """Coordinates along the wall's length and height."""
    xy = v[:, :2] - v[:, :2].mean(0)
    _, vec = np.linalg.eigh(np.cov(xy.T))
    return np.column_stack([xy @ vec[:, 1], v[:, 2]])


def extents(v):
    """Side lengths of the box aligned to the element's own principal axes, longest first."""
    p = v - v.mean(0)
    _, vec = np.linalg.eigh(np.cov(p.T))
    q = p @ vec
    return sorted((float(x) for x in q.max(0) - q.min(0)), reverse=True)


def thickness(e):
    """Total material layer thickness in metres, or None if the element has no layers."""
    scale = ifcopenshell.util.unit.calculate_unit_scale(e.file)
    mat = elem.get_material(e, should_skip_usage=True)
    if mat and mat.is_a("IfcMaterialLayerSet"):
        return sum(layer.LayerThickness for layer in mat.MaterialLayers) * scale
    return None


def stated_quantities(e):
    """Area, volume and length exported by the authoring tool, converted to metric."""
    out, scale = {}, ifcopenshell.util.unit.calculate_unit_scale(e.file)
    for name, props in elem.get_psets(e).items():
        if name.endswith("Dimensions") and "Type" not in name:
            for key, power in (("Area", 2), ("Volume", 3), ("Length", 1)):
                if isinstance(props.get(key), (int, float)) and props[key]:
                    out[key.lower()] = props[key] * scale**power
            if isinstance(props.get("Size"), str):
                ends = [x.replace("ø", "").strip() for x in props["Size"].split("-")]
                out["size"] = " to ".join(dict.fromkeys(x for x in ends if x))
    return out


def measure(e, v, f, unit, name):
    ext, thick, solid = extents(v), thickness(e), is_solid(f)
    m = {"length": ext[0]}
    if e.is_a("IfcFlowSegment") and ext[0] - ext[1] < ext[1] - ext[2]:
        m["length"] = ext[2]  # a stub shorter than its own diameter: the odd side out is the run
    if e.is_a("IfcCovering") or e.is_a("IfcSlab"):
        m["area"] = silhouette(v[:, :2], f)
    elif e.is_a("IfcWall"):
        m["area"] = silhouette(wall_face(v), f)
    m["volume"] = mesh_volume(v, f) if solid else m.get("area", 0) * (thick or 0)
    if thick:
        m["thickness"] = thick
    if unit == "kg":
        # W410X60: nominal depth in mm by nominal mass in kg per metre.
        mass = re.search(r"W\d+X([\d.]+)", name)
        m["kg"] = ext[0] * float(mass.group(1)) if mass else m["volume"] * 7850
    q = {"m3": m["volume"], "m2": m.get("area", 0), "m": m["length"], "ea": 1, "kg": m.get("kg", 0)}[unit]
    return q, m


def read_model(path, label):
    ifc = ifcopenshell.open(str(path))
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    wanted = [e for e in ifc.by_type("IfcElement") if e.Representation and e.is_a() not in CONTAINERS]
    out, skipped = [], []
    it = ifcopenshell.geom.iterator(settings, ifc, 2, include=wanted)
    if not it.initialize():
        return out, skipped
    while True:
        shape = it.get()
        e = ifc.by_id(shape.id)
        v = np.array(shape.geometry.verts).reshape(-1, 3)
        f = np.array(shape.geometry.faces).reshape(-1, 3)
        name = (e.Name or e.is_a()).rsplit(":", 1)[0]
        rule = classify(e.is_a(), e.Name or "")
        if rule is None:
            skipped.append((e.is_a(), name))
        else:
            q, m = measure(e, v, f, rule[2], e.Name or "")
            stated = stated_quantities(e)
            if e.is_a("IfcRailing") and stated.get("length"):
                # A railing turns corners, so a straight-line extent undercounts it.
                q = m["length"] = stated["length"]
            holder = elem.get_container(e)
            out.append(Element(
                model=label, guid=e.GlobalId, ifc_class=e.is_a(), type=tidy(name),
                storey=holder.Name if holder is not None else "Unplaced",
                division=rule[0], item=rule[1], unit=rule[2], quantity=q, measures=m, stated=stated,
                centre=tuple(((v.min(0) + v.max(0)) / 2).round(4)), size=stated.pop("size", ""),
                verts=v, faces=f))
        if not it.next():
            break
    return out, skipped


def tidy(name):
    parts = [p for p in name.split(":") if p]
    seen = [p for i, p in enumerate(parts) if p not in parts[:i]]
    if len(seen) > 1 and seen[0] in ("Basic Wall", "Floor", "Compound Ceiling", "Basic Roof", "Pipe Types"):
        seen = seen[1:]
    return ": ".join(p[2:] if p.startswith("M_") else p for p in seen[:2])


def mark_duplicates(elements, reach=0.05):
    """Flag the same object modelled again by another discipline (same type, same place)."""
    seen = defaultdict(list)
    for e in elements:
        for other in seen[e.type]:
            if other.model != e.model and np.linalg.norm(np.subtract(e.centre, other.centre)) < reach:
                e.duplicate_of = other.guid
                break
        else:
            seen[e.type].append(e)
    return [e for e in elements if e.duplicate_of]


def rollup(elements):
    groups = {}
    for e in elements:
        key = (e.division, e.item, e.unit)
        g = groups.setdefault(key, {"quantity": 0.0, "count": 0, "naive": 0.0, "types": defaultdict(float)})
        g["naive"] += e.quantity
        if not e.duplicate_of:
            g["quantity"] += e.quantity
            g["count"] += 1
            g["types"][e.type + (f" ({e.size})" if e.size else "")] += e.quantity
    return [{"division": d, "item": i, "unit": u, **g, "types": dict(sorted(g["types"].items()))}
            for (d, i, u), g in sorted(groups.items())]


def check(elements):
    """Compare measured geometry with the figures exported in the file."""
    rows = []
    for e in elements:
        for key in ("area", "volume", "length"):
            said, got = e.stated.get(key), e.measures.get(key)
            if said and got and not (key == "length" and e.unit != "m"):
                rows.append({"guid": e.guid, "type": e.type, "model": e.model, "measure": key,
                             "stated": said, "measured": got, "gap": got / said - 1})
    return rows
