"""Recompute the concrete strength results with NumPy, without the JavaScript that made them."""

import csv
import json
import shutil
import subprocess
import unittest
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "concrete"
SAVED = json.loads((HERE / "results.json").read_text())
THUMB = {3: 0.4, 7: 0.65, 14: 0.9}


def recipes():
    rows = {tuple(float(v) for v in r) for r in list(csv.reader((HERE / "tests.csv").read_text().splitlines()))[1:]}
    out = defaultdict(lambda: defaultdict(list))
    for r in rows:
        out[r[:7]][int(r[7])].append(r[8])
    return {k: {d: np.mean(v) for d, v in b.items()} for k, b in out.items()}


class Concrete(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(SAVED["tests"], 1030)
        self.assertEqual(SAVED["recipes"], len(recipes()))

    def test_both_rules(self):
        everything = recipes()
        for day, share in THUMB.items():
            group = {k: b for k, b in everything.items() if day in b and 28 in b}
            early = np.array([b[day] for b in group.values()])
            real = np.array([b[28] for b in group.values()])
            powder = np.array([k[:3] for k in group])
            binder = powder.sum(1)
            X = np.c_[np.ones(len(early)), np.log(early), powder[:, 1] / binder, powder[:, 2] / binder]
            guess = np.zeros(len(early))
            for i in range(len(early)):
                other = (powder != powder[i]).any(1)  # never learn from the same powders
                b = np.linalg.lstsq(X[other], np.log(real[other]), rcond=None)[0]
                guess[i] = np.exp(X[i] @ b)
            saved = SAVED["days"][str(day)]
            self.assertEqual(len(saved["mixes"]), len(early))
            np.testing.assert_allclose(sorted(m["fitted"] for m in saved["mixes"]), np.sort(guess), atol=0.051)
            self.assertAlmostEqual(saved["miss"]["thumb"], np.median(abs(early / share - real)), delta=0.051)
            self.assertAlmostEqual(saved["miss"]["fitted"], np.median(abs(guess - real)), delta=0.051)
            for row in saved["calls"]:
                need = row["need"]
                for name, g in (("thumb", early / share), ("fitted", guess)):
                    self.assertEqual(row[name]["rejected"], int(((real >= need) & (g < need)).sum()), (day, need, name))
                    self.assertEqual(row[name]["passed"], int(((real < need) & (g >= need)).sum()), (day, need, name))

    @unittest.skipUnless(shutil.which("node"), "needs Node")
    def test_page_is_current(self):
        script = """
          import { readFileSync } from "node:fs";
          import { measure, page } from "./build.mjs";
          const r = measure();
          console.log(JSON.stringify([JSON.stringify(r) + "\\n" === readFileSync("results.json", "utf8"), page(r) === readFileSync("../site/concrete/index.html", "utf8")]));
        """
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=HERE, capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [True, True], "run node concrete/build.mjs")


if __name__ == "__main__":
    unittest.main()
