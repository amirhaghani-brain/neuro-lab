// The brain in three dimensions: surface, deep parts, pathways and cuts through the scan. It draws; what it shows comes from outside.
"use strict";
(NL => {
  const HEAD = "#version 300 es\nprecision highp float;precision highp int;precision highp sampler3D;\n";
  const V3 = { sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], add: (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k], dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], len: a => Math.hypot(...a) };
  const mul = (a, b) => { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
  NL.gunzip = async bytes => new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());

  // Opening the brain swings each half outwards, like a book, and lowers the cerebellum.
  const MOVE = `uniform float burst;vec3 moved(vec3 p,float side,float deep){if(side==0.)p.z-=46.*burst;else if(deep<.5){float a=side*burst*1.02,c=cos(a),s=sin(a);p.xy=mat2(c,s,-s,c)*(p.xy+vec2(0.,16.))-vec2(0.,16.);p.x+=side*58.*burst;}return p;}
vec3 turned(vec3 n,float side,float deep){if(side!=0.&&deep<.5){float a=side*burst*1.02,c=cos(a),s=sin(a);n.xy=mat2(c,s,-s,c)*n.xy;}return n;}`;
  // Light: a warm key from the upper left of the viewer, a cool fill, a rim from behind, and the sky that each point can see.
  const LIGHT = `uniform vec3 eye;uniform float paper;
const vec3 UP=vec3(.10,.95,.80),DOWN=vec3(.40,.38,1.);
vec3 linear(vec3 c){return pow(c,vec3(2.2));}
float ggx(float nh,float r){float a=r*r,d=nh*nh*(a*a-1.)+1.;return a*a/(3.1416*d*d);}
vec3 lit(vec3 base,vec3 n,vec3 v,float ao,float wet){vec3 r=normalize(cross(vec3(0,0,1),v)+vec3(1e-5,0,0)),u=cross(v,r);
 vec3 key=normalize(v*.62+u*.72-r*.52),fill=normalize(v*.45-u*.05+r*.85),rim=normalize(-v*.55+u*.55+r*.35);
 vec3 wrap=vec3(.42,.24,.20);float nk=dot(n,key);vec3 d=clamp((vec3(nk)+wrap)/(1.+wrap),0.,1.);
 float sky=.5+.5*n.z,open=mix(ao,1.,.12);
 vec3 c=base*(d*d*vec3(1.50,1.39,1.28)*mix(1.,ao,.72)+max(dot(n,fill),0.)*vec3(.26,.31,.40)*open+mix(vec3(.13,.12,.13),vec3(.36,.39,.44),sky)*open*1.25);
 vec3 h=normalize(key+v);float nv=max(dot(n,v),1e-3),f=.035+.965*pow(1.-max(dot(h,v),0.),5.);c+=wet*ggx(max(dot(n,h),0.),.40)*f*max(nk,0.)*2.6*mix(.25,1.,ao);
 h=normalize(fill+v);c+=wet*ggx(max(dot(n,h),0.),.5)*.035*max(dot(n,fill),0.)*1.2*ao;
 c+=vec3(.55,.66,.80)*pow(1.-nv,3.6)*max(dot(n,rim)*.7+.45,0.)*.55*open;return c;}
vec3 shown(vec3 base,float a,out vec3 glow){float g=clamp(abs(a),0.,1.);vec3 hue=a>0.?UP:DOWN;float k=smoothstep(0.,1.,pow(g+1e-6,.8));glow=linear(hue)*k*k*(1.-paper);return mix(base,linear(a>0.?mix(UP,vec3(0.,.54,.47),paper):mix(DOWN,vec3(.31,.27,.90),paper))*mix(.42,1.,paper),k*mix(.62,.88,paper));}`;

  NL.Brain3D = class {
    // D holds the meshes, the regions and where the scan sits; TRACTS is a list of [name, from, to].
    constructor(canvas, D, tracts) {
      this.canvas = canvas; this.D = D; this.R = D.regions; this.n = D.regions.length; this.tracts = tracts;
      this.view = { yaw: 2.68, pitch: .22, dist: 1, glass: 0, burst: 0, links: 0, borders: 0, cut: 0, axis: 0, at: 0, deep: 1, plain: 0 };
      this.now = { ...this.view }; this.pan = [0, 0]; this.goal = null; this.spin = 0;
      this.value = new Float32Array(this.n); this.off = new Uint8Array(this.n); this.hot = new Uint8Array(this.n); this.mark = new Float32Array(this.n);
      this.chosen = -1; this.hover = -1; this.paper = 0; this.history = new Float32Array(this.n * 128); this.head = 0; this.lag = tracts.map(() => 1); this.ready = false; this.quality = 1;
      const gl = this.gl = canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "high-performance" });
      if (!gl) throw new Error("This browser cannot draw 3D graphics (WebGL 2).");
      this.hdr = !!gl.getExtension("EXT_color_buffer_float"); gl.getExtension("OES_texture_float_linear");
      this.shaders();
    }
    shader(type, text) { const gl = this.gl, o = gl.createShader(type); gl.shaderSource(o, HEAD + text); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(o)); return o; }
    program(vertex, fragment) {
      const gl = this.gl, p = gl.createProgram(), u = {}; gl.attachShader(p, this.shader(gl.VERTEX_SHADER, vertex)); gl.attachShader(p, this.shader(gl.FRAGMENT_SHADER, fragment)); gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(gl.getProgramInfoLog(p));
      for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const name = gl.getActiveUniform(p, i).name.replace("[0]", ""); u[name] = gl.getUniformLocation(p, name); }
      return { p, u };
    }
    shaders() {
      const N = this.n;
      const layout = `layout(location=0)in vec3 p;layout(location=1)in vec2 o;layout(location=2)in vec4 t;layout(location=3)in float bend;uniform mat4 m;uniform vec4 st[${N}];uniform float side,deep;${MOVE}
vec3 unfold(vec2 f){f=f*2.-1.;vec3 n=vec3(f,1.-abs(f.x)-abs(f.y));float k=max(-n.z,0.);n.x+=n.x>=0.?-k:k;n.y+=n.y>=0.?-k:k;return normalize(n);}`;
      this.body = this.program(`${layout}uniform float sel,hov;out vec3 N,W,O;out vec4 S;out vec4 E;out vec2 A;flat out int I;
vec4 of(int k){return k<${N}?st[k]:vec4(0.,0.,0.,0.);}
void main(){int a=int(t.x+.5),b=int(t.y+.5);float w=t.z/255.;S=mix(of(b),of(a),w);A=vec2(t.w/255.,bend);I=a;float s=(a==int(sel)?w:0.)+(b==int(sel)&&b!=a?1.-w:0.),h=(a==int(hov)?w:0.)+(b==int(hov)&&b!=a?1.-w:0.);E=vec4(s,h,w,a<${N}?1.:0.);O=p;W=moved(p,side,deep);N=turned(unfold(o),side,deep);gl_Position=m*vec4(W,1.);}`,
      `in vec3 N,W,O;in vec4 S;in vec4 E;in vec2 A;flat in int I;uniform float glass,links,deep,plain,borders,sel,hov;uniform vec4 clip;out vec4 o;${LIGHT}${NL.NOISE}
float vein(vec3 p,float f,float w){float q=abs(n3(p*f+vec3(n3(p*f*2.7),n3(p*f*2.7+9.),n3(p*f*2.7+17.))*1.3)-.5);return smoothstep(w,w*.25,q);}
void main(){if(dot(O,clip.xyz)>clip.w)discard;vec3 v=normalize(eye-W),n=normalize(N);bool back=!gl_FrontFacing;if(back)n=-n;float ao=A.x*A.x*.35+A.x*.65,nv=max(dot(n,v),0.),f=1.-nv;
 vec3 g_=g3(O*1.35);if(deep<.5)n=normalize(n-(g_-dot(g_,n)*n)*.16);vec3 ridge=vec3(.84,.665,.60),groove=vec3(.47,.225,.205);vec3 base=mix(ridge,groove,smoothstep(.50,.92,A.y)*.55+smoothstep(.62,.12,ao)*.5);if(deep>.5)base=vec3(.70,.58,.535);if(plain>.5)base=mix(vec3(.56,.475,.445),vec3(.36,.25,.24),smoothstep(.6,.15,ao));
 base*=.90+.20*n3(O*.35);if(deep<.5&&plain<.5&&!back){float low=.25+.75*smoothstep(.75,.25,ao),art=vein(O,.034,.015)*.9+vein(O+31.,.075,.012)*.5,ven=vein(O+77.,.040,.020)*.8;base=mix(base,vec3(.56,.13,.11),art*.42*low*(1.-glass));base=mix(base,vec3(.32,.17,.27),ven*.42*low*(1.-glass));}
 base=linear(mix(base,vec3(dot(base,vec3(.33)))*vec3(1.,.99,1.),.22));if(back)base*=.35;
 vec3 glow;float off=clamp(S.y,0.,1.);base=mix(base,base*.16+.004,off);vec3 c0=shown(base,S.x*(1.-off),glow);vec3 c=lit(c0,n,v,ao,mix(1.,.5,deep)*(1.-off*.7));float fold=mix(.30,1.,smoothstep(.15,.85,ao))*mix(1.15,.55,smoothstep(.45,.85,A.y))*(.72+.56*n3(O*.55));c+=glow*(.46*fold+.75*pow(f,2.2))*1.35;
 c+=linear(vec3(1.,.42,.46))*S.z*(.10+.9*pow(f,1.8))*(1.-paper*.5);
 float px=max(fwidth(E.x),1e-4),ring=(1.-smoothstep(px*.6,px*1.8,abs(E.x-.5)))*step(.02,E.x)*step(px,.5);vec3 ink=paper>.5?vec3(.02):vec3(1.7);if(sel>=0.){c=mix(c,ink,ring*.95);if(deep>.5&&E.x>.5)c=mix(c,ink,pow(f,2.2)*.8);c*=1.+.22*smoothstep(.45,.6,E.x)*(1.-paper);}
 c*=1.+.30*smoothstep(.45,.6,E.y);
 if(borders>0.&&E.w>.99){float q=1.-smoothstep(.505,.505+max(fwidth(E.z)*1.3,.012),E.z);c=mix(c,paper>.5?vec3(.05):vec3(0.),q*.55*borders);}
 float al=mix(1.,clamp((.03+.50*pow(f,2.6)+.40*abs(S.x)*(1.-off)*(.35+.65*f))*(1.-.62*links)+.22*smoothstep(.45,.55,E.x)+ring*.8+off*.12,0.,1.),glass);o=vec4(c*al,al);}`);
      this.ids = this.program(`${layout}out vec3 O;flat out int I;void main(){I=int(t.x+.5);O=p;gl_Position=m*vec4(moved(p,side,deep),1.);}`, `in vec3 O;flat in int I;uniform vec4 clip;out vec4 o;void main(){if(dot(O,clip.xyz)>clip.w)discard;o=vec4(float(I)/255.,0.,0.,1.);}`);
      // The face of a cut: the scan itself, with the regions coloured by what they do.
      const plane = `uniform mat4 m;uniform vec4 clip;uniform vec3 low,high;out vec3 O;void main(){vec2 q=vec2(gl_VertexID&1,gl_VertexID>>1);vec3 p=clip.x!=0.?vec3(clip.w*clip.x,mix(low.yz,high.yz,q)):clip.y!=0.?vec3(mix(low.x,high.x,q.x),clip.w*clip.y,mix(low.z,high.z,q.y)):vec3(mix(low.xy,high.xy,q),clip.w*clip.z);O=p;gl_Position=m*vec4(p,1.);}`;
      this.cap = this.program(plane, `in vec3 O;uniform vec4 clip;uniform sampler3D scan,part;uniform vec3 start,size;uniform vec4 st[${N}];uniform float sel;out vec4 o;${LIGHT}
void main(){vec3 q=(O-start)/size;if(any(lessThan(q,vec3(0.)))||any(greaterThan(q,vec3(1.))))discard;float s=texture(scan,q).r;if(s<.16)discard;
 float k=smoothstep(.30,.98,s);vec3 c=linear(mix(vec3(.30,.20,.19),vec3(.93,.88,.82),k));int i=int(texture(part,q).r*255.+.5);vec3 glow=vec3(0.);vec4 z=vec4(0.);float many=0.;for(int k=0;k<14;k++){float a=float(k)*2.39996,r=1.7*sqrt(float(k)/14.);vec2 e=vec2(cos(a),sin(a))*r;vec3 w=clip.x!=0.?vec3(0.,e):clip.y!=0.?vec3(e.x,0.,e.y):vec3(e,0.);int j=int(texture(part,q+w/size).r*255.+.5);if(j<${N}){z+=st[j];many+=1.;}}if(many>0.){z/=many;float g=smoothstep(.93,.60,s);vec3 t=shown(c,z.x*(1.-z.y),glow);c=mix(c,t,mix(.22,.95,g)*many/14.);glow*=many/14.;glow*=g*.8;c=mix(c,c*.18,z.y);if(float(i)==sel)c=mix(c,vec3(1.),.16);}
 float e=smoothstep(.16,.24,s);o=vec4((c*.92+glow*.7)*mix(.45,1.,e),1.);}`);
      this.capIds = this.program(plane, `in vec3 O;uniform sampler3D scan,part;uniform vec3 start,size;out vec4 o;void main(){vec3 q=(O-start)/size;if(any(lessThan(q,vec3(0.)))||any(greaterThan(q,vec3(1.)))||texture(scan,q).r<.16)discard;o=vec4(texture(part,q).r,0.,0.,1.);}`);
      // Pathways: bundles of fibres. What runs along them is the activity of their two ends, as late as it arrives.
      this.wire = this.program(`layout(location=0)in vec3 a;layout(location=1)in vec3 c;layout(location=2)in vec3 b;layout(location=3)in vec4 k;uniform mat4 m;uniform vec2 size;uniform vec4 st[${N}];uniform float sel,wide,head,slow;uniform highp sampler2D past;out float T,U,Z,G;out vec3 D;out vec3 W;
vec3 at(float t){return a*(1.-t)*(1.-t)+2.*c*t*(1.-t)+b*t*t;}
float then(int r,float ago){return texelFetch(past,ivec2(r,int(mod(head-1.-ago+256.,128.))),0).r;}
void main(){float t=float(gl_VertexID>>1)/31.;U=float(gl_VertexID&1)*2.-1.;T=t;vec3 p=at(t),q=at(t+.02);D=normalize(q-p);W=p;int f=int(k.x+.5),g=int(k.y+.5);float late=k.z*slow;
 float x=max(then(f,t*late),0.)*(1.-t*.35),y=max(then(g,(1.-t)*late),0.)*(.65+t*.35);G=max(x,y);bool hit=float(f)==sel||float(g)==sel;bool any=sel>=0.;Z=(hit?1.:any?.34:.62)*(1.-max(st[f].y,st[g].y));
 vec4 A=m*vec4(p,1.),B=m*vec4(q,1.);vec2 d=(B.xy/B.w-A.xy/A.w)*size;d=length(d)>1e-5?normalize(d):vec2(1,0);float w=wide*(hit?1.7:1.)*(.6+.8*k.w)*(1.+G*.7);A.xy+=vec2(-d.y,d.x)*U*w/size*2.*A.w*(260./A.w);gl_Position=A;}`,
      `in float T,U,Z,G;in vec3 D,W;out vec4 o;${LIGHT}
void main(){vec3 v=normalize(eye-W),s=normalize(cross(D,v)),n=normalize(s*U+cross(s,D)*sqrt(max(1.-U*U,0.)));if(dot(n,v)<0.)n=-n;float g=clamp(G,0.,1.);g=g*g;vec3 base=linear(mix(mix(vec3(.88,.80,.70),abs(D.xzy)*vec3(1.,.9,.95),.35),vec3(.30,.34,.42),paper));vec3 c=lit(base,n,v,1.,.6)*.72;c=mix(c,linear(paper>.5?vec3(0.,.54,.47):UP)*(paper>.5?1.:2.2),g*.9);
 float al=Z*(.55+.45*g)*smoothstep(1.,.72,abs(U));o=vec4(c*al,al);}`);
      const full = "out vec2 q;void main(){q=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(q*2.-1.,0.,1.);}";
      this.down = this.program(full, `in vec2 q;uniform sampler2D x;uniform vec2 px;uniform float first;out vec4 o;void main(){vec3 c=texture(x,q).rgb*.25;for(int i=0;i<4;i++){vec2 d=vec2(i&1,i>>1)*2.-1.;c+=texture(x,q+d*px).rgb*.125+texture(x,q+d*px*.5).rgb*.0625;}if(first>.5){float l=max(c.r,max(c.g,c.b));c*=smoothstep(.62,1.5,l);c=min(c,vec3(6.));}o=vec4(c,1.);}`);
      this.up = this.program(full, `in vec2 q;uniform sampler2D x;uniform vec2 px;uniform float k;out vec4 o;void main(){vec3 c=texture(x,q).rgb*4.;for(int i=0;i<4;i++){vec2 d=vec2(i&1,i>>1)*2.-1.;c+=texture(x,q+d*px).rgb;c+=texture(x,q+vec2(d.x,d.x*d.y)*px*vec2(i<2?1.4:0.,i<2?0.:1.4)).rgb*2.;}o=vec4(c/16.*k,1.);}`);
      this.last = this.program(full, `in vec2 q;uniform sampler2D x,b;uniform vec3 ground;uniform float bloom,paper,ratio;out vec4 o;
vec3 film(vec3 c){c*=.86;return clamp((c*(2.51*c+.03))/(c*(2.43*c+.59)+.14),0.,1.);}
void main(){vec4 c=texture(x,q);vec2 d=(q-vec2(.5,.52))*vec2(ratio,1.);float r=dot(d,d);vec3 back=pow(ground,vec3(2.2));back=paper>.5?back*(1.-.10*smoothstep(.0,.55,r)):back+vec3(.010,.0115,.0135)*exp(-r*5.);
 vec3 s=film(c.rgb+(bloom>0.?texture(b,q).rgb*bloom:vec3(0.)));vec3 v=s+back*(1.-clamp(c.a,0.,1.));v=pow(clamp(v,0.,1.),vec3(1./2.2));float g=fract(sin(dot(gl_FragCoord.xy,vec2(12.9898,78.233)))*43758.5453);o=vec4(v+(g-.5)/255.,1.);}`);
      this.none = this.gl.createVertexArray();
    }

    // -- the shapes -----------------------------------------------------------------------------------
    async load(mesh, scan) {
      const gl = this.gl, D = this.D, u = await NL.gunzip(mesh); let at = 0;
      const split = (n, w) => { const o = w === 2 ? new Uint16Array(n) : new Uint32Array(n); for (let b = 0; b < w; b++) for (let i = 0; i < n; i++) o[i] |= u[at + b * n + i] << (8 * b); at += n * w; return o; };
      const take = n => { const o = u.subarray(at, at + n); at += n; return o; };
      this.meshes = D.meshes.map(m => {
        const n = m.verts, q = split(n * 3, 2), oct = take(2 * n), a = take(n), b = take(n), w = take(n), ao = take(n), bend = take(n), steps = split(m.tris * 3, 4), ix = new Uint32Array(steps.length), buf = new ArrayBuffer(n * 24), f = new Float32Array(buf), c = new Uint8Array(buf);
        for (let k = 0; k < 3; k++) { let v = 0; for (let i = 0; i < n; i++) { v = (v + q[k * n + i]) & 65535; f[i * 6 + k] = D.low[k] + v / 65535 * (D.high[k] - D.low[k]); } }
        for (let i = 0; i < n; i++) { const o = i * 24; c[o + 12] = oct[i]; c[o + 13] = oct[n + i]; c[o + 16] = a[i]; c[o + 17] = b[i]; c[o + 18] = w[i]; c[o + 19] = ao[i]; c[o + 20] = bend[i]; }
        let next = 0; for (let i = 0; i < steps.length; i++) { ix[i] = next - steps[i]; if (ix[i] === next) next++; }
        const vao = gl.createVertexArray(); gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, buf, gl.STATIC_DRAW);
        [[0, 3, gl.FLOAT, false, 0], [1, 2, gl.UNSIGNED_BYTE, true, 12], [2, 4, gl.UNSIGNED_BYTE, false, 16], [3, 1, gl.UNSIGNED_BYTE, true, 20]].forEach(([i, k, type, norm, off]) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, k, type, norm, 24, off); });
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, ix, gl.STATIC_DRAW);
        return { ...m, vao, count: ix.length };
      });
      this.past = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, this.past); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R32F, this.n, 128, 0, gl.RED, gl.FLOAT, null); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.NEAREST);
      this.fibres = gl.createVertexArray(); this.fibreData = gl.createBuffer(); this.weave();
      this.pick1 = gl.createFramebuffer(); const tx = gl.createTexture(), rb = gl.createRenderbuffer(); gl.bindTexture(gl.TEXTURE_2D, tx); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); gl.bindRenderbuffer(gl.RENDERBUFFER, rb); gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, 1, 1); gl.bindFramebuffer(gl.FRAMEBUFFER, this.pick1); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tx, 0); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      this.ready = true;
      if (scan) {
        const raw = await NL.gunzip(scan), [x, y, z] = D.scan.shape, size = x * y * z;
        const volume = (data, filter) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_3D, t); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.texImage3D(gl.TEXTURE_3D, 0, gl.R8, x, y, z, 0, gl.RED, gl.UNSIGNED_BYTE, data); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_3D, k, filter); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T, gl.TEXTURE_WRAP_R]) gl.texParameteri(gl.TEXTURE_3D, k, gl.CLAMP_TO_EDGE); return t; };
        this.scan = volume(raw.subarray(0, size), gl.LINEAR); this.part = volume(raw.subarray(size, 2 * size), gl.NEAREST);
      }
    }
    place(i) { const r = this.R[i], q = r.spot || r.at || r.center; return r.lobe === "Deep" ? q : this.swung(q, r.side === "L" ? -1 : 1); }
    swung(q, h) { const b = this.now.burst, a = h * b * 1.02, c = Math.cos(a), s = Math.sin(a), x = q[0], y = q[1] + 16; return [x * c - y * s + h * 58 * b, x * s + y * c - 16, q[2]]; }
    setTracts(tracts, lag) { this.tracts = tracts; this.lag = lag; if (this.fibres) this.weave(); }
    weave() {
      const gl = this.gl, out = [], lots = NL.lots(5), MANY = this.tracts.length > 220 ? 6 : 16;
      this.tracts.forEach(([, a, b, strength = 1], k) => {
        const p = this.place(a), q = this.place(b), far = V3.len(V3.sub(p, q)), cross = this.R[a].side !== this.R[b].side, mid = p.map((x, i) => (x + q[i]) / 2);
        // Bend inwards, as white matter does: towards the core, or over the ventricles.
        const core = cross ? [0, mid[1] * .75, Math.max(24, mid[2] * .7)] : [mid[0] * .62, mid[1] * .85 - 3, mid[2] * .8 + 4], c = mid.map((x, i) => x + (core[i] - x) * Math.min(1, far / 70)), r = Math.min(7, 2 + far / 14), n = Math.max(2, Math.round(MANY * Math.min(1, .35 + strength * .65)));
        for (let s = 0; s < n; s++) { const j = w => [lots.normal() * w, lots.normal() * w, lots.normal() * w], e = j(r * .75), f = j(r * .75), h = j(r * .28); out.push(...V3.add(p, e), ...V3.add(V3.add(c, h), V3.add(e, f), .12), ...V3.add(q, f), a, b, this.lag[k], lots()); }
      });
      gl.bindVertexArray(this.fibres); gl.bindBuffer(gl.ARRAY_BUFFER, this.fibreData); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.DYNAMIC_DRAW);
      [[0, 3, 0], [1, 3, 12], [2, 3, 24], [3, 4, 36]].forEach(([i, k, o]) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, k, gl.FLOAT, false, 52, o); gl.vertexAttribDivisor(i, 1); });
      this.fibreCount = out.length / 13; this.woven = this.now.burst;
    }
    // Remember a row of activity, one row for each millisecond that the simulation moved on.
    remember(values) { this.history.set(values, this.head * this.n); this.head = (this.head + 1) % 128; this.fresh = true; }

    // -- the camera -----------------------------------------------------------------------------------
    camera() {
      const G = this.now, w = this.canvas.width / this.canvas.height, f = 1 / Math.tan(.26), n = 40, z = 2200, reach = w < 1.12 ? 1.12 / w : 1, p = new Float32Array([f / w, 0, 0, 0, 0, f, 0, 0, this.pan[0], this.pan[1], (z + n) / (n - z), -1, 0, 0, 2 * z * n / (n - z), 0]);
      const cy = Math.cos(G.yaw), sy = Math.sin(G.yaw), cp = Math.cos(G.pitch), sp = Math.sin(G.pitch), fw = [-sy * cp, -cy * cp, -sp], rt = [-cy, sy, 0], up = [rt[1] * fw[2] - rt[2] * fw[1], rt[2] * fw[0] - rt[0] * fw[2], rt[0] * fw[1] - rt[1] * fw[0]], c = [0, -17, 4 - 10 * G.burst], d = 395 * G.dist * reach * (1 + G.burst * .55), eye = c.map((x, i) => x - fw[i] * d), dot = V3.dot;
      return { eye, rt, up, fw, vp: mul(p, new Float32Array([rt[0], up[0], -fw[0], 0, rt[1], up[1], -fw[1], 0, rt[2], up[2], -fw[2], 0, -dot(rt, eye), -dot(up, eye), dot(fw, eye), 1])) };
    }
    look(yaw, pitch, extra = {}) { this.spin = 0; const d = ((yaw - this.now.yaw + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI; this.goal = { yaw: this.now.yaw + d, pitch, ...extra }; }
    turn(dx, dy) { this.goal = null; this.view.yaw = this.now.yaw += dx; this.view.pitch = this.now.pitch = Math.max(-1.52, Math.min(1.52, this.now.pitch + dy)); }
    zoom(k) { this.view.dist = Math.max(.42, Math.min(1.9, this.view.dist * k)); }
    // Where a place in the brain is on the screen, in CSS pixels.
    project(p) { const m = this.shotCamera || this.camera(), v = m.vp, w = v[3] * p[0] + v[7] * p[1] + v[11] * p[2] + v[15], x = (v[0] * p[0] + v[4] * p[1] + v[8] * p[2] + v[12]) / w, y = (v[1] * p[0] + v[5] * p[1] + v[9] * p[2] + v[13]) / w; return [(x + 1) / 2 * this.canvas.clientWidth, (1 - y) / 2 * this.canvas.clientHeight, w]; }

    // -- drawing --------------------------------------------------------------------------------------
    fit() {
      const gl = this.gl, c = this.canvas, r = Math.min(devicePixelRatio || 1, 2) * this.quality, w = Math.max(1, Math.round(c.clientWidth * r)), h = Math.max(1, Math.round(c.clientHeight * r));
      if (c.width === w && c.height === h && this.shots) return; c.width = w; c.height = h;
      if (this.shots) { this.shots.forEach(s => { gl.deleteFramebuffer(s.fb); if (s.tx) gl.deleteTexture(s.tx); (s.rb || []).forEach(b => gl.deleteRenderbuffer(b)); }); }
      const kind = this.hdr ? gl.RGBA16F : gl.RGBA8, many = this.quality < .6 ? 0 : Math.min(4, gl.getParameter(gl.MAX_SAMPLES)), fb = gl.createFramebuffer(), rb = [gl.createRenderbuffer(), gl.createRenderbuffer()];
      gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.bindRenderbuffer(gl.RENDERBUFFER, rb[0]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, many, kind, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, rb[0]); gl.bindRenderbuffer(gl.RENDERBUFFER, rb[1]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, many, gl.DEPTH_COMPONENT24, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb[1]);
      const flat = (a, b) => { const tx = gl.createTexture(), f = gl.createFramebuffer(); gl.bindTexture(gl.TEXTURE_2D, tx); gl.texStorage2D(gl.TEXTURE_2D, 1, kind, a, b); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tx, 0); return { fb: f, tx, w: a, h: b }; };
      this.shots = [{ fb, rb, w, h }, flat(w, h)]; let a = w, b = h; for (let k = 0; k < 6; k++) { a = Math.max(2, a >> 1); b = Math.max(2, b >> 1); this.shots.push(flat(a, b)); }
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }
    move(dt) {
      const G = this.now, V = this.view, calm = NL.calm && NL.calm.matches, k = calm ? 1 : 1 - Math.exp(-dt * 7);
      for (const n of ["glass", "burst", "links", "borders", "cut", "dist"]) { G[n] += (V[n] - G[n]) * k; if (Math.abs(G[n] - V[n]) < .0015) G[n] = V[n]; }
      G.at += (V.at - G.at) * (calm ? 1 : 1 - Math.exp(-dt * 16)); G.axis = V.axis;
      if (this.spin) V.yaw = G.yaw += dt * this.spin;
      if (this.goal) { const q = calm ? 1 : 1 - Math.exp(-dt * 5); G.yaw += (this.goal.yaw - G.yaw) * q; G.pitch += (this.goal.pitch - G.pitch) * q; V.yaw = G.yaw; V.pitch = G.pitch; if (Math.abs(this.goal.yaw - G.yaw) + Math.abs(this.goal.pitch - G.pitch) < .001) this.goal = null; }
      if (this.woven !== G.burst && this.fibres) this.weave();
    }
    get clip() { const G = this.now; if (G.cut < .01 || G.burst > .01) return [0, 0, 0, 1e6]; const s = G.side || (G.axis === 0 ? 1 : G.axis === 1 ? 1 : 1), n = [0, 0, 0]; n[G.axis] = s; const rest = [82, 82, 90][G.axis]; return [...n, (G.at * s) * G.cut + rest * (1 - G.cut)]; }
    faces(m, clip) { const gl = this.gl; }
    draw(dt) {
      const gl = this.gl; if (!this.ready || gl.isContextLost()) return;
      this.fit(); this.move(dt);
      const G = this.now, M = this.shotCamera = this.camera(), st = this.state || (this.state = new Float32Array(this.n * 4)), S = this.shots, clip = this.clip, cutting = clip[3] < 1e5;
      for (let i = 0; i < this.n; i++) { st[i * 4] = this.value[i]; st[i * 4 + 1] = this.off[i]; st[i * 4 + 2] = this.hot[i]; st[i * 4 + 3] = this.mark[i]; }
      if (this.fresh) { gl.bindTexture(gl.TEXTURE_2D, this.past); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 4); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, this.n, 128, gl.RED, gl.FLOAT, this.history); this.fresh = false; }
      gl.bindFramebuffer(gl.FRAMEBUFFER, S[0].fb); gl.viewport(0, 0, S[0].w, S[0].h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE); gl.depthMask(true);
      const b = this.body, glass = Math.max(G.glass, G.links * .94);
      gl.useProgram(b.p); gl.uniformMatrix4fv(b.u.m, false, M.vp); gl.uniform3fv(b.u.eye, M.eye); gl.uniform4fv(b.u.st, st); gl.uniform1f(b.u.burst, G.burst); gl.uniform1f(b.u.paper, this.paper); gl.uniform1f(b.u.sel, this.chosen); gl.uniform1f(b.u.hov, this.hover); gl.uniform1f(b.u.borders, G.borders); gl.uniform1f(b.u.links, G.links);
      const pass = (m, g) => { const deep = m.kind === "deep"; gl.uniform4fv(b.u.clip, clip); gl.uniform1f(b.u.glass, g); gl.uniform1f(b.u.deep, deep ? 1 : 0); gl.uniform1f(b.u.plain, m.kind === "context" ? 1 : 0); gl.uniform1f(b.u.side, m.side === "L" ? -1 : m.side === "R" ? 1 : 0); gl.bindVertexArray(m.vao); gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0); };
      for (const m of this.meshes) if (m.kind === "deep" || glass < .01) pass(m, 0);
      if (cutting && this.scan) {
        const c = this.cap; gl.useProgram(c.p); gl.uniformMatrix4fv(c.u.m, false, M.vp); gl.uniform4fv(c.u.clip, clip); gl.uniform4fv(c.u.st, st); gl.uniform1f(c.u.sel, this.chosen); gl.uniform1f(c.u.paper, this.paper); this.volumes(c); gl.bindVertexArray(this.none); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); gl.useProgram(b.p);
      }
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      if (G.links > .01) {
        const w = this.wire; gl.useProgram(w.p); gl.depthMask(false); gl.uniformMatrix4fv(w.u.m, false, M.vp); gl.uniform3fv(w.u.eye, M.eye); gl.uniform2f(w.u.size, S[0].w, S[0].h); gl.uniform4fv(w.u.st, st); gl.uniform1f(w.u.sel, this.chosen); gl.uniform1f(w.u.paper, this.paper); gl.uniform1f(w.u.head, this.head); gl.uniform1f(w.u.slow, 5); gl.uniform1f(w.u.wide, (S[0].h / 900) * 1.7 * G.links); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.past); gl.uniform1i(w.u.past, 0);
        gl.bindVertexArray(this.fibres); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 64, this.fibreCount); gl.depthMask(true); gl.useProgram(b.p);
      }
      if (glass >= .01) {
        const shell = this.meshes.filter(m => m.kind !== "deep");
        gl.colorMask(false, false, false, false); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1); for (const m of shell) pass(m, glass); gl.disable(gl.POLYGON_OFFSET_FILL); gl.colorMask(true, true, true, true); gl.depthMask(false); gl.depthFunc(gl.LEQUAL); for (const m of shell) pass(m, glass); gl.depthMask(true); gl.depthFunc(gl.LESS);
      }
      gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST);
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, S[0].fb); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, S[1].fb); gl.blitFramebuffer(0, 0, S[0].w, S[0].h, 0, 0, S[0].w, S[0].h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindVertexArray(this.none); gl.activeTexture(gl.TEXTURE0);
      const paint = (p, from, to, set) => { gl.useProgram(p.p); gl.bindFramebuffer(gl.FRAMEBUFFER, to ? to.fb : null); gl.viewport(0, 0, to ? to.w : S[0].w, to ? to.h : S[0].h); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, from.tx); gl.uniform1i(p.u.x, 0); if (p.u.px) gl.uniform2f(p.u.px, 1 / from.w, 1 / from.h); if (set) set(p.u); gl.drawArrays(gl.TRIANGLES, 0, 3); };
      const bloom = this.hdr && this.paper < .5;
      if (bloom) {
        for (let k = 1; k < S.length - 1; k++) paint(this.down, S[k], S[k + 1], u => gl.uniform1f(u.first, k === 1 ? 1 : 0));
        gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); for (let k = S.length - 1; k > 2; k--) paint(this.up, S[k], S[k - 1], u => gl.uniform1f(u.k, .9)); gl.disable(gl.BLEND);
      }
      paint(this.last, S[1], null, u => { gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, S[2].tx); gl.uniform1i(u.b, 1); gl.uniform1f(u.bloom, bloom ? .16 : 0); gl.uniform1f(u.paper, this.paper); gl.uniform1f(u.ratio, S[0].w / S[0].h); gl.uniform3fv(u.ground, this.ground || [.043, .051, .063]); gl.activeTexture(gl.TEXTURE0); });
    }
    volumes(c) { const gl = this.gl, q = this.D.scan; gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_3D, this.scan); gl.uniform1i(c.u.scan, 1); gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_3D, this.part); gl.uniform1i(c.u.part, 2); gl.uniform3fv(c.u.start, q.start.map((x, i) => x - q.step[i] / 2)); gl.uniform3fv(c.u.size, q.shape.map((x, i) => x * q.step[i])); gl.uniform3fv(c.u.low, this.D.low); gl.uniform3fv(c.u.high, this.D.high); gl.activeTexture(gl.TEXTURE0); }
    // The region under a point of the canvas, or -1.
    pick(x, y) {
      const gl = this.gl; if (!this.ready || gl.isContextLost()) return -1;
      const w = this.canvas.width, h = this.canvas.height, r = w / this.canvas.clientWidth, px = x * r, py = h - y * r, zoom = new Float32Array([w, 0, 0, 0, 0, h, 0, 0, 0, 0, 1, 0, w - 2 * px, h - 2 * py, 0, 1]), M = this.camera(), vp = mul(zoom, M.vp), clip = this.clip, p = this.ids;
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.pick1); gl.viewport(0, 0, 1, 1); gl.clearColor(1, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST); gl.depthMask(true);
      const hit = list => { gl.useProgram(p.p); gl.uniformMatrix4fv(p.u.m, false, vp); gl.uniform1f(p.u.burst, this.now.burst); gl.uniform4fv(p.u.clip, clip); for (const m of list) { gl.uniform1f(p.u.side, m.side === "L" ? -1 : m.side === "R" ? 1 : 0); gl.uniform1f(p.u.deep, m.kind === "deep" ? 1 : 0); gl.bindVertexArray(m.vao); gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0); } if (clip[3] < 1e5 && this.scan) { const c = this.capIds; gl.useProgram(c.p); gl.uniformMatrix4fv(c.u.m, false, vp); gl.uniform4fv(c.u.clip, clip); this.volumes(c); gl.bindVertexArray(this.none); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); } const o = new Uint8Array(4); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, o); return o[0]; };
      let id = 255; if (Math.max(this.view.glass, this.view.links) > .5) id = hit(this.meshes.filter(m => m.kind === "deep")); if (id >= this.n) id = hit(this.meshes);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null); return id < this.n ? id : -1;
    }
    close() { const lose = this.gl.getExtension("WEBGL_lose_context"); if (lose) lose.loseContext(); this.ready = false; }
  };
})(globalThis.NL || (globalThis.NL = {}));
