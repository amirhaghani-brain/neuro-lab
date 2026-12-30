// The picture of a simulation, from the whole network down to one channel. It runs a program live, or plays what a script recorded.
"use strict";
(NL => {
  const el = NL.el, V = NL.V3, clamp = NL.clamp;
  const shapes = new Map(); NL.shape = (name, seed = 1) => { const k = `${name}|${seed}`; if (!shapes.has(k)) shapes.set(k, NL.ask(`/shape/${encodeURIComponent(name)}/${seed}`, undefined, { raw: false }).then(s => s)); return shapes.get(k); };
  const LETTER = ["a", "b", "c", "d"]; NL.hueOf = k => LETTER[k % 4];

  // -- a program that runs -------------------------------------------------------------------------------
  // Everything the page shows of a network comes from here: voltages, spikes, currents, and the numbers in the equations.
  NL.Live = class {
    constructor(program, { seed = null, window = 400 } = {}) {
      this.program = program; this.net = new NL.Net(program.spec, { seed: seed ?? program.seed ?? 1 }); const N = this.net; this.window = window; this.size = N.size; this.cells = N.groups.reduce((s, g) => s + g.n, 0);
      this.row = Math.max(N.h, this.cells <= 14 ? .1 : .5); this.every = Math.max(1, Math.round(this.row / N.h)); this.row = this.every * N.h; this.act = new Float32Array(this.size); this.flash = new Float32Array(this.size);
      this.rest = N.groups.map(g => g.S[g.M.iv][0]); this.low = N.groups.map(g => g.S[g.M.iv][0]); this.top = N.groups.map((g, k) => g.resets && g.M.level ? g.M.level(g.S.map(a => a[0]), g.P.map(a => a[0]))[0] : Math.max(this.rest[k] + 60, g.M.range[1] * .9)); this.spiky = N.groups.map((g, k) => !g.resets);
      this.spikes = []; this.counts = new Map(); this.ears = new Set(); this.watch = []; this.pace = this.cells <= 14 ? 40 : 100; this.keep = Math.max(1, Math.round(.25 / N.h)); this.rate = []; this.last = new Float64Array(this.size).fill(-1e9); this.hits = new Uint32Array(this.size); this.choose(0);
    }
    get time() { return this.net.time; }
    groupOf(i) { return this.net.groups.find(g => i >= g.from && i < g.from + g.n) || null; }
    name(i) { const g = this.groupOf(i); if (g) return g.names ? g.names[i - g.from] : g.n > 1 ? `${g.key} ${i - g.from + 1}` : g.key; const s = this.net.senders.find(q => i >= q.from && i < q.from + q.n); return s ? `${s.key}${s.n > 1 ? " " + (i - s.from + 1) : ""}` : ""; }
    hue(i) { const k = this.net.groups.findIndex(g => i >= g.from && i < g.from + g.n); return k < 0 ? 3 : k % 4; }
    // The curves that are kept: the first neurons of each group, and the chosen one.
    choose(i) { this.chosen = i; const list = []; if (this.cells <= 5) for (let k = 0; k < this.cells; k++) list.push(k); else { for (const g of this.net.groups) if (list.length < 4) list.push(g.from); if (!list.includes(i)) list[Math.max(0, this.net.groups.indexOf(this.groupOf(i)))] = i; } this.watch = list.slice(0, 5).map(k => { const old = this.watch.find(w => w.cell === k); return old || { cell: k, t: [], x: this.groupOf(k).M.states.map(() => []) }; }); }
    state(i = this.chosen) { const g = this.groupOf(i), k = i - g.from; return { group: g, M: g.M, x: g.S.map(a => a[k]), p: g.P.map(a => a[k]), I: g.I[k], hold: g.hold[k] }; }
    // Moves on by MS of the simulation, but stops when the computer has had enough. SEE is called for every row.
    run(ms, see, budget = 14) {
      const N = this.net, stop = performance.now() + budget; let n = Math.max(1, Math.round(ms / N.h)), done = 0; const fade = Math.exp(-N.h / Math.max(.7, this.pace * .07));
      while (n-- > 0) {
        N.step((t, i) => { this.flash[i] = 1; this.last[i] = t; this.hits[i]++; this.spikes.push([t, i]); this.ears.forEach(f => f(t, i)); }); done++;
        for (let i = 0; i < this.size; i++) this.flash[i] *= fade;
        if (N.k % this.keep === 0) for (const w of this.watch) { const g = this.groupOf(w.cell), k = w.cell - g.from; w.t.push(N.time); g.S.forEach((a, q) => w.x[q].push(a[k])); if (w.fired !== this.hits[w.cell]) { if (w.fired !== undefined && g.resets) { w.t.push(N.time, N.time); g.S.forEach((a, q) => { const top = q === g.M.iv ? Math.max(this.top[this.net.groups.indexOf(g)], g.M.range[1]) : a[k]; w.x[q].splice(-1, 0, top); w.x[q].push(a[k]); }); } w.fired = this.hits[w.cell]; } }
        if (N.k % this.every === 0) { this.level(); if (see) see(this.act); }
        if (done % 8 === 0 && performance.now() > stop) break;
      }
      const kept = Math.max(this.window, this.cells <= 1000 ? 1100 : 0), old = N.time - kept * 1.5; if (this.spikes.length > 200 && this.spikes[0][0] < old) { const k = this.spikes.findIndex(s => s[0] >= N.time - kept * 1.1); this.spikes.splice(0, k < 0 ? this.spikes.length : k); }
      for (const w of this.watch) if (w.t.length > 400 && w.t[0] < old) { const k = w.t.findIndex(t => t >= N.time - this.window * 1.1); if (k > 0) { w.t.splice(0, k); w.x.forEach(a => a.splice(0, k)); } }
      return done * N.h;
    }
    level() { const N = this.net; N.groups.forEach((g, q) => { const v = g.S[g.M.iv], rest = this.rest[q], top = this.top[q], own = this.spiky[q]; if (own) for (let i = 0; i < g.n; i++) { if (v[i] > this.top[q]) this.top[q] = v[i]; this.act[g.from + i] = (v[i] - rest) / (top - rest); } else for (let i = 0; i < g.n; i++) { const u = (v[i] - rest) / (top - rest); this.act[g.from + i] = Math.max(clamp(u, -.6, 1) * .34, this.flash[g.from + i]); } }); for (const s of N.senders) for (let i = 0; i < s.n; i++) this.act[s.from + i] = this.flash[s.from + i]; }
    // Spikes per second of a group (or of one neuron) over the last stretch of time.
    hz(from, n, over = 300) { const t = this.time, w = Math.min(over, t || 1); let c = 0; for (let k = this.spikes.length - 1; k >= 0; k--) { const [s, i] = this.spikes[k]; if (s < t - w) break; if (i >= from && i < from + n) c++; } return c / n / w * 1000; }
    // What is added up in a rate, with the numbers of this moment. FORMULA is the text of dv/dt, HELPERS the lines it uses.
    numbers(kind) { const q = this.state(), rows = this.program.equations[kind] || [], env = {}; q.M.params.forEach((p, i) => env[p.name] = q.p[i]); env.I = q.I; q.M.states.forEach((s, i) => env[s] = q.x[i]); for (const r of rows) if (r.kind === "helper") { try { env[r.name] = NL.math.run(NL.math.read(r.text), env); } catch { env[r.name] = NaN; } } for (let k = 0; k < 3; k++) for (const r of rows) if (r.kind === "helper" && !isFinite(env[r.name])) try { env[r.name] = NL.math.run(NL.math.read(r.text), env); } catch { /* later */ } return env; }
  };

  // Which channels a neuron has, read from its equation: every part that depends on the voltage and a gate is one kind.
  NL.channels = (rows, M) => {
    const rate = rows.find(r => r.kind === "rate" && r.name === "v"); if (!rate) return []; const params = new Set(M.params.map(p => p.name)), out = []; let parts; try { parts = NL.math.parts(NL.math.read(rate.text)); } catch { return []; }
    const helpers = Object.fromEntries(rows.filter(r => r.kind === "helper").map(r => [r.name, r.text]));
    for (const p of parts) {
      const names = [...NL.math.names(p.tree)]; let tree = p.tree; const lone = names.filter(n => helpers[n]); if (lone.length && !names.includes("v")) { const h = lone.find(n => NL.math.names(NL.math.read(helpers[n])).has("v")); if (h) { tree = NL.math.read(helpers[h]); names.push(...NL.math.names(tree)); } }
      if (names.length === 1 && names[0] === "I" || names.includes("I") && !names.includes("v")) { const gate = names.find(n => n !== "v" && M.states.includes(n)); if (gate) out.push({ name: gate, ion: "K", tree, gate, parts: 4 }); continue; }
      const gates = names.filter(n => n !== "v" && (M.states.includes(n) || /inf$/.test(n) || helpers[n] && NL.math.names(NL.math.read(helpers[n])).has("v"))), g = names.find(n => /^g/i.test(n) && params.has(n)), label = g ? g.replace(/^g_?/i, "") : gates.find(n => M.states.includes(n)) || "leak";
      const ion = /^na/i.test(label) ? "Na" : /^k|^m$|^ahp|^a$/i.test(label) ? "K" : /^ca|^t$/i.test(label) ? "Ca" : /^cl/i.test(label) ? "Cl" : /^(l|leak)$/i.test(label) || !gates.length ? "leak" : /^[uwz]$/.test(label) ? "K" : "other"; out.push({ name: /^l$/i.test(label) ? "leak" : label, ion, tree, gates, g, parts: ion === "leak" ? 2 : ion === "Cl" ? 5 : 4 });
    }
    return out.slice(0, 6);
  };
  // The open part of a channel now: the product of its gates, or for a plain variable how large it is against the largest seen.
  NL.openness = (c, env) => { const full = NL.math.run(c.tree, env); if (c.g && c.gates.length) { const open = { ...env }; c.gates.forEach(g => open[g] = 1); const all = NL.math.run(c.tree, open); return [all ? clamp(full / all, 0, 1) : 0, full]; } if (!c.gates || !c.gates.length) { if (c.gate) { c.most = Math.max(c.most || 1e-6, Math.abs(env[c.gate])); return [clamp(Math.abs(env[c.gate]) / c.most, 0, 1), full]; } return [1, full]; } const x = Math.abs(full); c.most = Math.max(c.most || 1e-9, x); return [x / c.most, full]; };

  const REAL = {
    network: ["What is real here", "The neurons, who is joined to whom, and every spike come from your program. A flash is a spike, and it runs along the fibre for exactly as long as the delay in your code.", "Shapes are grown by the rule of Cuntz (2010), to the size of real cells. Spines, the grain of the membrane, blood vessel and background fibres are drawn. In a large network only some fibres are shown."],
    cell: ["What is real here", "In a neuron with a full shape, the voltage of every branch is computed. In a neuron that is one point, like most in Neuro, the computed voltage belongs to the cell body, and the picture lets it run outwards along the branches.", "Spines, membrane grain, blood vessel and background fibres are drawn to give a sense of place."],
    synapse: ["What is real here", "A vesicle is released when a spike of your program arrives. The receptors that glow are the part of the synapse that is open at this moment in the simulation.", "The number of vesicles, their size and the way the transmitter spreads are drawn from what is known, not simulated."],
    membrane: ["What is real here", "Each kind of channel is one part of your equation. The share of channels that stands open is the value of its gates now, and ions run faster when the current is stronger.", "A real patch this size would hold far fewer channels. Lipids, the shape of the channels and the number of ions are drawn."],
    wiring: ["What is real here", "Where each neuron lies, its branches where they were measured, and who sends to whom. In a run, a neuron lights up at the moment of a spike in the simulation, or as far as its voltage is from rest.", "Fibres between neurons are bent to be seen; their true course is not in the data. The light on them runs slower than a real signal. Cell bodies are drawn as balls, and the skin of the worm is drawn around its nerves."],
    brain: ["What is real here", "The surface and the inside are an MRI scan of one adult (Colin 27). The regions come from the CerebrA atlas. The activity is what the model computes for each region.", "The pathways are a sketch unless you give measured wiring. Blood vessels, light and colour are drawn."],
  };
  NL.REAL = REAL;

  // -- the stage ----------------------------------------------------------------------------------------------
  NL.Stage = class {
    // LADDER: which scales can be chosen. ON tells the page what was clicked.
    constructor({ onChoose = () => {}, small = false, onLevel = () => {} } = {}) {
      this.choose = onChoose; this.onLevel = onLevel; this.level = "network"; this.small = small; this.live = null; this.scene = null; this.tags = new Map(); this.surround = NL.desk.surround !== false;
      this.ladder = el("div"); this.says = el("div", { class: "says" }); this.scale = el("div", { class: "scale" }, el("span"), el("i")); this.tip = el("div", { class: "tip" }); this.none = el("div", { class: "none" });
      this.host = el("div", { class: "stage" }, this.none, this.says, el("div", { class: "over top" }, this.ladder, el("span", { class: "push" }), this.slot = el("div", { class: "over", css: { position: "static" } })), el("div", { class: "over low" }, this.scale, el("span", { class: "push" }), NL.button("", () => this.home(), { icon: "again", title: "Look at everything" }), NL.button("What is real here?", e => this.explain(e.currentTarget), {})), this.tip);
      this.loop = NL.loop((ms, now) => this.frame(ms / 1000, now)); this.look = new ResizeObserver(() => { this.dirty = 3; }); this.look.observe(this.host);
    }
    explain(at) { const r = REAL[this.mapped ? "wiring" : this.level === "neuron" ? "cell" : this.level] || REAL.cell, box = el("div", { class: "menu", css: { padding: "14px 16px", "max-width": "360px" } }, el("p", { css: { "font-weight": 500, "padding-bottom": "6px" } }, r[0]), el("p", { css: { "font-size": "14.5px" } }, r[1]), el("p", { css: { "font-size": "14.5px", color: "var(--soft)", "padding-top": "8px" } }, r[2])); document.body.append(box); const q = at.getBoundingClientRect(); box.style.left = Math.max(8, Math.min(q.right - box.offsetWidth, innerWidth - box.offsetWidth - 8)) + "px"; box.style.top = Math.max(8, q.top - box.offsetHeight - 6) + "px"; setTimeout(() => addEventListener("pointerdown", () => box.remove(), { once: true })); addEventListener("keydown", () => box.remove(), { once: true }); }
    fresh(make) {
      if (this.scene) { this.scene.close(); this.scene.canvas.remove(); } this.untag(); const canvas = el("canvas", { tabindex: 0, role: "img", "aria-label": "Picture of the simulation. Drag to turn it, scroll to come closer." }); this.host.prepend(canvas); this.none.replaceChildren();
      try { this.scene = make(canvas); } catch (e) { this.scene = null; canvas.remove(); this.none.replaceChildren(NL.icon("warn"), el("p", {}, e.message), el("p", {}, "The charts and the numbers work without it.")); return null; }
      let from = null, moved = 0, two = new Map();
      canvas.addEventListener("pointerdown", e => { canvas.focus({ preventScroll: true }); canvas.setPointerCapture(e.pointerId); two.set(e.pointerId, [e.clientX, e.clientY]); from = [e.clientX, e.clientY]; moved = 0; });
      canvas.addEventListener("pointermove", e => { if (!two.has(e.pointerId)) { this.point(e); return; } const was = two.get(e.pointerId), dx = e.clientX - was[0], dy = e.clientY - was[1]; if (two.size === 2) { const [a, b] = [...two.values()], d0 = Math.hypot(a[0] - b[0], a[1] - b[1]); two.set(e.pointerId, [e.clientX, e.clientY]); const [c, d] = [...two.values()], d1 = Math.hypot(c[0] - d[0], c[1] - d[1]); if (d0 && d1) this.zoom(d0 / d1); if (this.scene.slide) this.scene.slide(dx / 2, dy / 2); } else { moved += Math.abs(dx) + Math.abs(dy); if ((e.shiftKey || e.buttons === 4 || e.buttons === 2) && this.scene.slide) this.scene.slide(dx, dy); else this.scene.turn(-dx * .006, dy * .006); two.set(e.pointerId, [e.clientX, e.clientY]); } this.tip.style.opacity = 0; });
      const up = e => { if (two.has(e.pointerId) && e.type === "pointerup" && moved < 5) this.hit(e); two.delete(e.pointerId); }; canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", up); canvas.addEventListener("pointerleave", () => this.tip.style.opacity = 0); canvas.addEventListener("contextmenu", e => e.preventDefault()); canvas.addEventListener("wheel", e => { e.preventDefault(); this.zoom(Math.exp(clamp(e.deltaY, -80, 80) * .0022)); }, { passive: false }); canvas.addEventListener("dblclick", e => { const p = this.under(e); if (p && this.scene.look && this.level !== "brain") this.scene.look({ x: p.at[0], y: p.at[1], z: p.at[2], dist: Math.max(130, this.scene.now.dist * .3) }); else this.home(); });
      canvas.addEventListener("keydown", e => { const d = { ArrowLeft: [-.12, 0], ArrowRight: [.12, 0], ArrowUp: [0, .09], ArrowDown: [0, -.09] }[e.key]; if (d) { e.preventDefault(); this.scene.turn(...d); } if (e.key === "+" || e.key === "=") this.zoom(.85); if (e.key === "-") this.zoom(1.18); if (e.key === "0") this.home(); });
      return this.scene;
    }
    zoom(k) { if ((this.level === "wiring" || this.mapped) && this.scene) { this.scene.zoom(k, 12, 9000); return; } if (this.scene) this.scene.zoom(k, this.level === "network" || this.level === "neuron" ? 26 : 12, this.level === "network" || this.level === "neuron" ? 9000 : 160); }
    under(e) { if (!this.scene || !this.scene.pick) return null; const r = this.host.getBoundingClientRect(); if (this.level === "brain") { const i = this.scene.pick(e.clientX - r.left, e.clientY - r.top); this.scene.hover = i; return i < 0 ? null : { cell: i, region: i }; } if (this.mapped) { const p = this.scene.pick(e.clientX - r.left, e.clientY - r.top); return p && this.back.has(p.cell) ? { ...p, cell: this.back.get(p.cell) } : null; } return this.scene.pick(e.clientX - r.left, e.clientY - r.top); }
    hit(e) { const p = this.under(e); if (p && p.cell !== undefined) this.choose(p); }
    point(e) {
      const now = performance.now(); if (now - (this.asked || 0) < 50) return; this.asked = now; const p = this.under(e), t = this.tip; let rows = null;
      if (p && p.region !== undefined) { const q = this.scene.R[p.region]; rows = [q.title, q.role]; } else if (p && p.cell !== undefined) rows = this.told ? this.told(p) : null; else if (p && p.kind !== undefined) { const c = this.kinds[p.kind]; rows = [`${NL.ION[c.ion].name === "other ions" ? c.name : c.ion === "leak" ? "Leak" : c.name} channel`, p.aim ? "open" : "closed"]; }
      this.scene.canvas.style.cursor = p ? "pointer" : ""; t.style.opacity = rows ? 1 : 0; if (rows) { t.replaceChildren(...rows.map(q => el("div", {}, q))); const r = this.host.getBoundingClientRect(); t.style.left = clamp(e.clientX - r.left + 14, 4, r.width - t.offsetWidth - 6) + "px"; t.style.top = clamp(e.clientY - r.top - t.offsetHeight - 10, 4, r.height) + "px"; }
    }
    home(jump = false) { const s = this.scene; if (!s) return; if (this.level === "wiring" || this.mapped) { s.show_(s.frame(), jump); return; } if (this.level === "brain") { NL.viewBrain(s, s.viewed || "surface"); return; } if (this.level === "network" || this.level === "neuron") s.show_({ ...s.frame(1), yaw: .5, pitch: this.level === "network" && this.live && this.live.cells > 14 ? .38 : .1 }, jump); else if (this.level === "membrane") s.look({ yaw: .7, pitch: .30, dist: 54 * this.away }); else if (this.level === "synapse") s.look({ yaw: .55, pitch: .06, dist: 44 * this.away }); }
    get away() { return 1; }
    untag() { this.tags.forEach(t => t.host.remove()); this.tags.clear(); if (this.leads) this.leads.setAttribute("d", ""); }
    tag(key, at, text, small = "", beside = false) { let t = this.tags.get(key); if (!t) { t = { beside, host: el("div", { class: "tagged" }, el("span"), el("small")) }; this.host.append(t.host); this.tags.set(key, t); } t.at = at; if (t.host.firstChild.textContent !== text) { t.host.firstChild.textContent = text; t.w = 0; } if (t.host.lastChild.textContent !== small) { t.host.lastChild.textContent = small; t.w = 0; } }
    // Names stand beside what they name. Where two would cover each other, the lower one moves down and a fine line leads to it.
    label(s) {
      const W = this.host.clientWidth, list = []; if (!this.leads) { const NS = "http://www.w3.org/2000/svg", g = document.createElementNS(NS, "svg"); g.setAttribute("class", "leads"); this.leads = document.createElementNS(NS, "path"); g.append(this.leads); this.host.append(g); }
      for (const t of this.tags.values()) { const p = s.project(t.at), show = p[2] > 0 && p[0] > -40 && p[0] < W + 40; t.host.style.display = show ? "" : "none"; if (!show) continue; if (!t.w) { t.w = t.host.offsetWidth; t.h = t.host.offsetHeight; } const dx = t.beside ? 16 : 26; list.push({ t, p, x: p[0] + dx + t.w > W - 6 ? p[0] - dx - t.w : p[0] + dx, y: p[1] - (t.beside ? t.h / 2 : t.h / 2 + 14), y0: 0 }); }
      list.sort((a, b) => a.y - b.y); let d = ""; list.forEach((a, i) => { a.y0 = a.y; for (let k = 0; k < i; k++) { const b = list[k]; if (a.x < b.x + b.t.w + 6 && b.x < a.x + a.t.w + 6 && a.y < b.y + b.t.h + 5 && b.y < a.y + a.t.h + 5) a.y = b.y + b.t.h + 5; } a.t.host.style.transform = `translate(${a.x.toFixed(1)}px,${a.y.toFixed(1)}px)`; if (!a.t.beside || a.y - a.y0 > 4) { const right = a.x > a.p[0]; d += `M${a.p[0].toFixed(1)} ${a.p[1].toFixed(1)}L${(right ? a.x - 5 : a.x + a.t.w + 5).toFixed(1)} ${(a.y + Math.min(a.t.h / 2, 10)).toFixed(1)}`; } }); this.leads.setAttribute("d", d);
    }
    tell(title = "", text = "") { this.says.replaceChildren(...(title ? [el("b", {}, title), el("span", {}, text)] : [])); }

    // -- a program of cells -----------------------------------------------------------------------------------
    // Draws what a program describes. When only numbers changed, the picture stays as it is.
    async program(live, { grow = 1 } = {}) {
      const p = live.program, spec = p.spec, net = live.net, mark = JSON.stringify([net.groups.map(g => [g.key, g.n]), p.shapes, net.paths.map(q => [q.from.key, q.to.key, q.count, q.row.near]), net.senders.map(s => s.n), Object.keys(spec.stimuli || {}).length]); this.live = live; this.calling = mark;
      const same = this.mark === mark && this.scene && (this.scene.things && this.scene.things.length || this.scene === this.map); this.track = null; this.listen(live);
      if (!same) {
        const D = await this.diagram(p, net); if (this.calling !== mark) return; if (D) { this.got = [D]; this.mark = mark; this.level = "network"; this.build(live, this.got); this.steps(); return; }
        const holds = new Set(net.paths.filter(q => this.calms(q.row)).map(q => q.from.key)), names = net.groups.map(g => p.shapes[g.key] || (holds.has(g.key) ? "basket" : "small pyramidal")), got = await Promise.all(names.map((n, k) => NL.shape(n, 1 + k % 3).catch(() => NL.shape("small pyramidal", 1)))); if (this.calling !== mark) return;
        if (this.level === "network" || this.level === "neuron" || !this.scene) this.build(live, got); this.got = got; this.mark = mark;
      } else if (this.scene.begin_) this.scene.begin_(live.size, live.row);
      if (this.scene && this.scene.things) this.scene.target = grow; this.grow = grow; this.steps(); if (this.level === "synapse" || this.level === "membrane") this.go(this.level, true);
    }
    // A program whose neurons all come from one published or own wiring diagram is drawn on that diagram, every neuron where it was found.
    async diagram(p, net) { const from = net.groups.map(g => (p.origin || {})[g.key]); if (!from.length || !from.every(Boolean) || new Set(from.map(f => f.diagram)).size > 1) return null; try { const D = NL.unpack(await NL.ask("/api/wiring/picture?name=" + encodeURIComponent(from[0].diagram), undefined, { raw: true })), cells = from.flatMap(f => f.rows); return cells.every(i => i < D.neurons) ? { map: D, cells } : null; } catch { return null; } }
    // The last four spikes of every neuron, for the light that runs along the fibres.
    listen(live) { if (this.heard === live) return; this.heard = live; const L = this.past = new Float64Array(live.cells * 4).fill(-1e12); live.ears.add((t, i) => { if (i >= live.cells) return; const q = i * 4; L[q + 3] = L[q + 2]; L[q + 2] = L[q + 1]; L[q + 1] = L[q]; L[q] = t; }); }
    buildMap(live, { map: D, cells }) {
      const net = live.net, W = this.map = this.fresh(c => new NL.Wiring3D(c)); if (!W) return; this.back = new Map(cells.map((c, k) => [c, k])); W.load(D); const at = Math.max(0, D.labels.findIndex(l => l.key === D.group)); W.colour(D.arrays["label" + at] || null); W.actors(Int32Array.from(cells), true);
      const rows = []; for (const q of net.paths) if (q.first && q.from.S) for (let i = 0; i < q.from.n; i++) for (let k = q.first[i]; k < q.first[i + 1]; k++) rows.push([cells[q.from.from + i], cells[q.to.from + q.to_[k]], Math.abs(q.weight[k]), 0]); rows.sort((a, b) => b[2] - a[2]); W.wires(Float32Array.from(rows.slice(0, D.worm ? 300 : 900).flat()), false);
      const s = W.frame(); W.show_(s, true); W.now.dist = s.dist * 1.25; this.cellsWere = live.cells; this.untag();
    }
    get mapped() { return this.level === "network" && this.scene && this.scene === this.map; }
    calms(row) { return row.kind === "conductance" ? row.reversal < -60 : row.weight < 0; }
    build(live, got) {
      if (got[0] && got[0].map) { this.buildMap(live, got[0]); return; }
      const net = live.net, old = this.scene && this.scene.things ? { ...this.scene.now } : null, was = this.cellsWere; const s = this.scene && this.scene.things ? this.scene : this.fresh(c => new NL.Neurons3D(c)); if (!s) return; s.clear(); const few = live.cells <= 14, ring = net.paths.some(q => q.row.near) && live.cells > 14, places = NL.layout(net.groups.map(g => ({ count: g.n })), { ring, seed: 1 });
      s.begin_(live.size, live.row); if (!was) s.grown = .02; this.places = []; net.groups.forEach((g, k) => { let at = 0; const most = few ? 14 : 170, first = Math.min(g.n, Math.max(6, Math.round(most * g.n / live.cells))); s.cells(got[k], places[k].slice(0, first), { from: g.from, hue: k % 4, detail: live.cells <= 5 ? 2 : few ? 1 : live.cells <= 220 ? 1 : 1, seed: k + 1 }); if (g.n > first) s.cells(got[k], places[k].slice(first), { from: g.from + first, hue: k % 4, detail: 0, seed: k + 1 }); this.places.push(...places[k]); });
      const spot = (k, i, aim, axon) => { const sh = got[k], p = this.places[i], c = Math.cos(p[3]), d = Math.sin(p[3]); let best = null, top = 1e9; sh.x.forEach((o, q) => { const pt = sh.part[q], path = sh.path[q]; if (axon ? !(pt === 2 || pt === 6 || pt === 7) || path < 60 || path > 330 : !(pt === 3 || pt === 4 || pt === 1) || path > 230 || (path < 30 && pt !== 1)) return; const w = [p[0] + o[0] * c - o[1] * d, p[1] + o[0] * d + o[1] * c, p[2] + o[2]], far = V.len(V.sub(w, aim)) + (axon ? 0 : Math.abs(path - 90) * .35); if (far < top) { top = far; best = w; } }); return best || p.slice(0, 3); };
      const wires = [], lots = NL.lots(7), all = net.paths.reduce((n, q) => n + q.count, 0), most = few ? 160 : 700; const groupAt = q => net.groups.indexOf(q);
      for (const q of net.paths) {
        const share = Math.min(1, most / Math.max(1, all)), src = groupAt(q.from), dst = groupAt(q.to); let made = 0; const add = (i, j) => { const from = q.from.from + i, to = q.to.from + j, B = this.places[to]; if (!B) return; let a, b; if (src >= 0) { const A = this.places[from]; a = few ? spot(src, from, B, true) : [A[0], A[1], A[2] - 8]; b = few ? spot(dst, to, a, false) : V.add(B.slice(0, 3), [lots.normal() * 9, lots.normal() * 9, lots.normal() * 14]); } else { const k = q.from.from + i, w = lots() * 6.28, far = few ? 330 : 420 + Math.sqrt(live.cells) * 26; a = [B[0] + Math.cos(w) * far * .5 + (lots() - .5) * 90, B[1] + Math.sin(w) * far * .5, B[2] + far * (.8 + lots() * .4)]; b = few ? spot(dst, to, a, false) : B.slice(0, 3); } const d = V.sub(b, a), len = V.len(d), bend = [lots.normal() * len * .16, lots.normal() * len * .16, (src >= 0 ? -.18 : .1) * len + lots.normal() * len * .1]; wires.push({ from, to, a, b: V.add(V.add(a, d, .3), bend), c: V.add(V.add(a, d, .72), bend, .6), d: b, delay: q.row.delay / live.row, hue: src >= 0 ? src % 4 : 3, r: few ? .85 : .5, knob: few ? 1.5 : 1.1, path: q }); made++; };
        if (q.uniform) { for (let i = 0; i < q.from.n; i++) for (let j = 0; j < q.to.n; j++) if (!(q.same && i === j) && lots() < share) add(i, j); } else for (let i = 0; i < q.from.n; i++) for (let k = q.first[i]; k < q.first[i + 1]; k++) if (lots() < share) add(i, q.to_[k]);
      }
      s.wires(wires); this.wires = wires;
      this.tips = []; if (few) for (const push of net.pushes) for (let i = push.a; i < push.b; i++) { const p = this.places[push.group.from + i]; if (p) this.tips.push([s.pipette([p[0] - 3, p[1] - 3, p[2] + 6], { hue: NL.HUE.d }), push.row]); }
      const span = Math.max(500, s.frame().dist * .45); s.scenery(span, few ? [0, 0, 60] : [0, 0, 0]); s.surround = this.surround; s.target = this.grow || 1; this.cellsWere = live.cells;
      if (old && was === live.cells) s.show_(old, true); else { this.home(!old); if (!old) { const g = s.frame(1); s.now.dist = s.view.dist = g.dist * .62; s.show_({ ...g, yaw: .5, pitch: live.cells > 14 ? .38 : .1 }); s.now.yaw = s.view.yaw = -.15; } }
      this.untag(); if (few && live.cells > 1) net.groups.forEach(g => { for (let i = 0; i < g.n; i++) { const p = this.places[g.from + i]; this.tag(`c${g.from + i}`, p.slice(0, 3), live.name(g.from + i), "", true); } });
    }
    // The ladder of scales. The page can hide the ones that make no sense.
    steps() {
      const L = this.live, T = this.track, has = L ? [["network", L.cells > 1 ? "Network" : "Neuron"], ...(L.net.paths.length ? [["synapse", "Synapse"]] : []), ["membrane", "Membrane"]] : T && T.head.kind === "cell" ? [["network", "Neuron"], ["membrane", "Membrane"]] : []; if (!has.some(h => h[0] === this.level)) this.level = "network"; const mark = JSON.stringify([has, this.level]); if (mark === this.stepsMark) return; this.stepsMark = mark; this.ladder.replaceChildren(...(has.length > 1 ? [NL.segment({ label: "How close", quiet: true, options: has, value: this.level, onChange: v => this.go(v) }).host] : []));
    }
    go(level, again = false) {
      if (level === this.level && !again) return; this.level = level; const L = this.live; this.untag(); this.tell(); this.onLevel(level);
      if (level === "network") { this.scene.close(); this.scene.canvas.remove(); this.scene = null; const was = this.cellsWere; if (L && this.got) { this.cellsWere = was; this.build(L, this.got); if (this.scene) this.scene.grown = this.grow || 1; } else if (this.track) this.play(this.track, true); }
      if (level === "membrane") { const kinds = this.kindsNow(); this.fresh(c => new NL.Membrane3D(c, kinds.length ? kinds : [{ name: "leak", ion: "leak", count: 3, parts: 2 }])); this.kinds = kinds; this.most = kinds.map(() => 1e-9); const gated = kinds.filter(k => k.ion !== "leak"); this.tell("", ""); this.names = [...new Map(kinds.map(k => [k.name, k])).values()]; if (!gated.length) this.tell("Only a leak so far", "This neuron has no gates yet. Write an equation for one, and its channels appear in this membrane."); }
      if (level === "synapse") { const paths = L.net.paths, q = this.path && paths.includes(this.path) ? this.path : paths.find(p => { const g = L.groupOf(L.chosen); return p.to === g || p.from === g; }) || paths[0]; this.path = q; this.pair = [q.from.from, q.to.from]; if (!q.uniform) { for (let i = 0; i < q.from.n; i++) if (q.first[i + 1] > q.first[i]) { this.pair = [q.from.from + i, q.to.from + q.to_[q.first[i]]]; break; } } this.pullMost = 1e-9; this.lastSpike = L.last[this.pair[0]]; this.fresh(c => new NL.Synapse3D(c, { holds: this.calms(q.row) })); this.tell(`${L.name(this.pair[0])} ${this.calms(q.row) ? "calms" : "excites"} ${L.name(this.pair[1])}`, "Each spike of the first releases vesicles. The receptors of the second open, and close again."); }
      this.steps();
    }
    kindsNow() { const count = { Na: 9, K: 7, Ca: 5, Cl: 5, leak: 3, other: 6 }; if (this.live) { const g = this.live.groupOf(this.live.chosen), rows = this.live.program.equations[g.M.name] || this.live.program.equations[this.live.program.spec.groups[g.key].neuron] || []; return NL.channels(rows, g.M).map(k => ({ ...k, count: count[k.ion] || 5 })); } if (this.track && this.track.kinds) return this.track.kinds; return []; }

    // -- every frame ---------------------------------------------------------------------------------------------
    start() { this.loop.start(); } show(on) { this.loop.show(on); if (!on && this.scene) this.tip.style.opacity = 0; } stop() { this.loop.stop(); }
    frame(dt, now) {
      if (this.before) this.before(dt, now); const s = this.scene, L = this.live; if (!s) return; 
      if (this.level === "network" && s.things) { s.chosen = L && L.cells > 1 ? L.chosen : -1; if (L && this.tips) for (const [t, row] of this.tips) t.live = Math.abs(NL.envelope(row, L.time)); }
      if (L && this.mapped) { const P = this.past, A = s.ages, k = 1 / L.pace, t = L.time; for (let i = 0; i < P.length; i++) A[i] = (t - P[i]) * k; const c = L.cells > 1 && L.chosen > 0 ? this.got[0].cells[L.chosen] : -1; if (c !== this.ringed) { this.ringed = c; s.marks({ chosen: c < 0 ? [] : [c] }); } }
      if (this.track && this.track.frame && (this.level === "brain" || (this.level === "network" && s.things))) this.track.frame(s);
      if (this.level === "membrane" && this.kinds) { const env = L ? L.numbers(L.program.spec.groups[L.groupOf(L.chosen).key].neuron) : this.track.env(); if (env) { const pairs = this.kinds.map(k => k.open ? k.open(env) : NL.openness(k, env)); s.set(pairs.map(p => p[0]), pairs.map(p => p[1] * -1), env.v ?? -65); this.kinds.forEach((k, i) => { const g = s.gates.find(q => q.kind === i); if (g) this.tag("k" + i, [g.at[0], g.at[1], 6.4], k.name === "leak" ? "Leak" : k.name, k.gates && k.gates.length || k.gate ? `${Math.round(pairs[i][0] * 100)}% open` : ""); }); } }
      if (this.level === "synapse" && L) { const at = L.last[this.pair[0]] + this.path.row.delay; if (at > this.lastSpike && L.time >= at) { this.lastSpike = at; s.spike(1); } const c = this.path.channel, j = this.pair[1] - this.path.to.from, x = this.path.row.kind === "kick" ? Math.exp(-(L.time - this.lastSpike) / 2) : Math.abs((c.slow[j] || 0) - (c.fast ? c.fast[j] : 0)); this.pullMost = Math.max(this.pullMost, x); s.pull = x / this.pullMost; }
      this.owed = Math.min(.05, (this.owed || 0) + dt); if (this.busy(s, now)) return; s.draw(this.owed); this.owed = 0; this.sent = [s, now, s.gl.fenceSync(s.gl.SYNC_GPU_COMMANDS_COMPLETE, 0)]; s.gl.flush(); this.label(s);
      const w = !s.invented && (this.level === "network" || this.level === "wiring") ? [1, "µm"] : null; this.scale.style.display = w ? "" : "none"; if (w) { const per = s.micron, nice = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000].reduce((a, b) => b / per < 120 ? b : a, 1); if (nice !== this.nice || Math.abs(per - (this.per || 0)) > per * .01) { this.nice = nice; this.per = per; this.scale.firstChild.textContent = `${nice} µm`; this.scale.lastChild.style.width = nice / per + "px"; } }
    }
    // Is the graphics card still at work on the last picture? Then the next one waits, or pictures would pile up and every touch would answer late.
    // A slow card gets fewer pixels, so that the movement stays smooth.
    busy(s, now) {
      if (!this.sent) return false; const [was, at, fence] = this.sent, gl = was.gl; if (was !== s || gl.isContextLost()) { this.sent = null; this.times = []; return false; }
      const took = now - at; if (gl.getSyncParameter(fence, gl.SYNC_STATUS) !== gl.SIGNALED && took < 5000) return true; gl.deleteSync(fence); this.sent = null;
      const T = this.times = [...(this.times || []), took]; if (T.length < (took > 200 ? 2 : 24)) return false; const mid = [...T].sort((a, b) => a - b)[T.length >> 1]; this.times = [];
      if (NL.fine) return false; if (mid > 45 && s.quality > .5) { s.quality = Math.max(.5, s.quality * clamp(Math.sqrt(30 / mid), .5, .85)); this.fell = (this.fell || 0) + 1; } else if (mid < 20 && s.quality < 1 && (this.fell || 0) < 3) s.quality = Math.min(1, s.quality * 1.2);
      return false;
    }
    close() { this.loop.stop(); this.look.disconnect(); if (this.scene) this.scene.close(); }
  };
})(globalThis.NL || (globalThis.NL = {}));
