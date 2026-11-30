// SOLE renderer: headless Chromium (SwiftShader WebGL2) -> raw RGBA -> ffmpeg.
// usage: node render.js --out file.mp4|file.png --frames 0-89|12,40 [--scale 1] [--spp 1]
'use strict';
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const { frameParams, FPS } = require('./timeline.js');

const args = Object.fromEntries(process.argv.slice(2).reduce((a, v, i, arr) => (v.startsWith('--') ? a.concat([[v.slice(2), arr[i + 1]]]) : a), []));
const OUT = args.out || 'out.mp4';
const scale = parseFloat(args.scale || '1');
const SPP = parseInt(args.spp || '1');
const W = Math.round(1080 * scale / 2) * 2, H = Math.round(1350 * scale / 2) * 2;
let frames = [];
for (const part of (args.frames || '0-89').split(',')) {
  if (part.includes('-')) { const [a, b] = part.split('-').map(Number); for (let i = a; i <= b; i++) frames.push(i); }
  else frames.push(Number(part));
}
const sceneSrc = fs.readFileSync(path.join(__dirname, 'scene.frag'), 'utf8');

const VS = `#version 300 es
in vec2 p; void main(){ gl_Position = vec4(p,0.,1.); }`;
const DOF = `#version 300 es
precision highp float; out vec4 o; uniform sampler2D uTex; uniform vec2 uRes; uniform float uK;
void main(){
  vec2 px = 1./uRes; vec2 uv = gl_FragCoord.xy*px;
  vec4 c0 = texture(uTex, uv);
  float k = uK; // resolution scale for CoC
  float s0 = c0.a*k;
  vec3 acc = c0.rgb; float wsum = 1.;
  float R = 30.*k;
  float rnd = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898,78.233)))*43758.5453);
  for(int i=0;i<96;i++){
    float fi = float(i)+0.5;
    float r = R*sqrt(fi/96.);
    float a = fi*2.39996 + rnd*6.283;
    vec2 off = vec2(cos(a),sin(a))*r;
    vec4 s = texture(uTex, uv + off*px);
    float cs = s.a*k;
    float cov = (cs < s0) ? abs(cs) : min(abs(cs), abs(s0));
    float w = smoothstep(r-1.5, r+0.5, cov);
    w *= 1./max(cov*cov, 1.);           // energy conservation per spread area
    w *= max(cov*cov,1.)/max(abs(s0)*abs(s0),1.) > 1. ? 1. : 1.;
    acc += s.rgb*w; wsum += w;
  }
  // normalize to reduce halo darkening
  o = vec4(acc/wsum, c0.a);
}`;
const DOWN = `#version 300 es
precision highp float; out vec4 o; uniform sampler2D uTex; uniform vec2 uSrc; uniform float uThr;
void main(){
  vec2 uv = gl_FragCoord.xy*4./uSrc;   // dst is 1/4 res
  vec3 c = vec3(0.);
  for(int j=0;j<4;j++) for(int i=0;i<4;i++) c += texture(uTex, uv + (vec2(i,j)-1.5)/uSrc).rgb;
  c /= 16.;
  float l = max(c.r, max(c.g, c.b));
  c *= max(l-uThr, 0.)/max(l, 1e-4);
  o = vec4(c, 1.);
}`;
const BLUR = `#version 300 es
precision highp float; out vec4 o; uniform sampler2D uTex; uniform vec2 uRes; uniform vec2 uDir;
void main(){
  vec2 uv = gl_FragCoord.xy/uRes;
  vec3 c = vec3(0.); float ws = 0.;
  for(int i=-12;i<=12;i++){ float w = exp(-float(i*i)/50.); c += texture(uTex, uv + uDir*float(i)/uRes).rgb*w; ws += w; }
  o = vec4(c/ws, 1.);
}`;
const FINAL = `#version 300 es
precision highp float; out vec4 o; uniform sampler2D uTex, uB1, uB2; uniform vec2 uRes; uniform float uZoom, uT, uSeed;
vec3 aces(vec3 x){ const float a=2.51,b=0.03,c=2.43,d=0.59,e=0.14; return clamp((x*(a*x+b))/(x*(c*x+d)+e),0.,1.); }
float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233)))*43758.5453); }
void main(){
  vec2 uv = gl_FragCoord.xy/uRes;
  vec3 c = vec3(0.);
  if (uZoom > 0.001){
    vec2 d = uv-0.5; float ws=0.;
    for(int i=0;i<24;i++){ float f = float(i)/23.; float w = 1.-f*0.5; c += texture(uTex, 0.5 + d*(1.-uZoom*f)).rgb*w; ws+=w; }
    c /= ws;
  } else c = texture(uTex, uv).rgb;
  c += texture(uB1, uv).rgb*0.22 + texture(uB2, uv).rgb*0.30;
  // grade: cool shadows, warm highlights
  float l = dot(c, vec3(0.2126,0.7152,0.0722));
  c = mix(c, c*vec3(0.92,1.0,1.10), 1.-smoothstep(0.0,0.25,l));
  c *= 1.15;
  c = aces(c);
  c = pow(c, vec3(1./2.2));
  // vignette
  vec2 q = (uv-0.5)*vec2(uRes.x/uRes.y,1.);
  c *= 1. - 0.42*smoothstep(0.25, 0.85, length(q));
  // film grain + dither
  float g = h(gl_FragCoord.xy + uSeed*17.13) - 0.5;
  c += g*0.022*(1.-c*0.6);
  o = vec4(c, 1.);
}`;

