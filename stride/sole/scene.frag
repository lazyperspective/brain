#version 300 es
// SOLE: one foot strike as an epic. Exterior macro (wet asphalt, knit shoe, droplets)
// and the interior foam world (translucent bubble domes + travelling energy wave).
precision highp float;
precision highp int;
out vec4 fragColor;

uniform vec2  uRes;
uniform float uT;
uniform vec2  uJit;
uniform float uInvSpp;          // sub-pixel jitter (AA accumulation)
// exterior
uniform vec3  uCamPos, uCamTgt;
uniform float uFov;
uniform vec3  uShoePos;
uniform float uShoeAng;      // pitch (rad), + = toe up
uniform float uComp;         // midsole compression 0..1
uniform float uShinAng;      // shin lean (rad), + = knee forward
uniform float uFocusE, uApE;
uniform float uImpactT;      // seconds since heel contact (<0 before)
uniform vec3  uImpactP;      // world impact point
uniform float uToeT;         // seconds since toe-off push (<0 before)
uniform vec3  uToeP;
uniform sampler2D uDrops;    // N x 2 : (pos, r) (vel, alpha)
uniform int   uNDrops;
// interior
uniform vec3  uICamPos, uICamTgt;
uniform float uIFov, uIRoll;
uniform float uWaveS, uWaveA, uRebound;
uniform float uFocusI, uApI;
uniform float uIris;         // radius of pore opening (in units of half frame height)
uniform float uMode;         // 0 = exterior only, 1 = interior only, 0.5 = both (iris)
uniform float uFlash;

#define PI 3.14159265

// ---------------------------------------------------------------- utils
float hash11(float p){ p = fract(p*0.1031); p *= p+33.33; p *= p+p; return fract(p); }
float hash21(vec2 p){ vec3 p3 = fract(vec3(p.xyx)*0.1031); p3 += dot(p3, p3.yzx+33.33); return fract((p3.x+p3.y)*p3.z); }
vec2  hash22(vec2 p){ vec3 p3 = fract(vec3(p.xyx)*vec3(.1031,.1030,.0973)); p3 += dot(p3, p3.yzx+33.33); return fract((p3.xx+p3.yz)*p3.zy); }
vec3  hash33(vec3 p3){ p3 = fract(p3*vec3(.1031,.1030,.0973)); p3 += dot(p3, p3.yxz+33.33); return fract((p3.xxy+p3.yxx)*p3.zyx); }
float noise2(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(hash21(i),hash21(i+vec2(1,0)),f.x), mix(hash21(i+vec2(0,1)),hash21(i+vec2(1,1)),f.x), f.y); }
float noise3(vec3 p){ vec3 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  float n000=hash33(i).x, n100=hash33(i+vec3(1,0,0)).x, n010=hash33(i+vec3(0,1,0)).x, n110=hash33(i+vec3(1,1,0)).x;
  float n001=hash33(i+vec3(0,0,1)).x, n101=hash33(i+vec3(1,0,1)).x, n011=hash33(i+vec3(0,1,1)).x, n111=hash33(i+vec3(1,1,1)).x;
  return mix(mix(mix(n000,n100,f.x),mix(n010,n110,f.x),f.y), mix(mix(n001,n101,f.x),mix(n011,n111,f.x),f.y), f.z); }
float fbm2(vec2 p){ float a=0.5, s=0.; for(int i=0;i<4;i++){ s+=a*noise2(p); p=p*2.03+vec2(1.7,9.2); a*=0.5;} return s; }
float smin(float a, float b, float k){ float h = max(k-abs(a-b),0.)/k; return min(a,b) - h*h*k*0.25; }
float smax(float a, float b, float k){ return -smin(-a,-b,k); }
mat2 rot(float a){ float c=cos(a), s=sin(a); return mat2(c,-s,s,c); }
float sdEll2(vec2 p, vec2 r){ float k0 = length(p/r), k1 = length(p/(r*r)); return k0*(k0-1.)/k1; }
float sdEll3(vec3 p, vec3 r){ float k0 = length(p/r), k1 = length(p/(r*r)); return k0*(k0-1.)/k1; }
float sdRoundCone(vec3 p, vec3 a, vec3 b, float r1, float r2){
  vec3 ba = b-a; float l2 = dot(ba,ba); float rr = r1-r2; float a2 = l2-rr*rr; float il2 = 1./l2;
  vec3 pa = p-a; float y = dot(pa,ba); float z = y-l2; vec3 xv = pa*l2-ba*y; float x2 = dot(xv,xv);
  float y2 = y*y*l2; float z2 = z*z*l2; float k = sign(rr)*rr*rr*x2;
  if(sign(z)*a2*z2 > k) return sqrt(x2+z2)*il2 - r2;
  if(sign(y)*a2*y2 < k) return sqrt(x2+y2)*il2 - r1;
  return (sqrt(x2*a2*il2)+y*rr)*il2 - r1; }

// =====================================================================
//                              EXTERIOR
// =====================================================================
// shoe-local: x toe-forward, y up, z lateral (+z faces camera). 1 unit = 10 cm.
float outline(vec2 p){
  float heel = sdEll2(p-vec2(-0.80, 0.0), vec2(0.58, 0.385));
  float fore = sdEll2(p-vec2( 0.62,-0.035), vec2(0.86, 0.485));
  return smin(heel, fore, 0.30);
}
float ybot(float x){ float toe = smoothstep(0.30,1.48,x); float hl = smoothstep(-0.85,-1.42,x);
  return 0.035 + 0.30*toe*toe + 0.11*hl*hl; }
