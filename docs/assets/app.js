// ForeverFree site: hash router + pages. Every number comes from assets/data/site.json,
// written by `python -m tools.site_export results` (or `carc`, which also exports droplets).
import { Stage, loadSystem, buildStructure, snapshot } from "./mol.js";

const DATA = "assets/data";
const REPO = "https://github.com/LakshiVS/foreverfree";
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const f1 = (x) => (x == null ? "–" : Number(x).toFixed(1));
const sgn2 = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toFixed(2);
const sgn = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toFixed(1);

let S = null;               // site data
let stage = null;           // active 3D stage
const cache = new Map();    // loaded trajectories

// ---------- data helpers ----------
const byId = (id) => S.surfaces.find((s) => s.id === id);
const f8h = () => S.references.f8h;
function nameOf(s) {
  if (s.id === "ref_f8h") return "F8H2 fluorotelomer";
  if (s.id === "ref_cf3") return "CF3-capped C12";
  return `C${s.chain} alkyl`;
}
function shortOf(s) {
  if (s.id === "ref_f8h") return "F8H2";
  if (s.id === "ref_cf3") return "CF3-cap";
  return `C${s.chain} · ${s.density}`;
}
// screening value (seeds 1-3 and their replacements): the one basis every candidate shares, used to pick finalists
const scr = (s) => s.screen || (s.mean != null ? { mean: s.mean, ci: s.ci, n: s.n } : null);
const pfasFree = () => S.surfaces.filter((s) => !s.pfas && s.mean != null && s.id !== "alk_c12_d46").sort((a, b) => scr(b).mean - scr(a).mean);
const short3 = (id) => { const s = byId(id); return s ? shortOf(s) : id; };
const TKEY = { ref_f8h: "f8h", ref_cf3: "cf3", alk_c12_d46: "ch3" };
const trajName = (liquid, id) => { const n = `${liquid}_${TKEY[id] || id}`; return S.trajectories[n] ? n : null; };
const oilIds = () => S.surfaces.filter((s) => trajName("oil", s.id)).map((s) => s.id);
function getTraj(name) {
  if (!cache.has(name)) cache.set(name, loadSystem(`${DATA}/traj`, name));
  return cache.get(name);
}
// hashes allow letters, digits and hyphens only
const hid = (id) => id.replace(/_/g, "-");
const unhid = (h) => S.surfaces.find((s) => hid(s.id) === h)?.id;
function angleFor(liquid, s) {
  if (liquid === "water") return s.mean != null ? { mean: s.mean, ci: s.ci, n: s.n } : null;
  // oil: the shown run's own angle and settled status; never a mean or a comparison
  const t = S.trajectories[trajName("oil", s.id)];
  return t && t.angle != null ? { mean: t.angle, run: t.run, settled: t.status === "settled" } : null;
}

// sequential water ramp for angles 128..135.5 (dark navy -> bright water)
const RAMP = [[20, 36, 64], [32, 78, 128], [62, 132, 196], [124, 196, 255], [196, 232, 255]];
function rampColor(v, lo = 128, hi = 135.5) {
  const t = Math.max(0, Math.min(1, (v - lo) / (hi - lo))) * (RAMP.length - 1);
  const i = Math.min(Math.floor(t), RAMP.length - 2), w = t - i;
  const c = RAMP[i].map((a, k) => Math.round(a + (RAMP[i + 1][k] - a) * w));
  return { css: `rgb(${c})`, dark: (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) > 150 };
}
const rampCss = () => `linear-gradient(90deg, ${RAMP.map((c) => `rgb(${c})`).join(",")})`;

// ---------- tooltip ----------
const tip = document.createElement("div");
tip.className = "tip";
document.body.appendChild(tip);
function showTip(e, html) {
  tip.innerHTML = html;
  tip.classList.add("on");
  const pad = 14, w = tip.offsetWidth, h = tip.offsetHeight;
  let x = e.clientX + pad, y = e.clientY + pad;
  if (x + w > innerWidth - 8) x = e.clientX - w - pad;
  if (y + h > innerHeight - 8) y = e.clientY - h - pad;
  tip.style.left = `${x}px`; tip.style.top = `${y}px`;
}
const hideTip = () => tip.classList.remove("on");
function bindTips(root) {
  root.querySelectorAll("[data-tip]").forEach((el) => {
    el.addEventListener("pointermove", (e) => showTip(e, el.dataset.tip));
    el.addEventListener("pointerleave", hideTip);
    el.addEventListener("focus", () => { const r = el.getBoundingClientRect(); showTip({ clientX: r.right, clientY: r.bottom }, el.dataset.tip); });
    el.addEventListener("blur", hideTip);
  });
}

