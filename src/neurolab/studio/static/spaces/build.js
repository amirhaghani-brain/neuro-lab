// The Build space: a workbench where the thing you write is alive, other things you can make, and what you made before.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, icon = NL.icon, button = NL.button, S = NL.SPACES.build, SVG = "http://www.w3.org/2000/svg";
  // What the bench offers to begin with, and which one lies there at first, by what you said about yourself.
  const TRY = [["leaky", "One neuron"], ["pair", "Two, joined"], ["hh", "Its channels"], ["gamma", "A rhythm"], ["wave", "A wave"], ["learn", "It learns"]];
  const SAYS = {
    new: "This neuron is alive, and the text on the bench is all it is made of. Pull a number to the side and watch it change.",
    some: "Pull a number, or write another line. It runs while you type.",
    expert: "Neuro runs while you type. Ctrl Enter takes it to the Station.",
  };

  // -- small drawings ----------------------------------------------------------------------------------------------
  const draw = (w, h, marks) => { const s = document.createElementNS(SVG, "svg"); s.setAttribute("viewBox", `0 0 ${w} ${h}`); s.setAttribute("aria-hidden", "true"); s.setAttribute("class", "glyph"); for (const [tag, a, kind = ""] of marks) { const n = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(a)) n.setAttribute(k, v); if (kind) n.setAttribute("class", kind); s.append(n); } return s; };
  const bow = (x1, y1, x2, y2) => ({ d: `M${x1} ${y1}C${(x1 + x2) / 2} ${y1} ${(x1 + x2) / 2} ${y2} ${x2} ${y2}` });
  // A canvas of the examples, as small as a stamp: its real blocks and wires.
  const stamp = flow => {
    const X = flow.blocks.map(b => b.at[0]), Y = [...new Set(flow.blocks.map(b => b.at[1]))].sort((a, b) => a - b), W = 76, H = 48, bw = 12, x0 = Math.min(...X), mid = (Y[0] + Y[Y.length - 1]) / 2, kx = (W - bw - 2) / Math.max(1, Math.max(...X) - x0), ky = Math.min(kx * 1.5, (H - 6) / Math.max(1, Y[Y.length - 1] - Y[0])), bh = NL.clamp(ky * Math.min(200, ...Y.slice(1).map((y, i) => y - Y[i])) * .62, 2.6, 7), at = b => [1 + (b.at[0] - x0) * kx, H / 2 - bh / 2 + (b.at[1] - mid) * ky], of = id => flow.blocks.find(b => b.id === id);
    return draw(W, H, [...flow.wires.filter(w => of(w.from[0]) && of(w.to[0])).map(w => { const [a, b] = at(of(w.from[0])), [c, d] = at(of(w.to[0])); return ["path", bow(a + bw, b + bh / 2, c, d + bh / 2), "thin"]; }), ...flow.blocks.map(b => { const [x, y] = at(b); return ["rect", { x, y, width: bw, height: bh, rx: Math.min(2, bh / 3) }, bh < 5 ? "solid fine" : "solid"]; })]);
  };
  const BLOCKS = () => draw(76, 48, [["path", bow(19, 12, 32, 24), "thin"], ["path", bow(19, 36, 32, 24), "thin"], ["path", bow(45, 24, 58, 24), "thin"], ...[[6, 8], [6, 32], [32, 20], [58, 20]].map(([x, y]) => ["rect", { x, y, width: 13, height: 8, rx: 2 }, "solid"])]);
  const BRAIN = () => { const dots = []; for (const side of [-1, 1]) for (let i = 0; i < 19; i++) { const r = Math.sqrt((i + .5) / 19), a = i * 2.39996; dots.push([38 + side * (12.5 + r * 10.5 * Math.cos(a)), 24 + r * 20 * Math.sin(a), i]); } return draw(76, 48, [["path", { d: "M36.500 3.500C24 1 13 10 13 24.500S24 47 36.500 44.500z M39.500 3.500C52 1 63 10 63 24.500S52 47 39.500 44.500z" }, "line"], ...dots.map(([cx, cy, i]) => ["circle", { cx, cy, r: i % 5 ? 1.2 : 2 }, i % 5 ? "dot" : "lit"])]); };
  const RING = () => { const at = i => { const a = i / 14 * 2 * Math.PI; return [38 + 21 * Math.cos(a), 24 + 21 * Math.sin(a)]; }, marks = []; for (let i = 0; i < 14; i++) for (const d of [3, 5, i % 3 ? 0 : 6]) if (d) { const [a, b] = at(i), [c, e] = at((i + d) % 14); marks.push(["path", { d: `M${a} ${b}Q38 24 ${c} ${e}` }, "thin faint"]); } for (let i = 0; i < 14; i++) { const [cx, cy] = at(i); marks.push(["circle", { cx, cy, r: 2.2 }, "solid"]); } return draw(76, 48, marks); };
  const TOOL = () => draw(76, 48, [["rect", { x: 9, y: 4, width: 58, height: 40, rx: 4 }, "line"], ["path", { d: "M16 13h16M16 20h11" }, "line"], ["path", { d: "M16 33l8-4 7 5 8-12 7 9 6-5 8 2" }, "live"], ["circle", { cx: 58, cy: 13, r: 3 }, "solid"]]);
  const TONGUES = () => { const s = draw(76, 48, [["path", { d: "M15 24h12M27 24C40 24 38 8 51 8M27 24h24M27 24C40 24 38 40 51 40" }, "thin"], ["circle", { cx: 12, cy: 24, r: 4 }, "solid"], ["path", { d: "M55 8h12M55 24h9M55 40h14" }, "line"]]); return s; };

  // -- things you made -------------------------------------------------------------------------------------------------
  const SORT = p => /\.flow$/i.test(p) ? ["canvas", "Canvas", "group"] : /\.py$/i.test(p) ? ["program", "Python", "script"] : /\.toml$/i.test(p) ? ["model", "Model", "neuron"] : ["program", "Neuro", "equation"];
  // A .toml can also be the recipe of a brain. No other space plays with that, so it is not a model.
  const thing = f => { const [sort] = SORT(f.path), kind = sort === "model" && f.what && f.what !== "neuron" ? "recipe" : sort; return { kind, title: f.name, path: f.path, ...(kind === "model" ? { id: f.name.replace(/\.toml$/i, "") } : {}) }; };
  const row = (f, ctx) => {
    const [kind, name, sign] = SORT(f.path), page = kind === "canvas" ? "canvas" : "station", go = how => ctx.open(page, { path: f.path }, how), more = button("", e => NL.menu(e.currentTarget, [{ name: t("Open"), icon: sign, go: () => go() }, { name: t("Open beside"), icon: "right", go: () => go({ beside: true, fresh: true }) }, page === "station" && !/\.py$/i.test(f.path) ? { name: t("Export"), note: "Rust, C#, C, Julia, MATLAB, NEURON", icon: "out", go: async () => { try { const r = await NL.ask("/api/file?path=" + encodeURIComponent(f.path)); ctx.open("export", { text: r.text, name: f.name }); } catch (e) { NL.trouble(e); } } } : null, ...(rows => rows.length ? ["-", ...rows] : [])(NL.handRows(thing(f), "build"))]), { icon: "more", title: t("More about {0}", f.name), kind: "quiet" });
    const open = el("button", { type: "button", class: "file", onclick: e => go(e.ctrlKey || e.metaKey ? { beside: true, fresh: true } : {}) }, icon(sign), el("b", { class: "mono" }, f.name), el("small", {}, t(name)), el("small", { class: "when" }, NL.kept.ago(f.time * 1000)));
    return el("li", {}, NL.carry(open, () => thing(f)), more);
  };

  // -- the picture ----------------------------------------------------------------------------------------------------
  const ring = L => !!L && L.cells > 14 && L.net.paths.some(q => q.row.near);
  // Everything is in sight, with room for the words below. A ring lies flat and comes near at its front, so it is seen from farther away and more from above.
  const whole = bench => {
    const stage = bench.stage, build = stage.build.bind(stage), seat = jump => { const s = stage.scene, L = stage.live; if (!s || !s.things || !s.things.length || !L) return; const g = s.frame(ring(L) ? 1.42 : 1.26); s.show_({ ...g, z: g.z - g.dist * .025, yaw: .5, pitch: ring(L) ? .62 : L.cells > 14 ? .38 : .1 }, jump); };
    stage.home = jump => seat(jump); stage.build = (...a) => { build(...a); const s = stage.scene; if (s && s.things) { s.target = NL.complexity(bench.program); seat(false); } };
  };

  // -- a slow computer ------------------------------------------------------------------------------------------------
  // The picture is the only heavy thing here. The first second tells how long one takes. If it is too long, the picture
  // gets a quarter of the points and comes less often, it is there at once and does not grow, and it waits while you type
  // or scroll. The voltage and the numbers go on at every frame.
  let cost = 0; const SLOW = 30;
  const easy = (bench, page) => {
    const stage = bench.stage, draw = stage.frame.bind(stage); let owed = 0, last = 0, at = 0, still = 0, drew = false, tried = 0, seen = [], jumped = null; stage.before = null;
    const rest = () => { still = performance.now() + 380; }; for (const e of ["keydown", "wheel", "scroll", "pointerdown"]) page.addEventListener(e, rest, { capture: true, passive: true });
    stage.frame = (dt, now) => {
      bench.frame(dt); owed += dt; const s = stage.scene, gap = now - at; at = now; if (!s) return;
      // How long the page stood still after a picture. The first ones also build the programs of the card, so they do not count.
      if (drew && gap < 3000 && ++tried > 4) { seen.push(gap); if (seen.length >= (gap > 120 ? 3 : 14)) { const mid = seen.sort((a, b) => a - b)[seen.length >> 1]; if (cost || mid > SLOW) cost = Math.max(18, mid); seen = []; } } drew = false;
      if (cost) { if (s.quality > .5) s.quality = .5; if (jumped !== s && s.things && s.things.length) { jumped = s; s.grown = s.target; stage.home(true); } if (now < still || now - last < cost * 3.5) return; }
      last = now; const was = stage.sent; draw(Math.min(.05, owed), now); owed = 0; drew = stage.sent !== was && !!stage.sent;
    };
  };

  // -- the start ---------------------------------------------------------------------------------------------------------
  S.start = (host, params, ctx) => {
    const of = id => NL.examples.find(x => x.id === id), says = () => t(SAYS[NL.level()] || SAYS.some); let picked = params.example || "", now = picked || NL.firstProgram(), shut = false, turn = 0, last = 0;
    const box = el("div", { class: "scroll start build" }), sight = el("div", { class: "sight" }), rates = el("div", { class: "rates" }), trace = el("div", { class: "trace" });
    const editor = new NL.Editor({ text: params.text ?? of(now).text, lang: "neuro", label: t("Program"), onChange: () => { soon(); ctx.keep(); }, onRun: () => station(), onDrag: (n, v) => { const L = bench.live; if (L) for (const p of n.paths) try { L.net.set(p, v * (n.factor ?? 1)); } catch { /* it is built again once the number is let go */ } } });
    const bench = new NL.Bench({ charts: [], clock: false, small: true, onFrame: L => { volt.draw(); beat(L); } }), volt = NL.voltChart(() => bench.live); sight.append(bench.host, rates); trace.append(volt.host); easy(bench, box); whole(bench);
    // Over the picture the wheel moves the page, not the camera.
    sight.addEventListener("wheel", e => e.stopImmediatePropagation(), { capture: true, passive: true });
    const beat = L => { const at = performance.now(); if (at - last < 260) return; last = at; const n = L.cells, some = Math.min(n, 3), hz = i => NL.num(L.hz(i, 1, 1000), 2); if (n <= 3) rates.replaceChildren(...Array.from({ length: some }, (_, i) => el("span", { css: { "--own": `var(--${NL.hueOf(i)})` } }, el("b", {}, L.name(i)), " ", t("{0} spikes per second", hz(i))))); else { let sum = 0; for (let i = 0; i < n; i++) sum += L.hz(i, 1, 1000); rates.replaceChildren(el("span", {}, el("b", {}, String(n)), " ", t("neurons, {0} spikes per second each", NL.num(sum / n, 2)))); } };
    // The trace does not begin empty (but nobody should miss how a wave begins): a third of its window has passed already, or as much of it as fits into 40 ms of work.
    const ahead = L => ring(L) || L.run(L.window * .34, () => {}, 40);
    const compile = async (fresh = false) => {
      const mine = ++turn; let r; try { r = await NL.ask("/api/neuro", { text: editor.text }); } catch (e) { NL.trouble(e); return; } if (mine !== turn || shut) return; if (r.error) { editor.fail(r.error.line, r.error.message); return; }
      editor.fail(0); await NL.needs(r.program); if (mine !== turn || shut) return; editor.numbers = r.program.numbers || []; if (fresh) { const st = bench.stage; bench.pace = 0; st.mark = ""; st.cellsWere = 0; if (st.scene) { st.scene.close(); st.scene.canvas.remove(); st.scene = null; st.untag(); } } try { bench.run(r.program, { keep: !fresh }); ahead(bench.live); } catch (e) { editor.fail(0, e.message); }
    }, soon = NL.later(() => compile(), 260);
    const station = () => ctx.open("station", { text: editor.text, name: `${now}.neuro` }, { fresh: true });
    const tries = NL.segment({ label: t("Begin with"), quiet: true, options: TRY.map(([id, name]) => [id, t(name)]), value: now, onChange: id => { picked = now = id; editor.set(of(id).text, "neuro"); compile(true); ctx.keep(); } });
    const about = el("p", {}, says()), making = el("div", { class: "making" }, el("header", {}, el("h1", {}, t("What do you want to build?")), about), tries.host, editor.host, el("div", { class: "takeit" }, button(t("Open it in the Station"), station, { icon: "network", kind: "main big" }), el("span", {}, t("Your changes come along."))));

    // Five other things.
    const blocks = el("span", { class: "pic" }, BLOCKS()); NL.flowKinds().then(({ examples }) => { const x = examples.find(q => q.id === "digits") || examples[0]; if (x && x.blocks && !shut) blocks.replaceChildren(stamp(x)); }, () => {});
    const WAYS = [
      [blocks, "Connect blocks", "Data, neurons and networks that learn, joined by wires", () => ctx.open("canvas", {})],
      [BRAIN(), "Program the living brain", "Stimulate, listen and react, in a few lines of Python", () => ctx.open("station", { example: "py-brain" }, { fresh: true })],
      [RING(), "Change a real wiring", "Open a connectome, take neurons out, and see what still works", () => ctx.open("connectome")],
      [TOOL(), "Make a tool of your own", "One Python function becomes a tool with a form and a report", () => ctx.open("extend")],
      [TONGUES(), "Take it to another language", "Rust, C#, C, Julia, MATLAB, NEURON and more", () => ctx.open("export", { text: editor.text, name: `${now}.neuro` })],
    ];
    const ways = el("section", {}, el("h2", {}, t("Or make something else")), el("ul", { class: "makes" }, WAYS.map(([pic, name, note, go]) => el("li", {}, el("button", { type: "button", onclick: go }, pic.classList.contains("pic") ? pic : el("span", { class: "pic" }, pic), el("span", { class: "words" }, el("b", {}, t(name)), el("small", {}, t(note))), icon("go"))))));

    // What you made before, the newest first.
    const pick = el("input", { type: "file", multiple: true, hidden: true, accept: ".neuro,.py,.toml,.flow,.nml,.xml,.ode,.neuropack", onchange: () => { NL.take([...pick.files]); pick.value = ""; } }), list = el("ul", { class: "files" }), all = el("div", { class: "allof" }); let many = 6;
    const mine = el("section", { class: "mine" }, el("header", {}, el("h2", {}, t("Your files")), button(t("Bring one"), () => pick.click(), { icon: "plus", kind: "quiet", title: t("A program, a canvas, or a model from NeuroML or XPPAUT") }), pick), list, all);
    const fill = () => NL.kept.files().then(f => { if (shut) return; const own = [...(f.flows || []), ...f.programs, ...f.scripts, ...f.models].sort((a, b) => b.time - a.time); list.replaceChildren(...(own.length ? own.slice(0, many).map(q => row(q, ctx)) : [el("li", { class: "nothing" }, t("What you save in the Station or on the canvas stands here."))])); all.replaceChildren(...(own.length > many ? [button(t("All {0} files", own.length), () => { many = 400; fill(); }, { kind: "quiet" })] : [])); }, () => {}); fill(); // Another level: other words, and another first program if you have not chosen or changed one.
    const other = () => { about.textContent = says(); if (picked || editor.text !== of(now).text) return; now = NL.firstProgram(); tries.set(now); editor.set(of(now).text, "neuro"); compile(true); };
    const offs = [NL.on("files", fill), NL.on("you", other)];

    box.append(el("div", { class: "workbench" }, making, sight, trace), el("div", { class: "below" }, ways, mine)); host.append(box); compile(true);
    return { show: on => bench.show(on), close: () => { shut = true; bench.close(); volt.close(); offs.forEach(f => f()); }, params: () => { const own = editor.text !== of(now).text; return { ...(picked || own ? { example: now } : {}), ...(own ? { text: editor.text } : {}) }; }, bench, editor };
  };

  // -- what comes from the other spaces -----------------------------------------------------------------------------------
  // The places a project leads to at its end. The first one that belongs here is what you can go on building.
  const onward = id => { const L = (NL.lessons || []).find(q => q.id === id); for (const [, go] of (L && L.go) || []) { let at = null; try { go({ ctx: { open: (page, params, how) => { at = [page, params, how]; } } }); } catch { /* it needs the project itself */ } if (at && ["station", "canvas"].includes(at[0])) return at; } return null; };
  S.takes = {
    model: { say: "Open its equations", go: async x => { const m = await NL.model(x.id); NL.open("station", m.neuro ? { text: m.neuro, name: `${m.id}.neuro` } : { text: m.file, name: `${m.id}.toml` }, { fresh: true, space: "build" }); } },
    program: { say: "Open it in the Station", go: x => NL.open("station", x.path ? { path: x.path } : { text: x.text, name: x.name }, { fresh: !x.path }) },
    canvas: { say: "Open it on the canvas", go: x => NL.open("canvas", { path: x.path }) },
    recording: { say: "Begin a canvas with it", go: x => { const rows = /\.(csv|tsv|txt)$/i.test(x.path); NL.open("canvas", { flow: { flow: 1, title: x.title || "", blocks: [{ id: "b1", kind: rows ? "table" : "recording", at: [80, 120], set: rows ? { file: x.path } : { from: x.path } }], wires: [] }, name: `${(x.title || "recording").replace(/\.\w+$/, "").replace(/[^\w-]+/g, "-")}.flow`, dirty: true }, { fresh: true }); } },
    result: { say: "Take its model to another language", when: x => ["cell", "circuit"].includes(x.sort), go: x => NL.open("export", { run: x.id }) },
    project: { say: "Go on building from it", when: x => !!onward(x.id), go: x => { const [page, params, how] = onward(x.id); NL.open(page, params, { fresh: true, ...how }); } },
  };
})(globalThis.NL || (globalThis.NL = {}));
