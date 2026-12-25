// The Station: write a program on one side, see what it makes on the other, with the equations and their numbers of this moment.
"use strict";
(NL => {
  const el = NL.el, button = NL.button, num = NL.num, clamp = NL.clamp;

  // -- charts of something that runs ---------------------------------------------------------------------
  const roomy = (w, h) => ({ x: 48, y: 16, w: Math.max(10, w - 62), h: Math.max(10, h - 40) });
  // Voltage of the first cells, or any variable by its number.
  NL.voltChart = (get, { variable = null, height = null, tall = true } = {}) => NL.chart((g, w, h, chart) => {
    const L = get(); if (!L) return; if (L.chart) { if (L.frames || L.tail) L.chart(g, w, h, chart); return; } const C = NL.C, b = chart.box = roomy(w, h), t1 = Math.max(L.window, L.time), t0 = t1 - L.window; let lo = 1e9, hi = -1e9; const rows = [];
    for (const u of L.watch) { const G = L.groupOf(u.cell), k = variable === null ? G.M.iv : variable; if (k >= u.x.length) continue; if (variable === null) { lo = Math.min(lo, G.M.range[0]); hi = Math.max(hi, G.M.range[1]); } const x = u.x[k]; for (let i = Math.max(0, x.length - 3000); i < x.length; i++) { if (x[i] < lo) lo = x[i]; if (x[i] > hi) hi = x[i]; } rows.push([u, x, G]); }
    if (!rows.length) return; if (hi - lo < 1e-6) { hi += 1; lo -= 1; } const pad = (hi - lo) * .06, [px, py] = NL.axes(g, b, [t0, t1], [lo - pad, hi + pad], { xlabel: "ms", ylabel: variable === null ? "mV" : rows[0][2].M.states[variable] });
    NL.clip(g, b, () => { for (const [u, x, G] of rows) { const q = L.net.groups.indexOf(G) % 4, own = u.cell === L.chosen; const many = rows.filter(r => r[2] === G).length > 1; const colour = L.cells <= 4 && L.net.groups.length === 1 ? NL.C[NL.hueOf(u.cell)] : NL.C[NL.hueOf(q)]; const stepz = Math.max(1, Math.floor(u.t.length / (b.w * 2.5))); g.globalAlpha = own || rows.length === 1 || !many ? 1 : .45; g.strokeStyle = colour; g.lineWidth = own ? 2 : 1.5; g.beginPath(); let up = true; for (let i = 0; i < u.t.length; i += 1) { if (u.t[i] < t0) continue; if (stepz > 1 && i % stepz && !(i && Math.abs(x[i] - x[i - 1]) > (hi - lo) * .04)) continue; const X = px(u.t[i]), Y = py(x[i]); if (up) g.moveTo(X, Y); else g.lineTo(X, Y); up = false; } g.stroke(); g.globalAlpha = 1; if (variable === null && own && G.resets && G.M.level) { const l = G.M.level(G.S.map(a => a[u.cell - G.from]), G.P.map(a => a[u.cell - G.from]))[0]; if (l > lo && l < hi) NL.line(g, [[b.x, py(l)], [b.x + b.w, py(l)]], C.edge, 1, [4, 4]); } } });
    if (rows.length > 1) { let x = b.x + 8; for (const [u, , G] of rows) { const name = L.name(u.cell), colour = L.cells <= 4 && L.net.groups.length === 1 ? NL.C[NL.hueOf(u.cell)] : NL.C[NL.hueOf(L.net.groups.indexOf(G) % 4)]; g.fillStyle = colour; g.fillRect(x, 6, 12, 3); g.textAlign = "left"; g.textBaseline = "middle"; g.fillStyle = C.ink; g.fillText(name, x + 17, 8); x += g.measureText(name).width + 34; if (x > b.x + b.w - 40) break; } }
  }, { tall, height, label: "Voltage over time" });
  // Every spike as a dot, and below it the rate of each group.
  NL.rasterChart = (get, { height = null, tall = true } = {}) => NL.chart((g, w, h, chart) => {
    const L = get(); if (!L) return; const C = NL.C, b = chart.box = { x: 48, y: 16, w: w - 62, h: h - 40 }, t1 = Math.max(L.window, L.time), t0 = t1 - L.window, n = L.cells, rate = h > 170 ? Math.min(64, h * .3) : 0, r = { ...b, h: b.h - rate - (rate ? 14 : 0) }; const [px, py] = NL.axes(g, r, [t0, t1], [n, 0], { xlabel: rate ? "" : "ms", xtext: rate ? () => "" : undefined, yticks: L.net.groups.map(G => G.from + G.n / 2), ytext: v => (L.net.groups.find(G => Math.abs(G.from + G.n / 2 - v) < .01) || {}).key || "" });
    const s = clamp(r.h / n, 1.2, 5); NL.clip(g, r, () => { for (const [t, i] of L.spikes) { if (t < t0 || i >= n) continue; g.fillStyle = C[NL.hueOf(L.hue(i))]; g.fillRect(px(t) - .9, py(i + .5) - s / 2, 1.9, s); } if (L.chosen >= 0 && n > 1) { g.fillStyle = NL.fade(C.ink, .13); g.fillRect(r.x, py(L.chosen + .5) - Math.max(1.5, s / 2), r.w, Math.max(3, s)); } });
    if (rate) { const q = { x: b.x, y: r.y + r.h + 14, w: b.w, h: rate }, bin = Math.max(2, L.window / 140), m = Math.ceil(L.window / bin), first = Math.floor(t0 / bin), counts = L.net.groups.map(() => new Float32Array(m + 1)); for (const [t, i] of L.spikes) { if (i >= n) continue; const k = Math.floor(t / bin) - first; if (k >= 0 && k <= m) counts[L.net.groups.findIndex(G => i < G.from + G.n)][k]++; } const top = Math.max(10, ...counts.map((c, k) => Math.max(...c) / L.net.groups[k].n / bin * 1000)); const [ax, ay] = NL.axes(g, q, [t0, t1], [0, top], { xlabel: "ms", yticks: [0, +(top / 1).toPrecision(2)], ytext: v => v ? `${num(v)} Hz` : "0" }); NL.clip(g, q, () => counts.forEach((c, k) => NL.line(g, [...c].slice(0, m).map((v, j) => [ax((first + j + .5) * bin), ay(v / L.net.groups[k].n / bin * 1000)]), C[NL.hueOf(k)], 1.8))); }
  }, { tall, height, label: "Spikes of every neuron over time" });
  // The plane of the voltage and the second variable: where each stands still, and which way everything moves.
  NL.phaseChart = (get, { height = null, tall = true, arrows = true } = {}) => {
    let kept = null; return NL.chart((g, w, h, chart) => {
      const L = get(); if (!L) return; const q = L.state(), M = q.M, C = NL.C; if (M.states.length < 2) { g.fillStyle = C.soft; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("A phase plane needs a second equation.", w / 2, h / 2); return; }
      const js = M.is >= 0 ? M.is : M.states.findIndex((_, i) => i !== M.iv), u = L.watch.find(z => z.cell === L.chosen) || L.watch[0], ys = u.x[js], p = q.p.slice(); p[M.iI] = Math.round(q.I * 50) / 50; const X = [M.range[0], M.range[1]], b = chart.box = roomy(w, h); let lo = Infinity, hi = -Infinity; for (const y of ys) { if (y < lo) lo = y; if (y > hi) hi = y; }
      if (kept && kept.kind === M) { lo = Math.min(lo, kept.lo); hi = Math.max(hi, kept.hi); } if (!isFinite(lo)) { lo = -1; hi = 1; } const room = Math.max(hi - lo, Math.abs(hi) * .2, .05); if (!kept || kept.kind !== M || lo < kept.lo || hi > kept.hi) kept = { kind: M, lo: lo - room * .25, hi: hi + room * .25 }; const Y = [kept.lo, kept.hi]; const full = (v, y) => { const x = q.x.slice(); x[M.iv] = v; x[js] = y; return M.rates(x, p); };
      const key = JSON.stringify([p.map(v => +v.toPrecision(4)), Y, X, M.states.length > 2 ? 1 : 0]); if (kept.key !== key) { kept.key = key; kept.a = NL.zero((v, y) => full(v, y)[M.iv], X, Y, 70, 44); kept.b = NL.zero((v, y) => full(v, y)[js], X, Y, 70, 44); }
      const [px, py] = NL.axes(g, b, X, Y, { xlabel: "v, mV", ylabel: M.states[js] }); NL.clip(g, b, () => {
        if (arrows) { g.strokeStyle = C.edge; g.fillStyle = C.edge; g.lineWidth = 1; for (let i = 0; i < 15; i++) for (let j = 0; j < 9; j++) { const v = X[0] + (i + .5) / 15 * (X[1] - X[0]), y = Y[0] + (j + .5) / 9 * (Y[1] - Y[0]), f = full(v, y), dx = f[M.iv] / (X[1] - X[0]) * b.w, dy = -f[js] / (Y[1] - Y[0]) * b.h, l = Math.hypot(dx, dy) || 1, k = 9 / l * Math.min(1, .35 + l * .08), a = px(v), c = py(y); g.beginPath(); g.moveTo(a - dx * k * .5, c - dy * k * .5); g.lineTo(a + dx * k * .5, c + dy * k * .5); g.stroke(); g.beginPath(); g.arc(a + dx * k * .5, c + dy * k * .5, 1.4, 0, 7); g.fill(); } }
        const draw = (list, c) => { g.strokeStyle = c; g.lineWidth = 2; g.beginPath(); for (const [m, n] of list) { g.moveTo(px(m[0]), py(m[1])); g.lineTo(px(n[0]), py(n[1])); } g.stroke(); }; draw(kept.a, C.d); draw(kept.b, C.b);
        const from = Math.max(0, u.t.findIndex(t => t > L.time - Math.min(L.window, 260))), vs = u.x[M.iv], top = L.top[L.net.groups.indexOf(q.group)]; g.strokeStyle = C.a; g.lineWidth = 1.7; g.beginPath(); let up = true; for (let i = from; i < u.t.length; i++) { if (q.group.resets && vs[i] > top) { up = true; continue; } const x = px(vs[i]), y = py(ys[i]); if (up) g.moveTo(x, y); else g.lineTo(x, y); up = false; } g.stroke(); NL.dot(g, px(q.x[M.iv]), py(q.x[js]), 5, C.ink, C.panel, 2);
      }); let x = b.x + 8; for (const [t, c] of [["path", C.a], ["v stands still", C.d], [`${M.states[js]} stands still`, C.b]]) { g.fillStyle = c; g.fillRect(x, 6, 12, 3); g.fillStyle = C.ink; g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(t, x + 17, 8); x += g.measureText(t).width + 34; }
    }, { tall, height, label: "Phase plane" });
  };

  // -- the clock ---------------------------------------------------------------------------------------------
  NL.clock = ({ onPlay, onAgain, onPace, onSeek = null, pace = 40, unit = "ms" }) => {
    let on = true; const play = button("", () => { set(!on); onPlay(on); }, { icon: "pause", title: "Pause", kind: "quiet" }), out = el("output"), said = el("span"), speed = el("input", { type: "range", min: 0, max: 1, step: "any", "aria-label": "Speed" }), seek = onSeek ? el("input", { type: "range", min: 0, max: 1, step: "any", value: 0, "aria-label": "Moment" }) : null;
    const LOW = .5, HIGH = 1000, into = v => Math.log(v / LOW) / Math.log(HIGH / LOW), words = v => v >= 995 ? "real time" : `${num(1000 / v, 2)}× slower`; speed.value = into(pace); said.textContent = words(pace);
    speed.addEventListener("input", () => { const v = LOW * Math.pow(HIGH / LOW, +speed.value); said.textContent = words(v); onPace(v); }); const set = v => { on = v; play.replaceChildren(NL.icon(on ? "pause" : "play")); play.title = on ? "Pause" : "Play"; play.setAttribute("aria-label", play.title); }; if (seek) seek.addEventListener("input", () => onSeek(+seek.value));
    return { host: el("div", { class: "clock" }, play, button("", onAgain, { icon: "again", title: "From the start", kind: "quiet" }), seek, el("span", { class: "gap" }), out, el("label", { class: "pace", title: "How fast the time of the simulation passes" }, speed, said)), set, time(t, total) { out.textContent = total ? `${num(t, 4)} of ${num(total)} ms` : `${t < 1000 ? t.toFixed(1) : num(t)} ms`; if (seek && total && document.activeElement !== seek) seek.value = t / total; }, get on() { return on; }, pace(v) { speed.value = into(v); said.textContent = words(v); } };
  };

  // -- the mathematics of the chosen neuron --------------------------------------------------------------------
  const NAMES = { v: "voltage", w: "tiredness", u: "recovery", m: "sodium gate, opens", h: "sodium gate, closes", n: "potassium gate", I: "input", tau: "time constant", R: "resistance", C: "capacity", rest: "resting voltage" };
  NL.Maths = class {
    constructor({ onName = () => {} } = {}) { this.host = el("div", { class: "maths" }); this.onName = onName; this.made = ""; }
    show(live) {
      const kind = live.program.spec.groups[live.groupOf(live.chosen).key].neuron, rows = live.program.equations[kind] || [], mark = JSON.stringify([kind, rows, live.name(live.chosen)]); if (mark === this.made) return; this.made = mark; this.kind = kind; this.lines = []; this.bars = [];
      const M = live.groupOf(live.chosen).M, put = [], states = new Set(M.states); const cls = n => states.has(n) ? "state" : n === "I" ? "input" : "";
      put.push(el("header", {}, el("h3", {}, live.name(live.chosen)), el("span", {}, live.cells > 1 ? `a “${kind}” neuron` : "")));
      for (const r of rows.filter(q => q.kind === "rate")) {
        let tree; try { tree = NL.math.read(r.text); } catch { continue; } const now = el("output"), line = el("div", { class: "rate" }, NL.math({ t: "bin", o: "=", a: { t: "rate", n: r.name }, b: tree }, { block: true, kind: cls }), now); this.lines.push([r, tree, now]); put.push(line);
        if (r.name === "v") { const parts = NL.math.parts(tree); if (parts.length > 1) { const box = el("div", { class: "pushes" }); for (const p of parts) { const bar = el("i"), val = el("output"); box.append(el("div", {}, NL.math(p.tree, { kind: cls }), el("span", { class: "track" }, bar), val)); this.bars.push([p.tree, bar, val]); } put.push(box); this.span = 1e-9; } }
      }
      const helpers = rows.filter(q => q.kind === "helper"); if (helpers.length) put.push(el("div", { class: "where" }, helpers.map(r => { try { const out = el("output"); this.lines.push([{ ...r, helper: true }, NL.math.read(r.text), out]); return el("p", {}, NL.math(`${r.name} = ${r.text}`), out); } catch { return null; } })));
      const fire = rows.find(q => q.kind === "fire"); if (fire) { const then = (fire.then || []).map(t => { const q = /^(\w+)\s*(\+=|-=|\*=|=)\s*(.+)$/.exec(t); if (!q) return t; try { return q[2] === "=" ? NL.math(`${q[1]} = ${q[3]}`) : [NL.math(q[1]), { "+=": " grows by ", "-=": " falls by ", "*=": " is multiplied by " }[q[2]], NL.math(q[3])]; } catch { return t; } }); let level; try { level = NL.math(fire.text); } catch { level = fire.text; } put.push(el("p", { class: "fires" }, "It fires when ", level, then.length ? [", then ", ...then.flatMap((t, i) => i ? [" and ", t] : [t])] : null, ".")); }
      this.host.replaceChildren(...put); this.tick(live, true);
    }
    tick(live, now = false) {
      const t = performance.now(); if (!now && t - (this.at || 0) < 90) return; this.at = t; if (!this.lines) return; let env; try { env = live.numbers(this.kind); } catch { return; }
      const signed = v => !isFinite(v) ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + num(Math.abs(v), 3); for (const [r, tree, out] of this.lines) { const v = NL.math.run(tree, env); out.textContent = r.helper ? `${num(v, 3)}` : `${signed(v)} per ms`; } if (this.bars.length) { const v = this.bars.map(b => NL.math.run(b[0], env)); this.span = Math.max((this.span || 1e-9) * .97, ...v.map(x => isFinite(x) ? Math.abs(x) : 0)); this.bars.forEach(([, bar, out], k) => { const w = clamp(Math.abs(v[k]) / this.span * 50, 0, 50); bar.style.width = w + "%"; bar.style.left = v[k] < 0 ? 50 - w + "%" : "50%"; bar.className = v[k] < 0 ? "down" : "up"; out.textContent = signed(v[k]); }); }
    }
  };

  // -- things to start from --------------------------------------------------------------------------------------
  const E = NL.examples = [
    { id: "leaky", name: "One leaky neuron", about: "One equation: a bucket that leaks, and fires when it is full", text: `# A neuron in one equation. Pull a number and watch.
neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 12 ms
  fire when v > -50, then v = rest, pause 2 ms

cell A
push A with 1.8
` },
    { id: "pair", name: "Two neurons, joined", about: "A excites B: an axon grows between them", text: `neuron leaky
  v' = (rest - v + R*I) / tau
  rest = -65 mV, R = 10, tau = 12 ms
  fire when v > -50, then v = rest, pause 2 ms

cell A, B
A -> B  strength 5 mV delay 3 ms
push A with 2.1
push B with 1.2
` },
    { id: "tired", name: "A neuron that tires", about: "A second equation: every spike makes the next one harder", text: `# The second equation is a slow brake.
neuron tired
  v' = (rest - v + R*(I - w)) / tau
  w' = -w / slow
  rest = -65 mV, R = 10, tau = 10 ms, slow = 120 ms
  fire when v > -50, then v = rest, w += 0.25, pause 2 ms
  shape pyramidal

cell A
push A with 3
` },
    { id: "hh", name: "A spike from its channels", about: "Hodgkin and Huxley, 1952: sodium and potassium gates make the spike", text: `# Hodgkin and Huxley, 1952. Nobody tells it to fire:
# the spike comes out of the gates m, h and n.
neuron squid
  v' = (I - Na - K - leak) / C
  Na = gNa*m^3*h*(v - 50)
  K = gK*n^4*(v + 77)
  leak = 0.3*(v + 54.4)
  m' = a_m*(1 - m) - b_m*m
  h' = a_h*(1 - h) - b_h*h
  n' = a_n*(1 - n) - b_n*n
  a_m = 1/exprel(-(v + 40)/10)
  b_m = 4*exp(-(v + 65)/18)
  a_h = 0.07*exp(-(v + 65)/20)
  b_h = 1/(1 + exp(-(v + 35)/10))
  a_n = 0.1/exprel(-(v + 55)/10)
  b_n = 0.125*exp(-(v + 65)/80)
  gNa = 120 mS/cm2, gK = 36 mS/cm2, C = 1 uF/cm2
  fire when v > 0
  shape pyramidal

cell A
push A with 8
` },
    { id: "izh", name: "Izhikevich, four numbers", about: "Change a, b, c, d and get nearly every firing pattern", text: `# Izhikevich, 2003. Try c = -50 and d = 2 for bursts.
neuron rich
  v' = 0.04*v^2 + 5*v + 140 - u + I
  u' = a*(b*v - u)
  a = 0.02, b = 0.2, c = -65, d = 8
  fire when v > 30, then v = c, u += d
  start v = -65, u = -13

cell A
push A with 10
` },
    { id: "duel", name: "Two that take turns", about: "Each calms the other, and gets tired: a rhythm for walking", text: `# A half-centre: the smallest circuit that makes a rhythm.
neuron tired
  v' = (rest - v + R*(I - w)) / tau
  w' = -w / slow
  rest = -65 mV, R = 10, tau = 10 ms, slow = 500 ms
  fire when v > -50, then v = rest, w += 0.15, pause 2 ms

cell Left, Right
Left <-> Right  strength -2 fade 20 ms
push Left with 3
push Right with 3 from 60 ms
` },
    { id: "gamma", name: "A rhythm from two groups", about: "80 excite, 20 calm them: together they beat like cortex does", text: `# Excite, calm, recover, again: a gamma rhythm.
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms
neuron quick
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 10 ms
  fire when v > -50, then v = -60, pause 1 ms

cell leaky E[80] with rest = -65 ± 1
cell quick I[20]
E -> I  strength 0.55 mV chance 50%
I -| E  strength 1.4 mV chance 60% delay 2 ms
rain on E at 2400 Hz strength 0.5 mV
rain on I at 1200 Hz strength 0.5 mV
` },
    { id: "wave", name: "A wave on a ring", about: "Neighbours excite each other, and activity travels round", text: `neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 10 ms
  fire when v > -50, then v = -70, pause 28 ms

cell leaky N[120]
N -> N  strength 9 mV near 0.02 delay 2 ms
push N with 40 from 5 to 9 ms part 0% to 4%
rain on N at 30 Hz strength 2 mV
` },
    { id: "learn", name: "Synapses that learn", about: "Inputs that arrive just before a spike grow stronger", text: `# Spike timing: what helped to fire is kept.
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 15 ms
  fire when v > -52, then v = -65, pause 3 ms

cell leaky A
source S[40] at 14 Hz
S -> A  strength 1.1 mV learns
` },
    { id: "py-cell", lang: "python", name: "A real neuron, and an electrode", about: "Python: a pyramidal cell with 340 pieces of membrane", text: `# A neuron with its real shape. Every piece of membrane is computed.
import neurolab as nl

cell = nl.Cell("pyramidal")

# 0.9 nA through a pipette, and an electrode 60 um away that listens
cell.inject(0.9, at="soma", start=5, stop=60)
cell.listen([60, 0, 0])
result = cell.run(70)

print(result)
` },
    { id: "py-dendrite", lang: "python", name: "Synapses on a dendrite", about: "Python: does it matter where an input arrives?", text: `import neurolab as nl

near = nl.Cell("pyramidal", seed=2)
near.synapse(at="basal 60", times=[10], weight=6)
a = near.run(45)

far = nl.Cell("pyramidal", seed=2)
far.synapse(at="apical 600", times=[10], weight=6)
b = far.run(45)

t = a.trace("voltage").times
nl.plot((t, a.trace("voltage").data[0]), (t, b.trace("voltage").data[0]),
        names=["input near the cell body", "input far out"], x="ms", y="mV",
        title="The same synapse at two places")
` },
    { id: "py-brain", lang: "python", name: "A brain with a rule of your own", about: "Python: stimulate, listen, and react, while it runs", text: `# The whole brain, with a rule that you wrote.
import neurolab as nl

brain = nl.Brain("rest")

@brain.at(800)
def flash():
    brain.poke("occipital", 250)
    brain.say("A flash reaches the back of the brain")

@brain.every(50)
def calm_down():
    # too active? hold it back
    if brain["thalamus left"].rate > 6:
        brain["thalamus left"].drive = 0.6
    else:
        brain["thalamus left"].drive = 1.0

brain.run(3000)
` },
  ];

  // -- the page -----------------------------------------------------------------------------------------------------
  const langOf = name => /\.py$/i.test(name) ? "python" : /\.toml$/i.test(name) ? "toml" : "neuro";
  NL.pages.station = {
    name: "Station", icon: "network", about: "Write equations or a script, and see what they make", same: (a, b) => !b.fresh && ((!b.text && !b.path && !b.example) || (b.path && a.path === b.path)),
    open(host, params, ctx) {
      const st = { name: params.name || "sketch.neuro", path: params.path || "", stamp: params.stamp || "", saved: params.saved ?? null, live: null, job: null, track: null, view: params.view || "" };
      const pick = E.find(x => x.id === (params.example || (!params.text && !params.path ? "leaky" : ""))); let text = params.text ?? (pick ? pick.text : ""); if (pick && params.text === undefined) { st.name = `${pick.id.replace(/^py-/, "")}.${pick.lang === "python" ? "py" : "neuro"}`; }
      const title = button(st.name, e => files(e.currentTarget), { icon: "files", kind: "quiet", title: "Files and examples" }), nameOf = () => { title.replaceChildren(NL.icon("files"), el("span", {}, st.name + (dirty() ? " *" : ""))); ctx.title(st.name); }; const dirty = () => editor && (st.saved === null ? false : editor.text !== st.saved);
      const go = button("Run", () => run(), { icon: "play", kind: "main", title: "Run (Ctrl Enter)" }), more = button("", e => extras(e.currentTarget), { icon: "more", title: "More", kind: "quiet" });
      const editor = new NL.Editor({ text, lang: langOf(st.name), label: "Program", onChange: () => { nameOf(); later(); ctx.keep(); }, onLine: n => point(n), onRun: () => run(), onSave: () => save(), onDrag: (n, v) => pull(n, v) });
      const maths = new NL.Maths(), out = el("pre", { class: "output" }), under = el("div", { class: "under" }), stage = new NL.Stage({ onChoose: p => choose(p) });
      const volt = NL.voltChart(() => st.live || (st.track && st.track.head ? st.track : null)), dots = NL.rasterChart(() => st.live), plane = NL.phaseChart(() => st.live), extra = el("div", { class: "drawn" }), views = el("div", { class: "views" }), charts = el("div", { class: "charts" }, views, volt.host, dots.host, plane.host, extra);
      const clock = NL.clock({ onPlay: on => { if (st.track) st.track.on = on; st.on = on; }, onAgain: () => { if (st.track) { st.track.t = 0; st.track.on = true; clock.set(true); } else begin(); }, onPace: v => { st.pace = v; if (st.live) st.live.pace = v; }, onSeek: u => { if (st.track) { st.track.on = false; clock.set(false); st.track.t = u * st.track.head.duration; } }, pace: 40 }); st.on = true;
      const left = el("div", { class: "writing" }, el("div", { class: "toolbar" }, title, el("span", { css: { flex: 1 } }), more, go), editor.host, under), right = el("div", { class: "seeing" }, stage.host, clock.host, charts), grip = el("div", { class: "grip", role: "separator", tabindex: 0, "aria-label": "Move the border" }), split = el("div", { class: "split station" }, left, grip, right); host.append(split); stage.told = p => told(p);
      const wide = params.left || 42; split.style.setProperty("--left", wide + "%"); let share = wide; NL.drag(grip, { move: e => { const r = host.getBoundingClientRect(); share = clamp((e.clientX - r.left) / r.width * 100, 18, 78); split.style.setProperty("--left", share + "%"); }, end: () => ctx.keep() }); grip.addEventListener("keydown", e => { const d = { ArrowLeft: -3, ArrowRight: 3 }[e.key]; if (d) { share = clamp(share + d, 18, 78); split.style.setProperty("--left", share + "%"); } });

      // Which chart is shown below the picture.
      let shown = ""; const seen = v => { shown = v; volt.host.hidden = v !== "volt"; dots.host.hidden = v !== "dots"; plane.host.hidden = v !== "plane"; extra.hidden = v !== "charts"; charts.classList.toggle("shut", v === "none"); if (v === "volt") volt.draw(); }; let viewed = "";
      const tabs = (list, now) => { const mark = JSON.stringify(list); if (mark !== viewed) { viewed = mark; views.replaceChildren(list.length === 1 ? el("span", { class: "only" }, list[0][1]) : NL.segment({ label: "Chart", quiet: true, options: list, value: now, onChange: v => { st.view = v; seen(v); } }).host); } seen(list.some(l => l[0] === st.view) ? st.view : now); const i = views.querySelector(`input[value="${shown}"]`); if (i) i.checked = true; };

      // -- Neuro: read at every pause, then it simply runs --
      let turn = 0; const later = NL.later(() => { if (editor.lang === "neuro") compile(); }, 260);
      const compile = async () => {
        const mine = ++turn, src = editor.text; let r; try { r = await NL.ask("/api/neuro", { text: src }); } catch (e) { NL.trouble(e); return; } if (mine !== turn) return;
        if (r.error) { editor.fail(r.error.line, r.error.message); return; } editor.fail(0); const p = r.program; for (const s of p.scripts) await loaded(s); if (mine !== turn) return; st.program = p; editor.numbers = p.numbers || []; begin(true);
      };
      const loaded = src => st.scripts && st.scripts.has(src) ? null : new Promise((ok, no) => { (st.scripts = st.scripts || new Set()).add(src); const s = el("script", { src }); s.onload = ok; s.onerror = no; document.head.append(s); });
      const complexity = p => { let n = 0; const kinds = new Set(Object.values(p.spec.groups).map(g => g.neuron)); for (const k of kinds) for (const r of p.equations[k] || []) n += { rate: 1.6, helper: .7, value: .35, fire: .5 }[r.kind] || 0; n /= Math.max(1, kinds.size); return clamp(.34 + n * .085, .3, 1); };
      const begin = keep => {
        if (!st.program) return; const was = st.live; let live; try { live = new NL.Live(st.program); } catch (e) { editor.fail(0, e.message); return; } if (st.pace) live.pace = st.pace; else clock.pace(live.pace); if (was && keep && was.cells === live.cells) live.choose(was.chosen); st.live = live; st.track = null; stage.track = null; window.clearTimeout(0);
        const two = live.groupOf(live.chosen).M.states.length > 1; tabs([["volt", "Voltage"], ...(live.cells > 1 ? [["dots", "Spikes"]] : []), ...(two && live.cells <= 14 ? [["plane", "Phase plane"]] : [])], live.cells > 14 ? "dots" : "volt"); stage.program(live, { grow: complexity(st.program) }).catch(NL.trouble); maths.show(live); under.replaceChildren(maths.host); clock.host.classList.toggle("tracked", false); point(editor.line); go.hidden = true; if (!st.on) for (let i = 0; i < 8; i++) live.run(live.row, a => stage.scene && stage.scene.remember && stage.scene.remember(a));
      };
      const pull = (n, v) => { const L = st.live; if (!L) return; let whole = true; for (const p of n.paths) { try { if (!L.net.set(p, v * (n.factor ?? 1))) whole = false; } catch { whole = false; } } if (!whole) for (const p of n.paths) { /* it has to be built again when the number is let go */ } };
      const choose = p => { if (st.live) { if (p.cell >= st.live.cells) return; st.live.choose(p.cell); maths.show(st.live); const g = st.live.groupOf(p.cell), line = st.program.lines[g.key]; if (line) editor.mark([line]); if (stage.level === "membrane") stage.go("membrane", true); } else if (st.track) { st.track.choose(st.track.head.kind === "cell" ? p.point : p.cell); if (st.track.head.kind === "cell") volt.draw(); } };
      const point = n => { if (!st.live || !st.program) return; const key = Object.entries(st.program.lines).find(([, l]) => l === n); if (!key) return; const g = st.live.net.groups.find(q => q.key === key[0]); if (g && !(st.live.chosen >= g.from && st.live.chosen < g.from + g.n)) { st.live.choose(g.from); maths.show(st.live); } };
      const told = p => { if (st.live) { const L = st.live, i = p.cell; if (i >= L.cells) return null; const g = L.groupOf(i), v = g.S[g.M.iv][i - g.from]; return [L.name(i), `${num(v, 3)} mV now`, `${num(L.hz(i, 1, 1000), 2)} spikes per second`]; } if (st.track && st.track.told) return st.track.told(p); return null; };

      // -- Python: it runs as a program of its own, and its pictures arrive while it works --
      const run = async () => {
        if (editor.lang === "neuro") { await compile(); clock.set(true); st.on = true; return; } if (st.job && ["running", "waiting"].includes((NL.jobs.get(st.job) || {}).state)) { NL.stop(st.job); return; }
        editor.fail(0); out.textContent = ""; st.live = null; st.tracks = new Map(); st.track = null; st.panels = 0; extra.replaceChildren(); under.replaceChildren(out); try { const j = await NL.script(editor.text, st.name, ctx.tab.id); st.job = j.id; onJob(NL.jobs.get(j.id)); } catch (e) { NL.trouble(e); }
      };
      const onJob = async j => {
        if (!j || j.id !== st.job) return; const running = j.state === "running" || j.state === "waiting"; go.replaceChildren(NL.icon(running ? "stop" : "play"), el("span", {}, running ? "Stop" : "Run")); go.hidden = false; const stay = out.scrollHeight - out.scrollTop - out.clientHeight < 40; NL.ansi(out, j.text || (running ? "Running…" : "It printed nothing.")); if (stay) out.scrollTop = out.scrollHeight; if (j.state === "failed") editor.fail(j.line, j.line ? "it stopped here. The reason is below." : "It stopped. The reason is below."); 
        for (const t of (j.stage && j.stage.tracks) || []) { let k = st.tracks.get(t.n); if (!k) { k = new NL.Track(`/job/${j.id}/${t.n}`); st.tracks.set(t.n, k); await k.open().catch(() => {}); if (k.head) show(k); } k.pull(t).catch(() => {}); }
        if (j.stage && j.stage.charts > (st.panels || 0)) { st.panels = j.stage.charts; const rows = new TextDecoder().decode(await NL.ask(`/job/${j.id}/charts.jsonl`, undefined, { raw: true })).split("\n").filter(Boolean).map(l => JSON.parse(l)); extra.replaceChildren(...rows.map(NL.panel), ...(j.stage.figures || []).map(f => el("img", { src: `/job/${j.id}/${f}`, alt: "A figure of the script" }))); chartTabs(); }
        else if (j.stage && (j.stage.figures || []).length !== (st.figures || 0)) { st.figures = j.stage.figures.length; extra.append(...j.stage.figures.map(f => el("img", { src: `/job/${j.id}/${f}`, alt: "A figure of the script" }))); chartTabs(); }
      };
      const chartTabs = () => { const has = extra.childElementCount > 0, t = st.track; tabs([...(t && t.curves ? [["volt", t.head.kind === "brain" ? "Activity" : "Voltage"]] : []), ...(has ? [["charts", "Charts"]] : [])], has ? "charts" : "volt"); if (!has && !(t && t.curves)) charts.classList.add("shut"); };
      const show = async k => { st.track = k; st.live = null; k.on = true; clock.set(true); clock.host.classList.add("tracked"); k.pace = { cell: 6, network: 100, brain: 600 }[k.head.kind] || 40; if (!st.pace) clock.pace(k.pace); else k.pace = st.pace; await stage.play(k); chartTabs(); drawTracks(); };
      const drawTracks = () => { const n = [...(st.tracks || new Map()).values()].filter(k => k.head); if (n.length < 2) return; views.prepend(NL.select({ label: "Picture", quiet: true, options: n.map((k, i) => [String(i), `${i + 1}. ${k.head.title}`]), value: String(n.indexOf(st.track)), onChange: v => show(n[+v]) }).host); };
      const offJob = NL.on("job", onJob);

      // -- files --
      const load = async f => { if (dirty() && !confirmed(f)) return; if (f.path) { const r = await NL.ask("/api/file?path=" + encodeURIComponent(f.path)); Object.assign(st, { name: f.path.split("/").pop(), path: r.path, stamp: r.stamp, saved: r.text }); put(r.text); } else { Object.assign(st, { name: `${f.id.replace(/^py-/, "")}.${f.lang === "python" ? "py" : "neuro"}`, path: "", stamp: "", saved: null }); put(f.text); } };
      const confirmed = f => { NL.say(`${st.name} has changes that are not saved.`, { act: ["Leave them", () => { st.saved = editor.text; load(f).catch(NL.trouble); }] }); return false; };
      const put = t => { turn++; st.live = null; st.track = null; st.program = null; st.view = ""; viewed = ""; st.pace = 0; if (st.job) st.job = null; stage.mark = ""; stage.cellsWere = 0; stage.level = "network"; stage.stepsMark = ""; stage.ladder.replaceChildren(); editor.numbers = []; editor.mark([]); editor.set(t, langOf(st.name)); nameOf(); kick(); ctx.keep(); };
      const kick = () => { if (editor.lang === "neuro") { go.hidden = true; compile(); } else { go.hidden = false; under.replaceChildren(out); out.textContent = "Press Run to see what it makes."; if (stage.scene) { stage.scene.close(); stage.scene.canvas.remove(); stage.scene = null; } stage.untag(); stage.tell(); stage.none.replaceChildren(button("Run the script", () => run(), { icon: "play", kind: "big" })); stage.none.style.pointerEvents = "auto"; charts.classList.add("shut"); if (params.run) { params.run = null; run(); } } };
      const save = async (as = "") => { try { if (!st.path || as) { const name = as || await NL.askName("Save as", st.name); if (!name) return; const end = langOf(name); const file = /\.(neuro|py|toml)$/.test(name) ? name : name + (editor.lang === "python" ? ".py" : ".neuro"); st.path = `${end === "python" || editor.lang === "python" ? "scripts" : "models"}/${file.split("/").pop()}`; st.stamp = ""; st.name = file.split("/").pop(); } const r = await NL.ask("/api/file", { path: st.path, text: editor.text, stamp: st.stamp }); st.stamp = r.stamp; st.saved = editor.text; nameOf(); ctx.keep(); NL.tell("files"); NL.say(`Saved as ${st.path}`); } catch (e) { if (e.status === 409) { st.path = ""; NL.say(`${e.message} Choose another name.`, { bad: true }); } else NL.trouble(e); } };
      const files = async at => { const f = await NL.ask("/api/files").catch(() => ({ programs: [], scripts: [], models: [] })), mine = [...f.programs, ...f.scripts, ...f.models].sort((a, b) => b.time - a.time).slice(0, 14); NL.menu(at, [{ name: "New program in Neuro", icon: "plus", go: () => load({ id: "sketch", text: "neuron mine\n  v' = (rest - v + I) / tau\n  rest = -65 mV, tau = 10 ms\n  fire when v > -50, then v = rest\n\ncell A\npush A with 20\n" }) }, { name: "New script in Python", icon: "plus", go: () => load({ id: "script", lang: "python", text: "import neurolab as nl\n\n" }) }, { name: "Save", note: st.path || "Ctrl S", icon: "down2", go: () => save() }, ...(mine.length ? ["Yours", ...mine.map(x => ({ name: x.path, go: () => load(x).catch(NL.trouble) }))] : []), "Examples in Neuro", ...E.filter(x => !x.lang).map(x => ({ name: x.name, note: x.about, go: () => load(x) })), "Examples in Python", ...E.filter(x => x.lang).map(x => ({ name: x.name, note: x.about, go: () => load(x) }))]); };
      const extras = at => NL.menu(at, [{ name: "Save", note: "Ctrl S", icon: "down2", go: () => save() }, { name: "Save under another name", icon: "files", go: async () => { const n = await NL.askName("Save as", st.name); if (n) save(n); } }, ...(editor.lang === "neuro" ? [{ name: "Run it in the engine and keep the result", note: "Same program, exact report, all tools", icon: "results", go: () => NL.script(editor.text, st.name, "", st.name.replace(/\.\w+$/, "")).then(() => NL.say("It runs. The report opens from “Runs” when it is ready."), NL.trouble) }, { name: "Export", note: "Rust, C#, C, Julia, MATLAB, Python, simulators", icon: "out", go: () => NL.open("export", { text: editor.text, name: st.name }, { beside: true }) }] : []), "-", { name: "How to write Neuro", icon: "guide", go: () => NL.open("guide", { at: "neuro" }, { beside: true }) }, { name: stage.surround ? "Hide the surroundings" : "Show the surroundings", note: "Blood vessel and background fibres", icon: "brain", go: () => { stage.surround = !stage.surround; NL.keep({ surround: stage.surround }); if (stage.scene) stage.scene.surround = stage.surround; } }]);

      stage.before = dt => {
        const L = st.live, k = st.track; if (L) { if (st.on && !editor.pulling || st.on) { L.run(L.pace * Math.min(dt, .05), a => { if (stage.scene && stage.scene.remember && (stage.level === "network")) stage.scene.remember(a); }); } maths.tick(L); clock.time(L.time); if (shown === "volt") volt.draw(); else if (shown === "dots") dots.draw(); else if (shown === "plane") plane.draw(); }
        else if (k && k.head) { if (st.pace) k.pace = st.pace; k.move(dt * k.pace); clock.time(k.t, k.head.duration); if (shown === "volt") { const now = performance.now(); if (now - (st.drawn || 0) > 45) { st.drawn = now; volt.draw(); } } }
      };
      nameOf(); stage.start(); tabs([["volt", "Voltage"]], "volt"); if (params.path && params.text === undefined) load({ path: params.path }).catch(e => { NL.trouble(e); }); else kick();
      return {
        show: on => stage.show(on), close: () => { stage.close(); offJob(); volt.close(); dots.close(); plane.close(); if (st.job) NL.stop(st.job).catch(() => {}); }, params: () => ({ name: st.name, path: st.path, stamp: st.stamp, saved: st.saved, text: editor.text, left: Math.round(share) }), command: () => st.path && !/\.py$/.test(st.path) ? `lab sim ${st.path}` : st.path ? `python ${st.path}` : "",
        take: p => { const x = E.find(q => q.id === p.example); if (p.path) load({ path: p.path }).catch(NL.trouble); else if (x) load(x); else if (p.text !== undefined) { Object.assign(st, { name: p.name || "sketch.neuro", path: "", stamp: "", saved: null }); put(p.text); } }, editor, st, stage,
      };
    },
  };
  NL.askName = (title, value) => new Promise(ok => { const input = el("input", { type: "text", value, "aria-label": title, spellcheck: "false" }), box = el("dialog", { css: { padding: "20px", width: "min(420px,92vw)" } }, el("form", { method: "dialog", css: { display: "grid", gap: "12px" } }, el("div", { class: "field" }, el("label", {}, title), input), el("div", { css: { display: "flex", gap: "8px", "justify-content": "flex-end" } }, button("Cancel", () => box.close("no")), el("button", { class: "btn main", value: "yes" }, "Save")))); document.body.append(box); box.showModal(); input.setSelectionRange(0, value.replace(/\.\w+$/, "").length); box.addEventListener("close", () => { ok(box.returnValue === "yes" ? input.value.trim().replace(/[^\w .()-]/g, "_") : ""); box.remove(); }); });
  // Terminal colours, for what a program prints.
  const TINT = { 31: "bad", 32: "good", 33: "warn", 34: "b", 35: "c", 36: "a", 91: "bad", 92: "good", 93: "warn", 94: "b", 95: "c", 96: "a", 90: "soft" };
  NL.ansi = (host, text) => { const parts = text.replace(/\x1b\][^\x07]*\x07/g, "").split(/\x1b\[([\d;]*)([A-Za-z])/), out = []; let style = {}; for (let i = 0; i < parts.length; i += 3) { if (parts[i]) out.push(Object.keys(style).length ? el("span", { css: style }, parts[i]) : parts[i]); if (parts[i + 2] === "m") for (const c of (parts[i + 1] || "0").split(";").map(Number)) { if (c === 0) style = {}; else if (c === 1) style = { ...style, "font-weight": 600 }; else if (c === 2) style = { ...style, color: "var(--soft)" }; else if (TINT[c]) style = { ...style, color: `var(--${TINT[c]})` }; else if (c === 39) { const { color, ...rest } = style; style = rest; } } } host.replaceChildren(...out); };
  NL.finders.push(() => [...E.map(x => ({ name: x.name, note: "example for the Station", more: x.about, icon: "network", go: how => NL.open("station", { example: x.id, fresh: true }, { ...how, fresh: true }) }))]);
  NL.finders.push(async () => { const f = await NL.ask("/api/files"); return [...f.programs, ...f.scripts, ...f.models].map(x => ({ name: x.path, note: "file", icon: "files", go: how => NL.open("station", { path: x.path }, { ...how, fresh: true }) })); });
})(globalThis.NL || (globalThis.NL = {}));
