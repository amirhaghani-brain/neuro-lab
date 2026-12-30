// The Bench: one running model with its picture, its clock and its charts. The page of models and every lesson are made of it.
"use strict";
(NL => {
  const el = NL.el, button = NL.button, num = NL.num, clamp = NL.clamp;

  // The kinds of neuron that a program needs, fetched once.
  const had = new Map(); NL.needs = p => Promise.all((p.scripts || []).map(src => { if (!had.has(src)) had.set(src, new Promise((ok, no) => { const s = el("script", { src }); s.onload = ok; s.onerror = () => { had.delete(src); no(new Error("A part of this model did not arrive. Try again.")); }; document.head.append(s); })); return had.get(src); }));
  // A program from text, or a model of the library by its name.
  NL.compile = async text => { const r = await NL.ask("/api/neuro", { text }); if (r.error) { const e = new Error((r.error.line ? `Line ${r.error.line}: ` : "") + r.error.message); e.line = r.error.line; throw e; } await NL.needs(r.program); return r.program; };
  NL.model = async name => { const m = await NL.ask("/api/model?name=" + encodeURIComponent(name)); await NL.needs(m.program); return m; };
  // How full a neuron is drawn: the more equations it has, the more it has grown.
  NL.complexity = p => { let n = 0; const kinds = new Set(Object.values(p.spec.groups).map(g => g.neuron)); for (const k of kinds) for (const r of p.equations[k] || []) n += { rate: 1.6, helper: .7, value: .35, fire: .5 }[r.kind] || 0; return clamp(.34 + n / Math.max(1, kinds.size) * .085, .3, 1); };

  // -- how often it fires, for every strength of the input --------------------------------------------------------
  // Runs copies of the program with other inputs, a little at every frame, so that the picture keeps moving.
  NL.rateCurve = (get, { path = "push_1.current", low, high, unit = "", many = 25, long = 600, height = null, tall = true, onPick = null } = {}) => {
    let points = [], job = null, now = null, mark = "", span = [low, high];
    const chart = NL.chart((g, w, h, c) => {
      const C = NL.C, b = c.box = { x: 48, y: 14, w: w - 62, h: h - 40 }, top = Math.max(20, ...points.map(p => p[1])) * 1.1, [px, py] = NL.axes(g, b, span, [0, top], { xlabel: unit ? `input, ${unit}` : "input", ylabel: "Hz" });
      NL.clip(g, { ...b, y: b.y - 6, h: b.h + 12 }, () => { const list = [...points].sort((p, q) => p[0] - q[0]); NL.line(g, list.map(([x, y]) => [px(x), py(y)]), C.a, 2); for (const [x, y] of list) NL.dot(g, px(x), py(y), 3, C.a, C.panel, 1.5); const L = get(); if (L && now !== null) { const y = L.hz(0, 1, 400); NL.line(g, [[px(now), b.y], [px(now), b.y + b.h]], C.edge, 1, [4, 4]); NL.dot(g, px(now), py(y), 6, C.ink, C.panel, 2); } });
    }, { tall, height, label: "Firing rate for every input", tip: u => { const x = span[0] + u * (span[1] - span[0]); let best = null; for (const p of points) if (!best || Math.abs(p[0] - x) < Math.abs(best[0] - x)) best = p; return best ? [`${num(best[0])} ${unit}`, `${num(best[1])} spikes per second`] : null; } });
    if (onPick) { chart.canvas.style.cursor = "crosshair"; chart.canvas.addEventListener("click", e => { const [u] = chart.at(e); if (u >= 0 && u <= 1) onPick(+(span[0] + u * (span[1] - span[0])).toPrecision(3)); }); }
    const net = x => { const L = get(), spec = JSON.parse(JSON.stringify(L.program.spec)), n = new NL.Net(spec, { seed: 1 }); n.set(path, x); return { n, x, hits: [] }; };
    chart.reset = (m = "") => { if (m === mark && points.length) return; mark = m; points = []; job = { k: 0, one: null }; };
    chart.span = (a, b) => { span = [a, b]; mark = ""; };
    chart.now = v => { now = v; };
    // Called at every frame; spends at most MS.
    chart.work = (ms = 5) => { if (!job || !get()) return; const stop = performance.now() + ms; while (performance.now() < stop) { if (!job.one) { if (job.k >= many) { job = null; break; } const order = job.k; job.one = net(span[0] + (span[1] - span[0]) * order / (many - 1)); } const o = job.one, end = Math.round(long / o.n.h); for (let i = 0; i < 40 && o.n.k < end; i++) o.n.step((t, who) => { if (who === 0 && t > long * .3) o.hits.push(t); }); if (o.n.k >= end) { const s = o.hits; points.push([o.x, s.length > 1 ? 1000 * (s.length - 1) / (s[s.length - 1] - s[0]) : 0]); job.one = null; job.k++; chart.draw(); } } };
    return chart;
  };

  // -- the Bench ------------------------------------------------------------------------------------------------------
  // CHARTS: which ones, in order, of volt, dots, plane, rate, maths. The first is shown.
  NL.Bench = class {
    constructor({ charts = ["volt", "plane"], onChoose = null, onFrame = null, small = false, clock = true, picture = true } = {}) {
      this.live = null; this.on = true; this.onFrame = onFrame; this.maths = new NL.Maths(); this.stage = new NL.Stage({ small, onChoose: p => { const L = this.live; if (!L || p.cell === undefined || p.cell >= L.cells) return; L.choose(p.cell); this.maths.show(L); if (this.stage.level === "membrane") this.stage.go("membrane", true); if (onChoose) onChoose(p.cell); } });
      const get = () => this.live, all = { volt: ["Voltage", () => NL.voltChart(get)], dots: ["Spikes", () => NL.rasterChart(get)], plane: ["Phase plane", () => NL.phaseChart(get)], rate: ["Input and rate", () => this.curve || (this.curve = NL.rateCurve(get, { onPick: v => this.onPick && this.onPick(v) }))], maths: ["Equations", () => ({ host: el("div", { class: "mathbox" }, this.maths.host), draw() {}, close() {} })] };
      this.kinds = charts; this.made = {}; this.all = all; this.views = el("div", { class: "views" }); this.body = el("div", { class: "charts" }, this.views);
      this.clock = NL.clock({ onPlay: on => { this.on = on; }, onAgain: () => this.again(), onPace: v => { this.pace = v; if (this.live) this.live.pace = v; } });
      this.host = el("div", { class: `bench${small ? " small" : ""}` }, picture ? this.stage.host : null, clock ? this.clock.host : null, charts.length ? this.body : null);
      this.stage.told = p => { const L = this.live, i = p.cell; if (!L || i === undefined || i >= L.cells) return null; const g = L.groupOf(i), v = g.S[g.M.iv][i - g.from]; return [L.name(i), `${num(v, 3)} mV now`, `${num(L.hz(i, 1, 1000), 2)} spikes per second`]; };
      this.stage.before = dt => this.frame(dt); this.picture = picture; if (!picture) this.loop = NL.loop(ms => this.frame(ms / 1000)); (this.loop || this.stage).start();
    }
    view(id) { this.want = id; this.seen(id); }
    seen(id) { this.now = id; for (const [k, c] of Object.entries(this.made)) c.host.hidden = k !== id; if (!this.made[id]) { const c = this.made[id] = this.all[id][1](); this.body.append(c.host); } this.made[id].draw(); const i = this.views.querySelector(`input[value="${id}"]`); if (i) i.checked = true; }
    tabs() { if (!this.kinds.length) return; const L = this.live, two = L.groupOf(L.chosen).M.states.length > 1, list = this.kinds.filter(k => k === "dots" ? L.cells > 1 : k === "plane" ? two && L.cells <= 14 : k === "rate" ? L.cells === 1 : true), mark = list.join(); if (mark !== this.tabbed) { this.tabbed = mark; this.views.replaceChildren(list.length < 2 ? el("span", { class: "only" }, this.all[list[0]][0]) : NL.segment({ label: "Chart", quiet: true, options: list.map(k => [k, this.all[k][0]]), value: list[0], onChange: v => this.view(v) }).host); } this.seen(list.includes(this.want) ? this.want : list[0]); }
    // Starts PROGRAM. KEEP: only its numbers changed, so the chosen neuron stays.
    run(program, { keep = false, grow = null, seed = null } = {}) {
      const was = this.live, L = new NL.Live(program, seed === null ? {} : { seed }); if (this.pace) L.pace = this.pace; else this.clock.pace(L.pace); if (was && keep && was.cells === L.cells) L.choose(was.chosen); this.live = L; this.program = program; this.tabs(); this.maths.show(L);
      if (this.picture) this.stage.program(L, { grow: grow ?? NL.complexity(program) }).catch(NL.trouble); this.clock.time(0); return L;
    }
    again() { if (!this.program) return; this.run(this.program, { keep: true }); if (!this.on) this.draw(); if (this.onAgain) this.onAgain(); }
    set(path, v) { return this.live ? this.live.net.set(path, v) : false; }
    play(on) { this.on = on; this.clock.set(on); }
    draw() { const c = this.made[this.now]; if (c) c.draw(); }
    frame(dt) {
      const L = this.live; if (!L) return; if (this.on) L.run(L.pace * Math.min(dt, .05), a => { const s = this.stage.scene; if (s && s.remember && this.stage.level === "network") s.remember(a); });
      if (this.curve && this.now === "rate") this.curve.work(6); if (this.kinds.includes("maths") ? this.now === "maths" : true) this.maths.tick(L); this.clock.time(L.time); this.draw(); if (this.onFrame) this.onFrame(L, dt);
    }
    show(on) { if (this.loop) this.loop.show(on); else this.stage.show(on); }
    close() { if (this.loop) this.loop.stop(); this.stage.close(); Object.values(this.made).forEach(c => c.close()); }
  };

  // -- the page of models ------------------------------------------------------------------------------------------------
  let listed = null; NL.models = () => listed || (listed = NL.ask("/api/models").then(r => r.models, e => { listed = null; throw e; })); NL.on("files", () => { listed = null; });
  NL.pages.models = {
    name: "Models", icon: "neuron", about: "Known neurons and networks, running, with a knob for every number", same: (a, b) => !b.fresh,
    open(host, params, ctx) {
      let m = null, knobs = [], preset = params.preset || "", turn = 0; const side = el("div", { class: "side" }), bench = new NL.Bench({ charts: ["volt", "dots", "plane", "rate", "maths"] }), box = el("div", { class: "withside" }, side, bench.host); host.append(box);
      const pick = NL.select({ label: "Model", options: [], onChange: v => load(v) }), about = el("p", { class: "about" }), from = el("p", { class: "from" }), chips = el("div", { class: "chips" }), list = el("div", { class: "knobs" }), doing = el("div", { class: "doing" }); side.append(pick.host, about, chips, list, doing, from);
      bench.onPick = v => { const k = knobs.find(q => q.path === "push_1.current"); if (k) { k.control.set(v); k.onInput(v); } };
      const changed = () => knobs.filter(k => Math.abs(k.control.value - k.usual) > 1e-9 * (1 + Math.abs(k.usual)));
      const paint = () => { chips.replaceChildren(...(m.presets.length > 1 ? m.presets.map(p => button(p.label, () => use(p.name), { kind: "chip", pressed: p.name === preset, title: p.about })) : [])); const p = m.presets.find(q => q.name === preset); about.textContent = p && p.name !== m.presets[0].name && p.about ? p.about : m.about; };
      const curve = () => { if (!bench.curve) return; const k = knobs.find(q => q.path === "push_1.current"); if (!k) return; bench.curve.span(k.low, k.high); bench.curve.reset(JSON.stringify([m.id, knobs.filter(q => q !== k).map(q => q.control.value)])); bench.curve.now(k.control.value); }; const curveSoon = NL.later(curve, 350);
      const use = name => {
        const p = m.presets.find(q => q.name === name); if (!p) return; preset = p.name; for (const k of knobs) { const key = k.path === "push_1.current" ? "I" : k.path.replace(/^A\./, ""); if (key in p.params) { k.usual = p.params[key]; k.control.set(p.params[key], p.params[key]); put(k, p.params[key]); } } bench.again(); paint(); curve(); ctx.keep(); NL.foot();
      };
      const put = (k, v) => { bench.set(k.path, v); if (k.path === "push_1.current" && bench.curve) bench.curve.now(v); };
      const load = async (id, first = {}) => {
        const mine = ++turn; let got; try { got = await NL.model(id); } catch (e) { NL.trouble(e); return; } if (mine !== turn) return; m = got; preset = m.presets.length ? m.presets[0].name : ""; pick.set(id); ctx.title(m.name); bench.pace = 0; bench.stage.mark = ""; bench.stage.cellsWere = 0;
        let part = null; const rows = []; knobs = m.knobs.map(k => { const row = { ...k, usual: k.value }; row.onInput = v => { put(row, v); if (k.path !== "push_1.current") curveSoon(); NL.foot(); ctx.keep(); }; row.control = NL.slider({ label: k.label, help: k.help, low: k.low, high: k.high, value: k.value, unit: k.unit, onInput: row.onInput }); if (k.part !== part) { part = k.part; if (part) rows.push(el("h3", {}, part)); } rows.push(row.control.host); if (k.help) row.control.host.title = k.help; return row; });
        list.replaceChildren(...rows); bench.run(m.program); if (m.sort === "cell") bench.all.rate[1](); curve(); paint(); from.textContent = m.reference ? `After ${m.reference}` : "";
        doing.replaceChildren(...[button("Open its equations", () => station(), { icon: "network", title: "The same model as a program that you can change" }), button("Export", () => { const t = program(); if (t) NL.open("export", { ...t, title: m.name, about: m.reference }, { beside: true }); }, { icon: "out", title: "The same model in Rust, C#, C, MATLAB, NEURON and more" }), button("Run and keep", () => NL.run(command()).then(() => NL.say("It runs in the engine. The result opens from Runs."), NL.trouble), { icon: "results", title: "Run it exactly, with the check of the time step, and keep the result" })]);
        if (first.preset && m.presets.some(p => p.name === first.preset)) use(first.preset); for (const [path, v] of Object.entries(first.set || {})) { const k = knobs.find(q => q.path === path); if (k) { k.control.set(v); put(k, v); } } NL.foot(); ctx.keep();
      };
      const command = () => { if (!m) return ""; const bits = changed().map(k => `-p ${k.path === "push_1.current" ? "I" : m.sort === "cell" ? k.path.replace(/^A\./, "") : k.path}=${NL.plain(k.control.value)}`).filter(b => !b.startsWith("-p noise")); return ["lab sim", m.id, m.sort === "cell" && preset && preset !== (m.presets[0] || {}).name ? preset : "", ...bits].filter(Boolean).join(" "); };
      // The model as a program, with the numbers as they stand now.
      const program = () => { let text = m.neuro; if (!text) return { text: m.file, name: `${m.id}.toml` }; if (m.sort === "cell") for (const k of knobs) { const key = k.path.replace(/^A\./, ""), v = NL.plain(k.control.value); if (k.path === "push_1.current") text = text.replace(/^push A with .*$/m, `push A with ${v}`); else text = text.replace(new RegExp(`((?:^|, | )${key} = )[-\\d.e+]+(?=,|$)`, "m"), `$1${v}`); } return { text, name: `${m.id}.neuro` }; }, station = () => NL.open("station", program(), { fresh: true, beside: true });
      const fill = () => NL.models().then(all => { const o = q => q.map(x => [x.id, x.name]), mine = all.filter(x => x.mine); pick.fill([["Neurons", o(all.filter(x => x.sort === "cell" && !x.mine))], ["Networks", o(all.filter(x => x.sort === "circuit" && !x.mine))], ...(mine.length ? [["Yours", o(mine)]] : [])], m ? m.id : undefined); }); const off = NL.on("files", () => fill().catch(() => {}));
      fill().then(() => load(params.model || "izhikevich", params), NL.trouble);
      return { show: on => bench.show(on), close: () => { bench.close(); off(); }, command, params: () => ({ model: m && m.id, preset, set: Object.fromEntries(changed().map(k => [k.path, k.control.value])) }), take: p => { if (p.model) load(p.model, p); }, bench };
    },
  };
  NL.finders.push(async () => (await NL.models()).map(m => ({ name: m.name, note: m.sort === "cell" ? "Neuron" : "Network", more: `${m.id} ${m.about}`, icon: m.sort === "cell" ? "neuron" : "network", go: how => NL.open("models", { model: m.id }, how) })));
})(globalThis.NL || (globalThis.NL = {}));
