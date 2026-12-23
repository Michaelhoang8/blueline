// Forward pass in working days, with an optional slip on one task.
export function forward(tasks, slipId = null, slip = 0) {
  const by = new Map(tasks.map((t) => [t.id, t]));
  const es = new Map();
  const start = (t) => {
    if (es.has(t.id)) return es.get(t.id);
    let s = t.links.length ? 0 : t.es;
    for (const [p, kind, lag] of t.links) {
      const q = by.get(p), qs = start(q), qf = qs + q.days;
      s = Math.max(s, { FS: qf + lag, SS: qs + lag, FF: qf + lag - t.days, SF: qs + lag - t.days }[kind]);
    }
    if (t.links.length && t.typed != null) s = Math.max(s, t.typed);
    if (t.id === slipId) s += slip;
    es.set(t.id, s);
    return s;
  };
  tasks.forEach(start);
  return es;
}

export function moved(tasks, slipId, slip) {
  const before = forward(tasks), after = forward(tasks, slipId, slip);
  return tasks.filter((t) => t.id !== slipId && after.get(t.id) !== before.get(t.id))
    .map((t) => ({ id: t.id, by: after.get(t.id) - before.get(t.id) }));
}