(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage();
  page.on('console', m => console.error('[page]', m.text()));
  await page.setContent(`<canvas id=c width=${W} height=${H}></canvas>`);
  const ok = await page.evaluate(({ sceneSrc, VS, DOF, DOWN, BLUR, FINAL, W, H, scale }) => {
    const cv = document.getElementById('c');
    const gl = cv.getContext('webgl2', { preserveDrawingBuffer: true, antialias: false });
    gl.getExtension('EXT_color_buffer_float'); gl.getExtension('OES_texture_float_linear');
    const prog = (fs) => {
      const p = gl.createProgram();
      for (const [t, s] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, fs]]) {
        const sh = gl.createShader(t); gl.shaderSource(sh, s); gl.compileShader(sh);
        if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(sh));
        gl.attachShader(p, sh);
      }
      gl.bindAttribLocation(p, 0, 'p'); gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      return p;
    };
    const vb = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, vb);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const tex = (w, h) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, w, h, 0, gl.RGBA, gl.FLOAT, null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      const f = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
      return { t, f, w, h }; };
    const S = {};
    S.scene = prog(sceneSrc); S.dof = prog(DOF); S.down = prog(DOWN); S.blur = prog(BLUR); S.fin = prog(FINAL);
    S.A = tex(W, H); S.B = tex(W, H);
    const w4 = Math.ceil(W / 4), h4 = Math.ceil(H / 4), w16 = Math.ceil(w4 / 4), h16 = Math.ceil(h4 / 4);
    S.d1 = tex(w4, h4); S.d1b = tex(w4, h4); S.d2 = tex(w16, h16); S.d2b = tex(w16, h16);
    S.drops = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, S.drops);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    S.W = W; S.H = H; S.scale = scale;
    window.S = S; window.gl = gl;
    const U = (p, n) => gl.getUniformLocation(p, n);
    window.U = U;
    window.drawTo = (target) => { if (target) { gl.bindFramebuffer(gl.FRAMEBUFFER, target.f); gl.viewport(0, 0, target.w, target.h); } else { gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, W, H); } gl.drawArrays(gl.TRIANGLES, 0, 3); };
    window.bindTex = (unit, t) => { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t); };
    return true;
  }, { sceneSrc, VS, DOF, DOWN, BLUR, FINAL, W, H, scale });

  const isPng = OUT.endsWith('.png');
  const ffArgs = ['-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', `${W}x${H}`, '-r', String(FPS), '-i', '-', '-vf', (W === 1080 ? 'vflip' : 'vflip,scale=1080:1350:flags=lanczos,unsharp=5:5:0.35:5:5:0.0')];
  if (isPng) ffArgs.push('-frames:v', '1', OUT);
  else ffArgs.push('-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', OUT);
  const ff = spawn('ffmpeg', ffArgs, { stdio: ['pipe', 'inherit', 'inherit'] });

  for (const f of frames) {
    const t0 = Date.now();
    const P = frameParams(f / FPS);
    const b64 = await page.evaluate(({ P, SPP, f }) => {
      const S = window.S, gl = window.gl, U = window.U;
      // droplets texture
      const N = Math.max(1, P.drops.length);
      const data = new Float32Array(N * 2 * 4);
      P.drops.forEach((d, i) => { data.set([d[0], d[1], d[2], d[3]], i * 4); data.set([d[4], d[5], d[6], d[7]], (N + i) * 4); });
      gl.bindTexture(gl.TEXTURE_2D, S.drops);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, N, 2, 0, gl.RGBA, gl.FLOAT, data);
      // scene (accumulate SPP jittered passes)
      gl.useProgram(S.scene);
      for (const [k, v] of Object.entries(P)) {
        if (k === 'drops' || k === 'zoomBlur') continue;
        const loc = U(S.scene, k); if (!loc) continue;
        if (Array.isArray(v)) gl.uniform3fv(loc, v); else gl.uniform1f(loc, v);
      }
      gl.uniform1i(U(S.scene, 'uNDrops'), P.drops.length);
      gl.uniform2f(U(S.scene, 'uRes'), S.W, S.H); gl.uniform1f(U(S.scene, 'uInvSpp'), 1 / SPP);
      gl.uniform1i(U(S.scene, 'uDrops'), 1); window.bindTex(1, S.drops);
      gl.bindFramebuffer(gl.FRAMEBUFFER, S.A.f); gl.viewport(0, 0, S.W, S.H);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
      const jit = [[0.25, 0.25], [-0.25, -0.25], [0.25, -0.25], [-0.25, 0.25], [0, 0]];
      for (let s = 0; s < SPP; s++) {
        const j = SPP === 1 ? [0, 0] : jit[s % jit.length];
        gl.uniform2f(U(S.scene, 'uJit'), j[0], j[1]);
        gl.blendColor(0, 0, 0, 0);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
      gl.disable(gl.BLEND);
      // DOF (divide accumulated by SPP inside: use uK scale and pre-divide by drawing pass) -> B
      gl.useProgram(S.dof);
      // normalise accumulation by copying through blend: simpler to scale in DOF shader
      gl.uniform1i(U(S.dof, 'uTex'), 0); window.bindTex(0, S.A.t);
      gl.uniform2f(U(S.dof, 'uRes'), S.W, S.H); gl.uniform1f(U(S.dof, 'uK'), S.scale);
      window.drawTo(S.B);
      // bloom
      gl.useProgram(S.down); gl.uniform1i(U(S.down, 'uTex'), 0); window.bindTex(0, S.B.t);
      gl.uniform2f(U(S.down, 'uSrc'), S.W, S.H); gl.uniform1f(U(S.down, 'uThr'), 0.55); window.drawTo(S.d1);
      gl.useProgram(S.blur); gl.uniform1i(U(S.blur, 'uTex'), 0);
      const blur2 = (a, b) => { gl.uniform2f(U(S.blur, 'uRes'), a.w, a.h);
        window.bindTex(0, a.t); gl.uniform2f(U(S.blur, 'uDir'), 1, 0); window.drawTo(b);
        window.bindTex(0, b.t); gl.uniform2f(U(S.blur, 'uDir'), 0, 1); window.drawTo(a); };
      blur2(S.d1, S.d1b);
      gl.useProgram(S.down); window.bindTex(0, S.d1.t); gl.uniform2f(U(S.down, 'uSrc'), S.d1.w, S.d1.h); gl.uniform1f(U(S.down, 'uThr'), 0.0); window.drawTo(S.d2);
      gl.useProgram(S.blur); blur2(S.d2, S.d2b); blur2(S.d2, S.d2b);
      // final
      gl.useProgram(S.fin);
      gl.uniform1i(U(S.fin, 'uTex'), 0); window.bindTex(0, S.B.t);
      gl.uniform1i(U(S.fin, 'uB1'), 1); window.bindTex(1, S.d1.t);
      gl.uniform1i(U(S.fin, 'uB2'), 2); window.bindTex(2, S.d2.t);
      gl.uniform2f(U(S.fin, 'uRes'), S.W, S.H); gl.uniform1f(U(S.fin, 'uZoom'), P.zoomBlur); gl.uniform1f(U(S.fin, 'uSeed'), f);
      window.drawTo(null);
      const px = new Uint8Array(S.W * S.H * 4);
      gl.readPixels(0, 0, S.W, S.H, gl.RGBA, gl.UNSIGNED_BYTE, px);
      let s = ''; const CH = 0x8000;
      for (let i = 0; i < px.length; i += CH) s += String.fromCharCode.apply(null, px.subarray(i, i + CH));
      return btoa(s);
    }, { P, SPP, f });
    const buf = Buffer.from(b64, 'base64');
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    console.error(`frame ${f} ${(Date.now() - t0) / 1000}s`);
    if (isPng) break;
  }
  ff.stdin.end();
  await new Promise(r => ff.on('close', r));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
