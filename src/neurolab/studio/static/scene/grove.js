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

  const G = NL.grove = {
    WAY, station, around,
    // What there is: lessons [{ id, title, share }] in their order, works [{ id, title, answers: [{ id, title }] }], builds [{ id, title }], oldest first.
    // Out come rows { key, branch, id, title, at, size, seed, from, done, next, share }.
    plan({ lessons = [], works = [], builds = [] } = {}) {
      const rows = [{ key: "you", branch: "", id: "", title: "", at: [0, 0, 0], size: 1.25, seed: 11, from: null, done: true, share: 1 }]; let from = "you", next = true;
      lessons.forEach((L, i) => { const done = (L.share || 0) >= 1, n = !done && next; if (n) next = false; rows.push({ key: `learn/${L.id}`, branch: "learn", id: L.id, title: L.title, at: station("learn", i), size: 1.1, seed: 3 + i * 5, from, done, next: n, share: L.share || 0 }); from = `learn/${L.id}`; });
      from = "you"; works.forEach((w, i) => { const key = `work/${w.id}`, at = station("work", i * 2 + 1); rows.push({ key, branch: "work", id: w.id, title: w.title, at, size: 1.05, seed: 31 + i * 7, from, done: true, share: 1, thing: "recording" }); from = key; (w.answers || []).slice(-48).forEach((a, k) => rows.push({ key: `answer/${a.id}`, branch: "work", id: a.id, title: a.title, at: around(at, k, i), size: .55, seed: 5 + k * 3 + i, from: key, done: true, share: 1, thing: "result" })); });
      from = "you"; builds.forEach((b, i) => { const key = `build/${b.id}`; rows.push({ key, branch: "build", id: b.id, title: b.title, at: station("build", i), size: .95, seed: 17 + i * 11, from, done: true, share: 1, thing: "program" }); from = key; });
      return rows;
    },
    // Puts the rows into a world, or brings a world up to date. NEW gets the rows that were not there before, so that they can be grown before the eyes.
    put(world, rows, { faint = .78 } = {}) {
      const cells = world.grove = world.grove || new Map(), fresh = [];
      for (const r of rows) {
        let c = cells.get(r.key); if (!c) { c = world.cell({ at: r.at, seed: r.seed, size: r.size }); cells.set(r.key, c); const f = r.from && cells.get(r.from); if (f) c.way = world.link(f, c, { seed: r.seed, thick: .15 * min(1, r.size + .1), twigs: r.size < .8 ? 3 : 5 }); fresh.push(r); } else if (r.done && !c.row.done) fresh.push(r);
        c.row = r; c.faint = r.done ? 0 : r.next ? .25 : faint; c.life = r.done ? .8 : 0; c.charge = r.done ? 0 : .7 * r.share; if (c.way) c.way.faint = r.done || r.next ? 0 : faint;
      }
      for (const [k, c] of cells) if (!rows.some(r => r.key === k)) { world.remove(c, ...(c.way ? [c.way] : [])); cells.delete(k); } world.wake(); return { cells, fresh };
    },
    // A view that holds these cells, from where YAW and PITCH say.
    frame(rows, { yaw = .5, pitch = -.38, room = 1.15, shift = [0, 0], blur = .5 } = {}) { const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; for (const r of rows) for (let i = 0; i < 3; i++) { lo[i] = min(lo[i], r.at[i]); hi[i] = max(hi[i], r.at[i]); } return { at: [0, 1, 2].map(i => (lo[i] + hi[i]) / 2), yaw, pitch, dist: max(60, Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) * room + 30), shift, blur }; },
  };
})(globalThis.NL || (globalThis.NL = {}));
