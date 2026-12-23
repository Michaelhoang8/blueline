"""Find where one trade's work passes through another's, and say what kind of problem it is."""

from collections import Counter

import numpy as np

STRUCTURE = ("IfcBeam", "IfcFooting", "IfcMember", "IfcStairFlight")
OPENINGS = ("IfcDoor", "IfcWindow")
BARRIER = ("IfcWall", "IfcWallStandardCase", "IfcSlab", "IfcCovering")
PIPES = ("IfcFlowSegment", "IfcFlowFitting")
SOLID = ("Foundation walls", "Slabs on grade", "Exterior wall, brick on block", "Live roof assembly")
ORDER = ("Hits structure", "Crosses an opening", "Trade against trade", "Through the party wall",
         "Needs a sleeve or core", "Routed in framing")


def kind(a, b):
    """Classify a services element `a` against `b`. None means it is not worth a reviewer's time."""
    if b.ifc_class in STRUCTURE:
        return "Hits structure"
    if b.ifc_class in OPENINGS:
        return "Crosses an opening"
    if b.ifc_class in BARRIER:
        if a.ifc_class not in PIPES:
            return None
        if "Party Wall" in b.type:
            return "Through the party wall"  # the fire separation between the two homes
        if b.item in SOLID:
            return "Needs a sleeve or core"
        return "Routed in framing"  # inside studs, joists and ceilings: routine
    if b.model != "Architecture" and a.model != b.model:
        return "Trade against trade"
    return None


def edges_through(tri_a, tri_b):
    """Points where the edges of one set of triangles pass through the paired triangles of another."""
    start = tri_a.reshape(-1, 3)
    ray = np.roll(tri_a, -1, axis=1).reshape(-1, 3) - start
    b = np.repeat(tri_b, 3, axis=0)
    e1, e2 = b[:, 1] - b[:, 0], b[:, 2] - b[:, 0]
    h = np.cross(ray, e2)
    det = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    s = start - b[:, 0]
    u = inv * np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = inv * np.einsum("ij,ij->i", ray, q)
    t = inv * np.einsum("ij,ij->i", e2, q)
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)
    return start[hit] + ray[hit] * t[hit, None]


def cut(a, b, lo, hi):
    """Surface crossing points of two elements inside the box where their bounds overlap."""
    ta, tb = a.verts[a.faces], b.verts[b.faces]
    ta = ta[((ta.max(1) >= lo) & (ta.min(1) <= hi)).all(1)]
    tb = tb[((tb.max(1) >= lo) & (tb.min(1) <= hi)).all(1)]
    if not len(ta) or not len(tb):
        return np.empty((0, 3))
    points = []
    for part in np.array_split(ta, len(ta) // 400 + 1):
        near = ((part.max(1)[:, None] >= tb.min(1)[None]) & (part.min(1)[:, None] <= tb.max(1)[None])).all(2)
        i, j = np.nonzero(near)
        if len(i):
            points += [edges_through(part[i], tb[j]), edges_through(tb[j], part[i])]
    return np.concatenate(points) if points else np.empty((0, 3))


def find(elements, tolerance=0.01):
    """Test every pair from different disciplines whose bounds overlap by more than `tolerance` metres.

    Working on our own meshes keeps each element tied to its model. The four files reuse some IDs, so a
    shared lookup by ID could report the wrong part.
    """
    parts = [e for e in elements if not e.duplicate_of]
    lo = np.array([e.verts.min(0) for e in parts])
    hi = np.array([e.verts.max(0) for e in parts])
    found = []
    for i, a in enumerate(parts):
        if a.model == "Architecture":
            continue
        overlap = np.minimum(hi[i], hi) - np.maximum(lo[i], lo)
        for j in np.nonzero((overlap > tolerance).all(1))[0]:
            b = parts[j]
            if b.model == a.model or (b.model != "Architecture" and j > i):
                continue
            label = kind(a, b)
            if not label:
                continue
            points = cut(a, b, np.maximum(lo[i], lo[j]), np.minimum(hi[i], hi[j]))
            if len(points):
                found.append({"kind": label, "a": a.guid, "b": b.guid, "a_model": a.model, "b_model": b.model,
                              "a_type": a.type, "b_type": b.type, "size": a.size, "storey": a.storey,
                              "overlap": round(float(overlap[j].min()), 4),
                              "at": [round(float(x), 3) for x in points.mean(0)]})
    return sorted(found, key=lambda x: (ORDER.index(x["kind"]), -x["overlap"]))


def summary(clashes):
    n = Counter(c["kind"] for c in clashes)
    return {k: n[k] for k in ORDER}
