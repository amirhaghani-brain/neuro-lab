// Learning by building: the list of projects, and the player that shows one step at a time beside something that runs.
"use strict";
(NL => {
  const el = NL.el, button = NL.button, icon = NL.icon, clamp = NL.clamp;
  NL.plays = {}; NL.lesson = L => NL.lessons.push({ ...L, number: NL.lessons.length + 1 });

  // -- what this person has done -----------------------------------------------------------------------------
  const memory = () => ({ at: {}, done: {}, ended: {}, words: {}, last: "", ...(NL.desk.learn || {}) }), remember = ch => NL.keep({ learn: { ...memory(), ...ch } });
  const asks = L => L.steps.map((s, i) => [s, i]).filter(([s]) => s.ask).map(([, i]) => i), solvedOf = L => (memory().done[L.id] || []).filter(i => i < L.steps.length);
  const share = L => { const m = memory(); if (m.ended[L.id]) return 1; const a = asks(L).length; return a ? solvedOf(L).length / a : 0; };
  NL.nextLesson = () => { const m = memory(), last = NL.lessons.find(L => L.id === m.last), open = L => L && !m.ended[L.id], L = open(last) ? last : NL.lessons.find(open) || NL.lessons[0]; return L ? { id: L.id, number: L.number, title: L.title, begun: m.at[L.id] > 0 } : null; };

  // -- what stands on the right: something that runs ------------------------------------------------------------
  // Every scene has: host, knobs (name to control), s (its numbers), set(name, value), use(numbers), frame(ms), show(on), close().
  const knobsOf = (defs, s, changed) => { const out = {}; for (const [key, d] of Object.entries(defs || {})) { if (!(key in s)) s[key] = d.value; out[key] = NL.slider({ label: d.label, low: d.low, high: d.high, value: s[key], usual: d.value, unit: d.unit || "", step: d.step || null, log: !!d.log, digits: d.digits || 3, help: d.help || "", onInput: v => { s[key] = v; changed(key, v, d); } }); } return out; };
  class Scene {
    constructor(def) { this.def = def; this.s = { ...(def.s || {}) }; this.host = el("div", { class: "scene" }); this.knobs = {}; }
    set(key, v) { this.s[key] = v; if (this.knobs[key]) this.knobs[key].set(v); this.changed(key, v, (this.def.knobs || {})[key] || {}); }
    use(values) { for (const [k, v] of Object.entries(values || {})) this.set(k, v); }
    changed() {} frame() {} show() {} close() {}
  }
  class BenchScene extends Scene {
    constructor(def) {
      super(def); this.bench = new NL.Bench({ charts: def.charts || ["volt"], onChoose: i => { this.picked = i; }, onFrame: L => { if (def.each) def.each(this, L); } }); if (def.pace) { this.bench.pace = def.pace; this.bench.clock.pace(def.pace); } if (def.window) this.window = def.window; this.host.append(this.bench.host);
      this.knobs = knobsOf(def.knobs, this.s, (k, v, d) => this.changed(k, v, d)); this.later = NL.later(() => this.start(true), 220); this.ready = this.start(false);
    }
    text() { return typeof this.def.neuro === "function" ? this.def.neuro(this.s) : this.def.neuro; }
    async start(keep) { const mine = this.turn = (this.turn || 0) + 1; try { const p = this.def.model ? (await NL.model(this.def.model)).program : await NL.compile(this.given || this.text()); if (mine !== this.turn || this.shut) return; this.program = p; this.bench.run(p, { keep }); this.tune(); if (this.def.view) this.bench.view(this.def.view); if (this.level && this.level !== this.bench.stage.level) this.go(this.level); if (this.def.ready) this.def.ready(this); } catch (e) { if (this.shut) return; if (this.failed) this.failed(e); else NL.trouble(e); } }
    // The knobs that stand for a number of the model go into it at once. The others need a new program.
    tune() { const L = this.bench.live; if (this.window && L) L.window = this.window; for (const [k, d] of Object.entries(this.def.knobs || {})) if (d.path && k in this.s) for (const p of [d.path].flat()) try { this.bench.set(p, this.s[k] * (d.factor || 1)); } catch { /* this program does not have it */ } this.rate(); }
    rate() { const c = this.bench.curve, d = this.def.rate; if (!c || !d) return; c.span(d.low, d.high); c.reset(JSON.stringify([this.def.key, Object.entries(this.s).filter(([k]) => k !== (d.knob || "I"))])); c.now(this.s[d.knob || "I"]); }
    changed(k, v, d) { if (d.act) { d.act(this, v); return; } if (!d.path) { if (typeof this.def.neuro === "function") this.later(); return; } let ok = true; for (const p of [d.path].flat()) try { if (!this.bench.set(p, v * (d.factor || 1))) ok = false; } catch { ok = false; } if (!ok && this.bench.live) this.later(); this.rate(); }
    go(level) { this.level = level; const st = this.bench.stage; const tries = n => { if (this.shut) return; if (st.scene && st.level !== level) { try { st.go(level); } catch { /* it has no such level */ } } else if (n && !st.scene) setTimeout(() => tries(n - 1), 120); }; tries(40); }
    show(on) { this.bench.show(on); } close() { this.shut = true; this.bench.close(); }
  }
  // An instrument of its own: a drawing that you can touch. UI has what it needs.
  class PlayScene extends Scene {
    constructor(def) {
      super(def); this.host.classList.add("plays"); this.charts = []; this.dirty = 2;
      const ui = this.ui = { s: this.s, scene: this, host: this.host, on: true, changed: () => { this.dirty = 2; }, say: el("div", { class: "playsay" }),
        chart: (draw, { label = "", grow = 1, tip = null, press = null, drag = null, end = null, cursor = null } = {}) => { const c = NL.chart(draw, { tall: true, label, tip }); c.host.style.flexGrow = grow; if (press || drag) NL.drag(c.canvas, { cursor, start: e => { const a = c.at(e); return press ? press(a, e) : undefined; }, move: e => { if (drag) { drag(c.at(e), e); this.dirty = 2; } }, end: e => { if (end) end(c.at(e), e); this.dirty = 2; } }); this.charts.push(c); this.host.append(c.host); return c; },
        bar: (...kids) => { const b = el("div", { class: "playbar" }, ...kids); this.host.append(b); return b; } };
      this.made = NL.plays[def.play](ui) || {}; this.knobs = knobsOf(this.made.knobs, this.s, (k, v) => this.changed(k, v)); if (this.made.begin) this.made.begin();
      this.loop = NL.loop(ms => { if (this.made.frame && this.made.frame(ms) !== false) this.dirty = Math.max(this.dirty, 1); if (this.dirty) { this.dirty--; this.charts.forEach(c => c.draw()); } }); this.loop.start();
    }
    changed(k, v) { if (this.made.changed) this.made.changed(k, v); this.dirty = 2; }
    show(on) { this.loop.show(on); } close() { this.loop.stop(); this.charts.forEach(c => c.close()); if (this.made.close) this.made.close(); }
  }
  class BrainScene extends Scene {
    constructor(def) {
      super(def); const stage = this.stage = new NL.Stage({ onChoose: p => { if (!this.brain || p.region === undefined) return; this.brain.chosen = p.region; this.picked = p.region; if (this.def.pick) this.def.pick(this, p.region); } }), charts = el("div", { class: "charts" }); this.pace = def.pace || 500; this.clock = NL.clock({ onPlay: on => { if (this.brain) this.brain.on = on; }, onAgain: () => { this.begin(); }, onPace: v => { this.pace = v; if (this.brain) this.brain.pace = v; }, pace: this.pace });
      this.chart = def.chart ? NL.chart((g, w, h, c) => { if (this.brain) def.chart(g, w, h, c, this); }, { tall: true, label: def.chartLabel || "" }) : NL.voltChart(() => this.brain); charts.append(this.chart.host); this.host.append(el("div", { class: "bench" }, stage.host, this.clock.host, charts)); this.knobs = knobsOf(def.knobs, this.s, (k, v, d) => this.changed(k, v, d));
      let n = 0; stage.before = dt => { const B = this.brain; if (!B) return; B.move(this.pace * Math.min(dt, .05)); this.clock.time(B.t); if (++n % (def.beat || 2) === 0) { if (def.each) def.each(this); this.chart.draw(); } }; stage.told = p => this.brain ? this.brain.told(p) : null; stage.start(); this.ready = this.begin();
    }
    async begin() { try { const B = await NL.brainLive(this.def.state || "rest", this.def.seed || 1); if (this.shut) return; this.brain = B; B.pace = this.pace; if (this.def.start) { for (const [k, v] of Object.entries(this.def.start)) B.set(k, v); B.warm(); } for (const k of Object.keys(this.def.knobs || {})) this.changed(k, this.s[k], this.def.knobs[k]); await this.stage.play(B); if (this.def.view && this.stage.scene && NL.VIEWS[this.def.view]) NL.viewBrain(this.stage.scene, this.def.view); } catch (e) { NL.trouble(e); } }
    changed(k, v, d = {}) { if (!this.brain) return; if (d.act) d.act(this, v); else if (k in this.brain.params) this.brain.set(k, v); }
    show(on) { this.stage.show(on); } close() { this.shut = true; this.stage.close(); this.chart.close(); }
  }
  // A script of the learner, run by the engine: what it prints, what it draws, and the picture if it makes one.
  class ScriptScene extends Scene {
    constructor(def) { super(def); this.stage = null; this.out = el("pre", { class: "output" }); this.drawn = el("div", { class: "drawn" }); this.none = el("div", { class: "none" }, el("p", {}, def.wait || "Press Run. What the script makes appears here.")); this.host.append(this.none); this.off = NL.on("job", j => this.job(j)); this.text = ""; this.state = ""; }
    async run(text, name) { this.seen = 0; this.track = null; this.text = ""; this.state = "running"; this.drawn.replaceChildren(); this.out.textContent = "Running…"; if (this.stage) { this.stage.close(); this.stage = null; } this.host.replaceChildren(el("div", { class: "madeby" }, this.drawn, this.out)); const j = await NL.script(text, name, "lesson"); this.id = j.id; this.job(NL.jobs.get(j.id)); return j; }
    async job(j) {
      if (!j || j.id !== this.id) return; this.text = j.text || ""; this.state = j.state; NL.ansi(this.out, j.text || (j.state === "running" || j.state === "waiting" ? "Running…" : "")); if (this.onState) this.onState(j);
      const st = j.stage || {}; if (st.charts > (this.seen || 0)) { this.seen = st.charts; const rows = new TextDecoder().decode(await NL.ask(`/job/${j.id}/charts.jsonl`, undefined, { raw: true })).split("\n").filter(Boolean).map(l => JSON.parse(l)); this.drawn.replaceChildren(...rows.map(NL.panel)); }
      for (const t of st.tracks || []) { if (!this.track) { this.first = t.n; const k = this.track = new NL.Track(`/job/${j.id}/${t.n}`); await k.open().catch(() => {}); if (k.head && !this.shut) { this.stage = new NL.Stage({ onChoose: () => {} }); this.volt = NL.voltChart(() => k); const clock = NL.clock({ onPlay: on => { k.on = on; }, onAgain: () => { k.t = 0; k.on = true; clock.set(true); }, onPace: v => { k.pace = v; }, onSeek: u => { k.on = false; clock.set(false); k.t = u * k.head.duration; } }); k.on = true; k.pace = { cell: 6, network: 100, brain: 600 }[k.head.kind] || 40; clock.pace(k.pace); let n = 0; this.stage.before = dt => { k.move(dt * k.pace); clock.time(k.t, k.head.duration); if (++n % 3 === 0) this.volt.draw(); }; this.host.replaceChildren(el("div", { class: "bench" }, this.stage.host, clock.host, el("div", { class: "charts" }, this.volt.host)), el("div", { class: "madeby low" }, this.drawn, this.out)); this.stage.start(); this.stage.play(k).catch(NL.trouble); } } if (this.track && t.n === this.first && this.track.head) this.track.pull(t).catch(() => {}); }
    }
    show(on) { if (this.stage) this.stage.show(on); } close() { this.shut = true; this.off(); if (this.stage) this.stage.close(); if (this.volt) this.volt.close(); if (this.id && this.state === "running") NL.stop(this.id).catch(() => {}); }
  }
  const sceneOf = def => def.play ? new PlayScene(def) : def.brain ? new BrainScene(def) : def.script ? new ScriptScene(def) : new BenchScene(def);

  // -- one project ---------------------------------------------------------------------------------------------------
  class Player {
    constructor(host, L, at, ctx, { onEnd, onBack }) {
      this.L = L; this.ctx = ctx; this.onEnd = onEnd; this.onBack = onBack; this.at = -1; this.scene = null; this.solved = new Set(solvedOf(L)); this.seen = true;
      this.track = el("nav", { class: "steps", "aria-label": "Steps" }); this.count = el("span", { class: "count" }); this.body = el("div", { class: "step", tabindex: -1 }); this.foot = el("div", { class: "stepfoot" }); this.right = el("div", { class: "lookhere" });
      this.read = el("div", { class: "read" }, el("div", { class: "toolbar" }, button("Projects", onBack, { icon: "learn", kind: "quiet", title: "All projects" }), this.track, this.count), this.body, this.foot); this.host = el("div", { class: "lesson" }, this.read, this.right); host.append(this.host);
      this.host.addEventListener("keydown", e => { if (e.target.closest("input,textarea,select,canvas,.segment")) return; if (e.key === "ArrowRight" || e.key === "PageDown") { e.preventDefault(); this.next(); } if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); this.go(this.at - 1); } });
      this.beat = NL.loop(ms => { this.since = (this.since || 0) + ms; if (this.since < 110) return; const gone = this.since; this.since = 0; this.look(gone); }); this.beat.start(); this.go(clamp(at || 0, 0, L.steps.length - 1), true); NL.nowPlayer = this;
    }
    // The scene of a step is the last one that was named, so that a step may simply go on with it.
    sceneFor(i) { for (let k = i; k >= 0; k--) if (this.L.steps[k].see) return this.L.steps[k].see; return null; }
    go(i, first = false) {
      if (i < 0 || i >= this.L.steps.length || i === this.at) return; this.at = i; const step = this.step = this.L.steps[i], m = memory(); remember({ at: { ...m.at, [this.L.id]: i }, last: this.L.id }); if (step.end) this.end();
      const def = this.sceneFor(i); if (def && (!this.scene || this.def !== def)) { if (this.scene) { this.scene.close(); this.scene.host.remove(); } this.def = def; this.scene = sceneOf(def); this.right.replaceChildren(this.scene.host); if (!this.seen) this.scene.show(false); } this.right.hidden = !def; this.host.classList.toggle("alone", !def); this.host.classList.toggle("writes", !!step.write);
      const S = this.scene; if (S) { S.given = null; S.failed = null; this.mine = !step.write || step.write.lang === "python"; if (S.bench) S.onStep = null; } this.held = {}; this.latch = {}; this.editor = null; this.answer = null; this.big = null; this.open = !!step.ask && !this.solved.has(i); this.met = performance.now();
      if (S && step.set) S.use(step.set); if (S && S.go && (step.level || S.level)) S.go(step.level || "network"); if (S && step.chart && S.bench) S.bench.view(step.chart); if (S && step.pace && S.bench) { S.bench.pace = step.pace; S.bench.clock.pace(step.pace); if (S.bench.live) S.bench.live.pace = step.pace; }
      this.write(step, i); if (S && step.enter) Promise.resolve(S.ready).then(() => { if (this.at === i) step.enter(this.context()); }); this.paint(); if (!first) { this.body.scrollTop = 0; this.host.scrollTop = 0; this.body.focus({ preventScroll: true }); } this.ctx.keep();
    }
    context() { const S = this.scene || {}, me = this; return { s: S.s || {}, scene: S, bench: S.bench, live: S.bench && S.bench.live, stage: S.stage || (S.bench && S.bench.stage), brain: S.brain, program: this.mine ? S.program : null, text: this.editor ? this.editor.text : "", out: S.text || "", job: S.state || "", made: S.made, picked: S.picked,
      v: (name = "v", i = null) => { const L = S.bench && S.bench.live; if (!L) return NaN; const g = L.groupOf(i ?? L.chosen); return g.S[g.M.states.indexOf(name)][(i ?? L.chosen) - g.from]; }, // How fast neuron I fires, from its last pauses: it follows a change at once.
      fires: (i = 0, n = 3) => { const L = S.bench && S.bench.live; if (!L) return 0; const t = []; for (let k = L.spikes.length - 1; k >= 0 && t.length <= n; k--) if (L.spikes[k][1] === i) t.push(L.spikes[k][0]); if (t.length < 2) return 0; const gap = (t[0] - t[t.length - 1]) / (t.length - 1); return L.time - t[0] > 2.2 * gap ? 0 : 1000 / gap; }, hz: (ms = 500, from = 0, n = 1) => S.bench && S.bench.live ? S.bench.live.hz(from, n, ms) : 0,
      hold: (yes, ms = 700, key = "a") => { me.held[key] = yes ? (me.held[key] || 0) + me.gone : 0; return me.held[key] >= ms; }, once: (key, yes) => me.latch[key] = me.latch[key] || !!yes, since: () => performance.now() - me.met,
      // Whether the equation for NAME says the same as FORMULA, however it is written.
      same: (name, formula) => { const p = me.mine && S.program; if (!p) return false; for (const rows of Object.values(p.equations)) { const row = rows.find(r => r.name === name && r.kind !== "fire"); if (!row) continue; try { const a = NL.math.read(row.text), b = NL.math.read(formula), help = {}; for (const r of rows) if (r.kind === "helper" && r.name !== name) help[r.name] = NL.math.read(r.text); const lots = NL.lots(5), names = new Set([...NL.math.names(a), ...NL.math.names(b), ...Object.values(help).flatMap(t => [...NL.math.names(t)])]); for (let k = 0; k < 14; k++) { const env = {}; names.forEach(n => { env[n] = .4 + 2.2 * lots(); }); Object.assign(env, help); const x = NL.math.run(a, env), y = NL.math.run(b, env); if (!(Math.abs(x - y) <= 1e-6 * (1 + Math.abs(y)))) return false; } return true; } catch { return false; } } return false; } }; }

    // -- the words of a step --
    prose(text, mark) { const p = el("p", {}, NL.rich(text, { word: NL.word })), out = [p]; for (const w of p.querySelectorAll(".word")) { const key = w.dataset.key; if (!NL.WORDS[key]) { console.error("no such word:", key); continue; } if (NL.meetWord(key, mark) < 2 && !this.told.has(key)) { this.told.add(key); out.push(el("p", { class: "meaning" }, el("b", {}, NL.WORDS[key][0]), " ", NL.WORDS[key][1])); } } return out; }
    write(step, i) {
      const mark = `${this.L.id}/${i}`, put = [], todo = []; this.told = new Set(); this.live = [];
      if (step.word) { const w = NL.WORDS[step.word]; NL.meetWord(step.word, mark); this.told.add(step.word); put.push(el("p", { class: "newword" }, "A new word"), el("h1", { class: `giant${w[0].length > 16 ? " long" : ""}` }, w[0]), el("p", { class: "lead" }, w[1]), w[2] && !(step.number || step.sum || step.write) ? el("p", { class: "aside" }, w[2]) : null); }
      if (step.say) put.push(el("h1", { class: step.say.length > 46 ? "" : "short" }, step.say));
      if (step.big) { const v = el("b"), u = el("small"); this.big = [v, u]; put.push(el("div", { class: "hugenumber" }, v, u, step.big.label ? el("span", {}, step.big.label) : null)); }
      if (step.maths) { const box = el("div", { class: "mathslive" }); put.push(box); this.live.push(["maths", box]); }
      for (const t of [step.text || []].flat()) put.push(...this.prose(t, mark));
      if (step.formula) for (const f of [step.formula].flat()) put.push(el("div", { class: "formula" }, NL.math(f, { block: true })));
      if (step.sum) { const box = el("div", { class: "formula sum" }); put.push(box); this.live.push(["sum", box]); }
      if (step.ask) { this.askBox = el("div", { class: "ask" }, this.tick = el("span", { class: "tick" }), el("div", {}, el("h2", {}, NL.rich(step.ask, { word: NL.word })), this.nowText = el("p", { class: "now" }))); todo.push(this.askBox); }
      if (step.guess) todo.push(this.guess(step)); if (step.number) todo.push(this.number(step)); if (step.write) todo.push(this.code(step));
      if (step.knobs && this.scene) todo.push(el("div", { class: "knobs" }, step.knobs.map(k => { const c = this.scene.knobs[k]; if (!c) { console.error("no such knob:", k); return null; } return c.host; })));
      if (step.act) todo.push(el("div", { class: "acts" }, step.act.map(([label, f]) => button(label, () => f(this.context()), {}))));
      this.more = step.ask && !step.write ? button("Read on", () => this.body.scrollTo({ top: this.body.scrollHeight, behavior: NL.calm.matches ? "auto" : "smooth" }), { icon: "below", kind: "readon" }) : null; if (this.more) { this.more.hidden = true; todo.unshift(this.more); }
      if (todo.length) put.push(el("div", { class: `task${step.ask ? "" : " free"}` }, todo));
      this.then = el("div", { class: "then" }); put.push(this.then); if (step.end) put.push(this.ending());
      this.body.replaceChildren(...put.filter(Boolean)); if (!this.open && step.ask) this.reveal(false);
    }
    guess(step) {
      const row = el("div", { class: "options" }); for (const [text, note, right] of step.guess) { const b = el("button", { type: "button", class: "option", onclick: () => { if (b.classList.contains("right") || b.classList.contains("wrong")) return; b.classList.add(right ? "right" : "wrong"); b.append(el("small", {}, NL.rich(note, { word: NL.word }))); b.firstChild.replaceChildren(icon(right ? "check" : "close")); if (right) { row.classList.add("answered"); this.solve(); } } }, el("i"), el("span", {}, NL.rich(text))); b.dataset.right = right ? 1 : ""; row.append(b); } this.options = row; return row;
    }
    number(step) {
      const n = step.number, field = el("input", { type: "text", inputmode: "decimal", "aria-label": "Your answer", autocomplete: "off", onkeydown: e => { if (e.key === "Enter") { e.preventDefault(); test(); } } }), said = el("p", { class: "now" }), test = () => { const v = parseFloat(field.value.replace(",", ".").replace("−", "-")); if (!isFinite(v)) { said.textContent = "Type a number."; return; } if (Math.abs(v - n.is) <= (n.within ?? Math.abs(n.is) * .03)) { said.textContent = ""; this.solve(); } else said.textContent = (n.wrong && n.wrong(v)) || (v > n.is ? "Too much. Try again." : "Too little. Try again."); };
      this.field = field; return el("div", {}, el("div", { class: "answerbox" }, field, el("span", {}, n.unit || ""), button("Check", test, {})), said);
    }
    // The line where something is to be written must be in sight.
    aim() {
      const w = this.step.write, ed = this.editor; if (!w || !ed) return; const was = w.text.split("\n"), better = (w.answer || w.text).split("\n"), at = was.findIndex((l, k) => l !== better[k]);
      if (at > 3) { const a = ed.area, h = a.scrollHeight / Math.max(1, ed.text.split("\n").length); a.scrollTop = Math.max(0, (at + 4) * h - a.clientHeight); }
    }
    code(step) {
      const w = step.write, S = this.scene, py = w.lang === "python", box = el("div", { class: "codebox" }); let run = null; const text = memory().text && memory().text[`${this.L.id}/${this.at}`] || w.text;
      const later = NL.later(async () => { if (py || this.editor !== ed) return; S.given = ed.text; S.failed = e => { ed.fail(e.line || 0, e.message.replace(/^Line \d+: /, "")); this.program = null; S.program = null; }; await S.start(false); if (this.editor === ed && S.program) { this.mine = true; ed.fail(0); ed.numbers = S.program.numbers || []; } }, 300);
      const ed = this.editor = new NL.Editor({ text, lang: py ? "python" : "neuro", label: "Your program", onChange: () => { later(); }, onRun: () => run && run(), onDrag: (n, v) => { const L = S.bench && S.bench.live; if (L) for (const p of n.paths) try { L.net.set(p, v * (n.factor ?? 1)); } catch { /* it is built again when the number is let go */ } } }); box.style.setProperty("--rows", clamp(text.split("\n").length + 1, 7, 19)); box.append(ed.host);
      setTimeout(() => this.aim(), 60);
      if (py) { const go = button("Run", () => run(), { icon: "play", kind: "main", title: "Run (Ctrl Enter)" }); run = async () => { ed.fail(0); try { go.disabled = true; await S.run(ed.text, `lesson-${this.L.number}.py`); } catch (e) { NL.trouble(e); go.disabled = false; } }; S.onState = j => { const busy = j.state === "running" || j.state === "waiting"; go.disabled = busy; go.lastChild.textContent = busy ? "Running…" : "Run"; if (j.state === "failed" && this.editor === ed) ed.fail(j.line, j.line ? "it stopped here. The reason is on the right." : "It stopped. The reason is on the right."); }; box.append(el("div", { class: "coderow" }, go)); } else if (S) { Promise.resolve(S.ready).then(() => later()); }
      return box;
    }
    ending() {
      const L = this.L, next = NL.lessons.find(q => q.number === L.number + 1), words = L.words.filter(k => NL.WORDS[k]);
      return el("div", { class: "ending" }, el("h2", {}, "The words of this project"), el("p", { class: "wordlist" }, words.map((k, i) => [i ? " " : null, NL.word(NL.WORDS[k][0], k)])), L.go ? el("h2", {}, "Go further") : null, L.go ? el("ul", { class: "further" }, L.go.map(([text, open]) => el("li", {}, el("button", { type: "button", onclick: () => open(this) }, el("span", {}, text), icon("go"))))) : null, el("div", { class: "acts" }, next ? button(`Next: ${next.title}`, () => this.onEnd(next.id), { kind: "main big" }) : button("All projects", this.onBack, { kind: "main big" })));
    }

    // -- solving --
    look(gone) { if (this.more) { const b = this.body; this.more.hidden = b.scrollHeight - b.clientHeight - b.scrollTop < 16 || this.solved.has(this.at); }
      this.gone = gone; const step = this.step, c = this.context(); if (this.big) { try { const r = step.big.get(c), [v, u] = Array.isArray(r) ? r : [r, ""]; if (this.big[0].textContent !== v) this.big[0].textContent = v; if (this.big[1].textContent !== u) this.big[1].textContent = u; } catch { this.big[0].textContent = "–"; } }
      for (const [kind, box] of this.live) { if (kind === "maths" && c.live) { if (!box.maths) { box.maths = new NL.Maths(); box.append(box.maths.host); } box.maths.show(c.live); box.maths.tick(c.live); } if (kind === "sum") { let t = null; try { t = step.sum(c); } catch { t = null; } if (t && box.said !== JSON.stringify(t)) { box.said = JSON.stringify(t); try { const [f, env, more] = t; box.replaceChildren(NL.math(f, { block: true }), NL.math(f, { block: true, env, deep: true }), ...(more ? [el("p", {}, NL.rich(more))] : [])); } catch (e) { console.error(e); } } } }
      if (step.now && this.nowText) { let t = ""; try { t = step.now(c) || ""; } catch { t = ""; } const text = Array.isArray(t) ? t.join("") : t; if (this.nowText.textContent !== text) this.nowText.textContent = text; }
      if (this.open && step.check) { let ok = false; try { ok = step.check(c); } catch (e) { if (!this.warned) { this.warned = true; console.error("check of", this.L.id, this.at, e); } } if (ok) this.solve(); }
    }
    solve() { if (!this.open) return; this.open = false; this.solved.add(this.at); const m = memory(); remember({ done: { ...m.done, [this.L.id]: [...this.solved].sort((a, b) => a - b) } }); this.reveal(true); this.paint(); }
    reveal(fresh) { const step = this.step; if (this.askBox) { this.askBox.classList.add("done"); this.tick.replaceChildren(icon("check")); } if (this.options && step.guess && !fresh) this.options.classList.add("answered"); this.then.replaceChildren(...[step.then || []].flat().flatMap(t => this.prose(t, `${this.L.id}/${this.at}`)), ...(step.thenFormula ? [el("div", { class: "formula" }, NL.math(step.thenFormula, { block: true }))] : [])); this.then.classList.toggle("fresh", fresh); if (fresh && this.then.childElementCount) this.then.scrollIntoView({ block: "nearest", behavior: NL.calm.matches ? "auto" : "smooth" }); }
    end() { const m = memory(); if (!m.ended[this.L.id]) remember({ ended: { ...m.ended, [this.L.id]: Date.now() } }); }
    // What the answer looks like, done by the machine, so that nobody gets stuck.
    async help() {
      const step = this.step, S = this.scene; if (step.guess) { [...this.options.children].find(b => b.dataset.right).click(); return; } if (step.number) { this.field.value = String(step.number.is); this.field.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" })); return; } if (step.write) { this.editor.set(step.write.answer); this.editor.change(this.editor.text); this.aim(); return; }
      if (typeof step.show === "function") { step.show(this.context()); return; } if (step.show && S) { const from = Object.fromEntries(Object.keys(step.show).map(k => [k, S.s[k]])), t0 = performance.now(), at = this.at, move = now => { if (this.at !== at) return; const u = clamp((now - t0) / 900, 0, 1), e = u * u * (3 - 2 * u); for (const [k, v] of Object.entries(step.show)) S.set(k, u === 1 ? v : +(from[k] + (v - from[k]) * e).toPrecision(4)); if (u < 1) requestAnimationFrame(move); }; requestAnimationFrame(move); }
    }
    next() { if (this.at + 1 < this.L.steps.length) this.go(this.at + 1); }
    paint() {
      const L = this.L, step = this.step, n = L.steps.length; this.count.textContent = `${this.at + 1} of ${n}`; this.track.replaceChildren(...L.steps.map((s, i) => el("button", { type: "button", class: `${i === this.at ? "here " : ""}${this.solved.has(i) || (!s.ask && i < this.at) ? "ok" : ""}`, "aria-label": `Step ${i + 1}${s.say ? `: ${s.say}` : ""}`, "aria-current": i === this.at ? "step" : null, onclick: () => this.go(i) }, el("i"))));
      const can = step.guess || step.number || step.show || step.write; let hinted = false; const hint = step.hint && this.open ? button("Hint", () => { if (hinted) return; hinted = true; this.askBox.after(el("p", { class: "hint" }, NL.rich(step.hint, { word: NL.word }))); }, { kind: "quiet" }) : null;
      this.foot.replaceChildren(...[this.at ? button("", () => this.go(this.at - 1), { title: "The step before", kind: "quiet back", icon: "go" }) : null, hint, this.open && can ? button("Show me", () => this.help(), { kind: "quiet" }) : null, el("span", { css: { flex: 1 } }), this.at + 1 < n ? button(this.open ? "Skip" : "Next", () => this.next(), { kind: this.open ? "" : "main", id: null }) : null].filter(Boolean));
    }
    show(on) { this.seen = on; this.beat.show(on); if (this.scene) this.scene.show(on); }
    close() { this.beat.stop(); if (this.scene) this.scene.close(); if (this.editor) this.keepText(); this.host.remove(); }
    keepText() { const step = this.step; if (!step.write || this.editor.text === step.write.text) return; const m = memory(); remember({ text: { ...(m.text || {}), [`${this.L.id}/${this.at}`]: this.editor.text.slice(0, 8000) } }); }
  }

  // -- the page ------------------------------------------------------------------------------------------------------------
  const picture = L => { const c = el("canvas", { class: "face", "aria-hidden": "true" }), draw = () => { if (!c.isConnected || !c.clientWidth) return; const [g, w, h] = NL.sheet(c); try { L.picture(g, w, h, NL.C); } catch (e) { console.error(e); } }; requestAnimationFrame(draw); c.redraw = draw; return c; };
  NL.pages.learn = {
    name: "Learn", icon: "learn", about: "Projects that end with something you made", same: (a, b) => !b.fresh,
    open(host, params, ctx) {
      let player = null, faces = [], word = params.word || ""; const off = NL.onTheme(() => faces.forEach(f => f.redraw()));
      const clear = () => { if (player) player.close(); player = null; faces = []; host.replaceChildren(); };
      const begin = (id, at) => { const L = NL.lessons.find(q => q.id === id); if (!L) { list(); return; } clear(); ctx.title(L.title); player = new Player(host, L, at ?? memory().at[id] ?? 0, ctx, { onBack: () => { list(); ctx.keep(); }, onEnd: next => { begin(next, 0); } }); ctx.keep(); };
      const list = () => {
        clear(); ctx.title("Learn"); const m = memory(), next = NL.nextLesson(), known = Object.keys(m.words).filter(k => NL.WORDS[k]);
        const rows = NL.lessons.map(L => { const f = picture(L), done = share(L); faces.push(f); return el("li", {}, el("button", { type: "button", class: "project", onclick: () => begin(L.id, m.ended[L.id] ? 0 : undefined) }, f, el("span", { class: "what" }, el("small", {}, `Project ${L.number}`), el("b", {}, L.title), el("span", {}, L.make)), el("span", { class: "learns" }, el("small", {}, "The maths"), el("span", {}, L.maths)), el("span", { class: "state" }, done >= 1 ? [icon("check"), "Done"] : m.at[L.id] > 0 ? [el("i", { css: { "--p": `${Math.max(6, done * 100)}%` } }), "Go on"] : "Start"))); });
        const find = el("input", { type: "search", placeholder: "Look up a word", "aria-label": "Look up a word", value: word ? NL.WORDS[word][0] : "", oninput: () => fill() }), found = el("dl", { class: "glossary" }), fill = () => { const q = find.value.trim().toLowerCase(), all = Object.entries(NL.WORDS), hits = q ? all.filter(([k, w]) => w[0].toLowerCase().includes(q) || k.includes(q)).concat(all.filter(([k, w]) => !(w[0].toLowerCase().includes(q) || k.includes(q)) && w[1].toLowerCase().includes(q))).slice(0, 8) : known.map(k => [k, NL.WORDS[k]]); found.replaceChildren(...hits.flatMap(([, w]) => [el("dt", {}, w[0]), el("dd", {}, w[1])]), ...(!hits.length ? [el("dd", { class: "none" }, q ? "No such word here." : "None yet. Every new word is explained where you first meet it, and then it is kept here.")] : [])); label.textContent = q ? "Found" : `Words you have met${known.length ? `, ${known.length}` : ""}`; }, label = el("h2");
        host.append(el("div", { class: "scroll learn" }, el("div", { class: "learnpage" }, el("header", {}, el("h1", {}, "Learn by building"), el("p", {}, `${NL.lessons.length} projects. You start with one equation and end with a brain that follows your program. No knowledge needed: every word and every bit of maths is explained when you need it.`), next ? button(next.begun ? `Go on with ${next.number}. ${next.title}` : `Start with ${next.number}. ${next.title}`, () => begin(next.id), { kind: "main big" }) : null), el("ol", { class: "projects" }, rows), el("aside", { class: "wordsmet" }, label, find, found)))); fill(); if (word) { find.scrollIntoView({ block: "center" }); word = ""; }
      };
      if (params.lesson) begin(params.lesson, params.step === undefined ? undefined : +params.step); else list();
      return { show: on => player && player.show(on), close: () => { clear(); off(); }, command: () => "lab studio", params: () => player ? { lesson: player.L.id, step: player.at } : {}, take: p => { if (p.lesson) begin(p.lesson, p.step === undefined ? undefined : +p.step); else if (p.word) { word = p.word; list(); } else if (player) { list(); } }, get player() { return player; } };
    },
  };
  NL.finders.push(() => NL.lessons.map(L => ({ name: L.title, note: `Project ${L.number}`, more: `lesson ${L.make} ${L.maths}`, icon: "learn", top: 1, go: how => NL.open("learn", { lesson: L.id }, how) })));
})(globalThis.NL || (globalThis.NL = {}));
