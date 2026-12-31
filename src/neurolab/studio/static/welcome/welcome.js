// The welcome. Every question is a neuron and every answer an input to it: enough charge, and it fires, and its
// spike carries you to the next question. This file has the questions, the words, the cell that adds up, and the way through them.
//
// What is seen behind the words is drawn by one of two pictures, which know nothing about the questions: deep.js in 3D, and flat.js
// where the browser cannot do that. Places are points of the window in CSS pixels.
//   P = NL.sight.deep({ host, lost })   throws where there is no 3D, and calls LOST when the graphics card is taken away
//   P.fit(F)               everything stands anew. F: { W, H, u, up, low, rtl, dark, at, turns, names: [{ id, node }],
//                          spots: [{ ends: [[x, y], ...], body: [x, y], top }] } with one spot for every question; TURNS is the one that may change the colours,
//                          WORDS where those of the end begin: [left, top, right]
//   P.arm(k, i, s)         where a light stands on branch I of cell K, 0 at the answer, 1 at the body
//   P.open()               the first moment
//   P.set(k, id)           be at cell K at once, or at the end, with the space ID chosen
//   P.fire(k)              the cell fires
//   P.fly(k, on)           follow its spike to the next cell; ON hears how far, 0 to 1. Kept on arrival, as every motion here
//   P.back(k)              return to an earlier cell
//   P.end(id, say)         the network, and into the space ID; SAY(true) when its words may come, SAY(false) when they have to go
//   P.paint(dark), P.ahead(k), P.hurry(), P.look(x, y), P.close()
//   P.step(ms, S), P.draw(pen, S)   every frame, with S: { at, charge, input, hot, flash, clock, busy }
"use strict";
(NL => {
  const el = NL.el, clamp = NL.clamp, TAU = 2 * Math.PI, { sin, hypot, max, min, round, PI } = Math, { palette, css } = NL.nerve;
  const t = (text, ...fill) => (NL.t || ((s, ...v) => s.replace(/\{(\d)\}/g, (_, i) => v[i])))(text, ...fill);
  const finger = () => matchMedia("(pointer:coarse)").matches, soft = u => u * u * (3 - 2 * u);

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
  const ALONE = 600;                                       // ms: a light that goes to its cell by itself

  NL.welcome = ({ first = true, now = {}, languages = [], look = () => {} } = {}) => new Promise(done => {
    const was = { theme: now.theme ?? "", text: now.text || 1, language: now.language || document.documentElement.lang || "en" }, got = { level: now.level || "", goal: now.goal || "", ...was }, tried = new Set(), test = c => { Object.keys(c).forEach(k => tried.add(k)); return look(c); };
    const calm = () => NL.calm.matches, others = [...document.body.children].filter(e => !e.inert && !/^(SCRIPT|STYLE)$/.test(e.tagName));
    let keyed = false, ask = [], panels = [], spots = [], W = 1, H = 1, u = 1, ratio = 1, up = false, low = false, rtl = false, at = 0, busy = true, shut = false, C, P = null, fitted = "", plain = !NL.sight.deep;
    const lights = el("canvas", { class: "lights" }), host = el("div", { class: "picture" }), scene = el("div", { class: "sight", "aria-hidden": "true" }, host, el("div", { class: "veil" }), lights), pen = lights.getContext("2d");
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
      const names = SPACES.map(([id, name]) => ({ id, node: el("b", { class: "hub" }, t(name)) })); panels.push({ node: el("section", { class: "query final", role: "group" }, el("div", { class: "inner" }, el("h1", {}, t("This is your network.")), el("p", { class: "lead" }, t("What you finish here grows a neuron.")))), rows: [], names }); stage.replaceChildren(...panels.map(p => p.node), ...names.map(n => n.node)); steps();
    };
    const steps = (k0 = at) => marks.replaceChildren(el("ol", {}, ask.map((q, k) => el("li", {}, el("button", { type: "button", class: k < k0 ? "past" : k === k0 ? "here" : "", disabled: k >= k0, "aria-label": t("Question {0}", k + 1), "aria-current": k === k0 ? "step" : null, onclick: () => back(k) })))), k0 ? NL.button(t("Back"), () => back(at - 1), { kind: "quiet" }) : "");
    const show = (k, focus = true) => { layer.classList.remove("bare"); panels.forEach((p, i) => { p.node.classList.toggle("on", i === k); p.node.inert = i !== k; }); layer.classList.toggle("ending", k === ask.length); steps(min(k, ask.length - 1)); if (k >= ask.length) return; said.textContent = ask[k].say; const b = panels[k].rows.find(r => r.getAttribute("aria-pressed") === "true") || panels[k].rows[0]; hot = -1; if (focus) (keyed ? b : panels[k].node).focus({ preventScroll: true }); };
    const away = (k, ms) => { const c = panels[k].node.classList; layer.classList.add("bare"); c.add("gone"); setTimeout(() => c.remove("on", "gone"), ms); };

    // -- where everything stands: measured from the words, so that it fits any window --
    const spot = e => { let x = 0, y = 0; for (let q = e; q && q !== layer; q = q.offsetParent) { x += q.offsetLeft - q.scrollLeft; y += q.offsetTop - q.scrollTop; } return [rtl ? x : x + e.offsetWidth, y, e.offsetHeight]; };
    const stand = k => {
      const box = panels[k], on = rtl ? -1 : 1, top = up ? spot(box.node.firstChild)[1] - 10 : H, x = q => rtl ? W - q : q;
      return { ends: box.rows.map((b, i) => { const [a, y, h] = spot(b); return [a + on * (up ? i * min(14, 44 / (box.rows.length - 1)) - 40 : 22 * u), y + h / 2]; }), body: up ? [x(W * .58), clamp(54 + (top - 54) * .5, 104, max(150, H * .205))] : [x(W * .705), low ? H * .42 : clamp(H * .47, 200, H - 230)], top };
    };
    // Words that do not fit get smaller, down to four fifths. On a phone they first leave some room for the cell, but no larger size than the normal one is given up for it.
    const fit = p => {
      const n = p.node, inner = n.firstChild, over = z => inner.offsetHeight > n.clientHeight + 1 - (up && z > 1.01 ? 96 : 0); n.style.removeProperty("--t"); n.style.removeProperty("--th"); n.classList.remove("tall"); inner.style.cssText = "height:auto;align-self:flex-start";
      for (let z = got.text; over(z); z -= .05) { if (z < .8) { n.classList.add("tall"); break; } n.style.setProperty("--t", z); n.style.setProperty("--th", .5 + z / 2); }
      inner.style.cssText = "";
    };
    const dark = () => got.theme === "dark" || (got.theme === "" && matchMedia("(prefers-color-scheme: dark)").matches);
    const layout = () => {
      W = layer.clientWidth; H = layer.clientHeight; up = W <= 760 && H > W * .9; low = !up && H < 560; u = up ? clamp(min(W / 560, H / 1000), .56, .95) : clamp(min(W / 1440, H / 860), .66, 1.35); ratio = clamp(Math.sqrt(3.1e6 / (W * H)), 1, min(devicePixelRatio || 1, 2)); layer.classList.toggle("up", up); layer.classList.toggle("low", low); layer.classList.toggle("tight", up && H < 740); panels.forEach(fit);
      spots = ask.map((_, k) => stand(k)); const coda = panels[ask.length].node.firstChild, [x, y] = spot(coda), words = rtl ? [x, y, x + coda.offsetWidth] : [x - coda.offsetWidth, y, x]; lights.width = round(W * ratio); lights.height = round(H * ratio); C = palette(dark()); dirty = true;
      const key = JSON.stringify([W, H, rtl, spots]); if (key === fitted) return; fitted = key; P.fit({ W, H, u, ratio, up, low, rtl, dark: C.dark, at, turns: ask.findIndex(q => q.key === "theme"), names: panels[ask.length].names, words, spots });
    };
    const repaint = () => { if (C.dark === dark()) return; C = palette(dark()); P.paint(C.dark); dirty = true; };

    // -- the cell: a leaky neuron that adds up what comes in --
    let v = REST, input = null, kick = 0, flash = 0, clock = 0, dirty = true, spark = null, turn = -1, next = 1500, hot = -1; const past = Array.from({ length: 26 }, (_, i) => [(i - 26) * 100, REST]);
    // An answer that is given while the view still travels is kept until it has arrived, and the way there gets short: nobody has to wait for a motion.
    let wish = null; const go = (k, i) => { P.hurry(); if (busy) { wish = [k, i]; return; } wish = null; if (k !== at) return; if (calm()) { fire(k, i); return; } input = { i, s: input && input.i === i ? input.s : 0, from: input && input.i === i ? input.s : 0, alone: 0 }; };
    // Whoever has pulled a light so far that it would fire has chosen, also when the hand was faster than the cell.
    const release = k => { const { i, want, s } = input; input.held = false; if (max(want || 0, s) > .72) go(k, i); };
    // A light is pulled along its branch: by its bead, or by the answer itself.
    const nearest = (i, x, y, s) => { let best = s, d = 1e9; for (let j = -30; j <= 30; j++) { const z = s + j * .008; if (z < 0 || z > 1) continue; const [a, b] = P.arm(at, i, z), q = hypot(a - x, b - y); if (q < d) { d = q; best = z; } } return best; };
    const hands = (b, k, i) => {
      let from = null; b.addEventListener("pointerdown", e => { b.dragged = false; if (e.button || busy || k !== at) return; from = [e.clientX, e.clientY]; });
      b.addEventListener("pointermove", e => { if (!from || busy) return; const on = rtl ? -1 : 1, x = e.clientX, y = e.clientY, S = spots[k].body, far = up ? from[1] - y : (x - from[0]) * on; if (!b.dragged && far > 9) { b.dragged = true; b.setPointerCapture(e.pointerId); input = { i, s: 0, held: true, start: from }; layer.classList.add("pulling"); P.hurry(); } if (b.dragged && input && input.held) { const all = up ? input.start[1] - S[1] : (S[0] - input.start[0]) * on; input.want = clamp(far / max(60, all), 0, 1); } });
      const end = () => { from = null; if (input && input.held) release(k); layer.classList.remove("pulling"); if (b.dragged) setTimeout(() => { b.dragged = false; }, 60); }; b.addEventListener("pointerup", end); b.addEventListener("pointercancel", end); b.addEventListener("pointerenter", () => { hot = i; }); b.addEventListener("pointerleave", () => { if (hot === i) hot = -1; }); b.addEventListener("focus", () => { hot = i; }); b.addEventListener("blur", () => { if (hot === i) hot = -1; });
    };
    const bead = (x, y, r = 30) => { let best = -1, d = r; (spots[at] ? spots[at].ends : []).forEach((_, i) => { const [a, b] = P.arm(at, i, input && input.i === i ? input.s : 0), q = hypot(a - x, b - y); if (q < d) { d = q; best = i; } }); return best; };
    layer.addEventListener("pointerdown", e => { keyed = false; if (began && busy) P.hurry(); }, true); layer.addEventListener("pointerdown", e => { if (at === ask.length || ending) return; if (e.button || busy || e.target.closest("button,input,label")) return; const x = e.clientX, y = e.clientY, i = bead(x, y); if (i < 0) return; e.preventDefault(); input = { i, s: input && input.i === i ? input.s : 0, held: true, by: [x, y] }; input.want = input.s; layer.setPointerCapture(e.pointerId); layer.classList.add("pulling"); });
    layer.addEventListener("pointermove", e => { const x = e.clientX, y = e.clientY; if (P) P.look(x, y); if (busy) return; if (input && input.held && input.by) { if (hypot(x - input.by[0], y - input.by[1]) > 8) input.moved = true; input.want = nearest(input.i, x, y, input.want); return; } if (e.target.closest(".pick")) return; const i = bead(x, y); if (i !== hot && !(document.activeElement && document.activeElement.classList.contains("pick") && i < 0)) hot = i; layer.classList.toggle("near", i >= 0); });
    const loose = () => { if (input && input.by && input.held) { if (!input.moved) input.want = 1; release(at); } layer.classList.remove("pulling"); }; layer.addEventListener("pointerup", loose); layer.addEventListener("pointercancel", loose);

    const fire = (k, i) => {
      busy = true; layer.classList.remove("pulling", "near"); const q = ask[k], [answer] = q.answers[i]; got[q.key] = answer; if (k === ask.length - 1) last = performance.now(); panels[k].rows.forEach((b, j) => b.setAttribute("aria-pressed", String(j === i))); now = { ...now, [q.key]: answer };
      const spike = () => { flash = 1; past.push([clock, 34]); v = -77; P.fire(k); };
      // Another language may read from the other side, so the picture is made new: the cell still fires, and the next one comes out of the dark.
      if (q.key === "language") { const ready = Promise.resolve(test({ language: answer })); if (!calm()) spike(); setTimeout(() => ready.catch(() => {}).then(() => { if (!shut) fade(() => { at = k + 1; input = null; v = REST; write(); layout(); P.set(at); follow(); show(at); }, calm() ? 190 : 300); }), calm() ? 0 : 360); return; }
      if (calm()) { fade(() => { if (q.key === "theme") { test({ theme: answer }); repaint(); } move(k + 1); }); return; }
      spike(); away(k, 260); layer.classList.toggle("ending", k + 1 === ask.length); const night = C.dark, begin = () => { if (!shut) travel(k); };
      if (q.key !== "theme") { begin(); return; } const change = () => { test({ theme: answer }); repaint(); }; if (dark() === night || !document.startViewTransition) { change(); begin(); return; }
      const [x, y] = spots[k].body, r = document.documentElement; r.classList.add("welcomes"); r.style.setProperty("--x", `${x}px`); r.style.setProperty("--y", `${y}px`); const vt = document.startViewTransition(change); vt.ready.then(begin, begin); vt.finished.finally(() => r.classList.remove("welcomes"));
    };
    // The view goes with the spike. The words of the next question come when it is nearly there.
    let going = -1; const travel = k => { let told = false; going = k + 1; const mine = P; P.fly(k, s => { if (told || shut || mine !== P || s < .7) return; told = true; if (k + 1 < ask.length) show(k + 1); }).then(() => { if (!shut && mine === P) arrive(k + 1); }); };
    const arrive = k => { going = -1; at = k; input = null; if (k === ask.length) { finale(); return; } kick = 9; rest(); if (wish && wish[0] === k) go(...wish); wish = null; };
    const rest = () => { busy = false; P.ahead(at); };
    const move = k => { at = k; v = REST; input = null; P.set(k, got.goal || "learn"); show(k); if (k === ask.length) finale(); else rest(); };
    const fade = (f, ms = 190) => { busy = true; stage.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, fill: "forwards" }); scene.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, fill: "forwards" }).finished.then(() => { if (shut) return; f(); busy = at === ask.length; for (const e of [stage, scene]) { e.getAnimations().forEach(a => a.cancel()); e.animate([{ opacity: 0 }, { opacity: 1 }], { duration: ms }); } if (!busy) rest(); }); };
    const back = k => { if (busy || k < 0 || k >= at) return; if (calm()) { fade(() => move(k)); return; } busy = true; input = null; away(at, 220); at = going = k; const mine = P; setTimeout(() => { if (!shut) show(k); }, plain ? 380 : 620); P.back(k).then(() => { if (shut || mine !== P) return; going = -1; v = REST; rest(); }); };

    // -- the end: your network, and the space you start in --
    // After the last answer a click or any key goes straight in.
    let ending = 0, last = 0; const answered = () => ending || (last && performance.now() - last > 500), finale = () => {
      if (ending) return; ending = performance.now(); const id = got.goal || "learn", name = SPACES.find(s => s[0] === id)[1], end = panels[ask.length].node; layer.classList.add("ending"); said.textContent = `${end.textContent.replace(".", ". ")} ${t("You start in {0}.", t(name))}`; layer.focus({ preventScroll: true });
      if (calm()) { setTimeout(() => leave(got), 2800); return; } const mine = P; P.end(id, come => { if (shut) return; if (come) show(ask.length); else away(ask.length, 240); }).then(() => { if (mine === P) leave(got); });
    };
    // The answer goes out while this layer still covers everything. What is built behind it takes a moment, so it fades only then.
    const leave = answer => {
      if (shut) return; shut = true; if (!answer && tried.size) look(Object.fromEntries([...tried].map(k => [k, was[k]]))); others.forEach(e => { e.inert = false; }); done(answer ? { level: got.level, goal: got.goal, theme: got.theme, text: got.text, language: got.language } : null);
      setTimeout(() => { let gone = false; const out = () => { if (gone) return; gone = true; const f = layer.animate([{ opacity: 1 }, { opacity: 0 }], { duration: calm() ? 200 : 480, easing: "ease-out", fill: "forwards" }); layer.style.pointerEvents = "none"; const off = () => { loop.stop(); watch.disconnect(); offTheme(); removeEventListener("keydown", keys, true); P.close(); layer.remove(); }; f.finished.then(off, off); }; requestAnimationFrame(() => requestAnimationFrame(out)); setTimeout(out, 900); }, 250);
    };

    // -- every frame: only what moves --
    const step = ms => {
      clock += ms;
      if (input) { if (input.alone !== undefined) { input.alone += ms; const e = soft(clamp(input.alone / ALONE, 0, 1)); input.s = input.from + (1 - input.from) * e; } else if (input.held) input.s += (input.want - input.s) * (1 - Math.exp(-ms / 34)); else { input.s *= Math.exp(-ms / 170); if (input.s < .004) input = null; } }
      const calmNow = calm(); if (!busy && !calmNow && !input && at < ask.length && (next -= ms) < 0) { turn = (turn + 1) % spots[at].ends.length; spark = { i: turn, s: 0 }; next = 2300; }
      if (spark && (spark.s += ms / 900) >= 1) { if (!busy) kick += 3.2; spark = null; } if (busy) spark = null;
      for (let q = ms; q > 0; q -= 2) { const h = min(2, q), I = input && !busy ? PUSH * input.s : 0; v += (-(v - REST) + I + kick * 4) * h / TAU_M + (calmNow ? 0 : (NL.welcome.lots() - .5) * .16); kick *= Math.exp(-h / 26); if (v >= LEVEL && !busy && input) { const i = input.i; input = { i, s: input.s, sinks: true }; fire(at, i); break; } }
      if (input && input.sinks) { input.s = min(1, input.s + ms / 160); if (flash < .3) input = null; }
      past.push([clock, clamp(v, -78, 34)]); while (past.length && past[0][0] < clock - 2600) past.shift(); flash *= Math.exp(-ms / 210); if (flash < .002) flash = 0;
    };
    const spot_ = (s, x, y, r, a) => { if (a <= .004) return; pen.globalAlpha = min(1, a); pen.drawImage(s, x - r, y - r, 2 * r, 2 * r); };
    // The lights that wait beside the answers, and the one that is on its way.
    const beads = () => {
      if (!spots[at]) return; const a = css(C.a), white = css(C.hot), g = pen;
      spots[at].ends.forEach((_, i) => {
        const on = input && input.i === i; if (busy && !on) return; const s = on ? input.s : 0, way = f => P.arm(at, i, f), [x, y] = way(s), here = i === hot || on, breath = calm() ? 0 : .5 + .5 * sin(clock / 620 + i * 1.9);
        if (on && s > .01) for (let q = 0; q < 6; q++) { const f = s + (1 - s) * ((clock / 520 + q / 6) % 1), [cx, cy] = way(f); spot_(C.core, cx, cy, (3 + 3 * s) * u, .75 * (1 - (f - s) / (1 - s + .001)) * min(1, s * 4)); }
        if (spark && spark.i === i && !input) for (let q = 0; q < 7; q++) { const [cx, cy] = way(soft(clamp(spark.s - q * .016, 0, 1))); spot_(C.core, cx, cy, (6.5 - q * .6) * u, .75 * (1 - q / 7) * sin(PI * min(1, spark.s)) ** .5); }
        if (on && busy) return; const disc = (r, c, k = 1) => { g.globalAlpha = k; g.fillStyle = c; g.beginPath(); g.arc(x, y, r * u, 0, TAU); g.fill(); };
        spot_(C.glow, x, y, (here ? 30 : 21 + 3 * breath) * u, here ? .95 : .6 + .18 * breath); disc(here ? 7.4 : 5.6, a); disc(here ? 3.6 : 2.5, C.dark ? white : "#fff", C.dark ? 1 : .92); if (here && !on) { g.globalAlpha = .55; g.strokeStyle = a; g.lineWidth = 1.2 * u; g.beginPath(); g.arc(x, y, 13 * u, 0, TAU); g.stroke(); }
      }); g.globalAlpha = 1;
    };
    const plot = () => {
      const w = trace.clientWidth, h = trace.clientHeight; if (!w) return; const r = min(2, devicePixelRatio || 1); if (trace.width !== round(w * r)) { trace.width = round(w * r); trace.height = round(h * r); } const g = trace.getContext("2d"); g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); const y = q => 6 + (h - 12) * (1 - (q + 78) / 113), x = q => w - 5 - (clock - q) / 2500 * w;
      g.strokeStyle = css(C.soft, .75); g.lineWidth = 1; g.setLineDash([4, 4]); g.beginPath(); g.moveTo(0, y(LEVEL)); g.lineTo(w, y(LEVEL)); g.stroke(); g.setLineDash([]);
      g.strokeStyle = css(C.a); g.lineWidth = 1.8; g.lineJoin = "round"; g.beginPath(); past.forEach(([q, z], i) => g[i ? "lineTo" : "moveTo"](x(q), y(z))); g.stroke(); const z = past.length ? past[past.length - 1][1] : REST; g.fillStyle = css(C.a); g.beginPath(); g.arc(w - 5, y(z), 3, 0, TAU); g.fill(); g.font = '12.5px "Plex Sans",system-ui,sans-serif'; g.fillStyle = css(C.soft); g.textBaseline = "bottom"; g.textAlign = "left"; g.strokeStyle = css(C.bg); g.lineWidth = 6; g.strokeText(t("threshold"), 0, y(LEVEL) - 3); g.fillText(t("threshold"), 0, y(LEVEL) - 3); const s = `${round(z)} mV`.replace("-", "−"); if (value.textContent !== s) value.textContent = s;
    };
    const frame = ms => { step(ms); const S = { at, charge: clamp((v - REST) / (LEVEL - REST), 0, 1), input, hot, flash, clock, busy }; P.step(ms, S); pen.setTransform(1, 0, 0, 1, 0, 0); pen.globalAlpha = 1; pen.clearRect(0, 0, lights.width, lights.height); pen.setTransform(ratio, 0, 0, ratio, 0, 0); pen.lineCap = pen.lineJoin = "round"; P.draw(pen, S); beads(); if (clock - (plot.last || -99) > 30) { plot.last = clock; plot(); } dirty = false; };
    let idle = 0; const loop = NL.loop(ms => { if (!spots.length || (calm() && !input && !busy && !dirty && ++idle % 6)) return; frame(ms); });

    // -- keys --
    const quiet = e => ["Shift", "Control", "Alt", "Meta"].includes(e.key), keys = e => {
      if (shut) return; if (!quiet(e)) keyed = true; if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); leave(last ? got : null); return; } if (answered()) { if (!quiet(e)) { e.preventDefault(); leave(got); } return; } if (!quiet(e)) { if (!began) soon(); else if (busy) P.hurry(); }
      if (e.key === "Tab") { const all = [...layer.querySelectorAll("button,input")].filter(b => !b.disabled && !b.closest("[inert]") && b.getClientRects().length && getComputedStyle(b).visibility !== "hidden" && (b.type !== "radio" || b.checked)), i = all.indexOf(document.activeElement); if (!all.length) return; e.preventDefault(); all[(i + (e.shiftKey ? -1 : 1) + all.length) % all.length].focus(); return; }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); e.stopPropagation(); return; }
      const rows = panels[at] ? panels[at].rows : [], i = rows.indexOf(document.activeElement), d = { ArrowDown: 1, ArrowUp: -1, ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1 }[e.key]; if (d && document.activeElement.type !== "radio") { e.preventDefault(); if (rows.length) rows[(max(0, i) + (i < 0 ? 0 : d) + rows.length) % rows.length].focus(); }
    };
    addEventListener("keydown", keys, true); layer.addEventListener("click", () => { if (answered()) leave(got); });

    // -- which picture: the deep one, and the flat one as soon as that cannot be --
    const pick = () => { if (!plain) try { P = NL.sight.deep({ host, lost: swap }); } catch (e) { plain = true; console.info(e.message); } if (plain) P = NL.sight.flat({ host }); layer.classList.toggle("deep", !plain); };
    const swap = () => { if (shut || plain) return; plain = true; P.close(); host.replaceChildren(); fitted = ""; pick(); const to = going >= 0 ? going : at; at = to; layout(); if (ending) { P.set(ask.length, got.goal || "learn"); show(ask.length); setTimeout(() => leave(got), 1200); return; } P.set(min(to, ask.length), got.goal || "learn"); if (!began) return; if (to < ask.length) show(to); arrive(to); };

    // -- begin: the first cell comes out of the dark, and then the first words --
    let began = false, wait = 0; const open = () => { if (began || shut) return; began = true; clearTimeout(wait); hello.classList.remove("on"); setTimeout(() => { if (!shut && at === 0) show(0); }, calm() ? 0 : 170); rest(); }, soon = () => { P.hurry(); open(); };
    write(); document.body.append(layer); others.forEach(e => { e.inert = true; }); pick(); const again = NL.later(() => { if (!shut && !busy) { layout(); P.set(at); } else if (!shut) again(); }, 140), watch = new ResizeObserver(() => { if (began) again(); }), offTheme = NL.onTheme(() => { if (began) repaint(); });
    const follow = () => panels.forEach(p => { watch.observe(p.node.firstChild); p.node.addEventListener("scroll", again); });
    layer.focus({ preventScroll: true });
    (document.fonts ? Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 500))]) : Promise.resolve()).then(() => { if (shut) return; layout(); watch.observe(layer); follow(); loop.start(); P.set(0); if (calm()) { open(); return; } hello.classList.add("on"); P.open(); wait = setTimeout(open, 1500); layer.addEventListener("pointerdown", () => { if (!began) soon(); }, { once: true }); });
  });
  NL.welcome.lots = NL.lots(3);
})(globalThis.NL || (globalThis.NL = {}));