float thick(float x){
  float th = mix(0.29, 0.45, smoothstep(0.55,-0.85,x));
  th *= mix(1., 0.62, smoothstep(0.95,1.48,x));
  return th; }

// midsole: sculpted foam with flare, a flowing groove and a raised heel cup
float sdMidsole(vec3 p, out float vOut){
  float yb = ybot(p.x);
  float th = thick(p.x);
  // compression mostly under heel/midfoot
  float cz = uComp*mix(0.17, 0.08, smoothstep(-0.6,1.0,p.x));
  th *= 1.0 - cz;
  float o = outline(p.xz);
  float heelZ = smoothstep(-0.35,-1.05,p.x);
  float cup = 0.085*heelZ*smoothstep(-0.16,-0.02,o);       // heel cup wall
  float yt = yb + th + cup;
  float v = clamp((p.y-yb)/max(th,1e-3),0.,1.3);
  vOut = v;
  float flare = 0.045*(1.-v)*(1.-v) + 0.055*cz/0.17*sin(PI*clamp(v,0.,1.));
  // flowing sculpt groove across the sidewall
  float line = 0.48 + 0.17*sin(p.x*1.9+0.6) - 0.10*heelZ;
  float groove = 0.028*exp(-pow((v-line)/0.06,2.));
  float d2 = o - flare + groove;
  float yc = 0.5*(yb+yt), hh = 0.5*(yt-yb);
  vec2 w = vec2(d2, abs(p.y-yc)-hh) + 0.045;
  return min(max(w.x,w.y),0.) + length(max(w,0.)) - 0.045;
}
float sdOutsole(vec3 p){
  float yb = ybot(p.x);
  float o = outline(p.xz) + 0.012;
  float d = max(o, abs(p.y-(yb-0.019))-0.019);
  // tread: lateral grooves underneath
  float g = abs(fract(p.x*4.2 + 0.5*sin(p.z*3.))-0.5)/4.2;
  d = max(d, -(max(0.018-g, 0.)*1.0 - 0.0) + 0.0);
  return d - 0.006;
}
float sdUpper(vec3 p){
  float yt = ybot(p.x)+thick(p.x)*(1.-uComp*0.12);
  vec3 p0 = p; p.y -= 0.07;
  float toe  = sdEll3(p-vec3( 0.97, 0.40,-0.025), vec3(0.54,0.19,0.40));
  float vamp = sdEll3(p-vec3( 0.33, 0.52,-0.01), vec3(0.74,0.33,0.435));
  float inst = sdEll3(p-vec3(-0.30, 0.72, 0.0 ), vec3(0.62,0.40,0.355));
  float heel = sdEll3(p-vec3(-0.86, 0.70, 0.0 ), vec3(0.50,0.47,0.345));
  float d = smin(smin(toe,vamp,0.22), smin(inst,heel,0.25), 0.25);
  d = smax(d, -(p0.y-yt+0.04), 0.03);
  // collar top line: low over the ankle, rising at heel tab and at tongue
  float collar = 0.98 + 0.16*smoothstep(-0.95,-1.30,p.x) + 0.24*smoothstep(-0.28,0.10,p.x) - 0.10*exp(-pow((p.x+0.52)/0.25,2.))*smoothstep(0.1,0.3,abs(p.z));
  d = smax(d, p.y-collar, 0.06);
  return d;
}
vec3 shinDir(){ float a = uShinAng; return vec3(sin(a), cos(a), 0.); }
vec3 toLocal(vec3 p){ vec3 q = p - uShoePos; q.xy = rot(uShoeAng)*q.xy; return q; }
vec3 toWorldDir(vec3 d){ d.xy = rot(-uShoeAng)*d.xy; return d; }
vec3 ankleW(){ vec3 a = vec3(-0.52,1.00,0.0); a.xy = rot(-uShoeAng)*a.xy; return a + uShoePos; }

float sdLeg(vec3 p, out float sockMask){
  vec3 a = ankleW() + vec3(0.,-0.10,0.);
  vec3 sd = shinDir();
  vec3 b = a + sd*1.6;
  vec3 c = a + sd*3.6;
  float d1 = sdRoundCone(p, a, b, 0.265, 0.345);
  vec3 back = normalize(vec3(-sd.y, sd.x, 0.));
  float d2 = sdRoundCone(p, b - back*0.04, c - back*0.02, 0.345, 0.46);
  float d = smin(d1, d2, 0.25);
  d = smin(d, sdRoundCone(p, a - back*0.17 + sd*0.05, a - back*0.10 + sd*1.4, 0.10, 0.16), 0.12); // achilles
  d = smin(d, sdRoundCone(p, a - back*0.16 + sd*1.9, a - back*0.12 + sd*3.0, 0.30, 0.40), 0.35);    // calf
  d = smin(d, length(p - (a + back*0.0 + vec3(0.,0.,0.20) + sd*0.12)) - 0.10, 0.08);                 // ankle bone
  float h = dot(p-a, sd);
  sockMask = 1. - smoothstep(0.62, 0.65, h);
  return d;
}

