// The two smallest scales: a patch of membrane with its channels, and a synapse. What opens, how many, and when, is the
// simulation's; how a channel or a vesicle looks is drawn from what is known about their shape.
"use strict";
(NL => {
  const V = NL.V3;
  const ION = NL.ION = { Na: { hue: [1., .62, .12], name: "sodium" }, K: { hue: [.42, .40, 1.], name: "potassium" }, Ca: { hue: [1., .22, .36], name: "calcium" }, Cl: { hue: [.35, .85, .45], name: "chloride" }, leak: { hue: [.62, .66, .72], name: "leak" }, other: { hue: [.08, .95, .80], name: "other ions" } };
  const weave = (a, b) => a;
  const LIPID = (() => { // a head and two tails, pointing down
    const [hd, hi] = NL.ballOf(7, 10), data = [], index = []; for (let i = 0; i < hd.length; i += 6) data.push(hd[i] * .42, hd[i + 1] * .42, hd[i + 2] * .42 - .1, hd[i + 3], hd[i + 4], hd[i + 5], 0); index.push(...hi);
    for (const sx of [-1, 1]) { const base = data.length / 7, n = 7; for (let k = 0; k <= n; k++) { const z = -.4 - k * .27, x = sx * (.17 + .05 * Math.sin(k * 1.7 + sx)), y = .05 * Math.cos(k * 1.3 + sx); for (let s = 0; s < 5; s++) { const a = s * 1.2566; data.push(x + Math.cos(a) * .085, y + Math.sin(a) * .085, z, Math.cos(a), Math.sin(a), 0, 1); if (k) { const q = base + k * 5 + s, p = base + k * 5 + (s + 1) % 5; index.push(q - 5, p - 5, q, p - 5, p, q); } } } }
    return [new Float32Array(data), new Uint32Array(index)];
  })();
  // One of the four or five parts of a channel: a bent rod that leans outwards when the channel opens.
  const PART = NL.lathe([[0, -3.1], [.5, -3], [.72, -2.4], [.62, -1.4], [.66, -.2], [.60, 1.], [.78, 2.1], [.86, 2.8], [.58, 3.35], [0, 3.5]], 14);
  const BALL = NL.ballOf(9, 14);
  const WAVE = `uniform float t;float lift(vec2 p){return sin(p.x*.19+t*.21)*.55+sin(p.y*.23-t*.17+1.7)*.5+sin((p.x+p.y)*.11+t*.13)*.6;}`;

  // -- a patch of membrane ---------------------------------------------------------------------------------
  // KINDS is a list of {name, ion, count, parts}; tell it with SET how many of each are open and how much current runs.
  NL.Membrane3D = class extends NL.Lens {
    constructor(canvas, kinds, { size = 34, seed = 3 } = {}) {
      super(canvas); this.kinds = kinds; this.size = size; const lots = this.lots = NL.lots(seed);
      this.fat = this.program(`layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in float tail;layout(location=3)in vec4 s;uniform mat4 vp;${WAVE}out vec3 N,W,O;out float T;out float K;void main(){float side=s.z,a=s.w+sin(t*.7+s.w*3.)*.25;vec3 q=p;q.xy+=vec2(sin(t*1.9+s.w*5.+p.z),cos(t*1.6+s.w*4.+p.z))*.07*tail*(-p.z);q=vec3(q.x*cos(a)-q.y*sin(a),q.x*sin(a)+q.y*cos(a),q.z);vec3 m=vec3(n.x*cos(a)-n.y*sin(a),n.x*sin(a)+n.y*cos(a),n.z);if(side<0.){q.z=-q.z;q.x=-q.x;m.z=-m.z;m.x=-m.x;}vec2 c=s.xy+vec2(sin(t*.5+s.w*9.),cos(t*.43+s.w*7.))*.13;W=vec3(c+q.xy,lift(c)+side*2.45+q.z);N=m;O=q+s.w;T=tail;K=s.w;gl_Position=vp*vec4(W,1.);}`,
      `in vec3 N,W,O;in float T,K;uniform float charge;out vec4 o;${NL.LIGHT}${NL.NOISE}void main(){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;n=normalize(n-g3(O*4.)*.25);vec3 head=mix(vec3(.88,.60,.46),vec3(.95,.72,.56),fract(K*7.3)),tail=vec3(.80,.72,.52);vec3 c=lit(lin(mix(head,tail,T)),n,v,mix(1.2,.4,T),1.);c+=lin(vec3(.10,.95,.80))*max(charge,0.)*(1.-T)*(.05+.5*pow(1.-max(dot(n,v),0.),2.));o=vec4(c,1.);}`);
      this.gate = this.program(`layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in vec4 s;layout(location=3)in vec4 k;uniform mat4 vp;${WAVE}out vec3 N,W,O;out float Q,H;void main(){float open=s.z,a=s.w,lean=open*.20;vec3 q=p;q.z*=1.18;float bulge=mix(.92,1.34,open);float c=cos(lean),d=sin(lean);q=vec3(q.x*c+q.z*d*(q.z<0.?-1.:.6),q.y,q.z);q.x+=bulge;vec3 m=n;float tw=a+q.z*.10+open*.35;q.xy=mat2(cos(tw),sin(tw),-sin(tw),cos(tw))*q.xy;m.xy=mat2(cos(tw),sin(tw),-sin(tw),cos(tw))*m.xy;W=vec3(s.xy+q.xy*k.z,lift(s.xy)+q.z);N=m;O=p+a*3.;Q=open;H=k.x;gl_Position=vp*vec4(W,1.);}`,
      `in vec3 N,W,O;in float Q,H;uniform vec3 hues[6];out vec4 o;${NL.LIGHT}${NL.NOISE}void main(){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;n=normalize(n-g3(O*1.7)*.8-g3(O*4.)*.25);vec3 h=hues[int(H+.5)];vec3 base=lin(mix(vec3(.60,.60,.64),h,.42)*(.75+.4*n3(O*1.2)));vec3 c=lit(base,n,v,1.,1.);c+=lin(h)*Q*(.12+1.1*pow(1.-max(dot(n,v),0.),1.7));o=vec4(c,1.);}`);
      this.ion = this.program(`layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in vec4 s;layout(location=3)in vec4 k;uniform mat4 vp;out vec3 N,W;out float H,L;void main(){W=s.xyz+p*s.w;N=n;H=k.x;L=k.y;gl_Position=vp*vec4(W,1.);if(s.w<=0.)gl_Position=vec4(2.,2.,2.,1.);}`,
      `in vec3 N,W;in float H,L;uniform vec3 hues[6];out vec4 o;${NL.LIGHT}void main(){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;vec3 h=lin(hues[int(H+.5)]);vec3 c=lit(h*.8,n,v,1.5,1.)+h*(.10+L*1.6)*(.35+.9*pow(1.-max(dot(n,v),0.),1.4));o=vec4(c,1.);}`);
      this.order = Object.keys(ION); this.hues = Object.values(ION).flatMap(i => i.hue);
      // Channels stand apart from each other; the lipids fill the rest.
      this.gates = []; const want = kinds.flatMap((k, i) => Array.from({ length: k.count }, () => i)); for (let i = want.length - 1; i > 0; i--) { const j = Math.floor(lots() * (i + 1)); [want[i], want[j]] = [want[j], want[i]]; }
      let gap = Math.min(7.5, size * .92 / Math.sqrt(Math.max(1, want.length))); const spots = []; for (let tries = 0; spots.length < want.length && tries < 9000; tries++) { const r = size * .5 * .9 * Math.sqrt(lots()), a = lots() * 6.283, p = [Math.cos(a) * r, Math.sin(a) * r]; if (spots.every(q => Math.hypot(p[0] - q[0], p[1] - q[1]) > gap)) spots.push(p); if (tries % 900 === 899) gap *= .9; }
      spots.forEach((p, i) => this.gates.push({ kind: want[i], at: p, open: 0, aim: 0, turn: lots() * 6.28 }));
      const fat = [], s = .95; for (let i = -size / 2 / s; i <= size / 2 / s; i++) for (let j = -size / 2 / s; j <= size / 2 / s; j++) { const x = (i + (Math.round(j) & 1) * .5) * s + (lots() - .5) * .3, y = j * s * .87 + (lots() - .5) * .3; if (Math.hypot(x, y) > size / 2) continue; const free = this.gates.every(g => Math.hypot(g.at[0] - x, g.at[1] - y) > 2.05); if (!free) continue; fat.push(x, y, 1, lots() * 6.28); fat.push(x + (lots() - .5) * .3, y + (lots() - .5) * .3, -1, lots() * 6.28); }
      this.fats = this.mesh(LIPID[0], [3, 3, 1], LIPID[1], { data: new Float32Array(fat), parts: [4] });
      const parts = this.gates.reduce((n, g) => n + (kinds[g.kind].parts || 4), 0); this.rods = new Float32Array(parts * 8); this.rod = this.mesh(PART[0], [3, 3], PART[1], { data: this.rods, parts: [4, 4] });
      this.free = 260; this.moving = 220; this.ions = new Float32Array((this.free + this.moving) * 8); this.balls = this.mesh(BALL[0], [3, 3], BALL[1], { data: this.ions, parts: [4, 4] });
      // Ions that wander: sodium, calcium and chloride mostly outside, potassium mostly inside, as in life.
      this.cloud = Array.from({ length: this.free }, () => { const u = lots(), out = lots() < .5, ion = out ? (u < .55 ? "Na" : u < .92 ? "Cl" : u < .96 ? "Ca" : "K") : (u < .78 ? "K" : u < .9 ? "Na" : "Cl"), r = size * .55 * Math.sqrt(lots()), a = lots() * 6.283; return { ion, side: out ? 1 : -1, x: Math.cos(a) * r, y: Math.sin(a) * r, z: (out ? 1 : -1) * (5.2 + lots() * 13), p: lots() * 9 }; });
      this.runs = []; this.charge = 0; Object.assign(this.view, { yaw: .7, pitch: .30, dist: 54, blur: .75 }); Object.assign(this.now, this.view);
    }
    // OPEN[i] is the part of kind i that is open (0 to 1), FLOW[i] its current (negative is inwards), V the voltage in mV.
    set(open, flow, v) { this.flow = flow; this.charge = NL.clamp01((v + 65) / 90, 0, 1); this.kinds.forEach((k, i) => { const mine = this.gates.filter(g => g.kind === i), want = Math.round(NL.clamp01(open[i], 0, 1) * mine.length); let n = mine.reduce((s, g) => s + g.aim, 0); while (n < want) { const c = mine.filter(g => !g.aim); c[Math.floor(this.lots() * c.length)].aim = 1; n++; } while (n > want) { const c = mine.filter(g => g.aim); c[Math.floor(this.lots() * c.length)].aim = 0; n--; } }); }
    draw(dt, pace = 1) {
      const gl = this.gl, M = this.begin(dt); if (!M) return; const t = this.clock, calm = NL.calm && NL.calm.matches, L = this.lots, lift = (x, y) => Math.sin(x * .19 + t * .21) * .55 + Math.sin(y * .23 - t * .17 + 1.7) * .5 + Math.sin((x + y) * .11 + t * .13) * .6; let at = 0;
      const strongest = Math.max(1e-9, ...(this.flow || [0]).map(Math.abs));
      for (const g of this.gates) {
        const k = this.kinds[g.kind], n = k.parts || 4; g.open += (g.aim - g.open) * (calm ? 1 : 1 - Math.exp(-dt * 16));
        for (let i = 0; i < n; i++) { this.rods.set([g.at[0], g.at[1], g.open, g.turn + i * 2 * Math.PI / n, this.order.indexOf(k.ion), 0, n === 5 ? 1.05 : .98, 0], at); at += 8; }
        const flow = this.flow ? this.flow[g.kind] : 0; if (g.open > .6 && this.runs.length < this.moving && L() < dt * pace * (1.5 + 15 * Math.sqrt(Math.abs(flow) / strongest)) && Math.abs(flow) > strongest * 2e-3) { const inward = (k.ion === "Cl" ? flow > 0 : flow < 0); this.runs.push({ g, ion: k.ion, d: inward ? -1 : 1, u: 0, v: .8 + L() * .5, a: L() * 6.28, r: 2 + L() * 5 }); }
      }
      gl.bindBuffer(gl.ARRAY_BUFFER, this.rod.each); gl.bufferSubData(gl.ARRAY_BUFFER, 0, this.rods);
      at = 0; for (const c of this.cloud) { const j = calm ? 0 : 1; this.ions.set([c.x + Math.sin(t * .8 + c.p * 5) * 1.6 * j, c.y + Math.cos(t * .7 + c.p * 7) * 1.6 * j, c.z + Math.sin(t * .6 + c.p * 3) * 1.1 * j, .30, this.order.indexOf(c.ion), 0, 0, 0], at); at += 8; }
      this.runs = this.runs.filter(r => r.u < 1); for (const r of this.runs) { r.u += dt * r.v * .85; const s = (r.u * 2 - 1) * r.d * 11, near = Math.exp(-((s / 4.4) ** 4)), spread = (1 - near) * r.r; this.ions.set([r.g.at[0] + Math.cos(r.a) * spread, r.g.at[1] + Math.sin(r.a) * spread, lift(...r.g.at) + s, .36 * Math.min(1, r.u * 9, (1 - r.u) * 9), this.order.indexOf(r.ion), .35 + near * .65, 0, 0], at); at += 8; } this.ions.fill(0, at);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.balls.each); gl.bufferSubData(gl.ARRAY_BUFFER, 0, this.ions);
      const go = (p, m) => { gl.useProgram(p.p); const u = p.u; gl.uniformMatrix4fv(u.vp, false, M.vp); if (u.eye) gl.uniform3fv(u.eye, M.eye); if (u.t) gl.uniform1f(u.t, calm ? 0 : t); if (u.hues) gl.uniform3fv(u.hues, this.hues); if (u.charge) gl.uniform1f(u.charge, this.charge); this.paint(m); };
      go(this.fat, this.fats); go(this.gate, this.rod); go(this.ion, this.balls); this.end({ reach: 2.2, bloom: .09, depth: M.d * 3 });
    }
    pick(x, y) { let best = null, top = 34; for (const g of this.gates) { const q = this.project([g.at[0], g.at[1], 2]), d = Math.hypot(q[0] - x, q[1] - y); if (d < top) { top = d; best = g; } } return best; }
  };

  // -- a synapse -------------------------------------------------------------------------------------------
  // SPIKE() is an arriving spike, PULL the part of the receptors that is open now (0 to 1), HOLDS says whether it calms.
  // A profile with few points, made round.
  const round = P => P.flatMap((b, i) => { if (i === P.length - 1) return [b]; const a = P[Math.max(0, i - 1)], c = P[i + 1], d = P[Math.min(P.length - 1, i + 2)]; return [0, .25, .5, .75].map(t => [0, 1].map(q => { const v = .5 * (2 * b[q] + (c[q] - a[q]) * t + (2 * a[q] - 5 * b[q] + 4 * c[q] - d[q]) * t * t + (3 * b[q] - a[q] - 3 * c[q] + d[q]) * t ** 3); return q ? v : Math.max(0, v); })); });
  const BOUTON = NL.lathe(round([[0, 0], [2.6, .05], [5.6, .5], [7.6, 2.2], [8.4, 5.2], [8, 8.6], [6.3, 11.6], [4, 13.6], [2.3, 15.6], [1.7, 19], [1.6, 26], [1.6, 60]]), 56), HEAD = NL.lathe(round([[0, 0], [2.6, -.05], [5.8, -.6], [7.4, -2.4], [7.6, -5], [6.2, -7.6], [3.6, -9.4], [2.1, -11.2], [1.8, -14], [2.2, -18], [5.5, -22], [16, -24], [40, -25]].reverse()), 56);
  NL.Synapse3D = class extends NL.Lens {
    constructor(canvas, { holds = false, seed = 5 } = {}) {
      super(canvas); this.holds = holds; const L = this.lots = NL.lots(seed); this.pull = 0; this.flash = 0; this.post = 0;
      this.skin = this.program(`layout(location=0)in vec3 p;layout(location=1)in vec3 n;uniform mat4 vp;uniform float z0;${NL.NOISE}out vec3 N,W,O;void main(){vec3 q=p;float k=smoothstep(0.,3.,abs(p.z));q+=n*(n3(p*.35)*1.1-.5)*k;W=q+vec3(0.,0.,z0);N=n;O=p;gl_Position=vp*vec4(W,1.);}`,
      `in vec3 N,W,O;uniform vec3 tint,hue;uniform float glow,glass,cutaway;out vec4 o;${NL.LIGHT}${NL.NOISE}void main(){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;vec3 g=g3(O*1.1)*.6+g3(O*3.)*.3;n=normalize(n-(g-dot(g,n)*n)*.55);float e=pow(1.-max(dot(n,v),0.),1.7),s=n3(O*.7)*.6+n3(O*2.3)*.4;vec3 base=lin(tint*(.7+.45*s));vec3 c=lit(base,n,v,1.,1.)+lin(hue)*glow*(.10+1.2*e);if(glass>.5){float a=.10+.75*e;o=vec4(c*a,a);}else o=vec4(c,1.);}`);
      this.bead = this.program(`layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in vec4 s;layout(location=3)in vec4 k;uniform mat4 vp;out vec3 N,W,O;out vec4 K;void main(){vec3 q=p*s.w;q.z*=k.w;W=s.xyz+q;N=normalize(vec3(n.xy,n.z/k.w));O=p*3.+k.z;K=k;gl_Position=vp*vec4(W,1.);if(s.w<=0.)gl_Position=vec4(2.,2.,2.,1.);}`,
      `in vec3 N,W,O;in vec4 K;uniform vec3 hues[3];out vec4 o;${NL.LIGHT}${NL.NOISE}void main(){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;n=normalize(n-g3(O)*.7);vec3 h=hues[int(K.x+.5)];vec3 c=lit(lin(mix(h,vec3(.75),K.x<.5?.35:.0)*(.7+.4*n3(O))),n,v,1.,1.)+lin(h)*K.y*(.15+1.2*pow(1.-max(dot(n,v),0.),1.5));o=vec4(c,1.);}`);
      this.bouton = this.mesh(BOUTON[0], [3, 3], BOUTON[1]); this.head = this.mesh(HEAD[0], [3, 3], HEAD[1]);
      this.store = Array.from({ length: 74 }, (_, i) => { const r = 6.3 * Math.cbrt(L()), a = L() * 6.283, b = Math.acos(2 * L() - 1); return { x: Math.sin(b) * Math.cos(a) * r, y: Math.sin(b) * Math.sin(a) * r, z: 7.2 + Math.cos(b) * r * .85, p: L() * 9, r: .62 + L() * .10 }; });
      this.docked = Array.from({ length: 9 }, (_, i) => { const a = i * 2.4, r = 1.25 * Math.sqrt(i + .4); return { x: Math.cos(a) * r, y: Math.sin(a) * r, z: 1.05, full: 1, p: L() * 9 }; });
      this.receptors = Array.from({ length: 30 }, (_, i) => { const a = i * 2.39996, r = .92 * Math.sqrt(i + .5); return { x: Math.cos(a) * r, y: Math.sin(a) * r, open: 0, aim: 0 }; });
      this.drops = []; this.most = 1100; this.data = new Float32Array((74 + 9 + 30 * 4 + this.most) * 8); this.beads = this.mesh(BALL[0], [3, 3], BALL[1], { data: this.data, parts: [4, 4] });
      Object.assign(this.view, { yaw: .55, pitch: .06, dist: 44, z: 1.2, blur: .6 }); Object.assign(this.now, this.view); this.gap = 2.1;
    }
    spike(amount = 1) { this.flash = 1; const ready = this.docked.filter(d => d.full > .95); const n = Math.max(1, Math.min(ready.length, Math.round(1 + this.lots() * 1.6 * amount))); for (let i = 0; i < n && ready.length; i++) { const d = ready.splice(Math.floor(this.lots() * ready.length), 1)[0]; d.full = 0; for (let k = 0; k < 85 && this.drops.length < this.most; k++) this.drops.push({ x: d.x + (this.lots() - .5) * .4, y: d.y + (this.lots() - .5) * .4, z: .1, t: 0, life: .7 + this.lots() * 1.7 }); } }
    draw(dt) {
      const gl = this.gl, M = this.begin(dt); if (!M) return; const t = this.clock, L = this.lots, calm = NL.calm && NL.calm.matches, D = this.data; let at = 0; const put = (...v) => { D.set(v, at); at += 8; }; const G = this.gap;
      this.flash *= Math.exp(-dt * 5); this.post += (this.pull - this.post) * (1 - Math.exp(-dt * 14)); const up = G / 2, down = -G / 2;
      for (const s of this.store) { const j = calm ? 0 : .22; put(s.x + Math.sin(t + s.p * 3) * j, s.y + Math.cos(t * .9 + s.p * 5) * j, up + s.z + Math.sin(t * .8 + s.p) * j, s.r, 0, this.flash * .12, s.p, 1); }
      for (const d of this.docked) { d.full = Math.min(1, d.full + dt * .55); const u = d.full; put(d.x, d.y, up + (u < .15 ? .1 : 1.05 + (1 - u) * 3.2), u < .15 ? .66 * (1 - u / .15) : .66 * Math.min(1, u * 1.4), 0, u < .15 ? 1.2 : this.flash * .25, d.p, u < .15 ? .35 : 1); }
      const want = Math.round(NL.clamp01(this.pull, 0, 1) * 30); let n = this.receptors.reduce((s, r) => s + r.aim, 0); while (n < want) { const c = this.receptors.filter(r => !r.aim); c[Math.floor(L() * c.length)].aim = 1; n++; } while (n > want) { const c = this.receptors.filter(r => r.aim); c[Math.floor(L() * c.length)].aim = 0; n--; }
      for (const r of this.receptors) { r.open += (r.aim - r.open) * (1 - Math.exp(-dt * 14)); for (let i = 0; i < 4; i++) { const a = i * 1.5708 + r.x * 2, w = .23 + r.open * .14; put(r.x + Math.cos(a) * w, r.y + Math.sin(a) * w, down + .32, .27, 2, r.open * 1.3, r.x + i, 2.3); } }
      this.drops = this.drops.filter(d => d.t < d.life); for (const d of this.drops) { d.t += dt; const s = Math.sqrt(dt) * 2.3; d.x += (L() - .5) * s; d.y += (L() - .5) * s; d.z += (L() - .5) * s * .8 - dt * 1.2; if (d.z > .3) d.z = .3; if (d.z < -G + .5) d.z = -G + .5; put(d.x, d.y, up + d.z, .095 * Math.min(1, (d.life - d.t) * 4), 1, .8, 0, 1); }
      const used = at / 8; gl.bindBuffer(gl.ARRAY_BUFFER, this.beads.each); gl.bufferSubData(gl.ARRAY_BUFFER, 0, D.subarray(0, at));
      const hue = this.holds ? [.42, .40, 1.] : [.08, .95, .80], set = u => { gl.uniformMatrix4fv(u.vp, false, M.vp); gl.uniform3fv(u.eye, M.eye); };
      gl.useProgram(this.bead.p); set(this.bead.u); gl.uniform3fv(this.bead.u.hues, [.86, .66, .52, 1., .62, .12, ...hue]); this.paint(this.beads, used);
      const k = this.skin; gl.useProgram(k.p); set(k.u); gl.uniform1f(k.u.glass, 0); gl.uniform3f(k.u.tint, .74, .60, .56); gl.uniform3fv(k.u.hue, hue); gl.uniform1f(k.u.glow, this.post * .8); gl.uniform1f(k.u.z0, down); this.paint(this.head);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); gl.uniform1f(k.u.glass, 1); gl.uniform3f(k.u.tint, .80, .66, .60); gl.uniform1f(k.u.glow, this.flash); gl.uniform3f(k.u.hue, .08, .95, .80); gl.uniform1f(k.u.z0, up); this.paint(this.bouton); gl.depthMask(true); gl.disable(gl.BLEND);
      this.end({ reach: 2.4, bloom: .10, depth: M.d * 2.4 });
    }
  };
})(globalThis.NL || (globalThis.NL = {}));
