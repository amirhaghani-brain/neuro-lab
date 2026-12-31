// The network that grows with what you do: where each neuron of it stands, and what it stands for.
//
// It starts from one cell, "you", and has three branches, one for every space. A neuron stands for something that is really there:
// a finished project, a recording and the answers it gave, a model or canvas you made. What is still to come is drawn faintly, and
// only where it is known: the projects that follow. A place depends on the order alone, so nothing moves when something new grows.
"use strict";
(NL => {
  const V = NL.V3, { sin, cos, PI, min, max, sqrt } = Math, add = V.add, unit = V.unit;
  const WAY = { learn: 0, work: 2.15, build: -2.15 }, ahead = (a, tilt = 0) => [sin(a) * cos(tilt), cos(a) * cos(tilt), sin(tilt)];
  // The stations of a branch, one after the other. A branch has a third of the circle: it walks along an arc, steps outwards, and walks
  // back, so that the network grows round like a colony and not long like a road.
  const station = (branch, i) => {
    let shell = 0, k = i, many; const wide = 1.72; for (;; shell++) { many = Math.round(wide * (48 + 44 * shell) / 44); if (k < many) break; k -= many; }
    const r = 48 + 44 * shell + 7 * sin(i * 2.7), side = shell % 2 ? -1 : 1, a = WAY[branch] + side * wide * ((k + .5) / many - .5) * .94; return add([0, 0, 17 * sin(i * 2.1 + 1) + 5 * shell], ahead(a), r);
  };
  // Around a station: small cells on a ball that is open to where the branch goes on.
  const around = (p, k, seed) => { const ring = k < 9 ? 0 : k < 26 ? 1 : 2, a = (k + seed * .37) * 2.39996, z = .75 - 1.5 * ((k * .618 + seed * .21) % 1), r = 20 + ring * 13; return add(p, unit([cos(a) * sqrt(1 - z * z), sin(a) * sqrt(1 - z * z), z * .9]), r); };

  // The earlier projects that a project takes an idea from, besides the one right before it. A thin axon shows each, so that the path becomes a network.
  const IDEAS = { gates: ["leaky"], synapse: ["leaky"], digits: ["answers"], sorting: ["gates"], decode: ["digits"], nerve: ["answers", "gates"], brain: ["rhythm"] };

  const G = NL.grove = {
    WAY, IDEAS, station, around,
    // What there is: lessons [{ id, title, share }] in their order, works [{ id, title, answers: [{ id, title }] }], builds [{ id, title, answers }], oldest first,
    // and LOOSE, answers that belong to no recording and no model of yours: they stand around "you". A lesson may say itself that it is the NEXT one,
    // that you were at its end once (THERE), and that it was still known weeks later (KEPT).
    // Out come rows { key, branch, id, title, at, size, seed, from, done, next, share, of }. OF is what was given for the row.
    plan({ lessons = [], works = [], builds = [], loose = [] } = {}) {
      const rows = [{ key: "you", branch: "", id: "", title: "", at: [0, 0, 0], size: 1.25, seed: 11, from: null, done: true, share: 1 }]; let from = "you", next = true; const told = lessons.some(L => L.next != null);
      const twigs = (list, key, at, branch, i) => (list || []).slice(-48).forEach((a, k) => rows.push({ key: `answer/${a.id}`, branch, id: a.id, title: a.title, at: around(at, k, i), size: .55, seed: 5 + k * 3 + i, from: key, done: true, share: 1, thing: "result", of: a }));
      lessons.forEach((L, i) => { const done = (L.share || 0) >= 1, n = !done && (told ? !!L.next : next); if (n) next = false; rows.push({ key: `learn/${L.id}`, ideas: (IDEAS[L.id] || []).map(k => `learn/${k}`), branch: "learn", id: L.id, title: L.title, at: station("learn", i), size: 1.1, seed: 3 + i * 5, from, done, next: n, share: L.share || 0, there: !!L.there, kept: !!L.kept, of: L }); from = `learn/${L.id}`; });
      from = "you"; works.forEach((w, i) => { const key = `work/${w.id}`, at = station("work", i * 2 + 1); rows.push({ key, branch: "work", id: w.id, title: w.title, at, size: 1.05, seed: 31 + i * 7, from, done: true, share: 1, thing: "recording", of: w }); from = key; twigs(w.answers, key, at, "work", i); });
      from = "you"; builds.forEach((b, i) => { const key = `build/${b.id}`, at = station("build", i); rows.push({ key, branch: "build", id: b.id, title: b.title, at, size: .95, seed: 17 + i * 11, from, done: true, share: 1, thing: "program", of: b }); from = key; twigs(b.answers, key, at, "build", i); });
      twigs(loose, "you", [0, 0, 0], "work", 3);
      return rows;
    },
    // Puts the rows into a world, or brings a world up to date. NEW gets the rows that were not there before, so that they can be grown before the eyes.
    // A cell has its axon in WAY, and the thin ones that bring an idea from an earlier project in IDEAS. Those are there (ON) when both are done.
    // YOUNG: how far the next cell is grown before its project has begun.
    put(world, rows, { faint = .78, young = 1 } = {}) {
      const cells = world.grove = world.grove || new Map(), fresh = [];
      for (const r of rows) {
        let c = cells.get(r.key); if (!c) { c = world.cell({ at: r.at, seed: r.seed, size: r.size }); cells.set(r.key, c); const f = r.from && cells.get(r.from); if (f) c.way = world.link(f, c, { seed: r.seed, thick: .15 * min(1, r.size + .1), twigs: r.size < .8 ? 3 : 5 }); fresh.push(r); } else if (r.done && !c.row.done) fresh.push(r);
        if (!c.ideas) c.ideas = (r.ideas || []).filter(k => cells.has(k)).map((k, i) => world.link(cells.get(k), c, { seed: r.seed + 40 + i, thick: .07, twigs: 2 }));
        c.row = r; Object.assign(c, G.looks(r, { faint, young })); if (c.way) { c.way.faint = r.done || r.next || r.there ? 0 : faint; c.way.glow = r.from && cells.get(r.from).row.done && (r.done || r.next || r.there) ? .3 : 0; }
        for (const l of c.ideas) { l.on = r.done && l.from.row.done; l.grow = l.on ? 1 : 0; l.faint = .3; l.glow = .14; }
      }
      for (const [k, c] of cells) if (!rows.some(r => r.key === k)) { world.remove(c, ...(c.way ? [c.way] : []), ...c.ideas); cells.delete(k); } world.wake(); return { cells, fresh };
    },
    // How a row looks: what is done has light in its body, what was only begun is charged as far as it is.
    looks(r, { faint = .78, young = 1 } = {}) { return { grow: r.next ? young + (1 - young) * r.share : 1, faint: r.done || r.there ? 0 : r.next ? .25 * young : faint, life: r.done ? r.kept ? 1 : .8 : 0, charge: r.done ? 0 : .7 * r.share }; },
    // A view that holds these cells, from where YAW and PITCH say.
    frame(rows, { yaw = .5, pitch = -.38, room = 1.15, shift = [0, 0], blur = .5 } = {}) { const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (const r of rows) for (let i = 0; i < 3; i++) { lo[i] = min(lo[i], r.at[i]); hi[i] = max(hi[i], r.at[i]); } return { at: [0, 1, 2].map(i => (lo[i] + hi[i]) / 2), yaw, pitch, dist: max(60, Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) * room + 30), shift, blur }; },
    // The same for a part of the window: every body stands inside BOX [left, top, right, bottom], in CSS pixels of the canvas. LEAST is the shortest distance.
    hold(world, rows, box, { yaw = .5, pitch = -.38, least = 60, blur = .5 } = {}) {
      const v = { ...this.frame(rows, { yaw, pitch, blur }), roll: 0, along: undefined }, W = world.canvas.clientWidth, H = world.canvas.clientHeight, sway = world.sway; world.sway = [0, 0];
      const seen = () => { const M = world.lens(v), b = [1e9, 1e9, -1e9, -1e9]; for (const r of rows) { const [x, y] = world.project(r.at, M); b[0] = min(b[0], x); b[1] = min(b[1], y); b[2] = max(b[2], x); b[3] = max(b[3], y); } return b; };
      for (let k = 0; k < 9; k++) { const b = seen(), s = max((b[2] - b[0]) / max(1, box[2] - box[0]), (b[3] - b[1]) / max(1, box[3] - box[1])); v.dist = max(least, v.dist * (1 + (s - 1) * .8)); v.shift = [v.shift[0] + ((box[0] + box[2]) - (b[0] + b[2])) / W, v.shift[1] - ((box[1] + box[3]) - (b[1] + b[3])) / H]; }
      world.sway = sway; return v;
    },
    // Of all the ways round, the one from which the bodies are large and stand well apart.
    // TOWARDS [yaw, spread] keeps it near one side, so that a network that grows is still seen from where you know it.
    best(world, rows, box, { pitches = [-.8, -.62, -.46], ways = 24, towards = [0, PI], least = 70, blur = .5 } = {}) {
      let out = null, top = -1e9; for (const pitch of pitches) for (let k = 0; k < ways; k++) { const v = this.hold(world, rows, box, { yaw: towards[0] + (2 * k / ways - 1) * towards[1], pitch, least, blur }), M = world.lens(v), p = rows.map(r => world.project(r.at, M)); let s = -v.dist / 60; for (let i = 0; i < p.length; i++) for (let j = 0; j < i; j++) { const d = Math.hypot((p[i][0] - p[j][0]) * .62, p[i][1] - p[j][1]); if (d < 62) s -= (62 - d) / 62; } if (s > top) { top = s; out = v; } }
      return out;
    },
  };
})(globalThis.NL || (globalThis.NL = {}));
