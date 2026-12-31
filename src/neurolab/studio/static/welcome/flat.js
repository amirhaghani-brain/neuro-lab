// The welcome in 2D, for a browser without 3D: cells painted once on sheets, and the light that runs through them drawn on every frame.
// What it has to do for welcome.js is written there. It counts from the reading side, and is turned over as a whole for a window from right to left.
"use strict";
(NL => {
  const el = NL.el, clamp = NL.clamp, TAU = 2 * Math.PI, { cos, sin, atan2, max, min, round, abs, PI } = Math, { cell, axon, palette, sheet, blurred, body, paintCell, paintAxon, charged, spike, mix, css } = NL.nerve;
  const both = u => u < .5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2, clear = 2400, TRAVEL = 1180;       // ms: how long the last picture stands, and the way from one cell to the next

  NL.sight = NL.sight || {};
  NL.sight.flat = ({ host }) => {
    const deep = el("canvas", { class: "far", css: { opacity: 0 } }), mid = el("canvas", { class: "mid", css: { opacity: 0 } }), world = el("div", { class: "world" }); host.replaceChildren(deep, mid, world);
    let F = null, cells = [], C, arts = {}, span = 1, cam = 0, at = 0, waves = [], pulses = [], glide = null, grown = null, tips = 0, rush = 1, shut = false, timer = 0, idle = false, clock = 0; const lit = [0, 0, 0], shown = [0, 0, 0], over = x => F.rtl ? F.W - x : x;

    // -- where everything stands --
    const plan = k => {
      const { W, H, u, up, low, names } = F, R = 27 * u; if (k === F.spots.length) { const at = up ? [[.24, .17], [.72, .275], [.28, .42]] : [[.62, .24], [.82, .5], [.6, .76]], hubs = at.map(([x, y], i) => cell({ S: [W * x, H * y], R: R * .78, u: u * .8, seed: 90 + i * 5, free: [[-2.7, 150], [-1.95, 180], [-1.2, 190], [1.2, 180], [1.95, 180], [2.75, 140]], room: (a, b) => a > (up ? 8 : W * .47) && a < span - 8 && b > (up ? 54 : -20) && b < H - 8 && !(a > W * x + R * .9 && abs(b - H * y) < 24 * u) })); names.forEach(({ node }, i) => { node.style.insetInlineStart = `${hubs[i].S[0] + R * 1.35}px`; node.style.top = `${hubs[i].S[1]}px`; }); return { S: hubs[0].S, R, u, hubs, inputs: [], bits: [], reach: 1 }; }
      const { ends, body: B, top } = F.spots[k], anchors = ends.map(([x, y]) => [over(x), y]), S = [over(B[0]), B[1]], first = anchors[0] || [0, 0];
      const room = up ? (x, y) => x > 6 && x < W - 6 && y > 54 && y < top : (x, y) => x > first[0] + 16 && x < span - 10 && y > -30 && y < H - 14 && !(low ? x > W - 230 && y > H - 104 : x > W - 330 && y > H - 172) && !(x > W - 150 && y < 74);
      return cell({ S, R, u, seed: 11 + k * 13, anchors, up, room, free: up ? [[-2.75, 190], [-1.85, 170], [-1.2, 190], [-.35, 200], [2.7, 150]] : [[-2.0, 320], [-1.32, 420, 10], [-.6, 310], [.6, 300], [1.18, 330, 9], [1.95, 210, 7, 2]] });
    };
    const wire = k => {
      const { W, H, u, up } = F, a = cells[k], b = cells[k + 1], lots = NL.lots(5 + k), S = a.S, x = q => q * W, y = q => q * H;
      if (b.hubs) { const E = up ? [span + x(.1), y(.3)] : [span + x(.47), y(.53)], line = up ? [[S[0] + 8 * u, S[1]], [x(.8), S[1] + 26 * u], [span - x(.05), S[1] + 30 * u], E] : [[S[0] + 8 * u, S[1] + 2 * u], [x(.86), y(.5)], [x(1.03), y(.66)], [span + x(.2), y(.8)], [span + x(.37), y(.68)], E]; a.axon = axon(line, u, null, lots); a.axon.forks = b.hubs.map(h => { const q = [h.S[0] + span, h.S[1]], w = atan2(q[1] - E[1], q[0] - E[0]) + PI; return axon([E, [(E[0] * 1.6 + q[0]) / 2.6, E[1] + (q[1] - E[1]) * .22], [q[0] + cos(w) * 74 * u, q[1] + sin(w) * 62 * u]], u * .85, { S: q, R: h.R, from: w, wide: 1.5 }, lots, 4); }); return; }
      const G = [b.S[0] + span, b.S[1]], line = up ? [[S[0] + 8 * u, S[1]], [x(.8), S[1] + 30 * u], [span - x(.06), S[1] + 6 * u], [span + x(.16), G[1] - 6 * u], [G[0] - 74 * u, G[1] + 8 * u]] : [[S[0] + 8 * u, S[1] + 2 * u], [x(.86), y(.5)], [x(1.02), y(.7)], [span + x(.17), y(.885)], [span + x(.41), y(.875)], [span + x(.58), y(.75)], [G[0] - 66 * u, G[1] + 84 * u]]; a.axon = axon(line, u, { S: G, R: b.R, from: up ? PI : 2.25, wide: 1.25 }, lots);
    };

    // -- the still picture: painted once for every cell and theme --
    const art = (k, night) => {
      const key = `${k}/${night}`; if (arts[key]) return arts[key]; const { H, u, ratio } = F, Q = palette(night), T = cells[k], [c, g] = sheet(span, H, ratio), before = cells[k - 1], list = T.hubs || [T], [halo, h] = sheet(span, H, .5);
      list.forEach(q => body(h, q, css(Q.ink, .9))); g.globalAlpha = night ? .34 : .2; g.drawImage(blurred(halo, 3), 0, 0, span, H); g.globalAlpha = 1;
      if (before && before.axon) { g.save(); g.translate(-span, 0); paintAxon(g, before.axon, u, Q, false); (before.axon.forks || []).forEach(f => paintAxon(g, f, u * .85, Q, false)); g.restore(); } if (T.axon) paintAxon(g, T.axon, u, Q); list.forEach(q => paintCell(g, q, Q)); return arts[key] = c;
    };
    const depth = night => {
      const key = `deep/${night}`; if (arts[key]) return arts[key]; const { W, H, u } = F, Q = palette(night), n = cells.length, far = W + span * (n - 1) * .2, near = W + span * (n - 1) * .5, lots = NL.lots(77), out = [];
      for (const [w, r, big, count, tint, times] of [[far, .34, .9, 3 + round(far / 420), night ? .16 : .13, 4], [near, .5, .5, 3 + round(near / 380), night ? .26 : .2, 2]]) { const [c, g] = sheet(w, H, r); for (let i = 0; i < count; i++) { const S = [w * (i + .2 + .6 * lots()) / count, H * (.08 + .84 * ((i * .618 + lots() * .3) % 1))], s = u * big * (.7 + .7 * lots()), turn = lots() * TAU; body(g, cell({ S, R: 27 * s, u: s, seed: 200 + i, free: Array.from({ length: 6 }, (_, q) => [turn + q * TAU / 6 + lots() * .5, 190 + 190 * lots(), 9, 2]), room: () => true }), css(Q.ink, .55 + .45 * lots())); } const b = blurred(c, times); b.faint = tint; out.push(b); } return arts[key] = out;
    };
    const put = (host, c, w) => { host.width = c.width; host.height = c.height; host.style.width = `${w}px`; host.style.opacity = host.spared ? 0 : c.faint; host.getContext("2d").drawImage(c, 0, 0); };
    const paint = dark => { F.dark = dark; C = palette(dark); const [a, b] = depth(dark), n = cells.length; put(deep, a, F.W + span * (n - 1) * .2); put(mid, b, F.W + span * (n - 1) * .5); stand(at, at + 1); };
    const stand = (...list) => { const put = list.filter(k => k >= 0 && k < cells.length).map(k => { const c = art(k, F.dark); c.style.left = `${k * span}px`; c.style.width = `${span}px`; return c; }); for (const c of [...world.children]) if (!put.includes(c)) c.remove(); for (const c of put) if (c.parentNode !== world) world.append(c); };
    // The next cell, and the other theme when it can be chosen, are painted while nobody waits for them.
    const ahead = k => { at = k; idle = true; const jobs = []; if (cells[at + 1]) jobs.push(() => stand(at, at + 1)); if (F.turns === at) for (const k of [at, at + 1]) jobs.push(() => art(k, !F.dark)); if (jobs.length > 1) jobs.push(() => depth(!F.dark)); jobs.push(() => { for (const k of Object.keys(arts)) if (/^\d/.test(k) && ![at, at + 1].includes(+k.split("/")[0])) delete arts[k]; }); clearTimeout(timer); const next = () => { if (shut || !idle || !jobs.length) return; jobs.shift()(); timer = setTimeout(next, 60); }; timer = setTimeout(next, 260); };
    const aim = x => { cam = x; const s = v => `translate3d(${-v}px,0,0)`; world.style.transform = s(x * span); deep.style.transform = s(x * span * .2); mid.style.transform = s(x * span * .5); };
    const place = (p, s) => { const q = clamp(s, 0, 1) * (p.length - 1), i = min(p.length - 2, q | 0), f = q - i; return [p[i][0] + (p[i + 1][0] - p[i][0]) * f, p[i][1] + (p[i + 1][1] - p[i][1]) * f]; };
    const names = (on, id) => F.names.forEach(n => { n.node.classList.toggle("on", on); n.node.classList.toggle("chosen", n.id === id); });

    // -- the first cell grows --
    const sprout = () => {
      const { H, u, ratio } = F, c = art(0, F.dark), T = cells[0], [own, g] = sheet(span, H, ratio), all = T.reach, tone = d => css(mix(C.near, C.far, min(1, d / (330 * u)))); let d = 0, i = 0, j = 0; own.style.left = "0px"; own.style.width = `${span}px`; world.prepend(own); c.style.opacity = 0; g.fillStyle = tone(0); g.beginPath(); g.arc(...T.S, T.R, 0, TAU); g.fill();
      grown = ms => {
        d += ms * all / (rush > 1 ? 260 : 1400) * (1.4 - .75 * d / all); while (i < T.bits.length && T.bits[i][5] <= d) { const q = T.bits[i++]; g.strokeStyle = tone(q[5]); g.lineWidth = q[4]; g.beginPath(); g.moveTo(q[0], q[1]); g.lineTo(q[2], q[3]); g.stroke(); }
        while (j < T.spines.length && T.spines[j][5] <= d - 30 * u) { const [x, y, a, b, r, w] = T.spines[j++]; g.strokeStyle = g.fillStyle = tone(w); g.lineWidth = .85 * u; g.beginPath(); g.moveTo(x, y); g.lineTo(a, b); g.stroke(); g.beginPath(); g.arc(a, b, r, 0, TAU); g.fill(); }
        if (d >= all) { c.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 480, fill: "forwards" }).finished.then(() => { c.style.opacity = 1; c.getAnimations().forEach(a => a.cancel()); own.remove(); }, () => {}); grown = null; rush = 1; } tips = i; };
    };

    // -- every frame --
    const G = (g, s, x, y, r, a) => { if (a <= .004 || x < -r || x > F.W + r) return; g.globalAlpha = min(1, a); g.drawImage(s, x - r, y - r, 2 * r, 2 * r); };
    const line = (g, p, a, b, w, c, alpha, x) => { if (b - a < 1) return; g.globalAlpha = alpha; g.strokeStyle = c; g.lineWidth = w; g.beginPath(); for (let i = a; i <= b; i++) g[i > a ? "lineTo" : "moveTo"](p[i][0] - x, p[i][1]); g.stroke(); };
    const full = (g, T, x, y, a) => { if (a < .01) return; const key = `full/${C.dark}/${cells.indexOf(T)}/${T.seed}`, c = arts[key] || (arts[key] = charged(T, C, F.ratio)); g.globalAlpha = min(1, a); g.drawImage(c, x - c.half, y - c.half, 2 * c.half, 2 * c.half); };
    // Where frames take too long, the blurred cells in the distance are given up, first the farthest.
    let mean = 17, counted = 0; const spare = (ms, busy) => { if (busy || NL.calm.matches) { counted = 0; mean = 17; return; } mean += (ms - mean) * .04; if (++counted < 70 || mean < 20.8) return; const c = [deep, mid].find(q => !q.spared); if (c) { c.spared = true; c.style.opacity = 0; } counted = 0; mean = 17; };

    const P = {
      fit(f) { F = f; span = round(F.W * 1.06); arts = {}; cells = Array.from({ length: F.spots.length + 1 }, (_, k) => k).map(plan); cells.forEach((_, k) => { if (k < cells.length - 1) wire(k); }); host.classList.toggle("mirror", F.rtl); at = F.at; paint(F.dark); aim(at); },
      arm(k, i, s) { const p = cells[k].inputs[i], [x, y] = p ? place(p, s) : [-99, -99]; return [over(x - (cam - k) * span), y]; },
      paint, ahead, open: () => sprout(), hurry() { rush = 4; }, look() {},
      set(k, id) { at = k; waves = []; pulses = []; glide = null; aim(k); stand(k, k + 1); const end = k === F.spots.length; ["learn", "work", "build"].forEach((q, i) => { lit[i] = shown[i] = end ? q === id ? 1 : .07 : 0; }); names(end, id); },
      fire(k) { idle = false; stand(k, k + 1); waves.push({ T: cells[k], x: k * span, d: 0, pace: cells[k].reach / 300, power: 1 }); },
      fly(k, on) { idle = false; rush = 1; return new Promise(done => pulses.push({ A: cells[k].axon, x: k * span, t: -90, k, time: TRAVEL, on, done })); },
      back(k) { idle = false; const from = at; at = k; stand(...Array.from({ length: from - k + 1 }, (_, q) => k + q)); return new Promise(done => { glide = { from: cam, to: k, t: 0, ms: 620, done }; }); },
      end(id, say) { const n = F.spots.length, A = cells[n - 1].axon; at = n; names(true, id); return new Promise(done => A.forks.forEach((f, i) => { const mine = F.names[i].id === id; pulses.push({ A: f, x: (n - 1) * span, t: 0, time: 380, faint: !mine, done: () => { const T = cells[n].hubs[i]; waves.push({ T, x: n * span, d: 0, pace: T.reach / 420, power: mine ? 1 : .28 }); lit[i] = mine ? 1 : .07; if (mine) { say(true); setTimeout(done, clear); } } }); })); },
      step(ms, S) {
        clock = S.clock; if (grown) grown(ms); spare(ms, S.busy);
        for (const w of waves) w.d += w.pace * ms; waves = waves.filter(w => w.d < w.T.reach * 1.5);
        for (const p of pulses) { p.t += ms * (p.on ? rush : 1); const s = clamp(p.t / p.time, 0, 1); if (p.on) { if (p.t > 0 && !p.end) aim(p.k + both(clamp((p.t + 40) / (p.time * .96), 0, 1))); p.on(s); } if (s >= 1 && !p.end) { p.end = clock; if (p.on) { at = p.k + 1; aim(at); } p.done(); } } pulses = pulses.filter(p => !p.end || clock - p.end < 420);
        if (glide) { const q = glide; q.t += ms * rush; const s = clamp(q.t / q.ms, 0, 1); aim(q.from + (q.to - q.from) * both(s)); if (s >= 1) { glide = null; q.done(); } } if (!glide && !grown && !pulses.length) rush = 1;
      },
      draw(g, S) {
        const { u } = F, X = cam * span; if (F.rtl) { g.save(); g.translate(F.W, 0); g.scale(-1, 1); } const a = css(C.a), hotC = css(C.hot), T = cells[min(S.at, cells.length - 1)], { input, flash, busy } = S;
        if (T.inputs.length) {
          const x = X - S.at * span, k = S.charge, sx = T.S[0] - x, sy = T.S[1]; if (!busy || input) { G(g, C.glow, sx, sy, T.R * (2.2 + 3.4 * k), .8 * k ** 1.3); full(g, T, sx, sy, k ** 1.15); }
          const p = input && T.inputs[input.i], s = input ? input.s : 0; if (p && s > .01) { const n = p.length - 1, e = round(s * n); for (let j = 0; j < e; j += 6) { const m = min(e, j + 6), w = min(9 * u, p[j][2]); line(g, p, j, m, w + 9 * u, a, .1 + .08 * j / e, x); line(g, p, j, m, w * .62 + .8 * u, j > e - 26 ? hotC : a, .55 + .45 * j / e, x); } }
          if (flash > .02) { G(g, C.glow, sx, sy, T.R * (4 + 5 * (1 - flash)), flash * 1.5); full(g, T, sx, sy, flash * 1.5); G(g, C.core, sx, sy, T.R * (1 + 1.7 * flash), flash * flash * 1.2); g.globalAlpha = flash * .5; g.strokeStyle = a; g.lineWidth = 1.6 * u; g.beginPath(); g.arc(sx, sy, T.R * (1.3 + 6 * (1 - flash)), 0, TAU); g.stroke(); }
        }
        // A spike also runs back into the dendrites.
        for (const w of waves) { const x = X - w.x, tail = 120 * u, lo = w.d - tail; for (const q of w.T.bits) { const d = q[5]; if (d < lo) continue; if (d > w.d) break; const s = 1 - (w.d - d) / tail; g.globalAlpha = w.power * s * s * .9 * (1 - .55 * d / w.T.reach); g.strokeStyle = s > .8 ? hotC : a; g.lineWidth = min(q[4], 12 * u) * .8 + 1.1 * u; g.beginPath(); g.moveTo(q[0] - x, q[1]); g.lineTo(q[2] - x, q[3]); g.stroke(); } }
        for (const p of pulses) { if (p.t < 0) continue; const s = clamp(p.t / p.time, 0, 1); g.save(); g.translate(p.x - X, 0); spike(g, p.A, (p.on ? both(s) * .8 + s * .2 : s) * p.A.all, { u, C, power: p.faint ? .35 : 1, since: p.end ? clock - p.end : null }); g.restore(); }
        const n = F.spots.length, E = cells[n]; if (cam > n - 1) E.hubs.forEach((h, i) => { shown[i] += (lit[i] - shown[i]) * .13; const k = shown[i], x = X - n * span; if (k < .01) return; G(g, C.glow, h.S[0] - x, h.S[1], h.R * 4.6 * (1 + .05 * sin(clock / 300)), .85 * k); full(g, h, h.S[0] - x, h.S[1], k); });
        if (grown && tips) { const T = cells[0]; for (let i = tips - 1; i >= 0 && T.bits[i][5] > T.bits[tips - 1][5] - 11 * u; i--) { const q = T.bits[i]; G(g, C.glow, q[2] - X, q[3], 13 * u, .8); G(g, C.core, q[2] - X, q[3], 4.6 * u, .95); } } g.globalAlpha = 1; if (F.rtl) g.restore();
      },
      close() { shut = true; clearTimeout(timer); },
    };
    return P;
  };
})(globalThis.NL || (globalThis.NL = {}));
