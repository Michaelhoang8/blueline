const $ = (id) => document.getElementById(id),
  calm = matchMedia("(prefers-reduced-motion: reduce)").matches,
  NEEDS = [20, 25, 30, 35, 40, 45, 50, 55, 60],
  THUMB = { 3: 40, 7: 65, 14: 90 },
  C = { cement: "#55595a", slag: "#164a9c", ash: "#f7ecd6" },
  swapped = (m) => (m.slag + m.ash) / (m.cement + m.slag + m.ash),
  many = (n, one, more = one + "s") => `${n} ${n === 1 ? one : more}`;

/* ---------- make the call ---------- */
const week = D.days[7].mixes;
let deck = [],
  now,
  need,
  tally = { you: 0, thumb: 0, fitted: 0, seen: 0 };
function cylinder(x, broken) {
  // sharp shear cracks and a chunk knocked off, the way a cylinder fails in a press
  const top = 118,
    H = 196,
    W = 104;
  return `<g id="${broken ? "" : "late"}"><path d="M${x} ${top}v${H}a${W / 2} 15 0 0 0 ${W} 0v-${H}z" fill="#9da09d"/><path d="M${x + W * 0.7} ${top}v${H + 14}q${W * 0.2} -3 ${W * 0.3} -14v-${H}z" fill="#7f8280"/><ellipse cx="${x + W / 2}" cy="${top}" rx="${W / 2}" ry="15" fill="#c3c5c1"/>${[
    [18, 60],
    [44, 150],
    [70, 40],
    [30, 110],
    [62, 96],
    [84, 165],
  ]
    .map(([a, b]) => `<circle cx="${x + a}" cy="${top + b}" r="2.6" fill="#7a7d7b"/>`)
    .join("")}<g class="crack" style="opacity:${broken ? 1 : 0}"><path d="M${x + 22} ${top + 6}l10 44-9 30 21 38-8 36 16 52M${x + 78} ${top + 4}l-16 52 9 28-27 34M${x + 52} ${top + 118}l25 32-6 58" fill="none" stroke="#2f3231" stroke-width="4" stroke-linejoin="bevel"/><path d="M${x + W + 1} ${top + 78}l-21 24 7 28-9 30 23 22z" fill="#e2c08c"/><path d="M${x + W + 8} ${top + H + 12}l16-15 17 9-4 9zM${x - 25} ${top + H + 13}l8-11 14 11z" fill="#8a8d8b"/></g></g>`;
}
function press(x, title, reading, broken) {
  return `<g><rect x="${x - 34}" y="22" width="16" height="330" fill="#2b190d"/><rect x="${x + 122}" y="22" width="16" height="330" fill="#2b190d"/><rect x="${x - 48}" y="10" width="200" height="40" fill="#2b190d"/><rect x="${x - 48}" y="344" width="200" height="24" fill="#2b190d"/>${cylinder(x, broken)}<g class="${broken ? "" : "ram"}"><rect x="${x + 36}" y="48" width="32" height="44" fill="#7b3b1d"/><rect x="${x - 10}" y="88" width="124" height="19" fill="#2b190d"/></g><rect x="${x - 10}" y="326" width="124" height="20" fill="#2b190d"/><text x="${x + 52}" y="38" text-anchor="middle" font-family="Site" font-weight="700" font-size="19" fill="#fff3dc">${title}</text><text class="${broken ? "" : "read"}" x="${x + 52}" y="432" text-anchor="middle" font-family="Stencil" font-weight="850" font-size="66" fill="#2b190d">${reading}</text><text x="${x + 52}" y="458" text-anchor="middle" font-family="Site" font-weight="600" font-size="17" fill="#2b190d">megapascals (MPa)</text></g>`;
}
function deal() {
  if (!deck.length) {
    deck = week.map((_, i) => i);
    for (let i = deck.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [deck[i], deck[j]] = [deck[j], deck[i]];
    }
  }
  now = week[deck.pop()];
  // ask about the nearest round number to the true answer, so every round is a close call
  need = NEEDS.reduce((a, b) => (Math.abs(b - now.real) < Math.abs(a - now.real) ? b : a));
  const all = now.cement + now.slag + now.ash,
    parts = [
      ["cement", "Cement"],
      ["slag", "Slag swapped in"],
      ["ash", "Fly ash swapped in"],
    ].filter(([k]) => now[k] > 0);
  $("press").innerHTML = `<svg viewBox="0 0 560 470" role="img" aria-label="Two test presses. The day 7 cylinder broke at ${now.early} megapascals.">${press(92, "Day 7", now.early.toFixed(0), true)}${press(362, "Day 28", "?", false)}</svg>`;
  $("bags").innerHTML = parts.map(([k]) => `<i style="width:${(100 * now[k]) / all}%;background:${C[k]}"></i>`).join("");
  $("key").innerHTML = parts.map(([k, n]) => `<li style="--c:${C[k]}">${n}, ${Math.round((100 * now[k]) / all)}%</li>`).join("");
  $("ask").textContent = `The job needs ${need} MPa. Will it get there by day 28?`;
  $("out").textContent = "";
  $("yes").hidden = $("no").hidden = false;
  $("next").hidden = true;
}
function scores() {
  $("score").innerHTML = [
    ["you", "You"],
    ["thumb", "Rule of thumb"],
    ["fitted", "Rule that knows the mix"],
  ]
    .map(([k, n]) => `<div><b>${tally[k]}/${tally.seen}</b>${n}</div>`)
    .join("");
}
function call(yes) {
  const holds = now.real >= need;
  tally.seen++;
  if (yes === holds) tally.you++;
  if (now.thumb >= need === holds) tally.thumb++;
  if (now.fitted >= need === holds) tally.fitted++;
  $("yes").hidden = $("no").hidden = true;
  const svg = $("press").firstChild,
    ram = svg.querySelector(".ram"),
    read = svg.querySelector(".read"),
    end = () => {
      read.textContent = now.real.toFixed(0);
      read.setAttribute("fill", holds ? "#164a9c" : "#b02318");
      svg.querySelector("#late .crack").style.opacity = 1;
      $("out").textContent = `${yes === holds ? "Right." : "Not this time."} It broke at ${now.real} MPa, so it ${holds ? "held" : "fell short"}. The rule of thumb guessed ${now.thumb.toFixed(0)} and the rule that knows the mix guessed ${now.fitted.toFixed(0)}.`;
      $("next").hidden = false;
      $("next").focus({ preventScroll: true });
      scores();
    };
  if (calm) return end();
  const began = performance.now(),
    late = svg.querySelector("#late"),
    step = (t) => {
      const k = Math.min(1, (t - began) / 1500);
      read.textContent = Math.round(now.real * k);
      if (k > 0.75) late.setAttribute("transform", `translate(${Math.sin(t / 14) * 1.6 * (k - 0.75) * 4} 0)`);
      if (k < 1) return requestAnimationFrame(step);
      late.removeAttribute("transform");
      ram.setAttribute("transform", "translate(0 5)");
      end();
    };
  requestAnimationFrame(step);
}
$("yes").onclick = () => call(true);
$("no").onclick = () => call(false);
$("next").onclick = deal;

