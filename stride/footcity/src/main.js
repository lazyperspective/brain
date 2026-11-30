import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';

// ------------------------------------------------------------------ setup
const params = new URLSearchParams(location.search);
const SS = parseFloat(params.get('ss') || '1');
const W = Math.round(1080 * SS), H = Math.round(1350 * SS);

const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const sstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const sstep5 = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * t * (t * (t * 6 - 15) + 10); };
const D2R = Math.PI / 180;
function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const rng = mulberry32(20261130);
const rr = (a, b) => a + (b - a) * rng();
const pick = (arr) => arr[Math.floor(rng() * arr.length)];
// damped spring 0..1 with a small overshoot (~9%)
function spring(x) { if (x <= 0) return 0; if (x >= 1) return 1; return 1 - Math.exp(-6.5 * x) * Math.cos(8.5 * x) * (1 - x * x * x * 0.0) ; }

const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1);
renderer.setSize(W, H);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.95;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, W / H, 0.08, 6000);

// ------------------------------------------------------------------ timeline
const T0 = 0.22, TS = 0.40, TST = 0.21, V = 3.25, AHEAD = 0.30;
const footT = k => T0 + k * TS;
const bodyU = t => V * t;
const contactU = k => bodyU(footT(k)) + AHEAD;
const isRight = k => (((k % 2) + 2) % 2) === 0;
const contactX = k => (isRight(k) ? 1 : -1) * 0.075; // world x (right of runner = +x)
const NFOOT = 8;

const WAVES = [
  { k: 0, r0: 0.0, r1: 2.6, dur: 0.30 },
  { k: 1, r0: 2.6, r1: 11, dur: 0.32 },
  { k: 2, r0: 11, r1: 28, dur: 0.34 },
  { k: 3, r0: 28, r1: 60, dur: 0.36 },
  { k: 4, r0: 60, r1: 105, dur: 0.36 },
  { k: 5, r0: 105, r1: 420, dur: 0.40 },
];
function spawnTime(x, z, jitter = 0) {
  const c0x = contactX(0), c0z = -contactU(0);
  const d0 = Math.hypot(x - c0x, z - c0z);
  let w = WAVES[WAVES.length - 1];
  for (const ww of WAVES) { if (d0 < ww.r1) { w = ww; break; } }
  const cx = contactX(w.k), cz = -contactU(w.k);
  const d = Math.hypot(x - cx, z - cz);
  const f = clamp((d - w.r0) / (w.r1 - w.r0), 0, 1);
  return footT(w.k) + w.dur * Math.pow(f, 0.85) + jitter;
}

// ------------------------------------------------------------------ atmosphere
const SUN_AZ = 13 * D2R; // to the left of forward (-z)
const SUN_EL_LIGHT = 9.0 * D2R;
const sunH = new THREE.Vector3(-Math.sin(SUN_AZ), 0, -Math.cos(SUN_AZ));
const sunLightDir = new THREE.Vector3(sunH.x * Math.cos(SUN_EL_LIGHT), Math.sin(SUN_EL_LIGHT), sunH.z * Math.cos(SUN_EL_LIGHT)).normalize();
const f3 = v => `vec3(${v.x.toFixed(5)},${v.y.toFixed(5)},${v.z.toFixed(5)})`;

const HAZE_GLSL = /* glsl */`
#define SUNH ${f3(sunH)}
uniform float uSunEl;
uniform float uHazeBoost;
vec3 srgb2lin(vec3 c){ return pow(c, vec3(2.2)); }
vec3 hazeColor(vec3 rd){
  vec3 sunDir = normalize(vec3(SUNH.x*cos(uSunEl), sin(uSunEl), SUNH.z*cos(uSunEl)));
  vec3 hd = normalize(vec3(rd.x, 0.0, rd.z) + vec3(1e-5));
  float s = dot(hd, SUNH);
  float y = rd.y;
  vec3 horAway = srgb2lin(vec3(0.90, 0.80, 0.80));
  vec3 horSun  = srgb2lin(vec3(1.00, 0.84, 0.64));
  vec3 upper   = srgb2lin(vec3(0.74, 0.78, 0.87));
  vec3 zen     = srgb2lin(vec3(0.47, 0.60, 0.78));
  vec3 hor = mix(horAway, horSun, smoothstep(-0.3, 1.0, s));
  float yy = max(y, 0.0);
  vec3 col = mix(hor, upper, smoothstep(0.02, 0.30, yy));
  col = mix(col, zen, smoothstep(0.25, 0.95, yy));
  // warm band just above the horizon toward the sun
  float band = exp(-yy * 14.0) * pow(max(s, 0.0), 3.0);
  col += srgb2lin(vec3(1.0, 0.70, 0.42)) * band * 0.55;
  float cosA = max(dot(rd, sunDir), 0.0);
  col += srgb2lin(vec3(1.0, 0.76, 0.48)) * (pow(cosA, 10.0) * 0.55 + pow(cosA, 80.0) * 0.9) * uHazeBoost;
  // below horizon: haze, slightly darker and cooler
  if (y < 0.0) col = mix(col, col * vec3(0.92, 0.90, 0.95), smoothstep(0.0, -0.2, y));
  return col;
}
`;
const sharedU = {
  uTime: { value: 0 },
  uSunEl: { value: 0.5 * D2R },
  uHazeBoost: { value: 1.0 },
  uFogDensity: { value: 1 / 260 },
  uMistA: { value: 0.03 },
  uMistB: { value: 0.22 },
  uWave: { value: Array.from({ length: 6 }, () => new THREE.Vector4()) },
  uWaveR: { value: Array.from({ length: 6 }, () => new THREE.Vector4()) },
  uFoot: { value: Array.from({ length: NFOOT }, () => new THREE.Vector4()) },
};
WAVES.forEach((w, i) => {
  sharedU.uWave.value[i].set(contactX(w.k), -contactU(w.k), footT(w.k), w.dur);
  sharedU.uWaveR.value[i].set(w.r0, w.r1, 0, 0);
});
for (let k = 0; k < NFOOT; k++) sharedU.uFoot.value[k].set(contactX(k), -contactU(k), footT(k), 0);

// Global fog override: world-space distance haze + exponential ground mist, sun-tinted
THREE.ShaderChunk.fog_pars_vertex = `#ifdef USE_FOG
varying float vFogDepth; varying vec3 vFogWPos;
#endif`;
THREE.ShaderChunk.fog_vertex = `#ifdef USE_FOG
vFogDepth = - mvPosition.z;
vec4 fogWp = vec4( transformed, 1.0 );
#ifdef USE_INSTANCING
fogWp = instanceMatrix * fogWp;
#endif
fogWp = modelMatrix * fogWp;
vFogWPos = fogWp.xyz;
#endif`;
THREE.ShaderChunk.fog_pars_fragment = `#ifdef USE_FOG
uniform vec3 fogColor; varying float vFogDepth; varying vec3 vFogWPos;
uniform float fogDensity;
uniform float uMistA; uniform float uMistB;
${HAZE_GLSL}
#endif`;
THREE.ShaderChunk.fog_fragment = `#ifdef USE_FOG
{
  vec3 rdv = vFogWPos - cameraPosition; float dist = length(rdv); vec3 rd = rdv / max(dist, 1e-4);
  float fogD = 1.0 - exp(-pow(fogDensity * dist, 1.5));
  float ry = rd.y; if (abs(ry) < 1e-3) ry = 1e-3;
  float mist = uMistA * exp(-uMistB * max(cameraPosition.y, 0.0)) * (1.0 - exp(-uMistB * ry * dist)) / (uMistB * ry);
  float fogM = 1.0 - exp(-max(mist, 0.0));
  float fogF = 1.0 - (1.0 - fogD) * (1.0 - fogM);
  vec3 hc = hazeColor(normalize(vec3(rd.x, max(rd.y, 0.0) * 0.35, rd.z)));
  gl_FragColor.rgb = mix( gl_FragColor.rgb, hc, clamp(fogF, 0.0, 1.0) );
}
#endif`;
scene.fog = new THREE.FogExp2(0xffffff, 1 / 260);