// ---------- router ----------
const routes = { home, about, explore, results };
// pages visited, for the back button. Switching coatings, liquids or result sections stays on one page.
const pageStack = [];
let goingBack = false;
const pageKey = (h) => (h.startsWith("coat-") || h.startsWith("view-") ? "coat" : routes[h] ? h : "home");
let lastPage = null;
function route() {
  hideTip();
  if (stage) { stage.dispose(); stage = null; }
  const h = (location.hash || "#home").slice(1);
  const main = $("#main");
  // old links (#view-a-vs-b[-oil]) open the coating page of the first surface
  const legacy = h.startsWith("view-") ? `coat-${h.slice(5).split("-vs-")[0].replace(/-oil$/, "")}${h.endsWith("-oil") ? "-oil" : ""}` : null;
  const hh = legacy || h;
  const page = hh.startsWith("coat-") ? "coat" : routes[hh] ? hh : "home";
  const fn = page === "coat" ? (el) => coating(el, hh.slice(5)) : routes[page];
  const samePage = page === "coat" && lastPage === "coat";
  const top = pageStack[pageStack.length - 1];
  if (goingBack || (top && top.key === page)) { if (top) top.hash = hh; else pageStack.push({ key: page, hash: hh }); }
  else pageStack.push({ key: page, hash: hh });
  goingBack = false;
  lastPage = page;
  main.innerHTML = "";
  const v = document.createElement("div");
  v.className = samePage ? "view" : "view enter";
  main.appendChild(v);
  fn(v);
  document.querySelectorAll(".nav-links a").forEach((a) => {
    const target = a.getAttribute("href").slice(1);
    if (target === page || (page === "coat" && target === "explore")) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  $("#back").hidden = page === "home";
  if (!samePage) window.scrollTo(0, 0);
}
function goBack() {
  pageStack.pop();
  const prev = pageStack[pageStack.length - 1];
  goingBack = true;
  location.hash = prev ? `#${prev.hash}` : "#home";
}

// ---------- home ----------
// one sentence for the headline water answer, from the pre-registered result (stage 2 once it exists)
function waterAnswer() {
  const H = S.headline;
  if (H.stage === "stage2") {
    const a = Object.entries(H.answers), worse = a.filter(([, x]) => x.vs_f8h.startsWith("worse")).length;
    return { big: `${worse}/${a.length}`, text: `finalists resolved below the fluorinated reference on fresh simulations; none matches it.` };
  }
  return { big: `${sgn(H.diff)}°`, text: `best PFAS-free finalist against the fluorinated reference: not resolved (95% CI ${sgn(H.ci[0])} to ${sgn(H.ci[1])}). None is shown to match it.` };
}
// PROTOCOL 0.4.7 (exploratory): finalists that come out above F8H2 when the surface is drawn at the water's edge
const planeFlips = () => Object.entries(((S.plane || {}).water_edge || {}).stage2 || {})
  .filter(([, c]) => c.ref_f8h === "higher").map(([id]) => { const x = byId(id); return `C${x.chain} at ${x.density} chains/nm²`; });
const planeNote = () => planeFlips().length ? " The margin depends on how the surface is defined, and under an alternative definition one finalist comes out ahead." : "";
function home(v) {
  const F = f8h(), W = waterAnswer();
  const oilGap = S.oil.f8h - S.oil.ch3;
  const V = S.verification, ver = V.setups.judge || V.setups.full, chk = V.setups.checks;
  const A = S.agents || {}, b5 = (A.scientist || {}).B5;
  const card = (href, q, big, color, text) => `<a class="finding" href="${href}"><span class="q">${q}</span><span class="big" style="color:${color}">${big}</span><p>${text}</p></a>`;
  const fin = S.headline.stage === "stage2" ? Object.keys(S.headline.answers).length : 3;
  v.innerHTML = `
  <section class="hero" id="hero">
    <canvas id="heroCanvas" aria-label="Water droplets settling on a fluorine-free coating and a fluorinated coating"></canvas>
    <div class="hero-labels" id="heroLabels"></div>
    <div class="hero-copy reveal">
      <h1>Forever<span class="f">Free</span></h1>
      <p class="lede">PFAS, known as forever chemicals, make coatings repel water but persist in the environment for decades. This project uses molecular simulation to test whether fluorine-free coatings can match them, and evaluates whether AI agents can carry out that research reliably.</p>
      <div class="stats">
        <div class="stat f"><b>${f1(F.mean)}°</b><span>Water contact angle on the fluorinated reference</span></div>
        <div class="stat w"><b>0 of ${fin}</b><span>Finalists that matched the fluorinated reference</span></div>
        <div class="stat"><b>${S.surfaces.filter((s) => s.mean != null).length}</b><span>Coatings simulated</span></div>
      </div>
      <div class="cta"><a class="btn primary" href="#results">See the results ${arrow()}</a><a class="btn" href="#explore">Explore the coatings</a></div>
    </div>
    <div class="hero-tag">Simulated droplets on a fluorine-free C12 coating and the fluorinated F8H2 coating</div>
  </section>
  <section class="home-sec">
    <span class="eyebrow">Objective</span>
    <h2>Two research questions</h2>
    <div class="goal">
      <div class="goal-card w"><span class="q-num">1</span><span class="k">Materials</span>
        <h3>Can a fluorine-free coating repel water as well as a fluorinated one?</h3>
        <p>Water droplets were simulated on 20 hydrocarbon coatings that differ in chain length and packing density. Each was compared with F8H2, a typical fluorinated coating. A higher contact angle means a more water-repellent surface.</p></div>
      <div class="goal-card f"><span class="q-num">2</span><span class="k">AI agents</span>
        <h3>Can AI agents carry out this research reliably?</h3>
        <p>Five AI agents proposed simulations, diagnosed failed runs, reviewed every result and wrote the summaries. Each agent was also tested on tasks with known answers.</p></div>
    </div>
  </section>
  <section class="home-sec">
    <span class="eyebrow">Findings</span>
    <h2>Answers to the research questions</h2>
    <div class="group-label"><span class="q-num sm">1</span>Materials</div>
    <div class="findings two">
      ${card("#results-water", "Does a fluorine-free coating repel water as well as F8H2?", "No", "var(--water)", `None of the three best candidates matched F8H2 when simulated again with new starting conditions.${planeNote()}`)}
      ${card("#results-oil", "Does the model reproduce fluorine’s advantage with oil?", "Yes", "var(--oil)", "After a published correction, oil beads up far more on F8H2 than on the hydrocarbon reference, as it does in experiments.")}
    </div>
    <div class="group-label"><span class="q-num sm">2</span>AI agents</div>
    <div class="findings two">
      ${card("#results-checks", "Can an AI reviewer catch faulty results?", "Yes", "var(--fluor)", `In a controlled test, a single AI reviewer caught every planted fault, while the automatic checks caught only one.${S.live ? " On real simulations it raised one false alarm." : ""}`)}
      ${b5 ? card("#results-checks", "Can an AI agent choose simulations better than chance?", "No", "var(--mark)", "The Scientist agent relied on the textbook view that denser coatings repel water better. This model shows the opposite, so its choices were worse than random selection.") : ""}
      ${S.live ? card("#results-live", "Can the agents run a research round on their own?", "With oversight", "var(--water)", `The agents proposed ${S.live.proposed.length === 5 ? "five" : S.live.proposed.length} new coatings, reviewed the resulting simulations and diagnosed every failure correctly. A human check was still needed to catch the reviewer’s false alarm.`) : ""}
    </div>
  </section>`;
  const st = (stage = new Stage($("#heroCanvas", v), { controls: false, images: 1 }));
  Promise.all([getTraj("water_ch3"), getTraj("water_f8h")]).then(([a, b]) => {
    if (stage !== st) return;
    const ox = a.meta.box[0] / 2 + 8;
    st.add(a, { offsetX: -ox });
    st.add(b, { offsetX: ox });
    st.shift = innerWidth > 900 ? 0.24 : 0;
    st.frameView("persp");
    const base = st.camera.position.clone(), target = st.target.clone();
    const n = Math.min(a.frames, b.frames) - 1;
    const labels = $("#heroLabels", v);
    labels.innerHTML = [["Fluorine-free C12", a, "w"], ["Fluorinated F8H2", b, "f"]].map(([t, s, c]) =>
      `<div class="hlabel ${c}"><b>${f1(s.meta.angle.deg)}°</b><span>${t}</span></div>`).join("");
    const els = [...labels.children];
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) { st.setFrame(n); st.drawAngles(true); els.forEach((e) => e.classList.add("on")); }
    // pointer parallax
    let px = 0, py = 0, tx = 0, ty = 0;
    $("#hero", v).addEventListener("pointermove", (e) => { tx = (e.clientX / innerWidth - 0.5) * 2; ty = (e.clientY / innerHeight - 0.5) * 2; });
    const SETTLE = 6500, HOLD = 9000, CYCLE = SETTLE + HOLD;
    let t0 = performance.now(), shown = false;
    st.onTick = (t) => {
      px += (tx - px) * 0.04; py += (ty - py) * 0.04;
      st.camera.position.set(base.x + px * 22, base.y - py * 14, base.z);
      st.camera.lookAt(target);
      st.dirty = true;
      if (reduce) return placeHero();
      const el = (t - t0) % CYCLE;
      if (el < SETTLE) {
        if (shown) { st.drawAngles(false); els.forEach((e) => e.classList.remove("on")); shown = false; }
        const k = el / SETTLE, ease = 1 - Math.pow(1 - k, 2.2);
        st.setFrame(ease * n);
      } else {
        st.setFrame(n - 6 + ((el - SETTLE) / 1500) % 6);
        if (!shown) { st.drawAngles(true); els.forEach((e) => e.classList.add("on")); shown = true; }
      }
      placeHero();
    };
    function placeHero() {
      st.systems.forEach((s, i) => {
        const m = s.sys.meta.angle, p = st.project(s.offsetX + m.centre_x, m.centre_z + m.radius + 16, 0);
        els[i].style.transform = `translate(${p.x}px, ${p.y}px) translate(-50%, -100%)`;
      });
    }
  }).catch(() => {});
}
const arrow = () => `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M3 8h10M9 4l4 4-4 4"/></svg>`;

// ---------- names, formulas, skeletal structures ----------
const ALKYL = { 6: "Hexyl", 8: "Octyl", 10: "Decyl", 12: "Dodecyl", 14: "Tetradecyl", 16: "Hexadecyl", 18: "Octadecyl" };
const SUB = "₀₁₂₃₄₅₆₇₈₉";
const sub = (n) => String(n).split("").map((d) => SUB[+d]).join("");
function titleOf(s) {
  if (s.id === "ref_f8h") return "Fluorotelomer F8H2";
  if (s.id === "ref_cf3") return "CF₃-capped dodecyl";
  return `${ALKYL[s.chain] || `C${s.chain}`} · C${s.chain}`;
}
function formulaOf(s) {
  if (s.id === "ref_f8h") return `CF₃(CF₂)${sub(s.n_fluoro - 1)}(CH₂)${sub(s.chain - s.n_fluoro)}–`;
  if (s.id === "ref_cf3") return `CF₃(CH₂)${sub(s.chain - 1)}–`;
  return `CH₃(CH₂)${sub(s.chain - 1)}–`;
}
// skeletal (zig-zag) formula; fluorinated carbons drawn with their F atoms
function skeletal(s, w = 420, h = 92) {
  const n = s.chain, nf = s.n_fluoro, step = Math.min(30, (w - 70) / (n - 1)), x0 = 34, yU = 34, yD = 58;
  const pts = [...Array(n)].map((_, k) => [x0 + k * step, k % 2 ? yU : yD]);
  let g = `<polyline points="${pts.map((p) => p.join(",")).join(" ")}" fill="none" stroke="#9aa7bd" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>`;
  // bond to the surface on the left
  g += `<line x1="${x0 - 22}" y1="${yD}" x2="${x0}" y2="${yD}" stroke="#5d6b86" stroke-width="2" stroke-dasharray="3 3"/>`;
  pts.forEach(([x, y], k) => {
    if (k >= n - nf) {
      const up = y === yU, d = up ? -14 : 14;
      const fl = (dx, dy) => `<line x1="${x}" y1="${y}" x2="${x + dx}" y2="${y + dy}" stroke="#a6e36b" stroke-width="1.6"/><text x="${x + dx * 1.45}" y="${y + dy * 1.45 + 4}" fill="#a6e36b" font-size="10" text-anchor="middle" font-family="IBM Plex Mono">F</text>`;
      g += fl(-6, d) + fl(6, d);
      if (k === n - 1) g += fl(13, 0);
    }
  });
  const [lx, ly] = pts[n - 1];
  if (!nf) g += `<text x="${lx + 8}" y="${ly + 4}" fill="#d3dbea" font-size="11" font-family="IBM Plex Mono">CH₃</text>`;
  return `<svg class="skeletal" viewBox="0 0 ${w} ${h}" role="img" aria-label="Structure ${esc(formulaOf(s))}">${g}</svg>`;
}
function statusOf(s) {
  return s.finalist ? { t: "finalist", c: "run" } : null;
}

// ---------- explore: gallery of glass cards ----------
let galleryFilter = "all";
function explore(v) {
  const F = f8h();
  const cands = S.surfaces.filter((s) => s.family === "alkyl").sort((a, b) => (scr(b)?.mean ?? -1) - (scr(a)?.mean ?? -1));
  const refs = ["ref_f8h", "ref_cf3"].map(byId);
  const dens = ["all", "4.6", "3.5", "2.5"];
  v.innerHTML = `<div class="gallery-bg" aria-hidden="true"><i></i><i></i><i></i></div>
  <div class="page gallery-page">
    <div class="page-head"><span class="eyebrow">Fluorine-free coatings</span><h1>Explore the coatings</h1>
      <div class="intro">
        <p>Each card shows one fluorine-free coating with its chemical structure and packing density. The angle on the card is its water contact angle, averaged over three screening simulations, and the cards are ordered from highest to lowest. The fluorinated reference, F8H2, reaches ${f1(F.mean)}°.</p>
        <p>The three coatings marked as finalists scored highest and were simulated again. On those new simulations all three fell below F8H2. Select any card to watch a water droplet settle on that coating next to F8H2.</p>
      </div></div>
    <div class="filters" role="group" aria-label="Packing density">
      ${dens.map((d) => `<button type="button" data-d="${d}" aria-pressed="${galleryFilter === d}">${d === "all" ? "All" : `${d} chains/nm²`}</button>`).join("")}
    </div>
    <div class="cards" id="cards">${cands.map((s, i) => cardHtml(s, i, F)).join("")}</div>
    <h3 class="sub-h" style="margin-top:56px">Fluorinated references</h3>
    <div class="cards">${refs.map((s, i) => cardHtml(s, i, F)).join("")}</div>
  </div>`;
  const apply = () => v.querySelectorAll("#cards .card-g").forEach((c) => (c.hidden = galleryFilter !== "all" && c.dataset.d !== galleryFilter));
  v.querySelectorAll(".filters button").forEach((b) => b.addEventListener("click", () => {
    galleryFilter = b.dataset.d;
    v.querySelectorAll(".filters button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    apply();
  }));
  apply();
  paintCards(v);
}
function cardHtml(s, i, F) {
  const st = statusOf(s), sv = scr(s), d = sv ? sv.mean - F.mean : null;
  const tag = s.mean == null ? "div" : "a";
  return `<${tag} class="card-g" ${tag === "a" ? `href="#${chash(s.id)}"` : ""} data-id="${s.id}" data-d="${s.density}" style="--i:${i}">
    <div class="pic"><img alt="" data-id="${s.id}">${st ? `<span class="pill ${st.c}">${st.t}</span>` : ""}
      ${sv ? `<span class="pic-ang"><small>Water angle</small><span class="num">${f1(sv.mean)}°</span></span>` : ""}</div>
    <div class="card-body">
      <h3>${esc(titleOf(s))}</h3>
      <span class="formula">${formulaOf(s)}</span>
      <span class="meta">${s.density} chains/nm²${d != null && s.id !== "ref_f8h" ? ` · ${f1(Math.abs(d))}° ${d < 0 ? "below" : "above"} F8H2` : ""}${sv && sv.n < 3 && s.family === "alkyl" ? ` · ${sv.n} simulations` : ""}${s.mean == null ? " · Simulation failed, no result" : ""}</span>
    </div>
  </${tag}>`;
}
// card pictures: the settled droplet where its frame is exported, else the starting chains
const picCache = new Map();
function paintCards(v) {
  const imgs = [...v.querySelectorAll(".pic img")];
  const queue = [];
  let busy = false;
  const next = async () => {
    if (busy || !queue.length) return;
    busy = true;
    const img = queue.shift(), id = img.dataset.id;
    try {
      if (!picCache.has(id)) {
        const s = byId(id), t = trajName("water", id);
        const sys = t ? await loadSystem(`${DATA}/thumb`, t).catch(() => null) : null;
        picCache.set(id, snapshot(sys || buildStructure(s.chain, s.density, s.n_fluoro)));
      }
      img.src = picCache.get(id);
      img.classList.add("on");
    } catch {}
    busy = false;
    requestAnimationFrame(next);
  };
  const io = new IntersectionObserver((es) => es.forEach((e) => {
    if (e.isIntersecting) { io.unobserve(e.target); queue.push(e.target); next(); }
  }), { rootMargin: "200px" });
  imgs.forEach((img) => io.observe(img));
}

const OIL_RULES = {
  "0.4.1": "Settled if the last four 0.25 ns blocks lie within 8° of each other (angle: mean over the last 1 ns).",
  "0.4.4": "Run extended by 2 ns. Settled if the two 1.5 ns halves of the last 3 ns differ by at most 5° (angle: mean over the last 3 ns).",
};
function oilNote(pilot, pairs) {
  if (pilot) return `<div class="stage-note">Oil frames from the 1-ns pilot run before the oil correction.</div>`;
  const shown = pairs.filter(([, t]) => t && S.trajectories[t].status);
  const uns = shown.filter(([, t]) => S.trajectories[t].status !== "settled").map(([x]) => esc(shortOf(x)));
  const rules = [...new Set(shown.map(([, t]) => S.trajectories[t].rule))].filter(Boolean);
  const tipText = rules.map((r) => `Protocol ${r}: ${OIL_RULES[r]}`).join("<br>") + "<br>No F8H2 oil run settles, so the oil comparison is inconclusive.";
  return `<div class="stage-note">Each coating has one oil simulation, shown with its own angle. Oil results are exploratory and are not compared with F8H2.${uns.length ? `<br>Not settled under the protocol rule: ${uns.join(", ")}` : ""}
    <button type="button" class="info" aria-label="The protocol rule" data-tip="${esc(tipText).replace(/&lt;br&gt;/g, "<br>")}">i</button></div>`;
}

// ---------- coating page: this coating vs F8H2, water or oil ----------
function chash(id, liquid = "water") { return `coat-${hid(id)}${liquid === "oil" ? "-oil" : ""}`; }
const vhash = (id) => chash(id);
const VSTATE = { mode: "both", fit: true, images: true, surface: false, spin: false, cut: 100 };
async function coating(v, h) {
  const liquid = h.endsWith("-oil") ? "oil" : "water";
  const id = unhid(liquid === "oil" ? h.slice(0, -4) : h) || "alk_c12_d46";
  const s = byId(id), F = byId("ref_f8h");
  const isRef = id === "ref_f8h";
  const other = isRef ? byId("alk_c12_d46") : F;
  const myTraj = trajName(liquid, id), otherTraj = trajName(liquid, other.id);
  const list = [...S.surfaces.filter((x) => x.family === "alkyl" && x.mean != null).sort((a, b) => scr(b).mean - scr(a).mean), byId("ref_f8h"), byId("ref_cf3")];
  const k = list.findIndex((x) => x.id === id), prev = list[(k - 1 + list.length) % list.length], next = list[(k + 1) % list.length];
  const a = angleFor(liquid, s), ao = angleFor(liquid, other);
  const pilot = liquid === "oil" && [myTraj, otherTraj].some((t) => t && S.trajectories[t].pilot);
  const noOil = liquid === "oil" && !myTraj && !["alk_c12_d46", "ref_f8h"].includes(id);
  const st = statusOf(s), rank = pfasFree().findIndex((x) => x.id === id) + 1;

  v.innerHTML = `<div class="coat">
    <header class="coat-head">
      <div class="coat-title">
        ${st ? `<span class="pill ${st.c}">${st.t}</span>` : ""}
        <h1>${esc(titleOf(s))}</h1>
        <span class="formula big">${formulaOf(s)} <em>· ${s.density} chains/nm²</em></span>
      </div>
      ${skeletal(s)}
      <div class="coat-stats">
        <div><b class="num">${s.mean != null ? f1(s.mean) + "°" : "–"}</b><span>Water contact angle${s.n ? `, average of ${s.n} simulations` : ""}</span></div>
        ${s.fresh ? `<div><b class="num">${f1(s.fresh.mean)}°</b><span>Average of ${s.fresh.n} new simulations run after selection</span></div>` : ""}
        ${!isRef && s.mean != null ? `<div><b class="num">${sgn(s.mean - F.mean)}°</b><span>Difference from F8H2</span></div>` : ""}
        ${rank ? `<div><b class="num">${rank}</b><span>Screening rank out of ${pfasFree().length}</span></div>` : ""}
      </div>
    </header>
    <div class="tabs" role="tablist">
      <a role="tab" href="#${chash(id, "water")}" aria-selected="${liquid === "water"}" class="w">Water</a>
      <a role="tab" href="#${chash(id, "oil")}" aria-selected="${liquid === "oil"}" class="o">Oil</a>
    </div>
    <div class="coat-main">
      <div class="stage" id="stageBox">
        <canvas id="molCanvas" aria-label="3D view of ${esc(titleOf(s))} and ${esc(titleOf(other))} with ${liquid}"></canvas>
        <div class="stage-labels" id="stageLabels"></div>
        <div class="loading" id="loading">Loading…</div>
        ${noOil ? `<div class="empty-oil"><b>No oil simulation for this coating.</b><span>Oil was simulated for a subset of coatings only.</span>
          <a class="btn" href="#${chash("alk_c12_d46", "oil")}">View oil on the C12 reference</a></div>` : ""}
        ${liquid === "oil" && !noOil ? oilNote(pilot, [[s, myTraj], [other, otherTraj]]) : ""}
        ${liquid === "water" && !myTraj ? `<div class="stage-note">No droplet frames are available for this coating, so only its chains are shown.</div>` : ""}
        <div class="timeline" id="timeline" hidden>
          <button type="button" class="play" id="play" aria-label="Play">${playIcon(true)}</button>
          <div class="tl"><span class="phase" id="phase">settling</span><input type="range" id="time" min="0" max="1000" value="1000" aria-label="Simulation time"></div>
          <span class="t num" id="tlabel"></span>
        </div>
      </div>
      <aside class="ctrl">
        <div class="ctrl-group">
          <span class="ctrl-k">Show</span>
          <div class="seg3" role="group" aria-label="Surfaces">
            <button type="button" data-m="both">Side by side</button>
            <button type="button" data-m="mine">${esc(shortOf(s))}</button>
            <button type="button" data-m="other">${esc(shortOf(other))}</button>
          </div>
        </div>
        <div class="ctrl-group">
          <label class="toggle" for="optSurface">Liquid as smooth surface <input type="checkbox" id="optSurface"></label>
          <label class="toggle" for="optAngle">Contact-angle fit <input type="checkbox" id="optAngle"></label>
          <label class="toggle" for="optImages">Periodic copies <input type="checkbox" id="optImages"></label>
          <label class="toggle" for="optSpin">Turntable <input type="checkbox" id="optSpin"></label>
        </div>
        <div class="ctrl-group">
          <span class="ctrl-k">Cutaway</span>
          <input type="range" id="cut" min="0" max="100" value="${VSTATE.cut}" aria-label="Cutaway depth">
        </div>
        <div class="ctrl-group">
          <span class="ctrl-k">Camera</span>
          <div class="cams"><button type="button" class="btn sm" id="camSide">Side (angle)</button><button type="button" class="btn sm" id="camPersp">Three-quarter</button></div>
        </div>
        <div class="legend3">
          <span><i style="background:#86c9ff"></i>water O</span>${liquid === "oil" ? `<span><i style="background:#f0b35a"></i>oil C</span>` : ""}
          <span><i style="background:#8592ab"></i>chain C</span><span><i style="background:#a6e36b"></i>F</span>
        </div>
        <div class="stepper"><a href="#${chash(prev.id, liquid)}">← ${esc(shortOf(prev))}</a><a href="#${chash(next.id, liquid)}">${esc(shortOf(next))} →</a></div>
      </aside>
    </div>
  </div>`;

  bindTips(v);
  // controls reflect the remembered state
  $("#optSurface", v).checked = VSTATE.surface;
  $("#optAngle", v).checked = VSTATE.fit && !pilot;
  $("#optImages", v).checked = VSTATE.images;
  $("#optSpin", v).checked = VSTATE.spin;
  const segBtns = [...v.querySelectorAll(".seg3 button")];
  const setSeg = () => segBtns.forEach((b) => b.setAttribute("aria-pressed", b.dataset.m === VSTATE.mode));
  setSeg();

  const sp = (stage = new Stage($("#molCanvas", v), { images: VSTATE.images ? 1 : 0 }));
  const load = (sid, t) => t ? getTraj(t) : liquid === "water" ? Promise.resolve(buildStructure(byId(sid).chain, byId(sid).density, byId(sid).n_fluoro)) : Promise.resolve(null);
  let sysMine = null, sysOther = null;
  try { [sysMine, sysOther] = await Promise.all([load(id, myTraj), load(other.id, otherTraj)]); } catch {}
  if (stage !== sp) return;
  if (noOil) { sysMine = null; sysOther = null; }
  const labelsEl = $("#stageLabels", v);
  let frac = 1, playing = false, last = 0, view = "side";
  const timeEl = $("#time", v), tl = $("#tlabel", v), playBtn = $("#play", v), phase = $("#phase", v);
  function build() {
    sp.clear();
    const pick = VSTATE.mode === "mine" ? [[sysMine, s, a]] : VSTATE.mode === "other" ? [[sysOther, other, ao]] : [[sysMine, s, a], [sysOther, other, ao]];
    const show = pick.filter(([x]) => x);
    const w = Math.max(...show.map(([x]) => x.meta.box[0]), 1);
    show.forEach(([x], i) => sp.add(x, { offsetX: show.length === 2 ? (i ? 1 : -1) * (w / 2 + 6) : 0 }));
    labelsEl.innerHTML = show.map(([, ss, aa]) => `<div class="slabel ${ss.pfas ? "f" : "w"}"><span>${esc(shortOf(ss))}</span><b class="num">${aa ? f1(aa.mean) + "°" : ""}</b></div>`).join("");
    sp.setImages(VSTATE.images ? 1 : 0);
    sp.setCut(VSTATE.cut / 100);
    sp.setSurface(VSTATE.surface);
    sp.drawAngles($("#optAngle", v).checked);
    sp.frameView(sp.systems.every((e) => e.sys.static) ? "persp" : view);
    apply();
    const tlSys = timeline();
    $("#timeline", v).hidden = !tlSys;
    $("#loading", v).hidden = true;
  }
  const timeline = () => sp.systems.map((e) => e.sys).filter((x) => !x.static && x.frames > 2).sort((p, q) => q.frames - p.frames)[0];
  function apply() {
    for (const e of sp.systems) if (!e.sys.static) sp.setPositions(e, frac * (e.sys.frames - 1));
    const t = timeline();
    if (!t) return;
    const ps = t.meta.times_ps[Math.round(frac * (t.frames - 1))];
    tl.textContent = `${Math.round(ps)} ps`;
    phase.textContent = ps < t.meta.t_equil_ps ? "settling" : "measuring the angle";
  }
  build();
  // play the droplet settling from the start as soon as the page opens
  if (timeline() && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    frac = 0; playing = true; last = performance.now(); playBtn.innerHTML = playIcon(false); playBtn.setAttribute("aria-label", "Pause"); apply();
  }
  const lab = () => [...labelsEl.children];
  sp.onTick = (t) => {
    if (playing) {
      frac += (Math.min(t - last, 100) / 1000) / 8;
      if (frac >= 1) { frac = 1; playing = false; playBtn.innerHTML = playIcon(true); playBtn.setAttribute("aria-label", "Play"); }
      apply(); timeEl.value = frac * 1000;
    }
    last = t;
    const L = lab();
    sp.systems.forEach((e, i) => {
      if (!L[i]) return;
      const m = e.sys.meta, top = m.angle ? m.angle.centre_z + m.angle.radius + 10 : 34;
      const p = sp.project(e.offsetX + (m.angle ? m.angle.centre_x : 0), top, 0);
      L[i].style.transform = `translate(${p.x}px, ${p.y}px) translate(-50%, -100%)`;
    });
  };
  playBtn.addEventListener("click", () => {
    if (!playing && frac >= 1) frac = 0;
    playing = !playing; playBtn.innerHTML = playIcon(!playing);
    playBtn.setAttribute("aria-label", playing ? "Pause" : "Play");
  });
  timeEl.addEventListener("input", () => { playing = false; playBtn.innerHTML = playIcon(true); frac = timeEl.value / 1000; apply(); });
  segBtns.forEach((b) => b.addEventListener("click", () => { VSTATE.mode = b.dataset.m; setSeg(); build(); }));
  $("#optSurface", v).addEventListener("change", (e) => { VSTATE.surface = e.target.checked; sp.setSurface(VSTATE.surface); });
  $("#optAngle", v).addEventListener("change", (e) => { VSTATE.fit = e.target.checked; sp.drawAngles(VSTATE.fit); });
  $("#optImages", v).addEventListener("change", (e) => { VSTATE.images = e.target.checked; sp.setImages(VSTATE.images ? 1 : 0); sp.setCut(VSTATE.cut / 100); sp.drawAngles($("#optAngle", v).checked); });
  const spin = (on) => { sp.controls.autoRotate = on; sp.controls.autoRotateSpeed = 0.8; };
  spin(VSTATE.spin);
  $("#optSpin", v).addEventListener("change", (e) => { VSTATE.spin = e.target.checked; spin(VSTATE.spin); });
  $("#cut", v).addEventListener("input", (e) => { VSTATE.cut = +e.target.value; sp.setCut(VSTATE.cut / 100); });
  $("#camSide", v).addEventListener("click", () => { view = "side"; sp.frameView("side"); });
  $("#camPersp", v).addEventListener("click", () => { view = "persp"; sp.frameView("persp"); });
}
const playIcon = (play) => play
  ? `<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true"><path d="M4 2.5v11l9-5.5z"/></svg>`
  : `<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true"><path d="M4 2h3v12H4zM9 2h3v12H9z"/></svg>`;

// ---------- design-map tiles (Results page) ----------
function chainGlyph(chain, density, fluoro) {
  const n = Math.round(density * 1.4), h = 4 + chain * 1.1;
  let p = "";
  for (let i = 0; i < n; i++) {
    const x = 3 + (i * 24) / Math.max(1, n - 1);
    p += `<line x1="${x}" y1="24" x2="${x}" y2="${24 - h}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>`;
    if (fluoro) p += `<line x1="${x}" y1="${24 - h}" x2="${x}" y2="${24 - h + Math.min(h, fluoro * 1.1 + 1)}" stroke="var(--fluor)" stroke-width="2.2" stroke-linecap="round"/>`;
  }
  return `<svg class="glyph" viewBox="0 0 30 24" aria-hidden="true">${p}</svg>`;
}
function tileHtml(s, i) {
  if (s.mean == null)
    return `<div class="tile empty" style="--i:${i}" aria-label="${esc(shortOf(s))}: no result"><span class="d">${esc(shortOf(s))}</span><span class="d">set-up failure</span></div>`;
  const v = scr(s), col = rampColor(v.mean), d = v.mean - f8h().mean;
  const fg = col.dark ? "#04101e" : "var(--ink)", sub = col.dark ? "rgba(4,16,30,.7)" : "var(--muted)";
  return `<a class="tile" href="#${vhash(s.id)}" style="--i:${i};background:${col.css};color:${fg}"
    data-tip="<b>${esc(nameOf(s))}</b>, ${s.density} chains/nm²<br>Screening average ${f1(v.mean)}° from ${v.n} simulations<br>${f1(Math.abs(d))}° ${d < 0 ? "below" : "above"} F8H2<br><span class=m>Click to compare with F8H2 in 3D</span>">
    <span class="d" style="color:${sub}">${esc(shortOf(s))}</span>
    <span class="ang">${f1(v.mean)}°</span>
    <span class="d" style="color:${sub}">${sgn(d)}${s.finalist ? " · finalist" : ""}${s.id === "alk_c12_d46" ? " · ref" : ""}</span>
    ${chainGlyph(s.chain, s.density, 0)}
  </a>`;
}
function matrixHtml() {
  const chains = [6, 8, 10, 12, 14, 16, 18], dens = [4.6, 3.5, 2.5];
  let h = `<div class="matrix"><div class="axis-corner">Chains per nm² ↓<br>Carbon atoms →</div>${chains.map((c) => `<div class="axis-t">C${c}</div>`).join("")}`;
  let i = 0;
  for (const d of dens) {
    h += `<div class="axis-l">${d}</div>`;
    for (const c of chains) {
      const s = S.surfaces.find((x) => x.family === "alkyl" && x.chain === c && x.density === d);
      h += s ? tileHtml(s, i++) : `<div></div>`;
    }
  }
  return h + `</div>`;
}
function scaleHtml() {
  const lo = 128, hi = 135.5, F = f8h().mean;
  return `<div class="scale"><span>${lo}°</span><span class="bar" style="background:${rampCss()}">
    <span class="tick" style="left:calc(${((F - lo) / (hi - lo)) * 100}% - 1px)" title="F8H2"></span></span><span>${hi}°</span>
    <span style="color:var(--fluor)">▏F8H2 ${f1(F)}°</span></div>`;
}
// ---------- results ----------
function results(v) {
  const SECS = [["results-water", "Water"], ["results-map", "Design map"], ["results-oil", "Model check"], ["results-why", "Why"], ["results-checks", "Agents"]];
  v.innerHTML = `<div class="page">
    <div class="page-head"><span class="eyebrow">Results</span><h1>Conclusions from the simulations</h1></div>
    <nav class="secnav" aria-label="Result sections">${SECS.map(([id, n]) => `<a href="#${id}" data-sec="${id}">${n}</a>`).join("")}</nav>
    <section class="rsec" id="results-water"></section>
    <section class="rsec" id="results-map"></section>
    <section class="rsec" id="results-oil"></section>
    <section class="rsec" id="results-why"></section>
    <section class="rsec" id="results-checks"></section>
  </div>`;
  rankingSec($("#results-water", v));
  mapSec($("#results-map", v));
  expSec($("#results-oil", v));
  densitySec($("#results-why", v));
  checksSec($("#results-checks", v));
  bindTips(v);
  // section menu: smooth scroll, highlight the section in view
  const links = [...v.querySelectorAll(".secnav a")];
  links.forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); $(`#${a.dataset.sec}`, v).scrollIntoView({ behavior: "smooth" }); }));
  const io = new IntersectionObserver((es) => es.forEach((e) => {
    if (e.isIntersecting) links.forEach((a) => a.classList.toggle("on", a.dataset.sec === e.target.id));
  }), { rootMargin: "-40% 0px -55% 0px" });
  SECS.forEach(([id]) => io.observe($(`#${id}`, v)));
  let want = null;
  try { want = sessionStorage.getItem("ff-anchor"); sessionStorage.removeItem("ff-anchor"); } catch {}
  if (want) requestAnimationFrame(() => $(`#${want}`, v)?.scrollIntoView({ behavior: "smooth" }));
}
// section pieces: short title + one-line description; points under the chart; a one-line conclusion
const secHead = (eyebrow, title, desc) => `<header><span class="eyebrow">${eyebrow}</span><h2>${title}</h2>${desc ? `<p>${desc}</p>` : ""}</header>`;
const takeaways = (items, verdict) => `<ul class="points">${items.map((t) => `<li>${t}</li>`).join("")}</ul>
  ${verdict ? `<p class="verdict"><span>Conclusion</span>${verdict}</p>` : ""}`;
