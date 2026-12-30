// The Learn space: a path of eleven projects, drawn as a chain of neurons. What you finished is charged, light runs to
// the next cell, and the ones after it stand open. Made for a thumb as much as for a mouse.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, S = NL.SPACES.learn, TAU = 2 * Math.PI, { atan2, max, min, round, sign, exp, ceil } = Math;
  // What stands beside a cell. A project may bring its own as SHORT.
  const SHORT = { leaky: "One neuron", answers: "Its answers", gates: "Inside a spike", plane: "Its map", synapse: "Synapses", rhythm: "A rhythm", digits: "Handwriting", sorting: "Who is talking", decode: "Move a cursor", nerve: "Wake a nerve", brain: "A whole brain" };
  const memory = () => ({ at: {}, ended: {}, words: {}, ...(NL.desk.learn || {}) });
  // How far a project is, from 0 to 1. The cell of a project is as full as the project.
  const share = L => { const m = memory(); if (m.ended[L.id]) return 1; return NL.lessonShare ? NL.lessonShare(L) : min(.95, (m.at[L.id] || 0) / L.steps.length); };

  // -- where the cells stand ------------------------------------------------------------------------------------------
  // Points along a smooth line through PTS, seen from its start: at(way) in px, and how long it is.
  const line = pts => { const p = NL.nerve.even(NL.nerve.through(pts), 3); return { long: (p.length - 1) * 3, at: d => p[min(p.length - 1, max(0, round(d / 3)))] }; };
  // Wide: what is behind you lies under the words, the next cell is large, and the way ahead climbs into the distance.
  const wide = (W, H, n, all) => {
    const big = min(46, max(30, H * .054)), at = (x, y) => [W * x, H * y], goal = at(.565, .47), back = line([goal, at(.475, .73), at(.36, .86), at(.22, .89), at(.09, .86), at(-.04, .9)]), on = line([goal, at(.665, .72), at(.78, .83), at(.905, .74), at(.905, .55), at(.79, .43), at(.75, .27), at(.85, .15), at(.955, .13)]);
    const first = big * 5.4, gap = min(W * .1, (back.long - first - W * .1) / max(1, n - 1)), after = all - n - 1, ahead = min(W * .13, (on.long - first) / max(1, after - 1));
    const stops = Array.from({ length: all }, (_, i) => { if (i === n) return { S: goal, R: big, pale: 0 }; if (i < n) return { S: back.at(first + (n - 1 - i) * gap), R: 17, pale: .12 }; const k = i - n - 1, s = k / 9; return { S: on.at(first + k * ahead), R: 19 - 8 * s, pale: .1 + .42 * s }; });
    return { stops, tall: H, from: back.at(back.long) };
  };
  // Down: the path runs down the page from side to side, and you walk it with your thumb.
  const down = (W, H, n, all, foot) => {
    const big = min(40, max(30, W * .085)), step = min(150, max(126, H * .19)), stops = []; let y = n ? 84 : 150;
    for (let i = 0; i < all; i++) { const x = W * (i % 2 ? .7 : .3); if (i) y += i === n || i === n + 1 ? step * 1.3 : step; const s = max(0, i - n) / 10; stops.push({ S: [x, y], R: i === n ? big : i < n ? 17 : 18 - 4 * s, pale: i === n ? 0 : i < n ? .12 : .12 + .3 * s }); }
    return { stops, tall: max(H, y + 136 + foot), from: [W * .62, -30] };
  };

  // -- the start ----------------------------------------------------------------------------------------------------------
  S.start = (host, params, ctx) => {
    const all = NL.lessons, N = NL.nerve, still = el("canvas", { "aria-hidden": "true" }), run = el("canvas", { "aria-hidden": "true" }), stops = el("ol"), land = el("div", { class: "land" }, still, run, stops), walk = el("div", { class: "walk" }, land), say = el("section", { class: "say", "aria-live": "polite" }), quiet = el("div", { class: "quiet" }), root = el("div", { class: "path" }, walk, say); host.append(root);
    let n = 0, sel = 0, was = "", size = "", made = null, C = null, glad = 0, clock = 0, fire = 0;
    const begin = L => { const go = () => ctx.open("learn", { lesson: L.id, ...(memory().ended[L.id] ? { step: 0 } : {}) }); if (NL.calm.matches || !made || all[n] !== L) return go(); fire = 1; setTimeout(go, 260); };

    // -- the words: one project at a time --
    const tell = i => {
      sel = i; const L = all[i], m = memory(), done = m.ended[L.id], at = m.at[L.id] || 0, words = L.words.filter(k => NL.WORDS[k]).map(k => NL.WORDS[k][0]), level = NL.level(), every = all.every(q => m.ended[q.id]);
      const help = i !== n || at ? "" : level === "new" ? t("You need to know nothing yet. Every word is explained when you meet it.") : level === "some" ? t("Do you know this already? Start at any cell you like.") : "";
      say.replaceChildren(...[
        el("p", { class: "spot" }, t("Project {0} of {1}", L.number, all.length), done ? el("b", {}, t("done")) : at ? el("b", {}, t("step {0} of {1}", at + 1, L.steps.length)) : null, i !== n ? el("button", { type: "button", onclick: () => { tell(n); show(n); } }, t("Back to {0}", all[n].number)) : null),
        el("h1", {}, every && i === n ? t("You walked the whole path.") : t(L.title)), el("p", { class: "make" }, t(L.make)),
        el("dl", {}, el("dt", {}, t("The maths")), el("dd", {}, t(L.maths)), el("dt", {}, t("New words")), el("dd", {}, words.slice(0, 2).join(", "), words.length > 2 ? " " + t("and {0} more", words.length - 2) : "")),
        el("div", { class: "go" }, NL.button(done ? t("Do it again") : at ? t("Go on") : t("Start"), () => begin(L), { kind: "main big" })),
        help ? el("p", { class: "help" }, help) : null, root.dataset.way === "wide" ? quiet : null].filter(Boolean));
      [...stops.children].forEach((li, k) => li.firstChild.classList.toggle("on", k === i)); if (root.dataset.way === "down") land.append(quiet);
    };
    const show = (i, smooth = true) => { if (!made || root.dataset.way !== "down") return; const free = walk.clientHeight - say.offsetHeight; walk.scrollTo({ top: made.stops[i].S[1] - free * .5, behavior: smooth && !NL.calm.matches ? "smooth" : "instant" }); };
    const rest = () => { const m = memory(), met = Object.keys(m.words).filter(k => NL.WORDS[k]), due = NL.practiceDue ? NL.practiceDue() : 0; quiet.replaceChildren(...[due ? el("button", { type: "button", onclick: () => ctx.open("learn", { practice: 1 }) }, due === 1 ? t("1 question waits today") : t("{0} questions wait today", due)) : null, met.length ? el("button", { type: "button", onclick: () => ctx.open("learn", { word: met[met.length - 1] }) }, met.length === 1 ? t("1 word met") : t("{0} words met", met.length)) : null].filter(Boolean)); };

    // -- the cells, as buttons: they are the path for the keyboard, for a reader and for a thumb --
    const build = () => { const m = memory(); stops.replaceChildren(...all.map((L, i) => { let touch = false; return el("li", {}, el("button", { type: "button", class: "stop", "aria-label": `${t("Project {0}", L.number)}. ${t(L.title)}${m.ended[L.id] ? `. ${t("Done")}` : i === n ? `. ${t("Next")}` : ""}`, onpointerdown: e => { touch = e.pointerType !== "mouse"; }, onpointerenter: e => { if (e.pointerType === "mouse" && i !== sel) tell(i); }, onfocus: e => { if (i !== sel && e.target.matches(":focus-visible")) { tell(i); show(i); } }, onclick: () => { if (touch) { touch = false; tell(i); show(i); } else begin(L); } }, el("span", {}, el("small", {}, L.number), t(L.short || SHORT[L.id] || L.title)))); })); };

    // -- the picture: painted once --
    const draw = () => {
      const W = root.clientWidth, H = root.clientHeight; if (!W || !H || !N) return; const way = W >= 860 && H >= 480 ? "wide" : "down", turned = root.dataset.way !== way; root.dataset.way = way; if (turned) tell(sel);
      const foot = say.offsetHeight, P = way === "wide" ? wide(W, H, n, all.length) : down(W, H, n, all.length, foot), ratio = min(2, devicePixelRatio || 1), m = memory(); C = N.palette(NL.isDark()); land.style.height = `${P.tall}px`;
      const top = say.offsetTop - foot / 2, box = way === "wide" ? [say.offsetLeft - 30, top - 20, say.offsetLeft + say.offsetWidth + 26, top + foot + 16] : [0, 0, 0, 0], free = (x, y, b) => !(x > b[0] && x < b[2] && y > b[1] && y < b[3]);
      const dir = i => { const a = P.stops[i].S, b = i + 1 < all.length ? P.stops[i + 1].S : [2 * a[0] - P.stops[i - 1].S[0], 2 * a[1] - P.stops[i - 1].S[1]]; return atan2(b[1] - a[1], b[0] - a[0]); };
      // A name stands where no axon passes: at the side that is farthest from the way in and the way out. No branch grows into it.
      const turn = (a, b) => Math.abs(((a - b) % TAU + TAU * 1.5) % TAU - Math.PI), SIDES = { low: Math.PI / 2, end: 0, start: Math.PI, high: -Math.PI / 2 }, names = P.stops.map((q, i) => {
        const [x, y] = q.S, w = stops.children[i].firstChild.firstChild.offsetWidth + 10, r = q.R, into = i ? dir(i - 1) + Math.PI : atan2(P.from[1] - y, P.from[0] - x), out = dir(i), fits = { low: 1, high: 1, end: x + r + 22 + w < W - 8, start: x - r - 22 - w > 8 };
        const side = way === "down" ? x < W / 2 ? "end" : "start" : Object.keys(SIDES).filter(k => fits[k] && (i !== n || k === "end" || k === "start")).sort((a, b) => min(turn(SIDES[b], into), turn(SIDES[b], out)) - min(turn(SIDES[a], into), turn(SIDES[a], out)))[0];
        return { side, box: side === "end" ? [x + r + 12, y - 13, x + r + 18 + w, y + 13] : side === "start" ? [x - r - 18 - w, y - 13, x - r - 12, y + 13] : side === "low" ? [x - w / 2, y + r + 5, x + w / 2, y + r + 31] : [x - w / 2, y - r - 31, x + w / 2, y - r - 5] };
      }), room = (x, y) => free(x, y, box) && names.every(q => free(x, y, q.box));
      // The branches of a cell leave a gap where its name stands. The thin ones of a small cell stay wide enough to be seen.
      const grow = (q, i) => { const lots = NL.lots(31 + i * 7), next = i === n, side = names[i].side, gap = side === "low" || side === "high" ? 1.05 : .42, many = next ? 7 : 6, T = N.cell({ S: q.S, R: q.R, seed: 58 + i * 7, room, free: Array.from({ length: many }, (_, k) => [SIDES[side] + gap + (k + .5 + .5 * (lots() - .5)) * (TAU - 2 * gap) / many, next ? 105 + 75 * lots() : 3.3 * 27 * (.75 + .4 * lots()), next ? 6.6 : 8.6, next ? 3 : 2]) }); if (!next) { for (const b of T.parts) for (const d of b) d[2] = max(d[2], .95); T.spines = T.spines.filter((_, k) => k % 2); } return T; };
      const cells = P.stops.map((q, i) => ({ ...q, T: grow(q, i) }));
      // Every axon leans to the outside of the bend it is in, so that the whole path is one line.
      const cross = (a, b, c) => (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]), way2 = [P.from, ...P.stops.map(q => q.S)], links = cells.map((b, i) => { const a = i ? cells[i - 1].T : { S: P.from, R: 4, u: .7 }, p = way2[i], q = way2[i + 1], bend = (i ? cross(way2[i - 1], p, q) : 0) + (way2[i + 2] ? cross(p, q, way2[i + 2]) : 0), u = max(.62, min(a.u, b.T.u)) * (i === n ? 1.15 : 1); if (way === "down" && i) { const [x, y] = p, dx = q[0] - x, end = q[1] - b.R - 34 * u, dy = end - y; return { u, A: N.axon([[x, y + a.R * .4], [x + dx * .08, y + dy * .42], [x + dx * .5, y + dy * .66], [x + dx * .9, y + dy * .8], [q[0], end]], u, { S: q, R: b.R, from: -Math.PI / 2, wide: 1.3 }, NL.lots(5 + i), i === n ? 5 : 3) }; }
        return { u, A: N.join(a, b.T, { u, bow: i ? -.13 * sign(bend) : .05, seed: 5 + i, ends: i === n ? 5 : 3 }) }; });
      const pale = k => ({ ...C, near: N.mix(C.near, C.bg, k), far: N.mix(C.far, C.bg, k), lit: C.dark ? N.mix(C.lit, C.bg, k) : C.lit });
      still.width = ceil(W * ratio); still.height = ceil(P.tall * ratio); still.style.width = `${W}px`; still.style.height = `${P.tall}px`; const g = still.getContext("2d"); g.scale(ratio, ratio); g.lineCap = g.lineJoin = "round";
      // Far away, out of focus, other cells.
      const [far, f] = N.sheet(W, P.tall, .4), lots = NL.lots(12), many = way === "wide" ? 4 : ceil(P.tall / 330); for (let i = 0; i < many; i++) { const s = [W * (way === "wide" ? .42 + .56 * (i + .5) / many : lots()), P.tall * (way === "wide" ? (i % 2 ? .82 : .16) : (i + lots()) / many)]; N.body(f, N.small({ S: s, R: 22 + 14 * lots(), seed: 300 + i, reach: 6 }), N.css(C.ink, .8)); } g.globalAlpha = C.dark ? .2 : .13; g.drawImage(N.blurred(far, 3), 0, 0, W, P.tall); g.globalAlpha = 1;
      // The way you came is charged: a thin line of light in its axons.
      links.forEach((l, i) => { N.paintAxon(g, l.A, l.u, pale(max(cells[i].pale, i ? cells[i - 1].pale : 0)), i > 0); if (i <= n && i > 0 && m.ended[all[i - 1].id]) { g.strokeStyle = N.css(C.a, i === n ? .5 : .75); g.lineWidth = 1.5; g.beginPath(); l.A.p.forEach((q, k) => g[k ? "lineTo" : "moveTo"](q[0], q[1])); g.stroke(); } });
      cells.forEach((q, i) => { const full = m.ended[all[i].id] ? 1 : i === n ? 0 : share(all[i]); if (full) N.glow(g, C.glow, ...q.S, q.R * 3.6, (C.dark ? .55 : .4) * full); g.globalAlpha = 1; N.paintCell(g, q.T, pale(q.pale)); if (full) { const o = N.charged(q.T, C, 2); g.globalAlpha = .55 + .45 * full; g.drawImage(o, q.S[0] - o.half, q.S[1] - o.half, 2 * o.half, 2 * o.half); g.globalAlpha = 1; } });
      // The part that moves: only the last axon and the cell it ends on.
      const { A, u } = links[n], next = cells[n], r = next.R * 4.2, xs = [...A.p.map(q => q[0]), next.S[0] - r, next.S[0] + r], ys = [...A.p.map(q => q[1]), next.S[1] - r, next.S[1] + r], x0 = max(0, min(...xs) - 60), y0 = max(0, min(...ys) - 60), x1 = min(W, max(...xs) + 60), y1 = min(P.tall, max(...ys) + 60);
      run.width = ceil((x1 - x0) * ratio); run.height = ceil((y1 - y0) * ratio); Object.assign(run.style, { left: `${x0}px`, top: `${y0}px`, width: `${x1 - x0}px`, height: `${y1 - y0}px` }); const h = run.getContext("2d"); h.lineCap = h.lineJoin = "round";
      made = { stops: P.stops, A, u, next, full: N.charged(next.T, { ...C, hot: N.mix(C.a, [255, 255, 255], C.dark ? .3 : .1) }, 2), h, x0, y0, ratio };
      cells.forEach((q, i) => { const b = stops.children[i].firstChild; b.className = `stop ${names[i].side}${i === n ? " next" : ""}${i === sel ? " on" : ""}`; Object.assign(b.style, { left: `${q.S[0]}px`, top: `${q.S[1]}px` }); b.style.setProperty("--r", `${q.R}px`); });
      if (way === "down") quiet.style.top = `${P.tall - foot - 62}px`; light(0); if (turned || size === "") requestAnimationFrame(() => show(sel, false)); size = `${W}x${H}`;
    };

    // -- the light: a spike sets out, arrives, and the cell takes the charge and loses it again --
    const light = gone => {
      if (!made) return; const { A, u, next, full, h, x0, y0, ratio } = made, base = .1 + .5 * share(all[n]), TIME = max(1500, A.all * 7), LEAK = 1500; clock += gone; if (clock > TIME + 2300) clock = 0; const since = clock - TIME; if (since >= 0 && since < gone + 1 && gone) glad = 1; glad *= exp(-gone / LEAK); fire *= exp(-gone / 900);
      const v = NL.calm.matches ? base : min(1, max(fire, base + (1 - base) * .7 * glad)), [x, y] = next.S; h.setTransform(1, 0, 0, 1, 0, 0); h.globalAlpha = 1; h.clearRect(0, 0, run.width, run.height); h.setTransform(ratio, 0, 0, ratio, -x0 * ratio, -y0 * ratio);
      N.glow(h, C.glow, x, y, next.R * (3 + 1.1 * v), (C.dark ? .95 : .6) * v); h.globalAlpha = v; h.drawImage(full, x - full.half, y - full.half, 2 * full.half, 2 * full.half); if (C.dark) N.glow(h, C.core, x, y, next.R * 1.5, .75 * v * v); if (!NL.calm.matches) { if (since < 0) N.spike(h, A, A.all * clock / TIME, { u, C, power: min(1, clock / 300) }); else if (since < 400) N.spike(h, A, A.all, { u, C, since }); } h.globalAlpha = 1;
    };
    const loop = NL.loop(light), start = () => { if (NL.calm.matches) { loop.stop(); light(0); } else loop.start(); };
    const fresh = () => { const now = JSON.stringify([memory(), NL.level(), NL.practiceDue ? NL.practiceDue() : 0]); if (now === was) return; was = now; const next = NL.nextLesson(); n = max(0, all.findIndex(L => L.id === (next || {}).id)); if (memory().ended[all[n].id]) n = all.length - 1; build(); rest(); tell(n); size = ""; draw(); };
    const watch = new ResizeObserver(NL.later(() => draw(), 60)), offs = [NL.onTheme(() => draw()), NL.on("you", fresh)]; fresh(); watch.observe(root); start(); NL.calm.addEventListener("change", start);
    return { show: on => { loop.show(on); if (on) { fire = 0; fresh(); } }, close: () => { loop.stop(); watch.disconnect(); offs.forEach(f => f()); NL.calm.removeEventListener("change", start); } };
  };

  // -- things from elsewhere ----------------------------------------------------------------------------------------------
  // The project behind the tool that a command belongs to.
  const behind = command => { const w = (command || "").split(/\s+/).slice(1).join(" "), T = (NL.state.tools || []).filter(q => NL.BEHIND[q.id] && w.startsWith(q.form.path.join(" "))).sort((a, b) => b.form.path.length - a.form.path.length)[0]; return T && NL.BEHIND[T.id]; };
  S.takes = {
    model: { say: "Play with it", go: x => NL.open("models", { model: x.id }, { space: "learn" }) },
    tool: { say: "Build what is behind it", when: x => !!NL.BEHIND[x.id], go: x => NL.open("learn", { lesson: NL.BEHIND[x.id] }) },
    result: { say: "Build what is behind it", when: x => !!behind(x.command), go: x => NL.open("learn", { lesson: behind(x.command) }) },
    project: { say: "Start this project", go: x => NL.open("learn", { lesson: x.id }) },
  };
})(globalThis.NL || (globalThis.NL = {}));
