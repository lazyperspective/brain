import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { Reflector } from 'three/addons/objects/Reflector.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';

// ---------- deterministic random ----------
let seed = 1337;
const rnd = () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296);
const rr = (a, b) => a + (b - a) * rnd();

const W = 1920, H = 1080;
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(window.devicePixelRatio);
renderer.setSize(W, H);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x1a0b3a, 0.0075);

const camera = new THREE.PerspectiveCamera(36, W / H, 0.1, 2000);
camera.position.set(0.5, 2.5, 11.4);
camera.lookAt(0.25, 1.3, -1.0);
camera.layers.enable(1);

// ---------- helpers ----------
const glow = (c, i = 1) => new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(i), toneMapped: false });
const additive = (c, o = 1) => new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: o, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false });
function radialTex(stops) {
  const s = 256, cv = document.createElement('canvas'); cv.width = cv.height = s;
  const g = cv.getContext('2d'), gr = g.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
  stops.forEach(([p, c]) => gr.addColorStop(p, c)); g.fillStyle = gr; g.fillRect(0, 0, s, s);
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; return t;
}
const flareTex = radialTex([[0, 'rgba(255,255,255,1)'], [0.12, 'rgba(255,240,210,0.95)'], [0.35, 'rgba(255,150,90,0.35)'], [1, 'rgba(255,60,160,0)']]);
const softTex = radialTex([[0, 'rgba(255,255,255,1)'], [0.4, 'rgba(255,255,255,0.35)'], [1, 'rgba(255,255,255,0)']]);
function sprite(tex, color, size, pos, opacity = 1) {
  const m = new THREE.SpriteMaterial({ map: tex, color, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false });
  const s = new THREE.Sprite(m); s.scale.set(size, size, 1); s.position.copy(pos); s.layers.set(1); scene.add(s); return s;
}
function tube(points, radius, mat, seg = 64) {
  const curve = new THREE.CatmullRomCurve3(points);
  return new THREE.Mesh(new THREE.TubeGeometry(curve, seg, radius, 10, false), mat);
}

// ---------- sky ----------
const skyMat = new THREE.ShaderMaterial({
  side: THREE.BackSide, depthWrite: false, fog: false,
  uniforms: {},
  vertexShader: `varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0);} `,
  fragmentShader: `varying vec3 vP;
    void main(){
      float h = vP.y;
      vec3 top = vec3(0.020,0.012,0.070);
      vec3 mid = vec3(0.105,0.035,0.230);
      vec3 hor = vec3(0.420,0.080,0.420);
      vec3 c = mix(hor, mid, smoothstep(-0.05,0.18,h));
      c = mix(c, top, smoothstep(0.15,0.65,h));
      float glowBack = pow(max(0.0, -vP.z), 6.0) * smoothstep(0.35,-0.05,h);
      c += vec3(0.55,0.12,0.45) * glowBack * 0.55;
      c = mix(c, vec3(0.05,0.02,0.12), smoothstep(-0.05,-0.4,h));
      gl_FragColor = vec4(c,1.0);
    }`
});
scene.add(new THREE.Mesh(new THREE.SphereGeometry(900, 48, 32), skyMat));

// stars
{
  const n = 4000, pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    const u = rr(0.04, 1), th = rr(0, Math.PI * 2), r = 850;
    const y = u, rad = Math.sqrt(1 - y * y);
    pos.set([Math.cos(th) * rad * r, y * r, Math.sin(th) * rad * r], i * 3);
    const c = new THREE.Color().setHSL(rr(0.55, 0.92), 0.6, rr(0.6, 0.95));
    const b = Math.pow(rnd(), 3) * 1.6 + 0.25;
    col.set([c.r * b, c.g * b, c.b * b], i * 3);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 1.6, sizeAttenuation: false, vertexColors: true, fog: false, toneMapped: false, transparent: true, depthWrite: false })));
}

// giant RGB ring
const ringMat = new THREE.ShaderMaterial({
  fog: false, toneMapped: false, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  uniforms: { k: { value: 0.75 } },
  vertexShader: `varying vec3 vL; void main(){ vL = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0);} `,
  fragmentShader: `uniform float k; varying vec3 vL;
    vec3 hue(float h){ return clamp(abs(mod(h*6.0+vec3(0.,4.,2.),6.)-3.)-1.,0.,1.); }
    void main(){ float a = atan(vL.y, vL.x)/6.2831853 + 0.5;
      vec3 c = hue(a*1.0 + 0.62); c = mix(c, vec3(1.0,0.35,0.85), 0.25);
      gl_FragColor = vec4(c*1.25*k, 1.0); }`
});
const ring = new THREE.Mesh(new THREE.TorusGeometry(25, 0.36, 16, 256), ringMat);
ring.position.set(0.5, 5, -95); scene.add(ring);
const ring2 = new THREE.Mesh(new THREE.TorusGeometry(23.2, 0.1, 8, 256), ringMat.clone());
ring2.material.uniforms.k.value = 0.45; ring2.position.copy(ring.position); ring2.rotation.z = 0.6; scene.add(ring2);
sprite(softTex, 0x9a2bd0, 150, new THREE.Vector3(-2, 2, -110), 0.5);

