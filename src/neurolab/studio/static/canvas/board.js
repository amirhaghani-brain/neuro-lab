// The canvas itself: blocks that are moved, wires that are pulled from one to the other, and results that light up on them.
"use strict";
(NL => {
  const el = NL.el, button = NL.button, icon = NL.icon, num = NL.num, clamp = NL.clamp, SVG = "http://www.w3.org/2000/svg";
  const svg = (tag, attrs = {}) => { const e = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); return e; };
  const ICONS = { recording: "record", wave: "wave", rain: "rain", table: "table", digits: "digits", pad: "pen", pictures: "pictures", equation: "equation", script: "script", filter: "filter", neuron: "neuron", network: "network", brain: "brain", rate: "rate", current: "synapse", find: "find", sort: "sort", series: "columns", examples: "examples", learn: "learn", train: "train", decide: "decide", chart: "chart", spectrum: "spectrum", compare: "compare", note: "note", group: "group" };
  NL.blockIcon = kind => ICONS[kind] || (String(kind).startsWith("own/") ? "group" : "more");
  const WIDE = 236, STEP = 10;

  // -- a place to draw on, with a pointer or a finger -------------------------------------------------------------------
  NL.Pad = class {
    constructor(text, onDraw) {
      this.canvas = el("canvas", { class: "ink", "aria-label": "Draw here", role: "img" }); this.said = el("span", { class: "hint" }, "Draw a number"); this.host = el("div", { class: "pad" }, this.canvas, this.said); this.lines = this.read(text); this.onDraw = onDraw; const at = e => { const r = this.canvas.getBoundingClientRect(); return [clamp((e.clientX - r.left) / r.width, 0, 1), clamp((e.clientY - r.top) / r.height, 0, 1)].map(v => +v.toFixed(3)); };
      this.canvas.addEventListener("pointerdown", e => { if (e.button) return; e.stopPropagation(); e.preventDefault(); this.canvas.setPointerCapture(e.pointerId); if (this.done) this.lines = []; this.done = false; clearTimeout(this.wait); this.on = at(e); this.lines.push([...this.on]); this.paint(); });
      this.canvas.addEventListener("pointermove", e => { if (!this.on) return; for (const q of e.getCoalescedEvents ? e.getCoalescedEvents().concat(e) : [e]) { const p = at(q), l = this.lines[this.lines.length - 1]; if (Math.hypot(p[0] - l[l.length - 2], p[1] - l[l.length - 1]) > .008) l.push(...p); } this.paint(); });
      // The answer comes while you draw: after every line, and a new drawing starts when you pause for a while.
      for (const n of ["pointerup", "pointercancel"]) this.canvas.addEventListener(n, () => { if (!this.on) return; this.on = null; this.onDraw(this.text); this.wait = setTimeout(() => this.done = true, 1600); });
    }
    read(text) { try { const l = JSON.parse(text || "[]"); return Array.isArray(l) ? l.filter(Array.isArray) : []; } catch { return []; } }
    get text() { return this.lines.length ? JSON.stringify(this.lines) : ""; }
    set(text) { if (this.on || text === this.text) return; this.lines = this.read(text); this.done = true; this.paint(); }
    clear() { this.lines = []; this.paint(); this.onDraw(""); }
    paint() { const w = this.canvas.clientWidth || 200, r = 2, g = this.canvas.getContext("2d"); this.canvas.width = w * r; this.canvas.height = w * r; g.scale(r, r); g.lineCap = g.lineJoin = "round"; g.strokeStyle = NL.C.ink; g.lineWidth = w * .085; for (const l of this.lines) { g.beginPath(); g.moveTo(l[0] * w, l[1] * w); if (l.length < 4) g.lineTo(l[0] * w + .1, l[1] * w); for (let i = 2; i < l.length; i += 2) g.lineTo(l[i] * w, l[i + 1] * w); g.stroke(); } this.said.hidden = this.lines.length > 0; }
  };

  // ON holds what the page does: change(why), choose(), open(id), offer(at, filter, pick), menu(at, id), run().
  NL.Board = class {
    constructor(lab, on) {
      this.lab = lab; this.on = on; this.cards = new Map(); this.chosen = new Set(); this.wire = null; this.x = 0; this.y = 0; this.z = 1; this.lines = svg("svg", { class: "wires" }); this.layer = el("div", { class: "blocks" }); this.world = el("div", { class: "world" }, this.lines, this.layer); this.zoomed = el("output", { class: "zoomed" }); this.empty = el("div", { class: "nothing" });
      this.host = el("div", { class: "board", tabindex: 0, role: "application", "aria-label": "Canvas. Arrow keys move the chosen block, Enter opens it, Delete removes it." }, this.world, this.empty, el("div", { class: "zoom" }, button("", () => this.scale(1 / 1.25), { icon: "minus", title: "Smaller", kind: "quiet" }), this.zoomed, button("", () => this.scale(1.25), { icon: "plus", title: "Larger", kind: "quiet" }), button("", () => this.fit(true), { icon: "fit", title: "Show everything (F)", kind: "quiet" }), button("", () => on.tidy(), { icon: "tidy", title: "Put in order", kind: "quiet" })));
      this.gestures(); this.off = NL.onTheme(() => this.cards.forEach(c => this.face(c))); this.seen = new ResizeObserver(all => { for (const q of all) { const c = this.cards.get(q.target.dataset.id); if (c) this.measure(c); } this.route(); });
    }
    get flow() { return this.lab.flow; }

    // -- where one looks --
    look(x, y, z, soft = false) { this.x = x; this.y = y; this.z = clamp(z, .15, 2.5); this.world.classList.toggle("soft", soft && !NL.calm.matches); this.world.style.transform = `translate(${this.x}px,${this.y}px) scale(${this.z})`; const s = 20 * this.z * (this.z < .5 ? 2 : 1); this.host.style.setProperty("--dot", `${s}px`); this.host.style.setProperty("--dx", `${this.x % s}px`); this.host.style.setProperty("--dy", `${this.y % s}px`); this.zoomed.textContent = `${Math.round(this.z * 100)}%`; }
    scale(f, at = null) { const r = this.host.getBoundingClientRect(), [px, py] = at || [r.width / 2, r.height / 2], z = clamp(this.z * f, .15, 2.5), k = z / this.z; this.look(px - (px - this.x) * k, py - (py - this.y) * k, z, !at); }
    size(id) { const c = this.cards.get(id); return c ? [c.el.offsetWidth, c.el.offsetHeight] : [WIDE, 160]; }
    fit(soft = false, ids = null) { const list = this.flow.blocks.filter(b => !ids || ids.has(b.id)), w = this.host.clientWidth, h = this.host.clientHeight; if (!list.length || !w) { this.look(40, 40, 1, soft); return; } let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity; for (const q of list) { const [sw, sh] = this.size(q.id); a = Math.min(a, q.at[0]); b = Math.min(b, q.at[1]); c = Math.max(c, q.at[0] + sw); d = Math.max(d, q.at[1] + sh); } const z = clamp(Math.min((w - 70) / (c - a), (h - 100) / (d - b)), .2, 1.1); this.look((w - (c - a) * z) / 2 - a * z, (h - 34 - (d - b) * z) / 2 - b * z + 4, z, soft); }
    // A new block must be in sight: everything moves over, and if that is not enough, it becomes smaller.
    reveal(id) {
      const b = this.flow.blocks.find(q => q.id === id), w = this.host.clientWidth, h = this.host.clientHeight; if (!b || !w) return; const [bw, bh] = this.size(id).map(v => v * this.z), x = this.x + b.at[0] * this.z, y = this.y + b.at[1] * this.z, edge = 30;
      if (x >= edge / 2 && y >= edge / 2 && x + bw <= w - edge / 2 && y + bh <= h - edge / 2) return; if (this.flow.blocks.length < 9) { this.fit(true); return; }
      this.look(this.x + Math.min(0, w - edge - x - bw) + Math.max(0, edge - x), this.y + Math.min(0, h - edge - y - bh) + Math.max(0, edge - y), this.z, true);
    }
    at(e) { const r = this.host.getBoundingClientRect(); return [(e.clientX - r.left - this.x) / this.z, (e.clientY - r.top - this.y) / this.z]; }
    get middle() { return [(this.host.clientWidth / 2 - this.x) / this.z - WIDE / 2, (this.host.clientHeight / 2 - this.y) / this.z - 70]; }

    // -- the blocks --
    sync() {
      const now = new Set(this.flow.blocks.map(b => b.id)); for (const [id, c] of this.cards) if (!now.has(id) || c.mark !== this.markOf(this.flow.block(id))) { this.seen.unobserve(c.el); c.el.remove(); this.cards.delete(id); }
      for (const b of this.flow.blocks) { let c = this.cards.get(b.id); if (!c) { c = this.card(b); this.cards.set(b.id, c); this.layer.append(c.el); this.seen.observe(c.el); } c.b = b; this.dress(c); } for (const id of this.chosen) if (!now.has(id)) this.chosen.delete(id); if (this.wire && !this.flow.wires.includes(this.wire)) this.wire = null;
      this.cards.forEach(c => this.measure(c)); this.wired(); this.paint(); this.empty.hidden = this.flow.blocks.length > 0;
    }
    markOf(b) { const i = this.lab.info(b); return JSON.stringify([this.flow.before, b.kind, !!b.small, i.ins.map(p => [p.key, p.label, p.takes, p.many]), i.outs.map(p => [p.key, p.label, p.takes])]); }
    card(b) {
      const c = { b, mark: this.markOf(b) }, info = this.lab.info(b), rows = Math.max(info.ins.length, info.outs.length), full = !b.small, listed = full && rows > 1; c.name = el("b"); c.said = el("p", { class: "said" }); c.bar = el("i", { class: "work" }); c.ports = new Map();
      const port = (p, out, i, n) => { const kinds = p.takes, tint = kinds.length === 1 ? kinds[0] : "any", e = el("button", { type: "button", tabindex: -1, class: `port ${out ? "out" : "in"} k-${tint}`, "data-key": p.key, title: `${p.label}: ${kinds.length === 5 ? "anything" : kinds.map(k => NL.CARRIES[k][1]).join(" or ")}`, "aria-label": p.label }); c.ports.set((out ? "o:" : "i:") + p.key, { el: e, p, out }); if (listed) return e; e.style.top = full ? "21px" : `${(i + .5) / n * 100}%`; return e; };
      const ins = info.ins.map((p, i) => port(p, false, i, info.ins.length)), outs = info.outs.map((p, i) => port(p, true, i, info.outs.length));
      if (b.kind === "note") { const text = el("textarea", { rows: 1, "aria-label": "Note", placeholder: "Write something", onpointerdown: e => { if (this.chosen.has(b.id)) e.stopPropagation(); }, oninput: () => { c.b.set.text = text.value; grow(); this.on.change("text" + b.id); } }), grow = () => { text.style.height = "0"; text.style.height = text.scrollHeight + "px"; }; c.text = text; c.grow = grow; c.el = el("article", { class: "block note", "data-id": b.id, tabindex: -1 }, text); return c; }
      c.canvas = el("canvas", { "aria-hidden": "true" }); c.big = el("strong", { class: "big" }); const head = el("header", {}, el("span", { class: "kind" }, icon(NL.blockIcon(b.kind))), c.name, c.bar);
      if (b.small) c.el = el("article", { class: "block small" }, el("div", { class: "thumb" }, c.canvas, icon(NL.blockIcon(b.kind))), el("div", { class: "words" }, c.name, c.said), c.bar, ins, outs);
      else {
        if (b.kind === "pad") { c.pad = new NL.Pad(b.set.strokes, text => { c.b.set.strokes = text; this.on.change("strokes" + b.id, true); }); c.wipe = button("Clear", () => c.pad.clear(), { kind: "quiet" }); }
        const sockets = listed ? el("div", { class: "sockets" }, Array.from({ length: rows }, (_, i) => el("div", {}, ins[i] ? [ins[i], el("span", {}, info.ins[i].label)] : el("span"), outs[i] ? [el("span", { class: "to" }, info.outs[i].label), outs[i]] : null))) : [ins, outs];
        c.el = el("article", { class: `block full${c.pad ? " drawn-on" : ""}` }, head, sockets, c.pad ? c.pad.host : null, el("div", { class: "face" }, c.big, c.canvas), el("div", { class: "foot" }, c.said, c.wipe || null), el("span", { class: "size", title: "Make it larger or smaller" }));
      }
      Object.assign(c.el.dataset, { id: b.id }); c.el.tabIndex = -1; c.el.setAttribute("role", "group"); return c;
    }
    // Its place, its name and its newest result.
    dress(c) {
      const b = c.b, info = this.lab.info(b), n = info.news || {}; c.el.style.left = b.at[0] + "px"; c.el.style.top = b.at[1] + "px"; if (!b.small) c.el.style.width = (b.w || (b.kind === "note" ? 250 : ["chart", "decide"].includes(b.kind) ? 290 : WIDE)) + "px"; if (b.kind === "note") { if (document.activeElement !== c.text) c.text.value = b.set.text || ""; c.grow(); return; }
      const name = b.name || this.lab.nameOf(b); if (c.name.textContent !== name) c.name.textContent = name; const state = n.state || "new", bad = state === "failed", asks = state === "asks"; for (const s of ["failed", "asks", "running", "waiting", "done", "new", "old"]) c.el.classList.toggle(s, s === state || (s === "old" && !!n.old));
      const said = asks ? "Python from a file. Read it, then run it." : bad || n.text ? n.text : state === "running" ? n.step || "Working" : state === "new" ? "" : n.text || ""; const short = b.small && n.big ? n.big : said; if (c.words !== short + state) { c.words = short + state; c.said.replaceChildren(...(asks ? [short, button("Run it", e => { e.stopPropagation(); this.on.trust(); }, { kind: "chip" })] : [short])); c.said.title = said; }
      c.bar.style.setProperty("--p", state === "running" ? `${Math.max(4, Math.round((n.part || 0) * 100))}%` : "0%"); c.el.style.setProperty("--glow", n.glow !== undefined && state !== "failed" ? n.glow.toFixed(3) : 0); c.el.classList.toggle("lit", (n.glow || 0) > .5); if (c.pad) c.pad.set(b.set.strokes || "");
      if (!b.small) { const big = n.big && !["train", "group"].includes(b.kind) ? n.big : ""; c.big.textContent = big; c.big.hidden = !big; } c.el.setAttribute("aria-label", `${name}. ${n.big || ""} ${said}`); if (c.shown !== n.mark || c.panel !== n.panel) { c.shown = n.mark; c.panel = n.panel; this.face(c); }
    }
    // The small chart on a block.
    face(c) { if (!c.canvas) { return; } if (c.pad) c.pad.paint(); const P = c.panel, box = c.canvas.parentElement; box.classList.toggle("bare", !P); if (!P) return; const w = c.canvas.clientWidth, h = c.canvas.clientHeight; if (!w || !h) return; const r = 2, g = c.canvas.getContext("2d"); c.canvas.width = w * r; c.canvas.height = h * r; g.setTransform(r, 0, 0, r, 0, 0); g.font = NL.FONT; g.lineJoin = "round"; try { NL.mini(g, P, w, h); } catch (e) { console.error(e); } }
    // News of a block: it is dressed again, and what it gives runs along its wires.
    news(id) { const c = this.cards.get(id); if (!c) return; if (c.mark !== this.markOf(c.b)) { this.sync(); return; } const was = c.shown; this.dress(c); const n = this.lab.info(c.b).news || {}; if (n.state === "done" && was !== n.mark) this.sent(id); this.tint(); }

    // -- the wires --
    measure(c) { for (const p of c.ports.values()) { let e = p.el, x = e.offsetWidth / 2, y = e.offsetHeight / 2; while (e && e !== c.el) { x += e.offsetLeft; y += e.offsetTop; e = e.offsetParent; } p.x = x; p.y = y; } }
    end(id, key, out) { const c = this.cards.get(id), p = c && c.ports.get((out ? "o:" : "i:") + key); if (!c) return null; return p ? [c.b.at[0] + p.x, c.b.at[1] + p.y] : [c.b.at[0] + (out ? c.el.offsetWidth : 0), c.b.at[1] + 21]; }
    // A wire that goes back to the left runs below both blocks, so that one can follow it.
    bend([x1, y1], [x2, y2], floor = null) { if (x2 >= x1 + 24 || floor === null) { const d = x2 >= x1 + 24 ? Math.max(30, Math.min((x2 - x1) * .5, 190)) : Math.min(220, 70 + (x1 - x2) * .35); return `M${x1} ${y1}C${x1 + d} ${y1} ${x2 - d} ${y2} ${x2} ${y2}`; } const r1 = Math.min(26, (floor - y1) / 2), r2 = Math.min(26, (floor - y2) / 2); return `M${x1} ${y1}H${x1 + 8}Q${x1 + 8 + r1} ${y1} ${x1 + 8 + r1} ${y1 + r1}V${floor - r1}Q${x1 + 8 + r1} ${floor} ${x1 + 8} ${floor}H${x2 - 8}Q${x2 - 8 - r2} ${floor} ${x2 - 8 - r2} ${floor - r2}V${y2 + r2}Q${x2 - 8 - r2} ${y2} ${x2 - 8} ${y2}H${x2}`; }
    wired() {
      this.lines.replaceChildren(); this.layer.querySelectorAll(".onwire").forEach(e => e.remove()); this.paths = this.flow.wires.map(w => { const g = svg("g", { class: "wire" }), hit = svg("path", { class: "hit" }), under = svg("path", { class: "under" }), over = svg("path", { class: "over" }), run = svg("path", { class: "run", pathLength: 100 }); g.append(under, over, run, hit); this.lines.append(g); g.addEventListener("pointerdown", e => { if (e.button) return; e.stopPropagation(); this.host.focus({ preventScroll: true }); this.chosen.clear(); this.wire = w; this.paint(); this.on.choose(); }); const words = this.wireWords(w), chip = words ? el("button", { type: "button", tabindex: -1, class: "onwire", title: "Settings of this wire", onpointerdown: e => { e.stopPropagation(); this.chosen.clear(); this.wire = w; this.paint(); this.on.choose(); } }, words) : null; if (chip) this.layer.append(chip); return { w, g, all: [hit, under, over, run], chip }; }); this.route(); this.tint();
    }
    wireWords(w) { const s = w.set || {}, out = []; if (s.gain !== undefined && +s.gain !== 1) out.push(`× ${num(+s.gain)}`); if (s.strength !== undefined) out.push(`${s.holds ? "holds back " : ""}${num(+s.strength)}`); else if (s.holds) out.push("holds back"); if (s.fade !== undefined && +s.fade !== 5) out.push(`${num(+s.fade)} ms`); return out.join(", "); }
    route(only = null) { for (const p of this.paths || []) { if (only && !only.has(p.w.from[0]) && !only.has(p.w.to[0])) continue; const a = this.end(...p.w.from, true), b = this.end(...p.w.to, false); if (!a || !b) continue; const back = b[0] < a[0] + 24, foot = id => { const c = this.cards.get(id); return c.b.at[1] + c.el.offsetHeight; }, floor = back ? Math.max(foot(p.w.from[0]), foot(p.w.to[0])) + 30 : null, d = this.bend(a, b, floor); p.all.forEach(e => e.setAttribute("d", d)); if (p.chip) { p.chip.style.left = (a[0] + b[0]) / 2 + "px"; p.chip.style.top = (back ? floor : (a[1] + b[1]) / 2) + "px"; } } }
    // The look of a wire tells what it carries, and how loudly.
    tint() { const lone = b => this.lab.info(b).outs.length < 2; for (const p of this.paths || []) { const b = this.flow.block(p.w.from[0]), n = b && this.lab.info(b).news, kind = this.lab.carries(p.w.from), aim = this.flow.block(p.w.to[0]), wrong = aim && this.lab.info(aim).news?.state === "failed" && !this.fits(p.w); p.g.setAttribute("class", `wire k-${kind || "any"}${this.wire === p.w ? " on" : ""}${wrong ? " wrong" : ""}${n && n.glow !== undefined && (b.kind !== "group" || lone(b)) ? n.glow > .5 ? " loud" : " still" : ""}`); } this.cards.forEach(c => c.ports.forEach((p, key) => p.el.classList.toggle("used", this.flow.wires.some(w => (p.out ? w.from : w.to)[0] === c.b.id && (p.out ? w.from : w.to)[1] === key.slice(2))))); }
    fits(w) { const kind = this.lab.carries(w.from), p = this.lab.port(w.to, false); return !kind || !p || p.takes.includes(kind); }
    sent(id) { if (NL.calm.matches) return; for (const p of this.paths || []) if (p.w.from[0] === id) { const run = p.all[3]; run.classList.remove("go"); void run.getBoundingClientRect(); run.classList.add("go"); } }
    paint() { this.cards.forEach((c, id) => c.el.classList.toggle("on", this.chosen.has(id))); this.tint(); }
    choose(ids, tell = true) { this.chosen = new Set(ids); this.wire = null; this.paint(); if (tell) this.on.choose(); }

    // -- hands --
    gestures() {
      const host = this.host, fingers = new Map(); let mode = null, from = null, pinch = null; const inner = e => e.target.closest("textarea,input,select,.btn,.pad");
      host.addEventListener("wheel", e => { if (e.target.closest("textarea") && document.activeElement === e.target) return; e.preventDefault(); const r = host.getBoundingClientRect(), by = e.deltaMode ? 30 : 1; if (e.ctrlKey || e.metaKey) this.scale(Math.exp(-e.deltaY * by * .0022 * (Math.abs(e.deltaY) < 30 ? 4 : 1)), [e.clientX - r.left, e.clientY - r.top]); else this.look(this.x - (e.shiftKey ? e.deltaY : e.deltaX) * by, this.y - (e.shiftKey ? 0 : e.deltaY) * by, this.z); }, { passive: false });
      host.addEventListener("pointerdown", e => {
        if (e.target.closest(".zoom,.onwire")) return; fingers.set(e.pointerId, [e.clientX, e.clientY]); if (fingers.size === 2) { const [a, b] = [...fingers.values()], r = host.getBoundingClientRect(); pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), z: this.z, at: [(a[0] + b[0]) / 2 - r.left, (a[1] + b[1]) / 2 - r.top], x: this.x, y: this.y }; mode = "pinch"; this.dropWire(); return; }
        const middle = e.button === 1; if (e.button && !middle) return; const port = e.target.closest(".port"), block = e.target.closest(".block"), size = e.target.closest(".size"); from = { x: e.clientX, y: e.clientY, bx: this.x, by: this.y, moved: false };
        if (port && !middle) { e.preventDefault(); mode = "wire"; this.pull(port, block.dataset.id, e); host.setPointerCapture(e.pointerId); return; }
        if (block && !middle) {
          const id = block.dataset.id; if (inner(e) && !(e.target.closest("textarea") && !this.chosen.has(id))) { if (!this.chosen.has(id)) this.choose([id]); fingers.delete(e.pointerId); return; } if (size) { mode = "size"; const c = this.cards.get(id); from = { ...from, c, w: c.el.offsetWidth, h: c.canvas.clientHeight || 90 }; host.setPointerCapture(e.pointerId); e.preventDefault(); return; }
          if (e.shiftKey || e.ctrlKey || e.metaKey) { const s = new Set(this.chosen); if (s.has(id)) s.delete(id); else s.add(id); this.choose(s); } else if (!this.chosen.has(id)) this.choose([id]); mode = "move"; from.places = [...this.chosen].map(q => [this.flow.block(q), [...this.flow.block(q).at]]); host.setPointerCapture(e.pointerId); host.focus({ preventScroll: true }); if (!e.target.closest("textarea")) e.preventDefault(); return;
        }
        host.focus({ preventScroll: true }); host.setPointerCapture(e.pointerId); e.preventDefault(); if (e.shiftKey && !middle) { mode = "mark"; this.frame = el("div", { class: "marquee" }); host.append(this.frame); from.had = new Set(this.chosen); } else { mode = "pan"; host.classList.add("panning"); }
      });
      host.addEventListener("pointermove", e => {
        if (fingers.has(e.pointerId)) fingers.set(e.pointerId, [e.clientX, e.clientY]); if (!mode) return; if (mode === "pinch") { if (fingers.size < 2) return; const [a, b] = [...fingers.values()], r = host.getBoundingClientRect(), z = clamp(pinch.z * Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d, .15, 2.5), k = z / pinch.z, mx = (a[0] + b[0]) / 2 - r.left, my = (a[1] + b[1]) / 2 - r.top; this.look(mx - (pinch.at[0] - pinch.x) * k, my - (pinch.at[1] - pinch.y) * k, z); return; }
        const dx = e.clientX - from.x, dy = e.clientY - from.y; if (!from.moved && Math.hypot(dx, dy) < 4) return; from.moved = true;
        if (mode === "pan") this.look(from.bx + dx, from.by + dy, this.z);
        if (mode === "move") { for (const [b, [x, y]] of from.places) { b.at = [Math.round((x + dx / this.z) / STEP) * STEP, Math.round((y + dy / this.z) / STEP) * STEP]; const c = this.cards.get(b.id); c.el.style.left = b.at[0] + "px"; c.el.style.top = b.at[1] + "px"; } this.route(this.chosen); }
        if (mode === "size") { const b = from.c.b; b.w = clamp(Math.round((from.w + dx / this.z) / STEP) * STEP, 180, 900); b.h = clamp(Math.round((from.h + dy / this.z) / STEP) * STEP, 48, 700); from.c.el.style.width = b.w + "px"; from.c.el.style.setProperty("--face", b.h + "px"); this.measure(from.c); this.face(from.c); this.route(new Set([b.id])); }
        if (mode === "mark") { const r = host.getBoundingClientRect(), x = Math.min(e.clientX, from.x) - r.left, y = Math.min(e.clientY, from.y) - r.top, w = Math.abs(dx), h = Math.abs(dy); Object.assign(this.frame.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" }); const a = [(x - this.x) / this.z, (y - this.y) / this.z], b = [(x + w - this.x) / this.z, (y + h - this.y) / this.z], got = new Set(from.had); for (const q of this.flow.blocks) { const [sw, sh] = this.size(q.id); if (q.at[0] < b[0] && q.at[0] + sw > a[0] && q.at[1] < b[1] && q.at[1] + sh > a[1]) got.add(q.id); } this.chosen = got; this.wire = null; this.paint(); }
        if (mode === "wire") this.lead(e);
      });
      const up = e => { fingers.delete(e.pointerId); if (!mode) return; const was = mode; if (was === "pinch") { if (fingers.size < 2) mode = null; return; } mode = null; host.classList.remove("panning"); if (was === "mark") { this.frame.remove(); this.on.choose(); } if (was === "pan" && !from.moved && (this.chosen.size || this.wire)) this.choose([]); if (was === "pan" && from.moved) this.on.looked(); if (was === "move" && !from.moved) this.on.tapped(); if ((was === "move" || was === "size") && from.moved) this.on.change("", false, true); if (was === "wire") this.land(e, from.moved); };
      host.addEventListener("pointerup", up); host.addEventListener("pointercancel", e => { if (mode === "wire") this.dropWire(); fingers.delete(e.pointerId); mode = null; host.classList.remove("panning"); if (this.frame) this.frame.remove(); });
      host.addEventListener("dblclick", e => { if (inner(e) || e.target.closest(".zoom,.port")) return; const block = e.target.closest(".block"); if (block) this.on.open(block.dataset.id); else if (!e.target.closest(".wire")) this.on.offer({ x: e.clientX, y: e.clientY }, null, this.at(e)); });
      host.addEventListener("contextmenu", e => { if (e.target.closest("textarea")) return; e.preventDefault(); const block = e.target.closest(".block"); if (block) { if (!this.chosen.has(block.dataset.id)) this.choose([block.dataset.id]); this.on.menu({ x: e.clientX, y: e.clientY }); } else this.on.offer({ x: e.clientX, y: e.clientY }, null, this.at(e)); });
      host.addEventListener("keydown", e => this.on.key(e));
    }
    // A wire that is being pulled. It starts at an output, or at an input, or takes the loose end of one that is there.
    pull(port, id, e) {
      let out = port.classList.contains("out"), key = port.dataset.key, home = [id, key]; const info = this.lab.port([id, key], out); this.loose = null; if (!out) { const here = this.flow.wires.filter(w => w.to[0] === id && w.to[1] === key); if (here.length === 1 || (here.length && !info.many)) { const w = here[here.length - 1]; this.loose = w; home = w.from; out = true; } }
      this.lead_ = { out, home, kind: out ? this.lab.carries(home) : null, takes: out ? null : info ? info.takes : null }; this.thread = svg("g", { class: `wire pulled k-${this.lead_.kind || "any"}` }); this.thread.append(svg("path", { class: "under" }), svg("path", { class: "over" })); this.lines.append(this.thread); if (this.loose) { const p = this.paths.find(q => q.w === this.loose); if (p) p.g.style.display = "none"; }
      this.host.classList.add("pulling-wire"); this.cards.forEach((c, cid) => c.ports.forEach(p => { const good = p.out !== out && cid !== home[0] && (out ? !this.lead_.kind || p.p.takes.includes(this.lead_.kind) : !p.p.takes.length || p.p.takes.some(k => this.lead_.takes.includes(k))), bridge = !good && out && p.out !== out && cid !== home[0] && p.p.takes.some(k => NL.BRIDGES[`${this.lead_.kind}>${k}`]); p.el.classList.toggle("fits", good); p.el.classList.toggle("bridge", bridge); })); this.lead(e);
    }
    lead(e) { const L = this.lead_; if (!L) return; const p = this.at(e), a = this.end(...L.home, L.out), near = this.near(e); L.to = near; const b = near ? this.end(near.id, near.key, !L.out) : p, d = L.out ? this.bend(a, b) : this.bend(b, a); this.thread.querySelectorAll("path").forEach(q => q.setAttribute("d", d)); this.layer.querySelectorAll(".port.aim").forEach(q => q.classList.remove("aim")); if (near) near.el.classList.add("aim"); }
    near(e) { const p = this.at(e), L = this.lead_, reach = Math.max(26, 30 / this.z); let best = null, d = Infinity; this.cards.forEach((c, id) => { if (id === L.home[0]) return; const over = p[0] >= c.b.at[0] - 14 && p[0] <= c.b.at[0] + c.el.offsetWidth + 14 && p[1] >= c.b.at[1] - 10 && p[1] <= c.b.at[1] + c.el.offsetHeight + 10; c.ports.forEach((q, key) => { if (q.out === L.out) return; const good = q.el.classList.contains("fits"), way = good || q.el.classList.contains("bridge"), far = Math.hypot(c.b.at[0] + q.x - p[0], c.b.at[1] + q.y - p[1]) + (good ? 0 : 40); if ((far < reach || (over && way)) && far < d) { d = far; best = { id, key: key.slice(2), el: q.el, p: q.p, good, way }; } }); }); return best; }
    dropWire() { if (!this.lead_) return; this.thread.remove(); this.lead_ = null; this.host.classList.remove("pulling-wire"); this.layer.querySelectorAll(".fits,.bridge,.aim").forEach(q => q.classList.remove("fits", "bridge", "aim")); if (this.loose) { const p = this.paths.find(q => q.w === this.loose); if (p) p.g.style.display = ""; } }
    land(e, moved) {
      const L = this.lead_, loose = this.loose, to = L && L.to, at = this.at(e); this.dropWire(); if (!L) return; if (!moved) { this.choose([L.home[0]]); return; }
      if (to) { if (loose && loose.to[0] === to.id && loose.to[1] === to.key) return; const old = loose ? loose.set : {}; if (loose) this.flow.cut(loose); if (L.out) this.on.connect(L.home, [to.id, to.key], old); else this.on.connect([to.id, to.key], L.home, {}); return; }
      if (loose) { this.flow.cut(loose); this.on.change(); return; } this.on.offer({ x: e.clientX, y: e.clientY }, L.out ? { gives: L.kind, from: L.home } : { takes: L.takes, to: L.home }, [at[0] - (L.out ? 0 : WIDE), at[1] - 21]);
    }
    close() { this.off(); this.seen.disconnect(); }
  };
})(globalThis.NL || (globalThis.NL = {}));
