// Neurons and networks as they look under a microscope. The voltage, the spikes, the wiring and the shape of a cell come from the
// simulation. Spines, the grain of the membrane, blood vessels and the fibres in the background are drawn to give the eye a sense of place.
"use strict";
(NL => {
  const V = NL.V3, PART = { SOMA: 1, AXON: 2, BASAL: 3, APICAL: 4, START: 5, SHEATH: 6, NODE: 7 };
  NL.PARTS = { 1: "soma", 2: "axon", 3: "dendrite", 4: "apical dendrite", 5: "start of the axon", 6: "myelinated axon", 7: "node of Ranvier" };
  NL.LIGHT = `uniform vec3 eye;
vec3 lin(vec3 c){return pow(c,vec3(2.2));}
float ggx(float nh,float r){float a=r*r,d=nh*nh*(a*a-1.)+1.;return a*a/(3.1416*d*d);}
vec3 lit(vec3 base,vec3 n,vec3 v,float wet,float thin){vec3 r=normalize(cross(vec3(0.,.02,1.),v)+vec3(1e-5,0,0)),u=cross(v,r);
 vec3 key=normalize(v*.42+u*.80-r*.62),fill=normalize(v*.5-u*.25+r*.8),rim=normalize(-v*.7+u*.5+r*.5);
 float nk=dot(n,key);vec3 wrap=vec3(.52,.30,.24)*thin;vec3 d=clamp((vec3(nk)+wrap)/(1.+wrap),0.,1.);float nv=max(dot(n,v),1e-3);
 vec3 c=base*(d*d*vec3(1.42,1.30,1.16)+max(dot(n,fill),0.)*vec3(.20,.27,.40)+mix(vec3(.035,.032,.045),vec3(.13,.15,.19),.5+.5*n.z));
 c+=base*vec3(1.,.55,.40)*pow(max(dot(v,-key),0.),3.)*thin*.5;
 vec3 h=normalize(key+v);float f=.035+.965*pow(1.-max(dot(h,v),0.),5.);c+=wet*ggx(max(dot(n,h),0.),.34)*f*max(nk,0.)*2.6;h=normalize(fill+v);c+=wet*ggx(max(dot(n,h),0.),.45)*.05*max(dot(n,fill),0.)*vec3(.6,.8,1.);
 c+=vec3(.42,.56,.74)*pow(1.-nv,3.2)*max(dot(n,rim)*.8+.35,0.)*.8;return c;}`;
  // What each group glows in: the same colours as in the charts.
  const HUE = NL.HUE = { a: [.08, .95, .80], b: [.42, .40, 1.], c: [1., .22, .36], d: [1., .62, .12] };
  const HUES = Object.values(HUE).flat();

  // -- the skin of a neuron ------------------------------------------------------------------------------
  // SHAPE is what the engine gives: x (points), r, up (parent), part, piece, path. The result is one triangle mesh with the
  // distance from the cell body in every vertex, so that voltage can run along it and the whole thing can grow.
  NL.skin = (shape, { sides = 9, sub = 3, spines = 1, keep = null, seed = 1 } = {}) => {
    const { x, r, up, part, path } = shape, n = x.length, piece = shape.piece || x.map(() => 0), kids = x.map(() => []), lots = NL.lots(seed * 7 + 3);
    for (let i = 0; i < n; i++) if (up[i] >= 0 && (!keep || keep(i))) kids[up[i]].push(i);
    const root = up.findIndex(p => p < 0), R = r[root], data = [], index = [], wide = 12; let count = 0;
    const vertex = (c, m, rad, late, pc, pt, bump) => { data.push(c[0], c[1], c[2], m[0], m[1], m[2], rad, late, pc, pt, bump, 0); return count++; };
    const extra = [];           // spines and boutons
    // Every branch from fork to fork is one smooth tube.
    const chain = (from, first) => { const c = [from, first]; let i = first; while (kids[i].length === 1) { i = kids[i][0]; c.push(i); } return c; };
    const starts = []; const walk = [[root, null]];
    while (walk.length) { const [i] = walk.pop(); for (const k of kids[i]) { const c = chain(i, k); starts.push(c); walk.push([c[c.length - 1], null]); } }
    const fat = (i, t) => part[i] === PART.SHEATH ? 1.85 : part[i] === PART.NODE ? .95 : 1;
    for (const c of starts) {
      const P = c.map(i => x[i]), stem = c[0] === root, line = [];
      for (let k = 0; k + 1 < c.length; k++) {
        const a = P[Math.max(0, k - 1)], b = P[k], d = P[k + 1], e = P[Math.min(P.length - 1, k + 2)], i = c[k], j = c[k + 1], far = V.len(V.sub(d, b)), m = part[j] === PART.SHEATH ? Math.max(sub, 8) : sub;
        for (let s = 0; s < m; s++) {
          const t = s / m, t2 = t * t, t3 = t2 * t, p = [0, 1, 2].map(q => .5 * (2 * b[q] + (d[q] - a[q]) * t + (2 * a[q] - 5 * b[q] + 4 * d[q] - e[q]) * t2 + (3 * b[q] - a[q] - 3 * d[q] + e[q]) * t3));
          let rad = i === root ? r[j] : r[i] + (r[j] - r[i]) * t;
          const pt = i === root ? part[j] : t < .5 ? part[i] : part[j];
          if (stem) rad *= 1 + .9 * Math.exp(-Math.max(0, path[i] + far * t - R * .8) / (R * .7));          // the flare where it leaves the cell body
          if (part[j] === PART.SHEATH) rad *= .95 + .95 * Math.min(1, Math.min(part[i] === PART.SHEATH ? 9 : t, part[c[k + 2]] === PART.SHEATH ? 9 : 1 - t) * 6);
          else if (part[j] === PART.AXON) rad *= 1 + .35 * Math.max(0, Math.sin((path[i] + far * t) * .35 + i)) ** 4;
          line.push([p, rad, path[i] + far * t, t < .5 && i !== root ? piece[i] : piece[j], part[j] === PART.SHEATH && t > .03 && t < .97 ? PART.SHEATH : pt === PART.SOMA ? part[j] : pt, j]);
        }
      }
      const z = c[c.length - 1]; line.push([x[z], r[z] * (kids[z].length ? 1 : .55), path[z], piece[z], part[z], z]);
      // Little irregularities: nothing that grows is straight.
      for (let k = 2; k < line.length - 1; k++) { const q = line[k], w = Math.min(.8, q[1] * .5) / (1 + q[1] * .35); q[0] = q[0].map(v => v + (lots() - .5) * w); if (q[4] !== PART.SHEATH) q[1] *= 1 + (lots() - .5) * .2 / (1 + q[1] * .8); }
      let T = V.unit(V.sub(line[1][0], line[0][0])), N = V.unit(V.cross(T, Math.abs(T[2]) < .9 ? [0, 0, 1] : [1, 0, 0])), last = null;
      line.forEach(([p, rad, late, pc, pt, j], k) => {
        const t = V.unit(V.sub(line[Math.min(line.length - 1, k + 1)][0], line[Math.max(0, k - 1)][0])); N = V.unit(V.sub(N, V.mul(t, V.dot(N, t)))); const B = V.cross(t, N), ring = [];
        for (let s = 0; s < sides; s++) { const a = 2 * Math.PI * s / sides, m = V.add(V.mul(N, Math.cos(a)), B, Math.sin(a)); ring.push(vertex(p, m, rad, late, pc, pt, 0)); }
        if (last) for (let s = 0; s < sides; s++) { const q = (s + 1) % sides; index.push(last[s], last[q], ring[s], last[q], ring[q], ring[s]); }
        last = ring;
        if (spines && k) {
          const [o, , before] = line[k - 1], far = V.len(V.sub(p, o)), some = pt === PART.APICAL || pt === PART.BASAL ? (late > R * 2.2 ? .62 * spines : 0) : pt === PART.AXON ? .045 * Math.min(1, spines * 1.4) : 0;
          let m = far * some; m = Math.floor(m) + (lots() < m % 1 ? 1 : 0);
          for (let s = 0; s < m; s++) { const u = lots(), a = lots() * 6.2832, dir = V.add(V.mul(N, Math.cos(a)), B, Math.sin(a)), knob = pt === PART.AXON; extra.push(...V.add(V.mix(o, p, u), dir, knob ? 0 : rad * .8), ...V.unit(V.add(dir, t, (lots() - .5) * .9)), knob ? .8 + lots() * .5 : .45 + lots() ** 2 * .75, before + far * u, pc, knob ? 2 : lots() < .22 ? 1 : 0); }
        }
      });
      const tip = vertex(V.add(line[line.length - 1][0], T, 0), V.unit(V.sub(line[line.length - 1][0], line[Math.max(0, line.length - 2)][0])), line[line.length - 1][1] * .8, line[line.length - 1][2], line[line.length - 1][3], line[line.length - 1][4], 0);
      for (let s = 0; s < sides; s++) index.push(last[s], last[(s + 1) % sides], tip);
    }
    // The cell body: a ball that is drawn out towards everything that grows from it.
    const stems = starts.filter(c => c[0] === root).map(c => { const at = x[c[Math.min(2, c.length - 1)]]; return [V.unit(V.sub(at, x[root])), r[c[1]]]; }), rows = sides > 6 ? 30 : 8, cols = sides > 6 ? 44 : 10, ball = [];
    const reach = d => { let k = 1 + .05 * Math.sin(d[0] * 3 + seed) * Math.cos(d[1] * 2.4); for (const [m, w] of stems) { const c = V.dot(d, m), narrow = Math.min(.95, w / R); k += (.25 + .5 * narrow) * Math.exp((c - 1) / (.045 + narrow * narrow * .22)); } return Math.min(k, 1.95) * .96; };
    for (let i = 0; i <= rows; i++) for (let j = 0; j <= cols; j++) { const a = Math.PI * i / rows, b = 2 * Math.PI * j / cols, d = [Math.sin(a) * Math.cos(b), Math.sin(a) * Math.sin(b), Math.cos(a)]; ball.push(V.mul(d, reach(d) * R)); }
    const at = (i, j) => ball[Math.max(0, Math.min(rows, i)) * (cols + 1) + ((j % cols) + cols) % cols], base = count;
    for (let i = 0; i <= rows; i++) for (let j = 0; j <= cols; j++) {
      const p = at(i, j), a = Math.PI * i / rows, b = 2 * Math.PI * j / cols; let m = V.cross(V.sub(at(i + 1, j), at(i - 1, j)), V.sub(at(i, j + 1), at(i, j - 1)));
      m = i === 0 || i === rows ? [0, 0, i ? -1 : 1] : V.unit(m); vertex(V.add(x[root], p), m, 0, 0, piece[root], PART.SOMA, 0);
      if (i && j) { const q = base + i * (cols + 1) + j; index.push(q - cols - 2, q - 1, q - cols - 1, q - cols - 1, q - 1, q); }
    }
    let longest = 0; for (let i = 0; i < n; i++) longest = Math.max(longest, path[i]);
    return { data: new Float32Array(data), index: new Uint32Array(index), extra: new Float32Array(extra), longest, triangles: index.length / 3 };
  };

  // A small thing turned on a lathe: a spine with its neck and head, a bouton, a grain.
  const lathe = (profile, sides) => {
    const data = [], index = [];
    profile.forEach(([r, z], k) => { const a = profile[Math.max(0, k - 1)], b = profile[Math.min(profile.length - 1, k + 1)], l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, nr = (b[1] - a[1]) / l, nz = -(b[0] - a[0]) / l; for (let s = 0; s <= sides; s++) { const t = 2 * Math.PI * s / sides; data.push(r * Math.cos(t), r * Math.sin(t), z, nr * Math.cos(t), nr * Math.sin(t), nz); if (k && s) { const q = k * (sides + 1) + s; index.push(q - sides - 2, q - sides - 1, q - 1, q - sides - 1, q, q - 1); } } });
    return [new Float32Array(data), new Uint32Array(index)];
  };
  NL.lathe = lathe;
  const ball = NL.ballOf = (rows, sides) => lathe(Array.from({ length: rows + 1 }, (_, i) => [Math.sin(Math.PI * i / rows), -Math.cos(Math.PI * i / rows)]), sides);
  const SPINE = lathe([[.16, -.2], [.13, .3], [.12, .8], [.17, 1.0], [.38, 1.15], [.50, 1.38], [.46, 1.62], [.28, 1.80], [0, 1.88]], 7), STUB = lathe([[.24, -.2], [.26, .2], [.44, .45], [.52, .75], [.40, 1.02], [0, 1.12]], 7), KNOB = ball(6, 8);

  // -- the picture ---------------------------------------------------------------------------------------
  // Activity goes in as numbers from about -0.3 (held down) over 0 (rest) to 1 (the top of a spike).
  const WHERE = `uniform mat4 vp;uniform float px;uniform sampler2D now;uniform float mode,head,rows;uniform vec4 hues[4];
layout(location=4)in vec4 place;layout(location=5)in vec4 who;
float cell(float who_,float late){float y=mod(head-late+rows*4.,rows),k=floor(y);int c=int(who_+.5);float a=texelFetch(now,ivec2(c,int(k)),0).r,b=texelFetch(now,ivec2(c,int(mod(k+1.,rows))),0).r;return mix(a,b,y-k);}
float lively(float piece,float late){if(mode<.5)return texelFetch(now,ivec2(int(piece+.5),0),0).r;return cell(who.x,late);}
vec3 spun(vec3 p){float c=cos(place.w),s=sin(place.w);return vec3(p.x*c-p.y*s,p.x*s+p.y*c,p.z);}`;
  const MATTER = `${NL.LIGHT}${NL.NOISE}
vec3 matter(vec3 O,vec3 N,vec3 W,float A,float part,float hue,float mark,vec3 tint,float grain,float dim){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;float d=length(eye-W),fine=clamp(1.-d*grain/900.,0.,1.);
 vec3 g=g3(O*.9)*.45+g3(O*2.7)*.35*fine;bool sheath=part>5.5&&part<6.5;n=normalize(n-(g-dot(g,n)*n)*(sheath?.35:1.1)*(.35+.65*fine));
 float spot=n3(O*.55)*.6+n3(O*1.9)*.4;vec3 base=mix(vec3(.50,.33,.30),vec3(.90,.72,.62),spot);if(part>1.5&&part<2.5)base=mix(base,vec3(.80,.76,.70),.5);if(sheath)base=mix(vec3(.80,.76,.66),vec3(.97,.94,.86),spot);
 base=lin(mix(base,tint,.30));vec3 c=lit(base,n,v,sheath?1.5:1.,1.);
 float up=clamp(A,0.,1.4),down=clamp(-A*2.6,0.,1.);if(sheath)up*=.16;vec3 h=hues_[int(hue+.5)];
 float edge=pow(1.-max(dot(n,v),0.),1.6);c*=1.-.55*down;c+=lin(vec3(.30,.34,.95))*down*(.05+.35*edge);
 vec3 glow=lin(h)*(up*.42+up*up*1.05)*(.16+1.25*edge+.55*spot*spot)+mix(lin(h),vec3(1.),.6)*pow(up,6.)*(.10+.55*edge);c=mix(c,c*lin(mix(h,vec3(1.),.35))*1.5,min(up,1.)*.6)+glow*1.35;
 c+=mark*vec3(.9,.95,1.)*(.05+edge*.9);return c*dim;}`.replace("vec3 matter", "uniform vec3 hues_[4];\nvec3 matter");

  NL.Neurons3D = class extends NL.Lens {
    constructor(canvas) {
      super(canvas); const gl = this.gl;
      this.solid = this.program(`layout(location=0)in vec3 c;layout(location=1)in vec3 n;layout(location=2)in vec4 a;layout(location=3)in vec2 e;${WHERE}uniform vec3 eye;uniform float speed,longest,chosen;out vec3 O,N,W;out float A,H,M;flat out float Q;
void main(){float s=who.y,g=who.w*(longest+40.),R=a.x;vec3 P=spun(c)*s+place.xyz;float d=distance(eye,P);float alive=a.y<=0.?smoothstep(0.,.12,who.w):smoothstep(g,g-min(30.,g*.3+1.),a.y);R*=alive;if(R>0.||a.x>0.)R=max(R*s*(1.+smoothstep(500.,2600.,d)*.7),alive>0.?px*d*.8:0.);
 vec3 m=spun(n);W=P+m*R;if(a.x==0.)W=place.xyz+(P-place.xyz)*alive;O=c*1.+n*a.x+who.x*3.7;N=m;Q=a.w;A=lively(a.z,a.y*speed);H=who.z;M=(chosen>=0.&&abs(chosen-who.x)<.5)?1.:0.;gl_Position=vp*vec4(W,1.);}`,
      `in vec3 O,N,W;in float A,H,M;flat in float Q;uniform vec3 tint[4];uniform float dim;out vec4 o;${MATTER}void main(){o=vec4(matter(O,N,W,A,Q,H,M,tint[int(H+.5)],1.,dim),1.);}`);
      this.bits = this.program(`layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in vec4 b0;layout(location=3)in vec4 b1;layout(location=6)in vec2 b2;${WHERE.replace("layout(location=4)in vec4 place;layout(location=5)in vec4 who;", "uniform vec4 place,who;")}uniform vec3 eye;uniform float speed,longest,kind,swell;out vec3 O,N,W;out float A,H;
void main(){vec3 d=normalize(vec3(b0.w,b1.xy)),r=normalize(cross(d,abs(d.z)<.9?vec3(0,0,1):vec3(1,0,0))),u=cross(d,r);float g=who.w*(longest+40.),k=b1.z*who.y*smoothstep(g,g-40.,b1.w)*(abs(b2.y-kind)<.5?1.:0.);vec3 q=p*k*(kind>1.5?1.5:1.35);
 vec3 P=spun(b0.xyz+r*q.x+u*q.y+d*q.z);W=P*1.+place.xyz;N=spun(r*n.x+u*n.y+d*n.z);O=b0.xyz+p;A=lively(b2.x,b1.w*speed);H=who.z;gl_Position=vp*vec4(W,1.);if(k<=0.)gl_Position=vec4(2.,2.,2.,1.);}`,
      `in vec3 O,N,W;in float A,H;uniform vec3 tint[4];out vec4 o;${MATTER}void main(){o=vec4(matter(O*2.,N,W,A*.9,3.,H,0.,tint[int(H+.5)],1.,1.),1.);}`);
      // Fibres between cells: thin tubes along a curve, with the spikes of the sender running along them.
      this.fibre = this.program(`layout(location=0)in vec2 s;layout(location=1)in vec3 a;layout(location=2)in vec3 b;layout(location=3)in vec3 c;layout(location=4)in vec3 d;layout(location=5)in vec4 k;layout(location=6)in vec3 z;uniform mat4 vp;uniform float px,head,rows,grow,chosen;uniform vec3 eye;uniform sampler2D now;out vec3 N,W,O;out float A,H,M;
float cell(float w,float late){float y=mod(head-late+rows*4.,rows),q=floor(y);int c=int(w+.5);return mix(texelFetch(now,ivec2(c,int(q)),0).r,texelFetch(now,ivec2(c,int(mod(q+1.,rows))),0).r,y-q);}
vec3 at(float t){float u=1.-t;return a*u*u*u+3.*b*u*u*t+3.*c*u*t*t+d*t*t*t;}
void main(){float t=min(s.x,grow);vec3 p=at(t),q=normalize(at(t+.01)-at(t-.01)),r=normalize(cross(q,abs(q.z)<.9?vec3(0,0,1):vec3(1,0,0))),u=cross(q,r);float far=distance(eye,p);float w=z.x*(1.+z.y*smoothstep(.93,1.,t)*2.4*sqrt(max(0.,1.-pow((t-.985)/.055,2.))));w*=s.x>grow?0.:1.;w=max(w,px*far*.45*step(.0001,w));vec3 m=r*cos(s.y)+u*sin(s.y);N=m;W=p+m*w;O=p+m*w;A=cell(k.x,t*k.z);H=k.w;M=chosen<0.?0.:(abs(chosen-k.x)<.5?.6:0.);gl_Position=vp*vec4(W,1.);}`,
      `in vec3 N,W,O;in float A,H,M;uniform vec3 tint[4];uniform float dim;out vec4 o;${MATTER}void main(){o=vec4(matter(O,N,W,max(A,0.),2.,H,M,tint[int(H+.5)],1.,dim),1.);}`);
      // The surroundings: other cells' fibres, a small vessel and what flows in it.
      this.around = this.program(`layout(location=0)in vec3 c;layout(location=1)in vec3 n;layout(location=2)in vec2 a;uniform mat4 vp;uniform vec3 eye;uniform float px,focus;out vec3 N,W;out float K;void main(){float d=distance(eye,c);W=c+n*max(a.x,px*d*.5)*smoothstep(.72,.98,d/focus);N=n;K=a.y;gl_Position=vp*vec4(W,1.);}`,
      `in vec3 N,W;in float K;uniform float glass;out vec4 o;${NL.LIGHT}${NL.NOISE}void main(){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;if(glass>.5){float e=pow(1.-max(dot(n,v),0.),2.2);vec3 c=lin(vec3(.80,.34,.32))*(.10+e*.8)+vec3(.9)*pow(max(dot(reflect(-v,n),normalize(vec3(-.4,.2,.9))),0.),40.)*.25;o=vec4(c*.55,.10+e*.35);return;}n=normalize(n-g3(W*.5)*.5);vec3 c=lit(lin(vec3(.40,.36,.36)*(.7+.5*K)),n,v,.4,1.)*.42;o=vec4(c,1.);}`);
      this.blood = this.program(`layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in vec4 s;uniform mat4 vp;uniform vec3 path[8];uniform float t;out vec3 N,W;vec3 at(float u){u=u*5.;float i=floor(u),f=u-i;int k=int(i);vec3 a=path[k],b=path[k+1],c=path[k+2],d=path[k+3];return ((-f*f*f+3.*f*f-3.*f+1.)*a+(3.*f*f*f-6.*f*f+4.)*b+(-3.*f*f*f+3.*f*f+3.*f+1.)*c+f*f*f*d)/6.;}
void main(){float u=fract(s.x+t*.045);float a=s.y+t*s.z*.8,b=s.z*3.+t*.3;mat3 m=mat3(cos(a),sin(a),0.,-sin(a),cos(a),0.,0.,0.,1.)*mat3(1.,0.,0.,0.,cos(b),sin(b),0.,-sin(b),cos(b));vec3 q=p*3.9;float r=length(p.xy);q.z*=.34+.40*smoothstep(.1,.75,r);W=at(u)+m*q+vec3(sin(s.w*9.),cos(s.w*7.),sin(s.w*5.))*2.6;N=m*n;gl_Position=vp*vec4(W,1.);}`,
      `in vec3 N,W;out vec4 o;${NL.LIGHT}void main(){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;o=vec4(lit(lin(vec3(.74,.13,.11)),n,v,.9,1.)*.9,1.);}`);
      // Instruments made of glass and metal.
      this.tool = this.program(`layout(location=0)in vec3 p;layout(location=1)in vec3 n;uniform mat4 vp;uniform mat3 turn;uniform vec3 tip;uniform vec3 size;out vec3 N,W;out float Z;void main(){W=tip+turn*(p*size);N=normalize(turn*(n/size));Z=p.z;gl_Position=vp*vec4(W,1.);}`,
      `in vec3 N,W;in float Z;uniform float glass,live;uniform vec3 hue;out vec4 o;${NL.LIGHT}void main(){vec3 v=normalize(eye-W),n=normalize(N);if(dot(n,v)<0.)n=-n;if(glass<.5){o=vec4(lit(lin(vec3(.62,.64,.67)),n,v,2.2,0.)+lin(hue)*live*smoothstep(.10,0.,Z)*2.,1.);return;}float e=pow(1.-max(dot(n,v),0.),2.6);vec3 c=vec3(.60,.78,.95)*(.04+e*.75)+vec3(1.)*pow(max(dot(reflect(-v,n),normalize(vec3(-.4,.2,.9))),0.),60.)*.8+lin(hue)*live*(.16+.9*smoothstep(.35,0.,Z));o=vec4(c*.6,.05+e*.35);}`);
      this.spineMesh = null; this.now_ = null; this.things = []; this.fibres = null; this.grown = 1; this.target = 1; this.speed = 1 / 300; this.mode = 0; this.rows = 256; this.head = 0; this.chosen = -1; this.surround = true; this.dim = 1; this.tools = []; this.live = 1;
      this.tint = [[.86, .74, .66], [.62, .62, .74], [.80, .62, .62], [.80, .72, .56]].flat();
      const cone = lathe([[.012, 0], [.02, .06], [.05, .25], [.13, .6], [.24, 1], [.24, 3]], 28); this.cone = this.mesh(this.weave(...cone), [3, 3], cone[1]);
      const pin = lathe([[0, 0], [.05, .05], [.08, .12], [.08, 3]], 14); this.pin = this.mesh(this.weave(...pin), [3, 3], pin[1]);
    }
    weave(a) { return a; }

    // -- what is in the picture ------------------------------------------------------------------------------
    clear() { for (const t of this.things) { this.drop(t.mesh); (t.bits || []).forEach(b => this.drop(b)); } this.things = []; if (this.fibres) this.drop(this.fibres.mesh); this.fibres = null; this.tools = []; if (this.world) { this.drop(this.world.fibres); this.drop(this.world.tube); this.drop(this.world.cells); this.world = null; } }
    // Several cells of one shape: PLACES is a list of [x, y, z, turn], FROM the number of the first of them.
    cells(shape, places, { from = 0, hue = 0, detail = 2, scale = 1, seed = 1 } = {}) {
      const thin = Math.max(...shape.r) * .5, opts = detail >= 2 ? { sides: 10, sub: 3, spines: 1 } : detail === 1 ? { sides: 5, sub: 1, spines: 0, keep: i => shape.part[i] !== PART.AXON || shape.path[i] < 250 } : { sides: 4, sub: 1, spines: 0, keep: i => shape.path[i] < 120 && shape.r[i] > .5 };
      const skin = NL.skin(shape, { ...opts, seed }), each = new Float32Array(places.length * 8);
      places.forEach((p, k) => each.set([p[0], p[1], p[2], p[3] || 0, from + k, scale, hue, 1], k * 8));
      const t = { shape, skin, places, from, hue, scale, each, count: places.length, longest: skin.longest, mesh: this.mesh(skin.data, [3, 3, 4, 2], skin.index, { data: each, parts: [4, 4] }), detail };
      if (detail >= 2 && skin.extra.length) t.bits = [SPINE, STUB, KNOB].map(([d, i]) => this.mesh(d, [3, 3], i, { data: skin.extra, parts: [4, 4, 2] }));
      if (t.bits) this.reindex(t.bits); this.things.push(t); return t;
    }
    // The spine shader wants its instance numbers at 2, 3 and 6, so that 4 and 5 can stay where they are.
    reindex(list) { const gl = this.gl; for (const m of list) { gl.bindVertexArray(m.vao); gl.bindBuffer(gl.ARRAY_BUFFER, m.each); gl.disableVertexAttribArray(4); gl.enableVertexAttribArray(6); gl.vertexAttribPointer(6, 2, gl.FLOAT, false, 40, 32); gl.vertexAttribDivisor(6, 1); } gl.bindVertexArray(null); }
    // Curves from cell to cell: rows of {from (number), a, b, c, d (points), delay (ms), hue, r, knob}.
    wires(rows, { sides = 7, steps = 40 } = {}) {
      if (this.fibres) { this.drop(this.fibres.mesh); this.fibres = null; } if (!rows.length) return;
      const data = [], index = [], each = []; for (let i = 0; i <= steps; i++) for (let s = 0; s < sides; s++) { data.push(i / steps, 2 * Math.PI * s / sides); if (i) { const q = i * sides + s, p = i * sides + (s + 1) % sides; index.push(q - sides, p - sides, q, p - sides, p, q); } }
      for (const w of rows) each.push(...w.a, ...w.b, ...w.c, ...w.d, w.from, w.to ?? 0, w.delay, w.hue || 0, w.r || .7, w.knob ?? 1, 0);
      this.fibres = { rows, mesh: this.mesh(new Float32Array(data), [2], new Uint32Array(index), { data: new Float32Array(each), parts: [3, 3, 3, 3, 4, 3] }) };
    }
    // Fibres that pass by and a capillary with red cells: only for the eye.
    scenery(size, centre = [0, 0, 0], seed = 4) {
      const lots = NL.lots(seed), tube = (points, rad, sides, k) => { const data = [], index = [], L = points.length; let N = null; points.forEach((p, i) => { const t = V.unit(V.sub(points[Math.min(L - 1, i + 1)], points[Math.max(0, i - 1)])); N = V.unit(V.sub(N || [t[1], -t[0], .3], V.mul(t, V.dot(N || [t[1], -t[0], .3], t)))); const B = V.cross(t, N); for (let s = 0; s < sides; s++) { const a = 2 * Math.PI * s / sides, m = V.add(V.mul(N, Math.cos(a)), B, Math.sin(a)); data.push(...p, ...m, rad * (.8 + .4 * Math.sin(i * .9 + k * 9) ** 2), k); if (i) { const q = (s + 1) % sides; index.push((i - 1) * sides + s, (i - 1) * sides + q, i * sides + s, (i - 1) * sides + q, i * sides + q, i * sides + s); } } }); return [data, index]; };
      const all = [], ix = []; let base = 0;
      for (let k = 0; k < 130; k++) {
        const far = size * (.55 + lots() * 1.3), a = lots() * 6.2832, start = [centre[0] + Math.cos(a) * far, centre[1] + Math.sin(a) * far, centre[2] + (lots() - .5) * size * 1.5]; let d = V.unit([lots() - .5, lots() - .5, (lots() - .5) * 1.8]); const pts = [start];
        for (let i = 0; i < 26; i++) { d = V.unit(V.add(d, [lots() - .5, lots() - .5, lots() - .5], .42)); pts.push(V.add(pts[pts.length - 1], d, size * .055)); }
        const [q, w] = tube(pts, size * (.0007 + lots() ** 3 * .0035), 5, lots()); all.push(...q); w.forEach(i => ix.push(i + base)); base += pts.length * 5;
      }
      const path = Array.from({ length: 8 }, (_, i) => [centre[0] + size * (.50 + .10 * Math.sin(i * 1.7)), centre[1] - size * (.42 - .13 * Math.cos(i * 1.3)), centre[2] + size * (i - 3.5) * .34]), at = u => { u = u * 5; const i = Math.min(4, Math.floor(u)), f = u - i, w = [(1 - f) ** 3, 3 * f ** 3 - 6 * f * f + 4, -3 * f ** 3 + 3 * f * f + 3 * f + 1, f ** 3]; return [0, 1, 2].map(k => w.reduce((s, x, j) => s + x * path[i + j][k], 0) / 6); };
      const [vd, vi] = tube(Array.from({ length: 90 }, (_, i) => at(i / 89.01)), 8.5, 26, .5); const [bd, bi] = ball(9, 16), some = []; for (let i = 0; i < 90; i++) some.push((i + lots() * .8) / 90, lots() * 6.28, lots() * 2 - 1, lots() * 10);
      this.world = { fibres: this.mesh(new Float32Array(all), [3, 3, 2], new Uint32Array(ix)), tube: this.mesh(new Float32Array(vd), [3, 3, 2], new Uint32Array(vi)), cells: this.mesh(bd, [3, 3], bi, { data: new Float32Array(some), parts: [4] }), path: path.flat() };
    }
    pipette(tip, { dir = [-.55, -.35, .76], hue = HUE.d, kind = "glass", size = 1 } = {}) { const t = { tip, dir: V.unit(dir), hue, kind, size, live: 0 }; this.tools.push(t); return t; }

    // -- activity ----------------------------------------------------------------------------------------------
    texture(w, h) { const gl = this.gl; if (this.now_) gl.deleteTexture(this.now_); this.now_ = gl.createTexture(); this.wide = w; this.rows = h; gl.bindTexture(gl.TEXTURE_2D, this.now_); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.R32F, w, h); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST); this.last_ = new Float32Array(w); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, w, h, gl.RED, gl.FLOAT, new Float32Array(w * h)); }
    // One number for each piece of one cell.
    pieces(values) { if (!this.now_ || this.wide !== values.length || this.rows !== 1) this.texture(values.length, 1); this.mode = 0; this.put(values, 0); }
    // One number for each of N cells, again and again: a row for every STEP ms.
    begin_(n, step) { this.mode = 1; this.step = step; this.texture(Math.max(1, n), 256); this.head = 0; }
    remember(values) { this.head = (this.head + 1) % this.rows; this.put(values, this.head); }
    put(values, row) { const gl = this.gl; gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.now_); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, row, values.length, 1, gl.RED, gl.FLOAT, values); this.last_ = values; }

    // -- drawing -----------------------------------------------------------------------------------------------
    // Looks at everything there is.
    frame(margin = 1, extra = {}) {
      const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
      for (const t of this.things) { const L = [1e9, 1e9, 1e9], H = [-1e9, -1e9, -1e9]; t.shape.x.forEach((p, i) => { if (t.shape.path[i] > t.longest * Math.max(.05, this.target)) return; for (let k = 0; k < 3; k++) { L[k] = Math.min(L[k], p[k]); H[k] = Math.max(H[k], p[k]); } }); for (const p of t.places) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], p[k] + L[k] * t.scale); hi[k] = Math.max(hi[k], p[k] + H[k] * t.scale); } }
      if (lo[0] > hi[0]) return; const c = V.mul(V.add(lo, hi), .5), w = this.canvas.clientWidth / Math.max(1, this.canvas.clientHeight), tall = hi[2] - lo[2], broad = Math.max(hi[0] - lo[0], hi[1] - lo[1]); this.centre = c; this.span = Math.max(tall, broad);
      const goal = { x: c[0], y: c[1], z: c[2], dist: Math.max(40, Math.max(tall, broad * Math.min(1, w) / Math.max(.2, w) * (w < 1 ? w : 1)) * 1.78 * margin), ...extra }; return goal;
    }
    show_(goal, jump) { if (!goal) return; if (jump) { this.goal = null; Object.assign(this.view, goal); Object.assign(this.now, goal); } else this.look(goal); }
    draw(dt) {
      if (!this.now_) return; const gl = this.gl, M = this.begin(dt); if (!M) return; const calm = NL.calm && NL.calm.matches;
      this.grown += (this.target - this.grown) * (calm ? 1 : 1 - Math.exp(-dt * 1.9)); const px = 2 / M.f / Math.max(1, this.canvas.height);
      const set = u => { gl.uniformMatrix4fv(u.vp, false, M.vp); if (u.eye) gl.uniform3fv(u.eye, M.eye); if (u.px) gl.uniform1f(u.px, px); if (u.now) { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.now_); gl.uniform1i(u.now, 0); } if (u.mode) gl.uniform1f(u.mode, this.mode); if (u.head) gl.uniform1f(u.head, this.head); if (u.rows) gl.uniform1f(u.rows, this.rows); if (u.hues_) gl.uniform3fv(u.hues_, HUES); if (u.tint) gl.uniform3fv(u.tint, this.tint); if (u.chosen) gl.uniform1f(u.chosen, this.chosen); if (u.dim) gl.uniform1f(u.dim, this.dim); };
      const s = this.solid; gl.useProgram(s.p); set(s.u); gl.uniform1f(s.u.speed, this.mode ? this.speed / this.step : 0);
      for (const t of this.things) { if (t.grownAt !== this.grown || t.dirty) { for (let k = 0; k < t.count; k++) t.each[k * 8 + 7] = t.grow ? t.grow[k] : this.grown; gl.bindBuffer(gl.ARRAY_BUFFER, t.mesh.each); gl.bufferSubData(gl.ARRAY_BUFFER, 0, t.each); t.grownAt = this.grown; t.dirty = false; } gl.uniform1f(s.u.longest, t.longest); this.paint(t.mesh, t.count); }
      if (this.fibres) { const f = this.fibre; gl.useProgram(f.p); set(f.u); gl.uniform1f(f.u.grow, Math.min(1, Math.max(0, this.grown * 1.6 - .4) + (this.grown > .98 ? 1 : 0))); this.paint(this.fibres.mesh); }
      const b = this.bits; let on = false;
      for (const t of this.things) if (t.bits && t.count <= 12) { if (!on) { gl.useProgram(b.p); set(b.u); gl.uniform1f(b.u.speed, this.mode ? this.speed / this.step : 0); on = true; } gl.uniform1f(b.u.longest, t.longest); const near = M.d < 2600; if (near) for (let k = 0; k < t.count; k++) { gl.uniform4fv(b.u.place, t.each.subarray(k * 8, k * 8 + 4)); gl.uniform4fv(b.u.who, t.each.subarray(k * 8 + 4, k * 8 + 8)); t.bits.forEach((m, i) => { gl.uniform1f(b.u.kind, i); this.paint(m); }); } }
      if (this.world && this.surround) {
        const a = this.around; gl.useProgram(a.p); set(a.u); gl.uniform1f(a.u.glass, 0); gl.uniform1f(a.u.focus, M.d); this.paint(this.world.fibres);
        const r = this.blood; gl.useProgram(r.p); gl.uniformMatrix4fv(r.u.vp, false, M.vp); gl.uniform3fv(r.u.eye, M.eye); gl.uniform3fv(r.u.path, this.world.path); gl.uniform1f(r.u.t, calm ? 0 : this.clock); this.paint(this.world.cells);
      }
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
      if (this.world && this.surround) { const a = this.around; gl.useProgram(a.p); gl.uniform1f(a.u.glass, 1); gl.uniform1f(a.u.focus, 1); this.paint(this.world.tube); }
      if (this.tools.length) { const t = this.tool; gl.useProgram(t.p); gl.uniformMatrix4fv(t.u.vp, false, M.vp); gl.uniform3fv(t.u.eye, M.eye); for (const q of this.tools) { const d = q.dir, r = V.unit(V.cross(d, Math.abs(d[2]) < .9 ? [0, 0, 1] : [1, 0, 0])), u = V.cross(d, r), k = q.kind === "glass" ? Math.min(260, M.d * .22) * q.size : Math.min(300, M.d * .3) * q.size; gl.depthMask(q.kind !== "glass"); gl.uniformMatrix3fv(t.u.turn, false, new Float32Array([...r, ...u, ...d])); gl.uniform3fv(t.u.tip, q.tip); gl.uniform3f(t.u.size, k * .42, k * .42, k); gl.uniform1f(t.u.glass, q.kind === "glass" ? 1 : 0); gl.uniform1f(t.u.live, q.live); gl.uniform3fv(t.u.hue, q.hue); this.paint(q.kind === "glass" ? this.cone : this.pin); } }
      gl.depthMask(true); gl.disable(gl.BLEND);
      this.end({ reach: Math.max(3, Math.min(26, M.d * .022)), bloom: .10, depth: M.d * 2.1 });
    }
    // The place nearest to a point of the canvas: which cell, and which point of its shape.
    pick(x, y, near = 16) {
      let best = null, top = near; this.shot || this.camera();
      for (const t of this.things) t.places.forEach((p, k) => {
        if (t.count > 12) { const q = this.project([p[0], p[1], p[2]]), d = Math.hypot(q[0] - x, q[1] - y); if (d < top) { top = d; best = { thing: t, cell: t.from + k, point: 0, at: p }; } return; }
        const c = Math.cos(p[3] || 0), s = Math.sin(p[3] || 0); t.shape.x.forEach((o, i) => { if (t.shape.path[i] > this.grown * (t.longest + 40)) return; const w = [p[0] + (o[0] * c - o[1] * s) * t.scale, p[1] + (o[0] * s + o[1] * c) * t.scale, p[2] + o[2] * t.scale], q = this.project(w), wide = t.shape.part[i] === 1 ? t.shape.r[i] * this.canvas.clientHeight / (2 * .309 * q[2]) : 0, d = Math.max(0, Math.hypot(q[0] - x, q[1] - y) - wide); if (d < top) { top = d; best = { thing: t, cell: t.from + k, point: i, at: w }; } });
      });
      return best;
    }
    // How many micrometres one pixel is wide, where the camera looks.
    get micron() { return 2 * .3093 * this.now.dist / Math.max(1, this.canvas.clientHeight); }
  };

  // Where the cells of a network stand: a few stand apart, many make a sheet of tissue, neighbours make a ring.
  NL.layout = (groups, { ring = false, seed = 1 } = {}) => {
    const lots = NL.lots(seed * 13 + 5), all = groups.reduce((s, g) => s + g.count, 0), out = [];
    if (all === 1) return groups.map(() => [[0, 0, 0, .5]]);
    if (all <= 14) { let k = 0; const wide = all <= 5; return groups.map(g => Array.from({ length: g.count }, () => { const i = k++; if (wide) { const s = 300; return [(i - (all - 1) / 2) * s, (i % 2 ? -60 : 40) * (all > 2 ? 1.6 : .3), (i % 2 ? -1 : 1) * 25, lots() * 6.28]; } const a = 2 * Math.PI * i / all, R = 78 * all / 2; return [Math.cos(a) * R, Math.sin(a) * R, (lots() - .5) * 60, lots() * 6.28]; })); }
    if (ring) return groups.map((g, q) => { const R = Math.max(260, 11 * Math.max(...groups.map(o => o.count))) * (1 - q * .16); return Array.from({ length: g.count }, (_, i) => { const a = 2 * Math.PI * (i + .5) / g.count; return [Math.cos(a) * R, Math.sin(a) * R, (lots() - .5) * 50, a]; }); });
    let done = 0; const s = all > 600 ? 26 : 42;
    return groups.map(g => { const list = Array.from({ length: g.count }, (_, i) => { const k = (i + .5) * all / g.count + done * .37, r = s * Math.sqrt(k), a = (i * 2.399963 + done * .7); return [Math.cos(a) * r + (lots() - .5) * s * .7, Math.sin(a) * r + (lots() - .5) * s * .7, (lots() - .5) * 130, lots() * 6.28]; }); done++; return list; });
  };
})(globalThis.NL || (globalThis.NL = {}));