// ------------------------------------------------------------------ material patching (ripple glow)
const GLOW_GLSL = /* glsl */`
uniform float uTime; uniform vec4 uWave[6]; uniform vec4 uWaveR[6]; uniform vec4 uFoot[${NFOOT}];
varying vec3 vGWPos;
vec3 rippleGlow(vec3 p){
  vec3 gold = vec3(1.0, 0.62, 0.26);
  vec3 g = vec3(0.0);
  for (int i = 0; i < 6; i++){
    vec4 w = uWave[i]; vec4 R = uWaveR[i];
    float tt = uTime - w.z;
    if (tt < 0.0 || tt > w.w + 0.45) continue;
    float d = length(p.xz - w.xy);
    float r = mix(R.x, R.y, pow(clamp(tt / w.w, 0.0, 1.0), 1.0/0.85));
    float wd = 0.12 + 0.05 * r;
    float ring = exp(-pow((d - r) / wd, 2.0));
    float fade = 1.0 - smoothstep(w.w * 0.75, w.w + 0.45, tt);
    float hW = exp(-max(p.y, 0.0) / (0.25 + 0.06 * r));
    g += gold * ring * fade * hW * (2.2 / (1.0 + 0.02 * r));
  }
  for (int i = 0; i < ${NFOOT}; i++){
    vec4 f = uFoot[i];
    float tt = uTime - f.z;
    if (tt < 0.0 || tt > 1.4) continue;
    float d = length(p.xz - f.xy);
    float r = 0.15 + 3.2 * tt;
    float ring = exp(-pow((d - r) / (0.06 + 0.25 * tt), 2.0)) * exp(-tt * 3.0);
    float flash = exp(-d * d / 0.012) * exp(-tt * 7.0) * 1.2;
    g += gold * (ring * 1.4 + flash) * exp(-max(p.y, 0.0) / 0.06);
  }
  return g;
}`;
let PATCH_ID = 0;
function patchGlow(mat, extra = {}) {
  const pid = 'pg' + (PATCH_ID++);
  mat.customProgramCacheKey = () => pid;
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, sharedU);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vGWPos;\n' + (extra.vpars || ''))
      .replace('#include <project_vertex>', `#include <project_vertex>
        { vec4 gw = vec4(transformed, 1.0);
        #ifdef USE_INSTANCING
          gw = instanceMatrix * gw;
        #endif
          gw = modelMatrix * gw; vGWPos = gw.xyz; }
        ${extra.vmain || ''}`);
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\n' + GLOW_GLSL + '\n' + (extra.fpars || ''))
      .replace('#include <color_fragment>', '#include <color_fragment>\n' + (extra.fcolor || ''))
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n' + (extra.frough || ''))
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n totalEmissiveRadiance += rippleGlow(vGWPos);\n' + (extra.femis || ''));
  };
  return mat;
}

// ------------------------------------------------------------------ sky
const skyMat = new THREE.ShaderMaterial({
  side: THREE.BackSide, depthWrite: false, fog: false,
  uniforms: { uSunEl: sharedU.uSunEl, uHazeBoost: sharedU.uHazeBoost, uSunI: { value: 1 } },
  vertexShader: `varying vec3 vDir; void main(){ vDir = position; vec4 p = modelViewMatrix * vec4(position,1.0); gl_Position = projectionMatrix * p; gl_Position.z = gl_Position.w * 0.99999; }`,
  fragmentShader: `${HAZE_GLSL}
  uniform float uSunI; varying vec3 vDir;
  void main(){
    vec3 rd = normalize(vDir);
    vec3 col = hazeColor(rd);
    vec3 sunDir = normalize(vec3(SUNH.x*cos(uSunEl), sin(uSunEl), SUNH.z*cos(uSunEl)));
    float a = acos(clamp(dot(rd, sunDir), -1.0, 1.0));
    float disk = smoothstep(0.0125, 0.0100, a);
    float horizonCut = smoothstep(-0.002, 0.004, rd.y); // the plain hides the lower part
    col += vec3(14.0, 9.5, 5.5) * disk * horizonCut * uSunI;
    col += vec3(1.0, 0.6, 0.3) * exp(-a * 28.0) * 1.6 * uSunI * horizonCut;
    gl_FragColor = vec4(col, 1.0);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`,
});
skyMat.toneMapped = true;
const sky = new THREE.Mesh(new THREE.SphereGeometry(4000, 48, 24), skyMat);
sky.frustumCulled = false;
scene.add(sky);

// environment (IBL) from the dawn sky
{
  const envScene = new THREE.Scene();
  const envSky = new THREE.Mesh(new THREE.SphereGeometry(100, 32, 16), skyMat); envScene.add(envSky);
  const pm = new THREE.PMREMGenerator(renderer);
  const prevTM = renderer.toneMapping; renderer.toneMapping = THREE.NoToneMapping;
  skyMat.uniforms.uSunI.value = 0.0; sharedU.uSunEl.value = 1.0 * D2R;
  scene.environment = pm.fromScene(envScene, 0.02).texture;
  renderer.toneMapping = prevTM; skyMat.uniforms.uSunI.value = 1.0;
  scene.environmentIntensity = 0.75;
}
// ------------------------------------------------------------------ lights
const hemi = new THREE.HemisphereLight(0x8fa8d8, 0xc9a283, 0.55);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffc78f, 4.2);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);
sun.shadow.bias = -0.0004;
sun.shadow.radius = 3;
scene.add(sun); scene.add(sun.target);

// ------------------------------------------------------------------ ground plain
function makeNoiseTex(size, seed, scale = 1) {
  const c = document.createElement('canvas'); c.width = c.height = size;
  const g = c.getContext('2d'); const img = g.createImageData(size, size);
  const r = mulberry32(seed);
  const N = 64; const grid = []; for (let i = 0; i < N * N; i++) grid.push(r());
  const at = (x, y) => grid[((y % N + N) % N) * N + ((x % N + N) % N)];
  const vn = (x, y) => { const xi = Math.floor(x), yi = Math.floor(y); const xf = x - xi, yf = y - yi; const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf); return lerp(lerp(at(xi, yi), at(xi + 1, yi), u), lerp(at(xi, yi + 1), at(xi + 1, yi + 1), u), v); };
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    let v = 0, a = 0.5, f = N / size * 2;
    for (let o = 0; o < 5; o++) { v += a * vn(x * f, y * f); a *= 0.5; f *= 2; }
    v = v * 0.85 + r() * 0.15;
    const i = (y * size + x) * 4; const b = Math.round(clamp(v, 0, 1) * 255);
    img.data[i] = img.data[i + 1] = img.data[i + 2] = b; img.data[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.NoColorSpace;
  return t;
}
const noiseTex = makeNoiseTex(512, 3);
const groundMat = patchGlow(new THREE.MeshStandardMaterial({ color: 0xb9a189, roughness: 0.95 }), {
  fpars: 'uniform sampler2D uNoise;',
  fcolor: `{ float n1 = texture2D(uNoise, vGWPos.xz * 0.35).r; float n2 = texture2D(uNoise, vGWPos.xz * 0.031).r; float n3 = texture2D(uNoise, vGWPos.xz * 2.7).r;
           diffuseColor.rgb *= 0.78 + 0.22 * n1 + 0.18 * (n2 - 0.5) + 0.12 * (n3 - 0.5); }`,
});
const _gm = groundMat.onBeforeCompile; groundMat.onBeforeCompile = (sh) => { _gm(sh); sh.uniforms.uNoise = { value: noiseTex }; };
const ground = new THREE.Mesh(new THREE.PlaneGeometry(6000, 6000, 400, 400).rotateX(-Math.PI / 2), groundMat);
ground.position.y = -0.03;
groundMat.polygonOffset = true; groundMat.polygonOffsetFactor = 6; groundMat.polygonOffsetUnits = 60;
ground.receiveShadow = true;
scene.add(ground);

