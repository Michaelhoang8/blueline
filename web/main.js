import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { forward, moved } from "./cpm.mjs";

const $ = (s, el = document) => el.querySelector(s);
const make = (tag, props = {}, ...kids) => {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...kids.filter((k) => k != null));
  return el;
};
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const fmt = (n, unit) => n.toLocaleString("en", { maximumFractionDigits: unit === "ea" || unit === "kg" ? 0 : 1 });
const UNIT = { m2: "m²", m3: "m³", m: "m", ea: "", kg: "kg" };
const calm = matchMedia("(prefers-reduced-motion:reduce)").matches;

const [data, buffer] = await Promise.all([fetch("data.json").then((r) => r.json()), fetch("model.bin").then((r) => r.arrayBuffer())]);
const parts = data.elements.map(([model, division, item, type, size, level, qty, unit, copy, vo, vn, fo, fn], i) =>
  ({ i, model, division, item, type, size, level, qty, unit, copy, vo, vn, fo, fn }));
const packed = new Uint16Array(buffer, 0, data.vertices * 3);
const corners = new Uint16Array(buffer, data.vertices * 6, data.triangles * 3);

/* ---------- the model ---------- */
const canvas = $("#view");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 300);
camera.up.set(0, 0, 1);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = !calm;
controls.maxDistance = 90;
const COLORS = ["#eef5fd", "#ffc46b", "#79e2e4", "#ff9fc8"];
const LEVELS = { Foundation: -1, "Level 1": 0, "Level 2": 1, Roof: 2 };
const floors = Object.fromEntries(Object.keys(LEVELS).map((k) => [k, new THREE.Group()]));
scene.add(...Object.values(floors));

function geometry(p) {
  const pos = new Float32Array(p.vn * 3), o = data.origin, s = data.step;
  for (let k = 0; k < p.vn * 3; k++) pos[k] = packed[p.vo * 3 + k] * s + o[k % 3];
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setIndex(new THREE.BufferAttribute(corners.slice(p.fo * 3, (p.fo + p.fn) * 3), 1));
  return g;
}
const shells = [], trades = data.models.map(() => []);
for (const level of Object.keys(floors)) {
  data.models.forEach((_, m) => {
    const mine = parts.filter((p) => p.level === level && p.model === m && p.fn && !p.copy);
    if (!mine.length) return;
    const solids = mine.map(geometry), ranges = [];
    let at = 0;
    for (const [k, p] of mine.entries()) ranges.push([(at += p.fn), p.i]), (solids[k].userData = {});
    const solid = mergeGeometries(solids);
    const fill = new THREE.MeshBasicMaterial({ color: m ? COLORS[m] : "#2c66a6", transparent: true, opacity: m ? 0.5 : 0.13, depthWrite: false, side: THREE.DoubleSide });
    const mesh = new THREE.Mesh(solid, fill);
    mesh.userData.ranges = ranges;
    const edges = mergeGeometries(solids.map((g) => new THREE.EdgesGeometry(g, m ? 50 : 24)).filter((g) => g.attributes.position.count));
    const line = new THREE.LineSegments(edges, new THREE.LineBasicMaterial({ color: COLORS[m], transparent: true, opacity: m ? 0.55 : 0.8 }));
    floors[level].add(mesh, line);
    shells.push(mesh);
    trades[m].push(mesh, line);
    solids.forEach((g) => g.dispose());
  });
}
const glow = new THREE.Group();
scene.add(glow);
const box = new THREE.Box3().setFromObject(scene), middle = box.getCenter(new THREE.Vector3());
const HOME = [middle.clone().add(new THREE.Vector3(26, 21, 15)), middle.clone().add(new THREE.Vector3(0, 0, -0.6))];
camera.position.copy(HOME[0]);
controls.target.copy(HOME[1]);

