// What the ten projects share: small helpers for drawing and for checking.
"use strict";
(NL => {
  const num = NL.num, clamp = NL.clamp;
  const T = NL.teach = {
    near: (a, b, d) => Math.abs(a - b) <= d,
    curve: (f, a, b, n = 160) => Array.from({ length: n + 1 }, (_, i) => { const x = a + (b - a) * i / n; return [x, f(x)]; }),
    // Small pictures for the list are drawn with the same mathematics as the lessons.
    frame: (w, h, pad = 12) => ({ x: pad, y: pad, w: w - 2 * pad, h: h - 2 * pad }),
    put: (g, b, pts, X, Y, c, width = 2) => NL.line(g, pts.map(([x, y]) => [b.x + (x - X[0]) / (X[1] - X[0]) * b.w, b.y + b.h - (y - Y[0]) / (Y[1] - Y[0]) * b.h]), c, width),
    // Names with their colours in one row above a chart.
    key: (g, list, x, y = 10) => { g.textAlign = "left"; g.textBaseline = "middle"; for (const [text, colour, kind] of list) { if (kind === "dot") NL.dot(g, x + 6, y, 4.5, colour); else { g.fillStyle = colour; g.fillRect(x, y - 1.5, 14, 3); } g.fillStyle = NL.C.ink; g.fillText(text, x + 20, y); x += g.measureText(text).width + 40; } },
    arrow: (g, x0, y0, x1, y1, colour, width = 3) => { const a = Math.atan2(y1 - y0, x1 - x0), l = Math.hypot(x1 - x0, y1 - y0); if (l < 2) return; const s = Math.min(13, l * .45); g.strokeStyle = g.fillStyle = colour; g.lineWidth = width; g.beginPath(); g.moveTo(x0, y0); g.lineTo(x1 - Math.cos(a) * s * .7, y1 - Math.sin(a) * s * .7); g.stroke(); g.beginPath(); g.moveTo(x1, y1); g.lineTo(x1 - Math.cos(a - .42) * s, y1 - Math.sin(a - .42) * s); g.lineTo(x1 - Math.cos(a + .42) * s, y1 - Math.sin(a + .42) * s); g.closePath(); g.fill(); },
    mean: a => a.reduce((s, x) => s + x, 0) / (a.length || 1),
    spread: a => { const m = T.mean(a); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length || 1)); },
    // The pauses between the last spikes of neuron I.
    pauses: (L, i = 0) => { const t = L.spikes.filter(s => s[1] === i).map(s => s[0]); return t.slice(1).map((x, k) => x - t[k]); },
    // The rate of the neurons FROM to FROM + N in steps of STEP ms, over the last MS.
    flow: (L, from, n, ms = 1000, step = 2) => { const end = Math.floor(L.time / step), m = Math.round(ms / step), out = new Float64Array(m); for (const [t, i] of L.spikes) { if (i < from || i >= from + n) continue; const k = Math.floor(t / step) - (end - m); if (k >= 0 && k < m) out[k]++; } return out; },
    // How strong every rhythm is in a list of numbers that lie STEP ms apart.
    power: (x, step) => { let n = 1; while (n * 2 <= x.length) n *= 2; const re = new Float64Array(n), im = new Float64Array(n), a = Array.from(x.slice(x.length - n)), m = T.mean(a); for (let k = 0; k < n; k++) re[k] = (a[k] - m) * (.5 - .5 * Math.cos(2 * Math.PI * k / n)); NL.fft(re, im); const p = []; for (let k = 1; k < n / 2; k++) p.push([k * 1000 / (n * step), (re[k] ** 2 + im[k] ** 2) / n]); return p.map((q, i) => [q[0], (p[Math.max(0, i - 1)][1] + 2 * q[1] + p[Math.min(p.length - 1, i + 1)][1]) / 4]); },
    LEAKY: "neuron leaky\n  v' = (rest - v + R*I) / tau\n  rest = -65 mV, R = 10, tau = 12 ms\n  fire when v > -50, then v = rest, pause 2 ms\n",
    // Hodgkin and Huxley's squid axon, 1952, with whatever pushes it.
    squid: (push, potassium = "gK*n^4*(v + 77)") => `neuron squid
  v' = (I - Na - K - leak) / C
  Na = gNa*m^3*h*(v - 50)
  K = ${potassium}
  leak = 0.3*(v + 54.4)
  m' = a_m*(1 - m) - b_m*m
  h' = a_h*(1 - h) - b_h*h
  n' = a_n*(1 - n) - b_n*n
  a_m = 1/exprel(-(v + 40)/10)
  b_m = 4*exp(-(v + 65)/18)
  a_h = 0.07*exp(-(v + 65)/20)
  b_h = 1/(1 + exp(-(v + 35)/10))
  a_n = 0.1/exprel(-(v + 55)/10)
  b_n = 0.125*exp(-(v + 65)/80)
  gNa = 120 mS/cm2, gK = 36 mS/cm2, C = 1 uF/cm2
  fire when v > 0
  shape pyramidal

cell A
${push}
`,
    // Opens a program of the learner in the Station.
    station: (text, name) => p => p.ctx.open("station", { text, name }, { fresh: true }),
  };
})(globalThis.NL || (globalThis.NL = {}));