float gMat;
float gV;
float mapE(vec3 p){
  float d = 1e9; gMat = 0.;
  // shoe bound
  vec3 q = toLocal(p);
  float bnd = length((q - vec3(0.05,0.5,0.))/vec3(1.75,1.1,0.8)) - 1.0;
  if (bnd < 0.4){
    float v;
    float m = sdMidsole(q, v);
    if (m < d){ d = m; gMat = 1.; gV = v; }
    float o = sdOutsole(q);
    if (o < d){ d = o; gMat = 2.; }
    // sculpted heel clip in the same pearl foam family
    float hcE = sdEll3(q-vec3(-0.86, 0.77, 0.0), vec3(0.535,0.505,0.38));
    float clip = abs(hcE) - 0.016;
    float topLine = ybot(q.x)+thick(q.x) + 0.20 + 0.10*smoothstep(-0.95,-1.3,q.x) - 0.24*smoothstep(-1.0,-0.62,q.x);
    clip = smax(clip, q.y - topLine, 0.03);
    clip = smax(clip, q.x + 0.62 + 0.25*(q.y-0.5), 0.04);
    clip = smax(clip, -(q.y - 0.3), 0.02);
    if (clip < d){ d = clip; gMat = 1.; gV = 1.1; }
    float u = sdUpper(q);
    u = smax(u, -m + 0.008, 0.02);
    if (u < d){ d = u; gMat = 3.; }
    if (q.y > 0.75 && q.x > -0.25 && q.x < 0.75){
      float la = 1e9;
      for(int i=0;i<5;i++){
        float x = -0.10 + float(i)*0.13;
        float ty = max(0.59+0.33*sqrt(max(1.-pow((x-0.33)/0.74,2.),0.)), 0.79+0.40*sqrt(max(1.-pow((x+0.3)/0.62,2.),0.))) + 0.02;
        vec3 a = vec3(x-0.03, ty-0.085, -0.21), b = vec3(x+0.02, ty+0.012, 0.0), c = vec3(x-0.03, ty-0.085, 0.21);
        vec3 pa = q-a, ba = b-a; float h = clamp(dot(pa,ba)/dot(ba,ba),0.,1.);
        la = min(la, length(pa-ba*h) - 0.021);
        pa = q-b; ba = c-b; h = clamp(dot(pa,ba)/dot(ba,ba),0.,1.);
        la = min(la, length(pa-ba*h) - 0.021);
      }
      if (la < d){ d = la; gMat = 6.; }
    }
  } else d = bnd*0.7;
  float sm;
  float l = sdLeg(p, sm);
  l = smax(l, -(sdUpper(q)-0.01), 0.04);
  if (l < d){ d = l; gMat = 4. + (1.-sm); }
  return d;
}
vec3 normE(vec3 p){ vec2 e = vec2(0.0015,0.);
  return normalize(vec3(mapE(p+e.xyy)-mapE(p-e.xyy), mapE(p+e.yxy)-mapE(p-e.yxy), mapE(p+e.yyx)-mapE(p-e.yyx))); }

float marchE(vec3 ro, vec3 rd, float tmax){
  float t = 0.02;
  for(int i=0;i<130;i++){
    vec3 p = ro+rd*t;
    float d = mapE(p);
    if (d < 0.0006*t) return t;
    t += d*0.85;
    if (t > tmax) break;
  }
  return -1.;
}
float shadowE(vec3 ro, vec3 rd){
  float res = 1., t = 0.02;
  for(int i=0;i<40;i++){
    float h = mapE(ro+rd*t);
    res = min(res, 9.*h/t);
    t += clamp(h, 0.02, 0.25);
    if (res < 0.01 || t > 5.) break;
  }
  return clamp(res,0.,1.);
}
float aoE(vec3 p, vec3 n){
  float o = 0., s = 1.;
  for(int i=1;i<=5;i++){ float h = 0.03*float(i)*float(i); o += (h - mapE(p+n*h))*s; s *= 0.6; }
  return clamp(1.-1.6*o, 0., 1.);
}

// lights (directions TO the light)
const vec3 L1 = normalize(vec3( 1.05, 0.85,-1.25)); const vec3 C1 = vec3(1.00,0.60,0.30)*3.2;   // warm key, back-right
const vec3 L2 = normalize(vec3(-1.35, 0.55,-0.85)); const vec3 C2 = vec3(0.32,0.55,1.00)*2.6;   // cool rim, back-left
const vec3 L3 = normalize(vec3( 0.15, 1.00, 0.25)); const vec3 C3 = vec3(0.85,0.90,1.00)*0.55;  // top softbox
const vec3 L4 = normalize(vec3( 0.35, 0.25, 1.00)); const vec3 C4 = vec3(0.30,0.36,0.50)*0.30;  // low front fill