function table(head, rows) {
  return `<details><summary>Table</summary><div style="overflow-x:auto"><table><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</table></div></details>`;
}
function rankingSec(el) {
  const rows = S.surfaces.filter((s) => s.mean != null && s.id !== "ref_f8h").map((s) => ({ ...s, ...scr(s), fresh: s.fresh })).sort((a, b) => b.mean - a.mean);
  const F = f8h(), lo = 118, hi = 146, W = 760, rh = 24, top = 30, left = 150, right = 24;
  const H2 = top + rows.length * rh + 34, x = (a) => left + ((a - lo) / (hi - lo)) * (W - left - right);
  const cx = (a) => Math.max(left, Math.min(W - right, x(a)));
  let g = `<rect x="${x(F.ci[0])}" y="${top - 8}" width="${x(F.ci[1]) - x(F.ci[0])}" height="${rows.length * rh + 8}" fill="var(--fluor)" opacity=".1" rx="4"/>
    <line x1="${x(F.mean)}" x2="${x(F.mean)}" y1="${top - 12}" y2="${top + rows.length * rh}" stroke="var(--fluor)" stroke-width="2"/>
    <text x="${x(F.mean)}" y="${top - 16}" text-anchor="middle" style="fill:var(--fluor)">F8H2 ${f1(F.mean)}°</text>`;
  for (let t = 120; t <= 145; t += 5) g += `<line x1="${x(t)}" x2="${x(t)}" y1="${top - 4}" y2="${top + rows.length * rh}" stroke="var(--line)"/><text x="${x(t)}" y="${H2 - 10}" text-anchor="middle">${t}°</text>`;
  rows.forEach((s, i) => {
    const y = top + i * rh + rh / 2, c = s.pfas ? "var(--fluor)" : "var(--water)";
    const clipped = s.ci[0] < lo || s.ci[1] > hi;
    g += `<g class="row" data-d="${s.pfas ? "ref" : s.density}"><text class="lbl" x="${left - 12}" y="${y + 4}" text-anchor="end">${esc(s.pfas ? nameOf(s) : `C${s.chain} · ${s.density}/nm²`)}${s.id === "alk_c12_d46" ? " (ref)" : ""}</text>
      <line x1="${cx(s.ci[0])}" x2="${cx(s.ci[1])}" y1="${y}" y2="${y}" stroke="${c}" stroke-width="2" stroke-linecap="round" opacity="${clipped ? 0.5 : 0.85}"/>
      <circle cx="${x(s.mean)}" cy="${y}" r="${s.finalist ? 6 : 4.5}" fill="${c}" stroke="var(--bg)" stroke-width="2"/>
      ${s.finalist ? `<circle cx="${x(s.mean)}" cy="${y}" r="10" fill="none" stroke="var(--mark)" stroke-width="1.5"/>` : ""}
      ${s.fresh ? `<g class="fresh"><line x1="${x(s.fresh.mean)}" x2="${x(s.mean) - 10}" y1="${y}" y2="${y}" stroke="var(--mark)" stroke-dasharray="2 3"/><circle cx="${x(s.fresh.mean)}" cy="${y}" r="5" fill="var(--bg)" stroke="var(--mark)" stroke-width="2"/></g>` : ""}
      <rect class="hit" x="0" y="${y - rh / 2}" width="${W}" height="${rh}" data-tip="<b>${esc(nameOf(s))}</b>, ${s.density} chains/nm²<br>Screening average ${f1(s.mean)}° from ${s.n} simulations<br><span class=m>${f1(Math.abs(s.mean - F.mean))}° ${s.mean < F.mean ? "below" : "above"} F8H2${s.finalist ? `<br>Finalist. ${f1(s.fresh.mean)}° on ${s.fresh.n} new simulations` : ""}</span>" onclick="location.hash='${vhash(s.id)}'"/></g>`;
  });
  const H = S.headline, ch3 = S.references.ch3;
  const verdict = H.stage === "stage2"
    ? `None of the fluorine-free coatings matched F8H2 under the planned analysis. Adjusting chain length and packing density alone does not reach fluorinated water repellency in this model, although the size of the gap depends on how the surface is defined.`
    : `No fluorine-free coating was shown to match F8H2.`;
  el.innerHTML = `${secHead("Water", "Fluorine-free coatings fall short of F8H2", "Water contact angle for every coating. A higher angle means a more water-repellent surface.")}
    <div class="controls">
      <div class="seg" role="group" aria-label="Packing density">${["all", "2.5", "3.5", "4.6"].map((d, i) => `<button type="button" data-d="${d}" aria-pressed="${i === 0}">${d === "all" ? "All" : d + "/nm²"}</button>`).join("")}</div>
      <button type="button" class="toggle" id="freshT" aria-pressed="true"><i></i>New simulations</button>
    </div>
    <div class="legend"><span><i style="background:var(--water)"></i>fluorine-free</span><span><i style="background:var(--fluor)"></i>fluorinated</span><span><i style="border:1.5px solid var(--mark);background:none"></i>finalist</span><span><i style="border:2px solid var(--mark);background:var(--bg)"></i>finalist, new simulations</span></div>
    <div class="card chart" id="rankChart"><svg viewBox="0 0 ${W} ${H2}" role="img" aria-label="Ranking of water contact angles">${g}</svg></div>
    <p class="note scroll-hint">Swipe the chart sideways to see all of it.</p>
    ${takeaways([
      "Each dot is the average of three screening simulations, and the line through it shows the 95% confidence interval.",
      "The green band marks the fluorinated reference, F8H2.",
      `The three highest-scoring coatings were selected as finalists and simulated again with new starting conditions. On those new simulations they fell to about ${Math.round(ch3.mean)}°, the level of a plain hydrocarbon surface, which shows that much of their early lead was chance.`,
      S.plane ? "The result depends on where the surface is defined. Measured from the tips of the chains, as planned, all three finalists fall below F8H2. Measured from where the water begins, one finalist comes out above it. F8H2 outperforms the plain hydrocarbon surface under both definitions." : "",
    ].filter(Boolean), verdict)}
    ${table(["Coating", "Screening average °", "95% confidence interval", "Simulations", "New simulations °"], rows.map((s) => [esc(nameOf(s)) + ` ${s.density}`, f1(s.mean), `${f1(s.ci[0])}–${f1(s.ci[1])}`, s.n, s.fresh ? `${f1(s.fresh.mean)} (n=${s.fresh.n})` : ""]))}`;
  const chart = $("#rankChart", el);
  el.querySelectorAll(".seg button").forEach((b) => b.addEventListener("click", () => {
    el.querySelectorAll(".seg button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    chart.querySelectorAll(".row").forEach((r) => r.classList.toggle("dim", b.dataset.d !== "all" && r.dataset.d !== b.dataset.d && r.dataset.d !== "ref"));
  }));
  $("#freshT", el).addEventListener("click", (e) => {
    const on = e.currentTarget.getAttribute("aria-pressed") !== "true";
    e.currentTarget.setAttribute("aria-pressed", on);
    chart.classList.toggle("no-fresh", !on);
  });
}
function mapSec(el) {
  const t = S.trends || {};
  const pc = t["per carbon"], pd = t["per chain/nm2"];
  el.innerHTML = `${secHead("Design map", "Packing density matters more than chain length", "The screening results arranged by chain length and packing density.")}
    <div class="matrix-wrap">${matrixHtml()}</div>${scaleHtml()}
    ${takeaways([
      "Brighter tiles indicate higher contact angles. Select a tile to view that coating in 3D.",
      pd ? `Looser packing gives higher angles. Each additional chain per square nanometre lowers the angle by about ${f1(Math.abs(pd.estimate))}°.` : "",
      "Chain length has almost no effect.",
    ].filter(Boolean), "Loosely packed coatings performed best, which is the opposite of what is observed for real monolayers. The trend holds under both surface definitions, but its size depends on the definition, so it is treated as exploratory.")}`;
}
function expSec(el) {
  const E = S.experiment, R = S.references, O = S.oil;
  const panel = (rows, lo, hi, step, label) => {
    const W = 520, rh = 44, top = 18, left = 96, right = 34, H = top + rows.length * rh + 30;
    const x = (a) => left + ((a - lo) / (hi - lo)) * (W - left - right);
    let g = "";
    for (let t = lo; t <= hi; t += step) g += `<line x1="${x(t)}" x2="${x(t)}" y1="${top - 6}" y2="${top + rows.length * rh}" stroke="var(--line)"/><text x="${x(t)}" y="${H - 8}" text-anchor="middle">${t}°</text>`;
    rows.forEach((r, i) => {
      const y = top + i * rh + rh / 2;
      g += `<text class="lbl" x="${left - 12}" y="${y + 4}" text-anchor="end">${r.name}</text>
        <rect x="${(x(r.exp[0]) + x(r.exp[1])) / 2 - Math.max(x(r.exp[1]) - x(r.exp[0]) + 6, 14) / 2}" y="${y - 9}" width="${Math.max(x(r.exp[1]) - x(r.exp[0]) + 6, 14)}" height="18" rx="5" fill="none" stroke="var(--ink)" stroke-width="1.5" opacity=".7"/>`;
      if (r.before != null) g += `<line x1="${x(r.before)}" x2="${x(r.model)}" y1="${y}" y2="${y}" stroke="var(--faint)" stroke-dasharray="3 3"/><circle cx="${x(r.before)}" cy="${y}" r="5" fill="var(--bg)" stroke="var(--faint)" stroke-width="2"/>`;
      if (r.ci) g += `<line x1="${x(r.ci[0])}" x2="${x(r.ci[1])}" y1="${y}" y2="${y}" stroke="${r.color}" stroke-width="2"/>`;
      g += `<circle cx="${x(r.model)}" cy="${y}" r="6" fill="${r.color}" stroke="var(--bg)" stroke-width="2"/>
        <rect class="hit" x="0" y="${y - rh / 2}" width="${W}" height="${rh}" data-tip="<b>${r.name}</b><br>model ${f1(r.model)}°${r.before != null ? ` <span class=m>(before correction ${f1(r.before)}°)</span>` : ""}<br>experiment ${r.exp[0]}${r.exp[1] !== r.exp[0] ? "–" + r.exp[1] : ""}°"/>`;
    });
    return `<div class="card"><h3>${label}</h3><div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${label}">${g}</svg></div></div>`;
  };
  const water = [
    { name: "CH3", model: R.ch3.mean, ci: R.ch3.ci, exp: E.water.ch3, color: "var(--water)" },
    { name: "CF3-cap", model: R.cf3.mean, ci: R.cf3.ci, exp: E.water.cf3, color: "var(--fluor)" },
    { name: "F8H2", model: R.f8h.mean, ci: R.f8h.ci, exp: E.water.f8h, color: "var(--fluor)" }];
  const oil = [
    { name: "CH3", model: O.ch3, before: O.before.ch3, exp: E.oil.ch3, color: "var(--oil)" },
    { name: "F8H2", model: O.f8h, before: O.before.f8h, exp: E.oil.f8h, color: "var(--oil)" }];
  el.innerHTML = `${secHead("Model check", "The model agrees with experiment in relative terms", "Reference surfaces compared with contact angles measured in the laboratory.")}
    <div class="legend"><span><i style="background:var(--water)"></i>model, fluorine-free</span><span><i style="background:var(--fluor)"></i>model, fluorinated</span><span><i style="background:var(--oil)"></i>model, oil</span><span><i style="border:1.5px solid var(--faint);background:none"></i>oil before correction</span><span><i style="border:1.5px solid var(--ink);border-radius:3px;background:none"></i>experiment</span></div>
    <div class="grid2">${panel(water, 100, 140, 10, "Water")}${panel(oil, 40, 90, 10, "Hexadecane (oil)")}</div>
    ${takeaways([
      "Outlined boxes show laboratory measurements and dots show simulation results.",
      "Simulated water angles are about 15° higher than measured values on every surface, so only differences between surfaces are interpreted.",
      "F8H2 repels water more than the hydrocarbon reference, in agreement with experiment. The CF3-capped surface appears in the wrong order, so it is not used as a reference.",
      "With oil, the uncorrected model placed F8H2 below the hydrocarbon reference. A published correction to the attraction between fluorine and hydrocarbon atoms restored the experimental order.",
    ], "The model is reliable for comparing surfaces in water. A larger oil comparison was inconclusive because oil droplets fluctuate more than the settling criterion allows.")}
    ${table(["Liquid", "Surface", "Simulation °", "Experiment °"], [...water.map((r) => ["water", r.name, f1(r.model), r.exp.join("–")]), ...oil.map((r) => ["oil", r.name, f1(r.model), r.exp.join("–")])])}`;
}
function densitySec(el) {
  const D = S.density;
  if (!D || !D.z) { el.hidden = true; return; }
  const W = 760, H = 300, l = 48, r = 20, t = 16, b = 36;
  const zlo = D.z[0], zhi = D.z[D.z.length - 1], ymax = 1.6;
  const x = (z) => l + ((z - zlo) / (zhi - zlo)) * (W - l - r), y = (v) => t + (1 - v / ymax) * (H - t - b);
  const lines = [["ch3", "var(--water)", "", "CH3 reference"], ["f8h", "var(--fluor)", "", "F8H2"], ["cf3", "var(--fluor)", "5 4", "CF3-cap"]];
  let g = "";
  for (let v = 0; v <= 1.5; v += 0.5) g += `<line x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${l - 8}" y="${y(v) + 4}" text-anchor="end">${v.toFixed(1)}</text>`;
  for (let z = Math.ceil(zlo / 2) * 2; z <= zhi; z += 4) g += `<text x="${x(z)}" y="${H - 12}" text-anchor="middle">${z} Å</text>`;
  g += `<line x1="${l}" x2="${W - r}" y1="${y(1)}" y2="${y(1)}" stroke="var(--line-strong)" stroke-dasharray="2 4"/><text x="${W - r}" y="${y(1) - 6}" text-anchor="end">bulk water</text>`;
  for (const [k, c, dash] of lines) {
    const p = D[k];
    if (!p) continue;
    g += `<polyline fill="none" stroke="${c}" stroke-width="2" ${dash ? `stroke-dasharray="${dash}"` : ""} stroke-linejoin="round" points="${D.z.map((z, i) => `${x(z).toFixed(1)},${y(p.water[i]).toFixed(1)}`).join(" ")}"/>`;
  }
  g += `<line id="dx" x1="0" x2="0" y1="${t}" y2="${H - b}" stroke="var(--muted)" opacity="0"/><rect class="hit" id="dhit" x="${l}" y="${t}" width="${W - l - r}" height="${H - t - b}"/>`;
  const gap = (D.f8h.half_bulk_A - D.ch3.half_bulk_A);
  const pk = (k) => D[k] && D[k].first_peak;
  el.innerHTML = `${secHead("Why", "Water stays farther from fluorinated surfaces", "Water density at each height above the coating, averaged over five simulations per surface.")}
    <div class="legend">${lines.map(([, c, dash, n]) => `<span><i style="background:${dash ? "none" : c};${dash ? `border:1.5px dashed ${c}` : ""}"></i>${n}</span>`).join("")}</div>
    <div class="card chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Water density profiles">${g}</svg></div>
    ${takeaways([
      "A value of 1.0 equals the density of bulk water. Hover over the chart to read individual values.",
      `On F8H2, water reaches half its bulk density about ${gap.toFixed(1)} Å farther from the surface than on the hydrocarbon reference.`,
      pk("f8h") && pk("ch3") ? "The first layer of water next to F8H2 is also less dense." : "",
    ].filter(Boolean), "Fluorinated surfaces hold water less tightly, which explains their higher contact angle.")}`;
  const svg = el.querySelector("svg"), hit = el.querySelector("#dhit"), cross = el.querySelector("#dx");
  hit.addEventListener("pointermove", (e) => {
    const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
    const p = pt.matrixTransform(svg.getScreenCTM().inverse());
    const z = zlo + ((p.x - l) / (W - l - r)) * (zhi - zlo);
    let i = 0; D.z.forEach((zz, k) => { if (Math.abs(zz - z) < Math.abs(D.z[i] - z)) i = k; });
    cross.setAttribute("x1", x(D.z[i])); cross.setAttribute("x2", x(D.z[i])); cross.setAttribute("opacity", 1);
    showTip(e, `<b>${D.z[i]} Å</b>${lines.map(([k, , , n]) => D[k] ? `<br>${n}: ${D[k].water[i].toFixed(2)}` : "").join("")}`);
  });
  hit.addEventListener("pointerleave", () => { cross.setAttribute("opacity", 0); hideTip(); });
}
function checksSec(el) {
  const V = S.verification, nf = V.n_faults, nc = V.n_controls;
  const rows = [["checks", "Recorded checks only"], ["judge", "+ Judge alone"], ["prosecutor", "+ Prosecutor alone"], ["full", "+ Prosecutor + Judge"]].filter(([k]) => V.setups[k]);
  const W = 760, rh = 46, l = 190, r = 60, t = 10, H = t + rows.length * rh + 30, x = (k) => l + (k / nf) * (W - l - r);
  let g = "";
  for (let k = 0; k <= nf; k += nf > 12 ? 4 : 2) g += `<line x1="${x(k)}" x2="${x(k)}" y1="${t}" y2="${t + rows.length * rh}" stroke="var(--line)"/><text x="${x(k)}" y="${H - 8}" text-anchor="middle">${k}</text>`;
  rows.forEach(([k, n], i) => {
    const s = V.setups[k], caught = Math.round(s.detection_rate * nf), y = t + i * rh + rh / 2;
    g += `<text class="lbl" x="${l - 12}" y="${y + 4}" text-anchor="end">${n}</text>
      <rect x="${l}" y="${y - 9}" width="${Math.max(0, x(caught) - l - 2)}" height="18" rx="4" fill="${caught === nf ? "var(--fluor)" : "var(--carbon)"}"/>
      <text class="lbl" x="${x(caught) + 8}" y="${y + 4}">${caught}/${nf}</text>
      <rect class="hit" x="0" y="${y - rh / 2}" width="${W}" height="${rh}" data-tip="<b>${n}</b><br>faults caught ${caught}/${nf}<br>clean runs rejected ${Math.round(s.false_rejection_rate * nc)}/${nc}"/>`;
  });
  const A = S.agents || {}, sc = A.scientist || {}, b3 = sc.B3, b5 = sc.B5;
  const chk = Math.round(V.setups.checks.detection_rate * nf);
  el.innerHTML = `${secHead("Agents", "What the AI agents contributed", "Five agents shared the work. The Scientist proposed simulations, the Engineer diagnosed failed runs, the Prosecutor and the Judge reviewed results, and the Reporter wrote the summaries. Each agent was evaluated on tasks with known answers.")}
    <h3 class="sub-h">Reviewing results</h3>
    <div class="card chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Faults caught per set-up">${g}</svg></div>
    <p class="note scroll-hint">Swipe the chart sideways to see all of it.</p>
    ${takeaways([
      `The test contained ${nf} deliberately faulty results mixed with ${nc} correct ones. Each bar shows how many faults each review setup caught.`,
      `The automatic checks caught ${chk === 1 ? "only one" : chk}. Either AI reviewer on its own caught all of them without rejecting any correct result.`,
      "Using both reviewers together gave no further improvement on this test.",
    ])}
    <h3 class="sub-h">The other agents</h3>
    <div class="chips">
      ${b3 ? `<div class="chip"><b>Scientist: worse than random</b><span>Its choices followed the textbook expectation that denser coatings perform better, which this model contradicts.</span></div>` : ""}
      ${A.engineer ? `<div class="chip"><b>Engineer: reliable</b><span>It chose a safe and appropriate action for every failed simulation in its test${A.engineer.unsafe ? "" : " and never took an unsafe action"}.</span></div>` : ""}
      ${A.reporter ? `<div class="chip"><b>Reporter: reliable</b><span>Every summary passed the integrity rules. All numbers are computed by code, not written by the agent.</span></div>` : ""}
    </div>
    ${liveHtml()}
    <p class="verdict"><span>Conclusion</span>AI review provides a useful safety net, with an occasional false alarm. AI selection of simulations did not outperform chance in this study.</p>
    <p class="note links"><a href="${REPO}/blob/main/docs/agent-evaluation.md" target="_blank" rel="noopener">Full agent evaluation ↗</a><a href="${REPO}/blob/main/docs/agents.md" target="_blank" rel="noopener">Rules each agent must follow ↗</a></p>`;
}

// the live round: agents proposing, reviewing, triaging and reporting on real cluster runs
function liveHtml() {
  const L = S.live;
  if (!L) return "";
  const c = L.counts, F = f8h();
  return `<h3 class="sub-h" id="results-live">A real research round</h3>
    ${takeaways([
      "The Scientist proposed five new coatings outside the original grid, and each was simulated three times.",
      `${c.n_accepted} of the ${c.n_items} simulations were accepted. One coating crashed in every run, one run failed the automatic checks, and the reviewer flagged one more for a rerun.`,
      "That flag was a false alarm. The run was verified by hand against its raw data, and the reviewer’s decision was kept as recorded.",
      "The Engineer correctly identified the crashes as a setup problem rather than a random failure.",
      "None of the new coatings matched F8H2. These are early screening results, which tended to overestimate performance in the main study.",
    ])}
    ${table(["Coating proposed by the Scientist", "Average angle °", "Accepted simulations"],
      L.rows.map((r) => [esc(r.label), f1(r.mean), r.n]))}`;
}

// ---------- about ----------
const STEPS = [
  ["1 · Build", "Coatings", [
    "Fluorine-free chains of 6 to 18 carbon atoms, packed at three different densities.",
    "Two fluorinated references, the F8H2 fluorotelomer and a chain capped with a CF3 group.",
    "Every atom is described by the OPLS-AA force field, with L-OPLS parameters for the hydrocarbon segments."]],
  ["2 · Simulate", "GPU molecular dynamics", [
    "A droplet of 3,000 water molecules settles on each coating at room temperature.",
    "Simulations run in LAMMPS on GPUs at the USC Center for Advanced Research Computing.",
    "Up to 36 simulations run in parallel through Slurm job arrays."]],
  ["3 · Check", "Automatic checks and AI review", [
    "Automatic checks verify the temperature, the settling of the droplet and the quality of the angle fit.",
    "A Prosecutor agent raises objections backed by evidence, and a Judge agent accepts, rejects or reruns each result.",
    "In a controlled test, the AI reviewer caught every planted fault."]],
  ["4 · Compare", "Statistics", [
    "The contact angle is fitted to the shape of the settled droplet.",
    "Each coating is simulated several times from different starting conditions.",
    "All comparisons and pass criteria were fixed before any results were available."]],
];
const TERMS = [
  ["Contact angle", "The angle at which a droplet meets a surface. A higher angle means the surface repels water more strongly."],
  ["F8H2", "A typical fluorinated coating chain, used as the standard that a replacement must reach."],
  ["CH3 reference", "A plain hydrocarbon coating that represents a surface without fluorine."],
  ["Seed", "One independent simulation started from different random conditions. Several seeds give an average and a confidence interval."],
  ["Screening", "The first stage, in which all 20 fluorine-free coatings were simulated three times each."],
  ["Finalist", "One of the three coatings with the highest screening angle. Finalists received additional simulations and a formal comparison with F8H2."],
  ["Winner’s curse", "Choosing the best few out of many favours results that were partly lucky. New simulations that played no part in the choice show the true level."],
  ["Resolved", "A difference whose 95% confidence interval excludes zero. Otherwise the data cannot distinguish the two surfaces."],
  ["Pre-registered", "Comparisons and pass criteria that were written down and locked before the results existed, so they could not be adjusted to fit the data."],
];
function about(v) {
  v.innerHTML = `<div class="page about">
    <div class="about-grid">
      <div style="display:grid;gap:18px">
        <span class="eyebrow">About</span>
        <h1>Water repellency without forever chemicals</h1>
        <p>Raincoats, non-stick cookware and food packaging resist water and grease because of PFAS, chains of carbon and fluorine. The carbon and fluorine bond that makes them effective also makes them extremely persistent. They accumulate in water, soil and the human body, and regulators have begun to restrict them.</p>
        <p><b>ForeverFree searches for a replacement.</b> Atom-level molecular simulations test whether fluorine-free hydrocarbon coatings can repel water as well as a fluorinated one. A team of AI agents runs and checks the search, and the agents themselves are evaluated.</p>
      </div>
      ${aboutFigure()}
    </div>
    <section class="rsec" style="margin-top:48px">
      <header><h2>How it works</h2><p>Select a step to expand it.</p></header>
      <div class="steps">${STEPS.map(([n, t, pts]) => `
        <details class="step">
          <summary><span class="n">${n}</span><h3>${t}</h3><span class="plus" aria-hidden="true"></span></summary>
          <ul>${pts.map((p) => `<li>${p}</li>`).join("")}</ul>
        </details>`).join("")}</div>
    </section>
    <section class="rsec">
      <header><h2>Key terms</h2></header>
      <dl class="terms">${TERMS.map(([t, d]) => `<div><dt>${t}</dt><dd>${d}</dd></div>`).join("")}</dl>
    </section>
    <section class="rsec">
      <header><h2>Limits</h2></header>
      <div class="limits">
        <div><b>Flat surfaces</b>Real fabrics are rough and textured, while these coatings are perfectly flat.</div>
        <div><b>Idealised anchoring</b>Chains are fixed on a regular grid, similar to thiols on gold, rather than on a real material.</div>
        <div><b>Offset angles</b>Simulated water angles are about 15° higher than measured values, so only differences are interpreted.</div>
        <div><b>Static angle only</b>Sliding, wear and washing were not simulated.</div>
        <div><b>One chemical family</b>All candidates are straight hydrocarbon chains. Silicones and branched chains were not tested.</div>
        <div><b>Surface definition</b>The angle shifts by about 3° for every ångström the surface is moved. Under an alternative definition, one finalist comes out above F8H2.</div>
        <div><b>Failed simulations</b>The two most loosely packed coatings crashed in every run without an error message and have no result.</div>
      </div>
    </section>
    <div class="footer"><span>CSCI 596 · Scientific Computing and Visualization · USC</span><a href="${REPO}" target="_blank" rel="noopener">Code on GitHub ↗</a></div>
  </div>`;
}
function aboutFigure() {
  let chains = "";
  for (let i = 0; i < 17; i++) {
    const x = 30 + i * 22, fl = i >= 9;
    chains += `<path d="M${x} 250 ${[...Array(7)].map((_, k) => `L${x + (k % 2 ? 4 : -4)} ${244 - k * 10}`).join(" ")}" stroke="${fl ? "#a6e36b" : "#9aa7bd"}" stroke-width="3" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`;
  }
  return `<svg viewBox="0 0 420 270" width="100%" role="img" aria-label="Schematic: water droplet on hydrocarbon (grey) and fluorinated (green) chains">
    <path d="M110 186 A70 70 0 1 1 222 186 Z" fill="#7cc4ff" opacity=".85"/>
    <path d="M222 186 l26 -34" stroke="#ffd88a" stroke-width="2"/>
    <path d="M242 186 A20 20 0 0 0 234 170" stroke="#ffd88a" stroke-width="2" fill="none"/>
    <text x="252" y="172" fill="#ffd88a" font-family="IBM Plex Mono" font-size="13">θ</text>
    ${chains}
    <line x1="10" y1="252" x2="410" y2="252" stroke="rgba(150,176,216,.3)" stroke-width="2"/>
    <text x="30" y="268" fill="#94a3bc" font-family="IBM Plex Mono" font-size="11">hydrocarbon</text>
    <text x="300" y="268" fill="#a6e36b" font-family="IBM Plex Mono" font-size="11">fluorinated</text>
  </svg>`;
}

// links like #results-oil from the home page: open Results, then scroll there
function preRoute() {
  const h = location.hash.slice(1);
  if (h.startsWith("results-")) {
    try { sessionStorage.setItem("ff-anchor", h); } catch {}
    history.replaceState(null, "", "#results");
  }
}

async function boot() {
  try {
    S = await fetch(`${DATA}/site.json`).then((r) => r.json());
  } catch {
    $("#main").innerHTML = `<div class="page"><h2>Could not load the results data.</h2></div>`;
    return;
  }
  $("#back").addEventListener("click", goBack);
  preRoute();
  route();
  addEventListener("hashchange", () => { preRoute(); route(); });
}
boot();
