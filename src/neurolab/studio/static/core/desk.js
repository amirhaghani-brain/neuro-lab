// The desk: three spaces, alone or side by side, and in each of them pages. What is open is still open tomorrow.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, icon = NL.icon, button = NL.button, $ = id => document.getElementById(id), desk = $("desk");

  // -- what is open ---------------------------------------------------------------------------------------------
  // A room is one space with what stands in it: a tree of panes, and in each pane a list of tabs. VIEW says which
  // rooms are in sight, from left to right. The pages of the others stay open, and rest.
  const rooms = {}, open = new Map(), view = { split: "row", kids: ["learn"], size: [1] }; let space = "learn", made = 0, awake = false;
  const leaf = tabs => ({ tabs, at: tabs[0] ? tabs[0].id : null, past: [] }), tabOf = (page, params = {}) => ({ id: `t${Date.now().toString(36)}${++made}`, page, params }), blank = () => leaf([tabOf("home")]);
  const here = () => rooms[space], leaves = n => n.tabs ? [n] : n.kids.flatMap(leaves), panes = (r = here()) => leaves(r.tree);
  const parentOf = (n, from) => { if (from.tabs) return null; if (from.kids.includes(n)) return from; for (const k of from.kids) { const p = parentOf(n, k); if (p) return p; } return null; };
  const roomOf = l => Object.values(rooms).find(r => panes(r).includes(l)), holder = id => Object.values(rooms).flatMap(r => panes(r)).find(l => l.tabs.some(q => q.id === id));
  const narrow = () => innerWidth <= 760, together = () => !narrow() && view.kids.length > 1, inSight = () => narrow() ? [space] : view.kids;
  // Which pages a space takes: its own, and those that belong nowhere.
  const ANYWHERE = ["home", "guide", "settings"], takes = (id, page) => ANYWHERE.includes(page) || NL.SPACES[id].pages.includes(page) || (NL.SPACES[id].more || []).includes(page);
  NL.spaceOf = (page, now = space) => takes(now, page) ? now : Object.keys(NL.SPACES).find(id => takes(id, page)) || now;

  const tidy = n => { if (n.tabs) return n; n.kids = n.kids.map(tidy); const keep = n.kids.map((k, i) => [k, n.size[i]]).filter(([k]) => !(k.tabs && !k.tabs.length)); n.kids = keep.map(k => k[0]); n.size = keep.map(k => k[1]); if (!n.kids.length) return leaf([]); if (n.kids.length === 1) return n.kids[0]; const s = n.size.reduce((a, b) => a + b, 0); n.size = n.size.map(x => x / s); return n; };
  const settle = r => { r.tree = tidy(r.tree); if (!panes(r).some(l => l.tabs.length)) r.tree = blank(); if (!panes(r).includes(r.front)) r.front = panes(r)[0]; if (r.grown && !panes(r).includes(r.grown)) r.grown = null; };
  // L is where the person is now. Its room comes into sight if it was not.
  const face = l => { const r = roomOf(l); if (!r) return; r.front = l; space = r.id; if (!view.kids.includes(space)) { view.kids = [space]; view.size = [1]; } };

  const start = (tab, r) => {
    const host = el("section", { class: "page", role: "region", "aria-label": t((NL.pages[tab.page] || {}).name || tab.page) }), entry = { host, tab, page: null }; open.set(tab.id, entry); desk.append(host);
    const touch = () => { const l = holder(tab.id); if (l && (l !== here().front || roomOf(l) !== here())) { face(l); frames(); } }; host.addEventListener("pointerdown", touch, true); host.addEventListener("focusin", touch);
    const P = NL.pages[tab.page], ctx = { get space() { return (roomOf(holder(tab.id)) || r).id; }, title: text => { tab.title = text; frames(); }, keep: () => { if (entry.page && entry.page.params) tab.params = entry.page.params(); remember(); }, command: () => foot(), tab, open: (page, params, how) => NL.open(page, params, { from: tab.id, ...how }) };
    if (!P) { host.append(el("div", { class: "scroll" }, el("p", { class: "empty" }, "This page is not part of this version of NeuroLab."))); return entry; }
    try { entry.page = P.open(host, tab.params || {}, ctx) || {}; } catch (e) { console.error(e); host.append(el("div", { class: "scroll" }, el("div", { class: "box wide" }, el("h2", {}, "This page could not start"), el("p", {}, e.message)))); entry.page = {}; }
    return entry;
  };
  const stop = id => { const e = open.get(id); if (!e) return; try { if (e.page && e.page.close) e.page.close(); } catch (x) { console.error(x); } e.host.remove(); open.delete(id); };

  // -- where everything goes ------------------------------------------------------------------------------------
  // A space decides how it looks at the edge: a rail on the left (Build), or one line above. Beside another space it is always the line.
  // A space may also have a SIDE: a column of its own that stays while the pages change.
  const LINE = 48, ROW = 38, GAP = 7, railed = r => NL.SPACES[r.id].rail && !together() && !narrow(), sided = (r, w) => !!NL.SPACES[r.id].side && w >= 940 && !narrow();
  // The row of tabs is there in a space that works with tabs, and wherever several pages stand beside each other.
  const rowOf = (l, r) => NL.SPACES[r.id].tabs || panes(r).length > 1 && !r.grown ? ROW : 0;
  const boxes = (n, x, y, w, h, out, cuts) => { if (n.tabs) { out.set(n, [x, y, w, h]); return; } const row = n.split === "row", all = row ? w : h; let at = 0; n.kids.forEach((k, i) => { const s = i === n.kids.length - 1 ? all - at : Math.round(all * n.size[i]); if (row) boxes(k, x + at, y, s - (i < n.kids.length - 1 ? 1 : 0), h, out, cuts); else boxes(k, x, y + at, w, s - (i < n.kids.length - 1 ? 1 : 0), out, cuts); at += s; if (i < n.kids.length - 1) cuts.push([n, i, row ? x + at : x, row ? y : y + at, row ? h : w, all]); }); };
  const turned = () => document.documentElement.dir === "rtl";
  const plan = () => {
    const W = desk.clientWidth, H = desk.clientHeight, ids = inSight(), lands = new Map(), out = new Map(), cuts = []; let at = 0;
    ids.forEach((id, i) => { const last = i === ids.length - 1, w = last ? W - at : Math.round(W * view.size[i]) - GAP; lands.set(id, [at, 0, w, H]); at += w + GAP; if (!last) cuts.push([view, i, at - GAP / 2, 0, H, W]); });
    for (const [id, [x, y, w, h]] of lands) { const r = rooms[id], left = railed(r) ? Math.round(38 + 40 * (NL.desk.text || 1)) : sided(r, w) ? Math.round((NL.SPACES[id].wide || 272) * (.6 + .4 * (NL.desk.text || 1))) : 0, up = railed(r) || narrow() ? 0 : LINE, box = [x + left, y + up, w - left, h - up - (narrow() ? 58 : 0)]; r.edge = [left, up]; if (narrow() || r.grown) out.set(narrow() ? r.front : r.grown, box); else boxes(r.tree, ...box, out, cuts); }
    // From right to left everything stands mirrored.
    if (turned()) { const flip = b => { b[0] = W - b[0] - b[2]; }; lands.forEach(flip); out.forEach(flip); for (const c of cuts) c[2] = c[0].split === "row" ? W - c[2] : W - c[2] - c[4]; }
    return { lands, out, cuts };
  };
  const place = (e, [x, y, w, h]) => Object.assign(e.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" }), under = (l, b) => { const row = rowOf(l, roomOf(l)); return [b[0], b[1] + row, b[2], Math.max(0, b[3] - row)]; };
  let where = new Map(), drawn = new Map();
  const paneOf = (l, r) => {
    const S = NL.SPACES[r.id], many = panes(r).length > 1, list = el("div", { class: "tablist", role: "tablist" }), pane = el("div", { class: `pane${l === here().front ? " front" : ""}`, "data-space": r.id });
    if (!rowOf(l, r)) return pane;
    pane.append(el("div", { class: "tabs" }, list, el("div", { class: "tools" }, S.tabs ? [button("", () => NL.palette({ pane: l }), { icon: "plus", title: t("Open a page here"), kind: "quiet" }), button("", () => cut(l, "row"), { icon: "right", title: t("Split to the right"), kind: "quiet wideonly" }), button("", () => cut(l, "col"), { icon: "down", title: t("Split downwards"), kind: "quiet wideonly" })] : null, many ? button("", () => { r.grown = r.grown ? null : l; frames(); }, { icon: r.grown ? "shrink" : "grow", title: r.grown ? t("Show all panes") : t("Use the whole space"), kind: "quiet wideonly" }) : null)));
    for (const q of S.tabs ? l.tabs : l.tabs.filter(x => x.id === l.at)) {
      const P = NL.pages[q.page] || {}, on = q.id === l.at, name = q.title || t(P.name || q.page), shut = () => S.tabs ? NL.close(q.id) : [...l.tabs].forEach(x => NL.close(x.id));
      const tab = el("div", { class: `tab${on ? " on" : ""}`, role: "tab", tabindex: on ? 0 : -1, "aria-selected": String(on), title: name, css: { "--n": Math.min(name.length, 9) } }, icon(P.icon || "more"), el("span", {}, name), el("button", { type: "button", tabindex: -1, "aria-label": t("Close {0}", name), onclick: e => { e.stopPropagation(); shut(); } }, icon("close")));
      tab.addEventListener("keydown", e => { const i = l.tabs.indexOf(q); if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pickTab(l, q); } if (e.key === "Delete") shut(); const d = ({ ArrowRight: 1, ArrowLeft: -1 }[e.key] || 0) * (turned() ? -1 : 1); if (d && S.tabs) { pickTab(l, l.tabs[(i + d + l.tabs.length) % l.tabs.length]); const f = desk.querySelector(".pane.front .tab.on"); if (f) f.focus(); } });
      tab.addEventListener("auxclick", e => { if (e.button === 1) shut(); }); grab(tab, l, q); list.append(tab);
    }
    return pane;
  };
  const frames = () => {
    Object.values(rooms).forEach(settle); const { lands, out, cuts } = plan(), seen = new Set(); where = out; drawn = new Map(); $("app").classList.toggle("together", together()); $("app").dataset.space = space;
    desk.querySelectorAll(".pane,.divide").forEach(e => e.remove());
    for (const r of Object.values(rooms)) { const box = lands.get(r.id); r.host.hidden = !box; r.host.classList.toggle("here", r.id === space); if (box) { place(r.host, box); edge(r, box); } }
    for (const [l, b] of out) {
      const r = roomOf(l), pane = paneOf(l, r); drawn.set(l, pane); pane.addEventListener("pointerdown", () => { if (here().front !== l) { face(l); frames(); } }); place(pane, b); desk.prepend(pane);
      const q = l.tabs.find(x => x.id === l.at); if (q) { const e = open.get(q.id) || start(q, r); e.host.dataset.space = r.id; place(e.host, under(l, b)); seen.add(q.id); }
    }
    for (const [id, e] of open) { const on = seen.has(id); e.host.classList.toggle("on", on); e.host.inert = !on; if (e.on !== on) { e.on = on; if (e.page && e.page.show) e.page.show(on); } }
    for (const [n, i, x, y, len, all] of cuts) {
      const row = n.split === "row", d = el("div", { class: `divide ${n.split}${n === view ? " wall" : ""}`, role: "separator", tabindex: 0, "aria-orientation": row ? "vertical" : "horizontal", "aria-label": t("Move the border") }); Object.assign(d.style, row ? { left: x + "px", top: y + "px", height: len + "px" } : { left: x + "px", top: y + "px", width: len + "px" });
      const shift = f => { const s = n.size[i] + n.size[i + 1], least = Math.min(s * .45, (n === view ? 340 : 180) / all); n.size[i] = NL.clamp(f, least, s - least); n.size[i + 1] = s - n.size[i]; };
      let from = null; NL.drag(d, { start: e => { from = [row ? e.clientX : e.clientY, n.size[i]]; d.classList.add("on"); }, move: e => { shift(from[1] + (row ? (e.clientX - from[0]) * (turned() ? -1 : 1) : e.clientY - from[0]) / all); slide(d, n, i, row); }, end: () => { frames(); remember(); } });
      d.addEventListener("keydown", e => { const s = { ArrowLeft: -.03, ArrowUp: -.03, ArrowRight: .03, ArrowDown: .03 }[e.key]; if (s) { e.preventDefault(); shift(n.size[i] + (row && turned() ? -s : s)); frames(); remember(); } }); d.addEventListener("dblclick", () => { n.size = n.size.map(() => 1 / n.size.length); frames(); remember(); }); desk.append(d);
    }
    top(); foot();
  };
  // While a border moves, only the boxes change, nothing is made again.
  const slide = (d, n, i, row) => { const { lands, out, cuts } = plan(); for (const [id, b] of lands) { place(rooms[id].host, b); edge(rooms[id], b); } for (const [l, pane] of drawn) { const b = out.get(l); if (!b) continue; place(pane, b); const e = open.get(l.at); if (e) place(e.host, under(l, b)); } const c = cuts.find(q => q[0] === n && q[1] === i); if (c) d.style[row ? "left" : "top"] = (row ? c[2] : c[3]) + "px"; };
  const pickTab = (l, q) => { if (l.at && l.at !== q.id) l.past = [...l.past.filter(x => x !== q.id && x !== l.at), l.at].slice(-12); l.at = q.id; face(l); frames(); remember(); };
  const cut = (l, split, tabs) => { const r = roomOf(l), p = parentOf(l, r.tree), fresh = leaf(tabs || [tabOf("home")]), me = { split, size: [.5, .5], kids: [l, fresh] }; if (!p) r.tree = me; else if (p.split === split) { const i = p.kids.indexOf(l); p.kids.splice(i + 1, 0, fresh); p.size.splice(i, 1, p.size[i] / 2, p.size[i] / 2); } else p.kids[p.kids.indexOf(l)] = me; r.grown = null; face(fresh); frames(); remember(); return fresh; };

  // Dragging a tab: into another row of tabs, or to an edge, where it makes a pane of its own. It may go to another space that takes it.
  const grab = (tab, l, q) => {
    let from = null, ghost = null, drop = null, goal = null; const end = () => { if (ghost) ghost.remove(); if (drop) drop.remove(); ghost = drop = goal = from = null; };
    tab.addEventListener("pointerdown", e => { if (e.button || e.target.closest("button")) return; from = [e.clientX, e.clientY]; tab.setPointerCapture(e.pointerId); });
    tab.addEventListener("pointermove", e => {
      if (!from) return; if (!ghost) { if (Math.hypot(e.clientX - from[0], e.clientY - from[1]) < 7) return; ghost = el("div", { class: "ghost" }, tab.title); document.body.append(ghost); drop = el("div", { class: "drop" }); desk.append(drop); }
      ghost.style.left = e.clientX + 12 + "px"; ghost.style.top = e.clientY + 10 + "px"; const r = desk.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; goal = null; drop.hidden = true;
      for (const [p, [a, b, w, h]] of where) if (x >= a && x < a + w && y >= b && y < b + h && takes(roomOf(p).id, q.page)) { const u = (x - a) / w, v = (y - b) / h, side = y - b < rowOf(p, roomOf(p)) ? "in" : u < .24 ? "left" : u > .76 ? "right" : v > .72 ? "below" : v < .3 ? "above" : "in"; goal = [p, side]; drop.hidden = false; place(drop, side === "left" ? [a, b, w / 2, h] : side === "right" ? [a + w / 2, b, w / 2, h] : side === "below" ? [a, b + h / 2, w, h / 2] : side === "above" ? [a, b, w, h / 2] : [a, b, w, h]); }
    });
    tab.addEventListener("pointerup", () => {
      const g = goal, moved = ghost; end(); if (!moved) { if (l.at !== q.id || here().front !== l) pickTab(l, q); return; } if (!g) return; const [p, side] = g; if (side === "in" && p === l) return; if (p === l && l.tabs.length === 1) return;
      l.tabs.splice(l.tabs.indexOf(q), 1); if (l.at === q.id) l.at = l.tabs.length ? l.tabs[l.tabs.length - 1].id : null; if (side === "in") { p.tabs.push(q); pickTab(p, q); return; }
      const split = side === "left" || side === "right" ? "row" : "col", fresh = cut(p, split, [q]); if (side === "above" || side === (turned() ? "right" : "left")) { const o = parentOf(fresh, roomOf(fresh).tree), i = o.kids.indexOf(fresh); [o.kids[i - 1], o.kids[i]] = [o.kids[i], o.kids[i - 1]]; } frames(); remember();
    }); tab.addEventListener("pointercancel", end);
  };

  // -- opening and closing --------------------------------------------------------------------------------------
  const ORDER = Object.keys(NL.SPACES), room4 = n => desk.clientWidth / n >= 400 && !narrow();
  // Shows a space: alone, or beside those that are in sight if there is room for it.
  const show = (id, beside) => { space = id; if (!view.kids.includes(id)) { const all = ORDER.filter(k => k === id || view.kids.includes(k)); view.kids = beside && room4(all.length) ? all : [id]; view.size = view.kids.map(() => 1 / view.kids.length); } else if (!beside) { view.kids = [id]; view.size = [1]; } };
  NL.space = () => space; NL.inSight = () => [...inSight()];
  NL.go = (id, { beside = false, start: home = false } = {}) => { if (!NL.SPACES[id]) return; const again = id === space && !beside && !together(); show(id, beside); frames(); if (home || again) NL.open("home", {}, { space: id }); remember(); };
  NL.together = ids => { const list = ORDER.filter(k => ids.includes(k)); if (!list.length) return; view.kids = list; view.size = list.map(() => 1 / list.length); if (!list.includes(space)) space = list[0]; frames(); remember(); };

  // Opens a page in the space it belongs to. From a page of another space, that space comes beside this one.
  // HOW: beside (in a pane of its own next to this one), fresh (always a new tab), space (which one, when several take it).
  NL.open = (page, params = {}, { from = null, beside = false, fresh = false, pane = null, space: into = null } = {}) => {
    if (from && from.id) from = from.id; const P = NL.pages[page] || {}, asked = pane || (from && holder(from)) || here().front, was = roomOf(asked).id, id = into || NL.spaceOf(page, was), far = id !== was; if (far || id !== space) show(id, !far || view.kids.includes(id) || !!(from || beside));
    const r = here(), all = panes(r); let l = far || into && into !== was ? r.front : asked; if (far) beside = false;
    const old = !fresh && all.flatMap(q => q.tabs.map(x => [q, x])).find(([, x]) => x.page === page && (P.one || (P.same && P.same(x.params || {}, params))));
    if (old) { const e = open.get(old[1].id), said = Object.keys(params).length; if (said && e && e.page && e.page.take) e.page.take(params); else if (said) { stop(old[1].id); old[1].params = params; } pickTab(...old); return old[1].id; }
    const q = tabOf(page, params); if (beside && !narrow()) { const others = all.filter(x => x !== l); if (others.length && all.length > 2) l = others[others.length - 1]; else if (others.length) l = others[0]; else { cut(l, desk.clientWidth > desk.clientHeight * 1.1 ? "row" : "col", [q]); return q.id; } }
    if (NL.SPACES[id].tabs) { if (l.tabs.length === 1 && l.tabs[0].page === "home" && page !== "home" && !fresh) { stop(l.tabs[0].id); l.tabs = []; l.at = null; } }
    // Without a row of tabs the last pages stay open behind this one, for the way back.
    else while (l.tabs.length > 5) { const o = l.tabs.find(x => x.id !== l.at); stop(o.id); l.tabs.splice(l.tabs.indexOf(o), 1); l.past = l.past.filter(x => x !== o.id); }
    l.tabs.push(q); if (r.grown && r.grown !== l) r.grown = null; pickTab(l, q); return q.id;
  };
  NL.close = id => { const l = holder(id); if (!l) return; const i = l.tabs.findIndex(q => q.id === id), e = open.get(id); if (e && e.page && e.page.leave && e.page.leave() === false) return; stop(id); l.tabs.splice(i, 1); l.past = l.past.filter(x => x !== id); if (l.at === id) { const back = l.past.pop(); l.at = back || (l.tabs.length ? l.tabs[Math.min(i, l.tabs.length - 1)].id : null); } frames(); remember(); };
  NL.back = (id = space) => { const l = rooms[id].front, x = l.past.pop(), q = l.tabs.find(k => k.id === x); if (!q) return; l.at = q.id; face(l); frames(); remember(); };
  NL.front = () => { const l = here().front; return l && l.at ? open.get(l.at) : null; };
  NL.split = way => cut(here().front, way);

  // -- the edge of a space ----------------------------------------------------------------------------------------
  const near = (r, page) => panes(r).flatMap(l => l.tabs.map(q => [l, q])).reverse().find(([, q]) => q.page === page), PART = { canvas: "station", run: "results", export: "station" };
  const goto = (r, p, e) => { const old = near(r, p); if (e.ctrlKey || e.metaKey) NL.open(p, {}, { fresh: true, beside: true, space: r.id }); else if (old) pickTab(...old); else NL.open(p, {}, { space: r.id }); };
  const link = (r, p) => el("button", { type: "button", "data-page": p, title: t(p === "home" ? NL.SPACES[r.id].about : NL.pages[p].about), onclick: e => goto(r, p, e) }, icon(p === "home" ? NL.SPACES[r.id].icon || "home" : NL.pages[p].icon), el("span", {}, t(p === "home" ? NL.SPACES[r.id].home : NL.pages[p].short || NL.pages[p].name)));
  const edge = (r, [, , w]) => {
    const S = NL.SPACES[r.id], rail = railed(r), kind = rail ? "rail" : "line", list = ["home", ...S.pages.filter(p => NL.pages[p])], mark = `${kind}${together()}${NL.desk.language}`;
    if (r.mark !== mark) {
      r.mark = mark; const links = el("nav", { class: "links", "aria-label": t(S.name) }, list.map(p => link(r, p))), back = rail ? null : button("", () => NL.back(r.id), { icon: "back", title: t("Back"), kind: "quiet back" });
      const ends = together() ? [button("", () => NL.go(r.id), { icon: "grow", title: t("Only {0}", t(S.name)), kind: "quiet" }), button("", () => NL.together(view.kids.filter(k => k !== r.id)), { icon: "close", title: t("Put {0} away", t(S.name)), kind: "quiet" })] : [];
      const bar = el("header", { class: `edge ${kind}` }, together() ? el("b", { class: "roomname" }, t(S.name)) : null, back, links, ends.length ? el("div", { class: "ends" }, ends) : null); r.bar.replaceWith(bar); r.bar = bar;
    }
    r.bar.classList.toggle("tight", w < Math.max(640, 170 + 94 * list.length) * (.5 + .5 * (NL.desk.text || 1))); const [left, up] = r.edge; r.side.hidden = !sided(r, w); if (!r.side.hidden) { Object.assign(r.side.style, { top: up + "px", width: left + "px" }); if (!r.sideMade) r.sideMade = S.side(r.side) || {}; }
    const l = r.front, now = l && l.tabs.find(q => q.id === l.at), at = now ? list.includes(now.page) ? now.page : PART[now.page] || "" : "", back = r.bar.querySelector(".back"); if (back) back.hidden = !l || !l.past.some(x => l.tabs.some(q => q.id === x));
    r.bar.querySelectorAll("[data-page]").forEach(b => { const on = b.dataset.page === at; b.classList.toggle("on", on); if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  };

  // -- the top and the foot of the window ---------------------------------------------------------------------------
  const PAIRS = [[["learn", "build"], "A lesson beside your own program"], [["learn", "work"], "A project beside a real recording"], [["work", "build"], "An answer beside the model that explains it"], [["learn", "work", "build"], "The whole ecosystem"]];
  const names = ids => ids.map(k => t(NL.SPACES[k].name)).join(" + "), pairs = at => NL.menu(at, [t("Side by side"), ...PAIRS.filter(([ids]) => room4(ids.length)).map(([ids, why]) => ({ name: names(ids), note: t(why), icon: ids.length > 2 ? "columns" : "right", go: () => NL.together(ids) })), ...(together() ? ["-", ...view.kids.map(k => ({ name: t("Only {0}", t(NL.SPACES[k].name)), icon: "grow", go: () => NL.go(k) }))] : [])]);
  const top = () => {
    const box = $("top"); if (box.dataset.language !== `${NL.desk.language}`) {
      box.dataset.language = `${NL.desk.language}`;
      box.replaceChildren(el("button", { type: "button", class: "mark", title: t("Start"), "aria-label": t("Start"), onclick: () => NL.open("home", {}, { space }) }, el("img", { src: "/static/mark.svg", alt: "", width: 28, height: 28 })),
        el("nav", { class: "spaces", "aria-label": t("Spaces") }, ORDER.map((id, i) => { const S = NL.SPACES[id]; return el("span", { "data-space": id }, el("button", { type: "button", class: "name", title: `${t(S.about)} (Ctrl Alt ${i + 1})`, onclick: e => NL.go(id, { beside: e.shiftKey || e.ctrlKey || e.metaKey }) }, t(S.name)), button("", () => NL.go(id, { beside: true }), { icon: "right", title: t("Put {0} beside", t(S.name)), kind: "quiet aside" })); })),
        button(t("Together"), e => pairs(e.currentTarget), { icon: "columns", title: t("Two or three spaces side by side"), kind: "quiet pairs" }), el("span", { class: "gap" }), el("span", { id: "busy" }),
        el("button", { type: "button", class: "finder", title: "Ctrl K", onclick: () => NL.palette() }, icon("search"), el("span", {}, t("Find anything")), el("kbd", {}, "Ctrl K")),
        button("", () => NL.look({ theme: NL.isDark() ? "light" : "dark" }), { icon: "sun", title: t("Light or dark"), kind: "quiet" }), button("", () => NL.open("settings"), { icon: "you", title: t("You: your answers, the look, the text size"), kind: "quiet" })); NL.tell("busy");
    }
    box.querySelectorAll("[data-space]").forEach(s => { const seen = inSight().includes(s.dataset.space); s.classList.toggle("on", seen); s.classList.toggle("here", s.dataset.space === space); s.lastChild.hidden = seen; if (seen) s.firstChild.setAttribute("aria-current", "true"); else s.firstChild.removeAttribute("aria-current"); });
  };
  const foot = () => {
    // The row is there when it has something to say: the command of this page, or the arrangement of the tabs.
    const box = $("foot"), e = NL.front(), text = e && e.page && e.page.command ? e.page.command() || "" : "", says = NL.SPACES[space].tabs || text && NL.level() !== "new"; $("app").classList.toggle("nofoot", narrow() || !says || !inSight().some(id => NL.SPACES[id].foot));
    if (!box.childElementCount) { const code = el("code", { dir: "ltr" }), copy = button("", () => navigator.clipboard.writeText(code.textContent).then(() => NL.say(t("Copied. Paste it in a terminal to get the same result there.")), NL.trouble), { icon: "copy", title: t("Copy the command"), kind: "quiet" }); box.append(el("div", { class: "now" }, code, copy), button(t("Layout"), ev => layouts(ev.currentTarget), { icon: "desk", kind: "quiet layout" })); }
    const now = box.querySelector(".now"); now.firstChild.textContent = text; now.lastChild.hidden = !text; box.querySelector(".layout").hidden = !NL.SPACES[space].tabs;
  };
  NL.foot = foot;

  // -- arrangements, and memory ------------------------------------------------------------------------------------------
  const two = (a, b, size) => ({ split: "row", size, kids: [leaf([tabOf(a)]), leaf([tabOf(b)])] });
  const LAYOUTS = [["One page", () => blank()], ["Station and canvas", () => two("station", "canvas", [.4, .6])], ["Station with the brain", () => two("station", "brain", [.56, .44])], ["Models, Station, brain", () => ({ split: "row", size: [.5, .5], kids: [leaf([tabOf("models")]), { split: "col", size: [.5, .5], kids: [leaf([tabOf("station")]), leaf([tabOf("brain")])] }] })], ["Station with the guide", () => two("station", "guide", [.6, .4])]];
  const use = n => { const r = here(), old = r.tree; r.tree = n; r.front = panes(r)[0]; r.grown = null; leaves(old).forEach(l => l.tabs.forEach(q => stop(q.id))); frames(); remember(); };
  const strip = n => n.tabs ? { tabs: n.tabs.map(q => ({ page: q.page, params: q.params, title: q.title })), at: Math.max(0, n.tabs.findIndex(q => q.id === n.at)) } : { split: n.split, size: n.size.map(s => +s.toFixed(4)), kids: n.kids.map(strip) };
  const revive = (n, id) => { if (n.tabs) { const held = n.tabs[n.at], keep = n.tabs.filter(q => NL.pages[q.page] && takes(id, q.page)), l = leaf(keep.map(q => ({ ...tabOf(q.page, q.params || {}), title: q.title }))); l.at = (l.tabs[Math.max(0, keep.indexOf(held))] || {}).id || null; return l; } return { split: n.split === "col" ? "col" : "row", size: n.size, kids: n.kids.map(k => revive(k, id)) }; };
  const layouts = at => NL.menu(at, [t("Arrange this space"), ...LAYOUTS.map(([name, make]) => ({ name: t(name), go: () => use(make()) })), "-", ...(NL.desk.layouts || []).map(l => ({ name: l.name, note: t("yours"), go: () => use(tidy(revive(l.tree, space))) })), { name: t("Keep this arrangement"), icon: "plus", go: () => { const name = `Arrangement ${(NL.desk.layouts || []).length + 1}`; NL.keep({ layouts: [...(NL.desk.layouts || []), { name, tree: strip(here().tree) }].slice(-12) }); NL.say(`Kept as “${name}”.`); } }]);
  const remember = () => { if (!here()) return; for (const [, e] of open) if (e.page && e.page.params) try { e.tab.params = e.page.params(); } catch { /* it keeps what it had */ } NL.keep({ space, view: { kids: view.kids, size: view.size.map(s => +s.toFixed(4)) }, spaces: Object.fromEntries(Object.values(rooms).map(r => [r.id, strip(r.tree)])) }); };
  NL.rememberNow = remember; NL.remember = NL.later(remember, 800);

  // Puts back what was open. Before there were spaces, one arrangement held everything: each page goes where it belongs.
  NL.arrange = () => {
    const kept = NL.desk.spaces || {}, old = NL.desk.spaces ? null : NL.desk.tree, back = (n, id) => { try { return n ? tidy(revive(n, id)) : blank(); } catch { return blank(); } }, pagesOf = n => n.tabs ? n.tabs : n.kids.flatMap(pagesOf);
    for (const [id] of Object.entries(NL.SPACES)) { const host = el("section", { class: "room", "data-space": id }), bar = el("header"), side = el("aside", { class: "shelf", hidden: true }); host.append(bar, side); desk.append(host); rooms[id] = { id, host, bar, side, tree: back(kept[id], id), front: null, grown: null, edge: [0, 0] }; }
    if (old) { try { for (const q of pagesOf(old)) { if (ANYWHERE.includes(q.page) || !NL.pages[q.page]) continue; const id = NL.spaceOf(q.page, "learn"), l = panes(rooms[id])[0]; l.tabs = [...l.tabs.filter(x => x.page !== "home"), { ...tabOf(q.page, q.params || {}), title: q.title }]; l.at = l.tabs[l.tabs.length - 1].id; } } catch (e) { console.error(e); } }
    const saw = ((NL.desk.view || {}).kids || []).filter(k => NL.SPACES[k]); space = NL.SPACES[NL.desk.space] ? NL.desk.space : "learn"; view.kids = saw.length && saw.includes(space) ? saw : [space]; view.size = saw.length === view.kids.length && (NL.desk.view.size || []).length === saw.length ? NL.desk.view.size : view.kids.map(() => 1 / view.kids.length);
    new ResizeObserver(() => { if (!awake) return; if (!narrow() && view.kids.length > 1 && !room4(view.kids.length)) { view.kids = [space]; view.size = [1]; } frames(); }).observe(desk);
  };
  NL.frames = () => { awake = true; frames(); };
  NL.pickPane = i => { const l = panes()[i]; if (!l) return false; face(l); frames(); return true; };
})(globalThis.NL || (globalThis.NL = {}));