vec3 bokeh(vec3 rd){
  vec3 c = vec3(0.);
  float az = atan(rd.x, -rd.z);
  float el = rd.y;
  for(int L=0; L<2; L++){
    float sc = L==0 ? 9.0 : 16.0;
    vec2 g = vec2(az*sc, el*sc*1.0);
    vec2 ip = floor(g);
    for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){
      vec2 cid = ip+vec2(i,j);
      vec2 h = hash22(cid + float(L)*31.7);
      vec2 cp = cid + 0.2 + 0.6*h;
      float elc = cp.y/sc;
      if (elc < 0.005 || elc > 0.42) continue;
      float pres = step(0.45, hash21(cid*1.3+7.1+float(L)));
      float r = (0.16 + 0.22*h.x) * (L==0?1.0:0.8);
      float dd = length(g-cp);
      float disc = smoothstep(r, r*0.86, dd);
      disc *= 0.75 + 0.25*smoothstep(r*0.55, r*0.95, dd);  // brighter rim (lens bokeh)
      float warm = hash21(cid+3.3);
      vec3 col = warm > 0.45 ? vec3(1.0,0.55,0.22) : vec3(0.35,0.60,1.0);
      if (warm > 0.88) col = vec3(1.0,0.25,0.30);
      float b = (0.10 + 0.25*h.y) * exp(-elc*4.) * (L==0?1.0:0.55);
      c += disc*pres*col*b;
    }
  }
  return c;
}
vec3 envE(vec3 rd){
  float el = rd.y;
  vec3 c = mix(vec3(0.006,0.008,0.016), vec3(0.020,0.026,0.050), exp(-abs(el)*5.));
  c += vec3(0.05,0.03,0.02)*exp(-abs(el-0.02)*30.)*0.6;       // faint far street glow
  c += bokeh(rd);
  // light sources as soft emitters (seen in droplets / reflections)
  c += C1*0.9*pow(max(dot(rd,L1),0.),400.) + C1*0.05*pow(max(dot(rd,L1),0.),12.);
  c += C2*0.9*pow(max(dot(rd,L2),0.),400.) + C2*0.05*pow(max(dot(rd,L2),0.),12.);
  c += C3*0.6*pow(max(dot(rd,L3),0.),40.);
  return c;
}

// wet asphalt
float puddle(vec2 xz){ return smoothstep(0.42, 0.58, fbm2(xz*0.55+vec2(3.1,1.7))); }
vec3 groundNormal(vec3 p, out float wet, out float rough){
  vec2 xz = p.xz;
  float pd = puddle(xz);
  wet = mix(0.55, 1.0, pd);
  // aggregate bumps
  vec2 e = vec2(0.004,0.);
  float h0 = fbm2(xz*28.), hx = fbm2((xz+e.xy)*28.), hz = fbm2((xz+e.yx)*28.);
  vec3 n = normalize(vec3(-(hx-h0)/e.x*0.0045, 1., -(hz-h0)/e.x*0.0045));
  n = normalize(mix(n, vec3(0,1,0), pd*0.85));
  // ripples from heel impact and toe-off
  for(int k=0;k<2;k++){
    float tt = k==0 ? uImpactT : uToeT;
    vec3  ip = k==0 ? uImpactP : uToeP;
    if (tt > 0.){
      vec2 dvec = xz - ip.xz;
      float r = length(dvec*vec2(0.75,1.0));
      float front = tt*1.1;
      float x = r - front;
      float env = exp(-x*x*6.) * exp(-tt*0.9) * smoothstep(0.0,0.4,r);
      float ring = env*sin(x*38.)*(1.0 + step(x,0.)*0.);
      float rings2 = exp(-max(-x,0.)*2.5)*step(x,0.)*sin(x*55.)*0.5*exp(-tt*1.2);
      float s = (ring + rings2)*0.18;
      vec2 g = normalize(dvec+1e-4);
      n = normalize(n + vec3(g.x, 0., g.y)*s);
    }
  }
  rough = mix(0.35, 0.02, pd);
  return n;
}
vec3 asphaltAlbedo(vec2 xz){
  float a = fbm2(xz*9.);
  float s = hash21(floor(xz*160.));
  float stone = smoothstep(0.82,0.95,s)*0.5;
  return vec3(0.030,0.031,0.034)*(0.6+0.8*a) + stone*vec3(0.04,0.04,0.045);
}

// knit upper pattern -> (bump height, open-mesh mask)
vec2 knit(vec3 q){
  // engineered knit: horizontal courses, V stitches, open zones at forefoot
  vec2 uv = vec2(q.x*38., q.y*52.);
  float row = floor(uv.y);
  float fx = fract(uv.x + 0.5*row);
  float fy = fract(uv.y);
  float v = abs(fx-0.5)*2.;
  float stitch = (1.-pow(abs(fy-0.5-0.35*(v-0.5))*2.,2.))*(1.-0.3*v);
  float zone = smoothstep(-0.1, 0.6, q.x)*smoothstep(0.30,0.55,q.y);
  vec2 hv = vec2(q.x*14., q.y*18.);
  vec2 hc = fract(hv) - 0.5;
  float holes = zone*smoothstep(0.16,0.10,length(hc*vec2(1.,1.3)));
  return vec2(stitch*0.6 - holes*1.2, holes);
}
vec3 upperColor(vec3 q, float holes){
  // sunrise coral -> deep crimson toward heel, heathered yarn
  float g = smoothstep(-1.2, 1.3, q.x);
  vec3 a = vec3(0.42,0.035,0.05);
  vec3 b = vec3(0.95,0.26,0.12);
  vec3 c = mix(a, b, g);
  float heather = hash21(floor(vec2(q.x*76., q.y*104.)));
  c *= 0.82 + 0.3*heather;
  c = mix(c, vec3(0.03,0.01,0.012), holes*0.85);
  return c;
}

