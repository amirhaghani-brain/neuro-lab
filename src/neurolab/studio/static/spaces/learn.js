// The Learn space: a path of eleven projects, drawn as a chain of neurons. What you finished is charged, light runs to
// the next cell, and the ones after it stand open. Made for a thumb as much as for a mouse.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, S = NL.SPACES.learn, TAU = 2 * Math.PI, { abs, atan2, max, min, round, sign, exp, ceil } = Math;
  // What stands beside a cell. A project may bring its own as SHORT.
  const SHORT = { leaky: "One neuron", answers: "Its answers", gates: "Inside a spike", plane: "Its map", synapse: "Synapses", rhythm: "A rhythm", digits: "Handwriting", sorting: "Who is talking", decode: "Move a cursor", nerve: "Wake a nerve", brain: "A whole brain" };
  const memory = () => ({ at: {}, ended: {}, words: {}, ...(NL.desk.learn || {}) });
  // How far a project is, from 0 to 1: what you solved yourself. The cell of a project is as full as the project.
  const share = L => NL.lessonShare(L), whole = L => share(L) >= 1, opening = L => memory().ended[L.id] ? { step: NL.learning.openOf(L)[0] ?? 0 } : {};

  // -- where the cells stand ------------------------------------------------------------------------------------------
  // Points along a smooth line through PTS, seen from its start: at(way) in px, and how long it is.
  const line = pts => { const p = NL.nerve.even(NL.nerve.through(pts), 3); return { long: (p.length - 1) * 3, at: d => p[min(p.length - 1, max(0, round(d / 3)))] }; };
  // Wide: what is behind you lies under the words, the next cell is large, and the way ahead climbs into the distance.
  const wide = (W, H, n, all, over) => {
    const at = (x, y) => [W * x, H * y];
    // At the end there is no next cell. All of them stand on one line that rises, and the last is the largest.
    if (over) { const way = line([at(-.04, .9), at(.09, .87), at(.24, .9), at(.4, .87), at(.52, .74), at(.6, .53), at(.7, .4), at(.82, .43), at(.89, .32), at(.9, .16)]), gap = (way.long - W * .1) / (all - 1); return { stops: Array.from({ length: all }, (_, i) => ({ S: way.at(W * .1 + i * gap), R: 17 + 12 * (i / (all - 1)) ** 2, pale: 0 })), tall: H, from: way.at(0) }; }
    const big = min(35, max(25, H * .042)), goal = at(.565, .46), back = line([goal, at(.475, .73), at(.36, .86), at(.22, .89), at(.09, .86), at(-.04, .9)]), on = line([goal, at(.665, .73), at(.78, .84), at(.905, .74), at(.905, .55), at(.79, .43), at(.75, .27), at(.85, .15), at(.955, .13)]);
    const first = max(big * 6.6, H * .3), gap = min(W * .1, (back.long - first - W * .1) / max(1, n - 1)), after = all - n - 1, ahead = min(W * .13, (on.long - first) / max(1, after - 1));
    const stops = Array.from({ length: all }, (_, i) => { if (i === n) return { S: goal, R: big, pale: 0 }; if (i < n) return { S: back.at(first + (n - 1 - i) * gap), R: 17, pale: .1 }; const k = i - n - 1, s = k / 9; return { S: on.at(first + k * ahead), R: 18 - 7 * s, pale: .24 + .36 * s }; });
    return { stops, tall: H, from: back.at(back.long) };
  };
  // Down: the path runs down the page from side to side, and you walk it with your thumb.
  const down = (W, H, n, all, foot, over) => {
    const big = min(32, max(26, W * .07)), step = min(150, max(126, H * .19)), stops = []; let y = n && !over ? 84 : 110;
    for (let i = 0; i < all; i++) { const x = W * (i % 2 ? .7 : .3), next = i === n && !over; if (i) y += next || i === n + 1 ? step * 1.24 : step; const s = max(0, i - n) / 10; stops.push({ S: [x, y], R: next ? big : i <= n ? 17 : 17 - 4 * s, pale: next ? 0 : i <= n ? .1 : .24 + .24 * s }); }
    return { stops, tall: max(H, y + 136 + foot), from: [W * .62, -30] };
  };

  // -- the start ----------------------------------------------------------------------------------------------------------
  S.start = (host, params, ctx) => {
    const all = NL.lessons, N = NL.nerve, still = el("canvas", { "aria-hidden": "true" }), run = el("canvas", { "aria-hidden": "true" }), stops = el("ol"), land = el("div", { class: "land" }, still, run, stops), walk = el("div", { class: "walk" }, land), say = el("section", { class: "say", "aria-live": "polite" }), quiet = el("div", { class: "quiet" }), root = el("div", { class: "path" }, walk, say); host.append(root);
    let n = 0, sel = 0, over = false, was = "", size = "", made = null, C = null, glad = 0, clock = 0, fire = 0;
    const begin = L => { const go = () => ctx.open("learn", { lesson: L.id, ...opening(L) }); if (NL.calm.matches || !made || all[n] !== L) return go(); fire = 1; setTimeout(go, 260); };

    // -- the words: one project at a time --
    const tell = i => {
      sel = i; const L = all[i], m = memory(), done = m.ended[L.id], left = done && !whole(L) ? NL.learning.openOf(L).length : 0, at = m.at[L.id] || 0, words = L.words.filter(k => NL.WORDS[k]).map(k => NL.WORDS[k][0]), level = NL.level(), end = over && i === n;
      const help = i !== n || at ? "" : level === "new" ? t("You need to know nothing yet. Every word is explained when you meet it.") : level === "some" ? t("Do you know this already? Start at any cell you like.") : "";
      say.replaceChildren(...(end ? [
        el("p", { class: "spot" }, t("{0} of {0} projects", all.length), el("b", {}, t("done"))), el("h1", {}, t("You walked the whole path.")), el("p", { class: "make" }, t("From one equation to a brain that follows your program. Now make something that is yours.")),
        el("div", { class: "go" }, NL.button(t("Build your own"), () => ctx.open("station", { example: NL.firstProgram() }), { kind: "main big" }), NL.button(NL.practiceDue ? t("Practise again") : t("Walk it again"), () => NL.practiceDue ? ctx.open("learn", { practice: 1 }) : begin(all[0]), { kind: "big" })), root.dataset.way === "wide" ? quiet : null] : [
        el("p", { class: "spot" }, t("Project {0} of {1}", L.number, all.length), left ? el("b", {}, left === 1 ? t("1 task is still open") : t("{0} tasks are still open", left)) : done ? el("b", {}, t("done")) : at ? el("b", {}, t("step {0} of {1}", at + 1, L.steps.length)) : null, i !== n ? el("button", { type: "button", onclick: () => { tell(n); show(n); } }, over ? t("Back") : t("Back to {0}", all[n].number)) : null),
        el("h1", {}, t(L.title)), el("p", { class: "make" }, t(L.make)),
        el("dl", {}, el("dt", {}, t("The maths")), el("dd", {}, t(L.maths)), el("dt", {}, t("New words")), el("dd", {}, words.slice(0, 2).join(", "), words.length > 2 ? " " + t("and {0} more", words.length - 2) : "")),
        el("div", { class: "go" }, NL.button(left ? t("Go on") : done ? t("Do it again") : at ? t("Go on") : t("Start"), () => begin(L), { kind: "main big" })),
        help ? el("p", { class: "help" }, help) : null, root.dataset.way === "wide" ? quiet : null]).filter(Boolean));
      [...stops.children].forEach((li, k) => li.firstChild.classList.toggle("on", k === i && !end)); if (root.dataset.way !== "wide") land.append(quiet);
    };
    const show = (i, smooth = true) => { if (!made || root.dataset.way === "wide") return; const free = walk.clientHeight - (root.dataset.way === "down" ? say.offsetHeight : 0); walk.scrollTo({ top: made.stops[i].S[1] - free * .5, behavior: smooth && !NL.calm.matches ? "smooth" : "instant" }); };
    const rest = () => { const m = memory(), met = Object.keys(m.words).filter(k => NL.WORDS[k]), due = NL.practiceDue ? NL.practiceDue() : 0; quiet.replaceChildren(...[due ? el("button", { type: "button", onclick: () => ctx.open("learn", { practice: 1 }) }, due === 1 ? t("1 question waits today") : t("{0} questions wait today", due)) : null, met.length ? el("button", { type: "button", onclick: () => ctx.open("learn", { word: met[met.length - 1] }) }, met.length === 1 ? t("1 word met") : t("{0} words met", met.length)) : null].filter(Boolean)); };

    // -- the cells, as buttons: they are the path for the keyboard, for a reader and for a thumb --
    const build = () => { const m = memory(); stops.replaceChildren(...all.map((L, i) => { let touch = false; return el("li", {}, el("button", { type: "button", class: "stop", "aria-label": `${t("Project {0}", L.number)}. ${t(L.title)}${whole(L) ? `. ${t("Done")}` : i === n ? `. ${t("Next")}` : ""}`, onpointerdown: e => { touch = e.pointerType !== "mouse"; }, onpointerenter: e => { if (e.pointerType === "mouse" && i !== sel) tell(i); }, onfocus: e => { if (i !== sel && e.target.matches(":focus-visible")) { tell(i); show(i); } }, onclick: () => { if (touch) { touch = false; tell(i); show(i); } else begin(L); } }, el("span", {}, el("small", {}, L.number), t(L.short || SHORT[L.id] || L.title)))); })); };

    // -- the picture: painted once --
    const TURN = { low: Math.PI / 2, end: 0, start: Math.PI, high: -Math.PI / 2 }, apart = (a, b) => abs(((a - b) % TAU + TAU * 1.5) % TAU - Math.PI), hit = (a, b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1], inside = (x, y, b) => x > b[0] && x < b[2] && y > b[1] && y < b[3];
    const draw = () => {
      if (!root.clientWidth || !root.clientHeight || !N) return; const old = root.dataset.way, set = w => { if (root.dataset.way !== w) { root.dataset.way = w; tell(sel); } };
      // Wide with room for the words, on its side (a phone that is turned), or down the page.
      const broad = root.clientWidth, high = root.clientHeight; if (broad >= 820 && high >= 440) { set("wide"); if (say.offsetHeight > high * .8) set("side"); } else set(broad > high * 1.3 ? "side" : "down");
      const way = root.dataset.way, turned = old !== way, W = walk.clientWidth, H = walk.clientHeight, foot = way === "down" ? say.offsetHeight : 0, P = way === "wide" ? wide(W, H, n, all.length, over) : down(W, H, n, all.length, foot, over), ratio = min(2, devicePixelRatio || 1), m = memory(); C = N.palette(NL.isDark()); land.style.height = `${P.tall}px`;
      // Where people read from right to left, the path runs that way too.
      if (getComputedStyle(root).direction === "rtl") { for (const q of P.stops) q.S = [W - q.S[0], q.S[1]]; P.from = [W - P.from[0], P.from[1]]; }
      const top = say.offsetTop - say.offsetHeight / 2, text = way === "wide" ? [say.offsetLeft - 24, top - 20, say.offsetLeft + say.offsetWidth + 24, top + say.offsetHeight + 16] : [0, 0, 0, 0], big = over ? -1 : n;
      // Every axon leans to the outside of the bend it is in, so that the whole path is one line.
      const cross = (a, b, c) => (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]), stands = [P.from, ...P.stops.map(q => q.S)], links = P.stops.map((b, i) => {
        const a = i ? { ...P.stops[i - 1], u: P.stops[i - 1].R / 27 } : { S: P.from, R: 4, u: .7 }, to = { ...b, u: b.R / 27 }, p = stands[i], q = stands[i + 1], bend = (i ? cross(stands[i - 1], p, q) : 0) + (stands[i + 2] ? cross(p, q, stands[i + 2]) : 0), u = max(.62, min(a.u, to.u)) * (i === big ? 1.2 : 1), ends = i === big ? 5 : 3;
        if (way !== "wide" && i) { const [x, y] = p, dx = q[0] - x, end = q[1] - b.R - 34 * u, dy = end - y; return { u, A: N.axon([[x, y + a.R * .4], [x + dx * .08, y + dy * .42], [x + dx * .5, y + dy * .66], [x + dx * .9, y + dy * .8], [q[0], end]], u, { S: q, R: b.R, from: -Math.PI / 2, wide: 1.3 }, NL.lots(5 + i), ends) }; }
        return { u, A: N.join(a, to, { u, bow: i ? -.13 * sign(bend) : .05, seed: 5 + i, ends }) }; });
      // Where the axons of a cell leave and arrive, seen from its middle.
      const ways = P.stops.map((q, i) => { const see = a => atan2(a[1] - q.S[1], a[0] - q.S[0]), A = links[i].A, B = links[i + 1] && links[i + 1].A, k = B ? B.p.findIndex((_, k) => B.L[k] > q.R * 2.2) : 0; return [see(A.p[A.p.length - 1]), B ? see(B.p[max(0, k)]) : null].filter(a => a !== null); });
      // A name stands where it covers nothing: no axon, no cell, no other name, and not the words.
      const names = [], spots = links.flatMap(l => l.A.p.filter((_, k) => k % 3 === 0)), order = P.stops.map((_, i) => i).sort((a, b) => abs(a - n) - abs(b - n));
      for (const i of order) {
        const { S: [x, y], R } = P.stops[i], s = stops.children[i].firstChild.firstChild, w = s.offsetWidth, h = s.offsetHeight, box = { end: [x + R + 14, y - h / 2, x + R + 18 + w, y + h / 2], start: [x - R - 18 - w, y - h / 2, x - R - 14, y + h / 2], low: [x - w / 2, y + R + 8, x + w / 2, y + R + 12 + h], high: [x - w / 2, y - R - 12 - h, x + w / 2, y - R - 8] };
        const good = k => { const b = box[k]; return min(...ways[i].map(a => apart(a, TURN[k])), 2) - (b[0] < 8 || b[2] > W - 8 || b[1] < 4 ? 9 : 0) - 4 * names.filter(q => q && hit(q.box, b)).length - 3 * P.stops.filter((q, k) => k !== i && hit([q.S[0] - q.R - 8, q.S[1] - q.R - 8, q.S[0] + q.R + 8, q.S[1] + q.R + 8], b)).length - (hit(text, b) ? 9 : 0) - .5 * min(4, spots.filter(q => inside(...q, b)).length) - (i === big && (k === "low" || k === "high") ? .8 : 0); };
        const side = way !== "wide" ? x < W / 2 ? "end" : "start" : Object.keys(box).map(k => [k, good(k)]).sort((a, b) => b[1] - a[1])[0][0]; names[i] = { side, box: box[side], wide: side === "low" || side === "high" ? 1 : .42 };
      }
      // The branches of a cell grow where neither its name nor its axons are. Those of the next cell, which is large, also keep away from its neighbours.
      const near = big < 0 ? [] : [links[big], links[big + 1]].filter(Boolean).flatMap(l => l.A.p.filter((_, k) => k % 3 === 0)), grow = (q, i) => {
        const lots = NL.lots(31 + i * 7), next = i === big, [x, y] = q.S, open = []; for (let k = 0; k < 360; k++) { const a = k / 360 * TAU; if (apart(a, TURN[names[i].side]) > names[i].wide && ways[i].every(v => apart(a, v) > (next ? .36 : .24))) open.push(a); }
        const room = (a, b) => !inside(a, b, text) && names.every(v => !inside(a, b, v.box)) && (!next || (P.stops.every((v, k) => k === i || Math.hypot(a - v.S[0], b - v.S[1]) > v.R * 3.6) && (Math.hypot(a - x, b - y) < q.R * 2 || near.every(v => abs(a - v[0]) + abs(b - v[1]) > 20))));
        const many = max(4, round(open.length / 360 * (next ? 9 : 7))), T = N.cell({ S: q.S, R: q.R, seed: 58 + i * 7, room, free: Array.from({ length: many }, (_, k) => [open[min(open.length - 1, round((k + .5 + .4 * (lots() - .5)) * open.length / many))], next ? 96 + 52 * lots() : 89 * (.75 + .4 * lots()), next ? 7 : 8.6, 2]) });
        // An end that had no room is drawn thin as well, and thin ends stay wide enough to be seen.
        for (const p of T.parts) p.forEach((v, k) => { v[2] = max(next ? 1.1 : .95, v[2] * min(1, ((p.length - k) / 9) ** .7)); }); if (!next) T.spines = T.spines.filter((_, k) => k % 2); return T;
      };
      const cells = P.stops.map((q, i) => ({ ...q, T: grow(q, i) }));
      const pale = k => ({ ...C, near: N.mix(C.near, C.bg, k), far: N.mix(C.far, C.bg, k), lit: C.dark ? N.mix(C.lit, C.bg, k) : C.lit });
      still.width = ceil(W * ratio); still.height = ceil(P.tall * ratio); still.style.width = `${W}px`; still.style.height = `${P.tall}px`; const g = still.getContext("2d"); g.scale(ratio, ratio); g.lineCap = g.lineJoin = "round";
      // Far away, out of focus, other cells.
      const [far, f] = N.sheet(W, P.tall, .4), lots = NL.lots(12), many = way === "wide" ? 4 : ceil(P.tall / 330); for (let i = 0; i < many; i++) { const s = [W * (way === "wide" ? .42 + .56 * (i + .5) / many : lots()), P.tall * (way === "wide" ? (i % 2 ? .82 : .16) : (i + lots()) / many)]; N.body(f, N.small({ S: s, R: 22 + 14 * lots(), seed: 300 + i, reach: 6 }), N.css(C.ink, .8)); } g.globalAlpha = C.dark ? .2 : .13; g.drawImage(N.blurred(far, 3), 0, 0, W, P.tall); g.globalAlpha = 1;
      // The way you came is charged: a thin line of light in its axons.
      links.forEach((l, i) => { N.paintAxon(g, l.A, l.u, pale(max(cells[i].pale, i ? cells[i - 1].pale : 0)), i > 0); if (i <= n && i > 0 && m.ended[all[i - 1].id]) { g.strokeStyle = N.css(C.a, i === big ? .5 : .75); g.lineWidth = 1.5; g.beginPath(); l.A.p.forEach((q, k) => g[k ? "lineTo" : "moveTo"](q[0], q[1])); g.stroke(); } });
      cells.forEach((q, i) => { const full = i === big ? 0 : share(all[i]); if (full) N.glow(g, C.glow, ...q.S, q.R * 3.6, (C.dark ? .55 : .4) * full); g.globalAlpha = 1; N.paintCell(g, q.T, pale(q.pale)); if (full) { const o = N.charged(q.T, C, 2); g.globalAlpha = .55 + .45 * full; g.drawImage(o, q.S[0] - o.half, q.S[1] - o.half, 2 * o.half, 2 * o.half); g.globalAlpha = 1; } });
      // The part that moves: only the last axon and the cell it ends on.
      const { A, u } = links[n], next = cells[n], r = next.R * 4.2, xs = [...A.p.map(q => q[0]), next.S[0] - r, next.S[0] + r], ys = [...A.p.map(q => q[1]), next.S[1] - r, next.S[1] + r], x0 = max(0, min(...xs) - 60), y0 = max(0, min(...ys) - 60), x1 = min(W, max(...xs) + 60), y1 = min(P.tall, max(...ys) + 60);
      run.width = ceil((x1 - x0) * ratio); run.height = ceil((y1 - y0) * ratio); Object.assign(run.style, { left: `${x0}px`, top: `${y0}px`, width: `${x1 - x0}px`, height: `${y1 - y0}px` }); const h = run.getContext("2d"); h.lineCap = h.lineJoin = "round";
      made = { stops: P.stops, A, u, next, full: N.charged(next.T, { ...C, hot: N.mix(C.a, [255, 255, 255], C.dark ? .3 : .1) }, 2), h, x0, y0, ratio };
      cells.forEach((q, i) => { const b = stops.children[i].firstChild; b.className = `stop ${names[i].side}${i === big ? " next" : ""}${i === sel && !(over && i === n) ? " on" : ""}`; Object.assign(b.style, { left: `${q.S[0]}px`, top: `${q.S[1]}px` }); b.style.setProperty("--r", `${q.R}px`); });
      if (way !== "wide") quiet.style.top = `${P.tall - foot - 62}px`; run.hidden = over; light(0); start(); if (turned || size === "") requestAnimationFrame(() => show(over ? 0 : sel, false)); size = `${W}x${H}`;
    };

    // -- the light: a spike sets out, arrives, and the cell takes the charge and loses it again --
    const light = gone => {
      if (!made || over) return; const { A, u, next, full, h, x0, y0, ratio } = made, base = .1 + .5 * share(all[n]), TIME = max(1500, A.all * 7), LEAK = 1500; clock += gone; if (clock > TIME + 2300) clock = 0; const since = clock - TIME; if (since >= 0 && since < gone + 1 && gone) glad = 1; glad *= exp(-gone / LEAK); fire *= exp(-gone / 900);
      const v = NL.calm.matches ? base : min(1, max(fire, base + (1 - base) * .7 * glad)), [x, y] = next.S; h.setTransform(1, 0, 0, 1, 0, 0); h.globalAlpha = 1; h.clearRect(0, 0, run.width, run.height); h.setTransform(ratio, 0, 0, ratio, -x0 * ratio, -y0 * ratio);
      N.glow(h, C.glow, x, y, next.R * (3 + 1.1 * v), (C.dark ? .95 : .6) * v); h.globalAlpha = v; h.drawImage(full, x - full.half, y - full.half, 2 * full.half, 2 * full.half); if (C.dark) N.glow(h, C.core, x, y, next.R * 1.5, .75 * v * v); if (!NL.calm.matches) { if (since < 0) N.spike(h, A, A.all * clock / TIME, { u, C, power: min(1, clock / 300) }); else if (since < 400) N.spike(h, A, A.all, { u, C, since }); } h.globalAlpha = 1;
    };
    // It runs while the page is in sight and the next cell is on the screen, and never with reduced motion.
    const loop = NL.loop(light); let seen = true, close = true; const start = () => { if (over || NL.calm.matches || !made) loop.stop(); else loop.start(); loop.show(seen && close && !document.hidden); }, calm = () => { light(0); start(); };
    const fresh = () => { const now = JSON.stringify([memory(), NL.level(), NL.practiceDue ? NL.practiceDue() : 0]); if (now === was) return; was = now; const next = NL.nextLesson(); over = all.every(L => memory().ended[L.id]); n = over ? all.length - 1 : max(0, all.findIndex(L => L.id === (next || {}).id)); build(); rest(); tell(n); size = ""; draw(); };
    const watch = new ResizeObserver(NL.later(() => draw(), 60)), eye = new IntersectionObserver(e => { close = e[e.length - 1].isIntersecting; start(); }, { root: walk }), offs = [NL.onTheme(() => draw()), NL.on("you", fresh)]; fresh(); watch.observe(root); eye.observe(run); start(); NL.calm.addEventListener("change", calm); document.addEventListener("visibilitychange", start);
    return { show: on => { seen = on; start(); if (on) { fire = 0; fresh(); } }, close: () => { loop.stop(); watch.disconnect(); eye.disconnect(); offs.forEach(f => f()); NL.calm.removeEventListener("change", calm); document.removeEventListener("visibilitychange", start); }, get running() { return loop.on && seen && close && !document.hidden; } };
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
