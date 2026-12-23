"""Measurement, clash and schedule rules, plus checks against the real files when they are present."""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blueline import clash, schedule, takeoff, workbook

DATA = ROOT / "data"
CUBE_F = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
                   [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]])


def block(x, y, z, w, d, h):
    return np.array([[x, y, z], [x + w, y, z], [x + w, y + d, z], [x, y + d, z],
                     [x, y, z + h], [x + w, y, z + h], [x + w, y + d, z + h], [x, y + d, z + h]], float)


def part(model, cls, item, corners, guid="g", kind="t"):
    v = block(*corners)
    return takeoff.Element(model, guid, cls, kind, "L1", "d", item, "ea", 1, verts=v, faces=CUBE_F,
                           centre=tuple((v.min(0) + v.max(0)) / 2))


class Measuring(unittest.TestCase):
    def test_volume_does_not_depend_on_position(self):
        for offset in (0, 1000):
            self.assertAlmostEqual(takeoff.mesh_volume(block(offset, offset, 0, 2, 3, 4), CUBE_F), 24, places=6)

    def test_open_mesh_is_not_a_solid(self):
        self.assertTrue(takeoff.is_solid(CUBE_F))
        self.assertFalse(takeoff.is_solid(CUBE_F[:-1]))
        flipped = CUBE_F.copy()
        flipped[0] = flipped[0][::-1]
        self.assertFalse(takeoff.is_solid(flipped))

    def test_silhouette_counts_overlapping_faces_once(self):
        v = block(5, 5, 5, 2, 3, 4)
        self.assertAlmostEqual(takeoff.silhouette(v[:, :2], CUBE_F), 6)
        self.assertAlmostEqual(takeoff.silhouette(takeoff.wall_face(v), CUBE_F), 12)

    def test_rules_separate_similar_slabs(self):
        self.assertEqual(takeoff.classify("IfcSlab", "Basic Roof:Live Roof over Wood Joist Flat Roof")[0], "07 Roofing")
        self.assertEqual(takeoff.classify("IfcSlab", "Floor:Residential - Wood Joist with Subflooring")[1], "Floor framing with subfloor")
        self.assertIsNone(takeoff.classify("IfcOpeningElement", "Opening"))

    def test_duplicates_need_another_model_and_the_same_place(self):
        a = part("Mechanical", "IfcX", "Boilers", (0, 0, 0, 1, 1, 1))
        b = part("Plumbing", "IfcX", "Boilers", (0.01, 0, 0, 1, 1, 1))
        c = part("Mechanical", "IfcX", "Boilers", (5, 0, 0, 1, 1, 1))
        self.assertEqual(takeoff.mark_duplicates([a, b, c]), [b])
        line = takeoff.rollup([a, b, c])[0]
        self.assertEqual((line["quantity"], line["naive"]), (2, 3))


class Clashing(unittest.TestCase):
    def setUp(self):
        self.wall = part("Architecture", "IfcWall", "Foundation walls", (0, 0, 0, 0.3, 5, 3), "wall")

    def test_pipe_through_concrete_needs_a_sleeve(self):
        pipe = part("Plumbing", "IfcFlowSegment", "Pipe", (-1, 2, 1, 3, 0.05, 0.05), "pipe")
        found = clash.find([self.wall, pipe])
        self.assertEqual([c["kind"] for c in found], ["Needs a sleeve or core"])
        self.assertAlmostEqual(found[0]["at"][0], 0.15, places=2)

    def test_overlapping_boxes_that_never_touch_are_not_clashes(self):
        ell = part("Mechanical", "IfcFlowSegment", "Pipe", (0, 0, 0, 1, 1, 1), "ell")
        ell.verts = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
        ell.faces = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]])
        far = part("Plumbing", "IfcFlowSegment", "Pipe", (0.8, 0.8, 0.8, 0.1, 0.1, 0.1), "far")
        self.assertEqual(clash.find([ell, far]), [])

    def test_a_graze_is_ignored(self):
        pipe = part("Plumbing", "IfcFlowSegment", "Pipe", (0.295, 2, 1, 1, 0.05, 0.05), "pipe")
        self.assertEqual(clash.find([self.wall, pipe]), [])


class Scheduling(unittest.TestCase):
    def setUp(self):
        self.cal = schedule.Calendar({0, 1, 2, 3, 4}, {date(2015, 3, 4)})
        T = schedule.Task
        self.a = T(1, 1, "a", date(2015, 3, 2), date(2015, 3, 5), 3)
        self.b = T(2, 2, "b", date(2015, 3, 6), date(2015, 3, 9), 2, links=[(1, "FS", 0)])
        self.c = T(3, 3, "c", date(2015, 3, 3), date(2015, 3, 3), 1, links=[(1, "SS", 1)])

    def test_dates_skip_weekends_and_holidays(self):
        days, _, _ = schedule.critical_path([self.a, self.b, self.c], self.cal)
        self.assertEqual(days[self.b.es], date(2015, 3, 6))
        self.assertEqual(days[self.b.ef - 1], date(2015, 3, 9))
        self.assertEqual((self.a.slack, self.b.slack, self.c.slack), (0, 0, 3))

    def test_a_typed_date_can_hold_a_task(self):
        self.b.not_before = date(2015, 3, 11)
        schedule.critical_path([self.a, self.b, self.c], self.cal)
        self.assertTrue(self.b.pinned)
        self.assertEqual(self.a.slack, 3)

    def test_circular_logic_is_reported(self):
        self.a.links = [(2, "FS", 0)]
        with self.assertRaises(ValueError):
            schedule.critical_path([self.a, self.b], self.cal)


@unittest.skipUnless((DATA / "plan.xml").exists(), "run scripts/fetch_data.sh first")
class RealFiles(unittest.TestCase):
    def test_plan_reproduces_the_planners_dates(self):
        tasks, cal, _ = schedule.read(DATA / "plan.xml")
        days, lookup, after = schedule.critical_path(tasks, cal)
        self.assertEqual(len(tasks), 114)
        for t in tasks:
            self.assertEqual(lookup[t.finish] - lookup[t.start] + 1, round(t.days), t.name)
        self.assertEqual(sum(days[t.es] == t.start for t in tasks), 111)
        self.assertEqual(sum(not c["pass"] for c in schedule.health(tasks, after, lookup)), 3)

    def test_measurements_agree_with_the_file(self):
        found, skipped = takeoff.read_model(DATA / "duplex/Ifc2x3_Duplex_Architecture.ifc", "Architecture")
        self.assertEqual(skipped, [])
        gaps = [abs(g["gap"]) for g in takeoff.check(found) if g["measure"] == "area"]
        self.assertGreater(np.mean(np.array(gaps) < 0.02), 0.98)


class Exporting(unittest.TestCase):
    def test_workbook_totals_are_formulas(self):
        from openpyxl import load_workbook
        bid = [{"division": "03", "item": "Slab", "unit": "m3", "quantity": 2.0, "naive": 3.0, "types": {"x": 2.0}}]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bid.xlsx"
            workbook.write(path, bid, [], [], [])
            wb = load_workbook(path)
            self.assertEqual(wb["Bid items"]["H2"].value, "=F2*G2")
            self.assertEqual(wb["Bid summary"]["B9"].value, "=B7*(1+B8)")
            self.assertIsNone(wb["Bid items"]["G2"].value)


if __name__ == "__main__":
    unittest.main()