/* ---------- chart ---------- */
let day = 7;
const shade = (s) => (s < 0.01 ? "#55595a" : s < 0.3 ? "#f7ecd6" : s < 0.5 ? "#7ea6e0" : "#164a9c"),
  GROUPS = [
    ["No swap", "#55595a"],
    ["Under 30% swapped", "#f7ecd6"],
    ["30 to 50%", "#7ea6e0"],
    ["Half or more", "#164a9c"],
  ];
function chart() {
  const c = $("chart"),
    w = c.clientWidth,
    small = w < 620,
    h = Math.round(small ? w * 1.05 : Math.min(600, w * 0.5)),
    d = Math.min(2, devicePixelRatio || 1);
  c.width = w * d;
  c.height = h * d;
  c.style.height = h + "px";
  const g = c.getContext("2d");
  g.scale(d, d);
  const L = 50,
    B = h - 52,
    T = small ? 62 : 38,
    max = day === 14 ? 70 : 62,
    X = (v) => L + (v / max) * (w - L - 12),
    Y = (v) => B - (v / 85) * (B - T);
  g.font = "600 15px Site";
  g.fillStyle = g.strokeStyle = "#2b190d";
  g.globalAlpha = 0.25;
  for (let v = 0; v <= 80; v += 20) g.fillRect(L, Y(v), w - L - 12, 1.5);
  g.globalAlpha = 1;
  for (let v = 0; v <= 80; v += 20) g.fillText(v, L - 32, Y(v) + 5);
  for (let v = 0; v <= max; v += 10) g.fillText(v, X(v) - 8, B + 20);
  g.fillText(`Strength at day ${day} (MPa)`, L, h - 8);
  let kx = 0,
    ky = 14;
  for (const [n, col] of GROUPS) {
    if (kx + g.measureText(n).width + 40 > w) (kx = 0), (ky += 24);
    g.fillStyle = col;
    g.beginPath();
    g.arc(kx + 9, ky - 5, 7.5, 0, 7);
    g.fill();
    g.lineWidth = 1.3;
    g.stroke();
    g.fillStyle = "#2b190d";
    g.fillText(n, kx + 22, ky);
    kx += g.measureText(n).width + 44;
  }
  // the rule of thumb, drawn like a snapped chalk line
  const share = THUMB[day] / 100,
    e = Math.min(max, 85 * share);
  g.strokeStyle = "#b02318";
  g.lineWidth = 4;
  g.beginPath();
  g.moveTo(X(0), Y(0));
  g.lineTo(X(e), Y(e / share));
  g.stroke();
  for (const m of [...D.days[day].mixes].sort((a, b) => swapped(a) - swapped(b))) {
    g.fillStyle = shade(swapped(m));
    g.strokeStyle = "#2b190d";
    g.lineWidth = 1.3;
    g.beginPath();
    g.arc(X(m.early), Y(m.real), small ? 5.5 : 8, 0, 7);
    g.fill();
    g.stroke();
  }
  const big = D.days[day].mixes.filter((m) => swapped(m) >= 0.5),
    plain = D.days[day].mixes.filter((m) => swapped(m) < 0.01),
    mid = (a) => {
      const s = a.map((m) => m.early / m.real).sort((x, y) => x - y),
        i = s.length >> 1;
      return Math.round(100 * (s.length % 2 ? s[i] : (s[i - 1] + s[i]) / 2));
    };
  c.setAttribute("aria-label", `${D.days[day].mixes.length} mixes plotted by strength at day ${day} and day 28, with the rule of thumb as a line`);
  $("note").textContent = `The red line is the rule of thumb and height is strength at day 28. By day ${day}, a typical plain mix had ${mid(plain)}% of its strength. Mixes with half the cement swapped out had ${mid(big)}%. A rule that allows for the mix cuts the typical miss from ${D.days[day].miss.thumb} MPa to ${D.days[day].miss.fitted}.`;
}
$("days").innerHTML = [3, 7, 14].map((d) => `<button data-d="${d}" aria-pressed="${d === 7}">Day ${d}</button>`).join("");
$("days").onclick = (e) => {
  if (!e.target.dataset.d) return;
  day = +e.target.dataset.d;
  for (const b of $("days").children) b.setAttribute("aria-pressed", b === e.target);
  chart();
};