vec3 shadeE(vec3 p, vec3 rd, float mat, float vv){
  vec3 n = normE(p);
  vec3 q = toLocal(p);
  vec3 nl = n; nl.xy = rot(uShoeAng)*nl.xy;
  vec3 alb; float rough = 0.5; float spec = 0.04; float sheen = 0.; float sss = 0.;
  if (mat == 1.){           // midsole foam: pearl with warm translucency
    alb = mix(vec3(0.52,0.56,0.62), vec3(0.74,0.72,0.70), smoothstep(0.0,0.9,vv));
    float micro = noise3(q*220.);
    alb *= 0.93 + 0.07*micro;
    // faint iridescent pearl
    alb += 0.05*vec3(0.6,0.3,0.9)*pow(1.-abs(dot(n,-rd)),2.);
    rough = 0.45; spec = 0.035; sss = 1.0;
    // micro pores as bump
    vec3 e = vec3(0.002,0.,0.);
    float c0 = noise3(q*140.);
    n = normalize(n + 0.10*vec3(noise3((q+e.xyy)*140.)-c0, noise3((q+e.yxy)*140.)-c0, noise3((q+e.yyx)*140.)-c0)/0.28);
  } else if (mat == 2.){    // outsole rubber
    alb = vec3(0.025,0.026,0.03); rough = 0.4; spec = 0.05;
  } else if (mat == 3.){    // knit upper
    vec2 kn = knit(q);
    alb = upperColor(q, kn.y);
    float e = 0.004;
    vec3 qx = q + vec3(e,0,0), qy = q + vec3(0,e,0);
    float bx = knit(qx).x - kn.x, by = knit(qy).x - kn.x;
    vec3 tb = toWorldDir(vec3(-bx, -by, 0.)*0.20/e*0.02);
    n = normalize(n + tb);
    rough = 0.7; spec = 0.02; sheen = 1.0; sss = 0.4;
  } else if (mat == 6.){    // laces: cream braided cord
    alb = vec3(0.70,0.66,0.60)*(0.85+0.15*sin(q.x*300.+q.z*300.)); rough = 0.6; sheen = 0.5; sss = 0.5;
  } else if (mat == 4.){    // sock (charcoal knit)
    alb = vec3(0.035,0.036,0.04)*(0.8+0.4*hash21(floor(vec2(p.y*90., atan(p.z,p.x)*40.))));
    rough = 0.8; sheen = 0.8;
  } else {                  // black running tights, satin sheen
    alb = vec3(0.012,0.012,0.015); rough = 0.38; spec = 0.05; sheen = 0.6;
  }
  float ao = aoE(p, n);
  vec3 col = vec3(0.);
  vec3 Ls[4] = vec3[4](L1,L2,L3,L4); vec3 Cs[4] = vec3[4](C1,C2,C3,C4);
  for(int i=0;i<4;i++){
    vec3 L = Ls[i];
    float nd = dot(n,L);
    float dif = sss > 0. ? max((nd + 0.35*sss)/(1.+0.35*sss),0.) : max(nd,0.);
    float sh = (i<2) ? shadowE(p+n*0.01, L) : 1.;
    vec3 h = normalize(L - rd);
    float sp = pow(max(dot(n,h),0.), mix(400., 8., rough)) * mix(40., 1.2, rough);
    float fr = spec + (1.-spec)*pow(1.-max(dot(n,-rd),0.),5.);
    float sh2 = sheen*pow(1.-max(dot(n,-rd),0.),3.)*max(nd+0.3,0.)*0.9;
    col += Cs[i]*sh*(alb*dif + fr*sp*0.25 + sh2*alb*2.5);
  }
  // translucent warm glow at midsole edges where back light passes through
  if (mat == 1.) col += vec3(1.0,0.55,0.35)*0.12*pow(max(dot(rd,L1),0.),2.)*(1.-max(dot(n,-rd),0.));
  // ambient from ground bounce / env
  col += alb*vec3(0.03,0.035,0.05)*ao;
  col *= mix(0.4,1.,ao);
  return col;
}

// droplets (analytic, stretched along velocity)
// returns t and fills normal, alpha
float dropHit(vec3 ro, vec3 rd, out vec3 nrm, out float alpha, out float rad){
  float best = 1e9; alpha = 0.;
  for(int i=0;i<420;i++){
    if (i >= uNDrops) break;
    vec4 A = texelFetch(uDrops, ivec2(i,0), 0);
    vec4 B = texelFetch(uDrops, ivec2(i,1), 0);
    if (B.w <= 0.) continue;
    vec3 c = A.xyz; float r = A.w;
    // stretch along velocity
    vec3 v = B.xyz; float sp = length(v);
    vec3 ax = sp > 1e-4 ? v/sp : vec3(0,1,0);
    float st = 1. + min(sp*0.25, 1.2);
    vec3 oc = ro - c;
    // transform into sphere space: compress along ax by st
    vec3 o2 = oc - ax*dot(oc,ax)*(1.-1./st);
    vec3 d2 = rd - ax*dot(rd,ax)*(1.-1./st);
    float a = dot(d2,d2), b = dot(o2,d2), cc = dot(o2,o2) - r*r;
    float h = b*b - a*cc;
    if (h < 0.) continue;
    float t = (-b - sqrt(h))/a;
    if (t > 0.01 && t < best){
      best = t; alpha = B.w; rad = r;
      vec3 ps = o2 + d2*t;              // point in sphere space
      vec3 ns = ps/r;
      // back to world normal: inverse-transpose of the stretch
      nrm = normalize(ns - ax*dot(ns,ax)*(1.-1./st));
    }
  }
  return best < 1e8 ? best : -1.;
}