// synthwave grid far below
{
  const m = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, fog: false, toneMapped: false,
    vertexShader: `varying vec3 vW; void main(){ vec4 w = modelMatrix*vec4(position,1.0); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `varying vec3 vW;
      void main(){ vec2 g = abs(fract(vW.xz/6.0-0.5)-0.5)/fwidth(vW.xz/6.0);
        float l = 1.0 - min(min(g.x,g.y),1.0);
        float d = length(vW.xz - vec2(0.0,10.0));
        float f = exp(-d*0.012);
        vec3 c = mix(vec3(1.0,0.2,0.8), vec3(0.2,0.8,1.0), smoothstep(-200.0,40.0,vW.z));
        gl_FragColor = vec4(c*l*1.4*f + vec3(0.12,0.02,0.18)*f*0.6, (l*0.95+0.25)*f); }`
  });
  const p = new THREE.Mesh(new THREE.PlaneGeometry(1200, 1200), m);
  p.rotation.x = -Math.PI / 2; p.position.y = -30; scene.add(p);
}

// low-poly mountains
{
  const mat = new THREE.MeshStandardMaterial({ color: 0x1a0c33, roughness: 0.9, flatShading: true, emissive: 0x12052a });
  const edge = new THREE.LineBasicMaterial({ color: 0xff4fd8, transparent: true, opacity: 0.55, toneMapped: false, fog: false });
  for (let i = 0; i < 16; i++) {
    const a = -Math.PI / 2 + rr(-1.3, 1.3), d = rr(380, 560);
    const h = rr(30, 70), r = rr(45, 90);
    const g = new THREE.ConeGeometry(r, h, 5 + Math.floor(rr(0, 3)), 1);
    const m = new THREE.Mesh(g, mat);
    m.position.set(Math.cos(a) * d, -45 + h / 2, Math.sin(a) * d);
    m.rotation.y = rr(0, 3); scene.add(m);
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(g, 20), edge); e.position.copy(m.position); e.rotation.copy(m.rotation); scene.add(e);
  }
}

// ---------- arena ----------
const R = 9;
{
  // rock underside
  const g = new THREE.ConeGeometry(R * 0.98, 8, 8, 7, true);
  const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const y = p.getY(i); const t = (4 - y) / 8;
    if (t > 0.02) { p.setX(i, p.getX(i) * (1 + rr(-0.12, 0.12))); p.setZ(i, p.getZ(i) * (1 + rr(-0.12, 0.12))); p.setY(i, y + rr(-0.35, 0.35)); }
  }
  g.computeVertexNormals();
  const rock = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: 0x2a1546, roughness: 0.85, flatShading: true, emissive: 0x0d0420 }));
  rock.rotation.x = Math.PI; rock.rotation.y = Math.PI / 8; rock.position.y = -4.6; scene.add(rock);
  // slab
  const slab = new THREE.Mesh(new THREE.CylinderGeometry(R, R * 0.97, 0.6, 8, 1), new THREE.MeshStandardMaterial({ color: 0x1b1238, roughness: 0.6, metalness: 0.3 }));
  slab.rotation.y = Math.PI / 8; slab.position.y = -0.3; slab.receiveShadow = true; scene.add(slab);
  // embedded crystals in the rock
  for (let i = 0; i < 26; i++) {
    const a = rr(0, Math.PI * 2), y = rr(-5.5, -0.9), rad = (R * 0.98) * (1 - (-(y) - 0.6) / 8) * 0.98;
    const c = new THREE.Mesh(new THREE.OctahedronGeometry(rr(0.12, 0.35)), glow([0x18e6ff, 0xff4fd8, 0x8a5cff][i % 3], 1.6));
    c.position.set(Math.cos(a) * rad, y, Math.sin(a) * rad); c.rotation.set(rr(0, 3), rr(0, 3), 0); scene.add(c);
  }
  // neon octagon rim (gradient)
  const pts = [];
  for (let i = 0; i <= 8; i++) { const a = Math.PI / 8 + i * Math.PI / 4 + Math.PI / 8; pts.push(new THREE.Vector3(Math.cos(a) * R * 1.003, 0.02, Math.sin(a) * R * 1.003)); }
  const curve = new THREE.CurvePath(); for (let i = 0; i < 8; i++) curve.add(new THREE.LineCurve3(pts[i], pts[i + 1]));
  const tg = new THREE.TubeGeometry(curve, 400, 0.055, 8, true);
  const cols = new Float32Array(tg.attributes.position.count * 3), tp = tg.attributes.position;
  for (let i = 0; i < tp.count; i++) {
    const a = Math.atan2(tp.getZ(i), tp.getX(i)) / (Math.PI * 2) + 0.5;
    const c = new THREE.Color().setHSL((a * 1.0 + 0.78) % 1, 1, 0.55).multiplyScalar(3.2);
    cols.set([c.r, c.g, c.b], i * 3);
  }
  tg.setAttribute('color', new THREE.BufferAttribute(cols, 3));
  scene.add(new THREE.Mesh(tg, new THREE.MeshBasicMaterial({ vertexColors: true, toneMapped: false })));
  const lower = new THREE.Mesh(tg.clone(), new THREE.MeshBasicMaterial({ vertexColors: true, toneMapped: false, transparent: true, opacity: 0.45 }));
  lower.position.y = -0.62; lower.scale.set(0.97, 1, 0.97); scene.add(lower);

  // reflective floor
  const fg = new THREE.CircleGeometry(R, 8); fg.rotateZ(Math.PI / 8);
  const mirror = new Reflector(fg, { textureWidth: 2048, textureHeight: 1152, color: 0x3a3452, clipBias: 0.003 });
  mirror.rotation.x = -Math.PI / 2; mirror.position.y = 0.0; scene.add(mirror);

  // floor overlay texture: tinted glass with neon grid, emblem, cracks
  const S = 2048, cv = document.createElement('canvas'); cv.width = cv.height = S;
  const g2 = cv.getContext('2d');
  const W2C = (x, z) => [(x / R * 0.5 + 0.5) * S, (z / R * 0.5 + 0.5) * S];
  g2.fillStyle = 'rgba(14,10,42,0.80)'; g2.fillRect(0, 0, S, S);
  // subtle panel variation
  const cell = 1.1;
  for (let i = -9; i <= 9; i++) for (let j = -9; j <= 9; j++) {
    const [x0, y0] = W2C(i * cell, j * cell);
    const v = rnd(); if (v < 0.18) { g2.fillStyle = `rgba(${40 + v * 120 | 0},20,${90 + v * 200 | 0},0.25)`; g2.fillRect(x0, y0, cell / R / 2 * S, cell / R / 2 * S); }
  }
  // grid
  for (let i = -9; i <= 9; i++) {
    const major = i % 3 === 0;
    g2.strokeStyle = major ? 'rgba(130,110,255,0.95)' : 'rgba(80,140,255,0.55)';
    g2.lineWidth = major ? 4 : 2;
    let [a, b] = W2C(i * cell, -R); let [c, d] = W2C(i * cell, R);
    g2.beginPath(); g2.moveTo(a, b); g2.lineTo(c, d); g2.stroke();
    [a, b] = W2C(-R, i * cell); [c, d] = W2C(R, i * cell);
    g2.beginPath(); g2.moveTo(a, b); g2.lineTo(c, d); g2.stroke();
  }
  // neon sweep band
  const sw = g2.createLinearGradient(S * 0.15, S * 0.9, S * 0.55, S * 0.1);
  sw.addColorStop(0, 'rgba(24,230,255,0)'); sw.addColorStop(0.47, 'rgba(24,230,255,0)'); sw.addColorStop(0.5, 'rgba(24,230,255,0.35)'); sw.addColorStop(0.53, 'rgba(24,230,255,0)'); sw.addColorStop(1, 'rgba(24,230,255,0)');
  g2.fillStyle = sw; g2.fillRect(0, 0, S, S);
  // emblem
  const [ex, ey] = W2C(0, 0), px = S / (2 * R);
  g2.shadowColor = '#ff4fd8'; g2.shadowBlur = 18;
  g2.strokeStyle = 'rgba(255,79,216,0.95)'; g2.lineWidth = 7; g2.beginPath(); g2.arc(ex, ey, 3.0 * px, 0, 7); g2.stroke();
  g2.lineWidth = 3; g2.beginPath(); g2.arc(ex, ey, 2.55 * px, 0, 7); g2.stroke();
  for (let i = 0; i < 48; i++) { const a = i / 48 * Math.PI * 2, r1 = 2.6 * px, r2 = (i % 4 ? 2.78 : 2.95) * px; g2.beginPath(); g2.moveTo(ex + Math.cos(a) * r1, ey + Math.sin(a) * r1); g2.lineTo(ex + Math.cos(a) * r2, ey + Math.sin(a) * r2); g2.stroke(); }
  g2.strokeStyle = 'rgba(24,230,255,0.9)'; g2.lineWidth = 5;
  g2.beginPath(); for (let i = 0; i <= 6; i++) { const a = i / 6 * Math.PI * 2 + 0.3; const x = ex + Math.cos(a) * 1.6 * px, y = ey + Math.sin(a) * 1.6 * px; i ? g2.lineTo(x, y) : g2.moveTo(x, y); } g2.stroke();
  // cracks under Glitch
  const [cx, cy] = W2C(1.8, 0.1);
  g2.strokeStyle = 'rgba(255,120,235,1)'; g2.shadowColor = '#ff4fd8'; g2.shadowBlur = 24;
  for (let k = 0; k < 11; k++) {
    let a = k / 11 * Math.PI * 2 + rr(-0.2, 0.2), x = cx, y = cy, len = rr(1.2, 3.4) * px;
    g2.lineWidth = rr(3, 6); g2.beginPath(); g2.moveTo(x, y);
    for (let s = 0; s < 8; s++) { a += rr(-0.5, 0.5); x += Math.cos(a) * len / 8; y += Math.sin(a) * len / 8; g2.lineTo(x, y); }
    g2.stroke();
  }
  g2.shadowBlur = 0;
  const ft = new THREE.CanvasTexture(cv); ft.colorSpace = THREE.SRGBColorSpace; ft.anisotropy = 8;
  const overlay = new THREE.Mesh(fg.clone(), new THREE.MeshStandardMaterial({ map: ft, emissiveMap: ft, emissive: 0xffffff, emissiveIntensity: 1.3, transparent: true, roughness: 0.6, metalness: 0.0, depthWrite: false }));
  overlay.rotation.x = -Math.PI / 2; overlay.position.y = 0.004; overlay.receiveShadow = true; scene.add(overlay);
  // shadow catcher (darkens contact areas)
  const sc = new THREE.Mesh(fg.clone(), new THREE.ShadowMaterial({ opacity: 0.55 }));
  sc.rotation.x = -Math.PI / 2; sc.position.y = 0.006; sc.receiveShadow = true; scene.add(sc);
}

// pylons with floating crystals
const crystalCols = [0xff3355, 0x33ff99, 0x3388ff];
[[-6.6, -4.4], [6.4, -4.8]].forEach(([x, z], k) => {
  const p = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.6, 4.4, 6), new THREE.MeshStandardMaterial({ color: 0x241a44, metalness: 0.7, roughness: 0.3 }));
  p.position.set(x, 2.2, z); p.castShadow = true; scene.add(p);
  for (let s = 0; s < 4; s++) { const st = new THREE.Mesh(new THREE.CylinderGeometry(0.47, 0.47, 0.06, 6), glow(k ? 0xff4fd8 : 0x18e6ff, 2)); st.position.set(x, 0.8 + s * 0.95, z); scene.add(st); }
  crystalCols.forEach((c, i) => {
    const a = i / 3 * Math.PI * 2 + k;
    const cr = new THREE.Mesh(new THREE.OctahedronGeometry(0.32), glow(c, 2.2));
    cr.scale.y = 1.6; cr.position.set(x + Math.cos(a) * 0.9, 4.6 + Math.sin(a * 2) * 0.25, z + Math.sin(a) * 0.9); cr.rotation.y = a; scene.add(cr);
    const l = new THREE.PointLight(c, 6, 7, 2); l.position.copy(cr.position); scene.add(l);
    sprite(softTex, c, 1.6, cr.position, 0.6);
  });
});

// floating rocks
for (let i = 0; i < 14; i++) {
  const a = rr(-Math.PI, 0.2), d = rr(11, 22);
  const m = new THREE.Mesh(new THREE.DodecahedronGeometry(rr(0.4, 1.4), 0), new THREE.MeshStandardMaterial({ color: 0x2a1748, roughness: 0.9, flatShading: true }));
  m.position.set(Math.cos(a) * d, rr(-3, 6), Math.sin(a) * d - 2); m.rotation.set(rr(0, 3), rr(0, 3), rr(0, 3)); scene.add(m);
  const t = new THREE.Mesh(new THREE.TorusGeometry(m.geometry.parameters.radius * 0.9, 0.025, 4, 24), glow(i % 2 ? 0xff4fd8 : 0x18e6ff, 1.5));
  t.position.copy(m.position); t.rotation.x = Math.PI / 2; t.position.y += 0.1; scene.add(t);
}

// THE CORE (boss teaser) in the sky
{
  const core = new THREE.Group(); core.position.set(17, 10.5, -62); core.scale.setScalar(0.62); scene.add(core);
  const cm = new THREE.MeshStandardMaterial({ color: 0x1c1834, metalness: 0.85, roughness: 0.25, emissive: 0x05030c });
  const box = new RoundedBoxGeometry(1, 1, 1, 2, 0.12);
  for (let i = 0; i < 420; i++) {
    const u = rr(-1, 1), th = rr(0, Math.PI * 2), s = Math.sqrt(1 - u * u);
    const dir = new THREE.Vector3(Math.cos(th) * s, u, Math.sin(th) * s);
    if (dir.z > 0.55 && Math.abs(dir.y) < 0.45) continue; // open seam facing us
    const r = 6 + rr(-0.3, 0.6) + (rnd() < 0.08 ? rr(1, 4) : 0);
    const m = new THREE.Mesh(box, cm); m.position.copy(dir.multiplyScalar(r));
    m.lookAt(0, 0, 0); m.scale.setScalar(rr(0.7, 1.3)); core.add(m);
  }
  const heart = new THREE.Mesh(new THREE.IcosahedronGeometry(3.2, 1), glow(0xff2a8a, 2.6)); core.add(heart);
  const hs = sprite(softTex, 0xff3aa0, 22, core.position, 0.45);
  const cl = new THREE.PointLight(0xff3aa0, 400, 40, 2); core.add(cl);
}

// ---------- characters ----------
const coral = 0xd97757;
function blockFighter({ color, w = 1.7, h = 1.45, d = 1.5, rough = 0.42, emissive = 0x000000, physical = {} }) {
  const g = new THREE.Group();
  const mat = new THREE.MeshPhysicalMaterial({ color, roughness: rough, clearcoat: 0.35, clearcoatRoughness: 0.35, sheen: 0.4, sheenColor: new THREE.Color(0xffd0b8), emissive, ...physical });
  const body = new THREE.Mesh(new RoundedBoxGeometry(w, h, d, 6, 0.24), mat);
  body.position.y = h / 2 + 0.17; body.castShadow = true; body.receiveShadow = true; g.add(body);
  const footMat = new THREE.MeshPhysicalMaterial({ color: new THREE.Color(color).multiplyScalar(0.62), roughness: 0.5 });
  [[1, 1], [1, -1], [-1, 1], [-1, -1]].forEach(([sx, sz]) => {
    const f = new THREE.Mesh(new RoundedBoxGeometry(0.42, 0.24, 0.42, 3, 0.09), footMat);
    f.position.set(sx * w * 0.28, 0.12, sz * d * 0.27); f.castShadow = true; g.add(f);
  });
  return { g, body, mat, w, h, d };
}

// Face on local +x side of the body
function face(body, w, h, { eye = 0xffffff, pupil = 0x1a1030, angry = true, glowEye = null, mouth = 'grit', blush = true }) {
  const fx = w / 2 + 0.006, fy = h * 0.08;
  const grp = new THREE.Group(); body.add(grp);
  [-1, 1].forEach(s => {
    const z = s * 0.33;
    if (glowEye) {
      const e = new THREE.Mesh(new THREE.SphereGeometry(0.22, 32, 16), glow(glowEye, 3.2)); e.scale.set(0.3, 0.8, 1.2); e.position.set(fx, fy + 0.06, z); grp.add(e);
      const sl = new THREE.Mesh(new THREE.BoxGeometry(0.02, 0.26, 0.05), glow(0xffffff, 3)); sl.position.set(fx + 0.06, fy + 0.06, z); grp.add(sl);
    } else {
      const e = new THREE.Mesh(new THREE.SphereGeometry(0.2, 32, 16), new THREE.MeshPhysicalMaterial({ color: eye, roughness: 0.1, clearcoat: 1 }));
      e.scale.set(0.35, 1.05, 0.9); e.position.set(fx, fy + 0.05, z); grp.add(e);
      const p = new THREE.Mesh(new THREE.SphereGeometry(0.12, 32, 16), new THREE.MeshPhysicalMaterial({ color: pupil, roughness: 0.05, clearcoat: 1 }));
      p.scale.set(0.35, 1.0, 0.85); p.position.set(fx + 0.045, fy + 0.02, z + s * -0.02); grp.add(p);
      const hl = new THREE.Mesh(new THREE.SphereGeometry(0.04, 16, 8), glow(0xffffff, 1.5)); hl.position.set(fx + 0.085, fy + 0.1, z - 0.04); grp.add(hl);
    }
    // brow
    const b = new THREE.Mesh(new RoundedBoxGeometry(0.06, 0.08, 0.36, 2, 0.03), new THREE.MeshStandardMaterial({ color: 0x2a1020, roughness: 0.6 }));
    b.position.set(fx + 0.02, fy + 0.34, z + s * 0.02); b.rotation.x = angry ? -s * 0.42 : 0; grp.add(b);
    if (blush) {
      const bl = new THREE.Mesh(new THREE.CircleGeometry(0.11, 24), new THREE.MeshBasicMaterial({ color: 0xff6f8a, transparent: true, opacity: 0.55 }));
      bl.position.set(fx + 0.002, fy - 0.2, z + s * 0.13); bl.rotation.y = Math.PI / 2; bl.scale.x = 1.4; grp.add(bl);
    }
  });
  if (mouth === 'grit') {
    const m = new THREE.Mesh(new RoundedBoxGeometry(0.05, 0.14, 0.34, 2, 0.04), new THREE.MeshStandardMaterial({ color: 0x2a0a14 })); m.position.set(fx, fy - 0.24, 0); grp.add(m);
    const t = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.04, 0.28), new THREE.MeshStandardMaterial({ color: 0xffffff })); t.position.set(fx + 0.02, fy - 0.215, 0); grp.add(t);
  } else if (mouth === 'o') {
    const m = new THREE.Mesh(new THREE.SphereGeometry(0.1, 24, 12), new THREE.MeshStandardMaterial({ color: 0x14081c })); m.scale.set(0.3, 1.2, 0.9); m.position.set(fx, fy - 0.26, 0.02); grp.add(m);
  }
  return grp;
}

// --- HERO ---
const hero = blockFighter({ color: coral, emissive: 0x1c0703 });
const heroRoot = new THREE.Group(); heroRoot.position.set(-1.55, 0.35, 0.55); heroRoot.rotation.y = -0.42; scene.add(heroRoot);
heroRoot.add(hero.g);
hero.g.rotation.z = -0.2;                 // lean into the punch
hero.g.scale.set(1.1, 0.93, 1.0);        // stretch forward
face(hero.body, hero.w, hero.h, { angry: true, mouth: 'grit' });
// headband
{
  const band = new THREE.Mesh(new RoundedBoxGeometry(hero.w + 0.05, 0.17, hero.d + 0.05, 4, 0.1), new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.55, sheen: 1, sheenColor: new THREE.Color(0xffe6e0) }));
  band.position.y = hero.h * 0.33; band.castShadow = true; hero.body.add(band);
  const tailMat = new THREE.MeshPhysicalMaterial({ color: 0xfff6f0, roughness: 0.6, sheen: 1, side: THREE.DoubleSide });
  [0.1, -0.12].forEach((zo, i) => {
    const base = new THREE.Vector3(-hero.w / 2 - 0.02, hero.h * 0.33, zo);
    const pts = []; for (let k = 0; k <= 8; k++) { const t = k / 8; pts.push(new THREE.Vector3(base.x - t * 2.3, base.y + 0.25 * t + Math.sin(t * 7 + i * 1.7) * 0.18 * t, base.z + zo * 3 * t + Math.cos(t * 5 + i) * 0.12 * t)); }
    const m = tube(pts, 0.065, tailMat, 48); m.scale.set(1, 1, 1); m.castShadow = true; hero.body.add(m);
  });
}
// afterimages
for (let k = 1; k <= 3; k++) {
  const ghost = new THREE.Mesh(new RoundedBoxGeometry(hero.w, hero.h, hero.d, 3, 0.24), additive(k % 2 ? 0xff7a4a : 0xff3d8a, 0.07 / k + 0.02));
  ghost.position.set(-1.55 - k * 1.05, 0.35 + hero.h / 2 + 0.17 + k * 0.03, 0.55 + k * 0.3); ghost.rotation.y = -0.42; ghost.rotation.z = -0.2; scene.add(ghost);
}

// --- GLITCH (alter ego) ---
const glitch = blockFighter({ color: 0x241a44, rough: 0.5, emissive: 0x0a031a, physical: { sheenColor: new THREE.Color(0xa070ff) } });
const glRoot = new THREE.Group(); glRoot.position.set(1.85, 0.12, 0.05); glRoot.rotation.y = -2.25; scene.add(glRoot);
glRoot.add(glitch.g);
glitch.g.rotation.z = 0.3; glitch.g.scale.set(0.9, 1.06, 1.06);      // thrown back, squashed by impact
face(glitch.body, glitch.w, glitch.h, { glowEye: 0xff2ad4, angry: true, mouth: 'o', blush: false });
{
  const band = new THREE.Mesh(new RoundedBoxGeometry(glitch.w + 0.05, 0.16, glitch.d + 0.05, 4, 0.1), glow(0xff2ad4, 1.4));
  band.position.y = glitch.h * 0.33; glitch.body.add(band);
  // torn tails
  for (let i = 0; i < 4; i++) {
    const base = new THREE.Vector3(-glitch.w / 2, glitch.h * 0.33, rr(-0.2, 0.2));
    const pts = []; for (let k = 0; k <= 5; k++) { const t = k / 5; pts.push(new THREE.Vector3(base.x - t * rr(0.6, 1.3), base.y + t * rr(-0.2, 0.6), base.z + t * rr(-0.6, 0.6))); }
    glitch.body.add(tube(pts, 0.035, glow(0xff2ad4, 1.2), 20));
  }
  // corrupted pixels on the body + flying off
  const pxGeo = new THREE.BoxGeometry(0.09, 0.09, 0.09);
  for (let i = 0; i < 90; i++) {
    const side = Math.floor(rr(0, 3));
    const p = new THREE.Vector3(rr(-0.8, 0.8), rr(-0.65, 0.65), rr(-0.7, 0.7));
    if (side === 0) p.z = 0.76; else if (side === 1) p.y = 0.73; else p.x = -0.86;
    const fly = rnd() < 0.45; if (fly) p.add(new THREE.Vector3(rr(-1.8, -0.3), rr(0, 1.2), rr(-0.6, 0.9)));
    const m = new THREE.Mesh(pxGeo, glow(rnd() < 0.5 ? 0x18e6ff : 0xff2ad4, fly ? 2 : 1.4)); m.position.copy(p); m.scale.setScalar(fly ? rr(0.6, 1.4) : 1); glitch.body.add(m);
  }
}
{
  const ol = new THREE.Mesh(new RoundedBoxGeometry(glitch.w, glitch.h, glitch.d, 4, 0.24), new THREE.MeshBasicMaterial({ color: new THREE.Color(0xff2ad4).multiplyScalar(1.6), side: THREE.BackSide, toneMapped: false }));
  ol.scale.setScalar(1.045); glitch.body.add(ol);
}
// RGB ghost copies of Glitch
[[0xff2050, -0.16, 0.05], [0x18e6ff, 0.16, -0.06]].forEach(([c, ox, oy]) => {
  const gg = new THREE.Mesh(new RoundedBoxGeometry(glitch.w, glitch.h, glitch.d, 3, 0.24), additive(c, 0.05));
  gg.position.set(ox, glitch.h / 2 + 0.17 + oy, ox * 0.6); glitch.g.add(gg);
});
// glitch tear slices (horizontal offset bands)
for (let i = 0; i < 4; i++) {
  const sl = new THREE.Mesh(new THREE.BoxGeometry(glitch.w * 1.02, 0.06, glitch.d * 1.02), additive(i % 2 ? 0x18e6ff : 0xff2ad4, 0.35));
  sl.position.set(rr(-0.35, 0.35), 0.4 + rr(0, 1.1), rr(-0.2, 0.2)); glitch.g.add(sl);
}

// --- rubber-hose punch ---
scene.updateMatrixWorld(true);
const shoulder = hero.body.localToWorld(new THREE.Vector3(hero.w * 0.32, -0.42, hero.d * 0.46));
const target = glitch.body.localToWorld(new THREE.Vector3(glitch.w / 2 + 0.05, -0.3, -0.42));
const fistPos = target.clone().lerp(shoulder, 0.1);
{
  const mid = shoulder.clone().lerp(fistPos, 0.5).add(new THREE.Vector3(0, -0.05, 0.45));
  const arm = tube([shoulder, mid, fistPos], 0.1, hero.mat, 48); arm.castShadow = true; scene.add(arm);
  const fist = new THREE.Mesh(new RoundedBoxGeometry(0.55, 0.5, 0.5, 4, 0.17), hero.mat);
  fist.position.copy(fistPos); fist.lookAt(target); fist.castShadow = true; scene.add(fist);
  // knuckle line
  const kn = new THREE.Mesh(new THREE.BoxGeometry(0.02, 0.32, 0.03), new THREE.MeshStandardMaterial({ color: 0x8a3a24 }));
  kn.position.copy(fistPos); kn.lookAt(target); kn.translateZ(0.25); scene.add(kn);
}

const FX = !location.search.includes('nofx');
if (FX) {
// ---------- impact effects ----------
const hit = target.clone();
const hitLight = new THREE.PointLight(0xffd6a8, 6, 5, 2); hitLight.position.copy(hit).lerp(shoulder, 0.25); scene.add(hitLight);
sprite(flareTex, 0xffffff, 0.8, hit, 0.8);
sprite(softTex, 0xff4fd8, 1.4, hit, 0.18);
sprite(softTex, 0x18e6ff, 1.6, hit.clone().add(new THREE.Vector3(0.25, 0.1, 0)), 0.3);
// star streaks
{
  const dir0 = target.clone().sub(shoulder).normalize();
  for (let i = 0; i < 16; i++) {
    const a = i / 16 * Math.PI * 2 + rr(-0.1, 0.1);
    const len = (i % 3 === 0 ? rr(1.0, 1.7) : rr(0.4, 0.9));
    const m = new THREE.Mesh(new THREE.BoxGeometry(len, i % 3 === 0 ? 0.045 : 0.025, 0.025), glow(i % 4 === 0 ? 0xff9ef2 : i % 4 === 1 ? 0xa8f6ff : 0xfff1d6, 4));
    // plane perpendicular to the punch direction
    const up = new THREE.Vector3(0, 1, 0), side = new THREE.Vector3().crossVectors(dir0, up).normalize(), up2 = new THREE.Vector3().crossVectors(side, dir0).normalize();
    const v = side.clone().multiplyScalar(Math.cos(a)).add(up2.clone().multiplyScalar(Math.sin(a))).add(dir0.clone().multiplyScalar(1.1)).normalize();
    m.position.copy(hit).add(v.clone().multiplyScalar(len / 2 + 0.25));
    m.quaternion.setFromUnitVectors(new THREE.Vector3(1, 0, 0), v); scene.add(m);
  }
  // shockwave ring around the punch axis
  const sw = new THREE.Mesh(new THREE.TorusGeometry(0.85, 0.03, 8, 96), additive(0xfff0ff, 0.35));
  sw.position.copy(hit).add(dir0.clone().multiplyScalar(0.3)); sw.lookAt(sw.position.clone().add(dir0)); scene.add(sw);
  const sw2 = new THREE.Mesh(new THREE.TorusGeometry(1.75, 0.022, 8, 96), additive(0x18e6ff, 0.0));
  sw2.position.copy(hit).add(dir0.clone().multiplyScalar(0.55)); sw2.lookAt(sw2.position.clone().add(dir0)); scene.add(sw2);
  const sw3 = new THREE.Mesh(new THREE.TorusGeometry(2.2, 0.016, 8, 96), additive(0xff2ad4, 0.0));
  sw3.position.copy(hit).add(dir0.clone().multiplyScalar(0.8)); sw3.lookAt(sw3.position.clone().add(dir0)); scene.add(sw3);
}
// floor shockwave rings under Glitch
[[1.4, 0xff2ad4, 0.9], [2.3, 0x18e6ff, 0.55], [3.3, 0x8a5cff, 0.35]].forEach(([r, c, o]) => {
  const m = new THREE.Mesh(new THREE.RingGeometry(r, r + 0.07, 128), additive(c, o)); m.rotation.x = -Math.PI / 2; m.position.set(1.9, 0.03, 0.1); scene.add(m);
});
// debris: popped floor tiles and sparks
{
  const tileMat = new THREE.MeshStandardMaterial({ color: 0x1b1240, roughness: 0.35, metalness: 0.5 });
  for (let i = 0; i < 10; i++) {
    const t = new THREE.Mesh(new THREE.BoxGeometry(rr(0.25, 0.5), 0.08, rr(0.25, 0.5)), tileMat);
    const a = rr(-0.2, Math.PI + 0.2), r = rr(1.4, 2.6);
    t.position.set(1.9 + Math.cos(a) * r * 1.1, rr(0.1, 1.2), 0.1 - Math.sin(a) * r * 0.9); t.rotation.set(rr(0, 3), rr(0, 3), rr(0, 3)); t.castShadow = true; scene.add(t);
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(t.geometry), new THREE.LineBasicMaterial({ color: i % 2 ? 0xff4fd8 : 0x18e6ff, toneMapped: false })); e.position.copy(t.position); e.rotation.copy(t.rotation); scene.add(e);
  }
  const n = 220, pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
  const dir0 = target.clone().sub(shoulder).normalize();
  for (let i = 0; i < n; i++) {
    const v = new THREE.Vector3(rr(-1, 1), rr(-0.6, 1), rr(-1, 1)).normalize().add(dir0.clone().multiplyScalar(0.9)).normalize();
    const d = Math.pow(rnd(), 0.8) * 2.6 + 0.7;
    pos.set([hit.x + v.x * d, hit.y + v.y * d, hit.z + v.z * d], i * 3);
    const c = new THREE.Color([0xfff0d0, 0xff8ef0, 0x9ff4ff, 0xffb070][i % 4]).multiplyScalar(1.6);
    col.set([c.r, c.g, c.b], i * 3);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 0.04, vertexColors: true, toneMapped: false, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })));
}
// speed lines behind the hero
for (let i = 0; i < 26; i++) {
  const len = rr(1.5, 4.5);
  const m = new THREE.Mesh(new THREE.BoxGeometry(len, 0.018, 0.018), additive(i % 3 ? 0xffb08a : 0xffffff, rr(0.3, 0.7)));
  m.position.set(-2.4 - len / 2 - rr(0, 2), rr(0.4, 2.2), 0.55 + rr(-0.9, 1.2) + 1.2); m.rotation.y = -0.42; scene.add(m);
}
}
// ambient motes / dust
{
  const n = 1400, pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) pos.set([rr(-14, 14), rr(-1, 9), rr(-14, 7)], i * 3);
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 0.035, color: 0xd7b8ff, transparent: true, opacity: 0.7, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false })));
}

// ---------- background fighters ----------
// BRICK: heavy stone block with raised hammer
{
  const g = new THREE.Group(); g.position.set(-5.6, 0, -5.6); g.rotation.y = -0.5; scene.add(g);
  const stone = new THREE.MeshStandardMaterial({ color: 0x6e6a7e, roughness: 0.95, flatShading: true });
  const bg = new RoundedBoxGeometry(2.5, 2.2, 2.3, 3, 0.18); const p = bg.attributes.position;
  for (let i = 0; i < p.count; i++) { p.setX(i, p.getX(i) + rr(-0.04, 0.04)); p.setY(i, p.getY(i) + rr(-0.04, 0.04)); }
  bg.computeVertexNormals();
  const b = new THREE.Mesh(bg, stone); b.position.y = 1.3; b.castShadow = true; g.add(b);
  [[0.7, 0.7], [0.7, -0.7], [-0.7, 0.7], [-0.7, -0.7]].forEach(([x, z]) => { const f = new THREE.Mesh(new RoundedBoxGeometry(0.6, 0.3, 0.6, 2, 0.1), stone); f.position.set(x, 0.15, z); g.add(f); });
  [-0.45, 0.45].forEach(z => { const e = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.14, 0.38), glow(0xff8a2a, 2.5)); e.position.set(1.26, 1.65, z); e.rotation.x = z > 0 ? -0.3 : 0.3; g.add(e); });
  const h = new THREE.Group(); h.position.set(0.3, 2.3, -1.0); h.rotation.z = 0.5; h.rotation.x = -0.3; g.add(h);
  const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 2.4, 12), new THREE.MeshStandardMaterial({ color: 0x3a2a24, roughness: 0.8 })); handle.position.y = 1.2; h.add(handle);
  const head = new THREE.Mesh(new RoundedBoxGeometry(1.5, 0.8, 0.8, 3, 0.08), new THREE.MeshStandardMaterial({ color: 0x8a8698, roughness: 0.4, metalness: 0.7 })); head.position.y = 2.5; h.add(head);
  const rim = new THREE.Mesh(new THREE.BoxGeometry(1.52, 0.06, 0.82), glow(0xff8a2a, 2)); rim.position.y = 2.5; h.add(rim);
}
// ZIP: small yellow speedster mid-dash
{
  const g = new THREE.Group(); g.position.set(5.0, 1.9, -3.4); g.rotation.set(0.2, -2.4, 0.3); scene.add(g);
  const z = new THREE.Mesh(new RoundedBoxGeometry(0.75, 0.68, 0.7, 4, 0.16), new THREE.MeshPhysicalMaterial({ color: 0xffd23a, roughness: 0.35, clearcoat: 0.6, emissive: 0x2a1a00 }));
  z.castShadow = true; g.add(z);
  [-0.15, 0.15].forEach(s => { const e = new THREE.Mesh(new THREE.SphereGeometry(0.07, 16, 8), new THREE.MeshStandardMaterial({ color: 0x1a1020 })); e.position.set(0.38, 0.08, s); g.add(e); });
  for (let i = 0; i < 9; i++) { const l = new THREE.Mesh(new THREE.BoxGeometry(rr(1, 2.5), 0.015, 0.015), additive(0xffe27a, 0.6)); l.position.set(-rr(0.8, 1.8), rr(-0.3, 0.3), rr(-0.3, 0.3)); g.add(l); }
  sprite(softTex, 0xffc23a, 1.6, g.position, 0.35);
}
// MIRROR: glass block
{
  const m = new THREE.Mesh(new RoundedBoxGeometry(1.9, 1.75, 1.8, 5, 0.25), new THREE.MeshPhysicalMaterial({ color: 0xdff6ff, roughness: 0.04, transmission: 1, thickness: 1.2, ior: 1.45, iridescence: 1, iridescenceIOR: 1.3, clearcoat: 1, transparent: true }));
  m.position.set(6.3, 1.05, -7.2); m.rotation.y = -0.6; m.castShadow = true; scene.add(m);
  const edges = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1.9, 1.75, 1.8)), new THREE.LineBasicMaterial({ color: 0xb8f4ff, transparent: true, opacity: 0.5, toneMapped: false }));
  edges.position.copy(m.position); edges.rotation.copy(m.rotation); scene.add(edges);
  [-0.35, 0.35].forEach(z => { const e = new THREE.Mesh(new THREE.SphereGeometry(0.1, 16, 8), glow(0xc8fbff, 2.5)); e.position.set(0.96, 0.15, z); m.add(e); });
}

// ---------- lights ----------
scene.add(new THREE.HemisphereLight(0x6b4cff, 0xff2a8a, 0.55));
const key = new THREE.DirectionalLight(0xffd8bd, 2.2); key.position.set(-6, 11, 7); key.castShadow = true;
key.shadow.mapSize.set(4096, 4096); Object.assign(key.shadow.camera, { left: -12, right: 12, top: 12, bottom: -12, near: 1, far: 40 }); key.shadow.bias = -0.0004; key.shadow.normalBias = 0.02;
scene.add(key);
const rimM = new THREE.PointLight(0xff3ad0, 75, 18, 2); rimM.position.set(4.6, 3.6, -3.6); scene.add(rimM);
const rimC = new THREE.PointLight(0x18d8ff, 70, 18, 2); rimC.position.set(-4, 3.5, -3.5);
const glFill = new THREE.PointLight(0xb08cff, 30, 6, 2); glFill.position.set(2.6, 2.4, 3.0); scene.add(glFill); scene.add(rimC);
const fill = new THREE.PointLight(0xff9a6a, 18, 10, 2); fill.position.set(-1.0, 2.4, 3.5); scene.add(fill);

// ---------- post ----------
const composer = new EffectComposer(renderer);
composer.setPixelRatio(window.devicePixelRatio); composer.setSize(W, H);
composer.addPass(new RenderPass(scene, camera));
composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), 0.55, 0.45, 0.9));
composer.addPass(new OutputPass());
composer.addPass(new ShaderPass({
  uniforms: { tDiffuse: { value: null }, res: { value: new THREE.Vector2(W, H) } },
  vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);} `,
  fragmentShader: `uniform sampler2D tDiffuse; uniform vec2 res; varying vec2 vUv;
    float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233)))*43758.5453); }
    void main(){
      vec2 c = vUv - 0.5; float r = length(c);
      vec2 off = c * 0.0035 * r;
      vec3 col; col.r = texture2D(tDiffuse, vUv + off).r; col.g = texture2D(tDiffuse, vUv).g; col.b = texture2D(tDiffuse, vUv - off).b;
      col *= mix(1.0, 0.62, smoothstep(0.35, 0.85, r));
      col = mix(col, col*col*(3.0-2.0*col), 0.18);
      col += (h(vUv*res) - 0.5) * 0.028;
      gl_FragColor = vec4(col, 1.0);
    }`
}));

composer.render();
composer.render();
window.__done = true;
