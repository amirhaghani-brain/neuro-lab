// Neurons to draw with: grey ones that stand still, and the light that runs through them. In 2D, so that it needs no graphics card.
// Shapes are made once from numbers (cell, small, axon, join), painted once on a sheet (paintCell, paintAxon), and lit on every frame (charged, spike, glow).
"use strict";
(NL => {
  const el = NL.el, clamp = NL.clamp, TAU = 2 * Math.PI, { cos, sin, hypot, atan2, max, min, round, abs, PI } = Math;
  const rgb = c => c.match(/[\d.]+/g).slice(0, 3).map(Number), mix = (a, b, s) => a.map((v, i) => v + (b[i] - v) * s), css = (c, a = 1) => `rgba(${c.map(round).join()},${a})`;
  const night = () => { const d = document.documentElement.dataset.theme; return d ? d === "dark" : matchMedia("(prefers-color-scheme: dark)").matches; };

  // -- lines ----------------------------------------------------------------------------------------------------
  // branch(lots, { x, y, a, w, long }) grows a branch from a point, in direction A and with width W, into a list of lines.
  // A line is a list of [x, y, width, way from the soma]. It keeps its direction on the whole, and turns away from where ROOM(x, y) says no.
  const branch = (lots, { x, y, a, w, end = .8, long, far = 0, deep = 2, room = null, u = 1, forks = 1 }, out = []) => {
    const step = 5 * u, n = max(4, round(long / step)), pts = [[x, y, w, far]]; let way = a, bend = 0, side = lots() < .5 ? 1 : -1, since = 0; const free = (to, steps) => room(x + cos(to) * step * steps, y + sin(to) * step * steps);
    for (let i = 1; i <= n; i++) {
      bend = bend * .84 + (lots() - .5) * .13; way += bend + (a - way) * .045; if (room && !free(way, 11)) way += (free(way + .7, 11) ? 1 : free(way - .7, 11) ? -1 : side) * .15;
      x += cos(way) * step; y += sin(way) * step; if (room && !room(x, y)) { const m = min(pts.length - 1, 16); for (let k = 0; k < m; k++) { const q = pts[pts.length - 1 - k]; q[2] = min(q[2], end * u + (w - end * u) * (k / m) ** .8); } break; }
      const s = i / n; since++; pts.push([x, y, (w + (end * u - w) * s ** .75) * (1 + .1 * sin(i * .7 + a * 9)), far + i * step]);
      if (deep > 0 && s > .1 && s < .86 && since > 5 && lots() < .1 * forks) { since = 0; side = -side; branch(lots, { x, y, a: way + side * (.5 + .5 * lots()), w: pts[i][2] * (.6 + .16 * lots()), end, long: long * (1 - s) * (.55 + .5 * lots()) + 26 * u, far: far + i * step, deep: deep - 1, room, u, forks }, out); way -= side * .13; }
    }
    if (pts.length > 2) out.push(pts); return out;
  };
  // even(curve, step): points at equal steps along a curve, which is a function of 0 to 1.
  // Use it on everything that something travels along, so that it moves at one speed.
  const even = (f, step) => { const raw = []; for (let i = 0; i <= 240; i++) raw.push(f(i / 240)); const out = [raw[0]]; let left = step; for (let i = 1; i < raw.length; i++) { let [ax, ay] = raw[i - 1]; const [bx, by] = raw[i]; let d = hypot(bx - ax, by - ay); while (d >= left) { ax += (bx - ax) / d * left; ay += (by - ay) / d * left; d -= left; left = step; out.push([ax, ay]); } left -= d; } out.push(raw[raw.length - 1]); return out; };
  // bezier(a, b, c, d): a curve from A to D, pulled by B and C, as a function of 0 to 1.
  // For one bow, such as a branch from an answer to its cell.
  const bezier = (a, b, c, d) => s => { const r = 1 - s, k = [r ** 3, 3 * r * r * s, 3 * r * s * s, s ** 3]; return [0, 1].map(i => a[i] * k[0] + b[i] * k[1] + c[i] * k[2] + d[i] * k[3]); };
  // through(points): one smooth curve through all the points, as a function of 0 to 1.
  // For a long way with several bends, such as an axon.
  const through = pts => s => { const n = pts.length - 1, i = min(n - 1, Math.floor(s * n)), q = s * n - i, p = k => pts[clamp(k, 0, n)], [a, b, c, d] = [p(i - 1), p(i), p(i + 1), p(i + 2)]; return [0, 1].map(k => .5 * (2 * b[k] + (c[k] - a[k]) * q + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * q * q + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * q ** 3)); };
  // lengths(points): how far each point is from the first, along the line.
  // Colour and width that change on the way are counted in it.
  const lengths = p => { let d = 0; return p.map((q, i) => { if (i) d += hypot(q[0] - p[i - 1][0], q[1] - p[i - 1][1]); return d; }); };

  // -- cells and axons ------------------------------------------------------------------------------------------
  // U is the size of everything that belongs to a cell: 1 for a soma with a radius of 27 px.
  // cell({ S: [x, y], R, seed, free: [[direction, length], ...] }): the shape of a whole cell, to be given to paintCell.
  // ANCHORS are points outside that a branch of its own leads to: those are in .inputs, from the anchor to the soma.
  const cell = ({ S, R, u = R / 27, seed = 1, anchors = [], up = false, free = [], room = () => true }) => {
    const lots = NL.lots(seed), parts = [], inputs = [], flare = d => R * 1.02 * Math.exp(-((d / (R * 1.25)) ** 1.7));
    anchors.forEach((A, i) => {
      const k = anchors.length > 1 ? i / (anchors.length - 1) - .5 : 0, dx = S[0] - A[0], dy = S[1] - A[1], P = [lots() * 9, lots() * 9], lean = up ? [.12 * dx + k * 40 * u, -dy * .62] : [-cos(k * 1.35) * abs(dx) * .4, sin(k * 1.35) * abs(dx) * .52];
      const f = up ? bezier(A, [A[0] + 6 * u, A[1] + dy * .45], [S[0] + (A[0] - S[0]) * (.35 + .18 * i), S[1] - dy * .3], S) : bezier(A, [A[0] + dx * .38, A[1]], [S[0] + lean[0], S[1] + lean[1]], S);
      const line = even(f, 4 * u), n = line.length, way = line.map((p, j) => { const q = line[min(n - 1, j + 1)], o = line[max(0, j - 1)], l = hypot(q[0] - o[0], q[1] - o[1]) || 1, s = j / n, z = (sin(j * .105 + P[0]) * 4.6 + sin(j * .043 + P[1]) * 7) * u * sin(PI * s) ** .8 * (up ? .5 : 1); return [p[0] - (q[1] - o[1]) / l * z, p[1] + (q[0] - o[0]) / l * z]; });
      const L = lengths(way), all = L[n - 1], pts = way.map((p, j) => { const d = all - L[j]; return [p[0], p[1], max((2.3 + 5.4 * (L[j] / all) ** 1.25) * u * (1 + .09 * sin(j * .55)), 0) + flare(d), d]; });
      inputs.push(pts); parts.push([...pts].reverse());
      // Twigs on the way: they grow away from the soma, and never into the text.
      for (let q = 0, m = up ? 3 : 5; q < m; q++) { const j = round(n * (.3 + .58 * (q + lots() * .7) / m)), a = way[j], b = way[max(0, j - 3)], back = atan2(b[1] - a[1], b[0] - a[0]); branch(lots, { x: a[0], y: a[1], a: back + (q % 2 ? 1 : -1) * (.62 + .5 * lots()), w: pts[j][2] * .5, long: (44 + 92 * lots()) * u * (up ? .5 : 1), far: pts[j][3], deep: 1, room: (x, y) => room(x, y) && (up || x > A[0] + 26 * u), u, forks: .8 }, parts); }
    });
    for (const [a, long, w = 8.5, deep = 3] of free) { const own = []; branch(lots, { x: S[0], y: S[1], a, w: w * u, long: long * u, deep, room, u }, own); own.forEach(p => p.forEach(q => { if (p[0][3] === 0) q[2] += flare(q[3]); })); parts.push(...own); }
    const spines = []; for (const p of parts) for (let i = 3; i < p.length - 1; i++) { const [x, y, w] = p[i]; if (w > 6.4 * u || lots() > .46) continue; const a = atan2(p[i + 1][1] - y, p[i + 1][0] - x) + (lots() < .5 ? 1 : -1) * (1.25 + .6 * lots()), l = w / 2 + (2.2 + 3.4 * lots()) * u; spines.push([x, y, x + cos(a) * l, y + sin(a) * l, (.95 + .75 * lots()) * u, p[i][3]]); } spines.sort((a, b) => a[5] - b[5]);
    const bits = []; let reach = 0; for (const p of parts) for (let i = 2; i < p.length; i += 2) { bits.push([p[i - 2][0], p[i - 2][1], p[i][0], p[i][1], p[i][2], p[i][3]]); reach = max(reach, p[i][3]); } bits.sort((a, b) => a[5] - b[5]);
    return { S, R, u, inputs, parts, spines, bits, reach, seed };
  };
  // small({ S, R, seed, arms, reach }): a cell with a radius of 10 to 40 px and nothing around it. ARMS branches, REACH radii long.
  // The same as cell(), but its thin ends stay wide enough to be seen. SPARE is a direction that stays free, for an axon.
  const small = ({ S, R, seed = 1, arms = 6, reach = 3.4, spare = null, room }) => {
    const lots = NL.lots(seed), u = R / 27, turn = lots() * TAU, way = i => spare === null ? turn + (i + .5 * lots()) * TAU / arms : spare + .55 + (i + .2 + .6 * lots()) * (TAU - 1.1) / arms;
    const T = cell({ S, R, u, seed, room, free: Array.from({ length: arms }, (_, i) => [way(i), reach * 27 * (.75 + .4 * lots()), 9, 2]) }), least = .95; for (const p of T.parts) for (const q of p) q[2] = max(q[2], least); for (const b of T.bits) b[4] = max(b[4], least); if (R < 22) T.spines = T.spines.filter((_, i) => i % 2); return T;
  };
  // axon(points, u, goal): the shape of an axon, bare at first, then wrapped in myelin with gaps, to be given to paintAxon.
  // GOAL { S, R, from, wide } is the cell it ends on, where it lands on the side FROM with boutons. .at(way) is a point on it.
  const axon = (line, u, goal = null, lots = NL.lots(1), ends = 5) => {
    const p = even(through(line), 4 * u), L = lengths(p), all = L[L.length - 1], bare = min(74 * u, all * .17), tail = min(104 * u, all * .24), wraps = [], gaps = []; for (let d = bare; d < all - tail - 16 * u;) { const e = min(d + (46 + 16 * lots()) * u, all - tail); wraps.push([d, e]); gaps.push(d - 2.5 * u); d = e + 5.5 * u; }
    const twigs = goal ? Array.from({ length: ends }, (_, i) => { const a = goal.from + (i / max(1, ends - 1) - .5) * goal.wide, q = p[p.length - 1], b = [goal.S[0] + cos(a) * (goal.R + 7 * u), goal.S[1] + sin(a) * (goal.R + 7 * u)], o = p[p.length - 6], d = hypot(b[0] - q[0], b[1] - q[1]), w = atan2(q[1] - o[1], q[0] - o[0]); return even(bezier(q, [q[0] + cos(w) * d * .5, q[1] + sin(w) * d * .5], [b[0] + cos(a) * d * .35, b[1] + sin(a) * d * .35], b), 4 * u); }) : [];
    return { p, L, all, wraps, gaps, twigs, at: d => { let a = 0, b = L.length - 1; while (b - a > 1) { const m = (a + b) >> 1; if (L[m] <= d) a = m; else b = m; } const s = clamp((d - L[a]) / (L[b] - L[a] || 1), 0, 1); return [p[a][0] + (p[b][0] - p[a][0]) * s, p[a][1] + (p[b][1] - p[a][1]) * s]; } };
  };
  // join(a, b, { bow, seed }): the axon from one cell to the next. BOW bends it to one side, in parts of its length.
  // The two should stand at least five radii apart, or there is no room for myelin.
  const join = (a, b, { bow = .12, seed = 1, u = min(a.u, b.u), ends = 4 } = {}) => {
    const w = atan2(b.S[1] - a.S[1], b.S[0] - a.S[0]), long = hypot(b.S[0] - a.S[0], b.S[1] - a.S[1]), side = [-sin(w) * bow * long, cos(w) * bow * long], on = s => [a.S[0] + (b.S[0] - a.S[0]) * s, a.S[1] + (b.S[1] - a.S[1]) * s], p = [.3, .68].map(s => { const q = on(s); return [q[0] + side[0], q[1] + side[1]]; });
    const from = atan2(p[1][1] - b.S[1], p[1][0] - b.S[0]), start = atan2(p[0][1] - a.S[1], p[0][0] - a.S[0]); return axon([[a.S[0] + cos(start) * a.R * .3, a.S[1] + sin(start) * a.R * .3], ...p, [b.S[0] + cos(from) * (b.R + 42 * u), b.S[1] + sin(from) * (b.R + 42 * u)]], u, { S: b.S, R: b.R, from, wide: 1.3 }, NL.lots(seed), ends);
  };

  // -- paint ------------------------------------------------------------------------------------------------------
  // light(colour, core): a soft round light as a canvas. CORE makes it denser in the middle.
  // palette() has made the two that are needed. Put them down with glow().
  const light = (c, core = 0) => { const [s, g] = sheet(128, 128, 1), f = g.createRadialGradient(64, 64, 0, 64, 64, 64); for (let i = 0; i <= 8; i++) { const x = i / 8; f.addColorStop(x, css(c, i === 8 ? 0 : (1 - x) ** (core ? 1.6 : 2.4))); } g.fillStyle = f; g.fillRect(0, 0, 128, 128); return s; };
  // palette(dark): the colours that every paint function here asks for as C, and two soft lights, C.glow and C.core.
  // It can be asked for the theme that is not shown, so that its picture is ready before it is needed. Ask again when the theme changes.
  const palette = (dark = night()) => { const probe = el("i", { css: { "color-scheme": dark ? "dark" : "light" } }), C = { dark }; document.body.append(probe); for (const n of ["bg", "panel", "ink", "soft", "a", "b"]) { probe.style.color = `var(--${n})`; C[n] = rgb(getComputedStyle(probe).color); } probe.remove(); C.hot = dark ? mix(C.a, [255, 255, 255], .82) : mix(C.a, [255, 255, 255], .1); C.near = dark ? mix(C.ink, C.bg, .3) : mix(C.ink, C.bg, .16); C.far = dark ? mix(C.ink, C.bg, .66) : mix(C.ink, C.bg, .56); C.lit = dark ? [255, 255, 255] : mix(C.ink, C.bg, .72); C.glow = light(C.a); C.core = light(C.hot, 1); return C; };
  // sheet(w, h, ratio): a canvas of W by H in CSS pixels that is not on the page yet, and its pen: [canvas, g].
  // Paint what stands still on one of these once, and only place it afterwards.
  const sheet = (w, h, r = 1) => { const c = el("canvas"); c.width = max(1, round(w * r)); c.height = max(1, round(h * r)); const g = c.getContext("2d"); g.scale(r, r); g.lineCap = g.lineJoin = "round"; return [c, g]; };
  // blurred(canvas, times): the same picture out of focus, for what is far away.
  // It is made smaller and larger again, because the blur filter is missing in some browsers and slow in all.
  const blurred = (c, times = 3) => { let a = c; const steps = []; for (let i = 0; i < times; i++) { const [b, g] = sheet(a.width / 2, a.height / 2, 1); g.setTransform(1, 0, 0, 1, 0, 0); g.imageSmoothingQuality = "high"; g.drawImage(a, 0, 0, b.width, b.height); steps.push([a.width, a.height]); a = b; } while (steps.length > 1) { const [w, h] = steps.pop(), [b, g] = sheet(w, h, 1); g.setTransform(1, 0, 0, 1, 0, 0); g.imageSmoothingQuality = "high"; g.drawImage(a, 0, 0, w, h); a = b; } return a; };
  // ribbon(g, line): fills one line of a cell with its changing width.
  // The colour is the fillStyle of G.
  const ribbon = (g, p) => {
    const n = p.length, l = [], r = []; for (let i = 0; i < n; i++) { const a = p[max(0, i - 1)], b = p[min(n - 1, i + 1)], d = hypot(b[0] - a[0], b[1] - a[1]) || 1, x = -(b[1] - a[1]) / d * p[i][2] / 2, y = (b[0] - a[0]) / d * p[i][2] / 2; l.push([p[i][0] + x, p[i][1] + y]); r.push([p[i][0] - x, p[i][1] - y]); }
    g.beginPath(); g.moveTo(...l[0]); for (let i = 1; i < n; i++) g.quadraticCurveTo(...l[i - 1], (l[i - 1][0] + l[i][0]) / 2, (l[i - 1][1] + l[i][1]) / 2); g.lineTo(...l[n - 1]); g.lineTo(...r[n - 1]); for (let i = n - 2; i >= 0; i--) g.quadraticCurveTo(...r[i + 1], (r[i + 1][0] + r[i][0]) / 2, (r[i + 1][1] + r[i][1]) / 2); g.closePath(); g.fill();
  };
  // body(g, T, fill): the whole cell in one colour, with its spines.
  // For shadows, far cells and the coloured overlay. For a cell in front use paintCell.
  const body = (g, T, fill) => { g.fillStyle = g.strokeStyle = fill; for (const [x, y, a, b, r] of T.spines) { g.lineWidth = .85 * T.u; g.beginPath(); g.moveTo(x, y); g.lineTo(a, b); g.stroke(); g.beginPath(); g.arc(a, b, r, 0, TAU); g.fill(); } for (const p of T.parts) ribbon(g, p); const lots = NL.lots(T.seed + 7), k = [lots() * 9, lots() * 9]; g.beginPath(); for (let i = 0; i <= 40; i++) { const a = i / 40 * TAU, r = T.R * (1 + .035 * sin(3 * a + k[0]) + .03 * sin(2 * a + k[1])); g[i ? "lineTo" : "moveTo"](T.S[0] + cos(a) * r, T.S[1] + sin(a) * r); } g.fill(); };
  // paintCell(g, T, C): the grey cell in front, lit from above, with its nucleus.
  // A cell that is charged gets the picture of charged() laid over it.
  const paintCell = (g, T, C) => {
    const { S, R, u } = T, tint = g.createRadialGradient(S[0], S[1], R * .6, S[0], S[1], 380 * u); tint.addColorStop(0, css(C.near)); tint.addColorStop(.3, css(mix(C.near, C.far, .5))); tint.addColorStop(1, css(C.far)); body(g, T, tint);
    // Light from above, along one edge of every branch.
    for (const p of T.parts) for (let i = 1; i < p.length; i++) { const [x, y, w] = p[i], [a, b] = p[i - 1]; if (w < 2.6 * u) continue; const d = hypot(x - a, y - b) || 1, nx = -(y - b) / d, ny = (x - a) / d, l = nx * -.45 + ny * -.89, o = Math.sign(l) * w * .25; const near = clamp((hypot(x - S[0], y - S[1]) / R - 1) / 1.2, 0, 1); if (!near) continue; g.strokeStyle = css(C.lit, (C.dark ? .3 : .34) * near * abs(l) * min(1, w / (7 * u))); g.lineWidth = w * .24; g.lineCap = "butt"; g.beginPath(); g.moveTo(a + nx * o, b + ny * o); g.lineTo(x + nx * o, y + ny * o); g.stroke(); } g.lineCap = "round";
    const glow = g.createRadialGradient(S[0] - R * .35, S[1] - R * .45, 0, S[0], S[1], R * 1.15); glow.addColorStop(0, css(C.lit, C.dark ? .42 : .4)); glow.addColorStop(.55, css(C.lit, C.dark ? .12 : .12)); glow.addColorStop(1, css(C.lit, 0)); g.fillStyle = glow; g.beginPath(); g.arc(S[0], S[1], R * 1.15, 0, TAU); g.fill();
    // The nucleus, and the nucleolus in it.
    const N = [S[0] + R * .05, S[1] + R * .06]; g.fillStyle = css(C.dark ? C.bg : C.lit, C.dark ? .3 : .3); g.beginPath(); g.arc(...N, R * .47, 0, TAU); g.fill(); g.strokeStyle = css(C.lit, .22); g.lineWidth = .8 * u; g.stroke(); g.fillStyle = css(C.dark ? C.bg : C.ink, .55); g.beginPath(); g.arc(N[0] + R * .12, N[1] - R * .08, R * .11, 0, TAU); g.fill();
  };
  // paintAxon(g, A, u, C, hill): the grey axon with its myelin and its boutons.
  // HILL is false where the first part of it belongs to another picture.
  const paintAxon = (g, A, u, C, hill = true) => {
    const line = (p, w, c) => { g.strokeStyle = c; g.lineWidth = w; g.beginPath(); p.forEach((q, i) => g[i ? "lineTo" : "moveTo"](q[0], q[1])); g.stroke(); }, core = css(mix(C.near, C.far, .55)), some = (a, b) => A.p.filter((_, i) => A.L[i] >= a && A.L[i] <= b);
    if (hill) { g.fillStyle = css(mix(C.near, C.far, .2)); ribbon(g, some(0, 80 * u).map((q, i) => [q[0], q[1], (2 + 13 * Math.exp(-i / 5)) * u])); } line(A.p, 1.7 * u, core);
    for (const [a, b] of A.wraps) { const p = some(a, b); if (p.length < 3) continue; line(p, 5.4 * u, css(mix(C.near, C.far, .78))); line(p.map(q => [q[0] - .5 * u, q[1] - 1.2 * u]), 1.1 * u, css(C.lit, C.dark ? .24 : .4)); }
    for (const p of A.twigs) { line(p, 1.35 * u, core); const e = p[p.length - 1]; g.fillStyle = css(mix(C.near, C.far, .3)); g.beginPath(); g.arc(e[0], e[1], 3.5 * u, 0, TAU); g.fill(); g.fillStyle = css(C.lit, C.dark ? .3 : .4); g.beginPath(); g.arc(e[0] - u, e[1] - 1.1 * u, 1.2 * u, 0, TAU); g.fill(); }
  };
  // charged(T, C, ratio): the same cell full of charge, as a canvas to lay over the grey one. T.S is its middle, .half half its width.
  // Its opacity is the charge: g.globalAlpha = charge; g.drawImage(c, x - c.half, y - c.half, 2 * c.half, 2 * c.half).
  const charged = (T, C, ratio = 1) => { const { S, R, u } = T, r = 118 * u, [c, g] = sheet(2 * r, 2 * r, ratio), h = g.createRadialGradient(S[0], S[1], 0, S[0], S[1], r); g.translate(r - S[0], r - S[1]); h.addColorStop(0, css(C.hot)); h.addColorStop(.16, css(mix(C.hot, C.a, .4))); h.addColorStop(.4, css(C.a, .95)); h.addColorStop(1, css(C.a, 0)); body(g, { ...T, spines: [] }, h); g.fillStyle = css(C.dark ? C.bg : C.ink, .16); g.beginPath(); g.arc(S[0] + R * .05, S[1] + R * .06, R * .47, 0, TAU); g.fill(); g.fillStyle = css(C.dark ? C.bg : C.ink, .6); g.beginPath(); g.arc(S[0] + R * .17, S[1] - R * .02, R * .11, 0, TAU); g.fill(); c.half = r; return c; };

  // -- light, on every frame --------------------------------------------------------------------------------------
  // glow(g, sprite, x, y, r, alpha): puts a soft light down, such as C.glow or C.core.
  // It leaves g.globalAlpha as it was used.
  const glow = (g, sprite, x, y, r, alpha) => { if (alpha <= .004) return; g.globalAlpha = min(1, alpha); g.drawImage(sprite, x - r, y - r, 2 * r, 2 * r); };
  // spike(g, A, way, { u, C, power, since }): a spike that has come WAY pixels along an axon: its head, its tail, and the gaps it has passed.
  // Call it on every frame. SINCE is the time in ms since it arrived: the boutons light up and all fades within 400 ms.
  const spike = (g, A, way, { u, C, power = 1, since = null }) => {
    const there = since !== null, after = there ? 1 - clamp(since / 400, 0, 1) : 1, end = there ? A.all : way;
    for (const d of A.gaps) { const l = way - d; if (l < 0 || l > 340 * u) continue; const [x, y] = A.at(d), k = (1 - l / (340 * u)) ** 2 * power * after; glow(g, C.glow, x, y, 15 * u, k); glow(g, C.core, x, y, 5 * u, k); }
    if (after > .5) { g.strokeStyle = css(C.a); g.lineWidth = 6.2 * u; for (let q = 0; q < 8; q++) { const lo = max(0, end - (q + 1) * 26 * u), hi = max(0, end - q * 26 * u); if (hi <= lo) break; g.globalAlpha = power * after * .5 * (1 - q / 8) ** 1.6; g.beginPath(); g.moveTo(...A.at(lo)); g.lineTo(...A.at(hi)); g.stroke(); } }
    if (!there) { for (let q = 9; q >= 0; q--) glow(g, C.core, ...A.at(max(0, way - q * 7 * u)), (9 - q * .55) * u, power * (1 - q / 10) ** 1.5); const [x, y] = A.at(way); glow(g, C.glow, x, y, 60 * u, .9 * power); glow(g, C.core, x, y, 15 * u, power); g.globalAlpha = power; g.fillStyle = css(C.hot); g.beginPath(); g.arc(x, y, 3.6 * u, 0, TAU); g.fill(); return; }
    for (const p of A.twigs) { const q = p[round(clamp(since / 130, 0, 1) * (p.length - 1))]; glow(g, C.glow, q[0], q[1], 17 * u, after * power); glow(g, C.core, q[0], q[1], 6 * u, after * power); }
  };

  NL.nerve = { branch, even, bezier, through, lengths, cell, small, axon, join, light, palette, sheet, blurred, ribbon, body, paintCell, paintAxon, charged, glow, spike, mix, css };
})(globalThis.NL || (globalThis.NL = {}));