let lift = 0, dirty = true, flight = null, circled = null, sheet = "model";
const shift = (level) => LEVELS[level] * lift * 3.4;
function explode(v) {
  lift = v;
  for (const [k, g] of Object.entries(floors)) g.position.z = shift(k);
  glow.children.forEach((c) => (c.position.z = shift(c.userData.level)));
  dirty = true;
}
function highlight(list, colors = ["#ffdc5e"], strength = [0.8]) {
  glow.children.forEach((c) => c.geometry.dispose());
  glow.clear();
  list.slice(0, 260).forEach((i, k) => {
    const p = parts[i];
    const mesh = new THREE.Mesh(geometry(p), new THREE.MeshBasicMaterial({ color: colors[k % colors.length], transparent: true, opacity: strength[k % strength.length], depthTest: false, side: THREE.DoubleSide }));
    mesh.userData.level = p.level;
    mesh.position.z = shift(p.level);
    mesh.renderOrder = 3;
    glow.add(mesh);
  });
  dirty = true;
}
function fly(position, target) {
  if (calm) return camera.position.copy(position), controls.target.copy(target), (dirty = true);
  flight = { t: 0, from: camera.position.clone(), to: position, a: controls.target.clone(), b: target };
}
const single = (p) => p.item.replace(/, .*/, "").replace(/s( and .*)?$/, "").toLowerCase();
function dim(on) {
  trades[0].forEach((o) => (o.material.opacity = o.isMesh ? (on ? 0.05 : 0.13) : on ? 0.3 : 0.8));
  trades.slice(1).flat().forEach((o) => (o.material.opacity = o.isMesh ? (on ? 0.16 : 0.5) : on ? 0.2 : 0.55));
  dirty = true;
}
function size() {
  const { clientWidth: w, clientHeight: h } = canvas.parentElement;
  if (!w || !h) return;
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.fov = w / h < 0.9 ? 46 : 32;
  camera.updateProjectionMatrix();
  dirty = true;
}
new ResizeObserver(size).observe(canvas.parentElement);
controls.addEventListener("change", () => (dirty = true));

/* ---------- the red pencil ---------- */
const pencil = $("#pencil");
function circle(at, level, note) {
  circled = at && { at: new THREE.Vector3(...at), level };
  pencil.innerHTML = at
    ? `<g><path pathLength="1" d="M-46 4C-50-32-14-50 14-46C46-42 58-12 48 14C38 42-2 52-28 40C-52 28-52-4-34-26C-24-38-8-46 6-48"/><text x="60" y="-22">${esc(note)}</text></g>` : "";
}
function place() {
  const g = pencil.firstChild;
  if (!g || !circled) return;
  const v = circled.at.clone();
  v.z += shift(circled.level);
  v.project(camera);
  const w = canvas.clientWidth, x = ((v.x + 1) / 2) * w, y = ((1 - v.y) / 2) * canvas.clientHeight;
  g.setAttribute("transform", `translate(${x} ${y})`);
  const t = $("text", g), right = x > w * 0.6;
  t.setAttribute("text-anchor", right ? "end" : "start");
  t.setAttribute("x", right ? -60 : 60);
}
function frame() {
  requestAnimationFrame(frame);
  if (flight) {
    flight.t = Math.min(1, flight.t + 0.03);
    const k = 1 - (1 - flight.t) ** 3;
    camera.position.lerpVectors(flight.from, flight.to, k);
    controls.target.lerpVectors(flight.a, flight.b, k);
    dirty = true;
    if (flight.t === 1) flight = null;
  }
  controls.update();
  if (dirty && !$("#stage").hidden) {
    renderer.render(scene, camera);
    place();
    dirty = false;
  }
}

/* ---------- picking ---------- */
const ray = new THREE.Raycaster();
let down = null;
canvas.addEventListener("pointerdown", (e) => (down = [e.clientX, e.clientY]));
canvas.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
  const r = canvas.getBoundingClientRect();
  ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), camera);
  const hit = ray.intersectObjects(shells.filter((s) => s.visible))[0];
  if (!hit) return;
  const id = hit.object.userData.ranges.find(([end]) => hit.faceIndex < end)[1];
  if (sheet !== "model") open("model");
  circle(null);
  highlight([id]);
  showPart(parts[id]);
});