// ------------------------------------------------------------------ instanced kit helper
const tmpM = new THREE.Matrix4(), tmpQ = new THREE.Quaternion(), tmpS = new THREE.Vector3(), tmpP = new THREE.Vector3(), tmpE = new THREE.Euler();
class Kit {
  constructor(geom, mat, opts = {}) {
    this.geom = geom; this.mat = mat; this.items = []; this.opts = opts;
  }
  add(it) { this.items.push(it); return it; }
  build() {
    const n = Math.max(1, this.items.length);
    this.mesh = new THREE.InstancedMesh(this.geom, this.mat, n);
    this.mesh.castShadow = this.opts.cast !== false;
    this.mesh.receiveShadow = this.opts.receive !== false;
    this.mesh.frustumCulled = false;
    const col = new THREE.Color();
    this.items.forEach((it, i) => { col.set(it.color ?? 0xffffff); this.mesh.setColorAt(i, col); });
    if (this.opts.attrs) {
      for (const [name, size, fn] of this.opts.attrs) {
        const arr = new Float32Array(n * size);
        this.items.forEach((it, i) => { const v = fn(it); for (let j = 0; j < size; j++) arr[i * size + j] = Array.isArray(v) ? v[j] : v; });
        this.geom.setAttribute(name, new THREE.InstancedBufferAttribute(arr, size));
      }
    }
    if (this.items.length === 0) { this.mesh.count = 0; }
    scene.add(this.mesh);
  }
  update(t) {
    const m = this.mesh; let i = 0;
    for (const it of this.items) {
      const x = (t - it.t) / it.dur;
      let g = spring(x);
      if (x <= 0) { tmpS.set(0.0001, 0.0001, 0.0001); tmpP.set(0, -100, 0); }
      else this.opts.pose(it, g, x);
      tmpE.set(0, it.rot || 0, 0); tmpQ.setFromEuler(tmpE);
      tmpM.compose(tmpP, tmpQ, tmpS);
      m.setMatrixAt(i++, tmpM);
    }
    m.instanceMatrix.needsUpdate = true;
  }
}
// pose helpers write into tmpP / tmpS
const poseRise = (it, g) => { // grows vertically from the ground with a little lateral breath
  const lat = 0.82 + 0.18 * Math.min(g * 1.4, 1.0) + (g - 1) * 0.12;
  tmpS.set(it.sx * lat, Math.max(it.sy * g, 0.0001), it.sz * lat); tmpP.set(it.x, it.y || 0, it.z);
};
const posePad = (it, g) => { // pops up from below the plain
  const s = 0.35 + 0.65 * clamp(g, 0, 1.2);
  tmpS.set(it.sx * Math.min(s, 1.06), it.sy, it.sz * Math.min(s, 1.06));
  tmpP.set(it.x, (it.y || 0) - it.sy * (1 - g) * 1.2, it.z);
};
const poseOnTop = (it, g) => { // sits on top of a growing parent building
  const pg = it.parent ? spring((T_NOW - it.parent.t) / it.parent.dur) : 1;
  const ph = it.parent ? it.parent.sy * pg : 0;
  tmpS.set(it.sx * Math.max(g, 0.0001), it.sy * Math.max(g, 0.0001), it.sz * Math.max(g, 0.0001));
  tmpP.set(it.x, ph + (it.y || 0) * pg, it.z);
};
const poseUniform = (it, g) => {
  const gg = Math.max(g, 0.0001);
  tmpS.set(it.sx * gg, it.sy * gg, it.sz * gg); tmpP.set(it.x, it.y || 0, it.z);
};
let T_NOW = 0;

// geometries (unit, base at y=0)
const boxG = () => new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0);
function gableG() {
  const g = new THREE.BufferGeometry();
  const v = [];
  const A = [-0.5, 0, -0.5], B = [0.5, 0, -0.5], C = [0, 1, -0.5], A2 = [-0.5, 0, 0.5], B2 = [0.5, 0, 0.5], C2 = [0, 1, 0.5];
  const tri = (a, b, c) => v.push(...a, ...b, ...c);
  tri(A, C, B); tri(A2, B2, C2); // ends
  tri(A, A2, C2); tri(A, C2, C); // left slope
  tri(B, C, C2); tri(B, C2, B2); // right slope
  g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
  g.computeVertexNormals(); return g;
}
function canopyG() {
  const parts = [];
  const r = mulberry32(11);
  const lumps = [[0, 0.55, 0, 0.5], [0.22, 0.42, 0.1, 0.36], [-0.2, 0.45, -0.12, 0.38], [0.05, 0.75, -0.05, 0.33]];
  for (const [x, y, z, s] of lumps) {
    const ico = new THREE.IcosahedronGeometry(s, 2);
    const p = ico.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const vx = p.getX(i), vy = p.getY(i), vz = p.getZ(i);
      const n = 1 + 0.07 * Math.sin(vx * 13 + vy * 7) * Math.cos(vz * 11 - vy * 5);
      p.setXYZ(i, vx * n + x, vy * n * 0.92 + y, vz * n + z);
    }
    parts.push(ico);
  }
  return mergeGeoms(parts);
}
function mergeGeoms(geoms) {
  let total = 0; geoms.forEach(g => { g = g.index ? g.toNonIndexed() : g; total += g.attributes.position.count; });
  const pos = new Float32Array(total * 3), nor = new Float32Array(total * 3); let o = 0;
  for (let g of geoms) {
    g = g.index ? g.toNonIndexed() : g; g.computeVertexNormals();
    pos.set(g.attributes.position.array, o * 3); nor.set(g.attributes.normal.array, o * 3); o += g.attributes.position.count;
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  out.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  return out;
}

// ------------------------------------------------------------------ materials
const C = (h) => new THREE.Color(h);
const padMat = patchGlow(new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.9 }), {
  fpars: 'uniform sampler2D uNoise;',
  fcolor: `{ float n1 = texture2D(uNoise, vGWPos.xz * 0.21).r; diffuseColor.rgb *= 0.92 + 0.12 * n1; }`,
});
{ const _p = padMat.onBeforeCompile; padMat.onBeforeCompile = (sh) => { _p(sh); sh.uniforms.uNoise = { value: noiseTex }; }; }
const tileMat = patchGlow(new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.55 }));
const kerbMat = patchGlow(new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.6 }));
const seamMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.0, 0.60, 0.26).multiplyScalar(9.0), toneMapped: true });
const roofMat = patchGlow(new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.7 }));
const greenMat = patchGlow(new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.95 }));
const trunkMat = new THREE.MeshStandardMaterial({ color: 0x6b5443, roughness: 0.9 });
const lampPoleMat = new THREE.MeshStandardMaterial({ color: 0x3b3a3f, roughness: 0.5, metalness: 0.3 });
const lampHeadMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.0, 0.78, 0.48).multiplyScalar(6.0) });
const waterMat = patchGlow(new THREE.MeshStandardMaterial({ color: 0x9fb4c8, roughness: 0.18, metalness: 0.0, envMapIntensity: 1.6 }));

// building body with procedural facade
const bodyMat = patchGlow(new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.82 }), {
  vpars: 'attribute vec3 aSize; attribute vec2 aStyle; varying vec3 vLoc; varying vec3 vNl; varying vec3 vSize; varying vec2 vStyle;',
  vmain: 'vLoc = position; vNl = normal; vSize = aSize; vStyle = aStyle;',
  fpars: `varying vec3 vLoc; varying vec3 vNl; varying vec3 vSize; varying vec2 vStyle;
    float h21(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }`,
  fcolor: `
    float glassM = 0.0; float litM = 0.0; vec3 glassCol = vec3(0.0);
    if (abs(vNl.y) < 0.5) {
      float hor = (abs(vNl.x) > 0.5 ? vLoc.z * vSize.z : vLoc.x * vSize.x) + 0.5 * (abs(vNl.x) > 0.5 ? vSize.z : vSize.x);
      float faceW = abs(vNl.x) > 0.5 ? vSize.z : vSize.x;
      float ver = vLoc.y * vSize.y;
      float style = vStyle.x; float seed = vStyle.y;
      float fh = 3.3;
      float gfh = 4.0; // ground floor
      float top = vSize.y - 0.7;
      if (ver < gfh) {
        // shopfront: glazing with warm interior, solid piers
        float bay = 4.0; float bx = fract(hor / bay);
        float win = step(0.08, bx) * step(bx, 0.92) * step(0.25, ver) * step(ver, gfh - 0.6);
        glassM = win; litM = win * step(0.35, h21(vec2(floor(hor / bay), seed)));
      } else if (ver < top) {
        float fy = fract((ver - gfh) / fh); float fl = floor((ver - gfh) / fh);
        float cw = style < 0.5 ? 1.6 : (style < 1.5 ? 2.4 : (style < 2.5 ? 0.9 : 0.55));
        float cx = fract(hor / cw); float ci = floor(hor / cw);
        float edge = step(0.6, hor) * step(hor, faceW - 0.6);
        if (style < 0.5) { // ribbon windows
          glassM = step(0.30, fy) * step(fy, 0.86) * step(0.04, cx) * edge;
        } else if (style < 1.5) { // punched windows
          glassM = step(0.28, fy) * step(fy, 0.84) * step(0.22, cx) * step(cx, 0.78) * edge;
        } else if (style < 2.5) { // glass with white fins
          glassM = step(0.12, fy) * step(cx, 0.80) * edge;
        } else { // timber louvres
          glassM = step(0.12, fy) * step(cx, 0.55) * edge;
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.62, 0.42, 0.27), step(0.55, cx) * step(0.12, fy) * edge);
        }
        litM = glassM * step(0.88, h21(vec2(ci * 1.7 + seed, fl)));
      }
      vec3 g1 = vec3(0.10, 0.13, 0.19); vec3 g2 = vec3(0.20, 0.17, 0.17);
      glassCol = mix(g1, g2, h21(vec2(seed, floor(ver / 3.3))));
      diffuseColor.rgb = mix(diffuseColor.rgb, glassCol, glassM);
      // subtle floor-slab line
      float slab = smoothstep(0.03, 0.0, abs(fract((ver - gfh) / fh) - 0.02)) * step(gfh, ver) * step(ver, top);
      diffuseColor.rgb *= 1.0 - 0.10 * slab * (1.0 - glassM);
    } else {
      diffuseColor.rgb *= 0.96;
    }`,
  frough: 'roughnessFactor = mix(roughnessFactor, 0.12, glassM);',
  femis: 'totalEmissiveRadiance += vec3(1.0, 0.62, 0.32) * litM * 1.4;',
});

