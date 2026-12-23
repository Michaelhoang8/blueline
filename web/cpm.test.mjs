import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { forward, moved } from "./cpm.mjs";

const T = (id, days, es, links = [], typed = null) => ({ id, days, es, links, typed });
test("a slip travels along links until slack absorbs it", () => {
  const tasks = [T(1, 3, 0), T(2, 2, 3, [[1, "FS", 0]]), T(3, 1, 9, [[2, "FS", 0]], 9)];
  assert.deepEqual(moved(tasks, 1, 2), [{ id: 2, by: 2 }]);
  assert.deepEqual(moved(tasks, 1, 6).map((m) => m.id), [2, 3]);
});
test("the browser and Python agree on every start date", { skip: !existsSync("site/data.json") }, () => {
  const { tasks } = JSON.parse(readFileSync("site/data.json", "utf8")).schedule;
  const es = forward(tasks);
  for (const t of tasks) assert.equal(es.get(t.id), t.es, t.name);
});
