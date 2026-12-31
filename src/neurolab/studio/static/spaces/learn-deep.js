// The path of Learn in space: the network of the projects, and a camera that stands before the one you look at.
// The places come from NL.grove. This file finds a good view of every cell, flies between them, and lets new cells grow.
"use strict";
(NL => {
  const t = NL.t, el = NL.el, { max, min, abs, hypot, round, PI } = Math, calm = () => NL.calm.matches, FLY = 860, YOUNG = .5;
  const hit = (a, b, d = 0) => a[0] - d < b[2] && a[2] + d > b[0] && a[1] - d < b[3] && a[3] + d > b[1];

  // PAGE is what learn.js made: { root, walk, land, stops, say, quiet, all, me, choose, begin }. LOST is told when the browser takes the picture away.
  NL.learnDeep = ({ root, land, stops, say, me, choose, begin }, lost) => {
    const canvas = el("canvas", { "aria-hidden": "true" }); land.prepend(canvas); let w; try { w = new NL.World(canvas); } catch (e) { canvas.remove(); throw e; }
    const home = NL.button("", () => show(me.sel), { icon: "fit", title: t("Back to where you were"), kind: "back" }); home.hidden = true; land.append(home);
    let rows = [], cells = null, views = [], every = null, sizes = [], on = true, busy = 0, clock = 0, over = null, quick = false;
    const cell = i => cells.get(i < 0 ? "you" : rows[i + 1].key), box = (n, a = canvas.getBoundingClientRect(), b = n.getBoundingClientRect()) => [b.left - a.left, b.top - a.top, b.right - a.left, b.bottom - a.top];

    // -- where the camera stands --
    // The part of the window that belongs to the picture: beside the words, or above them.
    const free = () => { const W = canvas.clientWidth, H = canvas.clientHeight, q = box(say), way = root.dataset.way, rtl = getComputedStyle(root).direction === "rtl"; return { words: way === "wide" ? rtl ? [q[0] - 30, 0, W, H] : [0, 0, q[2] + 30, H] : way === "down" ? [0, q[1] + 30, W, H] : [0, 0, 0, 0], room: way === "down" ? [12, 10, W - 12, q[1] + 26] : rtl ? [14, 12, (way === "wide" ? q[0] - 30 : q[0]) - 8, H - 14] : [(way === "wide" ? q[2] + 30 : q[2]) + 8, 12, W - 14, H - 14] }; };
    // For every cell the view that shows most of the network: many cells in the room beside the words, the way on ahead, nothing large in
    // front of the lens, and no axon behind the words. It is found by trying, and is the same every time.
    const look = () => {
      const W = canvas.clientWidth, H = canvas.clientHeight, { words, room } = free(), way = root.dataset.way, rtl = getComputedStyle(root).direction === "rtl" ? -1 : 1, spots = rows.map(r => r.at), out = [], sway = w.sway, mid = [(room[0] + room[2]) / 2, way === "wide" ? H * .5 : (room[1] + room[3]) / 2]; w.sway = [0, 0];
      const shift = [mid[0] / W * 2 - 1, 1 - mid[1] / H * 2], D = 58 * (way === "wide" ? 1 : .94), inside = (x, y, b, m = 0) => x > b[0] + m && x < b[2] - m && y > b[1] + m && y < b[3] - m; let was = .4;
      for (let i = 1; i < rows.length; i++) {
        let best = null, top = -1e9; const at = spots[i];
        for (const pitch of [-.52, -.4, -.28, -.16, -.04]) for (let k = 0; k < 60; k++) {
          const yaw = k / 60 * 2 * PI, v = { at, yaw, pitch, dist: D, shift, roll: 0, blur: .6 }, M = w.lens(v), P = spots.map(p => w.project(p, M)), seen = []; let s = -.5 * abs(pitch + .3) - .22 * abs(((yaw - was + PI) % (2 * PI) + 2 * PI) % (2 * PI) - PI);
          for (let j = 0; j < P.length; j++) {
            if (j === i) continue; const [x, y, z] = P[j], far = z / M.d, near = abs(j - i), worth = j === i + 1 ? 2.4 : near === 1 ? 1.9 : near === 2 ? 1 : .55; if (z <= 0) continue; if (near === 1 && way !== "down") s += (j > i ? 1.5 : .6) * max(-1, min(1, rtl * (j - i) * (x - mid[0]) / 160));
            if (far < .62) { if (x > -.35 * W && x < 1.35 * W && y > -.35 * H && y < 1.35 * H) s -= 2.6; continue; }
            if (inside(x, y, words)) { s -= 1.5; continue; } if (!inside(x, y, room, 18)) continue; const d = hypot(x - mid[0], y - mid[1]); s += worth * (rows[j].done ? 1.7 : 1) * (far > 3.4 ? .5 : 1) - (d < min(W, H) * .16 ? 1.6 : 0); for (const q of seen) if (abs(q[0] - x) < 118 && abs(q[1] - y) < 40) s -= .8; seen.push([x, y]);
          }
          for (const j of [i - 1, i, i + 1]) if (j > 0 && j < spots.length) for (let m = 1; m < 8; m++) { const [x, y, z] = w.project(spots[j].map((a, c) => a + (spots[j - 1][c] - a) * m / 8), M); if (z > 0 && inside(x, y, words)) s -= .45; }
          if (s > top) { top = s; best = v; }
        }
        was = best.yaw; out.push(best);
      }
      w.sway = sway; views = out; const lit = rows.slice(1); every = NL.grove.best(w, lit, [room[0] + 50, room[1] + 60, room[2] - 60, room[3] - 70]);
    };
    const viewOf = i => i < 0 ? { ...views[0], at: rows[0].at } : me.over && !me.news && i === me.n ? every : views[i];
    const show = (i, smooth = true) => {
      if (!views.length || busy) return; home.hidden = true; dress(smooth); const v = viewOf(i); if (!v) return; if (!smooth) { w.view(v); return; }
      if (calm()) { canvas.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 90, fill: "forwards" }).onfinish = () => { w.view(v); canvas.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 130, fill: "forwards" }); }; return; }
      w.turnTo(v, FLY);
    };
    // The cell you look at is seen clearly, also when its project is still to come.
    const dress = smooth => { const to = rows.slice(1).map((r, i) => { const L = NL.grove.looks(r, { young: YOUNG }); if (i === me.sel) L.faint = min(L.faint, .22); if (r.next) L.life = .1; return [cells.get(r.key), L, r]; }), was = to.map(([c]) => ({ ...c })); w.move(smooth && !calm() ? 420 : 0, k => to.forEach(([c, L], i) => { for (const n in L) c[n] = was[i][n] + (L[n] - was[i][n]) * k; })); };

    // -- the names: beside their cells, fewer where they would cover each other --
    const names = () => {
      const M = w.shot, W = canvas.clientWidth, H = canvas.clientHeight, px = H * M.f / 2, held = [free_.words], order = rows.slice(1).map((_, i) => i).sort((a, b) => rank(a) - rank(b));
      for (const i of order) {
        const c = cell(i), li = stops.children[i], [x, y, z] = w.project(c.at, M), [a, h] = sizes[i], r = px * c.size * 1.25 / max(1, z), dx = max(8 - x + a / 2, 0) || min(W - 8 - x - a / 2, 0), b = [x + dx - a / 2, y + r, x + dx + a / 2, y + r + h], ok = z > M.d * .4 && abs(dx) < a * .4 && b[1] > 2 && b[3] < H - 2 && !held.some(q => hit(q, b, 5)) && !busy;
        if (ok) held.push(b); const far = max(0, min(1, (z / M.d - 1) / 2.2)); li.style.setProperty("--see", ok ? (1 - .36 * far).toFixed(2) : 0); li.style.setProperty("--dx", `${dx.toFixed(1)}px`); li.classList.toggle("gone", !ok);
      }
    };
    // The picture fades away under the words, however it is turned.
    const veil = () => { const { words: q } = free_, W = canvas.clientWidth, rtl = getComputedStyle(root).direction === "rtl", x = (rtl ? W - q[0] : q[2]) - 46; land.style.setProperty("--veil", root.dataset.way === "wide" ? `linear-gradient(to ${rtl ? "left" : "right"},${[[0, 100], [.18, 90], [.4, 60], [.62, 28], [.82, 8], [1, 0]].map(([k, part]) => `color-mix(in srgb,var(--bg) ${part}%,transparent) ${round(x + k * 220)}px`).join()})` : "none"); };
    let free_ = { words: [0, 0, 0, 0] }; const rank = i => i === me.sel ? -3 : i === over ? -2 : i === me.n ? -1 : abs(i - me.sel);
    w.after = names;

    // -- drawing --
    let offs = []; const draw = fresh => {
      const plan = NL.grove.plan({ lessons: NL.projectRows() }); rows = plan; cells = NL.grove.put(w, rows, { young: YOUNG }).cells;
      offs.forEach(f => f()); offs = [...stops.children].map((li, i) => w.label(li, () => cell(i).at, { up: -1.25 * cell(i).size })); sizes = [...stops.children].map(li => [li.firstChild.offsetWidth, li.firstChild.offsetHeight]);
      look(); free_ = free(); veil(); dress(false); if (!busy) { if (fresh || home.hidden) show(me.sel, false); } again(); w.wake();
    };

    // -- what is new grows --
    // LIST: the projects that were finished since you were here, in their order. The axon grows from the cell before, the camera flies along with it,
    // the cell opens and fires, and the next one begins to grow. Several of them grow one after the other while the camera draws back. All of it takes less than 4 s.
    const grow = async list => {
      if (!on || document.hidden || calm() || !list.length) return; const now = busy = list[list.length - 1] + 1, i = now - 1, one = list.length === 1, news = list.map(cell), after = !me.over && !list.includes(me.n) ? cell(me.n) : null, ms = x => quick ? 90 : x, open = after ? after.grow : 0; quick = false; home.hidden = true; clearTimeout(clock);
      const end = one ? me.over ? every : views[i] : NL.grove.hold(w, [rows[list[0]], ...list.map(k => rows[k + 1]), ...(after ? [after.row] : [])], (([a, b, c, d]) => [a + 60, b + 70, c - 70, d - 80])(free().room), { yaw: views[list[0]].yaw, pitch: -.42, least: 60, blur: .4 });
      for (const c of news) { c.grow = c.life = c.charge = 0; c.way.grow = 0; } if (after) after.grow = after.way.grow = 0; const ideas = [...cells.values()].flatMap(c => c.ideas).filter(l => l.on && (news.includes(l.from) || news.includes(l.to))); for (const l of ideas) l.grow = 0; w.view(viewOf(list[0] - 1)); land.classList.add("grows");
      if (one) await w.sprout(news[0].way, end, { ms: ms(2900), close: 13 });
      else { const each = 2700 / list.length; await Promise.all([w.turnTo(end, ms(2800)), ...news.map(async (c, k) => { await w.move(ms(each * k), () => {}); await w.move(ms(each), x => { c.way.grow = min(1, x * 1.35); c.grow = max(0, (x - .55) / .45); c.life = .8 * c.grow; }); })]); }
      // It fires, and what comes next opens.
      if (w.closed) return; for (const c of news) { c.grow = c.way.grow = 1; c.life = .8; } land.classList.remove("grows"); await Promise.all([w.move(ms(950), k => { for (const c of news) c.flash = (1 - k) * min(1, k * 8); for (const l of ideas) l.grow = k; }, x => x), after ? w.move(ms(950), k => { after.way.grow = min(1, k * 1.25); after.way.pulse = -1; after.grow = open * max(0, (k - .5) / .5); }) : null]);
      busy = 0; for (const c of news) c.flash = 0; if (!on || w.closed) return; dress(true); w.wake(); again();
    };
    const hurry = () => { if (busy && !quick) { quick = true; w.hurry(9); } }; root.addEventListener("pointerdown", hurry, true); document.addEventListener("keydown", hurry, true);

    // -- at rest: now and then one spike runs to the next cell, while somebody looks --
    const last = () => cells && !me.over ? cell(me.n) : null, again = () => { clearTimeout(clock); if (on && !document.hidden && !calm() && !w.software && last()) clock = setTimeout(beat, 5200); };
    const beat = () => { const c = last(), l = c && c.way; if (!l || busy || w.moves.size) return again(); w.move(1700, k => { l.power = .75; l.pulse = k >= 1 ? -1 : k * (l.long + l.tail * 2); c.flash = k > .8 ? .4 * (1 - abs(k - .9) * 10) : 0; }, x => x).then(again); };

    const seen = () => { if (document.hidden || !on) { clearTimeout(clock); w.stop(); } else { w.wake(); again(); } }; document.addEventListener("visibilitychange", seen); NL.calm.addEventListener("change", seen);
    const unhand = w.hands({ near: 13, far: 330, on: {
      turn: () => { if (!busy) home.hidden = false; },
      over: c => { const i = c && c.row ? rows.indexOf(c.row) - 1 : -1; canvas.style.cursor = i >= 0 ? "pointer" : ""; const k = i >= 0 ? i : null; if (k !== over) { over = k; [...stops.children].forEach((li, j) => li.classList.toggle("over", j === k)); w.wake(); } },
      pick: (c, e) => { const i = c && c.row ? rows.indexOf(c.row) - 1 : -1, r = canvas.getBoundingClientRect(); if (i < 0 || busy || hit(free_.words, [e.clientX - r.left, e.clientY - r.top, e.clientX - r.left, e.clientY - r.top])) return; if (i === me.sel) begin(NL.lessons[i]); else choose(i); },
    } });
    canvas.addEventListener("nolight", lost);
    return {
      deep: true, draw, show, grow, colours: () => { w.colours(); draw(); }, world: w, get on() { return on; }, get running() { return on && !document.hidden && !!w.due; },
      seen: yes => { on = yes; seen(); },
      // The next cell fires, and then its project opens.
      fire: go => { if (calm() || busy) return go(); const c = cell(me.n); w.move(420, k => { c.flash = k; c.charge = max(c.charge, k); }); setTimeout(() => { go(); c.flash = 0; }, 260); },
      close: () => { clearTimeout(clock); document.removeEventListener("visibilitychange", seen); NL.calm.removeEventListener("change", seen); unhand(); root.removeEventListener("pointerdown", hurry, true); document.removeEventListener("keydown", hurry, true); offs.forEach(f => f()); w.close(); canvas.remove(); home.remove(); for (const li of stops.children) li.removeAttribute("style"); },
    };
  };
})(globalThis.NL || (globalThis.NL = {}));