// ------------------------------------------------------------------ city layout
const PAL_WALL = [0xf4f0e8, 0xf1ebe0, 0xebdfcc, 0xe3d0b4, 0xd8c2a2, 0xf6f4ef, 0xe8e2da];
const PAL_ROOF = [0xf6f3ee, 0x4a4643, 0x5b4c40, 0xe9e2d6];
const PAL_TREE = [0x5f7f42, 0x7d9a50, 0x4f6e3e, 0x8fa45c, 0x6a8848, 0x58773f, 0x3f5e38];
const PAL_ACCENT_TREE = [0xe7b5b8, 0xd08a5a, 0xe9c3c4];

const kits = {};
kits.tile = new Kit(boxG(), tileMat, { pose: posePad, cast: false });
kits.seam = new Kit(boxG(), seamMat, { pose: posePad, cast: false, receive: false });
kits.kerb = new Kit(boxG(), kerbMat, { pose: posePad });
kits.pad = new Kit(boxG(), padMat, { pose: posePad, cast: false });
kits.water = new Kit(boxG(), waterMat, { pose: posePad, cast: false });
kits.body = new Kit(boxG(), bodyMat, { pose: poseRise, attrs: [['aSize', 3, it => [it.sx, it.sy, it.sz]], ['aStyle', 2, it => [it.style, it.seed]]] });
kits.roof = new Kit(boxG(), roofMat, { pose: poseOnTop });
kits.gable = new Kit(gableG(), roofMat, { pose: poseOnTop });
kits.green = new Kit(boxG(), greenMat, { pose: poseOnTop, cast: false });
kits.canopy = new Kit(canopyG(), greenMat, { pose: poseUniform });
kits.trunk = new Kit(new THREE.CylinderGeometry(0.5, 0.7, 1, 6).translate(0, 0.5, 0), trunkMat, { pose: poseRise });
kits.pole = new Kit(new THREE.CylinderGeometry(0.5, 0.5, 1, 6).translate(0, 0.5, 0), lampPoleMat, { pose: poseRise });
kits.lamp = new Kit(new THREE.BoxGeometry(1, 1, 1), lampHeadMat, { pose: poseOnTop, cast: false, receive: false });
kits.shrub = new Kit(new THREE.IcosahedronGeometry(0.5, 1).translate(0, 0.3, 0), greenMat, { pose: poseUniform });

const Z_MIN = -340, Z_MAX = 130;
const BUILD_GROW = (h) => 0.38 + Math.min(h, 90) * 0.0045;

// central path: pale tiles with glowing seams, width 3.2 m
const PATH_HALF = 1.6, TILE = 0.5, GAP = 0.05;
for (let z = Z_MAX; z > Z_MIN; z -= TILE) {
  const zc = z - TILE / 2;
  for (let x = -PATH_HALF; x < PATH_HALF - 1e-6; x += TILE) {
    const xc = x + TILE / 2;
    const t = spawnTime(xc, zc, rng() * 0.02);
    const c = new THREE.Color(0xf1e9dc).offsetHSL(0, 0, rr(-0.03, 0.02));
    kits.tile.add({ x: xc, z: zc, y: -0.06, sx: TILE - GAP, sy: 0.06, sz: TILE - GAP, t, dur: 0.32, color: c });
  }
}
for (let z = Z_MAX; z > Z_MIN; z -= 1.0) {
  const zc = z - 0.5;
  kits.seam.add({ x: 0, z: zc, y: -0.075, sx: PATH_HALF * 2, sy: 0.05, sz: 1.02, t: spawnTime(0, zc) + 0.03, dur: 0.3, color: 0xffffff });
}
// kerbs (white stone) at path edges and at verge outer edge
for (const side of [-1, 1]) {
  for (const [xk, wdt] of [[PATH_HALF + 0.11, 0.2], [5.2, 0.2]]) {
    for (let z = Z_MAX; z > Z_MIN; z -= 1.0) {
      const zc = z - 0.5; const x = side * xk;
      kits.kerb.add({ x, z: zc, y: 0.0, sx: wdt, sy: 0.14, sz: 0.97, t: spawnTime(x, zc, 0.01), dur: 0.34, color: 0xf7f4ee });
    }
  }
  // verge: shallow reflecting water channel alternating with moss beds
  for (let z = Z_MAX; z > Z_MIN; z -= 4.0) {
    const zc = z - 2; const x = side * (PATH_HALF + 0.21 + (5.1 - PATH_HALF - 0.21) / 2);
    const wv = 5.1 - PATH_HALF - 0.21;
    kits.water.add({ x, z: zc, y: -0.02, sx: wv, sy: 0.04, sz: 4.0, t: spawnTime(x, zc, 0.02), dur: 0.36, color: 0x9fb2c6 });
  }
  // sidewalk 5.3 .. 9
  for (let z = Z_MAX; z > Z_MIN; z -= 1.5) {
    for (let x = 5.3; x < 9.0; x += 1.25) {
      const zc = z - 0.75, xc = side * (x + 0.6);
      const c = new THREE.Color(0xe6d6be).offsetHSL(0, 0, rr(-0.03, 0.02));
      kits.pad.add({ x: xc, z: zc, y: 0.0, sx: 1.2, sy: 0.08, sz: 1.45, t: spawnTime(xc, zc, rng() * 0.03), dur: 0.34, color: c });
    }
  }
}
function addTree(x, z, s, tBase, accentP = 0.08) {
  const t = tBase ?? spawnTime(x, z, rr(0.02, 0.1));
  const h = 1.6 * s;
  kits.trunk.add({ x, z, sx: 0.16 * s, sy: h + 0.5 * s, sz: 0.16 * s, t, dur: 0.4, color: 0xffffff });
  const col = rng() < accentP ? pick(PAL_ACCENT_TREE) : pick(PAL_TREE);
  const columnar = rng() < 0.35;
  const cs = s * (columnar ? rr(1.5, 1.9) : rr(2.2, 2.9));
  kits.canopy.add({ x, z, y: h * (columnar ? 0.55 : 0.85), sx: cs, sy: cs * (columnar ? rr(1.6, 2.1) : rr(0.85, 1.1)), sz: cs, rot: rr(0, 6.28), t: t + 0.06, dur: 0.5, color: col });
}
function addLamp(x, z, tBase) {
  const t = tBase ?? spawnTime(x, z, 0.04);
  const pole = kits.pole.add({ x, z, sx: 0.09, sy: 4.4, sz: 0.09, t, dur: 0.42, color: 0xffffff });
  kits.lamp.add({ x, z, y: 0.05, sx: 0.22, sy: 0.12, sz: 0.22, t: t + 0.18, dur: 0.3, parent: pole, color: 0xffffff });
}
// avenue trees + lamps (trees in the sidewalk band, lamps on the kerb line)
for (const side of [-1, 1]) {
  for (let z = Z_MAX - 3; z > Z_MIN; z -= 9) {
    addTree(side * 7.2, z + rr(-0.5, 0.5), rr(0.9, 1.15));
    addLamp(side * 5.55, z - 4.5);
  }
}
// grid of blocks
const xBands = [[9.5, 40], [47, 80], [87, 128], [135, 175]];
const zPeriod = 38, streetW = 7;
const zStart = Z_MAX;
function streetPads() {
  // cross streets
  for (let z0 = zStart; z0 > Z_MIN; z0 -= zPeriod) {
    const zc = z0 - streetW / 2;
    for (const side of [-1, 1]) for (let x = 9; x < 176; x += 6) {
      const xc = side * (x + 3);
      kits.pad.add({ x: xc, z: zc, y: 0, sx: 5.9, sy: 0.06, sz: streetW - 0.1, t: spawnTime(xc, zc, 0.02), dur: 0.34, color: new THREE.Color(0xb8aa9a).offsetHSL(0, 0, rr(-0.02, 0.02)) });
    }
  }
  // side streets along x band gaps
  for (const side of [-1, 1]) for (const [xa, xb] of [[40, 47], [80, 87], [128, 135]]) {
    for (let z = Z_MAX; z > Z_MIN; z -= 6) {
      const zc = z - 3, xc = side * (xa + xb) / 2;
      kits.pad.add({ x: xc, z: zc, y: 0, sx: xb - xa - 0.1, sy: 0.06, sz: 5.9, t: spawnTime(xc, zc, 0.02), dur: 0.34, color: new THREE.Color(0xb8aa9a).offsetHSL(0, 0, rr(-0.02, 0.02)) });
    }
  }
}
streetPads();

