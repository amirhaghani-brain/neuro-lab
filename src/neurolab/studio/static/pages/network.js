// Your network: one neuron for every project you finished, every recording and the answers it gave, and every model or canvas you
// made. A neuron is the way back to its thing. Only the projects that are still to come are drawn without one, and faintly.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, button = NL.button, { max, min, abs, PI } = Math, ANSWERS = 24, MOST = 40, FLY = 860, calm = () => NL.calm.matches;
  const hit = (a, b, d = 0) => a[0] - d < b[2] && a[2] + d > b[0] && a[1] - d < b[3] && a[3] + d > b[1];

  // -- what there is ----------------------------------------------------------------------------------------------------
  const words = text => (text || "").match(/"[^"]*"|'[^']*'|\S+/g)?.map(w => w.replace(/^(["'])(.*)\1$/, "$2")) || [], last = path => path.split("/").pop(), many = (n, one, more) => n === 1 ? t(one) : t(more, n), stamp = x => new Date(x).getTime() || 0;
  // The recording that a command is about: a file of yours, a practice recording, or what stands where a recording is asked for.
  // A result of today also says itself what it was made from. That goes first.
  const madeOf = r => (r.inputs || []).map(q => q.replace(/^results\//, ""));
  const recordingOf = (r, mine) => {
    const w = words(r.command).slice(1), clean = w.map(q => q.replace(/^\.\//, "")), said = madeOf(r), own = mine.find(f => said.includes(f.path)) || mine.find(f => clean.some(q => q === f.path || q.endsWith("/" + f.path))) || (r.source ? mine.find(f => f.name === r.source) : null); if (own) return own.path;
    const free = clean.filter((q, i) => !q.startsWith("-") && !(i && clean[i - 1].startsWith("-"))), asked = { analyze: 2, sort: 1, decode: 1, fit: 1, check: 1 }[free[0]]; return clean.find(q => q.startsWith("practice/")) || (r.kind === "analysis" || r.kind === "fit" ? asked && free[asked] || null : null);
  };
  const gather = async () => {
    const [files, runs, models] = await Promise.all([NL.kept.files(), NL.kept.runs(), NL.models().catch(() => [])]), mine = files.recordings || [], old = [...runs].sort((a, b) => stamp(a.when) - stamp(b.when)), recs = new Map(), made = new Map(), loose = [], S = NL.SPACES.work;
    for (const f of mine) recs.set(f.path, { id: f.path, title: f.name, what: t("Recording"), when: f.time * 1000, first: f.time * 1000, answers: [], open: ctx => ctx.open("home", { file: f.path }, { space: "work" }) });
    for (const [list, what, page] of [[files.models, "Model", "station"], [files.programs, "Model", "station"], [files.flows, "Canvas", "canvas"], [files.scripts, "Script", "station"]]) for (const f of list || []) made.set(f.path, { id: f.path, title: f.name, what: t(what), sort: what, when: f.time * 1000, first: f.time * 1000, answers: [], open: ctx => ctx.open(page, { path: f.path }) });
    // An answer about an earlier answer ("last", or its name) stands beside that one.
    const home = new Map(); let before = null; const under = (q, answer) => { if (q) q.answers.push(answer); else loose.push(answer); home.set(answer.id, before = q); };
    for (const r of old) {
      const at = stamp(r.when), answer = { id: r.id, title: r.title, what: t("Answer"), when: at, say: r.summary, open: ctx => ctx.open("run", { id: r.id }, { space: "work" }) }, path = madeOf(r).find(q => home.has(q)) || recordingOf(r, mine), about = path === "last" ? before : home.get(path); if (path === "last" || home.has(path) || /^\d{4}-\d\d-\d\d_\d{6}_[\w-]*$/.test(path)) { under(about, answer); if (about) about.when = max(about.when, at); continue; }
      if (path) { if (!recs.has(path)) recs.set(path, { id: path, title: S.nameOf ? S.nameOf(path) : last(path), what: t("Recording"), when: at, first: at, answers: [], open: ctx => ctx.open("home", { file: path }, { space: "work" }) }); const q = recs.get(path); under(q, answer); q.first = min(q.first, at); q.when = max(q.when, at); continue; }
      // A simulation belongs to your file, if its command names one, or to the model that it ran.
      const w = words(r.command), own = [...made.values()].find(m => w.some(q => q === m.id || q.endsWith("/" + m.id))) || [...made.values()].find(m => r.model && m.title.replace(/\.\w+$/, "") === r.model), known = !own && r.model ? models.find(m => m.id === r.model) : null, key = own ? own.id : known ? `model ${known.id}` : null; if (!key) { under(null, answer); continue; }
      if (!made.has(key)) made.set(key, { id: key, title: known.name, what: t("Model"), sort: "Model", when: at, first: at, answers: [], open: ctx => ctx.open("models", { model: known.id }) }); under(made.get(key), answer);
    }
    const byAge = m => [...m.values()].sort((a, b) => a.first - b.first), lessons = NL.projectRows().map(L => { const P = NL.lessons.find(q => q.id === L.id); return { ...L, title: `${L.number} ${L.title}`, what: t("Project {0}", L.number), when: L.share >= 1 ? L.when : 0, say: t(P.title), open: ctx => ctx.open("learn", { lesson: L.id, ...(L.there ? { step: NL.learning.openOf(P)[0] ?? 0 } : {}) }) }; });
    return { lessons, works: byAge(recs), builds: byAge(made), loose, answers: runs.length };
  };
  // The line that says what the network holds.
  const holds = d => { const n = s => d.builds.filter(b => b.sort === s).length; return [[d.lessons.filter(L => L.share >= 1).length, "1 project", "{0} projects"], [d.works.length, "1 recording", "{0} recordings"], [d.answers, "1 answer", "{0} answers"], [n("Model"), "1 model", "{0} models"], [n("Canvas"), "1 canvas", "{0} canvases"], [n("Script"), "1 script", "{0} scripts"]].filter(q => q[0]).map(q => many(...q)).join(", "); };

  NL.pages.network = {
    name: "Your network", short: "Network", icon: "network", about: "Everything you did, as neurons that lead back to it", one: true,
    open(host, params, ctx) {
      const canvas = el("canvas", { "aria-hidden": "true" }), tags = el("div", { class: "tags" }), card = el("div", { class: "netcard" }), pin = el("div", { class: "pin" }, card), line = el("p", { role: "status" }), hint = el("p", { class: "grows" }), head = el("header", {}, el("h1", {}, t("Your network")), line, hint), list = el("nav", { class: "netlist hidden", "aria-label": t("Your network") });
      const home = button("", () => overview(), { icon: "fit", title: t("See all of it"), kind: "" }), asList = button(t("As a list"), () => { listed = !listed; seeList(); lay(); overview(); }, { icon: "compare", pressed: false }), foot = el("div", { class: "netfoot" }, home, asList), box = el("div", { class: "net" }, canvas, tags, pin, head, list, foot); host.append(box); home.hidden = true;
      let w = null, data = null, rows = [], cells = null, names = [], offs = [], every = null, over = null, on = true, shut = false, listed = false, size = "", flat = false;
      const seeList = () => { list.classList.toggle("hidden", !listed && !flat); box.classList.toggle("listed", listed && !flat); asList.setAttribute("aria-pressed", String(listed)); };
      const plain = () => { flat = true; if (w) { w.close(); w = null; } box.classList.add("flat"); canvas.remove(); tags.remove(); pin.remove(); foot.remove(); seeList(); };
      try { w = new NL.World(canvas, { dust: 180 }); canvas.addEventListener("nolight", () => { if (!shut) plain(); }); } catch (e) { console.info(e.message); plain(); }

      // -- the picture --
      const thing = r => r.of || { title: t("You"), what: t("Where it begins"), open: c => c.open("settings") }, go = r => { if (r) thing(r).open(ctx); }, station = r => r.size > .8;
      const overview = (ms = FLY) => { if (!w || !cells) return; home.hidden = true; over = null; if (every) fly(every, ms); };
      const fly = (v, ms = FLY) => { if (!ms) return w.view(v); if (calm()) { canvas.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 90, fill: "forwards" }).onfinish = () => { w.view(v); canvas.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 130, fill: "forwards" }); }; return; } w.turnTo(v, ms); };
      const point = (r, finger = false) => { const key = r ? r.key : null; pin.classList.toggle("finger", finger && !!r); if (over === key) return; over = key; canvas.style.cursor = r ? "pointer" : ""; if (r) { const q = thing(r), when = q.when ? NL.kept.ago(q.when) : ""; card.replaceChildren(el("b", {}, el("bdi", {}, q.title)), el("small", {}, [q.what, r.done && r.branch === "learn" ? t("done") : r.next ? t("next") : r.branch === "learn" && !r.done ? r.there ? t("tasks are still open") : t("still to come") : "", when].filter(Boolean).join(", ")), ...(q.say && q.say !== q.title ? [el("p", {}, el("bdi", {}, q.say))] : []), ...(finger ? [el("small", { class: "twice" }, t("Tap again to open it"))] : [])); } w.wake(); };
      // A finger cannot point. So the first tap shows the card, and the second one, on the neuron, its name or its card, opens it.
      let tapped = null; const tap = r => { if (r && tapped !== r.key) { tapped = r.key; point(r, true); return; } tapped = null; point(null); if (r) go(r); }; card.addEventListener("click", () => tap(rows.find(r => r.key === over)));
      // Names of what the network stands on. The answers are too many for that: they say their name when you point at them.
      const label = () => {
        const M = w.shot, W = canvas.clientWidth, H = canvas.clientHeight, px = H * M.f / 2, held = [seenHead], c0 = over && cells.get(over); if (c0) { const [x, y, z] = w.project(c0.at, M), a = card.offsetWidth, h = card.offsetHeight, r = px * c0.size * 1.3 / max(1, z) + 8, up = y + r + h > H - 6, dx = max(8 - x + a / 2, 0) || min(W - 8 - x - a / 2, 0); pin.style.setProperty("--dx", `${dx}px`); pin.style.setProperty("--dy", `${up ? -r - h : r}px`); held.push([x + dx - a / 2, up ? y - r - h : y + r, x + dx + a / 2, up ? y - r : y + r + h], [x - 22, y - r - 4, x + 22, y + r]); } // The neuron itself stays free, so that no other name slips under the finger.
        pin.classList.toggle("on", !!c0);
        // A name gives way to a nearer or newer one, and to the body of another cell.
        const bodies = names.filter(n => n.c.row).map(n => { const [x, y] = w.project(n.c.at, M); return [n, [x - 6, y - 6, x + 6, y + 6]]; });
        for (const n of names) { const c = n.c, [x, y, z] = w.project(c.at, M), r = px * c.size * 1.25 / max(1, z), dx = max(8 - x + n.a / 2, 0) || min(W - 8 - x - n.a / 2, 0), b = [x + dx - n.a / 2, y + r, x + dx + n.a / 2, y + r + n.h], ok = z > M.d * .3 && abs(dx) < n.a * .4 && b[1] > 2 && b[3] < H - 2 && n.r.key !== over && !held.some(q => hit(q, b, 8)) && !bodies.some(([m, q]) => m !== n && hit(q, b)); if (ok) held.push(b); n.node.style.setProperty("--dx", `${dx.toFixed(1)}px`); n.node.style.setProperty("--see", ok ? (1 - .34 * max(0, min(1, (z / M.d - 1) / 1.4))).toFixed(2) : 0); n.node.classList.toggle("gone", !ok); }
      };
      let seenHead = [0, 0, 0, 0];
      const lay = () => {
        if (!w || !cells || !canvas.clientWidth) return; const W = canvas.clientWidth, H = canvas.clientHeight, a = box.getBoundingClientRect(), q = head.getBoundingClientRect(), side = listed && W > 700 ? list.offsetWidth : 0, rtl = getComputedStyle(box).direction === "rtl", top = q.bottom - a.top; seenHead = [q.left - a.left - 8, 0, q.right - a.left + 12, top + 6];
        // Where the page is wide, the network may also stand beside the title. Where it is low, as on a phone on its side, it has to.
        const m = min(124, W * .13), low = H < 440 && W > H * 1.3, wide = !low && W - q.width > 760, beside = low ? min(q.width + 30, W * .5) : m, bb = [(rtl ? side + m : beside), low ? 36 : wide ? H * .15 : top + 34, W - (rtl ? beside : side + m), H - (low ? 60 : wide ? 100 : 104)], main = rows.filter(station); every = main.length > 1 ? NL.grove.best(w, main, bb, { least: 90, blur: .3, pitches: H > W * 1.15 ? [-1.38, -1.25] : [-.95, -.8, -.65], ways: 8, towards: [H > W * 1.15 ? 0 : rtl ? -PI / 2 : PI / 2, .42] }) : { at: [0, 0, 0], yaw: .4, pitch: -.3, dist: 90, shift: [0, 0], roll: 0, blur: .4 };
        for (const n of names) { n.a = n.node.firstChild.offsetWidth; n.h = n.node.firstChild.offsetHeight; }
      };
      const show = d => {
        const first = !data, since = NL.desk.network || 0, cut = q => ({ ...q, all: q.answers.length, answers: q.answers.slice(-ANSWERS) }); data = d;
        const works = d.works.slice(-MOST).map(cut), builds = d.builds.slice(-MOST).map(cut), loose = d.loose.slice(-ANSWERS); rows = NL.grove.plan({ lessons: d.lessons, works, builds, loose }); line.textContent = holds(d); line.hidden = !line.textContent;
        hint.textContent = !line.textContent ? t("One cell, you. A neuron grows here for every project you finish, every recording you ask something, and every model you keep.") : !d.works.length ? t("A recording and its answers grow here as well, once you ask one something.") : !d.builds.length ? t("A model or a canvas that you keep grows here as well.") : ""; hint.hidden = !hint.textContent; fill({ works, builds, loose });
        if (w) {
          const put = NL.grove.put(w, rows, { faint: .74, young: .5 }); cells = put.cells; offs.forEach(f => f()); names = rows.filter(r => station(r) && r.key !== "you").map(r => { const q = r.of, more = q.all > ANSWERS ? el("button", { type: "button", tabindex: -1, class: "more", onclick: () => ctx.open("results", { find: last(q.id) }, { space: "work" }) }, t("and {0} more", q.all - ANSWERS)) : null, node = el("div", { class: "tag" }, el("div", {}, el("button", { type: "button", tabindex: -1, dir: "auto", onclick: e => e.pointerType === "touch" ? tap(r) : go(r), onpointerenter: e => { if (e.pointerType === "mouse") point(r); }, onpointerleave: e => { if (e.pointerType === "mouse") point(null); } }, r.title), more)); return { r, c: cells.get(r.key), node }; });
          // What is done comes before what is to come, and the newest first.
          names.sort((a, b) => (b.r.done || b.r.next) - (a.r.done || a.r.next) || (b.r.of.when || 0) - (a.r.of.when || 0)); // Where the three branches leave you, the names of their spaces.
          names.unshift({ r: rows[0], c: cells.get("you"), node: el("div", { class: "tag" }, el("div", {}, el("span", {}, t("You")))) }); for (const [id, S] of Object.entries(NL.SPACES)) { const c = [...cells.values()].find(q => q.way && q.way.from === cells.get("you") && q.row.branch === id && station(q.row)); if (c) names.push({ r: { key: `branch ${id}` }, c: { at: w.along(c.way, .5)[0], size: .3 }, node: el("div", { class: "tag branch" }, el("div", {}, el("span", {}, t(S.name)))) }); }
          tags.replaceChildren(...names.map(n => n.node)); offs = names.map(n => w.label(n.node, () => n.c.at, { up: -1.25 * n.c.size })); // From far away a body is a few pixels small. A light in it keeps it in sight.
          const lit = rows.filter(r => r.done).map(r => ({ c: cells.get(r.key), size: r.size, at: r.at, k: 0, r: 1 })); w.lights = lit; w.tick = () => { for (const l of lit) { l.r = max(1.7, w.now.dist * .0135) * l.size; l.k = .62 * l.c.grow; } }; offs.push(w.label(pin, () => over && cells.get(over) ? cells.get(over).at : null)); w.after = label; lay(); if (first || home.hidden) enter(first, since); w.wake();
        }
        if (on) NL.keep({ network: Date.now() });
      };
      // The first look: the camera draws back until all of it is there, and what came since your last visit grows.
      const enter = (first, since) => {
        const fresh = rows.filter(r => r.done && r.of && r.of.when > since && since && cells.get(r.key).way && r.branch).slice(-60); if (calm() || document.hidden || !on || !first && !fresh.length) return w.view(every);
        if (first) { w.view({ ...every, dist: every.dist * .7, yaw: every.yaw - .22 }); w.turnTo(every, 1300); } const you = cells.get("you"); w.fire(you, { ms: 1100, links: w.links.filter(l => l.from === you && !fresh.some(r => cells.get(r.key).way === l)) });
        const step = min(140, 1500 / max(1, fresh.length)); fresh.forEach((r, k) => { const c = cells.get(r.key), l = c.way; c.grow = l.grow = 0; w.move(500 + k * step + 700, x => { const u = max(0, (x * (1200 + k * step) - 500 - k * step) / 700); l.grow = min(1, u * 1.5); c.grow = max(0, (u - .4) / .6); c.flash = u < 1 ? .6 * c.grow : 0; for (const q of c.ideas) if (q.on) q.grow = c.grow; }, x => x); });
      };

      // -- the same as a list: for a reader, for the keyboard, and for everybody who asks for it --
      let items = [], at = 0;
      const item = (key, q, more = "") => { const b = el("button", { type: "button", tabindex: -1, onclick: () => q.open(ctx), onfocus: e => { at = items.indexOf(b); items.forEach(x => { x.tabIndex = x === b ? 0 : -1; }); if (w && cells && e.target.matches(":focus-visible")) visit(key); } }, el("b", {}, el("bdi", {}, q.title)), el("small", {}, [q.what === q.title ? "" : q.what, q.when ? NL.kept.ago(q.when) : "", more].filter(Boolean).join(", "))); items.push(b); return b; };
      const fill = ({ works, builds, loose }) => {
        const was = document.activeElement && list.contains(document.activeElement) ? at : -1; items = []; const answers = q => q.answers.length ? el("ul", {}, [...q.answers].reverse().map(a => el("li", {}, item(`answer/${a.id}`, a))), q.all > ANSWERS ? el("li", {}, (b => { items.push(b); return b; })(el("button", { type: "button", tabindex: -1, onclick: () => ctx.open("results", { find: last(q.id) }, { space: "work" }) }, t("and {0} more", q.all - ANSWERS)))) : null) : null, group = (name, li) => li.length ? [el("h2", {}, name), el("ul", {}, li)] : [];
        list.replaceChildren(...group(t("Projects"), data.lessons.map(L => el("li", {}, item(`learn/${L.id}`, L, L.share >= 1 ? t("done") : L.next ? t("next") : L.there ? t("tasks are still open") : t("still to come"))))), ...group(t("Recordings"), [...works].reverse().map(q => el("li", {}, item(`work/${q.id}`, q, q.all ? many(q.all, "1 answer", "{0} answers") : ""), answers(q)))), ...group(t("Models and canvases"), [...builds].reverse().map(q => el("li", {}, item(`build/${q.id}`, q), answers(q)))), ...group(t("Other answers"), [...loose].reverse().map(a => el("li", {}, item(`answer/${a.id}`, a))))); at = min(max(0, was), items.length - 1); if (items[at]) { items[at].tabIndex = 0; if (was >= 0) items[at].focus({ preventScroll: true }); }
      };
      // The keyboard walks from neuron to neuron, and the camera goes along.
      const visit = key => { const r = rows.find(q => q.key === key); if (!r) return; point(r); home.hidden = false; fly({ at: r.at, dist: max(70, min(every.dist, station(r) ? 130 : 90)), yaw: every.yaw, pitch: every.pitch, shift: every.shift.map(x => x * .5), blur: .5 }, 620); };
      list.addEventListener("keydown", e => { const rtl = getComputedStyle(box).direction === "rtl" ? -1 : 1, d = { ArrowDown: 1, ArrowUp: -1, ArrowRight: rtl, ArrowLeft: -rtl }[e.key], to = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : d ? at + d : null; if (e.key === "Escape") { overview(); return; } if (to === null || !items[to]) return; e.preventDefault(); items[to].focus(); if (listed) items[to].scrollIntoView({ block: "nearest" }); }); list.addEventListener("focusout", e => { if (!list.contains(e.relatedTarget)) point(null); });

      // -- hands, and when it rests --
      const rowOf = c => c && c.row && (c.row.of || c.row.key === "you") ? c.row : null; const unhand = w ? w.hands({ near: 24, far: 900, on: { turn: () => { home.hidden = false; }, over: (c, e) => { if (e ? e.pointerType === "mouse" : !tapped) point(rowOf(c)); }, pick: (c, e) => { const r = rowOf(c); if (e.pointerType !== "mouse") tap(r); else if (r) go(r); } } }) : () => {};
      const load = () => gather().then(d => { if (!shut) show(d); }, e => { if (!shut) { line.textContent = e.message; } }), seen = () => { if (!w) return; if (!on || document.hidden) w.stop(); else w.wake(); }; load(); document.addEventListener("visibilitychange", seen);
      const watch = new ResizeObserver(NL.later(() => { const s = `${box.clientWidth}x${box.clientHeight}`; if (s === size) return; const was = size; size = s; lay(); if (was && home.hidden) overview(0); }, 60)), again = NL.later(load, 200), ears = [NL.onTheme(() => { if (!w) return; w.colours(); lay(); if (home.hidden) overview(0); }), NL.on("runs", again), NL.on("files", again), NL.on("job-end", again)]; watch.observe(box);
      let old = JSON.stringify(NL.desk.learn || {}); return { command: () => "", show: yes => { const back = yes && !on; on = yes; seen(); const now = JSON.stringify(NL.desk.learn || {}); if (back && now !== old) load(); old = now; }, close: () => { shut = true; ears.forEach(f => f()); watch.disconnect(); document.removeEventListener("visibilitychange", seen); unhand(); if (w) w.close(); }, get world() { return w; } };
    },
  };
})(globalThis.NL || (globalThis.NL = {}));
