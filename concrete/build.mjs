// Measure both rules and pack the page into site/concrete: node concrete/build.mjs
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { DAY, THUMB, both, calls, fit, mixes, parse, thumb, unseen } from "./strength.js";

const here = (p) => new URL(p, import.meta.url),
  read = (p) => readFileSync(here(p), "utf8"),
  to = (x, n) => +x.toFixed(n),
  middle = (a) => {
    const s = [...a].sort((x, y) => x - y),
      h = s.length >> 1;
    return s.length % 2 ? s[h] : (s[h - 1] + s[h]) / 2;
  };
export const NEEDS = [20, 25, 30, 35, 40, 45, 50, 55, 60];

export function measure() {
  const tests = parse(read("tests.csv")),
    all = mixes(tests),
    days = {};
  for (const day of Object.keys(THUMB)) {
    const group = both(all, day),
      real = group.map((m) => m.breaks[DAY]),
      a = group.map((m) => thumb(m, day)),
      b = unseen(group, day),
      miss = (g) => to(middle(g.map((v, i) => Math.abs(v - real[i]))), 1);
    days[day] = {
      rule: fit(group, day).map((v) => to(v, 4)),
      miss: { thumb: miss(a), fitted: miss(b) },
      calls: NEEDS.map((need) => ({ need, thumb: calls(real, a, need), fitted: calls(real, b, need) })),
      mixes: group.map((m, i) => ({
        cement: m.cement,
        slag: m.slag,
        ash: m.ash,
        early: to(m.breaks[day], 1),
        real: to(real[i], 1),
        thumb: to(a[i], 1),
        fitted: to(b[i], 1),
      })),
    };
  }
  return { tests: tests.length, recipes: all.length, days };
}
export function page(results) {
  const font = (f) => readFileSync(here(`page/${f}.woff2`)).toString("base64");
  return read("page/source.html")
    .replace("@@DISPLAY@@", () => font("display"))
    .replace("@@TEXT@@", () => font("text"))
    .replace("@@DATA@@", () => JSON.stringify(results))
    .replace("@@CODE@@", () => read("page/page.js"));
}
if (process.argv[1]?.endsWith("build.mjs")) {
  const results = measure();
  mkdirSync(here("../site/concrete"), { recursive: true });
  writeFileSync(here("results.json"), JSON.stringify(results) + "\n");
  writeFileSync(here("../site/concrete/index.html"), page(results));
  for (const [d, r] of Object.entries(results.days)) console.log(d, r.mixes.length, r.miss, JSON.stringify(r.calls[1]));
}