function addBuilding(cx, cz, w, d, h, band, tExtra = 0) {
  const t = spawnTime(cx, cz, rr(0.02, 0.12)) + 0.05 + tExtra;
  const style = band === 0 ? pick([0, 1, 1, 3, 0]) : band === 1 ? pick([0, 1, 2, 3]) : pick([2, 2, 0, 3, 1]);
  const color = pick(PAL_WALL);
  const b = kits.body.add({ x: cx, z: cz, sx: w, sy: h, sz: d, t, dur: BUILD_GROW(h), color, style, seed: rng() * 100 });
  // roof treatment
  const r = rng();
  if (band === 0 && r < 0.28 && h < 12) {
    const roofC = pick([0x4a4643, 0x5b4c40, 0x6a5b4f, 0xefe9df]);
    const along = w > d;
    kits.gable.add({ x: cx, z: cz, y: 0, sx: (along ? d : w) + 0.8, sy: Math.min(w, d) * 0.32, sz: (along ? w : d) + 0.8, rot: along ? Math.PI / 2 : 0, parent: b, t: t + 0.12, dur: 0.4, color: roofC });
  } else {
    const ov = rr(0.25, 0.9);
    kits.roof.add({ x: cx, z: cz, y: 0, sx: w + ov, sy: 0.32, sz: d + ov, parent: b, t: t + 0.1, dur: 0.35, color: pick(PAL_ROOF) });
    if (rng() < 0.55) {
      kits.green.add({ x: cx + rr(-0.1, 0.1) * w, z: cz + rr(-0.1, 0.1) * d, y: 0.32, sx: w * rr(0.35, 0.7), sy: 0.28, sz: d * rr(0.35, 0.7), parent: b, t: t + 0.2, dur: 0.35, color: pick(PAL_TREE) });
      if (h < 30) for (let i = 0; i < 3; i++) kits.shrub.add({ x: cx + rr(-0.3, 0.3) * w, z: cz + rr(-0.3, 0.3) * d, y: h + 0.4, sx: rr(1, 2), sy: rr(0.8, 1.6), sz: rr(1, 2), t: t + BUILD_GROW(h) * 0.8, dur: 0.35, color: pick(PAL_TREE) });
    }
    // stepped crown / upper volume for taller buildings
    if (h > 26 && rng() < 0.6) {
      const w2 = w * rr(0.55, 0.75), d2 = d * rr(0.55, 0.75), h2 = h * rr(0.25, 0.55);
      const b2 = kits.body.add({ x: cx + rr(-0.1, 0.1) * w, z: cz + rr(-0.1, 0.1) * d, sx: w2, sy: h2, sz: d2, t: t + BUILD_GROW(h) * 0.55, dur: BUILD_GROW(h2), color, style, seed: rng() * 100, y: 0, base: b });
      b2.y = h; b2.onTop = b;
      kits.roof.add({ x: b2.x, z: b2.z, y: 0, sx: w2 + 0.6, sy: 0.35, sz: d2 + 0.6, parent: null, top: b2, t: b2.t + 0.1, dur: 0.35, color: pick(PAL_ROOF) });
    }
  }
  return b;
}
function subdivide(x0, x1, z0, z1, minS, out) {
  const w = x1 - x0, d = z1 - z0;
  if ((w < minS * 2 && d < minS * 2) || out.length > 400) { out.push([x0, x1, z0, z1]); return; }
  if (w > d) { const s = x0 + w * rr(0.38, 0.62); subdivide(x0, s, z0, z1, minS, out); subdivide(s, x1, z0, z1, minS, out); }
  else { const s = z0 + d * rr(0.38, 0.62); subdivide(x0, x1, z0, s, minS, out); subdivide(x0, x1, s, z1, minS, out); }
}
for (let z0 = zStart - streetW; z0 > Z_MIN; z0 -= zPeriod) {
  const zA = z0, zB = z0 - (zPeriod - streetW);
  for (const side of [-1, 1]) {
    xBands.forEach(([xa, xb], band) => {
      const bx0 = side > 0 ? xa : -xb, bx1 = side > 0 ? xb : -xa;
      // block ground pad
      const bcx = (bx0 + bx1) / 2, bcz = (zA + zB) / 2;
      const lots = [];
      subdivide(bx0, bx1, zB, zA, band === 0 ? 7 : band === 1 ? 10 : 13, lots);
      const isPark = band <= 1 && rng() < 0.16;
      for (const [lx0, lx1, lz0, lz1] of lots) {
        const lcx = (lx0 + lx1) / 2, lcz = (lz0 + lz1) / 2;
        const lw = lx1 - lx0, ld = lz1 - lz0;
        kits.pad.add({ x: lcx, z: lcz, y: 0, sx: lw - 0.25, sy: 0.1, sz: ld - 0.25, t: spawnTime(lcx, lcz, rr(0, 0.04)), dur: 0.34, color: isPark ? new THREE.Color(0x8ea267).offsetHSL(0, 0, rr(-0.03, 0.03)) : new THREE.Color(0xe7dac6).offsetHSL(0, 0, rr(-0.03, 0.02)) });
        if (isPark) {
          const n = Math.floor(lw * ld / 30);
          for (let i = 0; i < n; i++) addTree(lx0 + rr(1, lw - 1), lz0 + rr(1, ld - 1), rr(0.9, 1.5), undefined, 0.18);
          continue;
        }
        const set = band === 0 ? rr(1.0, 2.2) : rr(1.5, 3);
        const w = Math.max(lw - set * 2, 3), d = Math.max(ld - set * 2, 3);
        let h;
        const farAhead = lcz < -140 ? (Math.abs(lcx) < 60 ? 0.6 : 1.1) : 1.0;
        if (band === 0) h = rr(5.5, 13) * (rng() < 0.15 ? 1.6 : 1);
        else if (band === 1) h = rr(10, 30);
        else if (band === 2) h = rr(18, 52) * farAhead;
        else h = rr(30, 88) * farAhead;
        if (band >= 2 && rng() < 0.3) h *= 0.5;
        addBuilding(lcx, lcz, w, d, h, band, band >= 2 ? 0.12 : 0);
        // garden trees on the lot edges
        if (band <= 1 && rng() < 0.65) {
          const nt = 1 + Math.floor(rng() * 3);
          for (let i = 0; i < nt; i++) {
            const ex = rng() < 0.5 ? (rng() < 0.5 ? lx0 + set * 0.5 : lx1 - set * 0.5) : rr(lx0 + 1, lx1 - 1);
            const ez = rng() < 0.5 ? (rng() < 0.5 ? lz0 + set * 0.5 : lz1 - set * 0.5) : rr(lz0 + 1, lz1 - 1);
            if (Math.abs(ex - lcx) < w / 2 && Math.abs(ez - lcz) < d / 2) continue;
            addTree(ex, ez, rr(0.7, 1.1));
          }
        }
      }
    });
  }
  // street trees and lamps along cross streets
  for (const side of [-1, 1]) for (let x = 12; x < 130; x += 11) {
    addTree(side * x, z0 + 1.2, rr(0.8, 1.05));
    if ((x / 11 | 0) % 2 === 0) addLamp(side * (x + 5), z0 + 1.0);
  }
}
// fix "onTop" items: give them a pose that follows their base building
kits.body.opts.pose = (it, g) => {
  if (it.onTop) {
    const pg = spring((T_NOW - it.onTop.t) / it.onTop.dur);
    poseRise(it, g); tmpP.y = it.onTop.sy * pg; return;
  }
  poseRise(it, g);
};
kits.roof.opts.pose = (it, g) => {
  if (it.top) {
    const pg = spring((T_NOW - it.top.t) / it.top.dur);
    const bg = spring((T_NOW - it.top.onTop.t) / it.top.onTop.dur);
    tmpS.set(it.sx * Math.max(g, 1e-4), it.sy * Math.max(g, 1e-4), it.sz * Math.max(g, 1e-4));
    tmpP.set(it.x, it.top.onTop.sy * bg + it.top.sy * pg, it.z); return;
  }
  poseOnTop(it, g);
};
for (const k of Object.values(kits)) k.build();

// ------------------------------------------------------------------ runner
const skinMat = new THREE.MeshStandardMaterial({ color: 0x8d5b3e, roughness: 0.48 });
const clothMat = new THREE.MeshPhysicalMaterial({ color: 0x1b2140, roughness: 0.75, sheen: 0.6, sheenColor: new THREE.Color(0x6b78b8), sheenRoughness: 0.5 });
const singletMat = new THREE.MeshPhysicalMaterial({ color: 0x263063, roughness: 0.7, sheen: 0.7, sheenColor: new THREE.Color(0x9aa6e0), sheenRoughness: 0.45 });
const hairMat = new THREE.MeshStandardMaterial({ color: 0x15110f, roughness: 0.6 });
const upperMat = new THREE.MeshPhysicalMaterial({ color: 0xe5532d, roughness: 0.62, sheen: 0.8, sheenColor: new THREE.Color(0xffb08a), sheenRoughness: 0.4 });
const midsoleMat = new THREE.MeshStandardMaterial({ color: 0xf7f5f0, roughness: 0.55 });
const outsoleMat = new THREE.MeshStandardMaterial({ color: 0x2b2a2e, roughness: 0.8 });
const sockMat = new THREE.MeshStandardMaterial({ color: 0xf2f0ec, roughness: 0.85 });
const laceMat = new THREE.MeshStandardMaterial({ color: 0xfbf7ef, roughness: 0.6 });