vec4 exterior(vec3 ro, vec3 rd){
  vec3 col; float depth;
  // droplets first
  vec3 dn; float dal, drad;
  float td = dropHit(ro, rd, dn, dal, drad);
  float tmax = td > 0. ? td : 40.;
  float tg = rd.y < 0. ? -ro.y/rd.y : 1e9;
  float ts = marchE(ro, rd, min(tmax, min(tg, 40.)));
  if (ts > 0.){
    vec3 p = ro + rd*ts;
    float m = gMat, vv = gV;
    col = shadeE(p, rd, m, vv);
    depth = ts;
  } else if (tg < tmax && tg < 40.){
    vec3 p = ro + rd*tg;
    float wet, rough;
    vec3 n = groundNormal(p, wet, rough);
    vec3 alb = asphaltAlbedo(p.xz);
    // contact shadow / ao from shoe
    float occ = clamp(mapE(p+vec3(0,0.06,0))/0.06, 0., 1.);
    occ = mix(0.25, 1., occ);
    vec3 dcol = vec3(0.);
    float sh1 = shadowE(p+vec3(0,0.005,0), L1), sh2 = shadowE(p+vec3(0,0.005,0), L2);
    dcol += alb*(C1*max(dot(n,L1),0.)*sh1 + C2*max(dot(n,L2),0.)*sh2 + C3*0.6*occ + C4);
    // reflection
    vec3 r = reflect(rd, n);
    float fr = 0.02 + 0.98*pow(1.-max(dot(n,-rd),0.),5.);
    vec3 rcol;
    float tr = marchE(p+n*0.01, r, 8.);
    if (tr > 0.){ vec3 rp = p+n*0.01+r*tr; rcol = shadeE(rp, r, gMat, gV); }
    else rcol = envE(normalize(r + vec3(0., rough*0.0, 0.)));
    // glossy streaking of lights toward camera
    rcol += C1*0.15*pow(max(dot(r,L1),0.), mix(800., 20., rough));
    rcol += C2*0.15*pow(max(dot(r,L2),0.), mix(800., 20., rough));
    col = dcol*(1.-wet*0.6) + rcol*fr*wet*mix(0.55, 1.0, 1.-rough)*occ;
    col = mix(col, envE(rd*vec3(1.,-1.,1.))*0.5 + envE(vec3(rd.x,0.01,rd.z))*0.2, smoothstep(7., 28., tg));
    depth = tg;
  } else if (td < 0.){
    col = envE(rd); depth = 60.;
  }
  if (td > 0. && (ts < 0. || td < ts) && (td < tg || tg > 1e8)){
    // water droplet: fresnel reflection + refraction, bright caustic focus
    vec3 n = dn;
    float cs = max(dot(n,-rd),0.);
    float fr = 0.02 + 0.98*pow(1.-cs,5.);
    vec3 rr = reflect(rd,n);
    vec3 tdir = refract(rd, n, 1./1.33);
    // exit through the back: approximate second refraction by mirrored normal
    vec3 n2 = normalize(-n + 2.*tdir*dot(n,tdir)*0.5);
    vec3 tout = refract(tdir, n2, 1.33);
    if (dot(tout,tout) < 0.1) tout = reflect(tdir, n2);
    vec3 refr = envE(tout)*0.9;
    // what's behind is the scene: approx tint by the inverted env + ground
    if (tout.y < 0.) refr = vec3(0.02,0.02,0.025) + envE(reflect(tout, vec3(0,1,0)))*0.6;
    vec3 refl = envE(rr);
    vec3 dc = refl*fr + refr*(1.-fr);
    // caustic: light focusing at the far side
    dc += C1*0.55*pow(max(dot(-n, L1)*0.5+0.5,0.), 14.);
    dc += C2*0.55*pow(max(dot(-n, L2)*0.5+0.5,0.), 14.);
    dc += C1*1.8*pow(max(dot(rr,L1),0.),300.) + C2*1.8*pow(max(dot(rr,L2),0.),300.);
    col = mix(ts > 0. || tg < 1e8 ? col : envE(rd), dc, dal);
    depth = td;
  }
  return vec4(col, depth);
}

