// The whole-brain model of neurolab/engine/brains/brain.py, for the browser.
// The test suite runs both on the same input and compares them.
class BrainEngine {
  constructor(model, seed = 1) {
    this.m = model; this.n = model.alive.length;
    const n = this.n;
    this.depth = Math.max(...model.lag) + 1;
    this.history = new Float64Array(this.depth * n);
    this.y = [0, 1, 2].map(() => new Float64Array(n));
    this.z = [0, 1, 2].map(() => new Float64Array(n));
    this.push = new Float64Array(n);            // extra input while a region is being stimulated
    this.hot = new Uint8Array(n);
    this.alive = new Uint8Array(n).fill(1);
    this.split = false; this.step = 0; this.spare = null;
    this.state = seed >>> 0;
    this.set({ ...model.presets[0].params });
    for (let i = 0; i < n; i++) {
      this.y[0][i] = 0.1; this.y[1][i] = 18 + 6 * (this.random() - 0.5); this.y[2][i] = 12 + 6 * (this.random() - 0.5);
    }
    this.fill();
  }
  random() { // mulberry32: small, fast and repeatable
    let t = (this.state = (this.state + 0x6d2b79f5) >>> 0);
    t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  normal() {
    if (this.spare !== null) { const s = this.spare; this.spare = null; return s; }
    const r = Math.sqrt(-2 * Math.log(1 - this.random())), a = 2 * Math.PI * this.random();
    this.spare = r * Math.sin(a); return r * Math.cos(a);
  }
  set(params) { this.p = { ...this.p, ...params }; this.prepare(); }
  toggle(what, i, on) { this[what][i] = on ? 1 : 0; this.prepare(); if (what === 'alive' && on) this.wake(i); }
  wake(i) { this.y[0][i] = 0.1; this.y[1][i] = 18; this.y[2][i] = 12; for (const z of this.z) z[i] = 0; }
  prepare() {
    const { m, n, p } = this, k = p.tempo, h = 0.001;
    this.a = m.rateE * k; this.b = m.rateI * k;
    this.links = [];
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      const w = m.wiring[i * n + j];
      if (w > 0 && this.alive[i] && this.alive[j] && !(this.split && m.side[i] !== m.side[j])) this.links.push([i, j, w * p.coupling, m.lag[i * n + j]]);
    }
    this.lt = Int32Array.from(this.links, l => l[0]); this.lf = Int32Array.from(this.links, l => l[1]);
    this.lw = Float64Array.from(this.links, l => l[2]); this.ld = Int32Array.from(this.links, l => l[3]);
    this.base = Float64Array.from(m.back, x => p.drive + p.back * x);
    this.A = Float64Array.from({ length: n }, (_, i) => (this.hot[i] ? Math.max(m.hot, p.excite) : p.excite) * k);
    this.gE = this.A.map(x => x / this.a); this.gI = p.inhibit * k / this.b;
    this.jolt = this.A.map(x => x * this.a * p.noise * Math.sqrt(h * 0.001));
    this.fa = Math.exp(-this.a * h); this.ha = Math.exp(-this.a * h / 2);
    this.fb = Math.exp(-this.b * h); this.hb = Math.exp(-this.b * h / 2);
  }
  fire(v) { return 5 / (1 + Math.exp(0.56 * (6 - v))); }
  fill() { for (let i = 0; i < this.n; i++) for (let d = 0; d < this.depth; d++) this.history[d * this.n + i] = this.alive[i] ? this.fire(this.y[1][i] - this.y[2][i]) : 0; }
  advance() { // one millisecond
    const { n, depth, history: H, y, z, a, b, gE, gI, fa, ha, fb, hb } = this, h = 0.001, slot = this.step % depth;
    const [y0, y1, y2] = y, [z0, z1, z2] = z;
    for (let i = 0; i < n; i++) H[slot * n + i] = this.alive[i] ? this.fire(y1[i] - y2[i]) : 0;
    const drive = Float64Array.from(this.base);
    for (let i = 0; i < n; i++) drive[i] += this.push[i];
    const { lt, lf, lw, ld } = this;
    for (let q = 0; q < lt.length; q++) { let s = slot - ld[q]; if (s < 0) s += depth; drive[lt[q]] += lw[q] * H[s * n + lf[q]]; }
    for (let i = 0; i < n; i++) {
      let u0 = gE[i] * this.fire(y1[i] - y2[i]), u1 = gE[i] * (drive[i] + 108 * this.fire(135 * y0[i])), u2 = gI * 33.75 * this.fire(33.75 * y0[i]);
      const m0 = (y0[i] - u0 + (z0[i] + a * (y0[i] - u0)) * h / 2) * ha + u0;
      const m1 = (y1[i] - u1 + (z1[i] + a * (y1[i] - u1)) * h / 2) * ha + u1;
      const m2 = (y2[i] - u2 + (z2[i] + b * (y2[i] - u2)) * h / 2) * hb + u2;
      u0 = gE[i] * this.fire(m1 - m2); u1 = gE[i] * (drive[i] + 108 * this.fire(135 * m0)); u2 = gI * 33.75 * this.fire(33.75 * m0);
      const d0 = y0[i] - u0, d1 = y1[i] - u1, d2 = y2[i] - u2, p0 = z0[i] + a * d0, p1 = z1[i] + a * d1, p2 = z2[i] + b * d2;
      y0[i] = (d0 + p0 * h) * fa + u0; z0[i] = (z0[i] - a * p0 * h) * fa;
      y1[i] = (d1 + p1 * h) * fa + u1; z1[i] = (z1[i] - a * p1 * h) * fa;
      y2[i] = (d2 + p2 * h) * fb + u2; z2[i] = (z2[i] - b * p2 * h) * fb;
      if (this.p.noise) z1[i] += this.jolt[i] * this.normal();
    }
    this.step++;
  }
  read(i) { return this.alive[i] ? this.y[1][i] - this.y[2][i] : 0; }
}
if (typeof module !== 'undefined') module.exports = { BrainEngine };