function limbGeom(len, radii, capTop = true, capBot = true) {
  const pts = [];
  const n = radii.length;
  if (capTop) { const r0 = radii[0]; for (let i = 0; i <= 4; i++) { const a = (i / 4) * Math.PI / 2; pts.push(new THREE.Vector2(r0 * Math.sin(a) + 1e-4, r0 * Math.cos(a) * 0.6)); } }
  for (let i = 0; i < n; i++) pts.push(new THREE.Vector2(radii[i], -len * i / (n - 1)));
  if (capBot) { const r1 = radii[n - 1]; for (let i = 1; i <= 4; i++) { const a = (i / 4) * Math.PI / 2; pts.push(new THREE.Vector2(r1 * Math.cos(a) + 1e-4, -len - r1 * Math.sin(a) * 0.6)); } }
  const g = new THREE.LatheGeometry(pts, 20);
  g.computeVertexNormals();
  return g;
}
const runner = new THREE.Group();
scene.add(runner);
const mk = (g, m) => { const o = new THREE.Mesh(g, m); o.castShadow = true; o.receiveShadow = true; runner.add(o); return o; };

const L_TH = 0.46, L_SH = 0.45, ANK_H = 0.085, L_UA = 0.29, L_FA = 0.26;
const thighG = limbGeom(L_TH, [0.083, 0.088, 0.084, 0.077, 0.068, 0.058, 0.052]);
const shinG = limbGeom(L_SH, [0.049, 0.052, 0.057, 0.054, 0.045, 0.036, 0.030, 0.028]);
const uarmG = limbGeom(L_UA, [0.050, 0.047, 0.043, 0.039, 0.034]);
const farmG = limbGeom(L_FA, [0.036, 0.038, 0.034, 0.029, 0.025]);
// torso pieces: lathes scaled to elliptical cross sections
function torsoGeom(profile, sx, sz) {
  const pts = profile.map(([y, r]) => new THREE.Vector2(r + 1e-4, y));
  const g = new THREE.LatheGeometry(pts, 28); g.scale(sx, 1, sz); g.computeVertexNormals(); return g;
}
const pelvisG = torsoGeom([[-0.13, 0.0], [-0.12, 0.07], [-0.09, 0.12], [-0.03, 0.15], [0.04, 0.152], [0.12, 0.138], [0.18, 0.128]], 1.13, 0.80);
const chestG = torsoGeom([[-0.02, 0.128], [0.08, 0.135], [0.18, 0.152], [0.28, 0.162], [0.35, 0.158], [0.40, 0.14], [0.43, 0.09], [0.445, 0.05], [0.45, 0.0]], 1.15, 0.70);
const pelvis = mk(pelvisG, clothMat);
const chest = mk(chestG, singletMat);
const neck = mk(limbGeom(0.11, [0.05, 0.048, 0.047], false, false), skinMat);
const head = mk(new THREE.SphereGeometry(0.1, 24, 18).scale(0.86, 1.08, 1.0), skinMat);
const hair = mk(new THREE.SphereGeometry(0.104, 24, 18, 0, Math.PI * 2, 0, Math.PI * 0.55).scale(0.88, 1.08, 1.03), hairMat);
const legs = {}, arms = {};
for (const s of ['R', 'L']) {
  legs[s] = { thigh: mk(thighG, clothMat), shin: mk(shinG, skinMat), knee: mk(new THREE.SphereGeometry(0.047, 18, 12), skinMat), sock: mk(new THREE.CylinderGeometry(0.0325, 0.033, 0.035, 18), sockMat) };
  arms[s] = { ua: mk(uarmG, skinMat), fa: mk(farmG, skinMat), delt: mk(new THREE.SphereGeometry(0.058, 16, 12).scale(1, 1.1, 1), skinMat), hand: mk(new THREE.SphereGeometry(0.042, 14, 10).scale(0.8, 1.15, 1.0), skinMat), elbow: mk(new THREE.SphereGeometry(0.037, 12, 8), skinMat) };
}

