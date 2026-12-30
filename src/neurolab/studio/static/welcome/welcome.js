// The welcome. Every question is a neuron and every answer an input to it: enough charge, and it fires, and its
// spike carries you to the next question. Drawn in 2D, so that it runs just as well without a graphics card.
"use strict";
(NL => {
  const el = NL.el, clamp = NL.clamp, TAU = 2 * Math.PI, { cos, sin, hypot, atan2, max, min, round, abs, PI } = Math, { cell, axon, palette, sheet, blurred, body, paintCell, paintAxon, charged, spike, mix, css } = NL.nerve;
  const t = (text, ...fill) => (NL.t || ((s, ...v) => s.replace(/\{(\d)\}/g, (_, i) => v[i])))(text, ...fill);
  const finger = () => matchMedia("(pointer:coarse)").matches;
  const soft = u => u * u * (3 - 2 * u), both = u => u < .5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2;

  // -- the questions --------------------------------------------------------------------------------------------
  const SPACES = [["learn", "Learn"], ["work", "Work"], ["build", "Build"]];
  const asked = languages => [
    languages.length > 1 && { key: "language", say: t("Which language do you read?"), answers: languages.map(l => [l.id, l.name, ""]) },
    { key: "level", say: t("How well do you know neuroscience?"), answers: [
      ["new", t("I am new to it"), t("Every new word is explained when you meet it, and you start at the first project.")],
      ["some", t("I know some of it"), t("Shorter explanations, and you can skip ahead.")],
      ["expert", t("I am an expert"), t("Nothing is explained unless you ask, and every setting is open.")]] },
    { key: "goal", say: t("What do you want to do first?"), answers: [
      ["learn", t("Learn"), t("Small projects, from one neuron to a whole brain.")],
      ["work", t("Work with my recordings"), t("Open a file and ask it a question.")],
      ["build", t("Build my own"), t("Write equations, connect networks, make tools.")]] },
    { key: "theme", say: t("How should it look?"), sizes: true, answers: [
      ["dark", t("Dark"), t("Easy on the eyes in the evening.")],
      ["light", t("Light"), t("Like ink on paper.")],
      ["", t("Like my computer"), t("It changes when your computer does.")]] }].filter(Boolean);

  // -- the welcome ------------------------------------------------------------------------------------------------------
  const REST = -70, LEVEL = -50, TAU_M = 105, PUSH = 27;   // mV, mV, ms of your time, mV that a full input drives the cell to above rest
  const TRAVEL = 1180, ALONE = 600, END = 1650;            // ms: from one neuron to the next, a light that goes by itself, the last picture

  NL.welcome = ({ first = true, now = {}, languages = [], look = () => {} } = {}) => new Promise(done => {
    const was = { theme: now.theme ?? "", text: now.text || 1, language: now.language || document.documentElement.lang || "en" }, got = { level: now.level || "", goal: now.goal || "", ...was }, tried = new Set(), test = c => { Object.keys(c).forEach(k => tried.add(k)); return look(c); };
    const calm = () => NL.calm.matches, others = [...document.body.children].filter(e => !e.inert && !/^(SCRIPT|STYLE)$/.test(e.tagName));
    let keyed = false, ask = [], panels = [], cells = [], W = 1, H = 1, u = 1, ratio = 1, span = 1, up = false, low = false, rtl = false, at = 0, cam = 0, busy = true, shut = false, C, arts = {};
    const live = el("canvas", { class: "lights" }), deep = el("canvas", { class: "deep" }), mid = el("canvas", { class: "mid" }), world = el("div", { class: "world" }), scene = el("div", { class: "sight", "aria-hidden": "true" }, deep, mid, world, el("div", { class: "veil" }), live), brush = live.getContext("2d");
    const said = el("p", { class: "hidden", "aria-live": "polite" }), trace = el("canvas"), value = el("output", { dir: "ltr" }), volt = el("figure", { class: "volt", "aria-hidden": "true" }, trace, el("figcaption", {}, el("span", {}), value)), stage = el("div", { class: "asks" }), marks = el("nav", { class: "marks" }), skip = el("div"), hello = el("p", { class: "hello" });
    const layer = el("div", { class: "welcome", role: "dialog", "aria-modal": "true", tabindex: -1 }, scene, el("header", {}, el("span", { class: "sign" }, NL.icon("neuron"), "NeuroLab"), skip), stage, volt, marks, hello, said);

    // -- the words: one panel for every question, and one for the end --
    const write = () => {
      const lang = languages.find(l => l.id === got.language); rtl = (lang ? lang.dir : document.documentElement.dir) === "rtl"; layer.dir = rtl ? "rtl" : "ltr"; layer.setAttribute("aria-label", t("Welcome to NeuroLab")); hello.textContent = first ? t("Welcome to NeuroLab") : t("Set up NeuroLab again");
      ask = asked(languages); volt.querySelector("span").textContent = t("voltage in the cell"); skip.replaceChildren(NL.button(first ? t("Skip") : t("Close"), () => leave(last ? got : null), { kind: "quiet" }));
      panels = ask.map((q, k) => {
        const id = `ask${k}`, rows = q.answers.map(([v, name, note], i) => { const b = el("button", { type: "button", class: "pick", "aria-pressed": String(now[q.key] != null && got[q.key] === v && (v !== "" || !first)), onclick: () => { if (!b.dragged) go(k, i); b.dragged = false; } }, el("b", {}, name), note ? el("small", {}, note) : null); hands(b, k, i); return b; });
        const sizes = q.sizes ? NL.segment({ label: t("Text size"), options: [["1", t("Normal")], ["1.15", t("Large")], ["1.3", t("Larger")]], value: String(got.text), onChange: v => { got.text = +v; test({ text: +v }); if (began && !busy) again(); } }).host : null;
        const node = el("section", { class: `query${q.answers.length > 4 ? " many" : ""}`, role: "group", tabindex: -1, "aria-labelledby": id }, el("div", { class: "inner" }, k === 0 ? el("p", { class: "greet" }, el("b", {}, first ? t("Welcome to NeuroLab") : t("Set up NeuroLab again")), " ", first ? t("{0} short questions, so that it fits you.", [t("No"), t("One"), t("Two"), t("Three"), t("Four")][ask.length]) : t("Change any answer.")) : null, el("h1", { id }, q.say), sizes, el("div", { class: "picks" }, rows), el("p", { class: "nudge" }, calm() ? t("Choose an answer.") : finger() ? t("Pull a light into the cell, or tap an answer.") : t("Pull a light into the cell, or click an answer.")))); return { node, rows };
      });
      const words = el("div", { class: "inner" }), names = SPACES.map(([id, name]) => el("b", { class: "hub", "data-id": id }, t(name))); panels.push({ node: el("section", { class: "query final", role: "group" }, words), rows: [], words, names }); stage.replaceChildren(...panels.map(p => p.node), ...names); steps();
    };
    const steps = (k0 = at) => marks.replaceChildren(el("ol", {}, ask.map((q, k) => el("li", {}, el("button", { type: "button", class: k < k0 ? "past" : k === k0 ? "here" : "", disabled: k >= k0, "aria-label": t("Question {0}", k + 1), "aria-current": k === k0 ? "step" : null, onclick: () => back(k) })))), k0 ? NL.button(t("Back"), () => back(at - 1), { kind: "quiet" }) : "");
    const show = (k, focus = true) => { panels.forEach((p, i) => { p.node.classList.toggle("on", i === k); p.node.inert = i !== k; }); layer.classList.toggle("ending", k === ask.length); steps(min(k, ask.length - 1)); if (k >= ask.length) return; said.textContent = ask[k].say; const b = panels[k].rows.find(r => r.getAttribute("aria-pressed") === "true") || panels[k].rows[0]; hot = -1; if (focus) (keyed ? b : panels[k].node).focus({ preventScroll: true }); };

    // -- where everything stands: measured from the words, so that it fits any window --
    const spot = e => { let x = 0, y = 0; for (let q = e; q && q !== layer; q = q.offsetParent) { x += q.offsetLeft - q.scrollLeft; y += q.offsetTop - q.scrollTop; } const end = rtl ? W - x : x + e.offsetWidth; return [end, y, e.offsetHeight]; };
    const plan = k => {
      const lots = NL.lots(31 + k * 17), box = panels[k], R = 27 * u;
      if (k === ask.length) { const at = up ? [[.24, .17], [.72, .275], [.28, .42]] : [[.62, .24], [.82, .5], [.6, .76]], hubs = at.map(([x, y], i) => cell({ S: [W * x, H * y], R: R * .78, u: u * .8, seed: 90 + i * 5, free: [[-2.7, 150], [-1.95, 180], [-1.2, 190], [1.2, 180], [1.95, 180], [2.75, 140]], room: (a, b) => a > (up ? 8 : W * .47) && a < span - 8 && b > (up ? 54 : -20) && b < H - 8 && !(a > W * x + R * .9 && abs(b - H * y) < 24 * u) })); box.names.forEach((n, i) => { n.style.insetInlineStart = `${hubs[i].S[0] + R * 1.35}px`; n.style.top = `${hubs[i].S[1]}px`; }); return { S: hubs[0].S, R, u, hubs, inputs: [], bits: [], reach: 1 }; }
      const anchors = box.rows.map((b, i) => { const [x, y, h] = spot(b); return up ? [x - 40 + i * min(14, 44 / (box.rows.length - 1)), y + h / 2] : [x + 22 * u, y + h / 2]; }), top = up ? spot(box.node.firstChild)[1] - 10 : H, S = up ? [W * .58, clamp(54 + (top - 54) * .5, 104, max(150, H * .205))] : [W * .705, low ? H * .42 : clamp(H * .47, 200, H - 230)], first = anchors[0] || [0, 0];
      const room = up ? (x, y) => x > 6 && x < W - 6 && y > 54 && y < top : (x, y) => x > first[0] + 16 && x < span - 10 && y > -30 && y < H - 14 && !(low ? x > W - 230 && y > H - 104 : x > W - 330 && y > H - 172) && !(x > W - 150 && y < 74);
      return cell({ S, R, u, seed: 11 + k * 13, anchors, up, room, free: up ? [[-2.75, 190], [-1.85, 170], [-1.2, 190], [-.35, 200], [2.7, 150]] : [[-2.0, 320], [-1.32, 420, 10], [-.6, 310], [.6, 300], [1.18, 330, 9], [1.95, 210, 7, 2]] });
    };
    const wire = k => {
      const a = cells[k], b = cells[k + 1], lots = NL.lots(5 + k), S = a.S, x = q => q * W, y = q => q * H;
      if (b.hubs) { const F = up ? [span + x(.1), y(.3)] : [span + x(.47), y(.53)], line = up ? [[S[0] + 8 * u, S[1]], [x(.8), S[1] + 26 * u], [span - x(.05), S[1] + 30 * u], F] : [[S[0] + 8 * u, S[1] + 2 * u], [x(.86), y(.5)], [x(1.03), y(.66)], [span + x(.2), y(.8)], [span + x(.37), y(.68)], F]; a.axon = axon(line, u, null, lots); a.axon.forks = b.hubs.map(h => { const q = [h.S[0] + span, h.S[1]], w = atan2(q[1] - F[1], q[0] - F[0]) + PI; return axon([F, [(F[0] * 1.6 + q[0]) / 2.6, F[1] + (q[1] - F[1]) * .22], [q[0] + cos(w) * 74 * u, q[1] + sin(w) * 62 * u]], u * .85, { S: q, R: h.R, from: w, wide: 1.5 }, lots, 4); }); return; }
      const G = [b.S[0] + span, b.S[1]], line = up ? [[S[0] + 8 * u, S[1]], [x(.8), S[1] + 30 * u], [span - x(.06), S[1] + 6 * u], [span + x(.16), G[1] - 6 * u], [G[0] - 74 * u, G[1] + 8 * u]] : [[S[0] + 8 * u, S[1] + 2 * u], [x(.86), y(.5)], [x(1.02), y(.7)], [span + x(.17), y(.885)], [span + x(.41), y(.875)], [span + x(.58), y(.75)], [G[0] - 66 * u, G[1] + 84 * u]]; a.axon = axon(line, u, { S: G, R: b.R, from: up ? PI : 2.25, wide: 1.25 }, lots);
    };
    // Words that do not fit get smaller, down to four fifths. On a phone they first leave some room for the cell, but no larger size than the normal one is given up for it.
    const fit = p => {
      const n = p.node, inner = n.firstChild, over = z => inner.offsetHeight > n.clientHeight + 1 - (up && z > 1.01 ? 96 : 0); n.style.removeProperty("--t"); n.style.removeProperty("--th"); n.classList.remove("tall"); inner.style.cssText = "height:auto;align-self:flex-start";
      for (let z = got.text; over(z); z -= .05) { if (z < .8) { n.classList.add("tall"); break; } n.style.setProperty("--t", z); n.style.setProperty("--th", .5 + z / 2); }
      inner.style.cssText = "";
    };
    const layout = () => {
      W = layer.clientWidth; H = layer.clientHeight; up = W <= 760 && H > W * .9; low = !up && H < 560; span = round(W * 1.06); u = clamp(min(W / 1440, H / 860), up ? .62 : .66, 1.35); if (up) u = clamp(min(W / 560, H / 1000), .56, .95); ratio = clamp(Math.sqrt(3.1e6 / (W * H)), 1, min(devicePixelRatio || 1, 2)); layer.classList.toggle("up", up); layer.classList.toggle("low", low); layer.classList.toggle("tight", up && H < 740); panels.forEach(fit); scene.classList.toggle("mirror", rtl);
      cells = panels.map((_, k) => plan(k)); cells.forEach((_, k) => { if (k < cells.length - 1) wire(k); }); live.width = round(W * ratio); live.height = round(H * ratio); arts = {}; paint(); aim(cam);
    };

    // -- the still picture: painted once for every cell and theme --
    const dark = () => got.theme === "dark" || (got.theme === "" && matchMedia("(prefers-color-scheme: dark)").matches);
    const art = (k, night) => {
      const key = `${k}/${night}`; if (arts[key]) return arts[key]; const P = palette(night), T = cells[k], [c, g] = sheet(span, H, ratio), before = cells[k - 1], list = T.hubs || [T], [halo, h] = sheet(span, H, .5);
      list.forEach(q => body(h, q, css(P.ink, .9))); g.globalAlpha = night ? .34 : .2; const soft1 = blurred(halo, 3); g.drawImage(soft1, 0, 0, span, H); g.globalAlpha = 1;
      if (before && before.axon) { g.save(); g.translate(-span, 0); paintAxon(g, before.axon, u, P, false); (before.axon.forks || []).forEach(f => paintAxon(g, f, u * .85, P, false)); g.restore(); } if (T.axon) paintAxon(g, T.axon, u, P); list.forEach(q => paintCell(g, q, P)); return arts[key] = c;
    };
    const depth = night => {
      const key = `deep/${night}`; if (arts[key]) return arts[key]; const P = palette(night), n = cells.length, far = W + span * (n - 1) * .2, near = W + span * (n - 1) * .5, lots = NL.lots(77), out = [];
      for (const [w, r, big, count, tint, times] of [[far, .34, .9, 3 + round(far / 420), night ? .16 : .13, 4], [near, .5, .5, 3 + round(near / 380), night ? .26 : .2, 2]]) { const [c, g] = sheet(w, H, r); for (let i = 0; i < count; i++) { const S = [w * (i + .2 + .6 * lots()) / count, H * (.08 + .84 * ((i * .618 + lots() * .3) % 1))], s = u * big * (.7 + .7 * lots()), turn = lots() * TAU; body(g, cell({ S, R: 27 * s, u: s, seed: 200 + i, free: Array.from({ length: 6 }, (_, q) => [turn + q * TAU / 6 + lots() * .5, 190 + 190 * lots(), 9, 2]), room: () => true }), css(P.ink, .55 + .45 * lots())); } const b = blurred(c, times); b.faint = tint; out.push(b); } return arts[key] = out;
    };
    const put = (host, c, w) => { host.width = c.width; host.height = c.height; host.style.width = `${w}px`; host.style.opacity = host.spared ? 0 : c.faint; host.getContext("2d").drawImage(c, 0, 0); };
    const paint = () => {
      const night = dark(); C = palette(night); const [a, b] = depth(night), n = cells.length; put(deep, a, W + span * (n - 1) * .2); put(mid, b, W + span * (n - 1) * .5); stand(at, at + 1); dirty = true;
    };
    const stand = (...list) => { const night = dark(), put = list.filter(k => k >= 0 && k < cells.length).map(k => { const c = art(k, night); c.style.left = `${k * span}px`; c.style.width = `${span}px`; return c; }); for (const c of [...world.children]) if (!put.includes(c)) c.remove(); for (const c of put) if (c.parentNode !== world) world.append(c); };
    // The next cell, and the other theme when it can be chosen, are painted while nobody waits for them.
    const ahead = () => { const jobs = []; if (cells[at + 1]) jobs.push(() => stand(at, at + 1)); if (ask[at] && ask[at].key === "theme") for (const k of [at, at + 1]) jobs.push(() => art(k, !dark())); if (jobs.length > 1) jobs.push(() => depth(!dark())); jobs.push(() => { if (!busy) for (const k of Object.keys(arts)) if (/^\d/.test(k) && ![at, at + 1].includes(+k.split("/")[0])) delete arts[k]; }); const next = () => { if (shut || busy || !jobs.length) return; jobs.shift()(); setTimeout(next, 60); }; setTimeout(next, 260); };
    const aim = x => { cam = x; const s = v => `translate3d(${-v}px,0,0)`; world.style.transform = s(x * span); deep.style.transform = s(x * span * .2); mid.style.transform = s(x * span * .5); };

    // -- the cell: a leaky neuron that adds up what comes in --
    let v = REST, input = null, waves = [], pulses = [], kick = 0, flash = 0, clock = 0, dirty = true, spark = null, turn = -1, next = 1500, hot = -1; const past = Array.from({ length: 26 }, (_, i) => [(i - 26) * 100, REST]);
    const place = (p, s) => { const q = clamp(s, 0, 1) * (p.length - 1), i = min(p.length - 2, q | 0), f = q - i; return [p[i][0] + (p[i + 1][0] - p[i][0]) * f, p[i][1] + (p[i + 1][1] - p[i][1]) * f]; };
    // An answer that is given while the view still travels is kept until it has arrived: nobody has to wait for a motion.
    let wish = null; const go = (k, i) => { if (busy) { wish = [k, i]; return; } wish = null; if (k !== at) return; if (calm()) { fire(k, i); return; } input = { i, s: input && input.i === i ? input.s : 0, from: input && input.i === i ? input.s : 0, alone: 0 }; };
    // Whoever has pulled a light so far that it would fire has chosen, also when the hand was faster than the cell.
    const release = k => { const { i, want, s } = input; input.held = false; if (max(want || 0, s) > .72) go(k, i); };
    // A light is pulled along its branch: by its bead, or by the answer itself.
    const nearest = (p, x, y, s) => { const n = p.length - 1, c = round(s * n); let best = c, d = 1e9; for (let j = max(0, c - 34); j <= min(n, c + 34); j++) { const q = hypot(p[j][0] - x, p[j][1] - y); if (q < d) { d = q; best = j; } } return best / n; };
    const point = e => [rtl ? W - e.clientX : e.clientX, e.clientY];
    const hands = (b, k, i) => {
      let from = null; b.addEventListener("pointerdown", e => { b.dragged = false; if (e.button || busy || k !== at) return; from = point(e); });
      b.addEventListener("pointermove", e => { if (!from || busy) return; const [x, y] = point(e), p = cells[k].inputs[i], far = up ? from[1] - y : x - from[0]; if (!b.dragged && far > 9) { b.dragged = true; b.setPointerCapture(e.pointerId); input = { i, s: 0, held: true, start: from }; layer.classList.add("pulling"); } if (b.dragged && input && input.held) { const A = p[0], S = p[p.length - 1], all = up ? input.start[1] - S[1] : S[0] - input.start[0]; input.want = clamp(far / max(60, all), 0, 1); } });
      const end = () => { from = null; if (input && input.held) release(k); layer.classList.remove("pulling"); if (b.dragged) setTimeout(() => { b.dragged = false; }, 60); }; b.addEventListener("pointerup", end); b.addEventListener("pointercancel", end); b.addEventListener("pointerenter", () => { hot = i; }); b.addEventListener("pointerleave", () => { if (hot === i) hot = -1; }); b.addEventListener("focus", () => { hot = i; }); b.addEventListener("blur", () => { if (hot === i) hot = -1; });
    };
    const bead = (x, y, r = 30) => { let best = -1, d = r; (cells[at].inputs || []).forEach((p, i) => { const s = input && input.i === i ? input.s : 0, [a, b] = place(p, s), q = hypot(a - x, b - y); if (q < d) { d = q; best = i; } }); return best; };
    layer.addEventListener("pointerdown", () => { keyed = false; }, true); layer.addEventListener("pointerdown", e => { if (at === ask.length || ending) return; if (e.button || busy || e.target.closest("button,input,label")) return; const [x, y] = point(e), i = bead(x, y); if (i < 0) return; e.preventDefault(); input = { i, s: input && input.i === i ? input.s : 0, held: true, by: [x, y] }; input.want = input.s; layer.setPointerCapture(e.pointerId); layer.classList.add("pulling"); });
    layer.addEventListener("pointermove", e => { if (busy) return; const [x, y] = point(e); if (input && input.held && input.by) { if (hypot(x - input.by[0], y - input.by[1]) > 8) input.moved = true; input.want = nearest(cells[at].inputs[input.i], x, y, input.want); return; } if (e.target.closest(".pick")) return; const i = bead(x, y); if (i !== hot && !(document.activeElement && document.activeElement.classList.contains("pick") && i < 0)) hot = i; layer.classList.toggle("near", i >= 0); });
    const loose = () => { if (input && input.by && input.held) { if (!input.moved) input.want = 1; release(at); } layer.classList.remove("pulling"); }; layer.addEventListener("pointerup", loose); layer.addEventListener("pointercancel", loose);

    const fire = (k, i) => {
      busy = true; layer.classList.remove("pulling", "near"); stand(k, k + 1); const q = ask[k], [answer] = q.answers[i]; got[q.key] = answer; if (k === ask.length - 1) last = performance.now(); panels[k].rows.forEach((b, j) => b.setAttribute("aria-pressed", String(j === i))); now = { ...now, [q.key]: answer };
      // Another language may read from the other side, so the picture is made new: the cell still fires, and the next one comes out of the dark.
      if (q.key === "language") { const ready = Promise.resolve(test({ language: answer })); if (!calm()) { flash = 1; past.push([clock, 34]); v = -77; waves.push({ T: cells[k], x: k * span, d: 0, pace: cells[k].reach / 300, power: 1 }); } setTimeout(() => ready.catch(() => {}).then(() => { if (!shut) fade(() => { at = k + 1; cam = at; input = null; waves = []; v = REST; write(); layout(); follow(); show(at); }, calm() ? 190 : 300); }), calm() ? 0 : 360); return; }
      if (calm()) { fade(() => { if (q.key === "theme") { test({ theme: answer }); } move(k + 1); }); return; }
      flash = 1; past.push([clock, 34]); v = -77; waves.push({ T: cells[k], x: k * span, d: 0, pace: cells[k].reach / 300, power: 1 }); panels[k].node.classList.add("gone"); setTimeout(() => panels[k].node.classList.remove("on", "gone"), 260); layer.classList.toggle("ending", k + 1 === ask.length);
      const begin = () => { const A = cells[k].axon; pulses.push({ A, x: k * span, t: -90, k, time: TRAVEL, main: true }); };
      if (q.key === "theme") { const night = dark(), change = () => { test({ theme: answer }); paint(); }, S = cells[k].S; if (night === C.dark) { test({ theme: answer }); begin(); } else if (document.startViewTransition) { document.documentElement.classList.add("welcomes"); document.documentElement.style.setProperty("--x", `${rtl ? W - S[0] : S[0]}px`); document.documentElement.style.setProperty("--y", `${S[1]}px`); const vt = document.startViewTransition(change); vt.ready.then(begin, begin); vt.finished.finally(() => document.documentElement.classList.remove("welcomes")); } else { change(); begin(); } } else begin();
    };
    const move = k => { at = k; aim(k); v = REST; input = null; waves = []; pulses = []; paint(); show(k); if (k === ask.length) finale(); else { busy = false; ahead(); } };
    const fade = (f, ms = 190) => { busy = true; stage.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, fill: "forwards" }); scene.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, fill: "forwards" }).finished.then(() => { if (shut) return; f(); busy = at === ask.length; for (const e of [stage, scene]) { e.getAnimations().forEach(a => a.cancel()); e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms }); } if (!busy) ahead(); }); };
    // The view goes with the spike. The words of the next question come when it is nearly there.
    const arrive = k => { at = k; input = null; aim(k); if (k < ask.length) { kick = 9; busy = false; ahead(); if (wish && wish[0] === k) go(...wish); wish = null; } };
    let glide = null; const back = k => { if (busy || k < 0 || k >= at) return; if (calm()) { fade(() => move(k)); return; } busy = true; input = null; const from = at; panels[from].node.classList.add("gone"); setTimeout(() => panels[from].node.classList.remove("on", "gone"), 220); at = k; stand(...Array.from({ length: from - k + 1 }, (_, q) => k + q)); glide = { from: cam, to: k, t: 0, ms: 620 }; setTimeout(() => show(k), 380); };

    // -- the end: the three spaces, and the one you start in --
    // After the last answer a click or any key goes straight in.
    let ending = 0, last = 0; const answered = () => ending || (last && performance.now() - last > 500), finale = () => {
      if (ending) return; ending = performance.now(); const [id, name] = SPACES.find(s => s[0] === (got.goal || "learn")) || SPACES[0], rest = SPACES.filter(s => s[0] !== id).map(s => t(s[1])), near = finger() ? t("{0} and {1} are one tap away.", ...rest) : t("{0} and {1} are one click away.", ...rest), end = panels[ask.length]; end.words.replaceChildren(el("h1", {}, t("You start in {0}.", t(name))), el("p", { class: "lead" }, near)); SPACES.forEach((q, i) => { lit[i] = q[0] === id ? 1 : .07; if (calm()) shown[i] = lit[i]; }); end.names.forEach(n => { n.classList.add("on"); n.classList.toggle("chosen", n.dataset.id === id); }); said.textContent = `${t("You start in {0}.", t(name))} ${near}`; layer.focus({ preventScroll: true }); setTimeout(() => leave(got), END);
    };
    // The answer goes out while this layer still covers everything. What is built behind it takes a moment, so it fades only then.
    const leave = answer => {
      if (shut) return; shut = true; if (!answer && tried.size) look(Object.fromEntries([...tried].map(k => [k, was[k]]))); others.forEach(e => { e.inert = false; }); done(answer ? { level: got.level, goal: got.goal, theme: got.theme, text: got.text, language: got.language } : null);
      setTimeout(() => { let gone = false; const out = () => { if (gone) return; gone = true; const f = layer.animate([{ opacity: 1 }, { opacity: 0 }], { duration: calm() ? 200 : 480, easing: "ease-out", fill: "forwards" }); layer.style.pointerEvents = "none"; const off = () => { loop.stop(); watch.disconnect(); offTheme(); removeEventListener("keydown", keys, true); layer.remove(); }; f.finished.then(off, off); }; requestAnimationFrame(() => requestAnimationFrame(out)); setTimeout(out, 900); }, 250);
    };

    // -- every frame: only what moves --
    const G = (s, x, y, r, a) => { if (a <= .004 || x < -r || x > W + r) return; brush.globalAlpha = min(1, a); brush.drawImage(s, x - r, y - r, 2 * r, 2 * r); };
    const line = (p, a, b, w, c, alpha, x) => { if (b - a < 1) return; brush.globalAlpha = alpha; brush.strokeStyle = c; brush.lineWidth = w; brush.beginPath(); for (let i = a; i <= b; i++) brush[i > a ? "lineTo" : "moveTo"](p[i][0] - x, p[i][1]); brush.stroke(); };
    const step = ms => {
      clock += ms;
      if (input) { if (input.alone !== undefined) { input.alone += ms; const e = soft(clamp(input.alone / ALONE, 0, 1)); input.s = input.from + (1 - input.from) * e; } else if (input.held) input.s += (input.want - input.s) * (1 - Math.exp(-ms / 34)); else { input.s *= Math.exp(-ms / 170); if (input.s < .004) input = null; } }
      const calmNow = calm(); if (!busy && !calmNow && !input && at < ask.length && (next -= ms) < 0) { turn = (turn + 1) % cells[at].inputs.length; spark = { i: turn, s: 0 }; next = 2300; }
      if (spark && (spark.s += ms / 900) >= 1) { if (!busy) kick += 3.2; spark = null; } if (busy) spark = null;
      for (let q = ms; q > 0; q -= 2) { const h = min(2, q), I = input && !busy ? PUSH * input.s : 0; v += (-(v - REST) + I + kick * 4) * h / TAU_M + (calmNow ? 0 : (NL.welcome.lots() - .5) * .16); kick *= Math.exp(-h / 26); if (v >= LEVEL && !busy && input) { const i = input.i; input = { i, s: input.s, sinks: true }; fire(at, i); break; } }
      if (input && input.sinks) { input.s = min(1, input.s + ms / 160); if (flash < .3) input = null; }
      if (!busy || past.length) past.push([clock, clamp(v, -78, 34)]); while (past.length && past[0][0] < clock - 2600) past.shift(); flash *= Math.exp(-ms / 210);
      for (const w of waves) w.d += w.pace * ms; waves = waves.filter(w => w.d < w.T.reach * 1.5);
      for (const p of pulses) { p.t += ms; const s = clamp(p.t / p.time, 0, 1); if (p.main) { if (p.t > 0) aim(p.k + both(clamp((p.t + 40) / (p.time * .96), 0, 1))); if (!p.told && s > .7) { p.told = true; if (p.k + 1 < ask.length) show(p.k + 1); else if (!p.A.forks) show(p.k + 1); else { at = p.k + 1; show(at); } } } if (s >= 1 && !p.end) { p.end = clock; if (p.main) { arrive(p.k + 1); if (p.A.forks) { p.A.forks.forEach((A, i) => pulses.push({ A, x: p.x, t: 0, time: 380, hub: i, faint: SPACES[i][0] !== (got.goal || "learn") })); } } if (p.hub !== undefined) { const T = cells[ask.length].hubs[p.hub]; waves.push({ T, x: ask.length * span, d: 0, pace: T.reach / 420, power: p.faint ? .28 : 1 }); lit[p.hub] = p.faint ? .07 : 1; if (!p.faint) finale(); } } } pulses = pulses.filter(p => !p.end || clock - p.end < 420);
      if (glide) { glide.t += ms; const s = clamp(glide.t / glide.ms, 0, 1); aim(glide.from + (glide.to - glide.from) * both(s)); if (s >= 1) { glide = null; v = REST; busy = false; ahead(); } }
    };
    const full = (T, x, y, a) => { if (a < .01) return; const key = `full/${C.dark}/${cells.indexOf(T)}/${T.seed}`, c = arts[key] || (arts[key] = charged(T, C, ratio)); brush.globalAlpha = min(1, a); brush.drawImage(c, x - c.half, y - c.half, 2 * c.half, 2 * c.half); };
    const lit = [0, 0, 0], shown = [0, 0, 0]; let idle = 0;
    const draw = () => {
      const g = brush, X = cam * span; g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, live.width, live.height); g.setTransform(ratio, 0, 0, ratio, 0, 0); g.lineCap = g.lineJoin = "round"; const a = css(C.a), hotC = css(C.hot), T = cells[min(at, cells.length - 1)];
      if (T.inputs.length) {
        const x = X - at * span, k = clamp((v - REST) / (LEVEL - REST), 0, 1), [sx, sy] = [T.S[0] - x, T.S[1]]; if (!busy || input) {
          G(C.glow, sx, sy, T.R * (2.2 + 3.4 * k), .8 * k ** 1.3); full(T, sx, sy, k ** 1.15); }
        T.inputs.forEach((p, i) => {
          const n = p.length - 1, on = input && input.i === i, s = on ? input.s : 0, [bx, by] = place(p, s), here = i === hot || on, breath = calm() ? 0 : .5 + .5 * sin(clock / 620 + i * 1.9); if (busy && !on) return;
          if (on && s > .01) { const e = round(s * n); for (let j = 0; j < e; j += 6) { const m = min(e, j + 6), w = p[j][2] > 9 * u ? 9 * u : p[j][2]; line(p, j, m, w + 9 * u, a, .1 + .08 * j / e, x); line(p, j, m, w * .62 + .8 * u, j > e - 26 ? hotC : a, .55 + .45 * j / e, x); } for (let q = 0; q < 6; q++) { const f = s + (1 - s) * ((clock / 520 + q / 6) % 1), [cx, cy] = place(p, f); G(C.core, cx - x, cy, (3 + 3 * s) * u, .75 * (1 - (f - s) / (1 - s + .001)) * min(1, s * 4)); } }
          if (spark && spark.i === i && spark.s < 1 && !input) for (let q = 0; q < 7; q++) { const f = soft(clamp(spark.s - q * .016, 0, 1)), [cx, cy] = place(p, f); G(C.core, cx - x, cy, (6.5 - q * .6) * u, .75 * (1 - q / 7) * sin(PI * spark.s) ** .5); }
          if (!(on && busy)) { G(C.glow, bx - x, by, (here ? 30 : 21 + 3 * breath) * u, here ? .95 : .6 + .18 * breath); g.globalAlpha = 1; g.fillStyle = a; g.beginPath(); g.arc(bx - x, by, (here ? 7.4 : 5.6) * u, 0, TAU); g.fill(); g.fillStyle = C.dark ? hotC : "#fff"; g.globalAlpha = C.dark ? 1 : .92; g.beginPath(); g.arc(bx - x, by, (here ? 3.6 : 2.5) * u, 0, TAU); g.fill(); if (here && !on) { g.globalAlpha = .55; g.strokeStyle = a; g.lineWidth = 1.2 * u; g.beginPath(); g.arc(bx - x, by, 13 * u, 0, TAU); g.stroke(); } }
        });
        if (flash > .02) { G(C.glow, sx, sy, T.R * (4 + 5 * (1 - flash)), flash * 1.5); full(T, sx, sy, flash * 1.5); G(C.core, sx, sy, T.R * (1 + 1.7 * flash), flash * flash * 1.2); g.globalAlpha = flash * .5; g.strokeStyle = a; g.lineWidth = 1.6 * u; g.beginPath(); g.arc(sx, sy, T.R * (1.3 + 6 * (1 - flash)), 0, TAU); g.stroke(); }
      }
      // A spike also runs back into the dendrites.
      for (const w of waves) { const x = X - w.x, tail = 120 * u, B = w.T.bits, lo = w.d - tail; for (const q of B) { const d = q[5]; if (d < lo) continue; if (d > w.d) break; const s = 1 - (w.d - d) / tail; g.globalAlpha = w.power * s * s * .9 * (1 - .55 * d / w.T.reach); g.strokeStyle = s > .8 ? hotC : a; g.lineWidth = min(q[4], 12 * u) * .8 + 1.1 * u; g.beginPath(); g.moveTo(q[0] - x, q[1]); g.lineTo(q[2] - x, q[3]); g.stroke(); } }
      for (const p of pulses) {
        if (p.t < 0) continue; const s = clamp(p.t / p.time, 0, 1); g.save(); g.translate(p.x - X, 0); spike(g, p.A, (p.main ? both(s) * .8 + s * .2 : s) * p.A.all, { u, C, power: p.faint ? .35 : 1, since: p.end ? clock - p.end : null }); g.restore();
      }
      const E = cells[ask.length]; if (E && E.hubs && cam > ask.length - 1) E.hubs.forEach((h, i) => { shown[i] += (lit[i] - shown[i]) * .13; const k = shown[i], x = X - ask.length * span; if (k < .01) return; const b = 1 + .05 * sin(clock / 300); G(C.glow, h.S[0] - x, h.S[1], h.R * 4.6 * b, .85 * k); full(h, h.S[0] - x, h.S[1], k); }); g.globalAlpha = 1;
    };
    const plot = () => {
      const w = trace.clientWidth, h = trace.clientHeight; if (!w) return; const r = min(2, devicePixelRatio || 1); if (trace.width !== round(w * r)) { trace.width = round(w * r); trace.height = round(h * r); } const g = trace.getContext("2d"); g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); const y = q => 6 + (h - 12) * (1 - (q + 78) / 113), x = q => w - 5 - (clock - q) / 2500 * w;
      g.strokeStyle = css(C.soft, .75); g.lineWidth = 1; g.setLineDash([4, 4]); g.beginPath(); g.moveTo(0, y(LEVEL)); g.lineTo(w, y(LEVEL)); g.stroke(); g.setLineDash([]); 
      g.strokeStyle = css(C.a); g.lineWidth = 1.8; g.lineJoin = "round"; g.beginPath(); past.forEach(([q, z], i) => g[i ? "lineTo" : "moveTo"](x(q), y(z))); g.stroke(); const z = past.length ? past[past.length - 1][1] : REST; g.fillStyle = css(C.a); g.beginPath(); g.arc(w - 5, y(z), 3, 0, TAU); g.fill(); g.font = '12.5px "Plex Sans",system-ui,sans-serif'; g.fillStyle = css(C.soft); g.textBaseline = "bottom"; g.textAlign = "left"; g.strokeStyle = css(C.bg); g.lineWidth = 6; g.strokeText(t("threshold"), 0, y(LEVEL) - 3); g.fillText(t("threshold"), 0, y(LEVEL) - 3); const s = `${round(z)} mV`.replace("-", "−"); if (value.textContent !== s) value.textContent = s;
    };
    // Where frames take too long, the blurred cells in the distance are given up, first the farthest.
    let mean = 17, counted = 0; const spare = ms => { if (!began || busy || calm()) { counted = 0; mean = 17; return; } mean += (ms - mean) * .04; if (++counted < 70 || mean < 20.8) return; const c = [deep, mid].find(q => !q.spared); if (c) { c.spared = true; c.style.opacity = 0; } counted = 0; mean = 17; };
    const loop = NL.loop(ms => { if (!cells.length) return; if (calm() && !input && !busy && !dirty && ++idle % 6) return; spare(ms); step(ms); if (grown) grown(ms); draw(); if (grown && tips) { cones(); brush.globalAlpha = 1; } if (clock - (plot.last || -99) > 30) { plot.last = clock; plot(); } dirty = false; });

    // -- the first cell grows, and the first words come --
    let grown = null; const sprout = () => {
      const c = art(0, dark()), T = cells[0], [own, g] = sheet(span, H, ratio), all = T.reach, tone = d => css(mix(C.near, C.far, min(1, d / (330 * u)))); let d = 0, i = 0, j = 0, quick = false; own.style.left = "0px"; own.style.width = `${span}px`; world.prepend(own); c.style.opacity = 0;
      g.fillStyle = tone(0); g.beginPath(); g.arc(...T.S, T.R, 0, TAU); g.fill();
      grown = ms => {
        d += ms * all / (quick ? 260 : 1400) * (1.4 - .75 * d / all); while (i < T.bits.length && T.bits[i][5] <= d) { const q = T.bits[i++]; g.strokeStyle = tone(q[5]); g.lineWidth = q[4]; g.beginPath(); g.moveTo(q[0], q[1]); g.lineTo(q[2], q[3]); g.stroke(); }
        while (j < T.spines.length && T.spines[j][5] <= d - 30 * u) { const [x, y, a, b, r, w] = T.spines[j++]; g.strokeStyle = g.fillStyle = tone(w); g.lineWidth = .85 * u; g.beginPath(); g.moveTo(x, y); g.lineTo(a, b); g.stroke(); g.beginPath(); g.arc(a, b, r, 0, TAU); g.fill(); }
        if (d >= all) { c.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 480, fill: "forwards" }).finished.then(() => { c.style.opacity = 1; c.getAnimations().forEach(a => a.cancel()); own.remove(); }, () => {}); grown = null; }
        // Where a branch grows, its tip is alive.
        tips = i; };
      return () => { quick = true; };
    };
    let tips = 0; const cones = () => { const T = cells[0], X = cam * span; for (let i = tips - 1; i >= 0 && T.bits[i][5] > T.bits[tips - 1][5] - 11 * u; i--) { const q = T.bits[i]; G(C.glow, q[2] - X, q[3], 13 * u, .8); G(C.core, q[2] - X, q[3], 4.6 * u, .95); } };

    // -- keys --
    const keys = e => {
      if (shut) return; if (!["Shift", "Control", "Alt", "Meta"].includes(e.key)) keyed = true; if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); leave(last ? got : null); return; } if (answered()) { if (!["Shift", "Control", "Alt", "Meta"].includes(e.key)) { e.preventDefault(); leave(got); } return; }
      if (e.key === "Tab") { const all = [...layer.querySelectorAll("button,input")].filter(b => !b.disabled && !b.closest("[inert]") && b.getClientRects().length && getComputedStyle(b).visibility !== "hidden" && (b.type !== "radio" || b.checked)), i = all.indexOf(document.activeElement); if (!all.length) return; e.preventDefault(); all[(i + (e.shiftKey ? -1 : 1) + all.length) % all.length].focus(); return; }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); e.stopPropagation(); return; }
      const rows = panels[at] ? panels[at].rows : [], i = rows.indexOf(document.activeElement), d = { ArrowDown: 1, ArrowUp: -1, ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1 }[e.key]; if (d && document.activeElement.type !== "radio") { e.preventDefault(); if (rows.length) rows[(max(0, i) + (i < 0 ? 0 : d) + rows.length) % rows.length].focus(); }
    };
    addEventListener("keydown", keys, true); layer.addEventListener("click", () => { if (answered()) leave(got); });

    // -- begin --
    write(); document.body.append(layer); others.forEach(e => { e.inert = true; }); layout(); const again = NL.later(() => { if (!shut && !busy) layout(); else if (!shut) again(); }, 140), watch = new ResizeObserver(() => { if (began) again(); }), offTheme = NL.onTheme(() => { if (began && dark() !== C.dark) { paint(); } }); let began = false;
    const follow = () => panels.forEach(p => { watch.observe(p.node.firstChild); p.node.addEventListener("scroll", again); });
    watch.observe(layer); follow(); loop.start(); layer.focus({ preventScroll: true });
    const open = () => { if (began || shut) return; began = true; hello.classList.remove("on"); show(0); busy = false; ahead(); };
    (document.fonts ? Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 500))]) : Promise.resolve()).then(() => { if (shut) return; layout(); if (calm()) { open(); return; } hello.classList.add("on"); const hurry = sprout(), wait = setTimeout(open, 1550); layer.addEventListener("pointerdown", () => { if (!began) { hurry(); clearTimeout(wait); open(); } }, { once: true }); });
  });
  NL.welcome.lots = NL.lots(3);
})(globalThis.NL || (globalThis.NL = {}));
