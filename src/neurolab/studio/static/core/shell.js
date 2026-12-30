// The window: pages in tabs, tabs in panes, panes side by side. What is open is still open tomorrow.
"use strict";
(NL => {
  const el = NL.el, icon = NL.icon, button = NL.button, $ = id => document.getElementById(id);

  // -- talking to the server --------------------------------------------------------------------------
  NL.ask = async (path, body, { raw = false } = {}) => {
    let r; try { r = await fetch(path, body === undefined ? { cache: raw === "keep" ? "default" : "no-store" } : { method: "POST", headers: { "X-NeuroLab": "1", ...(body instanceof Blob ? {} : { "Content-Type": "application/json" }) }, body: body instanceof Blob ? body : JSON.stringify(body) }); }
    catch { throw new Error("NeuroLab does not answer. It was stopped. Start it again to go on."); }
    if (!r.ok) { let t = r.statusText; try { t = (await r.json()).error || t; } catch { /* the status says enough */ } const e = new Error(t); e.status = r.status; throw e; }
    return raw ? r.arrayBuffer() : r.json();
  };
  NL.say = (text, { bad = false, act = null, stay = 5200 } = {}) => { const t = el("div", { class: `toast${bad ? " bad" : ""}` }, el("span", {}, text), act ? button(act[0], () => { act[1](); t.remove(); }) : null, button("", () => t.remove(), { icon: "close", title: "Close", kind: "quiet" })); $("toasts").append(t); if (stay) setTimeout(() => t.remove(), bad ? stay * 2 : stay); return t; };
  NL.trouble = e => { console.error(e); NL.say(e.message || String(e), { bad: true }); };
  NL.menu = (at, rows) => {
    document.querySelectorAll(".menu").forEach(m => m.remove()); const box = el("div", { class: "menu", role: "menu" }); const shut = () => { box.remove(); removeEventListener("pointerdown", out, true); removeEventListener("keydown", key, true); }, out = e => { if (!box.contains(e.target)) shut(); };
    const key = e => { const b = [...box.querySelectorAll("button")], i = b.indexOf(document.activeElement); if (e.key === "Escape") { e.stopPropagation(); shut(); if (at.focus) at.focus(); } else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); b[(i + (e.key === "ArrowDown" ? 1 : -1) + b.length) % b.length].focus(); } };
    for (const r of rows.filter(Boolean)) box.append(r === "-" ? el("hr") : typeof r === "string" ? el("h4", {}, r) : el("button", { type: "button", role: "menuitem", onclick: () => { shut(); r.go(); } }, r.icon ? icon(r.icon) : null, el("span", {}, r.name, r.note ? el("small", {}, r.note) : null)));
    document.body.append(box); const q = at.getBoundingClientRect ? at.getBoundingClientRect() : { left: at.x, bottom: at.y, top: at.y, right: at.x }; const w = box.offsetWidth, h = box.offsetHeight; box.style.left = Math.max(6, Math.min(q.left, innerWidth - w - 6)) + "px"; box.style.top = (q.bottom + 4 + h > innerHeight - 6 ? Math.max(6, q.top - h - 4) : q.bottom + 4) + "px";
    setTimeout(() => { addEventListener("pointerdown", out, true); addEventListener("keydown", key, true); const f = box.querySelector("button"); if (f) f.focus({ preventScroll: true }); }); return shut;
  };
  // A page tells the others what happened: a model was saved, a run is ready, a region was chosen.
  const ears = new Map(); NL.on = (what, f) => { if (!ears.has(what)) ears.set(what, new Set()); ears.get(what).add(f); return () => ears.get(what).delete(f); }; NL.tell = (what, value) => [...(ears.get(what) || [])].forEach(f => { try { f(value); } catch (e) { console.error(e); } });

  // -- what is open -------------------------------------------------------------------------------------
  const desk = $("desk"), open = new Map(); let tree = null, front = null, grown = null, made = 0;
  const leaf = tabs => ({ tabs, at: tabs[0] ? tabs[0].id : null, key: `p${++made}` });
  const leaves = (n = tree) => n.tabs ? [n] : n.kids.flatMap(leaves), parentOf = (n, from = tree) => { if (from.tabs) return null; if (from.kids.includes(n)) return from; for (const k of from.kids) { const p = parentOf(n, k); if (p) return p; } return null; }, holder = id => leaves().find(l => l.tabs.some(t => t.id === id));
  const narrow = () => innerWidth <= 760, tabOf = (page, params = {}) => ({ id: `t${Date.now().toString(36)}${++made}`, page, params });
  const tidy = n => { if (n.tabs) return n; n.kids = n.kids.map(tidy); const keep = n.kids.map((k, i) => [k, n.size[i]]).filter(([k]) => !(k.tabs && !k.tabs.length)); n.kids = keep.map(k => k[0]); n.size = keep.map(k => k[1]); if (!n.kids.length) return leaf([]); if (n.kids.length === 1) return n.kids[0]; const s = n.size.reduce((a, b) => a + b, 0); n.size = n.size.map(x => x / s); return n; };
  const settle = () => { tree = tidy(tree); if (!leaves().includes(front)) front = leaves()[0]; if (grown && !leaves().includes(grown)) grown = null; };

  const start = tab => {
    const host = el("section", { class: "page", role: "tabpanel", "aria-label": (NL.pages[tab.page] || {}).name || tab.page }), entry = { host, tab, page: null }; open.set(tab.id, entry); desk.append(host); host.addEventListener("pointerdown", () => { const l = holder(tab.id); if (l && l !== front) { front = l; frames(); } }, true); host.addEventListener("focusin", () => { const l = holder(tab.id); if (l && l !== front) { front = l; frames(); } });
    const P = NL.pages[tab.page]; const ctx = { title: t => { tab.title = t; frames(); }, keep: () => { if (entry.page && entry.page.params) tab.params = entry.page.params(); remember(); }, command: () => foot(), tab, open: (page, params, how) => NL.open(page, params, { from: tab.id, ...how }) };
    if (!P) { host.append(el("div", { class: "scroll" }, el("p", { class: "empty" }, "This page is not part of this version of NeuroLab."))); return entry; }
    try { entry.page = P.open(host, tab.params || {}, ctx) || {}; } catch (e) { console.error(e); host.append(el("div", { class: "scroll" }, el("div", { class: "box wide" }, el("h2", {}, "This page could not start"), el("p", {}, e.message)))); entry.page = {}; }
    return entry;
  };
  const stop = id => { const e = open.get(id); if (!e) return; try { if (e.page && e.page.close) e.page.close(); } catch (x) { console.error(x); } e.host.remove(); open.delete(id); };

  // -- where everything goes ------------------------------------------------------------------------------
  const boxes = (n, x, y, w, h, out, cuts) => { if (n.tabs) { out.set(n, [x, y, w, h]); return; } const row = n.split === "row", all = row ? w : h; let at = 0; n.kids.forEach((k, i) => { const s = i === n.kids.length - 1 ? all - at : Math.round(all * n.size[i]); if (row) boxes(k, x + at, y, s - (i < n.kids.length - 1 ? 1 : 0), h, out, cuts); else boxes(k, x, y + at, w, s - (i < n.kids.length - 1 ? 1 : 0), out, cuts); at += s; if (i < n.kids.length - 1) cuts.push([n, i, row ? x + at : x, row ? y : y + at, row ? h : w, all]); }); };
  const place = (e, [x, y, w, h]) => Object.assign(e.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
  let where = new Map();
  const frames = () => {
    const W = desk.clientWidth, H = desk.clientHeight, out = new Map(), cuts = []; settle(); if (narrow() || grown) out.set(narrow() ? front : grown, [0, 0, W, H]); else boxes(tree, 0, 0, W, H, out, cuts); where = out;
    desk.querySelectorAll(".pane,.divide").forEach(e => e.remove()); const seen = new Set();
    for (const [l, b] of out) {
      const list = el("div", { class: "tablist", role: "tablist" }), pane = el("div", { class: `pane${l === front ? " front" : ""}` }, el("div", { class: "tabs" }, list, el("div", { class: "tools" },
        button("", e => NL.palette({ pane: l }), { icon: "plus", title: "Open a page here", kind: "quiet" }), button("", () => cut(l, "row"), { icon: "right", title: "Split to the right", kind: "quiet wideonly" }), button("", () => cut(l, "col"), { icon: "down", title: "Split downwards", kind: "quiet wideonly" }), leaves().length > 1 ? button("", () => { grown = grown ? null : l; frames(); }, { icon: grown ? "shrink" : "grow", title: grown ? "Show all panes" : "Use the whole window", kind: "quiet wideonly" }) : null)));
      for (const t of l.tabs) {
        const P = NL.pages[t.page] || {}, on = t.id === l.at, name = t.title || P.name || t.page, tab = el("div", { class: `tab${on ? " on" : ""}`, role: "tab", tabindex: on ? 0 : -1, "aria-selected": String(on), title: name, css: { "--n": Math.min(name.length, 9) } }, icon(P.icon || "more"), el("span", {}, name), el("button", { type: "button", tabindex: -1, "aria-label": `Close ${name}`, onclick: e => { e.stopPropagation(); NL.close(t.id); } }, icon("close")));
        tab.addEventListener("keydown", e => { const i = l.tabs.indexOf(t); if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pickTab(l, t); } if (e.key === "Delete") NL.close(t.id); const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { const q = l.tabs[(i + d + l.tabs.length) % l.tabs.length]; pickTab(l, q); const f = desk.querySelector(".pane.front .tab.on"); if (f) f.focus(); } }); tab.addEventListener("auxclick", e => { if (e.button === 1) NL.close(t.id); }); grab(tab, l, t); list.append(tab);
      }
      if (!l.tabs.length) pane.append(el("div", { class: "scroll" }, el("p", { class: "empty" }, "Nothing is open here. Choose a page on the left.")));
      pane.addEventListener("pointerdown", () => { if (front !== l) { front = l; desk.querySelectorAll(".pane").forEach(p => p.classList.toggle("front", p === pane)); foot(); rail(); } }); place(pane, b); desk.prepend(pane);
      if (l.at) { const t = l.tabs.find(q => q.id === l.at); if (t) { const e = open.get(t.id) || start(t); place(e.host, [b[0], b[1] + 38, b[2], Math.max(0, b[3] - 38)]); seen.add(t.id); } }
    }
    for (const [id, e] of open) { const on = seen.has(id); e.host.classList.toggle("on", on); e.host.inert = !on; if (e.on !== on) { e.on = on; if (e.page && e.page.show) e.page.show(on); } }
    for (const [n, i, x, y, len, all] of cuts) {
      const row = n.split === "row", d = el("div", { class: `divide ${n.split}`, role: "separator", tabindex: 0, "aria-orientation": row ? "vertical" : "horizontal", "aria-label": "Move the border" }); Object.assign(d.style, row ? { left: x + "px", top: y + "px", height: len + "px" } : { left: x + "px", top: y + "px", width: len + "px" });
      const shift = f => { const s = n.size[i] + n.size[i + 1], least = Math.min(.45, 180 / all); n.size[i] = NL.clamp(f, least, s - least); n.size[i + 1] = s - n.size[i]; };
      let from = null; NL.drag(d, { start: e => { from = [row ? e.clientX : e.clientY, n.size[i]]; d.classList.add("on"); }, move: e => { shift(from[1] + ((row ? e.clientX : e.clientY) - from[0]) / all); slide(d, n, i, row); }, end: () => { frames(); remember(); } });
      d.addEventListener("keydown", e => { const s = { ArrowLeft: -.03, ArrowUp: -.03, ArrowRight: .03, ArrowDown: .03 }[e.key]; if (s) { e.preventDefault(); shift(n.size[i] + s); frames(); remember(); } }); d.addEventListener("dblclick", () => { n.size = n.size.map(() => 1 / n.size.length); frames(); remember(); }); desk.append(d);
    }
    rail(); foot();
  };
  // While a border moves, only the boxes change, nothing is made again.
  const slide = (d, n, i, row) => { const out = new Map(), cuts = []; boxes(tree, 0, 0, desk.clientWidth, desk.clientHeight, out, cuts); const old = [...where.keys()], panes = [...desk.querySelectorAll(".pane")].reverse(); old.forEach((l, k) => { const b = out.get(l); if (!b) return; place(panes[k], b); const e = open.get(l.at); if (e) place(e.host, [b[0], b[1] + 38, b[2], Math.max(0, b[3] - 38)]); }); const c = cuts.find(q => q[0] === n && q[1] === i); if (c) d.style[row ? "left" : "top"] = (row ? c[2] : c[3]) + "px"; };
  const pickTab = (l, t) => { l.at = t.id; front = l; frames(); remember(); };
  const cut = (l, split, tabs) => { const p = parentOf(l), fresh = leaf(tabs || [tabOf("home")]), me = { split, size: [.5, .5], kids: [l, fresh] }; if (!p) tree = me; else if (p.split === split) { const i = p.kids.indexOf(l); p.kids.splice(i + 1, 0, fresh); p.size.splice(i, 1, p.size[i] / 2, p.size[i] / 2); } else p.kids[p.kids.indexOf(l)] = me; front = fresh; grown = null; frames(); remember(); return fresh; };

  // Dragging a tab: into another row of tabs, or to an edge, where it makes a pane of its own.
  const grab = (tab, l, t) => {
    let from = null, ghost = null, drop = null, goal = null; const end = () => { if (ghost) ghost.remove(); if (drop) drop.remove(); ghost = drop = goal = from = null; };
    tab.addEventListener("pointerdown", e => { if (e.button || e.target.closest("button")) return; from = [e.clientX, e.clientY]; tab.setPointerCapture(e.pointerId); });
    tab.addEventListener("pointermove", e => {
      if (!from) return; if (!ghost) { if (Math.hypot(e.clientX - from[0], e.clientY - from[1]) < 7) return; ghost = el("div", { class: "ghost" }, tab.title); document.body.append(ghost); drop = el("div", { class: "drop" }); desk.append(drop); }
      ghost.style.left = e.clientX + 12 + "px"; ghost.style.top = e.clientY + 10 + "px"; const r = desk.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; goal = null; drop.hidden = true;
      for (const [p, [a, b, w, h]] of where) if (x >= a && x < a + w && y >= b && y < b + h) { const u = (x - a) / w, v = (y - b) / h, side = y - b < 38 ? "in" : u < .24 ? "left" : u > .76 ? "right" : v > .72 ? "below" : v < .3 ? "above" : "in"; goal = [p, side]; drop.hidden = false; place(drop, side === "left" ? [a, b, w / 2, h] : side === "right" ? [a + w / 2, b, w / 2, h] : side === "below" ? [a, b + h / 2, w, h / 2] : side === "above" ? [a, b, w, h / 2] : [a, b, w, h]); }
    });
    tab.addEventListener("pointerup", () => {
      const g = goal, moved = ghost; end(); if (!moved) { if (l.at !== t.id || front !== l) pickTab(l, t); return; } if (!g) return; const [p, side] = g; if (side === "in" && p === l) return; if (p === l && l.tabs.length === 1) return;
      l.tabs.splice(l.tabs.indexOf(t), 1); if (l.at === t.id) l.at = l.tabs.length ? l.tabs[Math.max(0, l.tabs.length - 1)].id : null; if (side === "in") { p.tabs.push(t); p.at = t.id; front = p; frames(); remember(); return; }
      const split = side === "left" || side === "right" ? "row" : "col", fresh = cut(p, split, [t]); if (side === "left" || side === "above") { const q = parentOf(fresh), i = q.kids.indexOf(fresh); [q.kids[i - 1], q.kids[i]] = [q.kids[i], q.kids[i - 1]]; } frames(); remember();
    }); tab.addEventListener("pointercancel", end);
  };

  // Opens a page. HOW: beside (in a pane of its own next to this one), fresh (always a new tab).
  NL.open = (page, params = {}, { from = null, beside = false, fresh = false, pane = null } = {}) => {
    const P = NL.pages[page] || {}; let l = pane || (from ? holder(from) : null) || front;
    const old = !fresh && leaves().flatMap(q => q.tabs.map(t => [q, t])).find(([, t]) => t.page === page && (P.one || (P.same && P.same(t.params || {}, params))));
    if (old) { const e = open.get(old[1].id); if (Object.keys(params).length && e && e.page && e.page.take) e.page.take(params); else if (Object.keys(params).length && !(e && e.page && e.page.take)) { stop(old[1].id); old[1].params = params; } pickTab(...old); return old[1].id; }
    const t = tabOf(page, params); if (beside && !narrow()) { const others = leaves().filter(q => q !== l); if (others.length && leaves().length > 2) { l = others[others.length - 1]; } else if (others.length) l = others[0]; else { cut(l, desk.clientWidth > desk.clientHeight * 1.1 ? "row" : "col", [t]); return t.id; } }
    const only = l.tabs.length === 1 && l.tabs[0].page === "home" && page !== "home" && !fresh ? l.tabs[0] : null; if (only) { stop(only.id); l.tabs = []; } l.tabs.push(t); l.at = t.id; front = l; if (grown && grown !== l) grown = null; frames(); remember(); return t.id;
  };
  NL.close = id => { const l = holder(id); if (!l) return; const i = l.tabs.findIndex(t => t.id === id), e = open.get(id); if (e && e.page && e.page.leave && e.page.leave() === false) return; stop(id); l.tabs.splice(i, 1); if (l.at === id) l.at = l.tabs.length ? l.tabs[Math.min(i, l.tabs.length - 1)].id : null; settle(); if (!leaves().some(q => q.tabs.length)) { tree = leaf([tabOf("home")]); front = tree; } frames(); remember(); };
  NL.front = () => front && front.at ? open.get(front.at) : null;

  // -- the edges of the window --------------------------------------------------------------------------------
  const RAIL = ["learn", "station", "models", "brain", "connectome", "tools", "results", "guide", "extend"];
  const rail = () => { const now = front && front.tabs.find(t => t.id === front.at), box = $("rail"); if (!box.childElementCount) box.append(el("button", { type: "button", class: "mark", title: "Start", onclick: () => NL.open("home") }, Object.assign(el("img", { src: "/static/mark.svg", alt: "Start", width: 30, height: 30 }))), ...RAIL.filter(p => NL.pages[p]).map(p => el("button", { type: "button", "data-page": p, title: NL.pages[p].about, onclick: e => { const same = leaves().flatMap(l => l.tabs.map(t => [l, t])).reverse().find(([, t]) => t.page === p); if (e.ctrlKey || e.metaKey) NL.open(p, {}, { fresh: true, beside: true }); else if (same) pickTab(...same); else NL.open(p); } }, icon(NL.pages[p].icon), NL.pages[p].short || NL.pages[p].name)), el("button", { type: "button", class: "last", title: "Find anything (Ctrl K)", onclick: () => NL.palette() }, icon("search"), "Find")); box.querySelectorAll("[data-page]").forEach(b => { b.classList.toggle("on", !!now && (now.page === b.dataset.page || now.page === "canvas" && b.dataset.page === "station")); }); };
  const foot = () => { const e = NL.front(), text = e && e.page && e.page.command ? e.page.command() || "" : "", box = $("foot"); if (!box.childElementCount) { const code = el("code"), copy = button("", () => navigator.clipboard.writeText(code.textContent).then(() => NL.say("Copied. Paste it in a terminal to get the same result there."), NL.trouble), { icon: "copy", title: "Copy the command", kind: "quiet" }); box.append(el("div", { class: "now" }, code, copy), el("span", { id: "busy" }), button("Layout", ev => layouts(ev.currentTarget), { icon: "desk", kind: "quiet" }), button("", () => { const r = document.documentElement, dark = getComputedStyle(r).colorScheme === "dark" || (!r.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches); r.dataset.theme = dark ? "light" : "dark"; NL.desk.theme = r.dataset.theme; remember(); }, { icon: "sun", title: "Light or dark", kind: "quiet" })); } const now = box.querySelector(".now"); now.firstChild.textContent = text; now.lastChild.hidden = !text; };
  NL.foot = foot;
  const LAYOUTS = [["One page", () => leaf([tabOf("home")])], ["Lesson beside the Station", () => ({ split: "row", size: [.42, .58], kids: [leaf([tabOf("learn")]), leaf([tabOf("station")])] })], ["Station and canvas", () => ({ split: "row", size: [.4, .6], kids: [leaf([tabOf("station")]), leaf([tabOf("canvas")])] })], ["Station with the brain", () => ({ split: "row", size: [.56, .44], kids: [leaf([tabOf("station")]), leaf([tabOf("brain")])] })], ["Models, Station, brain", () => ({ split: "row", size: [.5, .5], kids: [leaf([tabOf("models")]), { split: "col", size: [.5, .5], kids: [leaf([tabOf("station")]), leaf([tabOf("brain")])] }] })], ["Tools beside results", () => ({ split: "row", size: [.5, .5], kids: [leaf([tabOf("tools")]), leaf([tabOf("results")])] })]];
  const use = t => { const keep = new Set(); const old = tree; tree = t; front = leaves()[0]; grown = null; leaves(old).forEach(l => l.tabs.forEach(q => { if (!keep.has(q.id)) stop(q.id); })); frames(); remember(); };
  const strip = n => n.tabs ? { tabs: n.tabs.map(t => ({ page: t.page, params: t.params, title: t.title })), at: Math.max(0, n.tabs.findIndex(t => t.id === n.at)) } : { split: n.split, size: n.size.map(s => +s.toFixed(4)), kids: n.kids.map(strip) };
  const revive = n => { if (n.tabs) { const l = leaf(n.tabs.filter(t => NL.pages[t.page]).map(t => ({ ...tabOf(t.page, t.params || {}), title: t.title }))); l.at = (l.tabs[n.at] || l.tabs[0] || {}).id || null; return l; } return { split: n.split === "col" ? "col" : "row", size: n.size, kids: n.kids.map(revive) }; };
  const layouts = at => NL.menu(at, ["Arrange the window", ...LAYOUTS.map(([name, make]) => ({ name, go: () => use(make()) })), "-", ...(NL.desk.layouts || []).map((l, i) => ({ name: l.name, note: "yours", go: () => use(revive(l.tree)) })), { name: "Keep this arrangement", icon: "plus", go: () => { const name = `Arrangement ${(NL.desk.layouts || []).length + 1}`; NL.desk.layouts = [...(NL.desk.layouts || []), { name, tree: strip(tree) }].slice(-12); NL.keep({ layouts: NL.desk.layouts }); NL.say(`Kept as “${name}”.`); } }]);

  // -- memory ---------------------------------------------------------------------------------------------------
  NL.desk = {}; let held = {}; const sendDesk = NL.later(() => { const c = held; held = {}; NL.ask("/api/desk", c).catch(() => {}); }, 600);
  NL.keep = changes => { Object.assign(NL.desk, changes); Object.assign(held, changes); sendDesk(); };
  const remember = () => { if (!tree) return; for (const [, e] of open) if (e.page && e.page.params) try { e.tab.params = e.page.params(); } catch { /* it keeps what it had */ } NL.keep({ tree: strip(tree), theme: NL.desk.theme }); };
  NL.remember = NL.later(remember, 800);

  // -- find anything ----------------------------------------------------------------------------------------------
  NL.finders = [];
  NL.palette = async ({ pane = null } = {}) => {
    const box = el("dialog", { class: "palette", "aria-label": "Find" }), input = el("input", { type: "text", placeholder: "A page, a lesson, a tool, a run, a file", "aria-label": "Find" }), list = el("ul", { role: "listbox" }); let rows = [], at = 0, shown = []; box.append(input, list); document.body.append(box); box.showModal(); box.addEventListener("close", () => box.remove()); box.addEventListener("click", e => { if (e.target === box) box.close(); });
    const go = (r, e) => { box.close(); r.go({ pane, beside: e && (e.ctrlKey || e.metaKey) }); };
    const paint = () => { const words = input.value.toLowerCase().split(/\s+/).filter(Boolean); shown = rows.map(r => { const t = `${r.name} ${r.note || ""} ${r.more || ""}`.toLowerCase(); if (!words.every(w => t.includes(w))) return null; const n = r.name.toLowerCase(); return [r, words.reduce((s, w) => s + (n.startsWith(w) ? 3 : n.includes(w) ? 2 : 0), 0) + (r.top || 0)]; }).filter(Boolean).sort((a, b) => b[1] - a[1]).slice(0, 60).map(r => r[0]); at = 0; list.replaceChildren(...shown.map((r, i) => el("li", { role: "option", class: i ? "" : "on", onclick: e => go(r, e), onpointermove: () => { if (at !== i) { at = i; mark(); } } }, icon(r.icon || "more"), el("span", {}, r.name), r.note ? el("small", {}, r.note) : null))); if (!shown.length) list.append(el("li", {}, "Nothing has that name.")); };
    const mark = () => [...list.children].forEach((e, i) => { e.classList.toggle("on", i === at); if (i === at) e.scrollIntoView({ block: "nearest" }); });
    input.addEventListener("input", paint); input.addEventListener("keydown", e => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); at = (at + (e.key === "ArrowDown" ? 1 : -1) + shown.length) % Math.max(1, shown.length); mark(); } if (e.key === "Enter" && shown[at]) { e.preventDefault(); go(shown[at], e); } });
    rows = Object.entries(NL.pages).filter(([, p]) => p.name && !p.quiet).map(([id, p]) => ({ name: p.name, note: p.about, icon: p.icon, top: 1, go: how => NL.open(id, {}, { ...how, fresh: !!how.pane }) })); paint(); input.focus();
    for (const f of NL.finders) Promise.resolve(f()).then(more => { if (!box.isConnected) return; rows.push(...more); paint(); }).catch(() => {});
  };

  // -- what is running ----------------------------------------------------------------------------------------------
  NL.jobs = new Map(); let tray = null, clock = 0; const since = {};
  const busy = () => { const run = [...NL.jobs.values()].filter(j => j.state === "running" || j.state === "waiting"), b = $("busy"); if (!b) return; const say = run.length ? `${run.length} running` : NL.jobs.size ? "Runs" : ""; if (b.dataset.say !== say) { b.dataset.say = say; b.replaceChildren(...(say ? [button(say, () => trayed(), { icon: run.length ? "play" : "results", kind: "quiet" })] : [])); } if (tray) fill(); };
  const act = j => [j.state === "running" || j.state === "waiting" ? button("", () => NL.ask("/api/stop", { id: j.id }).then(() => poll(true), NL.trouble), { icon: "stop", title: "Stop", kind: "quiet" }) : null, j.saved.length ? button("Open", () => NL.open("run", { id: j.saved[j.saved.length - 1].split("/").pop() }), {}) : null];
  const fill = () => tray.lastChild.replaceChildren(...[...NL.jobs.values()].reverse().slice(0, 40).map(j => el("div", { class: "job" }, el("b", {}, j.title), el("small", {}, j.state === "running" ? j.step || "Running" : { waiting: "Waiting for its turn", done: `Done in ${NL.num(j.seconds)} s`, failed: "It did not work. Open its page to read why.", stopped: "Stopped" }[j.state]), el("div", { class: "acts" }, act(j)), j.state === "running" ? el("div", { class: "bar" }, el("i", { css: { "--p": `${Math.round(j.part * 100)}%` } })) : null)));
  const trayed = () => { if (tray) { tray.remove(); tray = null; return; } tray = el("aside", { class: "jobs", "aria-label": "Runs" }, el("header", {}, "Runs", button("", trayed, { icon: "close", title: "Close", kind: "quiet" })), el("div")); document.body.append(tray); fill(); };
  const poll = async now => {
    clearTimeout(clock); try { const { jobs } = await NL.ask("/api/jobs?since=" + encodeURIComponent(JSON.stringify(since))); for (const j of jobs) { const old = NL.jobs.get(j.id), text = (old ? old.text : "") + j.text; since[j.id] = j.length; const job = { ...j, text: text.slice(-400000) }; NL.jobs.set(j.id, job); if (!old || old.state !== j.state || j.text || old.part !== j.part || old.step !== j.step || JSON.stringify(old.stage) !== JSON.stringify(j.stage)) NL.tell("job", job); if (old && !["done", "failed", "stopped"].includes(old.state) && ["done", "failed", "stopped"].includes(j.state)) { NL.tell("job-end", job); if (j.saved.length) NL.tell("runs"); } } } catch { /* asked again below */ }
    busy(); const run = [...NL.jobs.values()].some(j => j.state === "running" || j.state === "waiting"); clock = setTimeout(poll, run ? 250 : 6000);
  };
  NL.run = async (command, tag = "") => { const j = await NL.ask("/api/command", { command, tag }); NL.jobs.set(j.id, { ...j, stage: {} }); since[j.id] = j.length; poll(); return j; };
  NL.script = async (text, name, tag = "", title = "") => { const j = await NL.ask("/api/script", { text, name, tag, title }); NL.jobs.set(j.id, { ...j, stage: {} }); since[j.id] = j.length; poll(); return j; };
  NL.stop = id => NL.ask("/api/stop", { id }).then(() => poll());

  NL.launch = async at => {
    const state = NL.state = await NL.ask("/api/state"); NL.desk = state.desk || {}; if (NL.desk.theme) document.documentElement.dataset.theme = NL.desk.theme; NL.colours();
    try { tree = NL.desk.tree ? revive(NL.desk.tree) : leaf([tabOf("home")]); } catch { tree = leaf([tabOf("home")]); } settle(); front = leaves()[0]; frames(); poll();
    if (at) { const [page, query = ""] = at.split("?"), params = Object.fromEntries(new URLSearchParams(query)); if (NL.pages[page]) NL.open(page, params); history.replaceState(null, "", "/"); }
    new ResizeObserver(() => frames()).observe(desk); addEventListener("pagehide", () => { remember(); navigator.sendBeacon && Object.keys(held).length && fetch("/api/desk", { method: "POST", keepalive: true, headers: { "X-NeuroLab": "1", "Content-Type": "application/json" }, body: JSON.stringify(held) }); });
    addEventListener("keydown", e => { const c = e.ctrlKey || e.metaKey; if (c && e.key.toLowerCase() === "k") { e.preventDefault(); NL.palette(); } else if (c && e.key === "\\") { e.preventDefault(); cut(front, e.shiftKey ? "col" : "row"); } else if (e.altKey && e.key.toLowerCase() === "w" && front.at) { e.preventDefault(); NL.close(front.at); } else if (e.altKey && /^[1-9]$/.test(e.key)) { const l = leaves()[+e.key - 1]; if (l) { e.preventDefault(); front = l; frames(); } } });
    addEventListener("dragover", e => { if (e.dataTransfer && [...e.dataTransfer.types].includes("Files")) e.preventDefault(); }); addEventListener("drop", e => { if (!e.dataTransfer || !e.dataTransfer.files.length) return; e.preventDefault(); NL.take([...e.dataTransfer.files]); });
  };
  // Files that are dropped on the window: scripts and models open in the Station, recordings go to the data folder.
  NL.bring = async files => { const held = {}; for (const f of files) held[f.name] = await f.text(); const r = await NL.ask("/api/import", { files: held }); NL.open("station", { text: r.text, name: r.name }, { fresh: true }); NL.say(`${r.source} model opened as a program in Neuro. ${r.notes.length ? "What changed on the way is written at its top." : "Change anything and see what happens."}`); };
  NL.take = async files => { const models = files.filter(f => /\.(ode|nml|xml)$/i.test(f.name) && f.size < 2e6); if (models.length) NL.bring(models).catch(NL.trouble); for (const f of files) if (!models.includes(f)) try { if (/\.neuropack$/i.test(f.name)) { await NL.lookInside(f); continue; } if (/\.flow$/i.test(f.name) && f.size < 2e7) { NL.open("canvas", { flow: NL.readFlow(await f.text()), name: f.name, dirty: true }, { fresh: true }); continue; } if (/\.(neuro|py|toml)$/i.test(f.name) && f.size < 2e6) { NL.open("station", { text: await f.text(), name: f.name }, { fresh: true }); continue; } const at = NL.say(`Copying ${f.name}…`, { stay: 0 }), r = await NL.ask("/api/upload?name=" + encodeURIComponent(f.name), f); at.remove(); NL.tell("files"); NL.say(`${f.name} is in your data folder.`, { act: ["Look at it", () => NL.open("tools", { tool: "look", file: r.path })] }); } catch (e) { NL.trouble(e); } };
})(globalThis.NL || (globalThis.NL = {}));
