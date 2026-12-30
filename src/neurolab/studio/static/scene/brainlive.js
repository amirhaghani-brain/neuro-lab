// The whole-brain model, computed here while you look, as something that the stage can play.
"use strict";
(NL => {
  const clamp = NL.clamp;

  // The model as something that the stage can play. It keeps the last seconds.
  NL.BrainLive = class {
    constructor(D, model, state = "rest", seed = 1) {
      this.D = D; this.model = model; this.step = 2; this.keep = 4096; this.items = model.alive.length; this.data = new Float32Array(this.keep * this.items); this.frames = 0; this.oldest = 0; this.t = 0; this.on = true; this.pace = 500; this.window = 3000; this.rows = []; this.chosen = -1; this.curves = true; this.shown = new Float32Array(this.items); this.mean = new Float32Array(this.items).fill(6); this.kinds = null; this.pokes = []; this.notes = []; this.tail = null; this.seed = seed;
      this.head = { kind: "brain", title: "The brain", step: this.step, duration: 0, wires: D.head.wires, off: [] }; const p = model.presets.find(q => q.name === state) || model.presets[0]; this.state = p.name; this.engine = new BrainEngine({ ...model, presets: [p] }, seed); this.params = { ...p.params }; this.warm();
    }
    warm() { for (let i = 0; i < 1500; i++) this.engine.advance(); const n = this.items, sum = new Float64Array(n); for (let k = 0; k < 1000; k++) { this.engine.advance(); for (let i = 0; i < n; i++) sum[i] += this.engine.read(i); } for (let i = 0; i < n; i++) this.mean[i] = sum[i] / 1000; this.engine.step = this.engine.step % this.engine.depth + this.engine.depth; }
    set(name, v) { this.params[name] = v; this.engine.set({ [name]: v }); }
    use(state) { const p = this.model.presets.find(q => q.name === state); this.state = state; this.params = { ...p.params }; this.engine.set(p.params); }
    poke(i, strength = 250, length = 100) { this.pokes.push([i, this.t + length, strength]); this.engine.push[i] = strength; }
    toggle(what, i, on) { this.engine.toggle(what, i, on); if (what === "alive") this.head.off = [...this.engine.alive].map((a, k) => a ? -1 : k).filter(k => k >= 0); }
    split(on) { this.engine.split = on; this.engine.prepare(); }
    value(frame, i) { return this.data[frame % this.keep * this.items + i]; }
    move(ms) {
      if (!this.on || ms <= 0) return; this.owed = Math.min(80, (this.owed || 0) + ms); const stop = performance.now() + 11, n = this.items;
      while (this.owed >= this.step && performance.now() < stop) { for (const p of this.pokes) if (this.t >= p[1]) this.engine.push[p[0]] = 0; if (this.pokes.length) this.pokes = this.pokes.filter(p => this.t < p[1]); for (let k = 0; k < this.step; k++) this.engine.advance(); const at = this.frames % this.keep * n, row = new Float32Array(n); for (let i = 0; i < n; i++) { const v = this.engine.read(i); this.data[at + i] = v; this.mean[i] += (v - this.mean[i]) * .008; row[i] = clamp((v - this.mean[i]) / (this.loud || 4) / 1.7, 0, 1); } this.rows.push(row); this.frames++; this.oldest = Math.max(0, this.frames - this.keep + 1); this.t += this.step; this.owed -= this.step; }
      if (this.rows.length > 40) this.rows.splice(0, this.rows.length - 40);
    }
    // Slow enough to follow, single waves are shown. Faster, their size, so that nothing flickers.
    level() {
      const n = this.items, f = this.frames - 1, X = this.shown, a = Math.max(this.oldest, f - 90); if (f < 0) return X; const size = this.sizes = this.sizes || new Float32Array(n); let top = 0;
      for (let i = 0; i < n; i++) { let s = 0; for (let k = a; k <= f; k += 2) s += Math.abs(this.value(k, i) - this.mean[i]); size[i] = s / ((f - a) / 2 + 1); top = Math.max(top, size[i]); }
      // The strongest region sets the scale, slowly, and never below a tenth of a millivolt or so, so that silence stays dark.
      this.loud = this.loud ? this.loud + (Math.max(.6, top) - this.loud) * (top > this.loud ? .12 : .015) : Math.max(.6, top); for (let i = 0; i < n; i++) X[i] = this.pace <= 300 ? clamp((this.value(f, i) - this.mean[i]) / this.loud / 1.6, -1, 1) : clamp(size[i] / this.loud, 0, 1); return X;
    }
    chart(g, w, h, chart) { NL.brainWaves(g, w, h, chart, this); }
    told(p) { const r = this.D.head.regions[p.region]; return r ? [r.title, r.role] : null; }
    // How strong every rhythm is in region I, or on average in all: pairs of frequency and power.
    spectrum(i = -1) {
      const N = 1024, have = this.frames - this.oldest; if (have < N + 8) return null; const parts = Math.min(5, Math.floor((have - N) / (N / 2)) + 1), who = i >= 0 ? [i] : this.D.head.regions.map((_, k) => k).filter(k => this.engine.alive[k] && k % 3 === 0), out = new Float64Array(N / 2);
      for (const r of who) for (let p = 0; p < parts; p++) { const from = this.frames - N - p * N / 2, re = new Float64Array(N), im = new Float64Array(N); let m = 0; for (let k = 0; k < N; k++) m += this.value(from + k, r); m /= N; for (let k = 0; k < N; k++) re[k] = (this.value(from + k, r) - m) * (.5 - .5 * Math.cos(2 * Math.PI * k / N)); fft(re, im); for (let k = 1; k < N / 2; k++) out[k] += (re[k] ** 2 + im[k] ** 2) * 8 / 3 * 2 * this.step / 1000 / N; }
      return [...out].map((v, k) => [k * 1000 / (N * this.step), v / parts / who.length]).slice(1);
    }
    // How alike the waves of every two regions are, from -1 to 1.
    alike(last = 1500) {
      const n = this.items, F = Math.min(last, this.frames - this.oldest - 1); if (F < 400) return null; const a = Math.floor(F / 5), z = new Float32Array(n * a); for (let i = 0; i < n; i++) { let m = 0, s = 0; for (let k = 0; k < a; k++) m += z[i * a + k] = this.value(this.frames - F + k * 5, i); m /= a; for (let k = 0; k < a; k++) { const v = z[i * a + k] -= m; s += v * v; } s = Math.sqrt(s) || 1; for (let k = 0; k < a; k++) z[i * a + k] /= s; }
      const out = new Float32Array(n * n); for (let i = 0; i < n; i++) for (let j = i; j < n; j++) { let s = 0; for (let k = 0; k < a; k++) s += z[i * a + k] * z[j * a + k]; out[i * n + j] = out[j * n + i] = s; } return out;
    }
  };
  const fft = (re, im) => { const n = re.length; for (let i = 1, j = 0; i < n; i++) { let b = n >> 1; for (; j & b; b >>= 1) j ^= b; j ^= b; if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; } } for (let len = 2; len <= n; len <<= 1) { const a = -2 * Math.PI / len, wr = Math.cos(a), wi = Math.sin(a); for (let i = 0; i < n; i += len) { let cr = 1, ci = 0; for (let k = 0; k < len / 2; k++) { const p = i + k, q = p + len / 2, xr = re[q] * cr - im[q] * ci, xi = re[q] * ci + im[q] * cr; re[q] = re[p] - xr; im[q] = im[p] - xi; re[p] += xr; im[p] += xi; const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t; } } } }; NL.fft = fft;
  const BANDS = [["delta", 1, 4], ["theta", 4, 8], ["alpha", 8, 13], ["beta", 13, 30], ["gamma", 30, 60]]; NL.BANDS = BANDS;

  const modelOf = (() => { let p = null; return () => p || (p = NL.ask("/brain/model.json").catch(e => { p = null; throw e; })); })();
  NL.brainLive = async (state = "rest", seed = 1) => { const [D, m] = await Promise.all([NL.brainData(), modelOf()]); return new NL.BrainLive(D, m, state, seed); };
})(globalThis.NL || (globalThis.NL = {}));
