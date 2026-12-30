// A whole wiring diagram in space: a ball for every cell body, the branches where they were measured, and connections as fibres.
// Places, branches, connections and activity are data. The light, the bend of the fibres and the skin of the worm are drawn.
"use strict";
(NL => {
  const V = NL.V3, WIDE = 512;
  // Colours for groups, in a fixed order. They are told apart by their names in the list beside the picture too, never by colour alone.
  NL.GROUPS = ["#4c9be8", "#e8793f", "#38b39a", "#d9a514", "#d870ab", "#6cb344", "#9a83ee", "#e05f62", "#3fb4d3", "#b79a6f", "#8f9bb0", "#6d7684"];
  const lin = hex => [1, 3, 5].map(k => (parseInt(hex.slice(k, k + 2), 16) / 255) ** 2.2);
  const FETCH = `uniform sampler2D info,act;uniform float many,time,spiky;
vec4 known(int i){return texelFetch(info,ivec2(i%${WIDE},i/${WIDE}),0);}
vec4 ages(float slot){return slot<0.?vec4(1e6):texelFetch(act,ivec2(int(slot)%${WIDE},int(slot)/${WIDE}),0);}
// How bright a neuron is now. With spikes: how long ago the last ones were. Without: how far its voltage is from rest.
float alive(vec4 a){return spiky>.5?min(exp(-a.x*7.)+.5*exp(-a.y*7.)+.25*exp(-a.z*7.),1.4):a.x;}`;
  const COLOURS = `uniform vec3 pal[14];uniform vec3 fire,calm,gap;`;

  NL.Wiring3D = class extends NL.Lens {
    constructor(canvas) {
      super(canvas); this.ground = [.0072, .0088, .0118]; this.view.blur = this.now.blur = 0; this.glass = 0; this.wantGlass = 0; this.palette = NL.GROUPS.flatMap(lin).concat([.16, .17, .19, .16, .17, .19]); this.hover = -1; this.beat = 0;
      this.D = {
        back: this.program("out vec2 q;void main(){q=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(q*2.-1.,.99999,1.);}", "in vec2 q;uniform vec3 ground;uniform float ratio;out vec4 o;void main(){vec2 e=(q-vec2(.5,.52))*vec2(ratio,1.);o=vec4(ground*(1.7*exp(-dot(e,e)*2.6)+.35),1.);}"),
        dots: this.program(`layout(location=0)in vec3 at;layout(location=1)in float big;uniform mat4 vp;uniform float px,least,pass_,glass;${FETCH}${COLOURS}
flat out vec3 base,glow;flat out vec4 say;flat out vec3 mid;flat out float rad;
void main(){int i=gl_VertexID;vec4 k=known(i);vec4 a=ages(k.y);float up=alive(a),mark=k.z,sign_=k.w;gl_Position=vp*vec4(at,1.);float w=gl_Position.w;
 bool lead=k.y>=0.||mark>0.;base=pal[int(k.x+.5)];glow=sign_<0.?calm:fire;float r=big;
 if(pass_<.5){r*=1.-.45*glass;say=vec4(0.,1.-glass,0.,0.);if(mark<0.)say.y*=.0;if(lead&&glass>.5)say.y=0.;}
 else if(pass_<1.5){r*=.62;say=vec4(0.,lead?0.:(mark<0.?.03:1.)*glass,0.,1.);}
 else{float on=k.y>=0.?clamp(abs(up),0.,1.4):0.;r*=1.05+.75*on+(mark>.5?.5:0.);say=vec4(up,lead?1.:0.,mark,0.);if(mark<0.)say.y=0.;}
 if(say.y<=0.){gl_Position=vec4(2.,2.,2.,1.);gl_PointSize=1.;return;}
 float size=2.*r*px/w,small=min(size/least,1.);gl_PointSize=clamp(max(size,least),1.,400.);say.y*=pass_>.5&&pass_<1.5?small*small:1.;if(pass_<.5)base*=mix(.35,1.,small);mid=at;rad=r;}`,
        `${NL.LIGHT}uniform vec3 rt,up_,fw;uniform float pass_,faint;flat in vec3 base,glow;flat in vec4 say;flat in vec3 mid;flat in float rad;out vec4 o;
void main(){vec2 c=gl_PointCoord*2.-1.;float r2=dot(c,c);if(r2>1.)discard;float z=sqrt(1.-r2);
 if(pass_>.5&&pass_<1.5){o=vec4(base*(.055+.10*z)*say.y*faint,0.);return;}
 vec3 n=normalize(rt*c.x-up_*c.y-fw*z),W=mid+n*rad,v=normalize(eye-W);vec3 b=pass_>1.5?mix(base,vec3(.62,.58,.55),.25):base;vec3 l=lit(b*1.15,n,v,.5,.35);
 if(pass_>1.5){float a=clamp(abs(say.x),0.,1.4);vec3 h=lin(say.x<0.&&pass_>1.5?vec3(.30,.36,1.):glow);l*=1.-.5*min(a,1.);l+=h*(a*.55+a*a*1.5)*(.35+.9*pow(1.-z,1.2))+mix(h,vec3(1.),.5)*pow(a,4.)*z*.7;if(say.z>.5&&say.z<1.5&&z<.42)l=vec3(1.3);else if(say.z>0.)l+=b*.35;}
 o=vec4(l,say.y);}`),
        // The branches: thin ribbons that always face the eye.
        thread: this.program(`layout(location=0)in vec2 k;layout(location=1)in vec3 a;layout(location=2)in vec3 b;layout(location=3)in float whose;uniform mat4 vp;uniform vec3 eye;uniform float px,least,glass;${FETCH}${COLOURS}out vec3 col;out float side;
void main(){vec4 q=known(int(whose+.5));float up=alive(ages(q.y)),mark=q.z;vec3 p=mix(a,b,k.x),d=normalize(b-a+1e-5);if(mark>.5&&mark<1.5)p+=normalize(eye-p)*7.;vec3 e=normalize(cross(d,normalize(eye-p)));float w=(vp*vec4(p,1.)).w,on=q.y>=0.?clamp(abs(up),0.,1.4):0.,r=.42+.5*on+(mark>.5&&mark<1.5?.6:0.),s=2.*r*px/w,thin=min(s/least,1.);r*=max(1.,least/max(s,1e-4));
 vec3 base=pal[int(q.x+.5)],h=pow(q.w<0.?calm:fire,vec3(2.2));if(up<0.)h=vec3(.07,.11,1.);bool lead=q.y>=0.||mark>0.;float quiet=mark<0.?0.:mark>1.5?.30:lead?1.:mix(1.,.14,glass);col=base*quiet*(.34+.66*thin)*(1.-.6*min(on,1.))+h*(on*.7+on*on*.9)+(mark>.5&&mark<1.5?base*.8+vec3(.45):vec3(0.));side=k.y;gl_Position=mark<0.?vec4(2.,2.,2.,1.):vp*vec4(p+e*k.y*r+d*(k.x*2.-1.)*r*.55,1.);}`,
        "in vec3 col;in float side;out vec4 o;void main(){float z=1.-side*side*.75;o=vec4(col*z,1.);}"),
        // Connections: a bent fibre from the sender to the listener. A light runs along it after every spike of the sender.
        line: this.program(`layout(location=0)in vec2 k;layout(location=1)in vec3 a;layout(location=2)in vec3 b;layout(location=3)in vec4 who;uniform mat4 vp;uniform vec3 eye;uniform float px,least,calmly,bend;${FETCH}${COLOURS}out vec3 col;out float side,thin;
vec3 bow(float t){vec3 m=(a+b)*.5,d=b-a;float l=length(d);vec3 out_=normalize(m+vec3(1e-3,2e-3,3e-3)),n=out_-dot(out_,d/l)*d/l;m+=normalize(n+1e-4)*l*bend;return mix(mix(a,m,t),mix(m,b,t),t);}
void main(){vec4 s=known(int(who.x+.5));vec4 g=ages(s.y);vec3 p=bow(k.x),d=normalize(bow(min(k.x+.03,1.))-bow(max(k.x-.03,0.))+1e-5),e=normalize(cross(d,normalize(eye-p)));float w=(vp*vec4(p,1.)).w,r=who.z,z=2.*r*px/w;thin=min(z/least,1.);r*=max(1.,least/max(z,1e-4));
 vec3 h=pow(who.w>.5?gap:s.w<0.?calm:s.w>0.?fire:vec3(.6),vec3(2.2));float light=0.;if(calmly<.5){if(spiky>.5){vec4 t=g*2.1;vec4 x=(vec4(k.x)-t)*vec4(9.);vec4 on=step(t,vec4(1.1))*step(vec4(0.),t);light=dot(exp(-x*x)*on,vec4(1.));}else light=min(abs(g.x),1.)*.3;}
 col=h*(who.y*(calmly>.5?.55:.16)*(.45+.55*k.x)+light*1.5);side=k.y;gl_Position=vp*vec4(p+e*k.y*r,1.);}`,
        "in vec3 col;in float side,thin;out vec4 o;void main(){o=vec4(col*(1.-side*side)*thin,0.);}"),
        skin: this.program(`layout(location=0)in vec3 at;layout(location=1)in vec3 n;uniform mat4 vp;out vec3 W,N;void main(){W=at;N=n;gl_Position=vp*vec4(at,1.);}`,
        "in vec3 W,N;uniform vec3 eye;uniform float strong;out vec4 o;void main(){vec3 v=normalize(eye-W);float f=1.-abs(dot(normalize(N),v));o=vec4(vec3(.30,.40,.52)*(pow(f,3.2)*.42+.012)*strong,0.);}"),
      };
    }

    // GIVEN is the picture as the server sends it: see picture() in wiring.py.
    load(given) {
      const gl = this.gl, A = given.arrays, n = this.n = given.neurons; [this.dots, this.threads, this.lines, this.skin].forEach(m => this.drop(m)); this.lines = null; this.threads = null; this.skin = null; if (this.info) { gl.deleteTexture(this.info); gl.deleteTexture(this.act); }
      this.place = A.place; this.sign = A.sign; this.thin = A.threads ? A : null; const data = new Float32Array(n * 4); let low = [1e9, 1e9, 1e9], high = [-1e9, -1e9, -1e9]; for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) { const v = A.place[i * 3 + k]; if (v < low[k]) low[k] = v; if (v > high[k]) high[k] = v; }
      if (given.worm && A.threads) for (let i = 0; i < A.threads.length; i++) { const v = A.threads[i]; if (v < low[i % 3]) low[i % 3] = v; if (v > high[i % 3]) high[i % 3] = v; } this.low = low; this.high = high; const size = V.sub(high, low); this.size = Math.max(...size, 1); const room = Math.cbrt(Math.max(size[0], this.size * .1) * Math.max(size[1], this.size * .1) * Math.max(size[2], this.size * .1) / n), ball = given.worm ? 2.6 : clampTo(room * .30, this.size * .0022, this.size * .03);
      for (let i = 0; i < n; i++) { data[i * 4] = A.place[i * 3]; data[i * 4 + 1] = A.place[i * 3 + 1]; data[i * 4 + 2] = A.place[i * 3 + 2]; data[i * 4 + 3] = ball * (.62 + .75 * (A.weight[i] / 255) ** 2); } this.big = i => data[i * 4 + 3]; this.ball = ball;
      this.dots = this.mesh(data, [3, 1]); const rows = this.rows = Math.ceil(n / WIDE); this.known = new Float32Array(WIDE * rows * 4); for (let i = 0; i < n; i++) { this.known[i * 4 + 1] = -1; this.known[i * 4 + 3] = A.sign[i] - 1; } this.info = this.sheet(rows); this.act = this.sheet(1); this.ages = new Float32Array(WIDE * 4).fill(1e6); this.slots = 0; this.tell();
      if (A.threads) { const m = A.whose.length, T = new Float32Array(m * 7); for (let i = 0; i < m; i++) { for (let k = 0; k < 6; k++) T[i * 7 + k] = A.threads[i * 6 + k]; T[i * 7 + 6] = A.whose[i]; } this.threads = this.mesh(new Float32Array([0, -1, 1, -1, 0, 1, 1, 1]), [2], new Uint32Array([0, 1, 2, 2, 1, 3]), { data: T, parts: [3, 3, 1] }); }
      if (A.body) this.skin = this.mesh(...skin(A.body));
      this.worm = given.worm; return this;
    }
    sheet(rows) { const gl = this.gl, t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA32F, WIDE, rows); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST); return t; }
    tell() { const gl = this.gl; gl.bindTexture(gl.TEXTURE_2D, this.info); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, WIDE, this.rows, gl.RGBA, gl.FLOAT, this.known); }

    // CODES says to which group every neuron belongs. HIDDEN groups are not drawn.
    colour(codes, hidden = new Set()) { this.codes = codes; this.hidden = hidden; for (let i = 0; i < this.n; i++) { const c = codes ? codes[i] : 10; this.known[i * 4] = Math.min(c, 13); } this.marks(this.marked || {}); }
    // CHOSEN neurons get a ring, their PARTNERS stay bright, and everything else becomes glass.
    marks({ chosen = [], partners = [] } = {}) {
      this.marked = { chosen, partners }; const K = this.known; for (let i = 0; i < this.n; i++) K[i * 4 + 2] = this.hidden && this.hidden.has(this.codes ? this.codes[i] : 10) ? -1 : 0; for (const i of partners) if (K[i * 4 + 2] === 0) K[i * 4 + 2] = 2; for (const i of chosen) K[i * 4 + 2] = 1; this.tell(); this.wantGlass = chosen.length || partners.length || this.slots ? 1 : 0;
    }
    // ROWS: sender, listener, synapses and whether it is a gap junction, four numbers for each. STILL ones have no light running along them.
    wires(rows, still = true) {
      this.drop(this.lines); this.lines = null; this.still = still; const m = rows ? rows.length / 4 : 0; if (!m) return; let top = 0; for (let i = 0; i < m; i++) top = Math.max(top, rows[i * 4 + 2]); const T = new Float32Array(m * 10), P = this.place;
      for (let i = 0; i < m; i++) { const a = rows[i * 4], b = rows[i * 4 + 1], s = Math.sqrt(rows[i * 4 + 2] / top); T.set([P[a * 3], P[a * 3 + 1], P[a * 3 + 2], P[b * 3], P[b * 3 + 1], P[b * 3 + 2], a, .25 + .75 * s, this.ball * (.05 + .22 * s), rows[i * 4 + 3]], i * 10); }
      const N = 28, d = [], ix = []; for (let k = 0; k <= N; k++) { d.push(k / N, -1, k / N, 1); if (k) { const q = k * 2; ix.push(q - 2, q - 1, q, q, q - 1, q + 1); } } this.lines = this.mesh(new Float32Array(d), [2], new Uint32Array(ix), { data: T, parts: [3, 3, 4] });
    }
    // The neurons that take part in a run. LIVELY gets four numbers for each of them before every picture.
    actors(cells, spiky = true) { const gl = this.gl, m = cells ? cells.length : 0; for (let i = 0; i < this.n; i++) this.known[i * 4 + 1] = -1; for (let k = 0; k < m; k++) this.known[cells[k] * 4 + 1] = k; this.slots = m; this.spiky = spiky; gl.deleteTexture(this.act); const rows = Math.max(1, Math.ceil(m / WIDE)); this.act = this.sheet(rows); this.actRows = rows; this.ages = new Float32Array(WIDE * rows * 4).fill(spiky ? 1e6 : 0); this.marks(this.marked || {}); }

    frame(k = 1) { const low = this.low, high = this.high, size = V.sub(high, low), M = this.canvas, w = M.clientWidth / Math.max(1, M.clientHeight), t = Math.tan(.3), tall = Math.max(size[2], size[1] * .35), wide = Math.max(size[0], size[1] * .35), reach = w < 1 ? 1 / w : 1; if (this.n <= 5000 && !this.worm) { const at = [0, 1, 2].map(j => (low[j] + high[j]) / 2), P = this.place; let far = 0; for (let i = 0; i < this.n; i++) far = Math.max(far, Math.hypot(P[i * 3] - at[0], P[i * 3 + 1] - at[1], P[i * 3 + 2] - at[2])); return { x: at[0], y: at[1], z: at[2], dist: (far + this.ball * 2) / Math.sin(Math.atan(t * Math.min(1, w))) * k, yaw: .5, pitch: .2 }; } return { x: (low[0] + high[0]) / 2, y: (low[1] + high[1]) / 2, z: (low[2] + high[2]) / 2, dist: Math.max(tall / 2 / t, wide / 2 / t / w) / reach * 1.14 * k + size[1] * .25, yaw: this.n > 5000 || this.worm ? 0 : .5, pitch: this.n > 5000 || this.worm ? 0 : .2 }; }
    // Bring some neurons close.
    near(cells) { if (!cells.length) return; const P = this.place, low = [1e9, 1e9, 1e9], high = [-1e9, -1e9, -1e9]; for (const i of cells) for (let k = 0; k < 3; k++) { low[k] = Math.min(low[k], P[i * 3 + k]); high[k] = Math.max(high[k], P[i * 3 + k]); } if (this.thin) { const mine = new Set(cells), { threads: T, whose: O } = this.thin; for (let i = 0; i < O.length; i++) if (mine.has(O[i])) for (let k = 0; k < 6; k++) { low[k % 3] = Math.min(low[k % 3], T[i * 6 + k]); high[k % 3] = Math.max(high[k % 3], T[i * 6 + k]); } } const s = V.sub(high, low); this.look({ x: (low[0] + high[0]) / 2, y: (low[1] + high[1]) / 2, z: (low[2] + high[2]) / 2, dist: Math.max(this.ball * 40, V.len(s) * (this.worm ? 1.6 : 1.7)) }); }
    show_(goal, jump) { if (!goal) return; if (jump) { this.goal = null; Object.assign(this.view, goal); Object.assign(this.now, goal); } else this.look(goal); }
    get micron() { const M = this.shot || this.camera(); return M.d * 2 / M.f / Math.max(1, this.canvas.clientHeight); }

    draw(dt) {
      if (!this.dots) return; const calm = NL.calm && NL.calm.matches; this.glass += (this.wantGlass - this.glass) * (calm ? 1 : 1 - Math.exp(-dt * 5)); if (Math.abs(this.wantGlass - this.glass) < .01) this.glass = this.wantGlass; const M = this.begin(dt); if (!M) return; const gl = this.gl, D = this.D, H = this.T[0].h, px = H / 2 * M.f, ratio = H / Math.max(1, this.canvas.clientHeight), g = this.glass;
      if (this.slots) { gl.bindTexture(gl.TEXTURE_2D, this.act); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, WIDE, this.actRows, gl.RGBA, gl.FLOAT, this.ages); }
      const use = p => { const u = p.u; gl.useProgram(p.p); gl.uniformMatrix4fv(u.vp, false, M.vp); if (u.eye) gl.uniform3fv(u.eye, M.eye); if (u.px) gl.uniform1f(u.px, px); if (u.pal) gl.uniform3fv(u.pal, this.palette); if (u.glass) gl.uniform1f(u.glass, g); if (u.spiky) gl.uniform1f(u.spiky, this.spiky ? 1 : 0); if (u.fire) gl.uniform3fv(u.fire, NL.HUE.d); if (u.calm) gl.uniform3fv(u.calm, NL.HUE.b); if (u.gap) gl.uniform3fv(u.gap, NL.HUE.a); if (u.rt) { gl.uniform3fv(u.rt, M.rt); gl.uniform3fv(u.up_, M.up); gl.uniform3fv(u.fw, M.fw); } if (u.info) { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.info); gl.uniform1i(u.info, 0); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, this.act); gl.uniform1i(u.act, 1); gl.activeTexture(gl.TEXTURE0); } return u; };
      gl.depthMask(false); gl.useProgram(D.back.p); gl.bindVertexArray(this.none); gl.uniform3fv(D.back.u.ground, this.ground); gl.uniform1f(D.back.u.ratio, M.w); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.depthMask(true);
      const dots = pass => { const u = use(D.dots); gl.uniform1f(u.pass_, pass); gl.uniform1f(u.faint, this.slots ? .5 : 1); gl.uniform1f(u.least, (pass > .5 && pass < 1.5 ? 1.6 : 2.2) * ratio); gl.bindVertexArray(this.dots.vao); gl.drawArrays(gl.POINTS, 0, this.n); };
      if (g < 1) { gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE); dots(0); gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE); }
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false); if (g > 0) dots(1); gl.depthMask(true); gl.disable(gl.BLEND);
      if (this.threads) { const u = use(D.thread); gl.uniform1f(u.least, 1.5 * ratio); this.paint(this.threads); }
      if (g > .5) dots(2);
      gl.enable(gl.BLEND); gl.depthMask(false); if (this.lines) { const u = use(D.line); gl.uniform1f(u.least, 1.3 * ratio); gl.uniform1f(u.calmly, this.still ? 1 : 0); gl.uniform1f(u.bend, this.worm ? .09 : .2); this.paint(this.lines); }
      if (this.skin) { const u = use(D.skin); gl.uniform1f(u.strong, 1); this.paint(this.skin); } gl.depthMask(true); gl.disable(gl.BLEND);
      this.end({ reach: this.ball * 3.2, bloom: .10, depth: 1e7 });
    }
    // The neuron under the pointer: the nearest one, but one that is chosen or takes part wins over glass.
    pick(x, y) {
      if (!this.dots) return null; const m = (this.shot || this.camera()).vp, W = this.canvas.clientWidth, H = this.canvas.clientHeight, P = this.place, K = this.known, f = this.shot.f * H, glass = this.glass > .5; let best = -1, score = 1e9;
      for (let i = 0; i < this.n; i++) { const mark = K[i * 4 + 2]; if (mark < 0) continue; const a = P[i * 3], b = P[i * 3 + 1], c = P[i * 3 + 2], w = m[3] * a + m[7] * b + m[11] * c + m[15]; if (w <= 0) continue; const u = ((m[0] * a + m[4] * b + m[8] * c + m[12]) / w + 1) / 2 * W - x; if (u > 14 || u < -14) continue; const v = (1 - (m[1] * a + m[5] * b + m[9] * c + m[13]) / w) / 2 * H - y, r = Math.max(6, this.big(i) * f / w / 2 + 2), d = (u * u + v * v) / (r * r); if (d > 1) continue; const lead = mark > 0 || K[i * 4 + 1] >= 0, q = (glass && !lead ? 1e6 : 0) + w * (1 + d * .02); if (q < score) { score = q; best = i; } }
      return best < 0 ? null : { cell: best, at: [P[best * 3], P[best * 3 + 1], P[best * 3 + 2]] };
    }
  };
  // The skin of the worm: a tube along the middle line of its body, with a round head and a pointed tail. ROWS: x, y, z and radius.
  const skin = rows => {
    const S = 48, m = rows.length / 4, ring = [], at = i => { const k = clampTo(i, 0, m - 1) * 4; return [rows[k], rows[k + 1], rows[k + 2]]; }, end = at(m - 1), wide = i => (rows[clampTo(i, 0, m - 1) * 4 + 3] * 1.06 + 1.2) * (.3 + .7 * Math.min(1, V.len(V.sub(end, at(i))) / 85) ** .8), way = i => V.unit(V.sub(at(i + 1), at(i - 1)));
    const head = way(0), tail = way(m - 1), a = wide(0), b = wide(m - 1); for (let k = 7; k > 0; k--) { const u = k / 7; ring.push([V.add(at(0), head, -a * .9 * u), head, a * Math.sqrt(Math.max(1 - u * u, .0004))]); }
    for (let i = 0; i < m; i++) ring.push([at(i), way(i), wide(i)]); for (let k = 1; k <= 12; k++) { const u = k / 12; ring.push([V.add(end, tail, b * 5 * u), tail, b * Math.max(.02, (1 - u) ** 1.25)]); }
    const d = [], ix = []; ring.forEach(([c, t, r], i) => { const before = ring[Math.max(0, i - 1)], after = ring[Math.min(ring.length - 1, i + 1)], slope = (after[2] - before[2]) / Math.max(.5, V.len(V.sub(after[0], before[0]))), u = V.unit(V.cross([0, 1, 0], t)), v = V.cross(t, u); for (let s = 0; s <= S; s++) { const w = 2 * Math.PI * s / S, e = V.add(V.mul(u, Math.cos(w)), v, Math.sin(w)); d.push(...V.add(c, e, r), ...V.unit(V.add(e, t, -slope))); } if (i) for (let s = 0; s < S; s++) { const z = i * (S + 1) + s; ix.push(z - S - 1, z - S, z, z, z - S, z + 1); } });
    return [new Float32Array(d), [3, 3], new Uint32Array(ix)];
  };
  const clampTo = (v, a, b) => Math.max(a, Math.min(b, v));
  // What the server sends for wiring diagrams: a length, a description in JSON, and arrays of numbers behind it.
  NL.unpack = buffer => { const long = new DataView(buffer).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 4, long))), base = 4 + long, KIND = { f32: Float32Array, i32: Int32Array, u8: Uint8Array }; for (const [k, [t, at, size]] of Object.entries(head.arrays)) head.arrays[k] = new KIND[t](buffer, base + at, size); return head; };
})(globalThis.NL || (globalThis.NL = {}));
