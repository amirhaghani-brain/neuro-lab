// The Learn space: your network of eleven projects, and the words for one project at a time. What you solved is a whole
// cell with light in it, the next one is as grown and as charged as the project is far, and the ones after it stand faint.
// The picture is made by learn-deep.js, in space, or by learn-flat.js where the browser cannot do that.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, S = NL.SPACES.learn, { max, min, abs } = Math;
  // What stands beside a cell. A project may bring its own as SHORT.
  const SHORT = { leaky: "One neuron", answers: "Its answers", gates: "Inside a spike", plane: "Its map", synapse: "Synapses", rhythm: "A rhythm", digits: "Handwriting", sorting: "Who is talking", decode: "Move a cursor", nerve: "Wake a nerve", brain: "A whole brain" };
  const memory = () => ({ at: {}, ended: {}, words: {}, ...(NL.desk.learn || {}) });
  // How far a project is, from 0 to 1: what you solved yourself. The cell of a project is as full as the project.
  const share = L => NL.lessonShare(L), whole = L => share(L) >= 1, opening = L => memory().ended[L.id] ? { step: NL.learning.openOf(L)[0] ?? 0 } : {};
  // What the network needs to know of the projects. THERE: you were at its end once, perhaps with open tasks. KEPT: still known weeks later.
  NL.projectRows = () => { const m = memory(), next = (NL.nextLesson() || {}).id; return NL.lessons.map(L => ({ id: L.id, number: L.number, title: t(L.short || SHORT[L.id] || L.title), share: share(L), there: !!m.ended[L.id], kept: !!(NL.lessonKept && NL.lessonKept(L)), next: L.id === next && !m.ended[L.id], when: m.ended[L.id] })); };

  S.start = (host, params, ctx) => {
    const all = NL.lessons, stops = el("ol", { "aria-label": t("Projects") }), land = el("div", { class: "land" }, stops), walk = el("div", { class: "walk" }, land), say = el("section", { class: "say", "aria-live": "polite" }), quiet = el("div", { class: "quiet" }), root = el("div", { class: "path" }, walk, say); host.append(root);
    // N is the next project, SEL the one the words are about. OVER: you were at the end of every project. NEWS: the words tell of cells that just grew.
    const me = { n: 0, sel: 0, over: false, news: false }; let was = "", view = null, shut = false;
    const begin = L => { const go = () => ctx.open("learn", { lesson: L.id, ...opening(L) }); if (all[me.n] === L && !me.over && !me.news) view.fire(go); else go(); };

    // -- the words --
    const row = (name, ...what) => [el("dt", {}, name), el("dd", {}, ...what)], put = rows => { say.replaceChildren(...[...rows, view.deep || root.dataset.way === "wide" ? quiet : null].filter(Boolean)); if (quiet.parentNode !== say) land.append(quiet); }, open = n => n === 1 ? t("1 task is still open") : t("{0} tasks are still open", n);
    const tell = i => {
      me.sel = i; me.news = false; const { n, over } = me, L = all[i], m = memory(), done = m.ended[L.id], left = done && !whole(L) ? NL.learning.openOf(L).length : 0, at = m.at[L.id] || 0, words = L.words.filter(k => NL.WORDS[k]).map(k => NL.WORDS[k][0]), level = NL.level(), end = over && i === n, rest = end ? all.reduce((s, q) => s + (whole(q) ? 0 : NL.learning.openOf(q).length), 0) : 0;
      const help = i !== n || at ? "" : level === "new" ? t("You need to know nothing yet. Every word is explained when you meet it.") : level === "some" ? t("Do you know this already? Start at any cell you like.") : "";
      put(end ? [
        el("p", { class: "spot" }, t("{0} of {0} projects", all.length), el("b", {}, rest ? open(rest) : t("done"))), el("h1", {}, t("You walked the whole path.")), el("p", { class: "make" }, t("From one equation to a brain that follows your program. Now make something that is yours.")),
        el("div", { class: "go" }, NL.button(t("Build your own"), () => ctx.open("station", { example: NL.firstProgram() }), { kind: "main big" }), NL.button(t("Practise again"), () => ctx.open("learn", { practice: 1 }), { kind: "big" }))] : [
        el("p", { class: "spot" }, t("Project {0} of {1}", L.number, all.length), left ? el("b", {}, open(left)) : done ? el("b", {}, t("done")) : at ? el("b", {}, t("step {0} of {1}", at + 1, L.steps.length)) : null, i !== n ? el("button", { type: "button", onclick: () => choose(n) }, over ? t("Back") : t("Back to {0}", all[n].number)) : null),
        el("h1", {}, t(L.title)), el("p", { class: "make" }, t(L.make)),
        el("dl", {}, row(t("The maths"), t(L.maths)), row(t("New words"), words.slice(0, 2).join(", "), words.length > 2 ? " " + t("and {0} more", words.length - 2) : "")),
        el("div", { class: "go" }, NL.button(left ? t("Go on") : done ? t("Do it again") : at ? t("Go on") : t("Start"), () => begin(L), { kind: "main big" })),
        help ? el("p", { class: "help" }, help) : null]);
      mark();
    };
    // What the words say after something grew: what you made, what you can do with it now, and what comes next.
    const grown = list => {
      const { n, over } = me, L = all[list[list.length - 1]], one = list.length === 1; me.sel = list[list.length - 1]; me.news = true;
      const ways = list.flatMap(i => (all[i].go || []).slice(0, one ? 2 : 1)).slice(0, 3);
      put([el("p", { class: "spot" }, one ? t("Project {0} of {1}", L.number, all.length) : t("{0} of {1} projects", all.filter(whole).length, all.length), el("b", {}, t("done"))), el("h1", {}, one ? t("A new cell in your network") : t("{0} new cells in your network", list.length)),
        el("dl", {}, row(t("You made"), list.map(i => el("p", {}, t(all[i].make)))), ways.length ? row(t("Now you can"), ways.map(([text, go]) => el("p", {}, el("button", { type: "button", class: "way", onclick: () => go({ ctx }) }, t(text))))) : null, over ? null : row(t("Next"), t(all[n].title))),
        el("div", { class: "go" }, over ? NL.button(t("Look at all of it"), () => choose(n), { kind: "main big" }) : NL.button(t("Start project {0}", all[n].number), () => begin(all[n]), { kind: "main big" }), NL.pages.network ? NL.button(t("Your network"), () => ctx.open("network"), { kind: "big" }) : null)]); mark();
    };
    const mark = () => [...stops.children].forEach((li, k) => { const b = li.firstChild, on = k === me.sel && !(me.over && k === me.n); b.classList.toggle("on", on); b.tabIndex = k === me.sel ? 0 : -1; if (on) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current"); });
    // Another project: the words change, and the picture goes there.
    const choose = (i, focus = false) => { if (i < 0 || i >= all.length) return; if (i !== me.sel || me.news) { tell(i); if (!NL.calm.matches) say.animate([{ opacity: .1, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 320, easing: "cubic-bezier(.2,.7,.2,1)" }); } view.show(i); if (focus) stops.children[i].firstChild.focus({ preventScroll: true }); };
    const rest = () => { const m = memory(), met = Object.keys(m.words).filter(k => NL.WORDS[k]), due = NL.practiceDue ? NL.practiceDue() : 0; quiet.replaceChildren(...[due ? el("button", { type: "button", onclick: () => ctx.open("learn", { practice: 1 }) }, due === 1 ? t("1 question waits today") : t("{0} questions wait today", due)) : null, met.length ? el("button", { type: "button", onclick: () => ctx.open("learn", { word: met[met.length - 1] }) }, met.length === 1 ? t("1 word met") : t("{0} words met", met.length)) : null].filter(Boolean)); };

    // -- the names: they are the path for the keyboard and for a reader. The arrows walk along them, Enter opens --
    const build = () => { const m = memory(); stops.replaceChildren(...NL.projectRows().map((r, i) => { const L = all[i]; let touch = false; return el("li", {}, el("button", { type: "button", class: "stop", "aria-label": `${t("Project {0}", L.number)}. ${t(L.title)}${whole(L) ? `. ${t("Done")}` : i === me.n && !m.ended[L.id] ? `. ${t("Next")}` : ""}`, onpointerdown: e => { touch = e.pointerType !== "mouse"; }, onpointerenter: e => { if (!view.deep && e.pointerType === "mouse" && i !== me.sel) tell(i); }, onfocus: e => { if (i !== me.sel && e.target.matches(":focus-visible")) choose(i); }, onclick: () => { if (view.deep ? i !== me.sel : touch) { touch = false; choose(i); } else begin(L); } }, el("span", {}, el("small", {}, L.number), r.title))); })); };
    const turned = () => getComputedStyle(root).direction === "rtl" ? -1 : 1, keys = e => {
      if (!view.on || shut || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || !(root.contains(e.target) || e.target === document.body && NL.space() === "learn")) return; const back = turned(), d = { ArrowRight: back, ArrowDown: 1, ArrowLeft: -back, ArrowUp: -1 }[e.key], i = e.key === "Home" ? 0 : e.key === "End" ? all.length - 1 : d ? max(0, min(all.length - 1, me.sel + d)) : null; if (i === null) return;
      e.preventDefault(); choose(i, stops.contains(document.activeElement));
    };
    // A quick swipe goes on to the next project, a slow one turns the network.
    let finger = null; root.addEventListener("pointerdown", e => { finger = e.pointerType === "mouse" ? null : finger ? { off: true } : { x: e.clientX, y: e.clientY, at: e.timeStamp }; }, true);
    root.addEventListener("pointercancel", () => { finger = null; }, true); root.addEventListener("pointerup", e => { const f = finger; finger = null; if (!f || f.off || !view.deep || e.timeStamp - f.at > 380) return; const x = e.clientX - f.x, y = e.clientY - f.y; if (abs(x) < 44 || abs(x) < 1.6 * abs(y)) return; choose(me.sel + (x < 0 ? 1 : -1) * turned()); }, true);

    // -- how the words and the picture share the page --
    const lay = () => {
      const w = root.clientWidth, h = root.clientHeight, old = root.dataset.way, set = to => { if (root.dataset.way !== to) { root.dataset.way = to; if (!view.deep) put([...say.children].filter(q => q !== quiet)); } };
      // Wide with room for the words, on its side (a phone that is turned), or down the page.
      if (w >= 820 && h >= 440) { set("wide"); if (say.offsetHeight > h * .8) set("side"); } else set(w > h * 1.3 ? "side" : "down"); return old !== root.dataset.way;
    };
    const draw = again => { if (!shut && root.clientWidth && root.clientHeight) { const other = lay(); view.draw(again === true || other); } };
    const fresh = () => {
      // Before the page has a size there is no picture that could change. The watch below calls again as soon as it has one.
      if (!root.clientWidth || !root.clientHeight) { was = ""; return; }
      const now = JSON.stringify([memory(), NL.level(), NL.practiceDue ? NL.practiceDue() : 0]); if (now === was) return; was = now;
      const next = NL.nextLesson(), m = memory(); me.over = all.every(L => m.ended[L.id]); me.n = me.over ? all.length - 1 : max(0, all.findIndex(L => L.id === (next || {}).id)); 
      // What you finished since you last looked at the network has not been seen growing yet.
      const done = all.filter(whole).map(L => L.id), had = NL.desk.grown, news = Array.isArray(had) ? done.filter(id => !had.includes(id)).map(id => all.findIndex(L => L.id === id)) : []; if (!had || news.length || had.length !== done.length) NL.keep({ grown: done });
      build(); rest(); if (news.length) grown(news); else tell(me.n); draw(true); if (news.length && view.grow) view.grow(news).catch(NL.trouble);
    };
    const page = { root, walk, land, stops, say, quiet, all, me, share, memory, choose, begin }, flat = () => { view = NL.learnFlat(page); root.dataset.picture = "flat"; };
    // In space where that is possible. A browser may also take the picture away later: then the flat one takes its place.
    try { view = NL.learnDeep(page, () => { if (shut) return; const on = view.on; view.close(); flat(); view.seen(on); was = ""; fresh(); }); root.dataset.picture = "deep"; } catch (e) { console.info(e.message); flat(); }
    const sized = NL.later(() => draw(), 60), watch = new ResizeObserver(() => was ? sized() : fresh()), offs = [NL.onTheme(() => view.colours()), NL.on("you", fresh)]; fresh(); watch.observe(root); document.addEventListener("keydown", keys);
    return { show: on => { view.seen(on); if (on) fresh(); }, close: () => { shut = true; view.close(); watch.disconnect(); offs.forEach(f => f()); document.removeEventListener("keydown", keys); }, get running() { return view.running; }, get view() { return view; } };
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
