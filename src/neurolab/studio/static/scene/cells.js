// Neurons, one at a time and live: the same equations and the same steps as NeuroLab's Python engine.
"use strict";
(NL => {
  NL.cells = NL.cells || {};
  // What a formula may call. The equations of a model arrive as JavaScript that uses only these.
  const F = NL.F = {
    ...Object.fromEntries(["log", "log10", "sqrt", "abs", "sin", "cos", "tan", "sinh", "cosh", "tanh", "min", "max"].map(n => [n, Math[n]])),
    clip: (x, a, b) => Math.min(Math.max(x, a), b), where: (c, a, b) => c ? a : b, exp: x => Math.exp(Math.min(x, 700)),
    exprel: x => Math.abs(x) < 1e-5 ? 1 + x / 2 + x * x / 6 : x > 700 ? Math.exp(700) / x : Math.expm1(x) / x,
  };

  // -- one step ----------------------------------------------------------------------------------
  const push = (M, y, p, cap, share, iv) => { if (y[iv] > cap) { y = y.slice(); y[iv] = cap; } const r = M.rates(y, p); if (share < 1) r[iv] *= share; return r; };
  const add = (a, b, k) => a.map((v, i) => v + k * b[i]);
  function flow(M, x, p, h, cap, share, iv) {
    const a = push(M, x, p, cap, share, iv);
    if (M.method === "euler") return add(x, a, h);
    const b = push(M, add(x, a, h / 2), p, cap, share, iv);
    if (M.method === "rk2") return add(x, b, h);
    const c = push(M, add(x, b, h / 2), p, cap, share, iv), d = push(M, add(x, c, h), p, cap, share, iv);
    return x.map((v, i) => v + h / 6 * (a[i] + 2 * (b[i] + c[i]) + d[i]));
  }
  // Moves the neuron on by h ms. MEM remembers its pause after a spike; mem.fired is the part of the step at which it fired, or 0.
  NL.advance = (M, x, p, h, mem) => {
    const iv = M.iv, resets = M.reset.length > 0, line = M.level ? M.level(x, p)[0] : Infinity;
    let share = 1;
    if (mem.hold > 0) { share = NL.clip01(1 - mem.hold / h); mem.hold = Math.max(0, mem.hold - h); }
    let y = flow(M, x, p, h, resets ? line : Infinity, share, iv);
    mem.fired = 0;
    if (!M.level) return y;
    const above = M.level(y, p)[0], g0 = x[iv] - line, g1 = y[iv] - above;
    if (resets) {
      if (g1 < 0) return y;
      const rise = g1 - g0, part = isFinite(rise) && rise > 0 ? Math.min(1, Math.max(1e-9, -g0 / rise)) : 1;
      let z = x.map((v, i) => v + part * ((isFinite(y[i]) ? y[i] : 0) - v));
      z[iv] = line;
      for (const [k, f] of M.reset) z[k] = f(z, p)[0];
      const left = (1 - part) * h, pause = M.pause ? M.pause(z, p)[0] : 0;
      if (M.pause) { mem.hold = Math.max(0, pause - left); share = NL.clip01(1 - pause / Math.max(left, 1e-12)); } else share = 1;
      z = flow(M, z, p, left, line, share, iv);
      z[iv] = Math.min(z[iv], line - 1e-9);
      mem.fired = part;
      return z;
    }
    if (mem.armed && g0 < 0 && g1 >= 0) { mem.armed = false; mem.fired = Math.min(1, Math.max(1e-9, -g0 / (g1 - g0))); }
    if (!mem.armed) mem.armed = M.rearm ? !!M.rearm(y, p)[0] : g1 < 0;
    return y;
  };
  NL.clip01 = v => Math.min(1, Math.max(0, v));

  // Fills in what the page needs to know about a model, once.
  NL.cell = id => {
    const M = NL.cells[id];
    if (!M) throw new Error(`There is no neuron called ${id}`);
    if (M.iv === undefined) { M.iv = M.states.indexOf("v"); M.is = M.second ? M.states.indexOf(M.second) : -1; M.iI = M.params.findIndex(p => p.name === "I"); M.flat = M.is < 0; }
    return M;
  };

  // -- a neuron that keeps going -------------------------------------------------------------------
  // INPUT(t) is added to the current I. Everything it does since it started can be read from it.
  NL.Neuron = class {
    constructor(id, preset = "", changes = {}) { this.M = NL.cell(id); this.input = null; this.load(preset, changes); }
    load(preset, changes = {}) {
      const M = this.M, from = M.presets.find(q => q.name === preset) || M.presets[0];
      this.preset = from ? from.name : ""; this.begin = from ? from.start : M.start;
      this.P = M.params.map(q => changes[q.name] ?? (from && q.name in from.params ? from.params[q.name] : q.value));
      this.base = M.params.map(q => from && q.name in from.params ? from.params[q.name] : q.value);
      this.restart();
    }
    restart() { this.x = this.start(); this.mem = { hold: 0, armed: true, fired: 0 }; this.t = 0; this.spikes = []; }
    start() { return this.begin.slice(); }
    get v() { return this.x[this.M.iv]; }
    get(name) { return this.P[this.M.params.findIndex(q => q.name === name)]; }
    set(name, v) { this.P[this.M.params.findIndex(q => q.name === name)] = v; }
    get changes() { return this.M.params.map((q, i) => [q.name, this.P[i], this.base[i]]).filter(([, v, b]) => Math.abs(v - b) > 1e-9 * (1 + Math.abs(b))); }
    kick(dv) { this.x = this.x.slice(); this.x[this.M.iv] += dv; }
    get ceiling() { const M = this.M; return M.reset.length && M.level ? M.level(new Array(M.states.length).fill(0), this.P)[0] : Infinity; }
    // Runs on for MS milliseconds and hands every step to SEE(t, state, fired).
    run(ms, see, h = this.M.dt) {
      const M = this.M, i = M.iI, p = this.input ? this.P.slice() : this.P;
      for (let n = Math.max(1, Math.round(ms / h)); n > 0; n--) {
        if (this.input) p[i] = this.P[i] + this.input(this.t);
        this.x = NL.advance(M, this.x, p, h, this.mem);
        if (!isFinite(this.x[M.iv])) this.x = this.begin.slice();
        const fired = this.mem.fired;
        if (fired) { this.spikes.push(this.t + fired * h); if (this.spikes.length > 4000) this.spikes.splice(0, 1000); }
        this.t += h;
        if (see) see(this.t, this.x, fired);
      }
    }
    // Spikes per second of late, from the gaps between spikes; 0 when it has gone quiet.
    rate(window = 1000) {
      const s = this.spikes, from = this.t - window;
      let k = s.length; while (k > 0 && s[k - 1] > from) k--;
      const n = s.length - k;
      if (n < 2) return 0;
      const mean = (s[s.length - 1] - s[k]) / (n - 1);
      return this.t - s[s.length - 1] > 2.5 * mean ? 0 : 1000 / mean;
    }
    // Steady rate at a current, from a run of its own that nobody sees.
    rateAt(I, T = 800, skip = 300) {
      const M = this.M, p = this.P.slice(), h = M.reset.length ? Math.max(M.dt, .1) : Math.min(.05, M.dt * 2), mem = { hold: 0, armed: true, fired: 0 };
      p[M.iI] = I; let x = this.begin.slice(), n = 0, first = 0, last = 0;
      for (let t = 0; t < T; t += h) { x = NL.advance(M, x, p, h, mem); if (!isFinite(x[M.iv])) break; if (mem.fired && t > skip) { if (!n) first = t; last = t; n++; } }
      return n > 2 ? 1000 * (n - 1) / (last - first) : n * 1000 / (T - skip);
    }

    // -- where nothing moves -----------------------------------------------------------------------
    // The other variables come to rest while the voltage (and what KNOWN holds) stands still.
    settle(v, known = {}, p = this.P) {
      const M = this.M, y = this.begin.slice(); y[M.iv] = v;
      for (const k in known) y[k] = known[k];
      const free = [...y.keys()].filter(i => i !== M.iv && !(i in known));
      for (let n = 0; n < (free.length > 1 ? 25 : 2); n++) {
        let worst = 0;
        for (const i of free) {
          const was = y[i], f0 = M.rates(y, p)[i]; y[i] = was + 1e-3;
          const slope = (M.rates(y, p)[i] - f0) / 1e-3, to = slope < 0 ? was - f0 / slope : was;
          y[i] = isFinite(to) ? to : was; worst = Math.max(worst, Math.abs(y[i] - was) / (1 + Math.abs(was)));
        }
        if (worst < 1e-9) break;
      }
      return y;
    }
    jacobian(y) {
      const M = this.M, N = y.length, J = y.map(() => []);
      for (let k = 0; k < N; k++) {
        const s = 1e-5 * (1 + Math.abs(y[k])), a = y.slice(), b = y.slice(); a[k] += s; b[k] -= s;
        const fa = M.rates(a, this.P), fb = M.rates(b, this.P);
        for (let i = 0; i < N; i++) J[i][k] = (fa[i] - fb[i]) / (2 * s);
      }
      return J;
    }
    equilibria() {
      const M = this.M, P = this.P, span = M.range[1] - M.range[0], lo = M.range[0] - .3 * span, hi = Math.min(M.range[1] + .1 * span, this.ceiling), n = 600, out = [];
      const pull = v => M.rates(this.settle(v), P)[M.iv];
      let a = lo, fa = pull(lo);
      for (let k = 1; k <= n; k++) {
        const b = lo + (hi - lo) * k / n, fb = pull(b);
        if (isFinite(fa) && isFinite(fb) && fa * fb < 0) {
          let l = a, r = b;
          for (let i = 0; i < 45; i++) { const m = (l + r) / 2; if (pull(m) * fa > 0) l = m; else r = m; }
          const y = this.settle((l + r) / 2);
          if (Math.abs(M.rates(y, P)[M.iv]) < 1e-3 * (Math.abs(fa) + Math.abs(fb)) + 1e-6) {
            const e = NL.eigen(this.jacobian(y)), up = e.filter(q => q[0] > 0).length, ring = e.some(q => Math.abs(q[1]) > 1e-9);
            out.push({ y, v: y[M.iv], stable: !up, kind: !up ? (ring ? "stable focus" : "stable node") : up % 2 && y.length > 1 ? "saddle" : ring ? "unstable focus" : "unstable node", hz: Math.max(...e.map(q => Math.abs(q[1]))) * 1000 / (2 * Math.PI) });
          }
        }
        a = b; fa = fb;
      }
      return out;
    }
  };

  // Eigenvalues through the characteristic polynomial (Faddeev-LeVerrier) and its roots (Durand-Kerner).
  NL.eigen = A => {
    const n = A.length, c = [1]; let B = A.map(r => r.map(() => 0));
    for (let k = 1; k <= n; k++) {
      const C = B.map((r, i) => r.map((v, j) => v + (i === j ? c[k - 1] : 0)));
      B = A.map(r => r.map((_, j) => r.reduce((s, v, m) => s + v * C[m][j], 0)));
      c.push(-B.reduce((s, r, i) => s + r[i], 0) / k);
    }
    if (n === 1) return [[-c[1], 0]];
    if (n === 2) { const d = c[1] * c[1] - 4 * c[2]; return d >= 0 ? [[(-c[1] + Math.sqrt(d)) / 2, 0], [(-c[1] - Math.sqrt(d)) / 2, 0]] : [[-c[1] / 2, Math.sqrt(-d) / 2], [-c[1] / 2, -Math.sqrt(-d) / 2]]; }
    const mul = (a, b) => [a[0] * b[0] - a[1] * b[1], a[0] * b[1] + a[1] * b[0]], div = (a, b) => { const d = b[0] * b[0] + b[1] * b[1] || 1e-300; return [(a[0] * b[0] + a[1] * b[1]) / d, (a[1] * b[0] - a[0] * b[1]) / d]; };
    const size = 1 + Math.max(...c.map(Math.abs)), R = Array.from({ length: n }, (_, k) => { const a = 2 * Math.PI * k / n + .4, r = Math.min(size, Math.pow(Math.abs(c[n]) || 1e-3, 1 / n) + .01); return [r * Math.cos(a), r * Math.sin(a)]; });
    for (let it = 0; it < 400; it++) {
      let w = 0;
      for (let k = 0; k < n; k++) {
        let v = [1, 0]; for (let i = 1; i <= n; i++) { v = mul(v, R[k]); v[0] += c[i]; }
        let d = [1, 0]; for (let j = 0; j < n; j++) if (j !== k) d = mul(d, [R[k][0] - R[j][0], R[k][1] - R[j][1]]);
        const q = div(v, d); R[k][0] -= q[0]; R[k][1] -= q[1]; w = Math.max(w, Math.hypot(...q));
      }
      if (w < 1e-11) break;
    }
    return R;
  };

  // Lines where F(x, y) = 0 inside a window, as short segments.
  NL.zero = (f, [x0, x1], [y0, y1], nx = 90, ny = 60) => {
    const G = [], X = i => x0 + (x1 - x0) * i / nx, Y = j => y0 + (y1 - y0) * j / ny, out = [], cut = (a, b) => a / (a - b);
    for (let j = 0; j <= ny; j++) { G.push([]); for (let i = 0; i <= nx; i++) G[j].push(f(X(i), Y(j))); }
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const a = G[j][i], b = G[j][i + 1], c = G[j + 1][i + 1], d = G[j + 1][i], p = [];
      if (a * b < 0) p.push([X(i + cut(a, b)), Y(j)]);
      if (b * c < 0) p.push([X(i + 1), Y(j + cut(b, c))]);
      if (d * c < 0) p.push([X(i + cut(d, c)), Y(j + 1)]);
      if (a * d < 0) p.push([X(i), Y(j + cut(a, d))]);
      for (let k = 0; k + 1 < p.length; k += 2) out.push([p[k], p[k + 1]]);
    }
    return out;
  };
})(globalThis.NL || (globalThis.NL = {}));