/* ---------- sheets ---------- */
const panel = $("#panel"), wide = $("#wide");
const SHEETS = {
  model: ["A-1", "The model", "A two-storey duplex drawn by four trades"],
  takeoff: ["Q-1", "Quantities", "What to order, measured from the geometry"],
  clashes: ["C-1", "Clashes", "Where the trades run into each other"],
  plan: ["S-1", "Site schedule", "A real 187-day plan, tested"],
  progress: ["S-2", "Planned and built", "What drones saw against what was due"],
};
for (const [key, [no, name]] of Object.entries(SHEETS)) {
  const b = make("button", { type: "button" });
  b.innerHTML = `<span>${no}</span>${name}`;
  b.dataset.key = key;
  b.onclick = () => open(key);
  $("#sheets").append(make("li", {}, b));
}
function open(key) {
  sheet = key;
  document.body.dataset.sheet = key;
  document.querySelectorAll("#sheets button").forEach((b) => (b.dataset.key === key ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
  $("#sheet-note").textContent = SHEETS[key][2];
  const flat = key === "plan" || key === "progress";
  $("#stage").hidden = flat;
  wide.hidden = !flat;
  circle(null);
  highlight([]);
  dim(key === "clashes");
  panel.scrollTop = wide.scrollTop = 0;
  ({ model: showModel, takeoff: showTakeoff, clashes: showClashes, plan: showPlan, progress: showProgress })[key]();
  history.replaceState(null, "", "#" + key);
  if (!flat) size();
}
data.models.forEach((name, m) => {
  const box = make("input", { type: "checkbox", checked: true });
  box.style.setProperty("--c", COLORS[m]);
  box.onchange = () => { trades[m].forEach((o) => (o.visible = box.checked)); dirty = true; };
  $("#trades").append(make("label", {}, box, name));
});
$("#explode").oninput = (e) => explode(+e.target.value);
$("#home").onclick = () => { explode(0); $("#explode").value = 0; circle(null); highlight([]); fly(HOME[0].clone(), HOME[1].clone()); };

function showModel() {
  const n = parts.length, live = n - data.duplicates;
  panel.innerHTML = `<h2>${live.toLocaleString("en")} parts, measured one by one</h2>
  <p>Four trades drew this duplex separately. Blueline reads their files, measures every part from its actual shape and puts the results on one set of sheets.</p>
  <p><strong>Click any part</strong> to see what it is and how much of it there is. Lift the floors apart to look inside.</p>
  <h3>Can the numbers be trusted?</h3>
  <p>The files also carry figures typed out by the drawing software. Our own measurements land within 2% of them for <strong>${(data.agreement.area * 100).toFixed(1)}%</strong> of areas and <strong>${(data.agreement.length * 100).toFixed(0)}%</strong> of pipe and duct lengths.</p>
  <p class="note">One party wall is ${Math.round(data.agreement.off[0].gap * 100)}% bigger in the drawing than its label says. Ask the architect.</p>`;
}
function showPart(p) {
  const total = data.bid.find((b) => b.item === p.item);
  panel.innerHTML = `<h2>${esc(p.type)}</h2><dl class="part">
  <dt>Bid item</dt><dd>${esc(p.item)}</dd><dt>Division</dt><dd>${esc(p.division)}</dd><dt>Drawn by</dt><dd>${data.models[p.model]}</dd><dt>Level</dt><dd>${p.level}</dd>
  ${p.size ? `<dt>Size</dt><dd>${esc(p.size)}</dd>` : ""}<dt>This part</dt><dd>${p.unit === "ea" ? "1" : p.qty.toLocaleString("en", { maximumFractionDigits: 2 }) + " " + UNIT[p.unit]}</dd>
  <dt>In the building</dt><dd>${fmt(total.quantity, p.unit)} ${UNIT[p.unit]}${p.unit === "ea" ? "" : ` across ${total.count} parts`}</dd></dl>`;
  const b = make("button", { type: "button", textContent: `Show every part in “${p.item}”` });
  b.style.marginTop = "18px";
  b.onclick = () => highlight(parts.filter((q) => q.item === p.item && !q.copy).map((q) => q.i));
  panel.append(b);
}

let prices = {};
try { prices = JSON.parse(localStorage.getItem("blueline-prices") || "{}"); } catch {}
function showTakeoff() {
  const twice = data.bid.filter((b) => Math.abs(b.naive - b.quantity) > 0.01);
  panel.innerHTML = `<h2>Order quantities</h2>
  <p>Pick a line to find it in the building. ${data.duplicates} parts were drawn twice or three times by different trades. Counting them all would have you buy <strong>${twice.find((b) => b.item === "Boilers").naive} boilers for a job that needs 2</strong>, so repeats are struck out.</p>
  <table><thead><tr><th>Item</th><th class="n">Quantity</th><th class="n">Unit price</th></tr></thead><tbody></tbody></table>
  <p class="total"><span>Priced so far</span><output></output></p>
  <p>No prices are filled in, because real ones depend on where and when you buy. Yours stay in this browser.</p>
  <a class="file" href="bid-workbook.xlsx" download>Download the Excel bid workbook</a>`;
  const body = $("tbody", panel), out = $("output", panel);
  const sum = () => (out.textContent = "$" + data.bid.reduce((s, b) => s + b.quantity * (+prices[b.item] || 0), 0).toLocaleString("en", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  let division = "";
  for (const b of data.bid) {
    if (b.division !== division) {
      division = b.division;
      const row = make("tr", { className: "div" });
      row.innerHTML = `<td colspan="3">${esc(division)}</td>`;
      body.append(row);
    }
    const row = make("tr", { className: "pick" });
    const twiceHere = Math.abs(b.naive - b.quantity) > 0.01 ? `<span class="struck">${fmt(b.naive, b.unit)}</span>` : "";
    row.innerHTML = `<td><button type="button">${esc(b.item)}</button></td><td class="n">${twiceHere}${fmt(b.quantity, b.unit)} ${UNIT[b.unit]}</td><td class="n"></td>`;
    const field = make("input", { type: "number", min: 0, step: "0.01", value: prices[b.item] ?? "", ariaLabel: `Unit price for ${b.item}` });
    field.onclick = (e) => e.stopPropagation();
    field.oninput = () => { prices[b.item] = field.value; try { localStorage.setItem("blueline-prices", JSON.stringify(prices)); } catch {} sum(); };
    row.lastChild.append(field);
    row.onclick = () => {
      panel.querySelectorAll(".on").forEach((r) => r.classList.remove("on"));
      row.classList.add("on");
      highlight(parts.filter((p) => p.item === b.item && !p.copy).map((p) => p.i));
    };
    body.append(row);
  }
  sum();
}

const WHY = {
  "Crosses an opening": "A pipe cuts into a door or its frame. Move it before the door goes in.",
  "Trade against trade": "Two trades have claimed the same space, or drawn the same part twice in slightly different spots.",
  "Through the party wall": "The wall between the two homes slows fire. Every hole in it has to be sealed.",
  "Needs a sleeve or core": "Leave a hole before the concrete or brick goes in, or drill it later at a cost.",
  "Routed in framing": "Pipes inside stud walls, joists and ceilings. Expected, so listed last.",
};
function showClashes(kind = "Crosses an opening") {
  const s = data.clash_summary;
  panel.innerHTML = `<h2>${s["Crosses an opening"] + s["Trade against trade"]} conflicts, ${s["Through the party wall"] + s["Needs a sleeve or core"]} holes to plan</h2>
  <p>A raw clash test reports ${data.clashes.length} hits. Most are pipes sitting inside walls where they belong, so they are sorted by what someone has to do about them.</p><ul class="kinds"></ul><p id="why"></p>
  <table><thead><tr><th>Part</th><th>Runs into</th><th class="n">Overlap</th></tr></thead><tbody></tbody></table>`;
  for (const k of Object.keys(WHY)) {
    const b = make("button", { type: "button" }, make("span", { textContent: k }), make("span", { textContent: s[k] }));
    b.setAttribute("aria-pressed", k === kind);
    b.onclick = () => showClashes(k);
    $(".kinds", panel).append(make("li", {}, b));
  }
  $("#why", panel).textContent = WHY[kind];
  const list = data.clashes.filter((c) => c.kind === kind), body = $("tbody", panel);
  for (const c of list) {
    const a = parts[c.a], b = parts[c.b], row = make("tr", { className: "pick" });
    row.innerHTML = `<td><button type="button">${esc(a.item)}</button>${a.size ? `<br><small>${esc(a.size)}</small>` : ""}</td><td>${esc(b.item)}<br><small>${c.level}</small></td><td class="n">${Math.round(c.overlap * 1000)} mm</td>`;
    row.onclick = () => {
      panel.querySelectorAll(".on").forEach((r) => r.classList.remove("on"));
      row.classList.add("on");
      const at = new THREE.Vector3(...c.at);
      at.z += shift(c.level);
      highlight([c.b, c.a], ["#ff7d6b", "#ffdc5e"], [0.3, 0.95]);
      circle(c.at, c.level, `${single(a)} hits ${single(b)}`);
      const away = at.clone().sub(middle).setZ(0);
      away.lengthSq() > 0.5 ? away.normalize() : away.set(1, 0, 0);
      fly(at.clone().addScaledVector(away, 7).add(new THREE.Vector3(2.5, 1.5, 3.4)), at);
    };
    body.append(row);
  }
  circle(null);
  highlight([...new Set(list.flatMap((c) => [c.a]))], ["#ff7d6b"]);
}

/* ---------- schedule ---------- */
const ROW = 20, LEFT = 292;
const month = (iso) => new Date(iso + "T12:00").toLocaleString("en", { month: "short" });
const nice = (iso) => new Date(iso + "T12:00").toLocaleDateString("en", { day: "numeric", month: "short" });
function showPlan() {
  const { tasks, days, checks } = data.schedule;
  const has = new Set(tasks.flatMap((t) => t.links.map((l) => l[0])));
  let picked = null, slip = 10;
  wide.innerHTML = `<h2>The plan for an apartment building in Nijmegen, 2015</h2>
  <p>Pick a task and slip it. The bars it pushes turn red. Most push nothing, which is the problem.</p>
  <p class="key"><span><i class="a"></i>Start set by the links</span><span><i class="b"></i>Linked, but held by a typed date</span><span><i class="c"></i>No predecessor</span><span><i class="d"></i>Slipped by you</span><span><i class="e"></i>Pushed as a result</span></p><svg class="gantt" role="group" aria-label="Schedule bars"></svg>`;
  const svg = $("svg", wide), H = tasks.length * ROW + 40;
  const DAY = Math.max(2.4, (wide.clientWidth - 60 - LEFT) / (days.length + 6));
  svg.setAttribute("width", LEFT + (days.length + 6) * DAY);
  svg.setAttribute("height", H);
  const by = new Map(tasks.map((t, i) => [t.id, i]));
  function draw() {
    const es = forward(tasks, picked, picked ? slip : 0), pushed = new Set(picked ? moved(tasks, picked, slip).map((m) => m.id) : []);
    let s = "", last = "";
    days.forEach((d, i) => { if (month(d) !== last) { last = month(d); s += `<line class="grid" x1="${LEFT + i * DAY}" x2="${LEFT + i * DAY}" y1="18" y2="${H}"/><text class="month" x="${LEFT + i * DAY + 4}" y="14">${last}</text>`; } });
    tasks.forEach((t, i) => {
      for (const [p, k] of t.links) {
        const j = by.get(p), q = tasks[j], x1 = LEFT + (es.get(p) + (k[0] === "F" ? q.days : 0)) * DAY, x2 = LEFT + es.get(t.id) * DAY, y1 = j * ROW + 32, y2 = i * ROW + 32;
        s += `<path class="link" d="M${x1} ${y1}H${x1 + 3}V${y2}H${x2}"/>`;
      }
    });
    tasks.forEach((t, i) => {
      const cls = t.id === picked ? "sel" : pushed.has(t.id) ? "moved" : !t.links.length ? "loose" : t.pinned ? "pinned" : "";
      s += `<g class="row" tabindex="0" role="button" data-id="${t.id}" aria-label="${esc(t.english)}, ${t.days} days"><title>${esc(t.name)}</title><rect x="0" y="${i * ROW + 22}" width="${LEFT}" height="${ROW}" fill="transparent"/><text x="0" y="${i * ROW + 36}">${esc(t.english)}</text><rect class="bar ${cls}" x="${LEFT + es.get(t.id) * DAY}" y="${i * ROW + 26}" width="${Math.max(4, t.days * DAY)}" height="12"/></g>`;
    });
    svg.innerHTML = s;
    side(pushed);
  }
  const choose = (e) => { const g = e.target.closest?.(".row"); if (!g) return; picked = +g.dataset.id === picked ? null : +g.dataset.id; draw(); if (picked) $(`[data-id="${picked}"]`, svg).focus({ preventScroll: true }); };
  svg.onclick = choose;
  svg.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(e); } };
  function side(pushed) {
    const t = tasks.find((x) => x.id === picked), failed = checks.filter((c) => !c.pass);
    panel.innerHTML = t ? `<h2>${esc(t.english)}</h2><p>${esc(t.name)}. ${t.days} working days from ${nice(days[t.es])}.</p>
      <label>Slip it by <input type="range" min="1" max="30" value="${slip}"> <output>${slip} days</output></label>
      <h3>${pushed.size ? `${pushed.size} task${pushed.size > 1 ? "s" : ""} pushed` : "Nothing else moves"}</h3>
      <p>${pushed.size ? "The delay travels along the links until a typed date or a gap absorbs it." : has.has(t.id) ? "The next task is held by a typed date later than this slip, so the software shows no effect. On site, someone would be waiting." : "No task lists this one as its predecessor. The software would still promise the same handover date."}</p>`
      : `<h2>Tidy to look at, ${failed.length} of ${checks.length} checks failed</h2>
      <p>The dates are consistent: rebuilding them from the plan's own calendar gives the planner's start date for <strong>${data.schedule.matches} of ${tasks.length}</strong> tasks. The logic between them is thin.</p>
      <p>With so few links, the critical path is a single task: handover. A late concrete pour would not show up in the finish date.</p>`;
    const box = $("input", panel);
    if (box) box.oninput = () => { slip = +box.value; const keep = document.activeElement === box; draw(); if (keep) $("input", panel).focus(); };
    const table = make("table");
    table.innerHTML = `<thead><tr><th>Check</th><th class="n">Found</th><th class="n">Allowed</th></tr></thead><tbody>${checks.map((c) => `<tr title="${esc(c.why)}"><td>${esc(c.check)}</td><td class="n ${c.pass ? "pass" : "fail"}">${Math.round(c.share * 100)}%</td><td class="n">${Math.round(c.limit * 100)}%</td></tr>`).join("")}</tbody>`;
    panel.append(make("h3", { textContent: "Schedule checks" }), table);
  }
  draw();
}

/* ---------- planned and built ---------- */
function showProgress() {
  const log = data.progress.log, late = log.filter((t) => t.late).sort((a, b) => b.late - a.late);
  const total = log.reduce((s, t) => s + t.parts, 0), missed = log.reduce((s, t) => s + t.late, 0);
  wide.innerHTML = `<h2>Every brick is one installation step due that week</h2><p>The site was filmed by drone in summer 2015 and compared with the plan. Red bricks were not there when they should have been. Point at a week to see its tasks.</p><canvas id="bricks" role="img" aria-label="Weekly stacks of installation steps, late ones in red"></canvas><p id="week" class="note">&nbsp;</p>`;
  panel.innerHTML = `<h2>${missed} of ${total.toLocaleString("en")} steps ran late, nearly all on the façade</h2>
  <p>Work was on time until late June. Then façade profiles, window frames and brickwork all fell behind in the same three weeks.</p>
  <p>In the plan, each of those trades is linked only to its own previous floor, never to the trade before it. Slip the façade profiles on the schedule sheet and the window frames do not move.</p>
  <table><thead><tr><th>Task</th><th>Due</th><th class="n">Late</th></tr></thead><tbody>${late.map((t) => `<tr><td>${esc(t.english)}</td><td>${nice(t.finish)}</td><td class="n"><span class="fail">${t.late}</span> of ${t.parts}</td></tr>`).join("")}</tbody></table>`;
  const weeks = new Map();
  for (const t of log) {
    const d = new Date(t.finish + "T12:00");
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    const k = d.toISOString().slice(0, 10), w = weeks.get(k) || { k, parts: 0, late: 0, tasks: [] };
    w.parts += t.parts; w.late += t.late; w.tasks.push(t);
    weeks.set(k, w);
  }
  const first = [...weeks.keys()].sort()[0], end = [...weeks.keys()].sort().at(-1), all = [];
  for (let d = new Date(first + "T12:00"); d.toISOString().slice(0, 10) <= end; d.setDate(d.getDate() + 7)) all.push(weeks.get(d.toISOString().slice(0, 10)) || { k: d.toISOString().slice(0, 10), parts: 0, late: 0, tasks: [] });
  const c = $("#bricks"), ctx = c.getContext("2d"), most = Math.max(...all.map((w) => w.parts));
  let hover = -1;
  function draw() {
    const W = c.clientWidth, ratio = Math.min(devicePixelRatio, 2), col = W / all.length, across = Math.max(3, Math.floor((col - 5) / 6));
    const bw = (col - 5) / across, rows = Math.ceil(most / across), bh = Math.max(1, Math.min(6, Math.max(300, innerHeight - 340) / rows)), gap = bh > 2 ? 0.9 : 0, H = rows * bh + 34;
    c.width = W * ratio; c.height = H * ratio; c.style.height = H + "px";
    ctx.scale(ratio, ratio);
    ctx.font = '13px "National Park"';
    let shown = "";
    all.forEach((w, x) => {
      const x0 = x * col;
      if (x === hover) { ctx.fillStyle = "rgba(238,245,253,.1)"; ctx.fillRect(x0 - 2, 0, col, H - 22); }
      for (let n = 0; n < w.parts; n++) {
        const row = Math.floor(n / across), k = n % across, off = row % 2 ? bw / 2 : 0;
        ctx.fillStyle = n < w.late ? "#ff7d6b" : "#9dbfe4";
        const left = x0 + k * bw + off, right = Math.min(left + bw - 1, x0 + across * bw);
        ctx.fillRect(left, H - 26 - (row + 1) * bh, right - left, bh - gap);
      }
      if (month(w.k) !== shown) { shown = month(w.k); ctx.fillStyle = "#9dbfe4"; ctx.fillText(shown, x0, H - 6); }
    });
  }
  c.onpointermove = (e) => {
    const x = Math.floor((e.offsetX / c.clientWidth) * all.length), w = all[x];
    if (!w || x === hover) return;
    hover = x; draw();
    $("#week").textContent = w.parts ? `Week of ${nice(w.k)}: ${w.parts} steps, ${w.late} late. ${[...new Set(w.tasks.map((t) => t.english))].slice(0, 4).join(", ")}` : `Week of ${nice(w.k)}: nothing due`;
  };
  document.fonts.ready.then(draw);
  new ResizeObserver(() => c.isConnected && draw()).observe(wide);
}

$(".zones.top").innerHTML = [8, 7, 6, 5, 4, 3, 2, 1].map((n) => `<span>${n}</span>`).join("");
$(".zones.side").innerHTML = ["F", "E", "D", "C", "B", "A"].map((n) => `<span>${n}</span>`).join("");
$("#loading").remove();
size();
open(SHEETS[location.hash.slice(1)] ? location.hash.slice(1) : "model");
frame();
