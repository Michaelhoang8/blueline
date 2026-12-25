// Guess a mix's 28-day strength from an early break. Strengths are in megapascals (MPa).
export const DAY = 28,
  // The usual rule of thumb: concrete reaches about this share of its 28-day strength by each day.
  THUMB = { 3: 0.4, 7: 0.65, 14: 0.9 };
const PARTS = ["cement", "slag", "ash", "water", "plasticizer", "stone", "sand"];

export function parse(csv) {
  const [head, ...rows] = csv.trim().split("\n"),
    names = head.split(",");
  return rows.map((r) => Object.fromEntries(r.split(",").map((v, i) => [names[i], +v])));
}
// One entry per recipe, with the average strength on each day it was tested. Exact repeats of a row count once.
export function mixes(tests) {
  const seen = new Set(),
    out = new Map();
  for (const t of tests) {
    const id = PARTS.map((p) => t[p]).join("/"),
      row = `${id}/${t.day}/${t.strength}`;
    if (seen.has(row)) continue;
    seen.add(row);
    if (!out.has(id)) {
      const binder = t.cement + t.slag + t.ash;
      out.set(id, {
        ...Object.fromEntries(PARTS.map((p) => [p, t[p]])),
        slagShare: t.slag / binder,
        ashShare: t.ash / binder,
        family: `${t.cement}/${t.slag}/${t.ash}`, // same powders, slightly different sand, stone or water
        breaks: {},
      });
    }
    const b = out.get(id).breaks;
    (b[t.day] ??= []).push(t.strength);
  }
  return [...out.values()].map((m) => ({ ...m, breaks: Object.fromEntries(Object.entries(m.breaks).map(([d, v]) => [d, v.reduce((a, b) => a + b, 0) / v.length])) }));
}
export const both = (all, day) => all.filter((m) => m.breaks[day] && m.breaks[DAY]);
export const thumb = (m, day) => m.breaks[day] / THUMB[day];

// Least squares by solving the normal equations.
export function solve(X, y) {
  const n = X[0].length,
    A = Array.from({ length: n }, (_, i) => [...Array.from({ length: n }, (_, j) => X.reduce((s, r) => s + r[i] * r[j], 0)), X.reduce((s, r, k) => s + r[i] * y[k], 0)]);
  for (let i = 0; i < n; i++) {
    let p = i;
    for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[p][i])) p = r;
    [A[i], A[p]] = [A[p], A[i]];
    for (let r = 0; r < n; r++) {
      if (r === i) continue;
      const f = A[r][i] / A[i][i];
      for (let c = i; c <= n; c++) A[r][c] -= f * A[i][c];
    }
  }
  return A.map((r, i) => r[n] / r[i]);
}
const row = (m, day) => [1, Math.log(m.breaks[day]), m.slagShare, m.ashShare];
export const fit = (group, day) => solve(group.map((m) => row(m, day)), group.map((m) => Math.log(m.breaks[DAY])));
export const guess = (m, day, b) => Math.exp(row(m, day).reduce((s, v, i) => s + v * b[i], 0));

// Judge the fitted rule fairly: guess each mix using only mixes made from other powder recipes.
export function unseen(group, day) {
  const by = new Map();
  for (const f of new Set(group.map((m) => m.family)))
    by.set(
      f,
      fit(
        group.filter((m) => m.family !== f),
        day,
      ),
    );
  return group.map((m) => guess(m, day, by.get(m.family)));
}
// For a required strength, how many good mixes would each guess reject, and how many bad ones would it let through?
export function calls(actual, guessed, need) {
  let rejected = 0,
    passed = 0;
  actual.forEach((a, i) => {
    if (a >= need && guessed[i] < need) rejected++;
    if (a < need && guessed[i] >= need) passed++;
  });
  return { rejected, passed, good: actual.filter((a) => a >= need).length };
}
