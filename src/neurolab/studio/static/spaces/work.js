// The Work space: a bench. One recording lies on it. The shelf at the left holds the others and your answers.
// Under the recording stand the questions that fit it. An answer appears in the row of its question.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, icon = NL.icon, button = NL.button, num = NL.num, clamp = NL.clamp, S = NL.SPACES.work;

  // -- recordings -------------------------------------------------------------------------------------------------
  const PRACTICE = [["practice/tetrode", "Four wires near six neurons"], ["practice/arm", "Forty neurons while a hand reaches"], ["practice/links", "Twelve neurons, two true links"]].map(([path, name]) => ({ path, name, practice: true }));
  const ENDS = ".csv,.tsv,.txt,.npy,.npz,.mat,.edf,.bdf,.nwb,.abf,.rhd,.vhdr,.smr,.ncs", quoted = s => /[\s"'\\]/.test(s) ? `"${s.replace(/["\\]/g, "\\$&")}"` : s;
  const nameOf = path => { const p = PRACTICE.find(q => q.path === path); return p ? t(p.name) : path.split("/").pop(); }, weight = n => n >= 1e6 ? `${num(n / 1e6, 2)} MB` : `${Math.max(1, Math.round(n / 1e3))} kB`;
  S.nameOf = nameOf; const thingOf = path => ({ kind: "recording", path, title: nameOf(path) }), resultOf = r => ({ kind: "result", id: r.id, command: r.command, sort: r.kind, title: r.title });
  let onDesk = ""; const put = path => { NL.open("home", { file: path }, { space: "work" }); };
  // A file that comes in through this page goes straight onto the desk.
  let awaited = 0; const pick = () => { const i = el("input", { type: "file", multiple: true, accept: ENDS, onchange: () => { if (i.files.length) { awaited = Date.now(); NL.take([...i.files]); } } }); i.click(); };
  let seen = null; const arrivals = rows => { const fresh = seen && rows.find(r => !seen.has(r.path)); seen = new Set(rows.map(r => r.path)); if (fresh && Date.now() - awaited < 120000) { awaited = 0; put(fresh.path); } };
  const recordingMenu = (at, path) => NL.menu(at, [{ name: t("Put it on the desk"), icon: "record", go: () => put(path) }, { name: t("What is in this file?"), icon: "tools", note: t("Its checks, in words"), go: () => NL.open("tools", { tool: "open", file: path }) }, ...((rows => rows.length ? ["-", ...rows] : [])(NL.handRows(thingOf(path), "work")))]);
  const listOf = (rows, now = "") => el("ul", { class: "holds" }, rows.map(r => { const b = el("button", { type: "button", class: "hold", "aria-current": r.path === now ? "true" : null, onclick: () => put(r.path) }, el("b", {}, r.name), el("small", {}, r.practice ? r.path : `${weight(r.size)}, ${NL.kept.ago(r.time * 1000)}`)); NL.carry(b, () => thingOf(r.path)); return el("li", {}, b, button("", e => recordingMenu(e.currentTarget, r.path), { icon: "more", title: t("More about {0}", r.name), kind: "quiet" })); }));

  // -- the shelf: it stays while the pages of this space change ------------------------------------------------------
  S.wide = 286;
  S.side = host => {
    const box = el("div", { class: "bench-shelf" }); host.append(box);
    const paint = async () => {
      const [f, runs] = await Promise.all([NL.kept.files().catch(() => ({ recordings: [] })), NL.kept.runs().catch(() => [])]), mine = [...(f.recordings || [])].sort((a, b) => b.time - a.time);
      const yours = mine.length || NL.level() !== "new" ? [el("h2", {}, t("Your recordings")), mine.length ? listOf(mine.slice(0, 40), onDesk) : el("p", { class: "none" }, t("None yet. Drop one anywhere on this window."))] : [], practice = [el("h2", {}, t("Practice recordings")), listOf(PRACTICE.map(p => ({ ...p, name: t(p.name) })), onDesk)];
      box.replaceChildren(button(t("Open a recording"), pick, { icon: "plus", kind: "open" }), ...(NL.level() === "new" ? [...practice, ...yours] : [...yours, ...practice]), ...(runs.length ? [el("h2", {}, t("Latest answers")), el("ul", { class: "holds" }, runs.slice(0, 6).map(r => { const b = el("button", { type: "button", class: "hold", onclick: () => NL.open("run", { id: r.id }, { space: "work" }) }, el("b", {}, r.title), el("small", {}, NL.kept.ago(r.when))); NL.carry(b, () => resultOf(r)); return el("li", {}, b, button("", e => { const rows = NL.handRows(resultOf(r), "work"); if (rows.length) NL.menu(e.currentTarget, [...rows, "-", { name: t("All of its options"), icon: "more", go: () => NL.kept.runMenu(b, r) }]); else NL.kept.runMenu(e.currentTarget, r); }, { icon: "more", title: t("More about {0}", r.title), kind: "quiet" })); })), runs.length > 6 ? button(t("All {0} answers", runs.length), () => NL.open("results", {}, { space: "work" }), { kind: "quiet all" }) : null] : []));
    };
    for (const what of ["runs", "files", "you", "on-desk"]) NL.on(what, () => paint().catch(NL.trouble)); paint(); return {};
  };

  // -- reading a recording ------------------------------------------------------------------------------------------------
  // The canvas already has a block that reads every kind of recording, so the desk asks that block: first for the whole,
  // then for the piece in view. What comes back keeps the lowest and highest value of every stretch.
  const Reader = () => {
    const id = `desk-${crypto.randomUUID().slice(0, 12)}`; let turn = 0, shut = false;
    const run = async (blocks, wires = []) => {
      const mine = ++turn, r = await NL.ask("/api/flow", { canvas: id, scripts: false, flow: { flow: 1, title: "desk", time: 1000, seed: 1, blocks: blocks.map(b => ({ at: [0, 0], ...b })), wires } }), news = {}; let at = r.at, busy = true;
      while (busy) { const q = await NL.ask(`/api/flow?canvas=${id}&since=${at}`); if (shut || mine !== turn) return null; at = q.next; for (const n of q.news) if (n.turn === r.turn && n.block) news[n.block] = { ...news[n.block], ...n }; busy = q.busy; }
      return news;
    };
    const panels = async block => (await NL.ask(`/api/flow/panels?canvas=${id}&block=${block}`));
    return { run, panels, close: () => { shut = true; NL.ask("/api/flow/close", { canvas: id }).catch(() => {}); } };
  };
  // Panels become lanes, one below the other, in seconds from the beginning of the file.
  const lanesOf = (panels, from = 0) => {
    const lanes = []; let trains = null;
    for (const P of panels) {
      if (P.type === "raster") { trains = { rows: P.trains.map(r => r.map(v => v / 1000 + from)), names: P.names, till: P.span[1] / 1000 + from }; continue; }
      const k = P.x === "s" ? 1 : .001; let peak = 0; for (const s of P.series) for (const v of s.y) if (v !== null && Math.abs(v) > peak) peak = Math.abs(v); const small = P.y === "mV" && peak < 1, unit = small ? "µV" : (P.y || "").replace(/^u/, "µ");
      for (const s of P.series) lanes.push({ name: s.name.replace(/\s*\([^)]*\)$/, ""), group: P.title, unit, x: s.x.map(v => v * k + from), y: small ? s.y.map(v => v === null ? null : v * 1000) : s.y });
    }
    return { lanes, trains };
  };
  const spanOf = lanes => { const by = {}; for (const L of lanes) { let lo = Infinity, hi = -Infinity, sum = 0, n = 0; for (const v of L.y) if (v !== null) { if (v < lo) lo = v; if (v > hi) hi = v; sum += v; n++; } const G = by[L.group] || (by[L.group] = { reach: 0, mid: {} }); G.mid[L.name] = (lo + hi) / 2; G.reach = Math.max(G.reach, hi - lo || 1); } return by; };
  const round = v => { const p = 10 ** Math.floor(Math.log10(v)), q = v / p; return (q >= 5 ? 5 : q >= 2 ? 2 : 1) * p; }, clock = s => s >= 60 ? `${Math.floor(s / 60)} min${Math.round(s % 60) ? ` ${Math.round(s % 60)} s` : ""}` : `${num(s)} s`;

  // The screen of the bench: the piece in view, and under it the whole recording with a window that you move.
  const Scope = onView => {
    const main = el("canvas", { class: "main", tabindex: 0, role: "img" }), over = el("canvas", { class: "over", role: "img", "aria-label": t("The whole recording. Drag the window to another moment.") }), read = el("output"), steps = el("div", { class: "zooms" }, button("", () => zoom(.5), { icon: "plus", title: t("Closer"), kind: "quiet" }), button("", () => zoom(2), { icon: "minus", title: t("Wider"), kind: "quiet" }), button("", () => set(0, total), { icon: "grow", title: t("The whole recording"), kind: "quiet" })), wait = el("p", { class: "wait" });
    const host = el("figure", { class: "scope" }, main, over, steps, read, wait); let whole = null, piece = null, spans = {}, back = null, total = 1, a = 0, b = 1, hover = null;
    let gutter = 96; const GUT = () => gutter, END = 14, px = (s, w) => GUT() + (s - a) / (b - a) * (w - GUT() - END), at = (x, w) => a + (x - GUT()) / (w - GUT() - END) * (b - a);
    const told = NL.later(() => onView(a, b), 140), set = (x, y) => { const len = clamp(y - x, Math.min(.004, total), total); a = clamp(x, 0, total - len); b = a + len; draw(); told(); }, zoom = (k, mid = (a + b) / 2) => { const len = clamp((b - a) * k, Math.min(.004, total), total), u = (mid - a) / (b - a); set(mid - len * u, mid + len * (1 - u)); };
    const trace = (g, L, X, Y, from, to, colour, width) => { const { x, y } = L; let i = 0; if (x[0] < from) { let hi = x.length - 1; while (i < hi) { const m = (i + hi) >> 1; if (x[m] < from) i = m + 1; else hi = m; } i = Math.max(0, i - 1); } g.strokeStyle = colour; g.lineWidth = width; g.beginPath(); let up = true; for (; i < x.length; i++) { const v = y[i]; if (v === null) { up = true; continue; } if (up) g.moveTo(X(x[i]), Y(v)); else g.lineTo(X(x[i]), Y(v)); up = false; if (x[i] > to) break; } g.stroke(); };
    const draw = () => {
      const [g, w, h] = NL.sheet(main), C = NL.C; if (!whole || w < 60) return; const slim = w < 560, names = whole.lanes.map(L => L.name); gutter = clamp(Math.max(...names.map(n => g.measureText(n).width), g.measureText("1,000 pA").width) + (slim ? 28 : 44), slim ? 68 : 96, slim ? 80 : 150); const brief = n => { if (g.measureText(n).width <= gutter - (slim ? 26 : 40)) return n; while (n.length > 2 && g.measureText(n + "…").width > gutter - (slim ? 26 : 40)) n = n.slice(0, -1); return n.trim() + "…"; }, gut = gutter, foot = 26, H = h - foot, X = s => px(s, w), fine = piece && piece.from <= a + 1e-9 && piece.till >= b - 1e-9 ? piece.data : null, D = fine || whole, lanes = D.lanes, trains = D.trains;
      const many = trains ? trains.rows.length : 0, alone = !lanes.length, share = L => L.group === "current" || L.group === "movement" ? .5 : 1, tr = many ? many === 1 ? .14 : alone ? 1 : clamp(many * .06, .8, 2.2) : 0, sum = lanes.reduce((s, L) => s + share(L), 0) + tr, unit = (H - 16) / sum;
      // Paper: a line for every step of time.
      const ticks = NL.nice(a, b, Math.max(2, (w - gut) / 110)); g.strokeStyle = C.rule; g.lineWidth = 1; g.beginPath(); for (const s of ticks) { const x = Math.round(X(s)) + .5; g.moveTo(x, 0); g.lineTo(x, H); } g.moveTo(0, H + .5); g.lineTo(w, H + .5); g.stroke();
      g.fillStyle = C.soft; g.textBaseline = "middle"; g.textAlign = "center"; const milli = b - a < 1; for (const s of ticks) { const x = X(s); if (x < w - 70) g.fillText(milli ? num(s * 1000, 6) : num(s, 5), x, H + foot / 2 + 1); } g.textAlign = "right"; g.fillText(milli ? "ms" : "s", w - END, H + foot / 2 + 1);
      let y = 8; const first = {};
      for (const L of lanes) {
        const high = share(L) * unit, G = spans[L.group] || { reach: 1, mid: {} }, count = lanes.filter(q => q.group === L.group).length, k = high * (count > 2 ? 1.5 : .84) / G.reach, mid = G.mid[L.name] ?? 0, cy = y + high / 2, Y = v => cy - (v - mid) * k;
        NL.clip(g, { x: gut, y: Math.max(0, y - high * .3), w: w - gut - END, h: Math.min(H - Math.max(0, y - high * .3), high * 1.6) }, () => trace(g, L, X, Y, a, b, L.group === "current" ? C.soft : C.a, fine || b - a > total * .5 ? 1.15 : 1));
        g.textAlign = "left"; g.fillStyle = C.soft; const x = w < 560 ? 16 : 22, bar = !first[L.group]; g.fillText(brief(L.name), x, bar && count === 1 ? cy - 9 : cy); if (bar) { first[L.group] = 1; const v = round(Math.min(G.reach * .5, high * .8 / k)), len = v * k; g.strokeStyle = C.ink; g.lineWidth = 1.5; g.beginPath(); g.moveTo(gut - 9, cy + len / 2); g.lineTo(gut - 9, cy - len / 2); g.stroke(); g.fillStyle = C.ink; g.fillText(`${num(v)} ${L.unit}`, x, count === 1 ? cy + 9 : cy + Math.min(16, high / 2)); }
        if (hover && fine) { let i = L.x.findIndex(q => q >= hover); if (i > 0 && L.y[i] !== null) NL.dot(g, X(L.x[i]), Y(L.y[i]), 3, C.ink); } y += high;
      }
      if (many) { const high = tr * unit, each = high / many; g.fillStyle = C.b; for (let r = 0; r < many; r++) for (const s of trains.rows[r]) if (s >= a && s <= b) g.fillRect(X(s) - .6, y + r * each + each * .12, 1.3, Math.max(1, Math.min(each * .76, 22))); g.textAlign = "left"; const x = w < 560 ? 16 : 22; g.fillStyle = C.soft; if (each >= 15 && many > 1) trains.names.forEach((n, r) => g.fillText(n.replace("neuron ", "cell "), x, y + (r + .5) * each)); else { g.fillText(t("spikes"), x, y + (many === 1 ? each / 2 : high / 2 - 9)); if (many > 1) { g.fillStyle = C.ink; g.fillText(t("{0} cells", many), x, y + high / 2 + 9); } } }
      if (hover !== null) { const x = Math.round(X(hover)) + .5; g.strokeStyle = C.edge; g.lineWidth = 1; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
      small();
    };
    const small = () => { const [g, w, h] = NL.sheet(over), C = NL.C, gut = GUT(), W = w - gut - END, X = s => gut + s / total * W, L = back; if (!L) return; let lo = Infinity, hi = -Infinity; for (const v of L.y) if (v !== null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } const x0 = X(a), x1 = Math.max(X(b), x0 + 5); g.fillStyle = C.press; g.fillRect(x0, 0, x1 - x0, h); trace(g, L, X, v => h - 5 - (v - lo) / (hi - lo || 1) * (h - 10), 0, total, C.soft, 1); g.strokeStyle = C.ink; g.lineWidth = 1.5; g.strokeRect(x0 + .75, .75, x1 - x0 - 1.5, h - 1.5); g.fillStyle = C.soft; g.textBaseline = "middle"; g.textAlign = "left"; g.fillText(clock(total), w < 560 ? 16 : 22, h / 2); };
    const values = () => { if (hover === null || !piece) { read.textContent = ""; return; } const L = piece.data.lanes.slice(0, 2).map(q => { const i = q.x.findIndex(s => s >= hover); return i < 0 || q.y[i] === null ? null : `${q.name} ${num(q.y[i])} ${q.unit}`; }).filter(Boolean); read.textContent = [hover < 1 ? `${num(hover * 1000, 4)} ms` : `${num(hover, 5)} s`, ...L].join("   "); };
    let held = null; NL.drag(main, { cursor: "grab", start: e => { if (!whole) return false; held = { x: e.clientX, a, b }; main.style.cursor = "grabbing"; }, move: e => { if (!held) return; const d = (held.x - e.clientX) / (main.clientWidth - GUT() - END) * (held.b - held.a); set(held.a + d, held.b + d); }, end: () => { held = null; main.style.cursor = "grab"; } });
    main.addEventListener("wheel", e => { if (!whole || !(e.ctrlKey || e.metaKey || e.shiftKey)) return; e.preventDefault(); zoom(Math.exp((e.deltaY || e.deltaX) * .003), at(e.offsetX, main.clientWidth)); }, { passive: false }); main.addEventListener("dblclick", e => zoom(.4, at(e.offsetX, main.clientWidth)));
    main.addEventListener("pointermove", e => { if (held || !whole) return; const s = at(e.offsetX, main.clientWidth); hover = s >= a && s <= b ? s : null; values(); draw(); }); main.addEventListener("pointerleave", () => { hover = null; values(); draw(); });
    main.addEventListener("keydown", e => { const d = (b - a) * .25, go = { ArrowLeft: () => set(a - d, b - d), ArrowRight: () => set(a + d, b + d), "+": () => zoom(.5), "=": () => zoom(.5), "-": () => zoom(2), Home: () => set(0, b - a), End: () => set(total - (b - a), total) }[e.key]; if (go && whole) { e.preventDefault(); go(); } });
    NL.drag(over, { cursor: "ew-resize", start: () => !!whole, move: e => { const r = over.getBoundingClientRect(), s = (e.clientX - r.left - GUT()) / (r.width - GUT() - END) * total, d = (b - a) / 2; set(s - d, s + d); } });
    const sized = new ResizeObserver(draw), off = NL.onTheme(draw); sized.observe(main);
    return { host, main, show(data, rate, long, from, till) { whole = data; piece = { from: 0, till: total, data }; total = long; spans = spanOf(data.lanes); back = data.lanes.find(L => L.group !== "current") || rate; piece = null; a = clamp(from, 0, total); b = clamp(till, a + 1e-3, total); wait.hidden = true; host.classList.add("ready"); main.setAttribute("aria-label", t("The recording, from {0} to {1} seconds. Arrow keys move, plus and minus zoom.", num(a), num(b))); draw(); told(); }, detail(from, till, data) { piece = { from, till, data }; draw(); }, say(text) { wait.hidden = !text; wait.textContent = text; }, close() { sized.disconnect(); off(); } };
  };

  // -- which questions fit ---------------------------------------------------------------------------------------------------
  // WHAT is what the reader found: signals { name: { channels, unit } }, neurons, rate (0 when it was not told).
  const FITS = {
    cell: w => w.signals.voltage && w.signals.voltage.channels === 1 && w.neurons, fit: w => w.signals.voltage && w.signals.voltage.channels === 1 && w.neurons,
    trains: w => w.neurons, pairs: w => w.neurons > 1, crowd: w => w.neurons >= 8, rhythm: w => Object.keys(w.signals).length && !w.neurons && w.rate && w.rate <= 5000, sort: w => w.rate >= 8000 && !w.neurons,
  };
  const example = (tool, path) => tool.commands.some(c => c.split(" ").includes(path)), formOf = tool => `lab ${tool.form.path.join(" ")}`, commandFor = (tool, path) => tool.commands.find(c => c.split(" ").includes(path)) || `${formOf(tool)} ${quoted(path)}`;
  const count = said => said ? { one: 1, two: 2, three: 3 }[said.split(" ")[0]] || +said.split(" ")[0].replace(/,/g, "") || 0 : 0;
  const answersOf = (runs, tool, path) => runs.filter(r => r.command && r.command.startsWith(formOf(tool) + " ") && (r.command.includes(` ${path}`) || r.command.includes(`"${path}"`) || r.command.includes(`'${path}'`)));
  const asked = new Map();   // a path and a tool: the job that is working on it

  // -- the desk ------------------------------------------------------------------------------------------------------------------
  S.start = (host, params, ctx) => {
    const page = el("div", { class: "scroll workdesk" }), empty = el("div", { class: "bare-desk" }), title = el("h1"), facts = el("p", { class: "whatitis" }), notes = el("p", { class: "notes" }), rows = el("div", { class: "quests" }), help = el("p", { class: "helped" }, t("Press a question. NeuroLab answers it here with the usual settings, and keeps the answer.")); let path = "", reader = null, what = null, turn = 0, shut = false;
    const scope = Scope((a, b) => detail(a, b).catch(() => {})), others = button(t("Recordings"), e => choose(e.currentTarget), { icon: "files", kind: "others" });
    const full = el("div", { class: "lying" }, el("header", { class: "label" }, el("div", {}, title, facts), el("div", { class: "acts" }, others, button("", e => recordingMenu(e.currentTarget, path), { icon: "more", title: t("More about this recording"), kind: "quiet" }))), scope.host, notes, el("section", { class: "ledger" }, el("header", {}, el("h2", {}, t("What do you want to know about it?")), help), rows, button(t("All {0} tools", NL.state.tools.length), () => ctx.open("tools"), { icon: "tools", kind: "quiet all" })));
    page.append(empty, full); host.append(page);
    const choose = async at => { const f = await NL.kept.files().catch(() => ({})), mine = [...(f.recordings || [])].sort((a, b) => b.time - a.time).slice(0, 12), row = r => ({ name: r.name, note: r.practice ? r.path : weight(r.size), icon: r.path === path ? "check" : "record", go: () => put(r.path) }); NL.menu(at, [...(mine.length ? [t("Your recordings"), ...mine.map(row)] : []), t("Practice recordings"), ...PRACTICE.map(p => row({ ...p, name: t(p.name) })), "-", { name: t("Open a recording"), icon: "plus", go: pick }]); };

    // Nothing lies here yet.
    const blank = async () => {
      full.hidden = true; empty.hidden = false; const f = await NL.kept.files().catch(() => ({})), mine = [...(f.recordings || [])].sort((a, b) => b.time - a.time).slice(0, 8), novice = NL.level() === "new", yours = mine.length ? el("section", { class: "yours" }, el("h2", {}, t("Your recordings")), listOf(mine)) : null, practice = el("section", {}, el("h2", {}, t("Practice recordings")), el("p", { class: "notes" }, t("Made by NeuroLab, so the right answer is known.")), listOf(PRACTICE.map(p => ({ ...p, name: t(p.name) }))));
      const field = el("button", { type: "button", class: "field-drop", onclick: pick }, icon("record"), el("b", {}, t("Drop a recording here, or choose one")), el("small", {}, t("CSV, NumPy, MATLAB, EDF, NWB, Axon, Intan, Spike2, BrainVision, Neuralynx and more. It stays on this computer.")));
      if (!shut && !path) empty.replaceChildren(...[el("h1", {}, t("Put a recording on the desk")), ...(novice ? [el("p", { class: "helped" }, t("Start with a practice recording: open it, press a question, and see what an answer looks like.")), practice, field, yours] : [field, yours, practice])].filter(Boolean));
    };
    const load = async to => {
      path = onDesk = to || ""; NL.tell("on-desk", path); ctx.keep(); if (!path) { ctx.title(t(S.home)); return blank(); }
      const mine = ++turn; empty.hidden = true; full.hidden = false; title.textContent = nameOf(path); ctx.title(nameOf(path)); facts.textContent = t("Reading it"); notes.textContent = ""; rows.replaceChildren(); scope.host.classList.remove("ready"); scope.say(t("Reading {0}", path)); page.scrollTop = 0; if (!reader) reader = Reader();
      const all = { id: "all", kind: "recording", set: { from: path, start: 0, length: 1e7 } }, news = await reader.run([all]); if (!news || mine !== turn || shut) return; const n = news.all || {};
      if (n.state !== "done") { facts.textContent = path; scope.say(n.text || t("This file could not be read.")); what = null; return; }
      const gives = n.gives || {}, signals = Object.fromEntries(Object.entries(gives).filter(([, v]) => v.kind === "signal").map(([k, v]) => [k, { channels: count(v.said), unit: v.unit }])), neurons = gives.spikes ? count(gives.spikes.said) : 0, rate = +((n.text.match(/at ([\d,]+) samples/) || [])[1] || "0").replace(/,/g, ""), got = await reader.panels("all"); if (mine !== turn || shut) return; const data = lanesOf(got.panels);
      let total = parseFloat((n.text.match(/^([\d,.]+) s/) || ["", "0"])[1].replace(/,/g, "")); for (const L of data.lanes) total = Math.max(total > L.x[L.x.length - 1] + 1 ? total : 0, L.x[L.x.length - 1]); const spikes = +((n.text.match(/([\d,]+) spikes?/) || [])[1] || "0").replace(/,/g, "");
      what = { signals, neurons, rate, total }; const channels = Object.entries(signals).filter(([k]) => k !== "current" && k !== "injected"), unitOf = k => (data.lanes.find(L => L.group === k) || { unit: signals[k].unit }).unit;
      facts.replaceChildren(...[clock(total), neurons ? neurons === 1 ? t("one neuron") : t("{0} neurons", neurons) : null, spikes ? t("{0} spikes", spikes.toLocaleString("en")) : null, ...channels.map(([k, v]) => `${v.channels === 1 ? k : t("{0} channels", v.channels)}${unitOf(k) ? `, ${unitOf(k)}` : ""}`), rate ? t("{0} samples per second", rate.toLocaleString("en")) : null].filter(Boolean).map(s => el("span", {}, s)));
      notes.replaceChildren(...[path.startsWith("practice/") ? "" : path, ...got.notes.filter(x => neurons || !/^Spikes are/.test(x)).map(x => x.replace(/\buV\b/g, "µV")).filter((x, i, l) => l.findIndex(y => y.split("(")[0] === x.split("(")[0]) === i), (got.panels.find(P => P.note && P.type === "xy") || {}).note || ""].filter(Boolean).map(s => el("span", {}, s)));
      // Only spikes: the line of the whole recording is their rate.
      let beat = null; if (!data.lanes.length && neurons) { const q = await reader.run([all, { id: "rate", kind: "rate", set: { width: Math.max(200, total * 4) } }], [{ from: ["all", "spikes"], to: ["rate", "in"], set: {} }]); if (!q || mine !== turn) return; const p = q.rate && q.rate.state === "done" ? await reader.panels("rate") : null; beat = p ? lanesOf(p.panels).lanes[0] : null; }
      const long = neurons > 1 ? Math.min(total, 2600 / Math.max(1, spikes / total)) : rate >= 5000 ? Math.min(total, 1.2) : total <= 12 ? total : 10, from = long < total ? Math.min(total * .2, total - long) : 0; scope.show(data, beat, total, from, from + long); ledger();
    };
    // The piece in view, read again with every detail it has. Half a view more at both sides, so that moving a little shows no gap.
    let latest = 0; const detail = async (a, b) => { if (!what) return; const mine = ++latest, now = turn, w = b - a, from = Math.max(0, a - w / 2), till = Math.min(what.total, b + w / 2), n = await reader.run([{ id: "all", kind: "recording", set: { from: path, start: 0, length: 1e7 } }, { id: "part", kind: "recording", set: { from: path, start: from, length: Math.max(.002, till - from) } }]); if (!n || mine !== latest || now !== turn || !n.part || n.part.state !== "done") return; const p = await reader.panels("part"); if (mine !== latest || now !== turn || shut) return; const d = lanesOf(p.panels, from); scope.detail(from, d.trains && !d.lanes.length ? Math.max(d.trains.till, b) : till, d); };

    // -- the questions, each with its answer --
    const ledger = async () => {
      const at = path, runs = await NL.kept.runs().catch(() => []); if (at !== path || shut || !what) return;
      const fit = NL.state.tools.filter(q => q.id !== "open" && q.form && (example(q, at) || (FITS[q.id] && FITS[q.id](what)))), has = q => answersOf(runs, q, at).length || asked.has(`${at}|${q.id}`), list = [...fit.filter(has), ...fit.filter(q => !has(q))]; const open = NL.state.tools.find(q => q.id === "open"); if (open) list.push(open); rows.replaceChildren(...list.map(q => rowOf(q, at)));
    };
    const rowOf = (tool, at) => {
      const key = `${at}|${tool.id}`, command = commandFor(tool, at), said = el("div", { class: "said" }), end = el("div", { class: "end" }), row = el("article", { class: "quest", "data-tool": tool.id }); let answers = [];
      const run = async () => { const save = (tool.form.fields || []).find(f => f.name === "save"); if (!save && !example(tool, at) || tool.id === "open") { ctx.open("tools", { tool: tool.id, file: at }); return; } try { const j = await NL.run(command + (save && !save.on ? " --save" : "")); asked.set(key, j.id); paint(); } catch (e) { NL.trouble(e); } };
      const settings = () => ctx.open("tools", { tool: tool.id, command });
      const paint = async () => {
        const j = asked.has(key) ? NL.jobs.get(asked.get(key)) : null, busy = j && ["running", "waiting"].includes(j.state); if (!busy) { answers = answersOf(await NL.kept.runs().catch(() => []), tool, at); } if (shut) return; row.classList.toggle("busy", !!busy); row.classList.toggle("known", !busy && answers.length > 0);
        if (busy) { said.replaceChildren(el("p", { class: "step" }, j.step || t("Working on it")), el("div", { class: "bar", css: { "--p": `${Math.round((j.part || 0) * 100)}%` } }, el("i"))); end.replaceChildren(button(t("Stop"), () => NL.stop(j.id), { icon: "stop", kind: "quiet" })); return; }
        if (j && j.state === "failed") { const lines = (j.text || "").replace(/\x1b\[[\d;]*m/g, "").trim().split("\n").filter(s => s.trim()); said.replaceChildren(el("p", { class: "bad" }, (lines.find(s => /^Error/.test(s)) || lines.pop() || t("It did not work.")).replace(/^Error:\s*/, ""))); end.replaceChildren(button(t("Settings"), settings, { icon: "tools", kind: "quiet" })); return; }
        const r = answers[0]; if (!r) { said.replaceChildren(el("p", { class: "gist" }, tool.about.split(/(?<=\.)\s/)[0]), el("code", { class: "typed", dir: "ltr" }, command)); end.replaceChildren(button(tool.id === "open" ? t("Look") : t("Ask"), e => { e.stopPropagation(); run(); }, { icon: tool.id === "open" ? "go" : "play" })); return; }
        const learn = NL.canTake("learn", { kind: "tool", id: tool.id }), face = el("button", { type: "button", class: "small", title: t("Open the answer"), onclick: () => ctx.open("run", { id: r.id }) }, el("img", { src: `/run/${r.id}/thumb.svg`, alt: "", loading: "lazy", width: 240, height: 120 })); NL.carry(face, () => resultOf(r));
        said.replaceChildren(el("p", {}, (r.summary || r.title).replace(/\buV\b/g, "µV")), el("div", { class: "after" }, el("small", {}, NL.kept.ago(r.when)), button(t("Open"), () => ctx.open("run", { id: r.id }), { kind: "link" }), button(t("Ask again"), run, { kind: "link" }), learn ? button(t("What is behind it"), () => NL.hand({ kind: "tool", id: tool.id, title: tool.name }, "learn"), { kind: "link" }) : null, answers.length > 1 ? button(t("{0} earlier", answers.length - 1), () => ctx.open("results", { find: nameOf(at) }), { kind: "link" }) : null)); end.replaceChildren(face);
      };
      row.append(el("button", { type: "button", class: "question", onclick: () => answers.length ? ctx.open("run", { id: answers[0].id }) : run() }, el("b", {}, tool.question), el("small", {}, tool.name)), said, button("", settings, { icon: "tools", title: t("With other settings"), kind: "quiet set" }), end); row.paint = paint; paint(); return row;
    };
    const repaint = () => rows.querySelectorAll(".quest").forEach(r => r.paint && r.paint()), offs = [NL.on("job", j => { for (const [key, id] of asked) if (id === j.id && key.startsWith(path + "|")) { const r = rows.querySelector(`[data-tool="${key.slice(path.length + 1)}"]`); if (r) r.paint(); } }), NL.on("runs", repaint), NL.on("files", () => { NL.kept.files().then(f => arrivals(f.recordings || [])).catch(() => {}); if (!path) blank(); }), NL.on("you", () => { if (!path) blank(); })];
    NL.kept.files().then(f => { if (!seen) seen = new Set((f.recordings || []).map(r => r.path)); }, () => {}); page.addEventListener("drop", () => { awaited = Date.now(); }, true);
    // Without the shelf, the page itself has a way to the other recordings.
    const bare = () => { const s = host.closest("#desk") && document.querySelector('.room[data-space="work"] .shelf'); page.classList.toggle("bare", !s || s.hidden); }, watch = new ResizeObserver(() => requestAnimationFrame(bare)); watch.observe(host); bare(); load(params.file).catch(NL.trouble);
    return { params: () => path ? { file: path } : {}, take: p => { if (p.file && p.file !== path) load(p.file).catch(NL.trouble); }, show: () => requestAnimationFrame(bare), command: () => path ? `lab open ${quoted(path)}` : "", close: () => { shut = true; offs.forEach(f => f()); watch.disconnect(); scope.close(); if (reader) reader.close(); } };
  };

  // -- what this space does with things from elsewhere ----------------------------------------------------------------------------
  const TOOL = Object.entries(NL.BEHIND).reduce((all, [tool, project]) => ({ [project]: tool, ...all }), {});
  S.takes = {
    recording: { say: "Put it on the desk", go: x => put(x.path) },
    result: { say: "Look at the answer", go: x => NL.open("run", { id: x.id }, { space: "work" }) },
    model: { say: "Study it with the tools", go: x => NL.open("tools", { tool: "phase", command: `lab phase ${x.id}` }) },
    program: { say: "Study it with the tools", when: x => /\.neuro$/.test(x.path || ""), go: x => NL.open("tools", { tool: "neuron", command: `lab sim ${quoted(x.path)}` }) },
    project: { say: "Use the tool for it", when: x => !!TOOL[x.id], go: x => NL.open("tools", { tool: TOOL[x.id] }) },
  };
})(globalThis.NL || (globalThis.NL = {}));
