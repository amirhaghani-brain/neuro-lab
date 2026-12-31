// Neurons in space, and a camera that flies between them: for the welcome, and for the network that grows with what you do.
//
//   const w = new NL.World(canvas);                     throws where WebGL 2 is missing: then draw the flat version
//   const a = w.cell({ at: [0, 0, 0], seed: 3 }), b = w.cell({ at: [40, 6, -4], seed: 8 }), l = w.link(a, b);
//   w.view({ at: a.at, yaw: .4, pitch: .1, dist: 34, shift: [.4, 0] });    where the camera stands
//   a.charge = .6; w.wake();                            change any number of a cell or a link, then wake the picture
//   await w.ride(l, { at: b.at, yaw: 1, dist: 34 });    a spike runs down the axon and the camera flies along with it
//   await w.sprout(l, { ... });                         the same, but the axon and the next cell grow while you fly
//
// One unit is the radius of a cell body, about ten micrometres. The third number of a place is its height.
// Nothing here moves by itself: the picture is drawn while something changes, and stands still after that. A weak machine draws
// coarser while it moves, and once more in full when it rests.
"use strict";
(NL => {
  const V = NL.V3, { min, max, abs, sin, cos, exp, log, hypot, PI, round, ceil, floor } = Math, clamp = (x, a = 0, b = 1) => max(a, min(b, x)), mixed = (a, b, k) => a + (b - a) * k, between = (a, b, k) => [mixed(a[0], b[0], k), mixed(a[1], b[1], k), mixed(a[2], b[2], k)];
  const soft = x => { x = clamp(x); return x * x * (3 - 2 * x); }, glide = x => { x = clamp(x); return x * x * x * (x * (6 * x - 15) + 10); }, cross = V.cross, unit = V.unit, add = V.add, sub = V.sub, dot = V.dot, len = V.len, mul = V.mul;
  const lots = NL.lots || (seed => () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; });
  const calm = () => !!(NL.calm || matchMedia("(prefers-reduced-motion: reduce)")).matches;

  // -- the shape of a cell --------------------------------------------------------------------------------------------
  // Branches as lines with a thickness. PATH is the way from the body, 0 to 1. An arm is a branch that leads to a given place.
  // FREE(direction) says where a branch may begin, ROOM(place) how far it may grow; both count from the middle of the body.
  const branches = (seed, { arms = [], stems = 6, reach = 15, forks = 3, free = null, room = null } = {}) => {
    const r = lots(seed), out = [], dir = () => unit([r() * 2 - 1, r() * 2 - 1, r() * 2 - 1]), step = .5;
    const walk = (p, d, long, w0, w1, from, level, pull, arm) => {
      const pts = [p], rad = [w0], path = [from], n = max(3, round(long / step)); let end = false, q = p, e = d, turn = mul(dir(), .1);
      for (let i = 1; i <= n; i++) { turn = add(mul(turn, .86), dir(), .062); e = unit(add(add(e, turn), pull, .028)); q = add(q, e, step); if (room && !room(q)) { end = true; for (let k = 0; k < 14 && k < rad.length - 1; k++) rad[rad.length - 1 - k] *= .22 + .78 * k / 14; break; } pts.push(q); rad.push(mixed(w0, w1, i / n) * (1 + .1 * sin(i * 1.7 + seed))); path.push(from + i * step); }
      if (pts.length > 1) out.push({ pts, rad, path, level, arm }); return [q, e, from + n * step, pts, path, end];
    };
    const tree = (p, d, long, w, from, level, pull) => {
      const [q, e, at, pts, path, end] = walk(p, d, long * (.75 + .5 * r()), w, w * (level >= forks ? .22 : .72), from, level, pull, -1);
      if (level >= forks || end) return; const side = unit(cross(e, dir())), a = .3 + .34 * r();
      for (const s of [1, -1]) tree(q, unit(add(mul(e, cos(a)), side, sin(a) * s * (s > 0 ? 1 : .8))), long * (.7 + .4 * r()), w * (s > 0 ? .7 : .56), at, level + 1, pull);
      if (level === 0) for (let k = 0; k < 2; k++) { const i = floor(pts.length * (.4 + .5 * r())); tree(pts[i], unit(add(mul(e, .55), dir())), long * .7, w * .46, path[i], max(2, forks - 1), pull); }
    };
    // The branch to the top is the longest; the others spread to the sides and down, away from each other and from the arms.
    const list = arms.map(a => a[0].length ? a : [a]), taken = list.map(a => unit(a[0])), ways = [];
    if (free !== false) { ways.push([unit([.12 * (r() - .5), .12 * (r() - .5), 1]), 1.35, .29]); for (let k = 0; k < stems; k++) { let best = null, far = -9; for (let j = 0; j < 14; j++) { const d = unit([r() * 2 - 1, r() * 2 - 1, r() * 1.5 - 1.05]), near = max(-1, ...ways.map(w => dot(w[0], d)), ...taken.map(t => dot(t, d) + .12), dot([0, 0, -1], d) - .25); if (-near > far) { far = -near; best = d; } } ways.push([best, (.8 + .45 * r()), .185 + .06 * r()]); } }
    for (const [d, k, w] of ways) if (!free || free(d)) tree(mul(d, .62), d, reach * .3 * k, w, 0, 0, d);
    list.forEach((stops, i) => {
      const to = stops[stops.length - 1], L = len(to), d = unit(stops[0]), side = unit(cross(d, abs(d[2]) < .8 ? [0, 0, 1] : [1, 0, 0])), rise = cross(side, d), a = (r() - .5) * .16, b = (r() - .5) * .16, pts = [], rad = [], path = []; let sum = 0, old = null;
      // Straight there, or in one smooth line over the places on its way.
      const way = [mul(d, .62), ...stops], long = way.slice(1).reduce((q, p, k) => q + len(sub(p, way[k])), 0), n = max(8, round(long / step)), at = s => { const q = s * (way.length - 1), k = min(way.length - 2, floor(q)), f = q - k, [A, B, C, D] = [way[max(0, k - 1)], way[k], way[k + 1], way[min(way.length - 1, k + 2)]]; return way.length < 3 ? mul(d, mixed(.62, L, s)) : [0, 1, 2].map(m => .5 * (2 * B[m] + (C[m] - A[m]) * f + (2 * A[m] - 5 * B[m] + 4 * C[m] - D[m]) * f * f + (3 * B[m] - A[m] - 3 * C[m] + D[m]) * f ** 3)); }, bow = way.length < 3 ? 1 : .35;
      for (let j = 0; j <= n; j++) { const s = j / n, hump = sin(PI * s) * (1 - .5 * s) * bow, wave = sin(s * 8 + i * 2 + seed) * .012 * hump, p = add(add(at(s), side, L * (a * hump + wave)), rise, L * (b * hump + wave * .8)); if (old) sum += len(sub(p, old)); pts.push(old = p); rad.push(mixed(.21, .06, s ** .6)); path.push(sum); }
      out.push({ pts, rad, path, level: 0, arm: i }); for (let k = 0; k < 4; k++) { const j = floor(n * (.18 + .19 * k + .1 * r())), t = unit(sub(pts[j], pts[max(0, j - 1)])); tree(pts[j], unit(add(t, cross(t, dir()), .8)), reach * .2, .07, path[j], max(2, forks - 1), t); }
    });
    return out;
  };

  // FINE: 0 far away, 1 plain, 2 for a cell that fills the window (with spines).
  const PART = [3, 3, 3, 2], WIDE = 11;
  const shape = (seed, how = {}, fine = 1) => {
    const list = branches(seed, { ...how, forks: how.forks ?? [2, 3, 4][fine] }), top = max(1, ...list.filter(b => b.arm < 0).map(b => b.path[b.path.length - 1])), data = [], index = [], r = lots(seed + 99); let n = 0;
    const arms = list.filter(b => b.arm >= 0).map(b => ({ pts: b.pts, path: b.path, long: b.path[b.path.length - 1] }));
    const tube = (pts, rad, path, arm, sides, near = true) => {
      const from = n, m = pts.length; let t = unit(sub(pts[1], pts[0])), u = unit(cross(t, abs(t[2]) < .9 ? [0, 0, 1] : [1, 0, 0]));
      for (let i = 0; i < m; i++) {
        t = unit(sub(pts[min(m - 1, i + 1)], pts[max(0, i - 1)])); u = unit(sub(u, mul(t, dot(u, t)))); const v = cross(t, u), away = len(pts[i]), root = near ? exp(-max(0, away - .6) / .7) : 0, w = rad[i] * (1 + 1.7 * root), radial = unit(pts[i]);
        for (let k = 0; k < sides; k++) { const a = k / sides * 2 * PI, o = add(mul(u, cos(a)), v, sin(a)), nn = root > .02 ? unit(add(mul(o, 1 - root * .75), radial, root * .75)) : o; data.push(...pts[i], ...mul(o, w), ...nn, path[i], arm); n++; }
        if (i) for (let k = 0; k < sides; k++) { const a = from + (i - 1) * sides + k, b = from + (i - 1) * sides + (k + 1) % sides; index.push(a, b, a + sides, b, b + sides, a + sides); }
      }
    };
    for (const b of list) {
      const every = fine ? 1 : 3, keep = (_, i) => i % every === 0 || i === b.pts.length - 1, long = b.arm >= 0 ? b.path[b.path.length - 1] : top, sides = fine === 2 ? (b.level < 1 ? 12 : b.level < 3 ? 7 : 5) : fine ? (b.level < 1 ? 8 : 5) : 3;
      tube(b.pts.filter(keep), b.rad.filter(keep), b.path.map(p => p / long).filter(keep), b.arm, sides);
      if (fine === 2) for (let i = 3; i < b.pts.length - 1; i++) if (len(b.pts[i]) > 2.2) for (let k = 0; k < (b.level > 0 ? 2 : 1); k++) { const t = unit(sub(b.pts[i + 1], b.pts[i])), o = unit(cross(t, [r() - .5, r() - .5, r() - .5])), p = add(b.pts[i], t, (r() - .5) * .5), h = .17 + .15 * r(), at = b.path[i] / long, w = b.rad[i]; tube([add(p, o, w * .7), add(p, o, w + h * .7), add(p, o, w + h), add(p, o, w + h + .07)], [.022, .02, .062, .012], [at, at, at, at], b.arm, 4, false); }
    }
    // The body: a ball that bulges to where the branches leave it.
    const rows = fine ? 22 : 7, round_ = fine ? 32 : 10, ways = list.filter(b => b.level === 0 && len(b.pts[0]) < .9).map(b => [unit(b.pts[0]), b.rad[0]]), from = n, point = (i, k) => { const a = PI * i / rows, b = 2 * PI * k / round_, d = [sin(a) * cos(b), sin(a) * sin(b), cos(a)]; let R = .93; for (const [w, q] of ways) { const c = dot(w, d); if (c > 0) R += q * 1.5 * exp(-(((1 - c) / .11) ** 1.2)); } return mul(d, R * (d[2] < 0 ? 1 : 1 + .1 * d[2])); };
    for (let i = 0; i <= rows; i++) for (let k = 0; k <= round_; k++) { const p = point(i, k), e = .35, a = sub(point(min(rows, i + e), k), point(max(0, i - e), k)), b = sub(point(clamp(i, .4, rows - .4), k + e), point(clamp(i, .4, rows - .4), k - e)); let nn = unit(cross(a, b)); if (dot(nn, p) < 0) nn = mul(nn, -1); if (i === 0 || i === rows) nn = unit(p); data.push(0, 0, 0, ...p, ...unit(add(nn, unit(p), .5)), 0, -1); n++; }
    for (let i = 0; i < rows; i++) for (let k = 0; k < round_; k++) { const a = from + i * (round_ + 1) + k, b = a + round_ + 1; index.push(a, b, a + 1, a + 1, b, b + 1); }
    return { data: new Float32Array(data), index: new Uint32Array(index), arms, size: Math.sqrt(max(...list.flatMap(b => b.pts.map(p => dot(p, p))))) };
  };

  // -- what the graphics card is told -----------------------------------------------------------------------------------
  const HEAD = "#version 300 es\nprecision highp float;precision highp int;precision highp sampler2D;\n";
  const LIGHT = `uniform vec3 eye,ground,skin,teal;uniform vec4 air;uniform float night,flat_,halo;out vec4 o;
float h3(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float n3(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z);}
// A grey thing as an electron microscope shows it: bright at its edges by night, drawn in ink by day. GLOW is charge.
void show(vec3 P,vec3 N,float glow,float hot,float dim){vec3 v=eye-P;float far=length(v);v/=far;vec3 n=normalize(N);if(dot(n,v)<0.)n=-n;
 if(flat_<.5&&far<air.w){vec3 q=P*5.5;float e=.22,b=n3(q);n=normalize(n-(vec3(n3(q+vec3(e,0,0)),n3(q+vec3(0,e,0)),n3(q+vec3(0,0,e)))-b)*.55*(1.-far/air.w));}
 float nv=max(dot(n,v),0.);vec3 r=normalize(cross(vec3(0.,.02,1.),v)),u=cross(v,r),key=normalize(v*.55+u*.75-r*.6);float d=clamp(dot(n,key)*.62+.38,0.,1.);d*=d;float rim=pow(1.-nv,2.4);
 vec3 c;if(night>.5){c=skin*(.035+.70*d)*mix(vec3(.84,.94,1.10),vec3(1.06,1.01,.95),d)+skin*rim*(.42+.8*max(dot(n,u),0.));vec3 h=normalize(key+v);c+=.10*pow(max(dot(n,h),0.),26.);}
 else{c=mix(skin*.42,mix(skin,vec3(1.),.42),d);c*=1.-.45*rim;}
 c=mix(ground,c,max(0.,1.-dim*(night>.5?.80:.72)));float f=1.-exp(-pow(max(far-air.x,0.)/air.y,1.5));f=min(f,air.z);c=mix(c,ground,f);
 float g=clamp(glow,0.,1.),k=1.-f*.62;if(night>.5){vec3 t=teal*(.20+.85*d+1.1*rim);c=mix(c,t,g*.9*k)+teal*g*.10*k;c=mix(c,vec3(.86,1.,.97),clamp(hot,0.,1.)*.92*k);}
 else{c=mix(c,teal*(.72+.5*d),g*.9*k);c=mix(c,teal*1.12+.06,clamp(hot,0.,1.)*.6*k);}
 o=vec4(c,(g*.55+hot)*k*halo);if(flat_>.5)o=vec4(pow(max(o.rgb,0.),vec3(1./2.2)),1.);}`;
  const CELL = [`layout(location=0)in vec3 c;layout(location=1)in vec3 q;layout(location=2)in vec3 n;layout(location=3)in vec2 w;layout(location=4)in vec4 A;layout(location=5)in vec4 B;layout(location=6)in vec4 S;layout(location=7)in vec4 T;
uniform mat4 vp;out vec3 P,N;out float path;flat out float arm;flat out vec4 s;flat out vec4 t;
vec3 turn(vec3 v){return v+2.*cross(B.xyz,cross(B.xyz,v)+B.w*v);}
// The body swells first, and then the branches come out of it.
void main(){bool body=w.x<=0.&&dot(c,c)<1e-6;float open=S.x*1.46-.1,k=body?smoothstep(0.,.1,S.x)*mix(.35,1.,smoothstep(0.,.22,S.x)):smoothstep(0.,.36,open-w.x)*step(w.x,open-.05),z=1.;float tip=body?0.:exp(-pow((open-w.x-.12)*16.,2.))*step(S.x,.999);vec3 p=c+q*k*z*(1.+tip*1.2);P=A.xyz+turn(p)*A.w;N=turn(n);path=w.x;arm=w.y;s=S;t=T;gl_Position=vp*vec4(P,1.);}`,
    `in vec3 P,N;in float path;flat in float arm;flat in vec4 s,t;uniform vec4 arms[4];uniform float armed;${LIGHT}
void main(){float g=t.x*(exp(-path*mix(9.,1.6,t.x))+.06*t.x)+s.z*exp(-path*7.)*.62,hot=s.w*exp(-path*2.2);
 if(armed>.5&&arm>-.5){int i=int(arm+.5);float a=arms[i>>2][i&3];if(a>=0.){float d=path-(1.-a);g=max(g,d>0.?.95*exp(-d*3.2)*smoothstep(0.,.02,a):0.);hot=max(hot,exp(-d*d*2600.)*.9);}}
 show(P,N,g,hot,s.y);}`];
  const TUBE = [`layout(location=0)in vec2 a;layout(location=1)in vec4 A;layout(location=2)in vec4 B;layout(location=3)in vec4 C;layout(location=4)in vec4 D;layout(location=5)in vec4 S;layout(location=6)in vec4 T;
uniform mat4 vp;out vec3 P,N;out float s;flat out vec4 st,tt;
void main(){float t=a.x,u=1.-t;vec3 p=A.xyz*u*u*u+3.*B.xyz*u*u*t+3.*C.xyz*u*t*t+D.xyz*t*t*t,d=normalize(3.*(B.xyz-A.xyz)*u*u+6.*(C.xyz-B.xyz)*u*t+3.*(D.xyz-C.xyz)*t*t+vec3(1e-5));
 vec3 flat_=cross(D.xyz-A.xyz,B.xyz-A.xyz)+cross(D.xyz-A.xyz,C.xyz-A.xyz)*.6+vec3(1e-3,2e-3,3e-3);vec3 n=normalize(cross(d,normalize(flat_))),b=cross(d,n);
 // How far along it is, as a length: a curve is not run through at one speed, and the light has to be where the camera looks for it.
 float L=max(C.w-B.w,1e-4);s=B.w+L*((t*u*u)*3.*length(B.xyz-A.xyz)/L+t*t*(3.-2.*t)-(t*t*u)*3.*length(D.xyz-C.xyz)/L);
 float r=A.w,k=T.w<.5?sqrt(clamp((S.x-s)/6.,0.,1.))*smoothstep(0.,.5,S.x-s):smoothstep(0.,1.4,S.x-s);if(T.w<.5){float x=(s-2.6)/5.2,f=fract(x);float wrap=smoothstep(.01,.1,f)*smoothstep(.99,.9,f);r*=s<2.6?1.+1.6*exp(-s/.7):mix(.42,1.25,wrap);r*=1.-.55*smoothstep(D.w-9.,D.w,s);}else r*=1.+3.2*exp(-pow((t-.965)/.035,2.));
 r*=k;vec3 m=n*cos(a.y)+b*sin(a.y);P=p+m*r;N=m;st=S;tt=T;gl_Position=vp*vec4(P,1.);}`,
    `in vec3 P,N;in float s;flat in vec4 st,tt;${LIGHT}
void main(){float d=st.z-s,on=step(0.,st.z),g=on*(d>0.?exp(-d/tt.y)*.8+.2*exp(-d/tt.y*.25):0.)*tt.x,hot=on*exp(-d*d/(tt.z*tt.z))*tt.x;show(P,N,max(g*.9,st.w),hot,st.y);}`];
  // A light: a soft disc that always looks at you, and is not cut by the thing it sits on. Its fourth number says how strong it is, below zero for a grain of dust.
  const DOT = [`layout(location=0)in vec4 A;layout(location=1)in vec4 B;uniform mat4 vp;uniform vec3 rt,up,eye;uniform vec4 air;out vec2 q;flat out vec2 k;void main(){q=vec2(gl_VertexID&1,gl_VertexID>>1)*2.-1.;float far=length(eye-A.xyz);float f=1.-exp(-pow(max(far-air.x,0.)/air.y,1.5));k=vec2(B.x*(1.-min(f,air.z)*.7),B.y);gl_Position=vp*vec4(A.xyz+(rt*q.x+up*q.y)*A.w,1.);if(B.y<.5&&far>A.w*2.){vec4 n=vp*vec4(A.xyz+(eye-A.xyz)/far*min(A.w,1.2),1.);gl_Position.z=n.z/n.w*gl_Position.w;}}`,
    `in vec2 q;flat in vec2 k;uniform vec3 teal,skin;uniform float night,flat_;out vec4 o;void main(){float r=dot(q,q);if(r>1.)discard;if(k.y>.5){float a=k.x*(1.-r)*(1.-r);vec3 c=night>.5?skin:skin*.6;if(flat_>.5)c=pow(c,vec3(1./2.2));o=vec4(c*a,a);return;}float a=exp(-r*5.)-.0067,b=exp(-r*46.)*k.x;vec3 c=night>.5?teal*1.5:teal;c=mix(c,vec3(1.),night>.5?b*.9:b*.25);a=clamp((a*.62+b)*k.x,0.,1.);if(flat_>.5)c=pow(min(c,vec3(1.)),vec3(1./2.2));o=vec4(c*a,night>.5?a*.55:a);}`];
  const FULL = "out vec2 q;void main(){q=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(q*2.-1.,0.,1.);}";
  const FOCUS = `uniform vec4 lens;uniform float focus,blur;float off(float z){float e=z*2.-1.,d=2.*lens.x*lens.y/(lens.y+lens.x-e*(lens.y-lens.x)),k=clamp(abs(d-focus)/focus*blur-.22,0.,1.);return d<focus?k*.75:k;}`;
  // Two pictures get smaller and smaller: what is out of focus (weighted, so that nothing sharp leaks into it), and the glow.
  const DOWN = [FULL, `in vec2 q;uniform sampler2D x,y,z;uniform vec2 px;uniform float first;${FOCUS}layout(location=0)out vec4 o;layout(location=1)out vec4 g;
void take(vec2 p,float w){vec4 c=texture(x,p);if(first>.5){vec2 e=px*.75;float k=min(off(texture(z,p).r),min(min(off(texture(z,p+e).r),off(texture(z,p-e).r)),min(off(texture(z,p+vec2(e.x,-e.y)).r),off(texture(z,p+vec2(-e.x,e.y)).r))))+.0005;o+=vec4(c.rgb*k,k)*w;g+=vec4(c.a)*w;}else{o+=c*w;g+=texture(y,p)*w;}}
void main(){o=vec4(0.);g=vec4(0.);take(q,.25);for(int i=0;i<4;i++){vec2 d=vec2(i&1,i>>1)*2.-1.;take(q+d*px,.125);take(q+d*px*.5,.0625);}}`];
  const LAST = [FULL, `in vec2 q;uniform sampler2D x,z,a,b,c_,ga,gb,gc,gd;uniform vec3 teal;uniform float night,clock;${FOCUS}out vec4 o;
float wide(sampler2D t,float r){vec2 e=r*.75/vec2(textureSize(x,0));return texture(t,q).r*.2+(texture(t,q+e).r+texture(t,q-e).r+texture(t,q+vec2(e.x,-e.y)).r+texture(t,q+vec2(-e.x,e.y)).r)*.125+(texture(t,q+vec2(e.x*1.6,0.)).r+texture(t,q-vec2(e.x*1.6,0.)).r+texture(t,q+vec2(0.,e.y*1.6)).r+texture(t,q-vec2(0.,e.y*1.6)).r)*.075;}
void main(){float k=off(texture(z,q).r);vec4 s=texture(x,q),A=texture(a,q),B=texture(b,q),C=texture(c_,q);A.rgb/=A.a;B.rgb/=B.a;C.rgb/=C.a;
 vec3 c=k<.33?mix(s.rgb,A.rgb,k*3.):k<.66?mix(A.rgb,B.rgb,k*3.-1.):mix(B.rgb,C.rgb,min(k*3.-2.,1.));float g=texture(ga,q).r*.18+wide(gb,8.)*.30+wide(gc,16.)*.42+wide(gd,64.)*.62;
 c=night>.5?c+teal*g*1.05:mix(c,teal,clamp(g*.5,0.,.5));c=pow(max(c,0.),vec3(1./2.2));float r=fract(sin(dot(gl_FragCoord.xy+clock,vec2(12.9898,78.233)))*43758.5453)-.5;o=vec4(c+r*.008,1.);}`];

  const KINDS = 6, HOMEVIEW = { at: [0, 0, 0], yaw: 0, pitch: .06, dist: 34, roll: 0, shift: [0, 0], blur: 1 };
  const facing = (yaw, pitch) => [sin(yaw) * cos(pitch), cos(yaw) * cos(pitch), sin(pitch)];          // from the camera to what it looks at, when pitch looks up
  let skins = null;                                                                                     // the shapes that every world shares

  NL.World = class {
    // PLAIN: true for weak graphics, false for the full picture; left out, the world finds out by itself.
    constructor(canvas, { plain = null, dust = 260, night = null } = {}) {
      this.canvas = canvas; const gl = this.gl = canvas.getContext("webgl2", { antialias: true, alpha: false, powerPreference: "high-performance" }); if (!gl) throw new Error("This browser cannot draw 3D graphics (WebGL 2).");
      const info = gl.getExtension("WEBGL_debug_renderer_info"), card = String(info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)); this.software = /swiftshader|llvmpipe|software|softpipe|basic render/i.test(card); this.card = card;
      this.plain = plain ?? (this.software || !gl.getExtension("EXT_color_buffer_float")); if (!this.plain) gl.getExtension("EXT_color_buffer_float"); this.auto = plain == null; this.quality = this.software ? .7 : 1; this.slow = 0;
      this.cells = []; this.links = []; this.lights = []; this.labels = []; this.moves = new Set(); this.now = { ...HOMEVIEW, shift: [0, 0] }; this.sway = [0, 0]; this.lean = [0, 0]; this.reach = null; this.clock = 0; this.meshes = new Map(); this.P = {};
      const make = (name, [a, b]) => { this.P[name] = this.program(a, b); }; make("cell", CELL); make("tube", TUBE); make("dot", DOT); this.none = gl.createVertexArray();
      this.tubes = [this.pipe(150, 16), this.pipe(18, 4), this.pipe(7, 3)]; this.discs = this.buffer([4, 4], 0); const r = lots(5); this.dust = Array.from({ length: dust }, () => [r(), r(), r(), r()]);
      this.colours(night); this.see = new ResizeObserver(() => this.wake()); this.see.observe(canvas);
      canvas.addEventListener("webglcontextlost", this.lost = e => { e.preventDefault(); this.closed = true; canvas.dispatchEvent(new CustomEvent("nolight")); });
    }
    shader(type, text) { const gl = this.gl, s = gl.createShader(type); gl.shaderSource(s, HEAD + text); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s)); return s; }
    program(a, b) { const gl = this.gl, p = gl.createProgram(), u = {}; gl.attachShader(p, this.shader(gl.VERTEX_SHADER, a)); gl.attachShader(p, this.shader(gl.FRAGMENT_SHADER, b)); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(gl.getProgramInfoLog(p)); for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const n = gl.getActiveUniform(p, i).name.replace("[0]", ""); u[n] = gl.getUniformLocation(p, n); } return { p, u }; }
    // A buffer with one row for every copy that is drawn. FROM is the first place it stands at.
    buffer(parts, from, vao = this.gl.createVertexArray()) { const gl = this.gl, b = gl.createBuffer(), wide = parts.reduce((a, c) => a + c, 0) * 4; gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, b); let at = 0; parts.forEach((n, i) => { gl.enableVertexAttribArray(from + i); gl.vertexAttribPointer(from + i, n, gl.FLOAT, false, wide, at); gl.vertexAttribDivisor(from + i, 1); at += n * 4; }); gl.bindVertexArray(null); return { vao, each: b, buffers: [b] }; }
    solid(data, parts, index, copies) { const gl = this.gl, vao = gl.createVertexArray(), b = gl.createBuffer(), ib = gl.createBuffer(), wide = parts.reduce((a, c) => a + c, 0) * 4; gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); let at = 0; parts.forEach((n, i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, wide, at); at += n * 4; }); const M = this.buffer(copies, parts.length, vao); gl.bindVertexArray(vao); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, index, gl.STATIC_DRAW); gl.bindVertexArray(null); M.buffers.push(b, ib); M.count = index.length; return M; }
    pipe(rows, sides) { const d = [], x = []; for (let i = 0; i <= rows; i++) for (let k = 0; k <= sides; k++) d.push(i / rows, k / sides * 2 * PI); for (let i = 0; i < rows; i++) for (let k = 0; k < sides; k++) { const a = i * (sides + 1) + k, b = a + sides + 1; x.push(a, a + 1, b, a + 1, b + 1, b); } return this.solid(new Float32Array(d), [2], new Uint32Array(x), [4, 4, 4, 4, 4, 4]); }
    mesh(key, make) { if (!this.meshes.has(key)) { const s = make(); this.meshes.set(key, Object.assign(this.solid(s.data, PART, s.index, [4, 4, 4, 4]), { shape: s })); } return this.meshes.get(key); }
    kind(k, fine) { skins = skins || new Map(); const key = `${k}/${fine}`; return this.mesh(key, () => { if (!skins.has(key)) skins.set(key, shape(7 + k * 13, { stems: 5 + k % 3, reach: 10 + k % 4 }, fine)); return skins.get(key); }); }

    // -- what is in it --
    // A cell. TO: places in the world that one of its branches leads to, each; or a list of places, over which it leads to the last.
    // FINE: 2 for a cell that is seen from near; left out, it depends on how large it stands in the window. GROW 0 to 1, FAINT 0 to 1 (not there yet; at 1.4 nothing is left of it), LIFE (a soft light in the
    // body), CHARGE 0 to 1, FLASH (right after a spike), LIT: how far a light has come along every arm, 0 at its tip, or -1.
    cell({ at = [0, 0, 0], seed = 1, size = 1, turn = null, to = null, fine = null, free = null, room = null, reach = 12, stems = 6, ...rest } = {}) {
      const r = lots(seed * 7 + 3), a = turn ?? r() * 2 * PI, tilt = to ? 0 : (r() - .5) * .5, ax = [cos(a * 3), sin(a * 3), 0], q = to ? [0, 0, 0, 1] : (() => { const z = [0, 0, sin(a / 2), cos(a / 2)], x = [ax[0] * sin(tilt / 2), ax[1] * sin(tilt / 2), 0, cos(tilt / 2)]; return [x[3] * z[0] + x[0] * z[3] + x[1] * z[2] - x[2] * z[1], x[3] * z[1] - x[0] * z[2] + x[1] * z[3] + x[2] * z[0], x[3] * z[2] + x[0] * z[1] - x[1] * z[0] + x[2] * z[3], x[3] * z[3] - x[0] * z[0] - x[1] * z[1] - x[2] * z[2]]; })();
      const c = { at, seed, size, quat: q, kind: abs(seed) % KINDS, grow: 1, faint: 0, life: 0, charge: 0, flash: 0, lit: to ? to.map(() => -1) : null, fine, ...rest };
      if (to) { const key = `own/${this.count = (this.count || 0) + 1}`; c.own = () => this.mesh(key, () => shape(seed, { arms: to.map(p => { const own = q => mul(sub(q, at), 1 / size); return p[0].length ? p.map(own) : own(p); }), ...(free === null ? {} : { free }), room, stems, reach }, this.plain ? 1 : fine ?? 2)); c.key = key; }
      this.cells.push(c); this.wake(); return c;
    }
    // A point on arm I of a cell, S from its tip (0) to the body (1).
    arm(c, i, s) { const A = c.own().shape.arms[i], want = A.long * (1 - clamp(s)); let j = 1; while (j < A.path.length - 1 && A.path[j] < want) j++; const k = clamp((want - A.path[j - 1]) / max(1e-6, A.path[j] - A.path[j - 1])); return add(c.at, between(A.pts[j - 1], A.pts[j], k), c.size); }
    // An axon from one cell to another. VIA: places it passes. It ends in a few thin twigs around the next cell.
    link(from, to, { via = null, thick = .15, twigs = 5, seed = 1, ...rest } = {}) {
      const r = lots(seed * 31 + 7), A = from.at, B = to.at, out = unit(sub(B, A)), far = len(sub(B, A)), near = 3.4 * to.size, way = via || [add(add(A, out, far * .3), [(r() - .5) * far * .16, (r() - .5) * far * .16, -far * (.1 + .08 * r())]), add(add(A, out, far * .68), [(r() - .5) * far * .16, (r() - .5) * far * .16, -far * .05 + (r() - .5) * far * .08])];
      const first = add(A, unit(add(sub(way[0], A), [0, 0, -far * .12])), .7 * from.size), last = add(B, unit(sub(way[way.length - 1], B)), near), P = [first, ...way, last], parts = []; let s = 0; const line = [];
      for (let i = 0; i < P.length - 1; i++) { const a = P[i], b = P[i + 1], ta = i ? mul(sub(b, P[i - 1]), 1 / 6) : mul(unit(sub(first, A)), min(6, far * .12)), tb = i < P.length - 2 ? mul(sub(P[i + 2], a), 1 / 6) : mul(unit(sub(B, b)), far * .08), q = [a, add(a, ta), sub(b, tb), b], cut = 24; let old = a, l = 0; const s0 = s; for (let j = 0; j <= cut; j++) { const t = j / cut, u = 1 - t, p = [0, 1, 2].map(m => q[0][m] * u ** 3 + 3 * q[1][m] * u * u * t + 3 * q[2][m] * u * t * t + q[3][m] * t ** 3); l += len(sub(p, old)); old = p; if (j || !i) line.push([p, s0 + l]); } s += l; parts.push({ q, r: thick, s0, s1: s, twig: 0 }); }
      const all = s; for (let k = 0; k < twigs; k++) { const t = .8 + .19 * (k + 1) / twigs, [p] = this.point_(line, all * t), d = unit([r() - .5, r() - .5, r() - .5]), e = add(B, unit(add(unit(sub(p, B)), d, .95)), (1.5 + 2.6 * r()) * to.size), l = len(sub(e, p)), ahead = unit(sub(this.point_(line, min(all, all * t + 1))[0], p)); parts.push({ q: [p, add(p, ahead, l * .35), add(e, unit(sub(e, B)), l * .3), e], r: thick * .42, s0: all * t, s1: all * t + l, twig: 1 }); }
      const L = { from, to, parts, line, long: all, grow: 1, faint: 0, pulse: -1, power: 1, tail: 5, glow: 0, ...rest }; this.links.push(L); this.wake(); return L;
    }
    point_(line, s) { let a = 0, b = line.length - 1; while (b - a > 1) { const m = (a + b) >> 1; if (line[m][1] <= s) a = m; else b = m; } const k = clamp((s - line[a][1]) / max(1e-6, line[b][1] - line[a][1])); return [between(line[a][0], line[b][0], k), unit(sub(line[b][0], line[a][0]))]; }
    // Where an axon is, K from its start (0) to its end (1): [place, direction].
    along(l, k) { return this.point_(l.line, clamp(k) * l.long); }
    remove(...things) { this.cells = this.cells.filter(c => !things.includes(c)); this.links = this.links.filter(l => !things.includes(l)); for (const c of things) if (c.key && this.meshes.has(c.key)) { const m = this.meshes.get(c.key); this.gl.deleteVertexArray(m.vao); m.buffers.forEach(b => this.gl.deleteBuffer(b)); this.meshes.delete(c.key); } this.wake(); }
    // A piece of the page that stands beside a place. PLACE gives the point, or null while it is hidden.
    label(node, place, { up = 0 } = {}) { const it = { node, place, up }; this.labels.push(it); this.wake(); return () => { this.labels = this.labels.filter(l => l !== it); }; }

    // -- the camera --
    view(v) { Object.assign(this.now, v); this.reach = null; this.wake(); return this; }
    lens(G = this.now) {
      const c = this.canvas, w = c.clientWidth / max(1, c.clientHeight), f = 1 / Math.tan(.3), wide = G.fit === false || w >= 1 ? 1 : 1 / w, d = G.dist * mixed(1, wide, .55), yaw = G.yaw + this.sway[0], pitch = clamp(G.pitch + this.sway[1], -1.5, 1.5), fw = G.along ? unit(G.along) : mul(facing(yaw, pitch), 1), n = max(.05, d * .03), z = d * 30 + 400; let rt = unit(cross(fw, [0, 0, 1])), up = cross(rt, fw);
      if (G.roll) { const a = cos(G.roll), b = sin(G.roll), r0 = rt; rt = add(mul(rt, a), up, b); up = add(mul(up, a), r0, -b); } const eye = add(G.at, fw, -d);
      const p = new Float32Array([f / w, 0, 0, 0, 0, f, 0, 0, -(G.shift ? G.shift[0] : 0), -(G.shift ? G.shift[1] : 0), (z + n) / (n - z), -1, 0, 0, 2 * z * n / (n - z), 0]);
      return { eye, rt, up, fw, n, z, f, w, d, shift: G.shift || [0, 0], vp: NL.mat(p, new Float32Array([rt[0], up[0], -fw[0], 0, rt[1], up[1], -fw[1], 0, rt[2], up[2], -fw[2], 0, -dot(rt, eye), -dot(up, eye), dot(fw, eye), 1])) };
    }
    // From the world to the window: [x, y, how far away], in CSS pixels. And back, for a given distance.
    project(p, M = this.shot || this.lens()) { const m = M.vp, w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15]; return [((m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12]) / w + 1) / 2 * this.canvas.clientWidth, (1 - (m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) / w) / 2 * this.canvas.clientHeight, w]; }
    place(x, y, far = null, G = this.now) { const sway = this.sway; this.sway = [0, 0]; const M = this.lens(G); this.sway = sway; const d = far ?? M.d, a = (x / this.canvas.clientWidth * 2 - 1 - M.shift[0]) * M.w / M.f * d, b = (1 - y / this.canvas.clientHeight * 2 - M.shift[1]) / M.f * d; return add(add(add(M.eye, M.fw, d), M.rt, a), M.up, b); }
    // What stands at a point of the window.
    pick(x, y, reach = 26, of = this.cells) { let best = null, near = 1e9; for (const c of of) { if (c.grow < .2 || c.deaf) continue; const [a, b, w] = this.project(c.at); if (w <= 0) continue; const r = max(reach, this.canvas.clientHeight * .9 * c.size * (this.shot || this.lens()).f / w), d = hypot(a - x, b - y); if (d < r && d + w * .01 < near) { near = d + w * .01; best = c; } } return best; }

    // -- motion --
    // Runs STEP with 0 to 1 for MS milliseconds. The promise is kept when it has ended. hurry() lets the rest of all of them pass K times as fast.
    move(ms, step, ease = soft) { return new Promise(done => { if (calm() || ms <= 0) { step(1); this.wake(); done(); return; } const m = { t: 0, ms, step, ease, done, pace: 1, rate: 1 }; this.moves.add(m); step(ease(0)); this.wake(); }); }
    hurry(k = 5) { for (const m of this.moves) if (!m.keep) m.pace = k; }
    stop() { for (const m of this.moves) { m.step(1); m.done(); } this.moves.clear(); this.wake(); }
    turnTo(v, ms = 1100) { const a = { ...this.now, shift: [...this.now.shift] }, b = this.whole(a, v); return this.move(ms, k => { this.now = this.mixed(a, b, k); }, glide); }
    whole(a, v) { const b = { ...a, ...v }; if (v.yaw != null) { const d = ((v.yaw - a.yaw + PI) % (2 * PI) + 2 * PI) % (2 * PI) - PI; b.yaw = a.yaw + d; } delete b.along; return b; }
    mixed(a, b, k) { return { ...b, at: between(a.at, b.at, k), yaw: mixed(a.yaw, b.yaw, k), pitch: mixed(a.pitch, b.pitch, k), dist: exp(mixed(log(a.dist), log(b.dist), k)), roll: mixed(a.roll || 0, b.roll || 0, k), shift: [mixed(a.shift[0], b.shift[0], k), mixed(a.shift[1], b.shift[1], k)], blur: mixed(a.blur, b.blur, k), haze: a.haze || b.haze ? mixed(this.haze(a), this.haze(b), k) : 0 }; }
    // How far the air reaches before things are lost in it: HAZE of a view, or what fits its distance.
    haze(G, d = G.dist) { return G.haze || max(46, d * 1.5); }
    // The flight along an axon. The camera leaves the place where it stands, falls in behind the tip, and rises in front of the next cell.
    // ON is told how far it is, 0 to 1. CLOSE, LEAD, BLUR and SHIFT say how the camera goes along: how near, how far ahead it looks, how much of
    // the rest is out of focus, and where the tip stands in the window on the way. GROWING: the axon grows in front of the camera instead of carrying a spike, and the next cell opens at the end.
    ride(l, view, { ms = 3400, on = null, growing = false, close = 12, lead = 6, blur = 1.5, shift = null } = {}) {
      const a = { ...this.now, shift: [...this.now.shift] }, b = this.whole(a, view), d0 = facing(a.yaw, a.pitch), d1 = facing(b.yaw, b.pitch), next = l.to; let side = null;
      if (growing) { l.grow = 0; next.grow = 0; next.faint = l.faint = 0; } const run = k => {
        const s = clamp((k - .06) / .8), tip = s * l.long; if (growing) { l.grow = tip / l.long; next.grow = soft((k - .74) / .26); next.life = max(next.life, soft((k - .8) / .2) * .8); } else { l.pulse = k >= .9 ? tip + (k - .9) / .1 * l.tail * 6 : tip; l.power = 1 - soft((k - .88) / .12); if (k > .84) next.flash = max(0, 1 - abs(k - .9) / .06) * .5; } if (k >= 1) { l.pulse = -1; }
        const [p, t] = this.point_(l.line, min(l.long, tip + lead * .4)), off = side = side || unit(cross(t, [0, 0, 1])), out = 1 - soft(k / .3), into = glide((k - .56) / .44), chase = unit(add(add(mul(t, .92), off, -.34), [0, 0, -.2]));
        let at = between(p, a.at, out); at = between(at, b.at, into); let d = unit(add(mul(d0, soft(1 - k / .42)), chase, soft(k / .3) * (1 - soft((k - .5) / .42)))); d = unit(add(mul(d, 1 - into + 1e-4), d1, into)); const cruise = log(close), dist = exp(mixed(mixed(cruise, log(a.dist), 1 - soft(k / .36)), log(b.dist), into)), m = clamp(soft(k / .25) - into);
        this.now = { ...this.mixed(a, b, soft(k)), at, along: k >= 1 ? undefined : d, dist, shift: [0, 1].map(i => mixed(mixed(a.shift[i], b.shift[i], k < .3 ? soft(k / .3) * .5 : .5 + .5 * into), shift ? shift[i] : 0, shift ? m : 0)), roll: .1 * sin(k * PI) * m, blur: mixed(mixed(a.blur, b.blur, soft(k)), blur, m) }; if (k >= 1) { this.now = { ...b, shift: [...b.shift] }; delete this.now.along; } if (on) on(k);
      };
      return this.move(ms, run, x => x < .5 ? soft(x * .92 + .0) * 1.0 + x * .08 : soft(x * .92) + x * .08 + (1 - soft(.92) - .08) * (x * 2 - 1));
    }
    sprout(l, view, how = {}) { return this.ride(l, view, { ms: 4200, ...how, growing: true }); }
    // A spike of a cell: it lights up, and every axon that leaves it carries the light on.
    fire(c, { ms = 1500, links = this.links.filter(l => l.from === c && l.grow >= 1) } = {}) { return Promise.all([this.move(700, k => { c.flash = 1 - k; c.charge = max(0, 1 - k * 2.2) * .9; }, x => x), ...links.map(l => this.move(ms, k => { l.pulse = k * (l.long + l.tail * 3); l.power = 1 - soft((k - .85) / .15); if (k >= 1) l.pulse = -1; }, x => x))]); }
    // The pointer moves the camera a little, so that the depth is felt; dragging turns it, the wheel brings it closer.
    hands({ turn = true, zoom = true, near = 8, far = 600, on = {} } = {}) {
      const c = this.canvas; let held = null, moved = 0; const off = [], hear = (n, f, o) => { c.addEventListener(n, f, o); off.push(() => c.removeEventListener(n, f, o)); }, xy = e => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
      hear("pointermove", e => { const [x, y] = xy(e); if (held) { const dx = x - held[0], dy = y - held[1]; moved += abs(dx) + abs(dy); held = [x, y]; if (turn && !this.now.along) { this.now.yaw += dx * .0055; this.now.pitch = clamp(this.now.pitch - dy * .0045, -1.3, 1.3); this.wake(); } if (on.turn) on.turn(); return; } this.look(x, y); if (on.over) on.over(this.pick(x, y), e); });
      hear("pointerdown", e => { if (e.button) return; held = xy(e); moved = 0; if (e.pointerType !== "touch" || turn) c.setPointerCapture(e.pointerId); }); hear("pointerup", e => { if (held && moved < 6 && on.pick) on.pick(this.pick(...xy(e)), e); held = null; }); hear("pointercancel", () => { held = null; }); // After a tap the browser would also click on the button nearest to the finger, which is a name that nobody meant.
      hear("touchend", e => { if (e.cancelable) e.preventDefault(); }, { passive: false }); hear("pointerleave", () => { this.lean = [0, 0]; this.wake(); if (on.over) on.over(null); });
      if (zoom) hear("wheel", e => { e.preventDefault(); this.now.dist = clamp(this.now.dist * exp(clamp(e.deltaY, -80, 80) * .0028), near, far); this.wake(); if (on.turn) on.turn(); }, { passive: false }); return () => off.forEach(f => f());
    }
    look(x, y, k = 1) { if (calm() || this.software) return; const c = this.canvas; this.lean = [(x / max(1, c.clientWidth) - .5) * .09 * k, (.5 - y / max(1, c.clientHeight)) * .06 * k]; this.wake(); }

    // -- the picture --
    // The colours come from the page, so that the picture stands in it without an edge.
    colours(night = null) { const read = n => { const i = document.createElement("i"); i.style.color = `var(--${n})`; (this.canvas.isConnected ? this.canvas.parentElement : document.body).append(i); const m = getComputedStyle(i).color.match(/[\d.]+/g).map(Number); i.remove(); return m.slice(0, 3).map(x => (x / 255) ** 2.2); }, bg = read("bg"), a = read("a"); this.night = night ?? bg[1] < .2; this.ground = bg; this.teal = this.night ? a.map(x => min(1, x * 1.5)) : a; this.skin = this.night ? [.50, .54, .60] : [.30, .335, .38]; this.wake(); return this; }
    wake() { this.still = false; if (this.due || this.closed) return; this.due = requestAnimationFrame(t => { this.due = 0; this.frame(t); }); }
    frame(t) {
      const dt = min(.05, this.last && t - this.last < 200 ? (t - this.last) / 1000 : .016), real = this.last ? t - this.last : 16; this.last = t; if (this.closed || !this.canvas.clientWidth) return; this.clock += dt;
      for (const m of [...this.moves]) { m.rate += (m.pace - m.rate) * (1 - exp(-min(real, 50) / 70)); m.t += min(real, 50) * m.rate; const k = min(1, m.t / m.ms); m.step(k >= 1 ? 1 : m.ease(k)); if (k >= 1) { this.moves.delete(m); m.done(); } }
      let left = 0; const q = 1 - exp(-dt * 4); for (const i of [0, 1]) { const d = this.lean[i] - this.sway[i]; this.sway[i] += d * q; left += abs(d); }
      if (this.tick) this.tick(dt); this.draw(); if (this.after) this.after(this);
      if (this.auto && this.moves.size && real < 200) { this.slow = mixed(this.slow, real, .08); if (this.slow > 27) { this.slow = 16; this.easy = 0; if (this.raised) this.most = this.quality - .15; if (!this.plain && this.quality <= .75) { this.plain = true; this.quality = .85; this.T = null; } else this.quality = max(.45, this.quality - .15); }
        // A slow start is no reason to stay coarse: after a second of easy frames it goes up again, once for every time it went down.
        else if (this.slow < 18.5 && this.quality < (this.most ?? .85)) { if ((this.easy = (this.easy || 0) + 1) > 60) { this.easy = 0; this.raised = true; this.quality += .15; } } else this.easy = 0; }
      if (this.moves.size || left > 2e-4 || this.busy) this.wake(); else { this.last = 0; this.slow = min(this.slow, 16); this.settle(); }
    }
    // Where the graphics are weak, the picture is coarser while it moves. As soon as it stands still it is drawn once more, sharp.
    settle() { clearTimeout(this.later); if (this.quality >= 1) return; this.later = setTimeout(() => { if (this.closed || this.due || this.moves.size) return; this.still = true; this.draw(); if (this.after) this.after(this); }, 160); }
    fit() {
      const gl = this.gl, c = this.canvas, most = this.plain ? 1.5 : 2, r = min(devicePixelRatio || 1, most) * (this.still ? 1 : this.quality), w = max(2, round(c.clientWidth * r)), h = max(2, round(c.clientHeight * r)); if (c.width !== w || c.height !== h) { c.width = w; c.height = h; this.T = null; } if (this.plain || this.T) return;
      if (this.old) this.old.forEach(f => f()); this.old = []; const T = this.T = [], many = min(4, gl.getParameter(gl.MAX_SAMPLES)), fb = gl.createFramebuffer(), rb = [gl.createRenderbuffer(), gl.createRenderbuffer()]; gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
      gl.bindRenderbuffer(gl.RENDERBUFFER, rb[0]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, many, gl.RGBA16F, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, rb[0]); gl.bindRenderbuffer(gl.RENDERBUFFER, rb[1]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, many, gl.DEPTH_COMPONENT24, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb[1]); T.push({ fb, w, h }); this.old.push(() => { gl.deleteFramebuffer(fb); rb.forEach(x => gl.deleteRenderbuffer(x)); });
      const flat = (a, b, deep) => { const f = gl.createFramebuffer(), tx = []; gl.bindFramebuffer(gl.FRAMEBUFFER, f); const put = (kind, at, filter) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, kind, a, b); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, filter); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); gl.framebufferTexture2D(gl.FRAMEBUFFER, at, gl.TEXTURE_2D, t, 0); tx.push(t); }; put(gl.RGBA16F, gl.COLOR_ATTACHMENT0, gl.LINEAR); if (!deep) { put(gl.R16F, gl.COLOR_ATTACHMENT1, gl.LINEAR); gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]); } if (deep) put(gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT, gl.NEAREST); T.push({ fb: f, tx, w: a, h: b }); this.old.push(() => { gl.deleteFramebuffer(f); tx.forEach(x => gl.deleteTexture(x)); }); };
      gl.getExtension("OES_texture_float_linear"); flat(w, h, true); let a = w, b = h; for (let k = 0; k < 5; k++) { a = max(2, a >> 1); b = max(2, b >> 1); flat(a, b); } if (!this.P.down) { this.P.down = this.program(...DOWN); this.P.last = this.program(...LAST); }
    }
    draw() {
      const gl = this.gl; if (gl.isContextLost()) return; this.fit(); const M = this.shot = this.lens(), { P, night } = this, W = this.canvas.width, H = this.canvas.height, G = this.now, T = this.T, thin = this.plain, near = this.canvas.clientHeight * M.f / 2;
      gl.bindFramebuffer(gl.FRAMEBUFFER, thin ? null : T[0].fb); gl.viewport(0, 0, W, H); const g = thin ? this.ground.map(x => x ** (1 / 2.2)) : this.ground; gl.clearColor(...g, thin ? 1 : 0); gl.depthMask(true); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE);
      const haze = this.haze(G, M.d), set = p => { gl.useProgram(p.p); const u = p.u; gl.uniformMatrix4fv(u.vp, false, M.vp); gl.uniform3fv(u.eye, M.eye); gl.uniform3fv(u.ground, this.ground); gl.uniform3fv(u.skin, this.skin); gl.uniform3fv(u.teal, this.teal); gl.uniform4f(u.air, M.d * .9, haze, .97, thin ? 0 : 60); gl.uniform1f(u.night, night ? 1 : 0); gl.uniform1f(u.flat_, thin ? 1 : 0); gl.uniform1f(u.halo, 1); return u; };
      const seen = (p, r) => { const q = sub(p, M.eye), w = dot(q, M.fw); return w > -r && abs(dot(q, M.rt) - M.shift[0] * -0 ) - r < (w + r) * M.w / M.f * (1 + abs(M.shift[0])) && abs(dot(q, M.up)) - r < (w + r) / M.f * (1 + abs(M.shift[1])); };
      const fill = (m, rows, n) => { gl.bindBuffer(gl.ARRAY_BUFFER, m.each); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(rows), gl.DYNAMIC_DRAW); gl.bindVertexArray(m.vao); gl.drawElementsInstanced(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0, n); };
      // the cells: the same shapes many times, coarser the further away they are
      const groups = new Map(); for (const c of this.cells) { if (c.grow <= 0) continue; if (!seen(c.at, c.own ? 60 : 16 * c.size)) continue; const w = max(.1, dot(sub(c.at, M.eye), M.fw)), px = near * c.size / w, m = c.own ? c.own() : this.kind(c.kind, c.fine != null ? min(c.fine, thin ? 1 : 2) : px > (this.software ? 42 : thin ? 14 : 7) ? 1 : 0); if (!groups.has(m)) groups.set(m, []); groups.get(m).push(c); }
      const u = set(P.cell); for (const [m, list] of groups) { const rows = []; for (const c of list) rows.push(...c.at, c.size, ...c.quat, c.grow, c.faint, c.life, c.flash, c.charge, 0, 0, 0); const own = list[0].lit; gl.uniform1f(u.armed, own ? 1 : 0); if (own) gl.uniform4fv(u.arms, Float32Array.from({ length: 16 }, (_, i) => own[i] ?? -1)); fill(m, rows, list.length); }
      set(P.tube); const rows = [[], [], []]; for (const l of this.links) { if (l.grow <= 0) continue; for (const p of l.parts) { const mid = between(p.q[0], p.q[3], .5), r = len(sub(p.q[0], p.q[3])) * .7; if (!seen(mid, r)) continue; const w = max(.1, dot(sub(mid, M.eye), M.fw) - r), px = near * p.r / w; rows[px > (this.software ? 5 : thin ? 1.6 : .8) ? 0 : thin && px < 1.1 ? 2 : 1].push(...p.q[0], max(p.r, .34 * w / near), ...p.q[1], p.s0, ...p.q[2], p.s1, ...p.q[3], l.long, l.grow >= 1 ? 1e6 : l.grow * (l.long + 7), l.faint, l.pulse, l.glow, l.power, l.tail, .55, p.twig); } } rows.forEach((r, i) => { if (r.length) fill(this.tubes[i], r, r.length / 24); });
      // dust and lights
      gl.useProgram(P.dot.p); const d = P.dot.u; gl.uniformMatrix4fv(d.vp, false, M.vp); gl.uniform3fv(d.rt, M.rt); gl.uniform3fv(d.up, M.up); gl.uniform3fv(d.eye, M.eye); gl.uniform4f(d.air, M.d * .9, haze, .97, 0); gl.uniform3fv(d.teal, this.teal); gl.uniform3fv(d.skin, this.skin); gl.uniform1f(d.night, night ? 1 : 0); gl.uniform1f(d.flat_, thin ? 1 : 0); const spots = [], box = max(30, M.d * 1.6), wrap = (x, c) => x * box * 2 + box * 2 * round((c - x * box * 2) / (box * 2));
      for (const [x, y, z, s] of this.dust) { const p = [wrap(x, M.eye[0]), wrap(y, M.eye[1]), wrap(z, M.eye[2])], far = len(sub(p, M.eye)); spots.push(...p, (.05 + .13 * s * s) * box / 30, (night ? .34 : .4) * soft(1.6 - far / box * 1.6) * soft((far - 2) / 4), 1, 0, 0); }
      for (const l of this.lights) if (l.k > 0) spots.push(...l.at, l.r || 1.2, l.k, 0, 0, 0);
      // A growing axon is pointed, and a small light goes ahead of it.
      for (const l of this.links) if (l.grow > 0 && l.grow < 1) spots.push(...this.point_(l.line, min(l.long, l.grow * (l.long + 7)))[0], 1.2, .7 * soft((1 - l.grow) * 12), 0, 0, 0);
      if (thin) { for (const l of this.links) if (l.pulse >= 0 && l.pulse <= l.long && l.power > 0) spots.push(...this.point_(l.line, l.pulse)[0], 1.7, l.power * .9, 0, 0, 0); for (const c of this.cells) { const k = max(c.flash, c.charge * .5, c.life * .3) * c.grow; if (k > .03) spots.push(...c.at, 3.4 * c.size, k * .6, 0, 0, 0); } }
      gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE); gl.depthMask(false); gl.bindBuffer(gl.ARRAY_BUFFER, this.discs.each); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(spots), gl.DYNAMIC_DRAW); gl.bindVertexArray(this.discs.vao); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, spots.length / 8); gl.disable(gl.BLEND); gl.depthMask(true);
      if (!thin) {
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER, T[0].fb); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, T[1].fb); gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT, gl.NEAREST); gl.disable(gl.DEPTH_TEST); gl.bindVertexArray(this.none); const bind = (at, k, tx) => { gl.activeTexture(gl.TEXTURE0 + k); gl.bindTexture(gl.TEXTURE_2D, tx); gl.uniform1i(at, k); };
        const focus = u => { gl.uniform4f(u.lens, M.n, M.z, 0, 0); gl.uniform1f(u.focus, M.d); gl.uniform1f(u.blur, G.blur); }, D = P.down.u; gl.useProgram(P.down.p); focus(D); for (let k = 2; k < T.length; k++) { const a = T[k - 1], b = T[k]; gl.bindFramebuffer(gl.FRAMEBUFFER, b.fb); gl.viewport(0, 0, b.w, b.h); bind(D.x, 0, a.tx[0]); bind(D.y, 1, k > 2 ? a.tx[1] : null); bind(D.z, 2, k > 2 ? null : a.tx[1]); gl.uniform1f(D.first, k > 2 ? 0 : 1); gl.uniform2f(D.px, 1 / a.w, 1 / a.h); gl.drawArrays(gl.TRIANGLES, 0, 3); }
        gl.useProgram(P.last.p); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, W, H); const l = P.last.u; focus(l); [[l.x, T[1].tx[0]], [l.z, T[1].tx[1]], [l.a, T[2].tx[0]], [l.b, T[3].tx[0]], [l.c_, T[4].tx[0]], [l.ga, T[2].tx[1]], [l.gb, T[3].tx[1]], [l.gc, T[4].tx[1]], [l.gd, T[6].tx[1]]].forEach(([at, tx], k) => bind(at, k, tx)); gl.uniform3fv(l.teal, this.teal); gl.uniform1f(l.night, night ? 1 : 0); gl.uniform1f(l.clock, this.clock % 7); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.activeTexture(gl.TEXTURE0);
      }
      gl.bindVertexArray(null); for (const it of this.labels) { const p = it.place(); if (!p) { it.node.style.visibility = "hidden"; continue; } const [x, y, w] = this.project(p, M); it.node.style.visibility = w > 0 ? "" : "hidden"; it.node.style.transform = `translate(${x.toFixed(1)}px,${(y - it.up * near / max(.1, w)).toFixed(1)}px)`; it.node.style.setProperty("--far", (w / M.d).toFixed(3)); }
    }
    close() { this.closed = true; cancelAnimationFrame(this.due); clearTimeout(this.later); this.see.disconnect(); this.canvas.removeEventListener("webglcontextlost", this.lost); this.moves.clear(); const x = this.gl.getExtension("WEBGL_lose_context"); if (x) x.loseContext(); }
  };
  NL.World.glide = glide; NL.World.soft = soft;
})(globalThis.NL || (globalThis.NL = {}));