// --- shoe (local: ankle at origin, +z forward, +y up)
function footW(u) {
  const k = [[0, 0.000], [0.015, 0.020], [0.06, 0.032], [0.15, 0.035], [0.3, 0.033], [0.45, 0.031], [0.62, 0.043], [0.75, 0.046], [0.86, 0.041], [0.94, 0.028], [0.985, 0.013], [1.0, 0.0]];
  for (let i = 0; i < k.length - 1; i++) if (u <= k[i + 1][0]) { const f = (u - k[i][0]) / (k[i + 1][0] - k[i][0]); const s = f * f * (3 - 2 * f); return lerp(k[i][1], k[i + 1][1], s); }
  return 0;
}
const SHOE_L = 0.295, HEEL_Z = -0.078;
const soleBot = u => -ANK_H + 0.030 * Math.pow(sstep(0.68, 1.0, u), 1.7) + 0.012 * Math.pow(1 - sstep(0.0, 0.14, u), 2);
const soleThk = u => lerp(0.050, 0.031, sstep(0.22, 0.72, u)) - 0.012 * sstep(0.88, 1.0, u) - 0.008 * (1 - sstep(0.0, 0.08, u));
function paramGeom(nu, nv, fn) {
  const pos = [], idx = [];
  for (let i = 0; i <= nu; i++) for (let j = 0; j <= nv; j++) { const p = fn(i / nu, j / nv); pos.push(p[0], p[1], p[2]); }
  for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) { const a = i * (nv + 1) + j, b = a + nv + 1; idx.push(a, b, a + 1, b, b + 1, a + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
}
const uMap = s => 0.5 - 0.5 * Math.cos(Math.PI * s);
function soleGeom(bot, thk, wScale) {
  return paramGeom(64, 28, (s, v) => {
    const u = uMap(s); const z = HEEL_Z + u * SHOE_L;
    const w = footW(u) * wScale; const yb = bot(u), yt = yb + thk(u);
    const a = v * Math.PI * 2; const c = Math.cos(a), sn = Math.sin(a);
    const pw = 0.35; // squircle exponent
    const x = w * Math.sign(c) * Math.pow(Math.abs(c), pw) * (1 + 0.06 * Math.max(-sn, 0));
    const y = (yb + yt) / 2 + (yt - yb) / 2 * Math.sign(sn) * Math.pow(Math.abs(sn), pw);
    return [x, y, z];
  });
}
const upH = u => { const k = [[0, 0.04], [0.04, 0.078], [0.14, 0.086], [0.28, 0.084], [0.42, 0.068], [0.58, 0.050], [0.75, 0.035], [0.88, 0.025], [0.96, 0.014], [1.0, 0.0]]; for (let i = 0; i < k.length - 1; i++) if (u <= k[i + 1][0]) { const f = (u - k[i][0]) / (k[i + 1][0] - k[i][0]); const s = f * f * (3 - 2 * f); return lerp(k[i][1], k[i + 1][1], s); } return 0; };
const upperTop = (u) => soleBot(u) + soleThk(u) - 0.004;
const upperPt = (u, v) => {
  const z = HEEL_Z + u * SHOE_L; const w = footW(u) * 0.96; const a = v * Math.PI;
  const c = Math.cos(a), sn = Math.sin(a);
  const x = w * Math.sign(c) * Math.pow(Math.abs(c), 0.7) * (1 - 0.22 * sn);
  const y = upperTop(u) + upH(u) * Math.pow(sn, 0.55);
  return [x, y, z];
};
const upperG = paramGeom(64, 24, (s, v) => upperPt(uMap(s), v));
function makeShoe() {
  const g = new THREE.Group();
  const add = (geo, mat) => { const m = new THREE.Mesh(geo, mat); m.castShadow = true; m.receiveShadow = true; g.add(m); return m; };
  add(soleGeom(soleBot, soleThk, 1.04), midsoleMat);
  add(soleGeom(u => soleBot(u) - 0.002, () => 0.008, 1.0), outsoleMat);
  add(upperG, upperMat);
  // laces
  for (let i = 0; i < 5; i++) {
    const u = 0.46 + i * 0.055; const p = upperPt(u, 0.5);
    const lb = add(new THREE.BoxGeometry(0.036, 0.005, 0.009), laceMat);
    lb.position.set(0, p[1] + 0.002, p[2]);
    const slope = Math.atan2(upperPt(u + 0.01, 0.5)[1] - p[1], 0.01 * SHOE_L);
    lb.rotation.x = -slope;
  }
  // heel tab
  const ht = add(new THREE.BoxGeometry(0.018, 0.03, 0.008), midsoleMat);
  const hp = upperPt(0.03, 0.5); ht.position.set(0, hp[1] + 0.008, HEEL_Z + 0.006); ht.rotation.x = 0.25;
  runner.add(g);
  return g;
}
const shoes = { R: makeShoe(), L: makeShoe() };

// --- gait
function hermite(keys, s, t0, t1) { // keys: [[sigma, value]], tangents per sigma
  const n = keys.length;
  let i = 0; while (i < n - 2 && s > keys[i + 1][0]) i++;
  const [s0, p0] = keys[i], [s1, p1] = keys[i + 1];
  const h = s1 - s0; const f = clamp((s - s0) / h, 0, 1);
  const tan = (j) => { if (j === 0) return t0; if (j === n - 1) return t1; return (keys[j + 1][1] - keys[j - 1][1]) / (keys[j + 1][0] - keys[j - 1][0]); };
  const m0 = tan(i) * h, m1 = tan(i + 1) * h;
  const f2 = f * f, f3 = f2 * f;
  return (2 * f3 - 3 * f2 + 1) * p0 + (f3 - 2 * f2 + f) * m0 + (-2 * f3 + 3 * f2) * p1 + (f3 - f2) * m1;
}
const SW_FW = [[0, -0.405], [0.18, -0.47], [0.40, -0.31], [0.60, 0.03], [0.80, 0.27], [1.0, 0.16]];
const SW_UP = [[0, 0.162], [0.18, 0.33], [0.40, 0.54], [0.60, 0.49], [0.80, 0.25], [1.0, 0.085]];
const SW_TH = [[0, 50], [0.18, 68], [0.40, 62], [0.60, 32], [0.80, 6], [1.0, 0]];
const BALL = 0.14;
function footPose(t, rightLeg) {
  // last footfall of this leg
  let k = Math.floor((t - T0) / TS);
  if (isRight(k) !== rightLeg) k -= 1;
  const tau = t - footT(k);
  let fw, up, th;
  if (tau < TST) {
    const s = tau / TST;
    th = 50 * Math.pow(sstep(0.3, 1.0, s), 1.4) * D2R;
    const ball = contactU(k) - bodyU(t);
    fw = ball + (-BALL * Math.cos(th) + ANK_H * Math.sin(th));
    up = BALL * Math.sin(th) + ANK_H * Math.cos(th);
  } else {
    const s = (tau - TST) / (2 * TS - TST);
    fw = hermite(SW_FW, s, -0.9, -1.15);
    up = hermite(SW_UP, s, 0.75, -0.3);
    th = hermite(SW_TH, s, 60, -10) * D2R;
  }
  return { fw, up, th, k, tau };
}
function legFwdness(t) { // +1 when the right thigh is most forward
  const ph = ((t - T0) / (2 * TS)) % 1;
  return Math.cos(2 * Math.PI * (ph - 0.81));
}
const V3 = (x, y, z) => new THREE.Vector3(x, y, z);
const tmpMat = new THREE.Matrix4();
function placeSeg(mesh, from, to, fwdHint) {
  const yAx = from.clone().sub(to).normalize();
  let zAx = fwdHint.clone().sub(yAx.clone().multiplyScalar(fwdHint.dot(yAx))).normalize();
  const xAx = new THREE.Vector3().crossVectors(yAx, zAx);
  tmpMat.makeBasis(xAx, yAx, zAx); mesh.quaternion.setFromRotationMatrix(tmpMat); mesh.position.copy(from);
}
function ik2(hip, ankle, L1, L2, pole) {
  const dv = ankle.clone().sub(hip); let d = dv.length();
  const dd = clamp(d, 0.05, L1 + L2 - 0.002);
  const u = dv.clone().normalize();
  const a = Math.acos(clamp((L1 * L1 + dd * dd - L2 * L2) / (2 * L1 * dd), -1, 1));
  const n = pole.clone().sub(u.clone().multiplyScalar(pole.dot(u))).normalize();
  const knee = hip.clone().add(u.clone().multiplyScalar(Math.cos(a) * L1)).add(n.multiplyScalar(Math.sin(a) * L1));
  const ank = hip.clone().add(u.multiplyScalar(dd));
  return { knee, ank };
}
function hipJointH(t) { return 0.93 + 0.03 * Math.cos(2 * Math.PI * (t - (T0 + 0.305)) / TS); }
function updateRunner(t) {
  const u = bodyU(t);
  runner.position.set(0, 0, -u);
  runner.rotation.y = Math.PI; // local +z = forward (-z world), local +x = runner's left
  const fR = legFwdness(t);
  const hjH = hipJointH(t);
  const pelYaw = 7 * D2R * fR, pelPitch = 6 * D2R, pelRoll = 0;
  const pelQ = new THREE.Quaternion().setFromEuler(new THREE.Euler(pelPitch, pelYaw, pelRoll, 'YXZ'));
  const pelC = V3(0, hjH + 0.05, -0.02);
  pelvis.position.copy(pelC); pelvis.quaternion.copy(pelQ);
  const chYaw = -7 * D2R * fR, chPitch = 11 * D2R;
  const chQ = new THREE.Quaternion().setFromEuler(new THREE.Euler(chPitch, chYaw, 0, 'YXZ'));
  const waist = pelC.clone().add(V3(0, 0.14, 0).applyQuaternion(pelQ));
  chest.position.copy(waist); chest.quaternion.copy(chQ);
  const neckBase = waist.clone().add(V3(0, 0.40, 0.0).applyQuaternion(chQ));
  const headQ = new THREE.Quaternion().setFromEuler(new THREE.Euler(2 * D2R, chYaw * 0.3, 0, 'YXZ'));
  const headC = neckBase.clone().add(V3(0, 0.16, 0.03).applyQuaternion(new THREE.Quaternion().setFromEuler(new THREE.Euler(5 * D2R, 0, 0))));
  placeSeg(neck, neckBase.clone().add(V3(0, 0.06, 0)).applyMatrix4(new THREE.Matrix4()), neckBase.clone().add(V3(0, -0.02, 0)), V3(0, 0, 1));
  neck.position.copy(headC.clone().add(V3(0, -0.07, -0.015)));
  head.position.copy(headC); head.quaternion.copy(headQ);
  hair.position.copy(headC).add(V3(0, 0.008, -0.008)); hair.quaternion.copy(headQ);

  for (const s of ['R', 'L']) {
    const right = s === 'R'; const lat = right ? -1 : 1; // local +x = left
    const fp = footPose(t, right);
    const hip = pelC.clone().add(V3(lat * 0.088, -0.05, 0).applyQuaternion(pelQ));
    const ankT = V3(lat * 0.072, fp.up, fp.fw);
    const fwdPole = V3(lat * 0.08, 0, 1).normalize();
    const { knee, ank } = ik2(hip, ankT, L_TH, L_SH, fwdPole);
    const L = legs[s];
    placeSeg(L.thigh, hip, knee, V3(0, 0, 1));
    placeSeg(L.shin, knee, ank, V3(0, 0, 1));
    L.knee.position.copy(knee);
    placeSeg(L.sock, ank.clone().add(knee.clone().sub(ank).normalize().multiplyScalar(0.035)), ank, V3(0, 0, 1));
    L.sock.position.copy(ank.clone().add(knee.clone().sub(ank).normalize().multiplyScalar(0.022)));
    const sh = shoes[s];
    sh.position.copy(ank);
    sh.quaternion.setFromEuler(new THREE.Euler(fp.th, lat * -4 * D2R, 0, 'YXZ'));
    // arm on this side swings opposite to this leg
    const legF = right ? fR : -fR;
    const armF = -legF;
    const shoulder = waist.clone().add(V3(lat * 0.172, 0.355, -0.01).applyQuaternion(chQ));
    const a = (6 + 40 * armF) * D2R;
    const e = (82 + 22 * Math.max(armF, 0) - 6 * Math.max(-armF, 0)) * D2R;
    const inward = 0.10 + 0.12 * Math.max(armF, 0);
    const uaDir = V3(lat * 0.06, -Math.cos(a), Math.sin(a)).normalize().applyQuaternion(new THREE.Quaternion().setFromEuler(new THREE.Euler(chPitch * 0.4, chYaw, 0, 'YXZ')));
    const elbow = shoulder.clone().add(uaDir.clone().multiplyScalar(L_UA));
    const faDir = V3(-lat * inward, -Math.cos(a + e), Math.sin(a + e)).normalize().applyQuaternion(new THREE.Quaternion().setFromEuler(new THREE.Euler(chPitch * 0.4, chYaw, 0, 'YXZ')));
    const wrist = elbow.clone().add(faDir.clone().multiplyScalar(L_FA));
    const A = arms[s];
    placeSeg(A.ua, shoulder, elbow, V3(0, 0, -1));
    placeSeg(A.fa, elbow, wrist, V3(0, 1, 0));
    A.delt.position.copy(shoulder.clone().add(V3(lat * 0.005, -0.005, 0)));
    A.elbow.position.copy(elbow);
    A.hand.position.copy(wrist.clone().add(faDir.clone().multiplyScalar(0.035)));
    A.hand.quaternion.setFromUnitVectors(V3(0, 1, 0), faDir.clone().negate());
  }
}

// ------------------------------------------------------------------ dust sparks at contacts
const sparkN = 120;
const sparkGeo = new THREE.BufferGeometry();
const sparkPos = new Float32Array(sparkN * 3); sparkGeo.setAttribute('position', new THREE.BufferAttribute(sparkPos, 3));
const sparkTex = (() => { const c = document.createElement('canvas'); c.width = c.height = 64; const g = c.getContext('2d'); const gr = g.createRadialGradient(32, 32, 0, 32, 32, 32); gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.35, 'rgba(255,255,255,0.6)'); gr.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = gr; g.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })();
const sparkMat = new THREE.PointsMaterial({ map: sparkTex, blending: THREE.AdditiveBlending, color: new THREE.Color(1.0, 0.72, 0.42).multiplyScalar(2.5), size: 0.018, sizeAttenuation: true, transparent: true, depthWrite: false, fog: false });
const sparks = new THREE.Points(sparkGeo, sparkMat); sparks.frustumCulled = false; scene.add(sparks);
const sparkSeeds = Array.from({ length: sparkN }, () => [rng(), rng(), rng(), rng()]);
function updateSparks(t) {
  // only the first three footfalls (close shot) emit visible sparks
  for (let i = 0; i < sparkN; i++) {
    const k = i % 3; const [a, b, c, d] = sparkSeeds[i];
    const tt = t - footT(k);
    if (tt < 0 || tt > 0.8) { sparkPos[i * 3 + 1] = -50; continue; }
    const ang = a * Math.PI * 2, sp = 0.6 + 1.6 * b;
    const r = sp * (1 - Math.exp(-tt * 4)) / 4 * 3.5;
    const y = (0.3 + 1.4 * c) * tt - 2.2 * tt * tt;
    sparkPos[i * 3] = contactX(k) + Math.cos(ang) * r;
    sparkPos[i * 3 + 1] = Math.max(y, 0.005) * (tt < 0.8 - 0.3 * d ? 1 : -100);
    sparkPos[i * 3 + 2] = -contactU(k) + Math.sin(ang) * r;
  }
  sparkGeo.attributes.position.needsUpdate = true;
  sparkMat.opacity = 1;
  sparkMat.size = 0.014;
}

