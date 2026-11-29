// THE STORM — 3 s, 72 frames @24, on twos (36 drawings).
//  beat 1  d0–13  : the fall. smear entry, lightning (ink bolt) at d3, paper cracks d4–11
//  beat 2  d14–25 : silence. everything freezes; boil + a tiny drift only
//  beat 3  d26–35 : the reveal. eyes open, look up at the storm, a grin begins
'use strict';
(() => {
  const cv = document.getElementById('c');
  const out = cv.getContext('2d');
  const W = cv.width, H = cv.height;
  const buf = document.createElement('canvas'); buf.width = W; buf.height = H;
  const ctx = buf.getContext('2d');
  const kcv = document.createElement('canvas'); kcv.width = W; kcv.height = H;
  const kctx = kcv.getContext('2d');
  const gcv = document.createElement('canvas'); gcv.width = W; gcv.height = H;
  const gctx = gcv.getContext('2d');

  const FREEZE = 13, REVEAL = 26;
  const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const ease = (t) => t * t * (3 - 2 * t);
  const { rnd, srnd } = E;

  function kidPose(d) {
    const f = Math.min(d, FREEZE);             // the world stops at FREEZE
    const j = (k, a) => srnd(f, k) * a;        // per-drawing tumble jitter while falling
    // smear entry: the kid drops in from above the frame
    const entry = [[-480, 2.6], [380, 1.9], [980, 1.3], [1284, 0.9], [1236, 1.07]];
    let y, st;
    if (f < entry.length) [y, st] = entry[f];
    else { y = 1244 + j(1, 10); st = 1.05 + j(2, 0.03); }
    const p = {
      x: 380 + j(3, 12) + (f < 3 ? (2 - f) * 30 : 0), y, stretch: st,
      rot: 2.55 + j(4, 0.05) + (f < 3 ? (3 - f) * 0.08 : 0),
      sc: 0.76, t: f / 12, flutter: 1,
      armL: [3.21 + j(5, 0.25), 2.51 + j(6, 0.35)],
      armR: [0.85 + j(7, 0.25), 1.73 + j(8, 0.35)],
      legL: [2.69 + j(9, 0.18), 1.81 + j(10, 0.3)],
      legR: [1.2 + j(11, 0.18), 2.25 + j(12, 0.3)],
      hem: 26, fingers: 1, headTilt: 0.04 + j(13, 0.04),
      eyeOpen: 0, squeeze: 1, look: [0, 0], pupil: 1, brow: -1,
      mouth: { g: -0.55, o: 0.2, ws: 1 }, warm: 0, hairSweep: 1.15,
    };
    if (d > FREEZE) {
      // silence: a tiny drift, nothing else
      const k = d - FREEZE;
      p.y += k * 0.9; p.rot += k * 0.0018; p.x += k * 0.4;
    }
    if (d >= REVEAL - 2 && d < REVEAL) { p.brow = -0.4; p.squeeze = 0.6; }        // the clench lets go
    if (d >= REVEAL) {
      const r = d - REVEAL;                                               // 0..9
      p.eyeOpen = r === 0 ? 0.38 : 1;
      p.brow = r < 4 ? 1 : lerp(1, 0.45, ease(clamp((r - 4) / 4)));
      p.pupil = r < 2 ? 0.95 : 1.35;
      p.headTilt = 0.04 - 0.42 * ease(clamp((r - 2) / 4));
      const gk = ease(clamp((r - 4) / 5));
      p.mouth = r < 4 ? { g: 0, o: 0.45, ws: 0.5 } : { g: lerp(0.3, 1, gk), o: lerp(0.3, 0.44, gk), ws: lerp(0.72, 1.02, gk) };
      p.warm = lerp(0.3, 0.75, ease(clamp(r / 8)));
    }
    // screen directions expressed in head-local space: highlights (light from upper-left)
    // and the gaze toward the storm's face
    const th = p.rot + p.headTilt;
    const toLocal = (vx, vy) => { const l = Math.hypot(vx, vy); vx /= l; vy /= l; return [vx * Math.cos(th) + vy * Math.sin(th), -vx * Math.sin(th) + vy * Math.cos(th)]; };
    p.hl = toLocal(-0.6, -0.8);
    if (d >= REVEAL) {
      const r = d - REVEAL;
      const storm = toLocal(0.12, -1);
      p.look = r < 3 ? [0.4 * storm[0], 0.4 * storm[1]] : storm;
    }
    return p;
  }

  window.renderFrame = (fr) => {
    const d = Math.floor(fr / 2);
    E.S.draw = d;
    const moving = d <= FREEZE;
    // lightning envelope
    const flashNeg = d === 3;
    const after = d - 4;                                         // drawings since the crack
    const crackA = after < 0 ? 0 : clamp(1 - Math.max(0, after - 1) / 7);
    const spread = after < 0 ? 0 : clamp(0.55 + after * 0.45);
    const lit = d === 3 ? 1 : after >= 0 ? Math.max(0, 0.55 - after * 0.14) : 0;
    const shake = (d >= 3 && d <= 7) ? (8 - d) * 3.5 : 0;
    // camera
    const push = d >= REVEAL ? 1 + 0.12 * ease(clamp((d - REVEAL + 1) / 9)) : 1;
    const cam = [push, 0, 0, push, 760 * (1 - push) + srnd(d, 91) * shake, 1150 * (1 - push) + srnd(d, 92) * shake];

    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over'; ctx.filter = 'none';
    FX.sky(ctx, lit * 0.35);
    ctx.setTransform(...cam);
    E.S.M = [1, 0, 0, 1, 0, 0];
    E.S.dry = 1; E.S.wMul = 1.35;
    E.S.light = [-0.45, -0.89];

    const frozen = moving ? 0 : FREEZE;
    Storm.sea(lit * 0.3);
    FX.rain(ctx, d, frozen, false);
    Storm.draw({ dy: -110 + (moving ? 30 * (1 - d / FREEZE) : 0), glow: d >= 3 && d <= 6 ? 1.4 : 1, t: Math.min(d, FREEZE) / 12, flash: lit * 0.55 });

    const p = kidPose(d);
    if (moving) FX.speedLines(ctx, d, p.x, p.y, d < 3 ? 1.5 : 1);
    E.S.dry = 0.85; E.S.wMul = 1.25;
    if (d <= 3) {
      // smear: the kid drawn on a cel, trailed by flat-tone multiples up the fall line
      kctx.setTransform(1, 0, 0, 1, 0, 0); kctx.clearRect(0, 0, W, H);
      kctx.setTransform(...cam);
      E.S.ctx = kctx; Kid.draw(p); E.S.ctx = ctx;
      gctx.setTransform(1, 0, 0, 1, 0, 0); gctx.clearRect(0, 0, W, H);
      gctx.globalCompositeOperation = 'source-over'; gctx.drawImage(kcv, 0, 0);
      gctx.globalCompositeOperation = 'source-in'; gctx.fillStyle = '#8b88a8'; gctx.fillRect(0, 0, W, H);
      gctx.globalCompositeOperation = 'source-over';
      ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0);
      const gs = [[-150, 0.55], [-300, 0.32], [-450, 0.16]].slice(0, d === 3 ? 1 : 3);
      for (const [oy, a] of gs) { ctx.globalAlpha = a; ctx.drawImage(gcv, srnd(d, oy) * 10, oy * p.stretch * 0.6); }
      ctx.globalAlpha = 1; ctx.drawImage(kcv, 0, 0);
      ctx.restore();
    } else Kid.draw(p);
    E.S.dry = 1; E.S.wMul = 1.35;
    FX.rain(ctx, d, frozen, true);
    if (p.eyeOpen > 0) {
      const pts = Kid.EYES.map((e) => [...Kid.headPoint(p, e.x, e.y).slice(0, 2), e.rx * 0.64 * 1.25 * (0.6 + 0.4 * e.k)]);
      FX.eyeGlow(ctx, pts, p.eyeOpen, d === REVEAL + 1 ? 1 : d === REVEAL + 2 ? 0.5 : 0);
    }

    // ---- composite onto the sheet ----
    out.setTransform(1, 0, 0, 1, 0, 0);
    out.globalAlpha = 1; out.globalCompositeOperation = 'source-over';
    if (flashNeg) {
      out.filter = 'grayscale(1) invert(1) contrast(1.35) brightness(1.08)';
      out.drawImage(buf, 0, 0);
      out.filter = 'none';
      E.S.ctx = out; E.S.M = [1, 0, 0, 1, 0, 0]; E.S.dry = 1;
      FX.bolt(out, 1, false);
      E.S.ctx = ctx;
    } else {
      out.drawImage(buf, 0, 0);
      if (crackA > 0) {
        // the sheet splits along the bolt: the right half slips
        const sx = 14 * crackA, sy = 6 * crackA;
        out.save();
        out.beginPath(); E.pathOf(FX.RIGHT, out); out.clip();
        out.drawImage(buf, sx, sy);
        out.restore();
        E.S.ctx = out; E.S.M = [1, 0, 0, 1, 0, 0];
        FX.cracks(out, crackA, spread, crackA);
        E.S.ctx = ctx;
      }
    }
    FX.vignette(out, flashNeg ? 0.3 : 1);
    FX.paperPass(out, 1);
  };
  E.S.ctx = ctx;
})();
