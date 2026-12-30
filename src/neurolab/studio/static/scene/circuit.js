// Networks that run live. A network file means the same here as in the Python engine: same neurons, synapses, delays and noise.
"use strict";
(NL => {
  // All synapses of one kind on one group share their conductance: what arrives simply adds up.
  class Channel {
    constructor(row, size) { this.row = row; this.size = size; this.depth = 2; this.slow = new Float64Array(size); this.fast = row.kind !== "kick" && row.rise > 0 ? new Float64Array(size) : null; this.quiet = true; this.out = new Float64Array(size); }
    prepare(h) { this.ring = Array.from({ length: this.depth }, () => new Float64Array(this.size)); this.used = new Uint8Array(this.depth); this.speed(h); }
    speed(h) {
      const { decay, rise } = this.row;
      this.fade = Math.exp(-h / decay); this.mean = (1 - this.fade) * decay / h; this.peak = 1;
      if (this.fast) { this.fade2 = Math.exp(-h / rise); this.mean2 = (1 - this.fade2) * rise / h; const top = Math.log(decay / rise) * decay * rise / (decay - rise); this.peak = 1 / (Math.exp(-top / decay) - Math.exp(-top / rise)); }
    }
  }
  const tagOf = (to, r) => r.kind === "kick" ? `${to}|kick` : [to, r.kind, r.decay, r.rise, r.reversal, r.magnesium].join("|");

  // Who sends to whom: for every sender its listeners, and factors for the strength where they differ.
  const joined = (row, n, m, same, lots) => {
    const lists = Array.from({ length: n }, () => []);
    if (row.pattern === "list") { const [pre, post, many] = row.pairs, factors = lists.map(() => []); for (let k = 0; k < pre.length; k++) { lists[pre[k] - 1].push(post[k] - 1); factors[pre[k] - 1].push(many[k]); } return { lists, factors }; }
    const away = row.near ? (i, j) => { let d = Math.abs((i + .5) / n - (j + .5) / m); d = Math.min(d, 1 - d); return Math.exp(-.5 * (d / row.near) ** 2); } : null, factors = away && row.pattern === "all" ? lists.map(() => []) : null;
    if (row.pattern === "one-to-one") for (let i = 0; i < Math.min(n, m); i++) lists[i].push(i);
    else if (row.each) for (let j = 0; j < m; j++) { const taken = new Set(); while (taken.size < Math.min(row.each, n - same)) { const i = Math.floor(lots() * n); if (!(same && i === j)) taken.add(i); } taken.forEach(i => lists[i].push(j)); }
    else if (row.pattern === "all") for (let i = 0; i < n; i++) for (let j = 0; j < m; j++) { const f = away ? away(i, j) : 1; if (f > 1e-3 && !(same && i === j)) { lists[i].push(j); if (factors) factors[i].push(f); } }
    else for (let i = 0; i < n; i++) {
      // Jumping to the next synapse is much faster than asking every pair.
      const p = row.chance, skip = p < 1 ? Math.log(1 - p) : -Infinity;
      for (let j = p < 1 ? Math.floor(Math.log(1 - lots()) / skip) : 0; j < m; j += 1 + (p < 1 ? Math.floor(Math.log(1 - lots()) / skip) : 0)) if (!(same && i === j) && (!away || lots() < away(i, j))) lists[i].push(j);
    }
    return { lists, factors };
  };
  // Some neurons of a group, counted from 0. Null when all are meant.
  const chosen = (row, key, group) => { const who = (row[key] || {})[group]; return who ? who.map(i => i - 1) : null; };
  const pairsOf = (row, from, to, lots) => {
    const same = from === to, A = chosen(row, "only_from", from.key), B = chosen(row, "only_to", to.key);
    if (!A && !B) return joined(row, from.n, to.n, same, lots);
    const a = A || Array.from({ length: from.n }, (_, i) => i), b = B || Array.from({ length: to.n }, (_, i) => i), alike = same && a.length === b.length && a.every((v, i) => v === b[i]);
    const got = joined(row, a.length, b.length, alike, lots), lists = Array.from({ length: from.n }, () => []), factors = got.factors ? lists.map(() => []) : null;
    got.lists.forEach((l, i) => l.forEach((j, k) => { if (same && !alike && a[i] === b[j]) return; lists[a[i]].push(b[j]); if (factors) factors[a[i]].push(got.factors[i][k]); }));
    return { lists, factors };
  };

  NL.Net = class {
    // SPEC is what the engine makes of a network file.
    constructor(spec, { seed = 1, h = 0 } = {}) {
      this.spec = spec; this.seed = seed; this.names = Object.keys(spec.groups); this.inputs = Object.keys(spec.inputs || {});
      this.h = h || spec.dt || Math.min(.1, ...this.names.map(k => NL.cell(spec.groups[k].model || spec.groups[k].neuron).dt));
      this.build();
    }
    build() {
      const { spec, h } = this, wiring = NL.lots(this.seed * 4 + 1), cells = NL.lots(this.seed * 4 + 2);
      this.lots = NL.lots(this.seed * 4 + 3); this.k = 0; this.channels = new Map(); this.paths = []; this.learners = []; this.gaps = [];
      // Drawing a million normal numbers a second is slow, so noise walks through a long list of them from a new place each step.
      if (!NL.normals) { const r = NL.lots(99); NL.normals = Float64Array.from({ length: 1 << 17 }, () => r.normal()); }
      let at = 0;
      this.groups = this.names.map(key => {
        const g = spec.groups[key], M = NL.cell(g.model || g.neuron), n = g.count, own = { ...g.params }, wide = g.spread || {}, each = g.each || {};
        const P = M.params.map(p => {
          const base = own[p.name] ?? p.value, w = wide[p.name] || 0, lo = Math.min(p.low, base), hi = Math.max(p.high, base);
          return Float64Array.from({ length: n }, (_, i) => each[p.name] ? each[p.name][i] : w ? (p.name === "I" ? base + w * cells.normal() : NL.clamp01(base + w * cells.normal(), lo, hi)) : base);
        });
        // Each neuron starts where it rests, a little apart from the others so that they do not all fire at once.
        const S = M.states.map(() => new Float64Array(n)), first = new Map();
        for (let i = 0; i < n; i++) {
          const varied = Object.keys(wide).length || Object.keys(each).length, tag = varied ? i : 0;
          if (!first.has(tag)) { const p = P.map(a => a[i]); first.set(tag, NL.begin(M, g, p)); }
          first.get(tag).forEach((v, k) => S[k][i] = v);
          if (g.scatter) S[M.iv][i] += g.scatter * cells();
        }
        const G = { key, n, M, S, P, I: new Float64Array(n), armed: new Uint8Array(n).fill(1), hold: new Float64Array(n), out: new Int32Array(n), noise: g.noise || 0, from: at, channels: [], leaving: [], entering: [], heard: 0, count: 0, resets: M.reset.length > 0, deaf: !!g.deaf, names: g.names || null };
        at += n; return G;
      });
      this.senders = this.inputs.map(key => { const s = { key, n: spec.inputs[key].count, row: spec.inputs[key], from: at, leaving: [], count: 0, at: 0 }; at += s.n; if (s.row.times) { s.list = s.row.times.flatMap((t, i) => t.map(q => [q + s.row.start, i])).sort((a, b) => a[0] - b[0]); } return s; });
      this.size = at;
      const byName = Object.fromEntries([...this.groups, ...this.senders].map(g => [g.key, g])); this.byName = byName;
      const channel = (to, row) => { const t = tagOf(to, row); if (!this.channels.has(t)) { const c = new Channel(row, byName[to].n); this.channels.set(t, c); byName[to].channels.push(c); } return this.channels.get(t); };
      for (const [name, row] of Object.entries(spec.synapses || {})) for (const from of row.from) for (const to of row.to) if (row.kind === "gap") this.join(name, row, byName[from], byName[to], wiring); else this.wire(name, row, byName[from], byName[to], channel(to, row), wiring);
      this.drips = Object.entries(spec.background || {}).flatMap(([name, row]) => row.to.map(to => ({ name, row, channel: channel(to, row), n: byName[to].n, only: chosen(row, "only", to) })));
      for (const c of this.channels.values()) c.prepare(h);
      this.pushes = Object.entries(spec.stimuli || {}).flatMap(([name, row]) => row.to.map(to => ({ name, row, group: byName[to], only: chosen(row, "only", to), a: Math.round(row.part[0] * byName[to].n), b: Math.max(Math.round(row.part[0] * byName[to].n) + 1, Math.round(row.part[1] * byName[to].n)) })));
    }
    // Gap junctions: current flows between two neurons all the time, from the higher voltage to the lower one.
    join(name, row, from, to, lots) {
      const { lists, factors } = pairsOf(row, from, to, lots), a = [], b = [], each = [], seen = new Set(), same = from === to, list = row.pattern === "list";
      lists.forEach((l, i) => l.forEach((j, k) => {
        if (same) { if (i === j || (!list && i > j)) return; const key = Math.min(i, j) * to.n + Math.max(i, j); if (seen.has(key)) return; seen.add(key); }
        a.push(i); b.push(j); each.push(factors ? factors[i][k] : 1);
      }));
      const g = { name, row, from, to, a: Int32Array.from(a), b: Int32Array.from(b), each, weight: Float64Array.from(each, f => { const w = row.weight * f; return row.spread ? Math.max(0, w + row.spread * lots.normal()) : w; }), count: a.length };
      for (const G of [from, to]) if (!G.ahead) { G.ahead = new Float64Array(G.n); G.was = Float64Array.from(G.S[G.M.iv]); }
      this.gaps.push(g);
    }
    // The current through all junctions in the middle of the coming step, with the voltages carried on as they were moving.
    flow() {
      for (const G of this.groups) if (G.ahead) { const V = G.S[G.M.iv]; for (let i = 0; i < G.n; i++) { G.ahead[i] = V[i] + .5 * (V[i] - G.was[i]); G.was[i] = V[i]; } }
      for (const { from, to, a, b, weight } of this.gaps) { const A = from.ahead, B = to.ahead, x = from.I, y = to.I; for (let k = 0; k < a.length; k++) { const f = weight[k] * (B[b[k]] - A[a[k]]); x[a[k]] += f; y[b[k]] -= f; } }
    }
    wire(name, row, from, to, channel, lots) {
      const n = from.n, m = to.n, same = from === to, steps = Math.max(1, Math.round(row.delay / this.h)), q = { name, row, from, to, channel, steps, scale: 1, count: 0 };
      if (row.pattern === "all" && !row.near && !row.spread && !row.delay_spread && !row.learn && !(row.only_from || {})[from.key] && !(row.only_to || {})[to.key]) { q.uniform = true; q.same = same; q.count = n * m - (same ? n : 0); }
      else {
        const { lists, factors } = pairsOf(row, from, to, lots);
        q.first = new Int32Array(n + 1); lists.forEach((l, i) => q.first[i + 1] = q.first[i] + l.length); q.count = q.first[n];
        q.to_ = new Int32Array(q.count); q.weight = new Float64Array(q.count).fill(row.weight);
        if (row.pattern === "list") q.each = new Float64Array(q.count);
        lists.forEach((l, i) => l.forEach((j, k) => { const s = q.first[i] + k; q.to_[s] = j; if (factors) q.weight[s] *= factors[i][k]; if (q.each) q.each[s] = factors[i][k]; if (row.spread) { const w = q.weight[s] + row.spread * lots.normal(); q.weight[s] = row.weight >= 0 ? Math.max(0, w) : Math.min(0, w); } }));
        if (row.delay_spread) q.late = Int32Array.from({ length: q.count }, () => Math.max(1, Math.round((row.delay + row.delay_spread * lots.normal()) / this.h)));
      }
      if (row.learn) {
        for (let s = 0; s < q.count; s++) q.weight[s] = NL.clamp01(q.weight[s], 0, row.learn.max);
        const into = Array.from({ length: m }, () => []); q.source = new Int32Array(q.count);
        for (let i = 0; i < n; i++) for (let s = q.first[i]; s < q.first[i + 1]; s++) { q.source[s] = i; into[q.to_[s]].push(s); }
        q.into = into; q.waiting = Array.from({ length: steps }, () => []); q.pre = new Float64Array(n); q.post = new Float64Array(m); q.preAt = new Float64Array(n).fill(-1e9); q.postAt = new Float64Array(m).fill(-1e9);
        this.learners.push(q); to.entering.push(q);
      }
      if (row.fatigue) { q.x = new Float64Array(n).fill(1); q.u = new Float64Array(n); q.last = new Float64Array(n).fill(-Infinity); }
      if (row.saturates) { q.open = new Float64Array(n); q.openAt = new Float64Array(n).fill(-Infinity); }
      channel.depth = Math.max(channel.depth, (q.late ? q.late.reduce((a, b) => Math.max(a, b), 1) : steps) + 1);
      this.paths.push(q); from.leaving.push(q);
    }
    get time() { return this.k * this.h; }

    // A spike sets out along every path of its neuron.
    send(q, i) {
      if (q.waiting) { q.waiting[this.k % q.steps].push(i); return; }  // it acts, and teaches, when it arrives
      const c = q.channel, now = this.time; let s = q.scale;
      if (q.x) {
        const { use, recover, facilitate } = q.row.fatigue, gap = now - q.last[i], full = recover ? 1 - (1 - q.x[i]) * Math.exp(-gap / recover) : 1;
        let ready = facilitate ? q.u[i] * Math.exp(-gap / facilitate) : 0; ready += use * (1 - ready);
        s *= ready * full; q.x[i] = full - ready * full; q.u[i] = ready; q.last[i] = now;
      }
      if (q.open) { const still = q.open[i] * Math.exp(-(now - q.openAt[i]) / q.row.decay), gain = q.row.saturates * (1 - still); q.open[i] = still + gain; q.openAt[i] = now; s *= gain; }
      if (q.uniform) { const slot = (this.k + q.steps) % c.depth, ring = c.ring[slot], w = q.row.weight * s; for (let j = 0; j < ring.length; j++) ring[j] += w; if (q.same) ring[i] -= w; c.used[slot] = 1; return; }
      const a = q.first[i], b = q.first[i + 1];
      if (q.late) { for (let j = a; j < b; j++) { const slot = (this.k + q.late[j]) % c.depth; c.ring[slot][q.to_[j]] += q.weight[j] * s; c.used[slot] = 1; } return; }
      const slot = (this.k + q.steps) % c.depth, ring = c.ring[slot]; c.used[slot] = 1;
      for (let j = a; j < b; j++) ring[q.to_[j]] += q.weight[j] * s;
    }
    // Spikes that reach learning synapses now: they act, and the weights change.
    arrive(q) {
      const here = q.waiting[this.k % q.steps]; if (!here.length) return;
      const rule = q.row.learn, k = this.k, h = this.h, fair = rule.rule === "balance", down = fair ? rule.tau : rule.tau_down, up = fair ? rule.tau : rule.tau_up, goal = fair ? 2 * rule.target * rule.tau / 1000 : 0, slot = k % q.channel.depth, ring = q.channel.ring[slot], w = q.weight;
      q.channel.used[slot] = 1;
      for (const i of here) {
        for (let s = q.first[i]; s < q.first[i + 1]; s++) {
          const j = q.to_[s], post = q.post[j] * Math.exp(-(k - q.postAt[j]) * h / down);
          ring[j] += w[s];
          w[s] = NL.clamp01(w[s] + (fair ? rule.speed * (post - goal) : -rule.down * post * (rule.soft ? w[s] : rule.max)), 0, rule.max);
        }
        q.pre[i] = q.pre[i] * Math.exp(-(k - q.preAt[i]) * h / up) + 1; q.preAt[i] = k;
      }
      here.length = 0;
    }
    // A listener fired: synapses that spoke just before get stronger.
    strengthen(q, j) {
      const rule = q.row.learn, k = this.k, h = this.h, fair = rule.rule === "balance", up = fair ? rule.tau : rule.tau_up, down = fair ? rule.tau : rule.tau_down, w = q.weight;
      for (const s of q.into[j]) { const i = q.source[s], pre = q.pre[i] * Math.exp(-(k - q.preAt[i]) * h / up); w[s] = NL.clamp01(w[s] + (fair ? rule.speed * pre : rule.up * pre * (rule.soft ? rule.max - w[s] : rule.max)), 0, rule.max); }
      q.post[j] = q.post[j] * Math.exp(-(k - q.postAt[j]) * h / down) + 1; q.postAt[j] = k;
    }
    // One step for everything. SPIKE(time, number of the neuron) is called for each spike.
    step(spike) {
      const { h, k, lots } = this, t = k * h;
      for (const { row, channel: c, n, only } of this.drips) {
        if (t < row.start || (row.stop != null && t >= row.stop) || !row.rate) continue;
        const mean = row.rate * h / 1000 * along(row, t), slot = k % c.depth, ring = c.ring[slot]; c.used[slot] = 1;
        if (only) { for (const j of only) ring[j] += row.weight * lots.poisson(mean); continue; }
        // For rare events, jump from one neuron that gets one to the next.
        if (mean < .05) { const skip = -1 / mean; for (let j = Math.floor(Math.log(1 - lots()) * skip); j < n; j += 1 + Math.floor(Math.log(1 - lots()) * skip)) ring[j] += row.weight; }
        else for (let j = 0; j < n; j++) ring[j] += row.weight * lots.poisson(mean);
      }
      for (const q of this.learners) this.arrive(q);
      for (const G of this.groups) {
        const { n, M, S, P, I } = G, V = S[M.iv]; let heard = 0;
        I.set(P[M.iI]);
        for (const c of G.channels) {
          const slot = k % c.depth;
          if (c.used[slot]) {
            const ring = c.ring[slot]; c.used[slot] = 0;
            if (c.row.kind === "kick") { for (let i = 0; i < n; i++) if (!(G.hold[i] > 0)) V[i] += ring[i]; ring.fill(0); continue; }
            const { slow, fast } = c; for (let i = 0; i < n; i++) slow[i] += ring[i]; if (fast) for (let i = 0; i < n; i++) fast[i] += ring[i];
            ring.fill(0); c.quiet = false;
          }
          // What arrives while such a neuron rests is lost, and so is what was still fading.
          if (G.deaf && c.row.kind !== "kick") { const { slow, fast } = c, { hold } = G; for (let i = 0; i < n; i++) if (hold[i] > 0) { slow[i] = 0; if (fast) fast[i] = 0; } }
          if (c.row.kind === "kick" || c.quiet) continue;
          const { slow, fast, fade, mean, fade2, mean2, peak } = c, { kind, reversal, magnesium } = c.row; let sum = 0;
          for (let i = 0; i < n; i++) {
            let push = fast ? (slow[i] * mean - fast[i] * mean2) * peak : slow[i] * mean;
            if (kind === "conductance") { if (magnesium) push /= 1 + magnesium / 3.57 * Math.exp(Math.min(50, Math.max(-50, -.062 * V[i]))); push *= reversal - V[i]; }
            I[i] += push; sum += Math.abs(push); slow[i] *= fade; if (fast) fast[i] *= fade2;
          }
          heard += sum / n;
        }
        G.heard = heard;
        if (G.noise) { const list = NL.normals, a = Math.floor(lots() * list.length), w = G.noise / Math.sqrt(h); for (let i = 0; i < n; i++) I[i] += w * list[(a + i * 7) & 131071]; }
      }
      if (this.gaps.length) this.flow();
      for (const { row, group, a, b, only } of this.pushes) { const now = envelope(row, t) * row.current; if (now && only) for (const i of only) group.I[i] += now; else if (now) for (let i = a; i < b; i++) group.I[i] += now; }
      for (const G of this.groups) if (G.extra) for (let i = 0; i < G.n; i++) G.I[i] += G.extra;
      for (const G of this.groups) {
        const { n, M, S, P, I, armed, hold, out } = G, count = M.kernel(n, S, P, I, h, armed, hold, out);
        for (let c = 0; c < count; c++) {
          const i = out[c]; let when = 1;
          if (G.resets) {
            const p = P.map(a => a[i]), mem = { hold: 0, armed: true, fired: 0 }; p[M.iI] = I[i];
            const y = NL.advance(M, S.map(a => a[i]), p, h, mem); y.forEach((v, q) => S[q][i] = isFinite(v) ? v : M.start[q]); hold[i] = mem.hold; when = mem.fired; if (G.was) G.was[i] = S[M.iv][i];
          }
          G.count++; if (spike) spike(t + when * h, G.from + i, G);
          for (const q of G.entering) this.strengthen(q, i);
          for (const q of G.leaving) this.send(q, i);
        }
      }
      for (const s of this.senders) {
        if (s.list) { while (s.at < s.list.length && s.list[s.at][0] < t + h) { const [when, i] = s.list[s.at++]; s.count++; if (spike) spike(when, s.from + i, s); for (const q of s.leaving) this.send(q, i); } continue; }
        const { row } = s; if (t < row.start || (row.stop != null && t >= row.stop)) continue;
        const rate = row.rate * along(row, t) * (row.wave ? 1 + row.wave.depth * Math.sin(2 * Math.PI * row.wave.frequency * t / 1000) : 1), chance = 1 - Math.exp(-rate * h / 1000);
        if (!(chance > 0)) continue;
        const skip = Math.log(1 - Math.min(chance, .999999));
        for (let i = Math.floor(Math.log(1 - lots()) / skip); i < s.n; i += 1 + Math.floor(Math.log(1 - lots()) / skip)) { s.count++; if (spike) spike(t + lots() * h, s.from + i, s); for (const q of s.leaving) this.send(q, i); }
      }
      this.k++;
    }
    // Changes a number while the network runs, by the name it has in a command: E.I, EI.weight, E.noise. True when it could; else it has to be built again.
    set(name, value) {
      const [head, ...rest] = name.split("."), G = this.groups.find(g => g.key === head), what = rest.join(".");
      if (G) {
        const row = this.spec.groups[head];
        if (what === "noise") { row.noise = G.noise = value; return true; }
        const k = G.M.params.findIndex(p => p.name === what);
        if (k < 0) { if (what === "count") row.count = value; return false; }
        const was = row.params[what] ?? G.M.params[k].value; row.params[what] = value;
        for (let i = 0; i < G.n; i++) G.P[k][i] += value - was;
        return true;
      }
      for (const part of ["synapses", "background", "inputs", "stimuli"]) {
        const row = (this.spec[part] || {})[head]; if (!row) continue;
        let at = row; for (const r of rest.slice(0, -1)) at = at[r];
        const last = rest[rest.length - 1], was = at[last]; at[last] = value;
        if (part === "synapses" && last === "weight") { for (const g of this.gaps) if (g.name === head) for (let i = 0; i < g.count; i++) g.weight[i] = value * g.each[i]; for (const q of this.paths) if (q.name === head && !q.uniform) { if (q.each) for (let i = 0; i < q.weight.length; i++) q.weight[i] = value * q.each[i]; else if (was) for (let i = 0; i < q.weight.length; i++) q.weight[i] *= value / was; else q.weight.fill(value); } return true; }
        if (part === "synapses" && last === "delay") { for (const q of this.paths) if (q.name === head) { if (q.late || Math.round(value / this.h) + 1 > q.channel.depth) return false; q.steps = Math.max(1, Math.round(value / this.h)); } return true; }
        if (part === "synapses" && last === "decay") { const own = this.paths.filter(q => q.name === head), pipes = new Set(own.map(q => q.channel)); if (!own.length || this.paths.some(q => q.name !== head && pipes.has(q.channel))) return false; for (const c of pipes) { c.row = { ...c.row, decay: value }; c.speed(this.h); } return true; }
        return !(last === "count" || last === "chance" || last === "each");
      }
      throw new Error(`This network has no ${name}`);
    }
  };
  NL.clamp01 = (v, a, b) => Math.min(b, Math.max(a, v));
  // Where a neuron starts: the start of its preset when nothing was changed, otherwise where its gates come to rest.
  NL.begin = (M, g, p) => {
    const from = M.presets.find(q => q.name === g.preset), start = (from || M).start, same = M.params.every((q, k) => q.name === "I" || p[k] === ((from ? from.params[q.name] : undefined) ?? q.value));
    if (same || M.states.length < 2) return start;
    const one = Object.assign(Object.create(NL.Neuron.prototype), { M, P: p, begin: start }), leak = M.params.findIndex(q => q.name === "E_L");
    return one.settle(leak >= 0 && start[M.iv] === ((from ? from.params.E_L : undefined) ?? M.params[leak].value) ? p[leak] : start[M.iv], {}, p);
  };
  const along = (row, t) => {
    const p = row.profile; if (!p) return 1;
    const u = t / row.every, i = Math.floor(u); return i >= p.length - 1 ? p[p.length - 1] : p[i] + (p[i + 1] - p[i]) * (u - i);
  };
  const envelope = (row, t) => {
    const { start, stop, shape, frequency, width } = row; if (t < start || (stop != null && t >= stop)) return 0;
    const s = t - start;
    if (shape === "pulses") return s % (1000 / frequency) < width ? 1 : 0;
    if (shape === "sine") return .5 * (1 - Math.cos(2 * Math.PI * frequency * s / 1000));
    if (shape === "ramp") return stop == null ? Math.min(1, s / 1000) : s / (stop - start);
    return 1;
  };
  NL.envelope = envelope;

  // The strongest rhythm in a row of numbers that are STEP ms apart, and how much it stands out (0 to 1).
  NL.rhythm = (x, step, low = 2, high = 120) => {
    const n = x.length; if (n < 40) return null;
    let mean = 0; for (const v of x) mean += v; mean /= n;
    let all = 0, best = 0, top = 0; const y = new Float64Array(n);
    for (let i = 0; i < n; i++) { y[i] = (x[i] - mean) * (.5 - .5 * Math.cos(2 * Math.PI * i / n)); all += y[i] * y[i]; }
    if (!all) return null;
    const df = Math.max(.25, 300 / (n * step)), P = [];
    for (let f = low; f <= Math.min(high, 450 / step); f += df) { const w = 2 * Math.PI * f * step / 1000, c = 2 * Math.cos(w); let p = 0, q = 0; for (let i = 0; i < n; i++) { const s = y[i] + c * p - q; q = p; p = s; } const e = p * p + q * q - c * p * q; P.push(e); if (e > top) { top = e; best = f; } }
    return { hz: best, share: Math.min(1, 2 * top / (n * all) * 2.7), step: df, low, power: P };
  };
})(globalThis.NL || (globalThis.NL = {}));
