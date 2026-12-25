// Pictures that a script made: a neuron with its shape, a network, or the whole brain. They can be played, slowed down, and looked into.
"use strict";
(NL => {
  const el = NL.el, num = NL.num, clamp = NL.clamp;

  // -- the gates of a patch of membrane, as in engine/cable.py -------------------------------------------------
  const ratio = (x, w) => { const y = x / w; return Math.abs(y) < 1e-6 ? w * (1 + y / 2) : x / (1 - Math.exp(-y)); };
  NL.gates = {
    cortex(v) { const u = v + 58, p = 1 / (1 + Math.exp(-(v + 35) / 10)), slow = 608 / (3.3 * Math.exp((v + 35) / 20) + Math.exp(-(v + 35) / 20)); return { m: [.32 * ratio(u - 13, 4), .28 * ratio(-(u - 40), 5)], h: [.128 * Math.exp(-(u - 17) / 18), 4 / (1 + Math.exp(-(u - 40) / 5))], n: [.032 * ratio(u - 15, 5), .5 * Math.exp(-(u - 10) / 40)], p: [p / slow, (1 - p) / slow] }; },
    squid(v) { return { m: [.1 * ratio(v + 40, 10), 4 * Math.exp(-(v + 65) / 18)], h: [.07 * Math.exp(-(v + 65) / 20), 1 / (1 + Math.exp(-(v + 35) / 10))], n: [.01 * ratio(v + 55, 10), .125 * Math.exp(-(v + 65) / 80)], p: [0, 1] }; },
  };

  NL.Track = class {
    // BASE is where the server keeps it: BASE.json, BASE.bin, BASE.end.
    constructor(base) { this.base = base; this.t = 0; this.on = true; this.pace = 40; this.bytes = 0; this.frames = 0; this.data = new Uint16Array(0); this.tail = null; this.rows = []; this.kinds = null; }
    async open() { if (this.head) return this; const h = this.head = await NL.ask(this.base + ".json"); this.items = h.items; this.scaleUp = (h.high - h.low) / 65535; if (h.kind === "cell") this.asCell(); if (h.kind === "network") this.asNetwork(); if (h.kind === "brain") this.asBrain(); return this; }
    async pull({ done = true } = {}) {
      if (this.busy || this.tail) return; this.busy = true;
      try {
        for (;;) { if (!this.items) break; const got = new Uint8Array(await NL.ask(`${this.base}.bin?from=${this.bytes}`, undefined, { raw: true })); if (!got.length) break; const want = (this.bytes + got.length) / 2; if (want > this.data.length) { const more = new Uint16Array(Math.max(want, this.data.length * 1.7 | 0)); more.set(this.data); this.data = more; } new Uint8Array(this.data.buffer).set(got, this.bytes); this.bytes += got.length; this.frames = Math.floor(this.bytes / 2 / this.items); if (got.length < 7e6) break; }
        if (done) { this.tail = await NL.ask(this.base + ".end"); if (this.head.kind === "network") this.spikes = this.tail.spikes[0].map((t, i) => [t, this.tail.spikes[1][i]]).sort((a, b) => a[0] - b[0]); if (this.onTail) this.onTail(); }
      } finally { this.busy = false; }
      if (this.head.kind === "brain") this.average();
    }
    value(frame, item) { return this.head.low + this.data[frame * this.items + item] * this.scaleUp; }
    get end() { return this.head.kind === "network" ? (this.tail ? this.head.duration : 0) : Math.max(0, this.frames - 1) * this.head.step; }
    // MS of the simulation go by. At the end it starts again, but only once everything has arrived.
    move(ms) {
      if (!this.on || ms <= 0) return; const was = this.t; this.t += ms; if (this.t >= this.end) { if (this.tail && was > 0 && this.end > 0) { this.t = this.head.kind === "network" ? 0 : 0; this.again = true; } else this.t = this.end; }
      if (this.head.kind === "network") this.flashes(was); if (this.head.kind === "brain") this.waves(was);
    }
    at(f = this.t / this.head.step) { return clamp(Math.floor(f), 0, Math.max(0, this.frames - 1)); }

    // -- one neuron --
    asCell() { const h = this.head, sq = h.channels === "squid"; this.act = new Float32Array(this.items); this.chosen = 0; this.point = 0; this.first = new Int32Array(this.items).fill(-1); h.shape.piece.forEach((p, i) => { if (this.first[p] < 0) this.first[p] = i; }); this.curves = true; const M = h.membrane, on = k => M[k].some(x => x > 0); this.kinds = [...(on("sodium") ? [{ name: "Sodium", ion: "Na", count: 9, parts: 4, gates: ["m", "h"], open: e => [e.m ** 3 * e.h, M.sodium[this.chosen] * e.m ** 3 * e.h * (e.v - M.pull.sodium) * 10] }] : []), ...(on("potassium") ? [{ name: "Potassium", ion: "K", count: 7, parts: 4, gates: ["n"], open: e => [e.n ** 4, M.potassium[this.chosen] * e.n ** 4 * (e.v - M.pull.potassium) * 10] }] : []), ...(on("slow") && !sq ? [{ name: "Slow potassium (M)", ion: "K", count: 4, parts: 4, gates: ["p"], open: e => [e.p, M.slow[this.chosen] * e.p * (e.v - M.pull.potassium) * 10] }] : []), { name: "Leak", ion: "leak", count: 3, parts: 2, open: e => [1, M.leak[this.chosen] * (e.v - M.pull.leak) * 10] }]; }
    choose(point) { if (this.head.kind === "cell") { this.point = point; const p = this.head.shape.piece[point]; if (p !== undefined && p !== this.chosen) { this.chosen = p; this.memo = null; } } else this.chosen = point; }
    // The gates of the chosen piece, worked out again from its recorded voltage.
    env() {
      if (!this.frames) return null; const f = this.at(), M = this.head.membrane, k = this.chosen, rates = this.head.channels === "squid" ? NL.gates.squid : NL.gates.cortex, shift = M.shift[k], shut = M.shut[k], at = v => { const a = rates(v - shift), b = shut ? rates(v - shift + shut) : a; return { ...a, h: b.h }; };
      let q = this.memo; if (!q || q.f > f) { const v = this.value(0, k), r = at(v); q = this.memo = { f: 0, x: ["m", "h", "n", "p"].map(g => r[g][0] / (r[g][0] + r[g][1])) }; }
      while (q.f < f) { const a = this.value(q.f, k), b = this.value(q.f + 1, k), many = Math.max(1, Math.ceil(this.head.step / .05)), h = this.head.step / many; for (let s = 0; s < many; s++) { const r = at(a + (b - a) * (s + .5) / many); ["m", "h", "n", "p"].forEach((g, i) => { const [up, down] = r[g], rate = up + down; q.x[i] = up / rate + (q.x[i] - up / rate) * Math.exp(-h * rate); }); } q.f++; }
      const [m, h, n, p] = q.x; return { v: this.value(f, k), m, h, n, p };
    }
    place(piece = this.chosen) { const PART = { 1: "cell body", 2: "axon", 3: "dendrite", 4: "apical dendrite", 5: "start of the axon", 6: "axon under myelin", 7: "node of Ranvier" }, s = this.head.shape, i = this.first[piece]; return `${PART[s.part[i]] || "membrane"}${piece ? `, ${Math.round(s.path[i])} µm out` : ""}`; }

    // -- a network --
    asNetwork() { const G = this.head.groups; this.size = Math.max(...G.map(g => g[2])); this.cells = this.size; this.net = { groups: G.map(g => ({ key: g[0], from: g[1], n: g[2] - g[1], kind: g[3] })) }; this.act = new Float32Array(this.size); this.spikes = []; this.window = Math.min(600, this.head.duration); this.curves = true; this.chosen = -1; }
    get time() { return this.t; } hue(i) { return this.net.groups.findIndex(g => i >= g.from && i < g.from + g.n) % 4; }
    flashes(was) { const d = this.t - was; if (this.again) { this.again = false; this.act.fill(0); return; } const s = this.rowStep, S = this.spikes; let k = this.next || 0; if (!S.length || (S[k - 1] && S[k - 1][0] > was)) k = Math.max(0, S.findIndex(q => q[0] >= was)); const fade = Math.exp(-s / Math.max(1, this.pace * .06)); for (let t = was; t < this.t; t += s) { for (let i = 0; i < this.size; i++) this.act[i] *= fade; while (k < S.length && S[k][0] < t + s) this.act[S[k++][1]] = 1; this.rows.push(this.act.slice()); } if (this.rows.length > 30) this.rows.splice(0, this.rows.length - 30); this.next = k; }

    // -- the brain --
    asBrain() { this.mean = new Float32Array(this.items); this.spread = new Float32Array(this.items).fill(4); this.chosen = -1; this.shown = new Float32Array(this.items); this.curves = true; this.window = Math.min(3000, this.head.duration); }
    average() { const n = this.items, F = this.frames, step = Math.max(1, Math.floor(F / 600)); if (!F) return; const s = new Float64Array(n), q = new Float64Array(n); let c = 0; for (let f = 0; f < F; f += step) { for (let i = 0; i < n; i++) { const v = this.value(f, i); s[i] += v; q[i] += v * v; } c++; } for (let i = 0; i < n; i++) { this.mean[i] = s[i] / c; this.spread[i] = Math.sqrt(Math.max(0, q[i] / c - this.mean[i] ** 2)); } }
    waves(was) { if (!this.frames) return; const n = this.items, a = Math.max(0, this.at(was / this.head.step)), b = this.at(); for (let f = Math.max(a, b - 24); f < b; f++) { const row = new Float32Array(n); for (let i = 0; i < n; i++) row[i] = clamp((this.value(f, i) - this.mean[i]) / 9, 0, 1); this.rows.push(row); } if (this.rows.length > 40) this.rows.splice(0, this.rows.length - 40); }
    // Slow enough to follow, single waves are shown. Faster than that, their size, so that nothing flickers.
    level() { const f = this.at(), n = this.items; if (!this.frames) return this.shown; if (this.pace <= 300) for (let i = 0; i < n; i++) this.shown[i] = clamp((this.value(f, i) - this.mean[i]) / 11, -1, 1); else { const w = Math.round(180 / this.head.step), a = Math.max(0, f - w); for (let i = 0; i < n; i++) { let s = 0; for (let k = a; k <= f; k += 2) s += Math.abs(this.value(k, i) - this.mean[i]); this.shown[i] = clamp(s / ((f - a) / 2 + 1) / 8, 0, 1); } } return this.shown; }

    // -- what the pointer says --
    told(p) { if (this.head.kind === "cell") { const k = this.head.shape.piece[p.point]; return [this.place(k), `${num(this.value(this.at(), k), 3)} mV now`]; } if (this.head.kind === "network") { const g = this.net.groups.find(q => p.cell >= q.from && p.cell < q.from + q.n); return g ? [`${g.key} ${p.cell - g.from + 1}`, `${num(this.spikes.filter(s => s[1] === p.cell).length / this.head.duration * 1000)} spikes per second`] : null; } return null; }
    // Its curves, on a canvas of a chart.
    chart(g, w, h, chart) {
      const C = NL.C, T = this.t;
      if (this.head.kind === "cell") {
        const b = chart.box = { x: 48, y: 16, w: w - 62, h: h - 40 }, H = this.head, lines = [...(H.watched || [["soma", 0]])]; if (!lines.some(l => l[1] === this.chosen)) lines.push([this.place(), this.chosen]); const rows = lines.slice(-4), [px, py] = NL.axes(g, b, [0, H.duration], [-95, 50], { xlabel: "ms", ylabel: "mV" }), last = this.frames - 1, jump = Math.max(1, Math.floor(this.frames / b.w / 2));
        NL.clip(g, b, () => rows.forEach(([, k], q) => { g.strokeStyle = C[NL.hueOf(q)]; g.lineWidth = k === this.chosen ? 2 : 1.6; g.beginPath(); for (let f = 0; f <= last; f += jump) { let v = this.value(f, k); if (jump > 1) { let hi = -999, lo = 999; for (let z = f; z < Math.min(last + 1, f + jump); z++) { const u = this.value(z, k); if (u > hi) hi = u; if (u < lo) lo = u; } v = hi > -30 ? hi : (hi + lo) / 2; } const x = px(f * H.step), y = py(v); f ? g.lineTo(x, y) : g.moveTo(x, y); } g.stroke(); })); NL.line(g, [[px(T), b.y], [px(T), b.y + b.h]], C.ink, 1);
        let x = b.x + 8; rows.forEach(([name], q) => { g.fillStyle = C[NL.hueOf(q)]; g.fillRect(x, 6, 12, 3); g.fillStyle = C.ink; g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(name, x + 17, 8); x += g.measureText(name).width + 34; });
      } else if (this.head.kind === "network") {
        const G = this.net.groups, n = this.size, rate = h > 150 ? Math.min(60, h * .3) : 0, b = chart.box = { x: 48, y: 16, w: w - 62, h: h - 40 - (rate ? rate + 12 : 0) }, D = this.head.duration, [px, py] = NL.axes(g, b, [0, D], [n, 0], { xlabel: rate ? "" : "ms", xtext: rate ? () => "" : undefined, yticks: G.map(q => q.from + q.n / 2), ytext: v => (G.find(q => Math.abs(q.from + q.n / 2 - v) < .01) || {}).key || "" }), s = clamp(b.h / n, 1.1, 4);
        for (const [t, i] of this.spikes) { g.fillStyle = C[NL.hueOf(this.hue(i))]; g.fillRect(px(t) - .7, py(i + .5) - s / 2, 1.4, s); } NL.line(g, [[px(T), b.y], [px(T), b.y + b.h + (rate ? rate + 12 : 0)]], C.ink, 1);
        if (rate) { const q = { x: b.x, y: b.y + b.h + 12, w: b.w, h: rate }, m = Math.min(220, Math.round(b.w / 3)), bin = D / m, c = G.map(() => new Float32Array(m)); for (const [t, i] of this.spikes) c[this.hue(i)][Math.min(m - 1, Math.floor(t / bin))]++; const top = Math.max(5, ...c.map((r, k) => Math.max(...r) / G[k].n / bin * 1000)), [ax, ay] = NL.axes(g, q, [0, D], [0, top], { xlabel: "ms", yticks: [0, +top.toPrecision(2)], ytext: v => v ? `${num(v)} Hz` : "0" }); NL.clip(g, q, () => c.forEach((r, k) => NL.line(g, [...r].map((v, j) => [ax((j + .5) * bin), ay(v / G[k].n / bin * 1000)]), C[NL.hueOf(k)], 1.6))); }
      } else if (NL.brainMemo) NL.brainWaves(g, w, h, chart, this);
    }
  };
  // Activity of parts of the brain, one line each. SOURCE has value(frame, region), frames, mean, head.step, t.
  NL.brainWaves = (g, w, h, chart, S) => {
    const C = NL.C, R = NL.brainMemo.head.regions, b = chart.box = { x: Math.min(118, w * .24), y: 8, w: w - Math.min(118, w * .24) - 14, h: h - 32 }, window_ = S.window, t1 = Math.max(window_, S.t), t0 = t1 - window_, parts = [["Frontal", r => r.lobe === "Frontal"], ["Parietal", r => r.lobe === "Parietal"], ["Temporal", r => r.lobe === "Temporal"], ["Occipital", r => r.lobe === "Occipital"], ["Deep", r => r.lobe === "Deep"]].map(([n, f]) => [n, R.map((r, i) => f(r) ? i : -1).filter(i => i >= 0)]); if (S.chosen >= 0) parts.unshift([R[S.chosen].title, [S.chosen]]);
    const [px] = NL.axes(g, b, [t0, t1], [0, 1], { xlabel: "s", yticks: [], xtext: v => num(v / 1000) }), each = b.h / parts.length, step = S.head.step, f1 = Math.floor(Math.min(S.t, (S.frames - 1) * step) / step), jump = Math.max(1, Math.floor((window_ / step) / b.w)); g.textBaseline = "middle";
    // Every line has the same scale, which a bar on the right tells. It changes in steps, so that waves keep their size while they pass.
    const from = Math.max(0, S.oldest || 0, Math.floor(t0 / step)), rows = parts.map(([, list]) => { const out = []; for (let f = from; f <= f1; f += jump) { let s = 0; for (const i of list) s += S.value(f, i) - S.mean[i]; out.push([f, s / list.length]); } return out; }); let most = 0; for (const r of rows) for (const [, v] of r) most = Math.max(most, Math.abs(v)); const steps = [.5, 1, 2, 5, 10, 20, 50], bar = chart.bar = chart.bar && most < chart.bar * 1.05 && most > chart.bar * .3 ? chart.bar : steps.find(q => q >= most * .98) || 50, tall = each * .5 / bar;
    NL.clip(g, { ...b, y: 0, h: h }, () => rows.forEach((r, k) => { const mid = b.y + each * (k + .5); g.strokeStyle = S.chosen >= 0 && !k ? C.d : C.b; g.lineWidth = 1.5; g.beginPath(); r.forEach(([f, v], q) => { const x = px(f * step), y = mid - clamp(v, -bar, bar) * tall; q ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke(); }));
    { const x = b.x + b.w - 6, y = b.y + 4; NL.line(g, [[x, y], [x, y + bar * tall]], C.soft, 1.5); g.fillStyle = C.soft; g.textAlign = "right"; g.fillText(`${num(bar)} mV`, x - 7, y + bar * tall / 2); }
    g.textAlign = "right"; parts.forEach(([name], k) => { g.fillStyle = k || S.chosen < 0 ? C.soft : C.ink; let t = name; while (g.measureText(t).width > b.x - 12 && t.length > 6) t = t.slice(0, -2).replace(/…?$/, "…"); g.fillText(t, b.x - 9, b.y + each * (k + .5)); });
  };

  // -- the brain's shape, fetched once ----------------------------------------------------------------------------
  let brain = null; NL.brainData = () => brain || (brain = Promise.all([NL.ask("/brain/head.json"), NL.ask("/brain/mesh", undefined, { raw: "keep" }), NL.ask("/brain/scan", undefined, { raw: "keep" })]).then(([head, mesh, scan]) => NL.brainMemo = { head, mesh, scan }).catch(e => { brain = null; throw e; }));
  // How a brain is looked at. Every view is a few numbers of the scene.
  NL.VIEWS = { surface: ["Surface", { glass: 0, links: 0, cut: 0, burst: 0, dist: 1 }], paths: ["Pathways", { glass: 1, links: 1, cut: 0, burst: 0, dist: 1 }], inside: ["Inside", { glass: 0, links: 0, cut: 1, axis: 0, at: 2, burst: 0, dist: 1 }], open: ["Opened", { glass: 0, links: 0, cut: 0, burst: 1, dist: 1 }] };
  NL.viewBrain = (scene, name) => { Object.assign(scene.view, NL.VIEWS[name][1]); scene.viewed = name; if (name === "inside") scene.look(Math.PI / 2, .12); else if (name === "open") scene.look(Math.PI, .16); else if (scene.goal === null || name === "surface") scene.look(2.68, .2); };

  // Plays a track on the stage.
  NL.Stage.prototype.play = async function (track, again = false) {
    const h = track.head; this.live = null; this.track = track; this.mark = ""; this.cellsWere = 0; this.got = null; if (!again) this.level = "network"; this.tips = []; this.kinds = track.kinds;
    if (h.kind === "cell") {
      const s = this.fresh(c => new NL.Neurons3D(c)); if (!s) return; s.cells(h.shape, [[0, 0, 0, 0]], { from: 0, hue: 0, detail: 2, seed: 1 }); s.pieces(track.act); s.target = s.grown = 1; const at = p => h.shape.x[track.first[p]] || [0, 0, 0], frame = s.frame(); s.scenery(Math.max(420, frame.dist * .5), [0, 0, frame.z]); s.surround = this.surround;
      const tools = []; for (const q of h.inputs || []) { if (q.kind === "current") { const p = at(q.piece), t = s.pipette([p[0] - 2, p[1] - 2, p[2] + 4], { hue: NL.HUE.d }); tools.push([t, q]); this.tag(`i${tools.length}`, p, "Pipette", `${num(q.size)} nA`); } if (q.kind === "field") { s.pipette(q.at, { kind: "wire", hue: NL.HUE.d }); this.tag(`f${tools.length}`, q.at, "Stimulating electrode"); } if (q.kind === "synapse") { const p = at(q.piece), out = [p[0] * 1.25 + 60, p[1] * 1.25 + 70, p[2] + 60], w = { from: q.piece, to: q.piece, a: out, b: [p[0] + 45, p[1] + 40, p[2] + 30], c: [p[0] + 14, p[1] + 16, p[2] + 8], d: p, delay: 0, hue: q.pull < -50 ? 1 : 3, r: .7, knob: 1.6 }; (this.feet = this.feet || []).push(w); this.tag(`s${this.feet.length}`, p, "Synapse", q.pull < -50 ? "calms" : "excites"); } }
      if (this.feet) { s.wires(this.feet); this.feet = null; } for (const [name, p] of h.ears || []) { s.pipette(p, { kind: "wire", hue: NL.HUE.a }); this.tag("e" + name, p, name, "listens"); }
      track.frame = scene => { const f = track.at(), n = track.items, a = track.act, H = track.head, rest = track.rest ?? (track.frames ? track.rest = track.value(0, 0) : -72); if (track.frames) for (let i = 0; i < n; i++) a[i] = (track.value(f, i) - rest) / (32 - rest); scene.pieces(a); for (const [t, q] of tools) t.live = track.t >= q.start && track.t < (q.stop ?? 1e9) ? 1 : 0; }; if (!again) this.home(true);
    }
    if (h.kind === "network") {
      const G = track.net.groups, holds = new Set(h.paths.filter(p => p.holds).map(p => p.from)), names = G.map(g => holds.has(g.key) ? "basket" : "small pyramidal"), got = await Promise.all(names.map((n, k) => NL.shape(n, 1 + k % 3))); if (this.track !== track) return; const s = this.fresh(c => new NL.Neurons3D(c)); if (!s) return;
      const show = Math.min(1, 900 / track.size), few = track.size <= 14, count = G.map(g => Math.max(1, Math.round(g.n * show))), ring = h.paths.some(p => p.near) && !few, places = NL.layout(count.map(count_ => ({ count: count_ })), { ring, seed: 1 }); track.rowStep = Math.max(.5, track.size > 400 ? 1 : .5); const total = count.reduce((a, b) => a + b, 0), from = []; let at = 0; count.forEach((c, k) => { from.push(at); at += c; }); s.begin_(total, track.rowStep); s.grown = .05; s.target = 1;
      const real = new Int32Array(total); G.forEach((g, k) => { for (let i = 0; i < count[k]; i++) real[from[k] + i] = g.from + Math.floor((i + .5) * g.n / count[k]); const first = few ? count[k] : Math.min(count[k], Math.max(6, Math.round(170 * count[k] / total))); s.cells(got[k], places[k].slice(0, first), { from: from[k], hue: k % 4, detail: few ? 2 : 1, seed: k + 1 }); if (count[k] > first) s.cells(got[k], places[k].slice(first), { from: from[k] + first, hue: k % 4, detail: 0, seed: k + 1 }); });
      const lots = NL.lots(h.seed + 11), wires = [], key = Object.fromEntries(G.map((g, k) => [g.key, k])); for (const p of h.paths) { const a = key[p.from], b = key[p.to]; if (a === undefined || b === undefined) continue; for (let q = 0; q < Math.min(count[a] * count[b] * (p.chance || .2), 520 / h.paths.length); q++) { const i = Math.floor(lots() * count[a]); let j = Math.floor(lots() * count[b]); if (p.near) j = ((Math.round((i / count[a] + lots.normal() * p.near) * count[b]) % count[b]) + count[b]) % count[b]; if (a === b && i === j) continue; const A = places[a][i], B = places[b][j], x = [A[0], A[1], A[2] - 8], y = [B[0] + lots.normal() * 9, B[1] + lots.normal() * 9, B[2] + lots.normal() * 14], d = NL.V3.sub(y, x), len = NL.V3.len(d), bend = [lots.normal() * len * .16, lots.normal() * len * .16, -.18 * len]; wires.push({ from: from[a] + i, to: from[b] + j, a: x, b: NL.V3.add(NL.V3.add(x, d, .3), bend), c: NL.V3.add(NL.V3.add(x, d, .72), bend, .6), d: y, delay: p.delay / track.rowStep, hue: a % 4, r: .5, knob: 1.1 }); } }
      s.wires(wires); s.scenery(Math.max(500, s.frame().dist * .45)); s.surround = this.surround; const row = new Float32Array(total); track.real = real; track.frame = scene => { for (const r of track.rows) { for (let i = 0; i < total; i++) row[i] = r[real[i]]; scene.remember(row); } track.rows.length = 0; }; this.home(true); if (show < 1) this.tell("", `${total} of ${track.size} neurons are drawn.`);
    }
    if (h.kind === "brain") {
      const D = await NL.brainData(); if (this.track !== track) return; this.level = "brain"; const top = [...h.wires].sort((a, b) => b[2] - a[2]).slice(0, 420), most = Math.max(...top.map(w => w[2]), 1e-9), s = this.fresh(c => new NL.Brain3D(c, D.head, top.map(([a, b, w]) => ["", a, b, w / most]))); if (!s) return; NL.viewBrain(s, "surface"); await s.load(D.mesh.slice(0), D.scan.slice(0)); (h.off || []).forEach(i => s.off[i] = 1); const picks = NL.segment({ label: "How to look at it", quiet: true, options: Object.entries(NL.VIEWS).map(([k, v]) => [k, v[0]]), value: "surface", onChange: v => NL.viewBrain(s, v) }); this.ladder.replaceChildren(picks.host); this.stepsMark = "brain";
      track.frame = scene => { for (const r of track.rows) scene.remember(r); track.rows.length = 0; scene.value.set(track.level()); scene.chosen = track.chosen; if (track.tail && track.tail.notes) { const n = track.tail.notes.filter(q => q[0] <= track.t).pop(); const text = n && track.t - n[0] < Math.max(700, track.pace * 3) ? n[1] : ""; if (text !== track.said) { track.said = text; this.tell(text); } } };
    } else this.steps();
  };
})(globalThis.NL || (globalThis.NL = {}));