// ------------------------------------------------------------------ camera
const CAM = {
  az0: -64, az1: 14, el0: 5.0, el1: 24, d0: 1.7, d1: 64, fov0: 34, fov1: 44,
};
function updateCamera(t) {
  const u = bodyU(t);
  const p = sstep5(0.42, 2.98, t);
  const pd = sstep5(0.45, 3.02, t);
  const az = lerp(CAM.az0, CAM.az1, sstep5(0.38, 2.75, t)) * D2R;
  const el = lerp(CAM.el0, CAM.el1, sstep5(0.5, 2.9, t)) * D2R;
  const dist = Math.exp(lerp(Math.log(CAM.d0), Math.log(CAM.d1), pd));
  // target: from the feet to a point ahead of the runner
  const ahead = lerp(0.05, 0.0, p) + dist * lerp(0.0, 0.42, sstep5(0.5, 3.0, t));
  const ty = lerp(0.16, 0.0, p);
  const target = new THREE.Vector3(0, ty, -u - ahead);
  const runnerPt = new THREE.Vector3(0, ty, -u);
  // orbit around the runner (az 0 = directly behind, + = to the right)
  const off = new THREE.Vector3(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)).multiplyScalar(dist);
  camera.position.copy(runnerPt).add(off);
  // gentle drift + micro float
  camera.position.y += 0.012 * Math.sin(t * 2.1) * (1 - p);
  camera.fov = lerp(CAM.fov0, CAM.fov1, sstep5(0.5, 2.9, t));
  camera.near = clamp(dist * 0.05, 0.08, 3.0);
  camera.updateProjectionMatrix();
  camera.lookAt(target);
  return { dist, p };
}

// ------------------------------------------------------------------ post
const rt = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: 4 });
const composer = new EffectComposer(renderer, rt);
composer.setPixelRatio(1); composer.setSize(W, H);
composer.addPass(new RenderPass(scene, camera));
const bloom = new UnrealBloomPass(new THREE.Vector2(W, H), 0.6, 0.7, 2.4);
composer.addPass(bloom);
composer.addPass(new OutputPass());
const gradePass = new ShaderPass({
  uniforms: { tDiffuse: { value: null }, uRes: { value: new THREE.Vector2(W, H) }, uTilt: { value: 0 }, uFocusY: { value: 0.3 }, uTime: { value: 0 }, uVig: { value: 0.28 } },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform vec2 uRes; uniform float uTilt; uniform float uFocusY; uniform float uTime; uniform float uVig;
    varying vec2 vUv;
    float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233))) * 43758.5453); }
    void main(){
      vec2 uv = vUv;
      float blurAmt = uTilt * smoothstep(0.10, 0.55, abs(uv.y - uFocusY));
      vec3 c = texture2D(tDiffuse, uv).rgb;
      if (blurAmt > 0.001) {
        vec3 acc = c; float wsum = 1.0;
        for (int i = 0; i < 16; i++) {
          float a = float(i) * 2.39996; float r = sqrt(float(i) + 0.5) / 4.0;
          vec2 o = vec2(cos(a), sin(a)) * r * blurAmt * 9.0 / uRes;
          acc += texture2D(tDiffuse, uv + o).rgb; wsum += 1.0;
        }
        c = acc / wsum;
      }
      // grade: cool lift in the shadows, warm highlights
      float l = dot(c, vec3(0.299, 0.587, 0.114));
      c = mix(c, c * vec3(0.94, 0.98, 1.08) + vec3(0.010, 0.014, 0.030), 1.0 - smoothstep(0.0, 0.55, l));
      c = mix(c, c * vec3(1.03, 1.0, 0.95), smoothstep(0.55, 1.0, l));
      vec2 q = uv - 0.5; q.x *= uRes.x / uRes.y;
      c *= 1.0 - uVig * dot(q, q) * 1.6;
      c += (h(uv * uRes + uTime * 61.0) - 0.5) * 0.018;
      gl_FragColor = vec4(c, 1.0);
    }`,
});
composer.addPass(gradePass);

// ------------------------------------------------------------------ frame
function renderFrame(t) {
  T_NOW = t;
  sharedU.uTime.value = t;
  // sun breaks the horizon over the shot
  sharedU.uSunEl.value = lerp(-1.8, 1.6, sstep(0.3, 3.0, t)) * D2R;
  skyMat.uniforms.uSunI.value = 1.0;
  sharedU.uHazeBoost.value = lerp(0.75, 1.25, sstep(0.5, 3.0, t));
  for (const k of Object.values(kits)) k.update(t);
  updateRunner(t);
  updateSparks(t);
  const { dist, p } = updateCamera(t);
  // fog & mist: misty plain up close, clearer depth later
  scene.fog.density = lerp(1 / 55, 1 / 470, sstep(0.3, 2.6, t));
  sharedU.uMistA.value = lerp(0.03, 0.0035, sstep(0.3, 2.6, t));
  sharedU.uMistB.value = lerp(0.6, 0.10, sstep(0.3, 2.6, t));
  sun.intensity = lerp(3.6, 4.4, sstep(0.5, 3.0, t));
  if (params.get('nofog')) { scene.fog.density = 0; sharedU.uMistA.value = 0; }
  bloom.enabled = !params.get('nobloom');
  if (params.get('noground')) ground.visible = false;
  if (params.get('notile')) kits.tile.mesh.visible = false;
  // shadow frustum follows the camera framing
  const half = clamp(dist * 1.35, 2.2, 175);
  const center = new THREE.Vector3(0, 0, -bodyU(t) - lerp(0, 40, p));
  sun.target.position.copy(center);
  sun.position.copy(center).add(sunLightDir.clone().multiplyScalar(600));
  const sc = sun.shadow.camera; sc.left = -half; sc.right = half; sc.top = half; sc.bottom = -half; sc.near = 1; sc.far = 1400; sc.updateProjectionMatrix();
  sun.shadow.normalBias = 0.002 + half * 0.0004;
  sun.shadow.bias = -0.0002 - half * 0.000002;
  sun.updateMatrixWorld(); sun.target.updateMatrixWorld();
  // tilt-shift miniature feel grows as we rise
  gradePass.uniforms.uTilt.value = lerp(0, 1.0, sstep(1.9, 2.9, t));
  gradePass.uniforms.uFocusY.value = 0.30;
  gradePass.uniforms.uTime.value = t;
  composer.render();
}
window.renderFrame = renderFrame;
window.__kits = kits; window.__cam = camera;
window.__ready = true;