// =====================================================================
//                              INTERIOR
// =====================================================================
// Open-cell foam: the void is a union of bubbles on three scales (great halls, cells, a nave
// along the route). The foam itself is a waxy translucent solid: thin domes glow from within
// (inverted-AO thickness), thick struts stay dark. The impact wave travels through it.
vec3 gWaveDir = vec3(0.,-1.,0.);
float ballsVoid(vec3 p, float cell, float rmin, float rmax, float seed, float k){
  vec3 g = p/cell;
  vec3 ip = floor(g), f = g-ip;
  vec3 o0 = step(0.5, f) - 1.0;
  float d = -1e9;
  for(int k3=0;k3<8;k3++){
    vec3 o = o0 + vec3(float(k3&1), float((k3>>1)&1), float((k3>>2)&1));
    vec3 h = hash33(ip+o+seed);
    vec3 c = o + 0.5 + (h-0.5)*0.45;
    float r = mix(rmin, rmax, h.y);
    d = smax(d, r - length(f-c), k);
  }
  return d*cell;
}
vec3 warpI(vec3 p){
  float x = dot(p, gWaveDir) - uWaveS;
  float env = exp(-x*x*0.10);
  vec3 q = p;
  q.y += uWaveA*0.8*env*clamp(x,-1.6,1.6)*0.5;          // cells squash toward the front
  q.xz *= 1.0 - uWaveA*0.05*env;                        // and spread sideways
  float x2 = p.y - uRebound;
  float e2 = exp(-x2*x2*0.15);
  q.y -= 0.4*e2*clamp(x2,-1.5,1.5)*step(-90.,uRebound);
  return q;
}
float mapI(vec3 p){
  vec3 qw = warpI(p);
  const float SC = 1.9;
  vec3 q = qw/SC;
  float halls = ballsVoid(q*vec3(1.,1.25,1.), 9.0, 0.18, 0.40, 11.0, 0.12);
  float cells = ballsVoid(q, 1.7, 0.56, 0.66, 3.0, 0.10);
  float nave = 1.15 + 0.3*sin(qw.x*0.31) - length(vec2((qw.y - 1.0)*0.7, qw.z + 1.2*sin(qw.x*0.21)));
  float vd = smax(max(halls, cells), nave*0.8/SC, 0.12);
  // fine bubbles pitting the surfaces (only near the walls)
  if (vd < 0.30){
    float fine = ballsVoid(q, 0.38, 0.40, 0.56, 7.0, 0.04);
    vd = max(vd, fine - 0.06);
  }
  return vd*SC;
}
vec3 normI(vec3 p){ vec2 e = vec2(0.004,0.);
  return normalize(vec3(mapI(p+e.xyy)-mapI(p-e.xyy), mapI(p+e.yxy)-mapI(p-e.yxy), mapI(p+e.yyx)-mapI(p-e.yyx))); }

vec3 waveCol(float x){
  float front = exp(-x*x*2.0);
  float behind = x < 0. ? exp(x*0.22) : 0.;
  float rip = behind*pow(0.5+0.5*cos(x*2.4),4.);
  return vec3(1.0,0.82,0.55)*front*2.4 + vec3(1.0,0.45,0.22)*rip*1.0;
}
vec3 fogColI(vec3 rd){
  return mix(vec3(0.004,0.010,0.024), vec3(0.012,0.030,0.062), smoothstep(-0.6,0.9,rd.y));
}
vec3 energyAt(vec3 p){
  float wx = dot(p, gWaveDir) - uWaveS;
  vec3 e = waveCol(wx)*uWaveA;
  float wx2 = p.y - uRebound;
  float on = step(-90.,uRebound);
  e += (vec3(1.0,0.80,0.55)*exp(-wx2*wx2*2.2)*0.85 + vec3(1.0,0.5,0.28)*(wx2<0.? exp(wx2*0.35)*pow(0.5+0.5*cos(wx2*2.0),3.):0.)*0.35)*on;
  return e;
}

