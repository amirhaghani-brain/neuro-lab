// The welcome in 3D. The questions are cells in one piece of tissue, the way between two of them is a flight behind the spike, and
// the last one leads to the first cell of the person's own network. What it has to do for welcome.js is written there.
"use strict";
(NL => {
  const el = NL.el, V = NL.V3, { add, sub, mul, len, unit, cross } = V, { sin, cos, max, min, abs, exp, PI } = Math, clamp = NL.clamp, soft = x => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); }, mixed = (a, b, k) => a + (b - a) * k;
  const LENS = 1 / Math.tan(.3), OVER = [.2, -1.05], FAINT = .5;       // the view of the whole network, turned so that no neuron hides another
  // Each flight has a character of its own. TURN: how far to the side of the view it leaves; FAR and RISE: where the next cell is; OPEN: how
  // much further the view turns until it stands before that cell; VIA: places on the way, as [part of the way, height, to the side].
  const FLIGHTS = [
    { name: "dive", turn: .80, far: 88, rise: -44, open: .95, via: [[.30, 5, 3], [.66, -27, -5]], ms: 3000, near: 17 },
    { name: "climb", turn: .72, far: 82, rise: 40, open: .90, via: [[.28, -9, 5], [.68, 20, 4]], ms: 3000, near: 16 },
    { name: "pass", turn: .78, far: 100, rise: -6, open: .85, via: [[.32, -5, -2], [.68, 1, 3]], ms: 2300, near: 15, by: true }];

  // The last three flights in this order. What lies before them is only passed when a question is taken back.
  const flight = (k, n) => FLIGHTS[k < n - 3 ? 1 : k - n + 3];

  NL.sight = NL.sight || {};
  NL.sight.deep = ({ host, lost }) => {
    const canvas = el("canvas", { class: "space" }); host.replaceChildren(canvas); let w; try { w = new NL.World(canvas, { dust: 200 }); } catch (e) { canvas.remove(); throw e; } canvas.addEventListener("nolight", lost);
    let F = null, n = 0, cells = [], links = [], views = [], tissue = [], rows = [], net = null, over = null, drop = [], timer = 0, shut = false, told = "", coming = null;

    // -- where everything stands --
    // The way is laid out from the first question on, and then moved so that the root of the network is at zero, where the grove puts it.
    const way = side => {
      const at = [[0, 0, 0]], turns = Array.from({ length: n }, (_, k) => flight(k, n)).reduce((q, f) => q + f.turn + f.open, 0), yaw = [OVER[0] - side * (turns + .45)], pitch = [], how = []; for (let k = 0; k < n; k++) { const f = how[k] = { ...flight(k, n) }, h = yaw[k] + side * f.turn, a = at[k]; at.push([a[0] + sin(h) * f.far, a[1] + cos(h) * f.far, a[2] + f.rise]); yaw.push(h + side * f.open); how[k].h = h; }
      for (let k = 0; k <= n; k++) pitch.push([-.05, .07, -.08, .04][(k - n + 9) % 4]); const home = at[n]; return { at: at.map(p => sub(p, home)), yaw, pitch, how };
    };
    const build = () => {
      const { W, H, u, rtl, up, low } = F, side = rtl ? -1 : 1, R = 29 * u, D = H / 2 * LENS / R, roll = NL.lots(41); w.remove(...cells, ...links, ...tissue); cells = []; links = []; tissue = []; const A = way(side);
      views = A.at.map((at, k) => { const b = k < n ? F.spots[k].body : [W / 2, H / 2]; return { at, yaw: A.yaw[k], pitch: A.pitch[k], dist: D, roll: 0, shift: [b[0] / W * 2 - 1, 1 - b[1] / H * 2], blur: 1.5, haze: D * 1.15, fit: false }; });
      F.spots.forEach(({ ends, body: b, top }, k) => {
        const G = views[k], deep = [-5, 4, -1, 6, -4, 3], M = w.lens(G), to = ends.map(([x, y], i) => { const d = deep[(i + k) % 6] * (up ? .6 : 1); return up ? [w.place(mixed(x, b[0], .62), mixed(y, b[1], .60), D + d * .4, G), w.place(x, mixed(y, b[1], .26), D + d * .8, G), w.place(x, y, D + d, G)] : [w.place(mixed(x, b[0], .52), mixed(y, b[1], .30), D + d * .8, G), w.place(x, y, D + d, G)]; });
        // No other branch grows to where the words are, or the trace of the voltage.
        const edge = up ? 0 : ends[0][0] + side * 30, free = d => up ? V.dot(d, M.up) > -.25 : V.dot(d, M.rt) * side > -.5, room = q => { const [x, y] = w.project(add(G.at, q), M), a = rtl ? W - x : x; return !(y > 6 && y < 60 && (a > W - 128 || (up && a < 150))) && (up ? y < top - 6 : (x - edge) * side > 0 && !(low ? (a > W - 230 && y > H - 104) || (a < W * .66 && y > H - 50) : a > W - 330 && y > H - 176)); };
        cells.push(w.cell({ at: G.at, seed: 11 + k * 13, to, free, room, reach: 14.5, grow: k > F.at ? .3 : 1 }));
      });
      const some = id => [1, 2, 3].map(i => ({ id: `${id}${i}`, title: "" })), lessons = (NL.lessons || []).map(L => ({ id: L.id, title: L.title, share: 0 })); rows = NL.grove.plan({ lessons, works: some("work"), builds: some("build") }); for (const r of rows) if (r.key !== "you") { r.done = false; r.share = 0; } if (!net) { net = NL.grove.put(w, rows, { faint: FAINT }).cells; for (const r of rows) if (!r.from || r.from === "you") net.get(r.key).fine = 2; }
      for (const c of net.values()) { c.grow = 0; c.life = 0; if (c.way) c.way.grow = 0; for (const l of c.ideas) { l.grow = l.glow = 0; l.faint = FAINT; } }
      for (let k = 0; k < n; k++) { const f = A.how[k], a = views[k].at, b = views[k + 1].at, go = [sin(f.h), cos(f.h), 0], off = [cos(f.h), -sin(f.h), 0]; links.push(w.link(cells[k], k + 1 < n ? cells[k + 1] : net.get("you"), { via: f.via.map(([s, z, o]) => add(add([a[0], a[1], a[2] + z], go, f.far * s), off, o * side)), thick: .14, seed: 3 + k })); links[k].how = f; }
      // The tissue around them: cells without a name, out of focus, or fainter where the picture has no focus, never in the way of a flight or of a question.
      const seen = views.slice(0, n).map(G => w.lens(G)), front = p => seen.some(M => { const [x, y, z] = w.project(p, M), m = 17 * R * D / max(12, z), a = rtl ? W - x : x; return (!up && z > 0 && z < D * 3 && a > W - (low ? 260 : 370) && a < W && y > H - (low ? 130 : 210) && y < H + m) || (z > -16 && z < D * (up ? 1.9 : 1.3) && (z < 16 || (x > -m && x < W + m && y > -m && y < H + m))); });
      const clear = (p, far) => !front(p) && views.every(G => len(sub(p, G.at)) > 24) && links.every(l => l.line.every(([q]) => len(sub(p, q)) > far)) && tissue.every(c => len(sub(p, c.at)) > 17), still = w.plain ? .35 : 0, plant = (p, far, size = 1) => { if (clear(p, far)) tissue.push(w.cell({ at: p, seed: 5 + tissue.length * 7, size, faint: still, deaf: true })); };
      views.slice(0, n).forEach((G, k) => { for (const [x, y, z, s] of [[.94, .20, 1.9, 1.1], [.56, .08, 2.2, 1], [.72, .90, 1.9, 1], [.40, .80, 2.4, 1.2], [.12, .30, 2.6, 1.1], [1.12, .56, 2.3, 1.2], [.66, .52, 3, 1.2]]) plant(w.place((rtl ? 1 - x : x) * W, y * H, D * z, G), 15, s); });
      for (const l of links) { const f = l.how; if (f.by) { const [p, d] = w.along(l, .56), o = unit(cross(d, [0, 0, 1])); tissue.push(w.cell({ at: add(add(p, o, 15.5 * side), [0, 0, 1], 1.5), seed: 24, size: 1.1, fine: 2, deaf: true })); } for (let i = 0; i < 12; i++) { const s = .14 + i * .072, [p, d] = w.along(l, s), o = unit(cross(d, [0, 0, 1])), a = i * 2.4 + 1, r = 19 + 15 * roll(); plant(add(add(p, o, cos(a) * r), [0, 0, 1], sin(a) * r * .8), 15, .9 + .3 * roll()); } }
      // The picture of the whole network, beside its words and as large as the place allows.
      const [x0, y0, x1] = F.words, high = H * (up ? .1 : .15), box = up ? [26, high, W - 26, y0 - 62] : [rtl ? 60 : max(x1 + 40, W * .47), high, rtl ? min(x0 - 40, W * .53) : W - 60, H * .86]; over = whole(box, ...OVER); drop.forEach(f => f()); const M = w.lens(over);
      // The name of a branch stands on the side that looks away from the middle of the network.
      const [, mid] = w.project(rows[0].at, M); drop = F.names.map(({ id, node }) => { const own = rows.filter(r => r.branch === id).map(r => w.project(r.at, M)), xs = own.map(q => q[0]), ys = own.map(q => q[1]), low = max(...ys) - mid > mid - min(...ys), p = own.length ? w.place((min(...xs) + max(...xs)) / 2, low ? max(...ys) + 34 * u + 16 : min(...ys) - 34 * u - 14, over.dist, over) : [0, 0, 0]; return w.label(node, () => p); });
    };
    const whole = (box, yaw, pitch) => {
      const v = { ...NL.grove.frame(rows, { yaw, pitch, blur: .35 }), roll: 0, fit: false, haze: 900 }, { W, H } = F; for (let i = 0; i < 6; i++) { const q = rows.map(r => w.project(r.at, w.lens(v))), xs = q.map(p => p[0]), ys = q.map(p => p[1]), a = min(...xs), b = max(...xs), c = min(...ys), d = max(...ys); v.dist *= max((b - a) / (box[2] - box[0]), (d - c) / (box[3] - box[1])) ** .9; const z = w.project(v.at, w.lens(v)), k = rows.map(r => w.project(r.at, w.lens(v))), x0 = min(...k.map(p => p[0])), x1 = max(...k.map(p => p[0])), y0 = min(...k.map(p => p[1])), y1 = max(...k.map(p => p[1])); v.shift = [v.shift[0] + ((box[0] + box[2]) - (x0 + x1)) / W, v.shift[1] - ((box[1] + box[3]) - (y0 + y1)) / H]; }
      return v;
    };
    const names = (on, id) => F.names.forEach(q => { q.node.classList.toggle("on", on); q.node.classList.toggle("chosen", q.id === id); });
    const chosen = id => rows.filter(r => r.branch === id).map(r => net.get(r.key));
    // K from 0 to 1: the three branches at the same time, and where a cell stands, the thin axons between ideas follow.
    const STEP = { learn: [0, 1.12], work: [.7, 3], build: [1.5, 3] };
    const grown = k => { const seen = {}, N = rows.filter(r => r.branch === "learn").length * 1.18 + .2; for (const r of rows.slice(1)) { const j = seen[r.branch] = (seen[r.branch] ?? -1) + 1, i = STEP[r.branch][0] + STEP[r.branch][1] * j, from = .72 * (1 - max(0, 1 - i / N) ** 1.55), c = net.get(r.key), s = (k - from) / .2; c.way.grow = soft(s / .7); c.grow = soft((s - .45) / .55); for (const l of c.ideas) l.grow = soft((s - .75) / .65); } };
    const wait = ms => w.move(ms, () => {});

    // What a question's cell shows: its charge, the light on its branches, and the flash of its spike.
    const show = S => {
      const c = cells[S.at]; if (!c) return; const { input, flash } = S, k = !S.busy || input ? S.charge : 0, now = `${k.toFixed(3)}/${flash.toFixed(3)}/${input ? `${input.i}/${input.s.toFixed(3)}` : ""}`; if (now === told) return; told = now;
      c.charge = k; c.flash = max(flash, 0); c.lit.forEach((_, i) => { c.lit[i] = input && input.i === i && input.s > .004 ? input.s : -1; }); w.wake();
    };
    const P = {
      fit(f) { F = f; n = F.spots.length; build(); told = ""; },
      arm(k, i, s) { const c = cells[k]; return c && c.lit[i] !== undefined ? w.project(w.arm(c, i, s)) : [-99, -99]; },
      set(k, id) { w.stop(); cells.forEach((c, i) => { c.grow = i > k ? .3 : 1; }); net.get("you").grow = k < n ? 0 : 1; if (k < n) { names(false); w.view(views[k]); return; } net.get("you").life = .8; grown(1); w.view(over); names(true, id); for (const c of chosen(id)) c.faint = .3; for (const q of [...cells, ...links, ...tissue]) q.grow = 0; },
      paint() { w.colours(); w.draw(); }, look(x, y) { w.look(x, y); }, hurry() { w.hurry(); }, step() {},
      draw(pen, S) { show(S); },
      // Whatever comes next is made while nobody waits for it.
      ahead(k) { clearTimeout(timer); const jobs = [() => cells[k + 1] && cells[k + 1].own(), ...Array.from({ length: 6 }, (_, i) => () => w.kind(i, 1)), ...Array.from({ length: 6 }, (_, i) => () => w.kind(i, 0))], next = () => { if (shut || !jobs.length) return; if (!w.moves.size) jobs.shift()(); timer = setTimeout(next, 40); }; timer = setTimeout(next, 200); },
      // Out of the dark, one cell in the distance, and the camera comes closer.
      open() {
        const G = views[0], c = cells[0], side = F.rtl ? -1 : 1, others = [...links, ...cells.slice(1), ...tissue], full = others.map(q => q.grow); w.view({ ...G, dist: G.dist * 6.5, yaw: G.yaw - side * .7, pitch: G.pitch - .16 }); others.forEach(q => { q.grow = 0; });
        w.move(1500, k => { c.grow = mixed(.02, 1, k); c.faint = 1 - soft(k * 2); }); w.move(2500, k => { others.forEach((q, i) => { q.grow = full[i] * soft((k - .25 - .3 * i / others.length) / .45); }); }); coming = w.turnTo(G, 2500); return coming;
      },
      fire(k) { cells[k].flash = 1; w.wake(); },
      async fly(k, on) {
        if (w.moves.size) { w.hurry(8); await coming; } if (shut) return; const l = links[k], c = l.to, f = l.how, last = k === n - 1; c.grow = .3;
        await w.ride(l, views[k + 1], { ms: f.ms, close: f.near, lead: 7, blur: 2.2, shift: F.up ? [0, .12] : [F.rtl ? -.08 : .08, .02], on: s => { c.grow = mixed(.3, 1, soft((s - .42) / .5)); if (last) c.life = .8 * soft((s - .86) / .14); on(s); } });
      },
      back(k) { return w.turnTo(views[k], 1100); },
      // The network of this person: one cell, and little by little the three branches that will grow out of it.
      async end(id, say) {
        const you = net.get("you"), mine = chosen(id), first = mine[0], T = 2400; let said = false; w.move(500, k => { you.flash = (1 - k) * .8; }); const gone = [...cells, ...links, ...tissue].map(q => [q, q.faint]); w.move(900, k => { gone.forEach(([q, f]) => { q.faint = mixed(f, 1.4, k); if (k >= 1) q.grow = 0; }); });
        w.move(T, k => { grown(clamp((k - .06) / .9, 0, 1)); if (k > .32 && !said) { said = true; say(true); } if (k > .55) names(true); }, x => x); const there = w.turnTo(over, T); await wait(T * .84); names(true, id); if (shut) return;
        // The light runs down the branch where this person begins, and the camera goes after it.
        w.move(1300, k => { mine.forEach((c, i) => { const s = k * (mine.length + 3) * .5 - i * .5, L = c.way; L.pulse = s > 0 && s < 1.3 ? s * L.long : -1; L.power = 1; L.faint = mixed(FAINT, .1, soft(s)); c.faint = mixed(FAINT, .1, soft(s - .6)); c.life = .7 * soft(s - .8); }); }, x => x); await there; await wait(380); names(false); wait(220).then(() => say(false));
        w.turnTo({ at: first.at, yaw: over.yaw + .5, pitch: -.12, dist: views[0].dist * .62, shift: [0, 0], blur: 1, haze: 0 }, 1500); await wait(900);
      },
      close() { shut = true; clearTimeout(timer); drop.forEach(f => f()); if (F) F.names.forEach(q => q.node.removeAttribute("style")); w.close(); },
    };
    return P;
  };
})(globalThis.NL || (globalThis.NL = {}));