/* ---------- cost ---------- */
const disc = (kind) =>
  `<svg viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="13" fill="${kind === "ok" ? "#a9aba7" : "#efe9dc"}" stroke="#2b190d" stroke-width="1.3"/>${kind === "reject" ? '<path d="M7 7l16 16M23 7L7 23" stroke="#164a9c" stroke-width="5"/>' : kind === "weak" ? '<circle cx="15" cy="15" r="7" fill="#b02318"/>' : ""}</svg>`;
function cost() {
  const r = D.days[7].calls[+$("need").value];
  $("needs").textContent = `${r.need} MPa`;
  $("need").setAttribute("aria-valuetext", `${r.need} megapascals`);
  for (const [n, k] of [
    [1, "thumb"],
    [2, "fitted"],
  ]) {
    const kinds = week.map((m) => (m.real >= r.need === m[k] >= r.need ? "ok" : m.real >= r.need ? "reject" : "weak"));
    $("t" + n).innerHTML = [...kinds].sort((a, b) => ["reject", "weak", "ok"].indexOf(a) - ["reject", "weak", "ok"].indexOf(b)).map(disc).join("");
    $("s" + n).innerHTML = `<strong style="color:var(--blue)">${many(r[k].rejected, "good mix", "good mixes")} rejected</strong>, <strong style="color:var(--red)">${many(r[k].passed, "weak one")} let through</strong>.`;
  }
  $("end").textContent = `${r.thumb.good} of the ${week.length} mixes were strong enough. ${r.need >= 50 ? "This high up, neither rule is safe to rely on: the better one trades weak mixes let through for good ones turned away." : "Neither rule replaces the day 28 test."}`;
}
$("need").oninput = cost;

const start = () => (deal(), scores(), chart(), cost());
document.fonts.load("850 60px Stencil").then(() => document.fonts.ready.then(start));
let wide = innerWidth;
addEventListener("resize", () => innerWidth !== wide && ((wide = innerWidth), chart()));