vec4 interior(vec3 ro, vec3 rd){
  float t = 0.03, hit = -1.;
  for(int i=0;i<110;i++){
    float d = mapI(ro+rd*t);
    if (d < 0.0012*t + 0.001){ hit = t; break; }
    t += d*0.85;
    if (t > 42.) break;
  }
  vec3 col;
  float depth = hit > 0. ? hit : 42.;
  vec3 fog = fogColI(rd);
  if (hit > 0.){
    vec3 p = ro + rd*hit;
    vec3 n = normI(p);
    float cs = max(dot(n,-rd),0.);
    float fr = 0.03 + 0.97*pow(1.-cs,5.);
    // thickness / translucency probe
    float tr = 0.;
    for(int k=0;k<4;k++){
      float h = 0.10*pow(2.0, float(k));
      tr += smoothstep(-h*0.75, 0.0, mapI(p - n*h));
    }
    tr *= 0.25;
    // occlusion
    float ao = 0.;
    for(int k=1;k<=3;k++){ float h = 0.12*float(k); ao += clamp(mapI(p + n*h)/h, 0., 1.); }
    ao /= 3.;
    vec3 E = energyAt(p);
    // light inside the foam: cool resting glow + the travelling energy, seen through thin domes
    float cellv = noise3(p*0.5);
    vec3 rest = mix(vec3(0.05,0.20,0.42), vec3(0.16,0.40,0.62), cellv)*0.20;
    vec3 inner = rest + E*0.9;
    vec3 glow = inner*(0.04 + 2.4*tr*tr);
    // surface: waxy pearl, lit by the wave from above and by a cool ambient
    vec3 alb = vec3(0.60,0.66,0.74);
    vec3 Lw = -gWaveDir;
    float dif = max(dot(n, Lw)*0.6+0.4, 0.);
    float xw = dot(p,gWaveDir)-uWaveS;
    vec3 lightW = vec3(1.0,0.72,0.45)*uWaveA*exp(-max(xw,0.)*0.20)*exp(min(xw,0.)*0.30)*0.22
                + vec3(1.0,0.80,0.58)*exp(-pow(p.y-uRebound,2.)*0.3)*step(-90.,uRebound)*0.15;
    vec3 surf = alb*(lightW*dif + vec3(0.010,0.025,0.050)*(0.5+0.5*n.y))*ao;
    // thin-film sheen on the bubble skins
    float film = 1.4*cs + 1.2*noise3(p*0.6);
    vec3 irid = 0.55 + 0.45*cos(6.2831*(film + vec3(0.0,0.33,0.67)));
    vec3 sheen = fr*irid*(vec3(0.06,0.13,0.26) + E*0.35);
    col = glow + surf + sheen;
    float fa = 1. - exp(-hit*0.13);
    vec3 fc = fog + vec3(1.0,0.55,0.30)*0.06*uWaveA*exp(-abs(dot(ro+rd*hit*0.5,gWaveDir)-uWaveS)*0.4);
    col = mix(col, fc, fa);
  } else col = fog;
  // volumetric sheet of the wave in the haze (analytic gaussian slab integral)
  {
    float dd = dot(rd, gWaveDir);
    float x0 = dot(ro, gWaveDir) - uWaveS;
    float s = 0.5, sq = sqrt(s);
    float a0 = x0*sq, a1 = (x0+dd*depth)*sq;
    float I = abs(dd) > 1e-3 ? (tanh(1.202*a1) - tanh(1.202*a0))/dd*0.886/sq : depth*exp(-x0*x0*s);
    col += vec3(1.0,0.66,0.38)*abs(I)*0.010*uWaveA;
    if (uRebound > -90.){
      float x1 = ro.y - uRebound; float d2 = rd.y;
      float b0 = x1*sq, b1 = (x1 + d2*depth)*sq;
      float I2 = abs(d2) > 1e-3 ? (tanh(1.202*b1) - tanh(1.202*b0))/d2*0.886/sq : depth*exp(-x1*x1*s);
      col += vec3(1.0,0.80,0.55)*abs(I2)*0.006;
    }
  }
  // motes: suspended specks for scale & parallax
  for(int k=0;k<16;k++){
    float z = 0.6 + float(k)*float(k)*0.10;
    vec3 c0 = ro + rd*z;
    vec3 g = floor(c0*1.3);
    vec3 h = hash33(g + 17.);
    vec3 mp = (g + h)/1.3 + vec3(0.,sin(uT*0.7+h.x*6.)*0.05,0.);
    vec3 w = mp - ro; float tz = dot(w, rd);
    if (tz < 0.3 || tz > depth) continue;
    float dist = length(w - rd*tz);
    float sz = 0.003 + 0.006*h.y;
    float coc = abs(1. - uFocusI/tz)*0.010 + sz;
    float m = smoothstep(coc, coc*0.3, dist) * step(0.70, h.z) * min((sz*sz)/(coc*coc)*1.5, 1.);
    float wl = exp(-abs(dot(mp,gWaveDir)-uWaveS)*0.6)*uWaveA;
    col += m*mix(vec3(0.45,0.75,1.0), vec3(1.0,0.75,0.45), wl)*(0.7+2.5*wl)*exp(-tz*0.06);
  }
  return vec4(col, depth);
}
// =====================================================================
mat3 camMat(vec3 ro, vec3 ta, float roll){
  vec3 f = normalize(ta-ro);
  vec3 up = vec3(sin(roll), cos(roll), 0.);
  vec3 r = normalize(cross(f, up));
  vec3 u = cross(r, f);
  return mat3(r,u,f);
}
void main(){
  vec2 fc = gl_FragCoord.xy + uJit;
  vec2 uv = (2.*fc - uRes)/uRes.y;     // y in [-1,1]
  vec3 col = vec3(0.); float coc = 0.;
  float ang = atan(uv.y, uv.x);
  float irisD = length(uv) - uIris*(1. + 0.10*sin(ang*5.+1.3) + 0.06*sin(ang*9.-0.4) + 0.05*sin(ang*3.+uT*4.));
  float useI = uMode > 0.75 ? 1. : (uMode < 0.25 ? 0. : smoothstep(0.10, -0.10, irisD));
  vec4 E = vec4(0.), I = vec4(0.);
  if (useI < 1.){
    float fl = 1./tan(radians(uFov)*0.5);
    mat3 cm = camMat(uCamPos, uCamTgt, 0.);
    vec3 rd = normalize(cm*vec3(uv, fl));
    E = exterior(uCamPos, rd);
  }
  if (useI > 0.){
    float fl = 1./tan(radians(uIFov)*0.5);
    mat3 cm = camMat(uICamPos, uICamTgt, uIRoll);
    vec2 uv2 = uv;
    // lens bulge while inside the pore (dive feel)
    if (uMode < 0.75) uv2 *= 1.0 + 0.6*smoothstep(0., uIris, length(uv))*(1.-useI*0.5);
    vec3 rd = normalize(cm*vec3(uv2, fl));
    I = interior(uICamPos, rd);
  }
  float cocE = uApE*(1. - uFocusE/max(E.w,1e-3));
  float cocI = uApI*(1. - uFocusI/max(I.w,1e-3));
  col = mix(E.rgb, I.rgb, useI);
  coc = mix(cocE, cocI, useI);
  // glowing rim of the pore
  if (uMode > 0.25 && uMode < 0.75){
    float rimg = exp(-abs(irisD)*9.)*smoothstep(0.0,0.08,uIris)*smoothstep(1.6,0.8,uIris);
    col += vec3(1.0,0.74,0.50)*rimg*0.35;
  }
  col += uFlash*vec3(1.0,0.85,0.7);
  fragColor = vec4(col, clamp(coc, -30., 30.))*uInvSpp;
}
