"""Read the source files, measure and check everything, and write the site data and the workbook."""

import json
import sys
from pathlib import Path

import fast_simplification
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blueline import clash, schedule, takeoff, workbook

DATA, SITE = ROOT / "data", ROOT / "site"
MODELS = {
    "Architecture": DATA / "duplex/Ifc2x3_Duplex_Architecture.ifc",
    "Mechanical": DATA / "duplex/Ifc2x3_Duplex_Mechanical.ifc",
    "Plumbing": DATA / "duplex/Ifc2x3_Duplex_Plumbing.ifc",
    "Electrical": DATA / "duplex/Ifc2s3_Duplex_Electrical.ifc",
}


def level(z):
    return "Foundation" if z < -0.1 else "Level 1" if z < 3.0 else "Level 2" if z < 5.95 else "Roof"


def light(e):
    """A lighter copy of the mesh for the browser. Measurements always use the original."""
    v, f = e.verts.astype(np.float32), e.faces.astype(np.int32)
    v, inverse = np.unique(v.round(4), axis=0, return_inverse=True)
    f = inverse.ravel()[f]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])].astype(np.int32)
    target = 60 if e.ifc_class in ("IfcFlowSegment", "IfcFlowFitting") else 700
    if e.model != "Architecture" and len(f) > target:
        v, f = fast_simplification.simplify(v, f, target_count=target)
    elif len(f) > 1500:
        v, f = fast_simplification.simplify(v, f, target_count=1500)
    return v, f


def main():
    elements = []
    for label, path in MODELS.items():
        found, skipped = takeoff.read_model(path, label)
        assert not skipped, skipped
        elements += found
    copies = takeoff.mark_duplicates(elements)
    bid = takeoff.rollup(elements)
    gaps = takeoff.check(elements)
    clashes = clash.find(elements)
    index = {(e.model, e.guid): i for i, e in enumerate(elements)}
    for c in clashes:
        c["level"] = level(c["at"][2])

    english = json.loads((DATA / "task_names.json").read_text(encoding="utf-8"))
    tasks, calendar, _ = schedule.read(DATA / "plan.xml")
    days, lookup, after = schedule.critical_path(tasks, calendar)
    checks = schedule.health(tasks, after, lookup)
    log, undated = schedule.as_built(DATA / "site-log.csv")
    for t in log:
        t["name"] = " ".join(t["name"].split())
        t["english"] = english[t["name"]]

    lo = np.min([e.verts.min(0) for e in elements], axis=0)
    hi = np.max([e.verts.max(0) for e in elements], axis=0)
    step = float((hi - lo).max()) / 65535
    points, corners, rows, vo, fo = [], [], [], 0, 0
    for e in elements:
        v, f = light(e)
        points.append(((v - lo) / step).round().astype(np.uint16))
        corners.append(f.astype(np.uint16))
        rows.append([list(MODELS).index(e.model), e.division, e.item, e.type, e.size, level(e.centre[2]),
                     round(e.quantity, 3), e.unit, int(bool(e.duplicate_of)), vo, len(v), fo, len(f)])
        vo, fo = vo + len(v), fo + len(f)
    SITE.mkdir(exist_ok=True)
    with open(SITE / "model.bin", "wb") as fh:
        fh.write(np.concatenate(points).tobytes())
        fh.write(np.concatenate(corners).tobytes())

    share = lambda key: float(np.mean([abs(g["gap"]) < 0.02 for g in gaps if g["measure"] == key]))
    out = {
        "models": list(MODELS), "origin": lo.round(5).tolist(), "step": step, "vertices": vo, "triangles": fo,
        "elements": rows,
        "bid": [{**g, "quantity": round(g["quantity"], 3), "naive": round(g["naive"], 3),
                 "types": {k: round(v, 3) for k, v in g["types"].items()}} for g in bid],
        "duplicates": len(copies),
        "agreement": {"area": share("area"), "length": share("length"), "compared": len(gaps),
                      "off": [g for g in gaps if g["measure"] == "area" and abs(g["gap"]) >= 0.02]},
        "clashes": [{"kind": c["kind"], "level": c["level"], "a": index[c["a_model"], c["a"]],
                     "b": index[c["b_model"], c["b"]], "overlap": c["overlap"], "at": c["at"]} for c in clashes],
        "clash_summary": clash.summary(clashes),
        "schedule": {
            "days": [d.isoformat() for d in days[: max(t.ef for t in tasks)]],
            "tasks": [{"id": t.uid, "name": t.name, "english": english[t.name], "days": round(t.days), "es": t.es,
                       "ef": t.ef, "slack": t.slack, "pinned": t.pinned, "typed": lookup.get(t.not_before) if t.not_before else None,
                       "links": [[p, k, round(lag)] for p, k, lag in t.links]} for t in tasks],
            "checks": checks,
            "matches": sum(days[min(t.es, len(days) - 1)] == t.start for t in tasks if t.days),
        },
        "progress": {"log": [{**t, "start": t["start"].isoformat(), "finish": t["finish"].isoformat()} for t in log],
                     "curve": [[d.isoformat(), round(s, 4)] for d, s in schedule.planned_curve(log)], "undated": undated},
    }
    (SITE / "data.json").write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    workbook.write(SITE / "bid-workbook.xlsx", bid, clashes, checks, log)
    print(json.dumps({"elements": len(elements), "duplicates": len(copies), "triangles": fo, "vertices": vo,
                      "clashes": out["clash_summary"], "tasks": len(tasks), "date matches": out["schedule"]["matches"],
                      "agreement": {k: v for k, v in out["agreement"].items() if k != "off"}}, indent=1))


if __name__ == "__main__":
    main()
