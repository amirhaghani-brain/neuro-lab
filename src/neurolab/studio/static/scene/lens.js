// A camera for small things: high-range colour, soft shadows where surfaces meet, a shallow focus, and light that spills over.
"use strict";
(NL => {
  const HEAD = "#version 300 es\nprecision highp float;precision highp int;precision highp sampler2D;\n";
  const V = NL.V3 = { sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], add: (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k], dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], len: a => Math.hypot(a[0], a[1], a[2]), mul: (a, k) => [a[0] * k, a[1] * k, a[2] * k], unit: a => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }, cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], mix: (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t] };
  NL.mat = (a, b) => { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
  // Smooth random bumps in space, for surfaces that should not look like plastic.
  NL.NOISE = `float h3(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float n3(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z);}
vec3 g3(vec3 p){vec2 e=vec2(.18,0.);return vec3(n3(p+e.xyy)-n3(p-e.xyy),n3(p+e.yxy)-n3(p-e.yxy),n3(p+e.yyx)-n3(p-e.yyx));}`;

  NL.Lens = class {
    constructor(canvas) {
      this.canvas = canvas; this.view = { yaw: .5, pitch: .1, dist: 400, x: 0, y: 0, z: 0, blur: 1, light: 1 }; this.now = { ...this.view }; this.goal = null; this.spin = 0; this.clock = 0; this.ground = [.0105, .0125, .0155]; this.quality = 1;
      const gl = this.gl = canvas.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "high-performance", preserveDrawingBuffer: false });
      if (!gl) throw new Error("This browser cannot draw 3D graphics (WebGL 2).");
      this.hdr = !!gl.getExtension("EXT_color_buffer_float"); gl.getExtension("OES_texture_float_linear");
      this.none = gl.createVertexArray();
      const full = "out vec2 q;void main(){q=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(q*2.-1.,0.,1.);}";
      this.P = {
        down: this.program(full, `in vec2 q;uniform sampler2D x;uniform vec2 px;uniform float first;out vec4 o;void main(){vec3 c=texture(x,q).rgb*.25;for(int i=0;i<4;i++){vec2 d=vec2(i&1,i>>1)*2.-1.;c+=texture(x,q+d*px).rgb*.125+texture(x,q+d*px*.5).rgb*.0625;}if(first>.5)c=min(c,vec3(12.));o=vec4(c,1.);}`),
        up: this.program(full, `in vec2 q;uniform sampler2D x;uniform vec2 px;uniform float k;out vec4 o;void main(){vec3 c=texture(x,q).rgb*4.;for(int i=0;i<4;i++){vec2 d=vec2(i&1,i>>1)*2.-1.;c+=texture(x,q+d*px).rgb;c+=texture(x,q+vec2(d.x,d.x*d.y)*px*vec2(i<2?1.4:0.,i<2?0.:1.4)).rgb*2.;}o=vec4(c/16.*k,1.);}`),
        // How open the space around a point is, from the depths of its neighbours.
        shade: this.program(full, `in vec2 q;uniform sampler2D z;uniform vec4 lens;uniform vec2 px;uniform float reach;out vec4 o;
float far(vec2 p){float d=texture(z,p).r*2.-1.;return 2.*lens.x*lens.y/(lens.y+lens.x-d*(lens.y-lens.x));}
vec3 at(vec2 p){float d=far(p);return vec3((p*2.-1.)*lens.zw*d,-d);}
void main(){float d0=far(q);if(d0>lens.y*.98){o=vec4(1.);return;}vec3 p=at(q),a=at(q+vec2(px.x,0.))-p,b=p-at(q-vec2(px.x,0.)),c=at(q+vec2(0.,px.y))-p,d=p-at(q-vec2(0.,px.y));vec3 n=normalize(cross(abs(a.z)<abs(b.z)?a:b,abs(c.z)<abs(d.z)?c:d));
 float s=0.,w=0.,turn=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))*6.2832;float r=reach/(d0*lens.w);r=clamp(r,.002,.16);
 for(int i=0;i<14;i++){float k=(float(i)+.5)/14.,t=turn+float(i)*2.39996;vec2 off=vec2(cos(t)*px.x/px.y,sin(t))*r*k;vec3 v=at(q+off)-p;float l=length(v);s+=max(dot(v,n)/max(l,1e-4)-.08,0.)*smoothstep(reach*1.6,reach*.2,l);w+=1.;}
 o=vec4(vec3(clamp(1.-s/w*1.9,0.,1.)),1.);}`),
        calm: this.program(full, `in vec2 q;uniform sampler2D x,z;uniform vec2 px;out vec4 o;void main(){float s=0.,w=0.,c=texture(z,q).r;for(int i=-2;i<2;i++)for(int j=-2;j<2;j++){vec2 p=q+(vec2(i,j)+.5)*px;float k=exp(-abs(texture(z,p).r-c)*2500.);s+=texture(x,p).r*k;w+=k;}o=vec4(vec3(w>0.?s/w:1.),1.);}`),
        last: this.program(full, `in vec2 q;uniform sampler2D x,z,a,b,m1,m2,m3;uniform vec4 lens;uniform vec3 ground;uniform vec2 px;uniform float focus,blur,bloom,ratio,clock,depth;out vec4 o;
float far(vec2 p){float d=texture(z,p).r*2.-1.;return 2.*lens.x*lens.y/(lens.y+lens.x-d*(lens.y-lens.x));}
vec3 film(vec3 c){c*=.92;return clamp((c*(2.51*c+.03))/(c*(2.43*c+.59)+.14),0.,1.);}
void main(){float d=far(q);vec3 c=texture(x,q).rgb;float s=texture(a,q).r;c*=mix(1.,s,.92);
 float k=clamp(abs(d-focus)/focus*blur*3.2-.12,0.,1.);float near=0.;if(blur>.01){vec3 m=k<.33?mix(c,texture(m1,q).rgb,k*3.):k<.66?mix(texture(m1,q).rgb,texture(m2,q).rgb,k*3.-1.):mix(texture(m2,q).rgb,texture(m3,q).rgb,min(k*3.-2.,1.));c=m;}
 float mist=1.-exp(-max(d-focus*.75,0.)/depth);vec2 e=(q-vec2(.5,.52))*vec2(ratio,1.);float r=dot(e,e);vec3 back=ground*(1.6*exp(-r*2.4)+.32);c=mix(c,back,clamp(mist,0.,.96));
 c+=texture(b,q).rgb*bloom;c*=1.-.35*smoothstep(.12,.9,r);c=pow(film(c),vec3(1./2.2));float g=fract(sin(dot(gl_FragCoord.xy+clock,vec2(12.9898,78.233)))*43758.5453)-.5;o=vec4(c+g*.012,1.);}`),
      };
    }
    shader(type, text) { const gl = this.gl, o = gl.createShader(type); gl.shaderSource(o, HEAD + text); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(o)); return o; }
    program(vertex, fragment) {
      const gl = this.gl, p = gl.createProgram(), u = {}; gl.attachShader(p, this.shader(gl.VERTEX_SHADER, vertex)); gl.attachShader(p, this.shader(gl.FRAGMENT_SHADER, fragment)); gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(gl.getProgramInfoLog(p));
      for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const name = gl.getActiveUniform(p, i).name.replace("[0]", ""); u[name] = gl.getUniformLocation(p, name); }
      return { p, u };
    }
    // A mesh: DATA is one array of floats, PARTS says how many belong to each attribute.
    mesh(data, parts, index, instanced) {
      const gl = this.gl, vao = gl.createVertexArray(), wide = parts.reduce((a, b) => a + b, 0) * 4; gl.bindVertexArray(vao);
      const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); let at = 0; parts.forEach((n, i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, wide, at); at += n * 4; });
      const M = { vao, buffers: [b], count: index ? index.length : data.length * 4 / wide, index: !!index };
      if (index) { const ib = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, index, gl.STATIC_DRAW); M.buffers.push(ib); }
      if (instanced) { let k = parts.length, off = 0; const w = instanced.parts.reduce((a, c) => a + c, 0) * 4, ib = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, ib); gl.bufferData(gl.ARRAY_BUFFER, instanced.data, gl.DYNAMIC_DRAW); for (const n of instanced.parts) { gl.enableVertexAttribArray(k); gl.vertexAttribPointer(k, n, gl.FLOAT, false, w, off); gl.vertexAttribDivisor(k, 1); off += n * 4; k++; } M.many = instanced.data.length * 4 / w; M.each = ib; M.buffers.push(ib); }
      gl.bindVertexArray(null); return M;
    }
    drop(m) { if (!m) return; const gl = this.gl; gl.deleteVertexArray(m.vao); m.buffers.forEach(b => gl.deleteBuffer(b)); }
    paint(m, many = m.many) { const gl = this.gl; gl.bindVertexArray(m.vao); if (many != null) { if (many > 0) gl.drawElementsInstanced(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0, many); } else gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0); }

    fit() {
      const gl = this.gl, c = this.canvas, r = Math.min(devicePixelRatio || 1, 2) * this.quality, w = Math.max(2, Math.round(c.clientWidth * r)), h = Math.max(2, Math.round(c.clientHeight * r));
      if (c.width === w && c.height === h && this.T) return; c.width = w; c.height = h;
      if (this.T) this.T.forEach(t => { gl.deleteFramebuffer(t.fb); (t.tx || []).forEach(x => gl.deleteTexture(x)); (t.rb || []).forEach(x => gl.deleteRenderbuffer(x)); });
      const kind = this.hdr ? gl.RGBA16F : gl.RGBA8, many = this.quality < .6 ? 0 : Math.min(4, gl.getParameter(gl.MAX_SAMPLES)), T = this.T = [];
      const fb = gl.createFramebuffer(), rb = [gl.createRenderbuffer(), gl.createRenderbuffer()]; gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
      gl.bindRenderbuffer(gl.RENDERBUFFER, rb[0]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, many, kind, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, rb[0]);
      gl.bindRenderbuffer(gl.RENDERBUFFER, rb[1]); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, many, gl.DEPTH_COMPONENT24, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rb[1]); T.push({ fb, rb, w, h });
      const flat = (a, b, format, depth) => { const f = gl.createFramebuffer(), tx = []; gl.bindFramebuffer(gl.FRAMEBUFFER, f); const put = (fm, at, filter) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, fm, a, b); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, filter); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); gl.framebufferTexture2D(gl.FRAMEBUFFER, at, gl.TEXTURE_2D, t, 0); tx.push(t); }; put(format, gl.COLOR_ATTACHMENT0, gl.LINEAR); if (depth) put(gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT, gl.NEAREST); T.push({ fb: f, tx, w: a, h: b }); };
      flat(w, h, kind, true); flat(Math.ceil(w / 2), Math.ceil(h / 2), gl.RGBA8); flat(Math.ceil(w / 2), Math.ceil(h / 2), gl.RGBA8);
      let a = w, b = h; for (let k = 0; k < 6; k++) { a = Math.max(2, a >> 1); b = Math.max(2, b >> 1); flat(a, b, kind); }
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }
    camera() {
      const G = this.now, c = this.canvas, w = c.width / Math.max(1, c.height), f = 1 / Math.tan(.3), n = Math.max(.02, G.dist * .02), z = G.dist * 14, reach = w < 1 ? 1 / w : 1, d = G.dist * reach, cy = Math.cos(G.yaw), sy = Math.sin(G.yaw), cp = Math.cos(G.pitch), sp = Math.sin(G.pitch);
      const fw = [-sy * cp, -cy * cp, -sp], rt = [-cy, sy, 0], up = V.cross(rt, fw), at = [G.x, G.y, G.z], eye = V.add(at, fw, -d), dot = V.dot;
      const p = new Float32Array([f / w, 0, 0, 0, 0, f, 0, 0, 0, 0, (z + n) / (n - z), -1, 0, 0, 2 * z * n / (n - z), 0]);
      return this.shot = { eye, rt, up, fw, n, z, f, w, d, vp: NL.mat(p, new Float32Array([rt[0], up[0], -fw[0], 0, rt[1], up[1], -fw[1], 0, rt[2], up[2], -fw[2], 0, -dot(rt, eye), -dot(up, eye), dot(fw, eye), 1])) };
    }
    look(goal) { this.goal = { ...goal }; if (goal.yaw != null) { const d = ((goal.yaw - this.now.yaw + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI; this.goal.yaw = this.now.yaw + d; } }
    turn(dx, dy) { const G = this.now, U = this.view; if (this.goal) { delete this.goal.yaw; delete this.goal.pitch; } U.yaw = G.yaw += dx; U.pitch = G.pitch = Math.max(-1.52, Math.min(1.52, G.pitch + dy)); }
    slide(dx, dy) { const M = this.shot || this.camera(), G = this.now, k = G.dist * .6 / Math.max(1, this.canvas.clientHeight), m = V.add(V.mul(M.rt, -dx * k), M.up, dy * k); this.goal = null; ["x", "y", "z"].forEach((a, i) => { this.view[a] = G[a] += m[i]; }); }
    zoom(k, low = 1, high = 1e5) { if (this.goal) delete this.goal.dist; this.view.dist = Math.max(low, Math.min(high, this.view.dist * k)); }
    move(dt) {
      const G = this.now, U = this.view, calm = NL.calm && NL.calm.matches, k = calm ? 1 : 1 - Math.exp(-dt * 7);
      if (this.goal) { const q = calm ? 1 : 1 - Math.exp(-dt * 3.4); let left = 0; for (const [n, v] of Object.entries(this.goal)) { if (n === "dist") { U.dist = G.dist = Math.exp(Math.log(G.dist) + (Math.log(v) - Math.log(G.dist)) * q); left += Math.abs(Math.log(v / G.dist)); } else { U[n] = G[n] += (v - G[n]) * q; left += Math.abs(v - G[n]) / (n === "yaw" || n === "pitch" ? 1 : G.dist); } } if (left < 2e-3) this.goal = null; }
      G.dist += (U.dist - G.dist) * k; for (const n of ["blur", "light"]) G[n] += (U[n] - G[n]) * k;
      if (this.spin && !calm) U.yaw = G.yaw += dt * this.spin;
      this.clock += dt;
    }
    project(p) { const m = (this.shot || this.camera()).vp, w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15]; return [((m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12]) / w + 1) / 2 * this.canvas.clientWidth, (1 - (m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) / w) / 2 * this.canvas.clientHeight, w]; }
    begin(dt) {
      const gl = this.gl; if (gl.isContextLost()) return null; this.fit(); this.move(dt); const M = this.camera(), t = this.T[0], g = this.ground;
      gl.bindFramebuffer(gl.FRAMEBUFFER, t.fb); gl.viewport(0, 0, t.w, t.h); gl.clearColor(g[0], g[1], g[2], 1); gl.clearDepth(1); gl.colorMask(true, true, true, true); gl.depthMask(true); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE);
      return M;
    }
    end({ reach = 14, bloom = .11, depth = 0 } = {}) {
      const gl = this.gl, T = this.T, P = this.P, M = this.shot, W = T[0].w, H = T[0].h;
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, T[0].fb); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, T[1].fb); gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT, gl.NEAREST);
      gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.depthMask(false); gl.bindVertexArray(this.none);
      const bind = (u, k, tx) => { if (u == null) return; gl.activeTexture(gl.TEXTURE0 + k); gl.bindTexture(gl.TEXTURE_2D, tx); gl.uniform1i(u, k); }, lens = u => gl.uniform4f(u, M.n, M.z, M.w / M.f, 1 / M.f);
      const go = (p, to, set) => { gl.useProgram(p.p); gl.bindFramebuffer(gl.FRAMEBUFFER, to ? to.fb : null); gl.viewport(0, 0, to ? to.w : W, to ? to.h : H); set(p.u); gl.drawArrays(gl.TRIANGLES, 0, 3); };
      const z = T[1].tx[1];
      go(P.shade, T[2], u => { bind(u.z, 0, z); lens(u.lens); gl.uniform2f(u.px, 1 / W, 1 / H); gl.uniform1f(u.reach, reach); });
      go(P.calm, T[3], u => { bind(u.x, 0, T[2].tx[0]); bind(u.z, 1, z); gl.uniform2f(u.px, 1 / T[2].w, 1 / T[2].h); });
      // Smaller and smaller copies: out of focus, and the light that spills.
      const S = T.slice(4); let from = T[1]; S.forEach((t, k) => { go(P.down, t, u => { bind(u.x, 0, from.tx[0]); gl.uniform2f(u.px, 1 / from.w, 1 / from.h); gl.uniform1f(u.first, k ? 0 : 1); }); from = t; });
      const mist = depth || M.d * 1.7;
      if (!this.spill) this.spill = null;
      // The blurred copies are needed as they are, so the spill of light is gathered from the smallest upwards into the shade targets' sizes.
      const keep = [S[0].tx[0], S[1].tx[0], S[2].tx[0]];
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); for (let k = S.length - 1; k > 3; k--) go(P.up, S[k - 1], u => { bind(u.x, 0, S[k].tx[0]); gl.uniform2f(u.px, 1 / S[k].w, 1 / S[k].h); gl.uniform1f(u.k, .85); }); gl.disable(gl.BLEND);
      go(P.last, null, u => { bind(u.x, 0, T[1].tx[0]); bind(u.z, 1, z); bind(u.a, 2, T[3].tx[0]); bind(u.b, 3, S[3].tx[0]); bind(u.m1, 4, keep[0]); bind(u.m2, 5, keep[1]); bind(u.m3, 6, keep[2]); lens(u.lens); gl.uniform3fv(u.ground, this.ground); gl.uniform2f(u.px, 1 / W, 1 / H); gl.uniform1f(u.focus, M.d); gl.uniform1f(u.blur, this.now.blur); gl.uniform1f(u.bloom, this.hdr ? bloom : 0); gl.uniform1f(u.ratio, M.w); gl.uniform1f(u.clock, this.clock % 7); gl.uniform1f(u.depth, mist); });
      gl.activeTexture(gl.TEXTURE0); gl.depthMask(true);
    }
    close() { const lose = this.gl.getExtension("WEBGL_lose_context"); if (lose) lose.loseContext(); this.closed = true; }
  };
})(globalThis.NL || (globalThis.NL = {}));
