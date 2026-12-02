#!/usr/bin/env python3
"""score.py -- the score for SOURCE II: ORIGIN, forty seconds, synthesised in numpy and nothing else.

It is written against the picture's own clock: the times below are the film's (src/*.py), and the rocks' strikes and
the lightning are read from the code that draws them, so every hit lands on its frame.  It is in D, and it builds:

  0.00  the void         a near-silent hum
  0.50  the key          one key-click; an inhale
  0.60  THE BANG         a sub-boom, a crack, a whoosh across the field; lines of code swishing past (0.9-1.8)
  1.3   the pillars      a dark drone in D minor, a low choir
  4.6   def ignite       a bright whoosh right to left
  5.4   the galaxy       the choir opens into D major, a shimmer climbs
  7.8   the dive         a riser; stars hiss past
 11.0   collapse         a rumble that tightens into a heartbeat as the protostar heats; the jets hiss
 13.55  IGNITION         a reversed swell, then a boom and the whole chord at once
 13.7   the sun          a low roar of plasma; the flare cracks at 15.6
 16.5   the solar wind   wind, high and airy
 18.6   accretion        a thud for every boulder that strikes
 22.35  THE GIANT IMPACT a boom, a crack, a long rumble
 24.0   rain             rain on stone, then water
 27.0   the blue marble  the choir, wide, in D major
 30.1   sunrise          a bright swell and a bell
 30.9   the night side   soft typing as the cities write themselves; thunder after every flash of lightning
 33.6   the launch       ignition rumble, a roar that rises and passes the lens at 35.95
 36.0   the return       everything accelerates; a riser into the reversed bang
 39.2   the point        silence, nearly
 39.27  the caret        one key-click: the resolve.  The hum continues into frame 0.

  python audio/score.py  ->  audio/score.wav (48 kHz, 24-bit), -14 LUFS, true peak <= -1 dBTP;  audio/sync.json
"""
import os, sys, json, wave
import numpy as np
from scipy import signal
from scipy.ndimage import minimum_filter1d, uniform_filter1d

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
SR, DUR = 48000, 40.0
N = int(SR * DUR); t = np.arange(N) / SR
RNG = np.random.default_rng(2026)
SYNC = []


def hz(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)
def sos(kind, f, order=2): return signal.butter(order, f, kind, fs=SR, output="sos")
def lp(x, f, o=2): return signal.sosfilt(sos("lowpass", min(f, SR * 0.45), o), x)
def hp(x, f, o=2): return signal.sosfilt(sos("highpass", f, o), x)
def bp(x, lo, hi, o=2): return signal.sosfilt(sos("bandpass", [lo, min(hi, SR * 0.45)], o), x)
def env(a0, a1, b0, b1): return np.clip((t - a0) / max(a1 - a0, 1e-4), 0, 1) * (1 - np.clip((t - b0) / max(b1 - b0, 1e-4), 0, 1))
def pan(m, p): return np.stack([m * np.cos((p + 1) * np.pi / 4), m * np.sin((p + 1) * np.pi / 4)]) * np.sqrt(2)
def noise(): return RNG.standard_normal(N)
def mark(time, what): SYNC.append(dict(t=round(float(time), 3), frame=int(round(time * 30)), event=what))


def tvbp(x, fc, q=2.0, block=512):
    """a band-pass whose centre follows fc over time"""
    y = np.zeros_like(x); zi = None
    for i in range(0, len(x), block):
        f = float(np.clip(fc[min(i + block // 2, len(fc) - 1)], 30, SR * 0.4)); bw = f / q
        s = sos("bandpass", [max(f - bw / 2, 20), min(f + bw / 2, SR * 0.45)])
        if zi is None: zi = np.zeros((s.shape[0], 2))
        y[i:i + block], zi = signal.sosfilt(s, x[i:i + block], zi=zi)
    return y


def add(mix, x, t0, p=0.0, g=1.0):
    """place a mono (or stereo) sound at t0"""
    s = pan(x, p) if x.ndim == 1 else x
    i = int(t0 * SR); n = min(s.shape[1], N - i)
    if n > 0: mix[:, i:i + n] += g * s[:, :n]


def click(g=1.0):
    k = int(0.03 * SR); tt = np.arange(k) / SR; out = np.zeros(k)
    for dt, a in ((0.0, 1.0), (0.011, 0.55)):
        j = int(dt * SR); m = k - j
        out[j:] += a * (bp(RNG.standard_normal(m), 1800, 9000) * np.exp(-tt[:m] / 0.0025) + np.sin(2 * np.pi * 320 * tt[:m]) * np.exp(-tt[:m] / 0.006) * 0.4)
    return out * g


def boom(dur, f0, f1, tau, g=1.0):
    k = int(dur * SR); tt = np.arange(k) / SR
    f = f1 + (f0 - f1) * np.exp(-tt / 0.18)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / tau)
    thump = np.tanh(3 * np.sin(2 * np.pi * np.cumsum(55 + 90 * np.exp(-tt / 0.05)) / SR) * np.exp(-tt / 0.25)) * 0.5
    crack = hp(RNG.standard_normal(k), 900) * np.exp(-tt / 0.03) * 0.6
    return (sub * 0.9 + lp(thump, 400) * 0.6 + crack) * g


def chord_pad(notes, t0, t1, a, r, g, cutoff=1600, det=0.004):
    x = np.zeros(N)
    for m in notes:
        for d in (-det, det):
            ph = 2 * np.pi * hz(m) * (1 + d) * t + RNG.random() * 6.3
            x += sum(np.sin(h * ph) / h for h in range(1, 7))
    return lp(x, cutoff) * env(t0, t0 + a, t1, t1 + r) * g


def choir(notes, t0, t1, a, r, g, pans=None):
    out = np.zeros((2, N))
    for i, m in enumerate(notes):
        for det in (-0.003, 0.0035):
            f = hz(m) * (1 + det) * (1 + 0.004 * np.sin(2 * np.pi * (4.8 + 300 * det) * t)); ph = 2 * np.pi * np.cumsum(f) / SR
            saw = sum(np.sin(h * ph) / h for h in range(1, 30) if hz(m) * h < 11000)
            v = sum(bp(saw, f0 * 0.85, f0 * 1.15) * a_ for f0, a_ in ((730, 1.0), (1090, 0.5), (2440, 0.25)))
            out += pan(v * env(t0, t0 + a, t1, t1 + r), (pans[i] if pans else 0.0)) * g
    return out


def reverb(st, decay=2.4, mix=0.3):
    n = int(SR * decay * 1.5); tt = np.arange(n) / SR; out = []
    for c in range(2):
        ir = RNG.standard_normal(n) * np.exp(-6.9 * tt / decay); ir = lp(ir, 5000) * 0.5 + lp(ir, 1400) * 0.5
        ir[: int(0.02 * SR)] = 0; ir /= np.sqrt((ir ** 2).sum()); out.append(signal.fftconvolve(st[c], ir)[:N])
    return st * (1 - mix) + np.array(out) * mix * 1.6


def build():
    from src import planet, sky, rocket
    mix = np.zeros((2, N))
    # ---- the hum: under everything, the same at the end as at the start (the loop)
    hum = (np.sin(2 * np.pi * 55 * t) * 0.5 + np.sin(2 * np.pi * 110.3 * t) * 0.2) * 0.010 * (0.6 + 0.4 * np.sin(2 * np.pi * 0.7 * t))
    hum *= 1 - 0.8 * env(0.6, 0.65, 38.6, 39.2)
    mix += pan(hum, 0)
    # ---- the key, the inhale, the bang
    add(mix, click(0.22), 0.50, 0.1); mark(0.5, "key-click: the caret")
    k = int(0.12 * SR); inh = bp(RNG.standard_normal(k), 400, 6000) * np.linspace(0, 1, k) ** 3 * 0.05; add(mix, inh, 0.48)
    add(mix, boom(4.0, 95, 27, 0.9), 0.60); mark(0.6, "THE BANG: sub-boom, crack")
    tb = np.clip(t - 0.6, 0, None); on = t >= 0.6
    fc = 200 + 5200 * np.exp(-tb / 0.35); wenv = (1 - np.exp(-tb / 0.03)) * np.exp(-tb / 0.6) * on; sw = np.clip(tb / 0.5, 0, 1)
    mix += np.stack([tvbp(noise(), fc, 1.4) * (1.2 - 0.6 * sw), tvbp(noise(), fc, 1.4) * (0.6 + 0.6 * sw)]) * wenv * 0.55
    for i, (tw, p) in enumerate(((0.95, -0.7), (1.1, 0.6), (1.26, -0.4), (1.42, 0.8), (1.6, -0.8))):
        n = int(0.22 * SR); tt = np.arange(n) / SR
        x = np.zeros(N); x[int(tw * SR):int(tw * SR) + n] = RNG.standard_normal(n) * np.sin(np.pi * tt / 0.22) ** 2
        add(mix, tvbp(x, 900 + 5000 * np.clip((t - tw) / 0.22, 0, 1) ** 1.5, 2.5)[int(tw * SR):int(tw * SR) + n], tw, p, 0.10)
    mark(0.95, "lines of code whip past (swishes, 0.95-1.6)")
    # ---- the pillars: a dark drone and a low choir in D minor
    mix += pan(lp(chord_pad([38, 45, 50, 53], 1.0, 4.4, 1.2, 1.2, 0.05, 700), 900), 0)
    mix += choir([50, 53, 57], 1.6, 4.5, 1.5, 1.0, 0.035, [-0.5, 0.0, 0.5])
    mix += pan(lp(noise(), 90, 4) * 2.5 * env(0.8, 2.0, 3.8, 4.6) * 0.10, 0)
    # ---- def ignite: a whoosh right to left, and the galaxy forms: D major, a shimmer
    tw = np.clip((t - 4.6) / 0.95, 0, 1); we = np.sin(np.pi * tw) ** 2 * ((t > 4.6) & (t < 5.55))
    wh = tvbp(noise(), 1800 + 2600 * np.sin(np.pi * tw), 2.0) * we
    mix += np.stack([wh * (0.3 + 0.7 * tw), wh * (1.0 - 0.7 * tw)]) * 0.10; mark(4.6, "def ignite sweeps across")
    mix += choir([50, 57, 62, 66, 69], 4.9, 8.0, 1.5, 1.4, 0.05, [-0.6, 0.5, -0.2, 0.3, 0.6]); mark(5.4, "the galaxy: choir opens to D major")
    rise = 1 + np.clip((t - 5.2) / 2.5, 0, 1)
    shim = sum(np.sin(2 * np.pi * np.cumsum(hz(m) * rise) / SR + k) * (0.5 + 0.5 * np.sin(2 * np.pi * (5 + k) * t)) for k, m in enumerate((86, 90, 93)))
    mix += np.stack([shim, np.roll(shim, 240)]) * 0.012 * env(5.2, 6.8, 8.0, 9.0)
    # ---- the dive: a riser, stars hissing past
    fr_ = 300 + 3500 * np.clip((t - 7.8) / 3.0, 0, 1) ** 2
    mix += pan(tvbp(noise(), fr_, 3.0) * env(7.8, 10.4, 10.6, 11.2) * 0.10, 0); mark(7.8, "the dive: riser")
    for k_ in range(14):
        tp = 8.2 + 2.6 * RNG.random(); n = int(0.18 * SR); tt = np.arange(n) / SR
        add(mix, hp(RNG.standard_normal(n), 3000) * np.sin(np.pi * tt / 0.18) ** 3, tp, RNG.uniform(-0.9, 0.9), 0.04)
    # ---- the knot, the collapse, the heartbeat, the jets
    mix += pan(chord_pad([38, 45, 50], 9.6, 13.3, 1.5, 0.3, 0.05, 500), 0)
    beat = np.zeros(N); bt = 11.4
    while bt < 13.5:
        add_b = boom(0.4, 70, 40, 0.10, 0.25 + 0.4 * (bt - 11.4) / 2.1); i = int(bt * SR); beat[i:i + len(add_b)] += add_b[:max(0, N - i)]
        bt += 0.55 - 0.25 * (bt - 11.4) / 2.1
    mix += pan(lp(beat, 300), 0); mark(11.4, "protostar heartbeat (11.4-13.5)")
    mix += np.stack([hp(noise(), 4000), hp(noise(), 4000)]) * env(11.7, 12.2, 13.5, 13.6) * 0.012; mark(11.7, "the jets hiss")
    # ---- IGNITION
    rs = np.clip((t - 12.75) / 0.8, 0, 1) ** 3 * (t < 13.55)
    mix += np.stack([hp(noise(), 1500), hp(noise(), 1500)]) * rs * 0.12
    add(mix, boom(5.0, 110, 30, 1.2, 1.1), 13.55); mark(13.55, "IGNITION: boom and the full chord")
    mix += pan(chord_pad([38, 50, 57, 62, 66, 69, 74], 13.55, 16.4, 0.02, 1.0, 0.06, 2400), 0)
    mix += choir([62, 66, 69, 74], 13.6, 16.2, 0.4, 1.2, 0.04, [-0.5, -0.2, 0.2, 0.5])
    mix += pan(lp(noise(), 160, 3) * 1.6 * env(13.6, 14.2, 16.3, 17.0) * 0.10, 0)
    add(mix, boom(1.2, 200, 60, 0.25, 0.35), 15.6)
    mix += np.stack([bp(noise(), 2000, 8000), bp(noise(), 2000, 8000)]) * env(15.6, 15.62, 15.7, 16.4) * 0.05; mark(15.6, "the flare cracks")
    # ---- the solar wind
    wfc = 900 + 600 * np.sin(2 * np.pi * 0.4 * t)
    mix += np.stack([tvbp(noise(), wfc * 1.0, 1.2), tvbp(noise(), wfc * 1.1, 1.2)]) * env(16.4, 17.0, 18.8, 19.5) * 0.09; mark(16.5, "solar wind")
    # ---- accretion: a thud for each boulder, the giant impact
    P = planet.parts()
    for tm in sorted(set(np.round(P["tm"], 3))):
        if 18.7 < tm < 21.4: add(mix, boom(0.6, 120, 45, 0.12, 0.30), tm, RNG.uniform(-0.5, 0.5))
    mark(18.7, "boulders strike (one thud each, 18.7-21.3)")
    mix += pan(chord_pad([38, 45, 48, 50], 18.5, 22.3, 1.2, 0.2, 0.04, 600), 0)
    add(mix, boom(6.0, 90, 24, 1.6, 1.2), 22.35); mark(22.35, "THE GIANT IMPACT")
    mix += pan(lp(noise(), 120, 4) * 3 * env(22.35, 22.5, 23.5, 25.0) * 0.12, 0)
    # ---- rain, the flood, the blue marble
    drops = np.zeros(N); idx = (RNG.random(int(9000)) * (25.9 - 24.0) * SR + 24.0 * SR).astype(int)
    drops[idx] = RNG.uniform(0.3, 1.0, len(idx)); rain = bp(signal.lfilter([1], [1, -0.6], drops), 1500, 9000)
    mix += np.stack([rain, np.roll(rain, 1300)]) * env(24.0, 24.5, 25.8, 26.6) * 0.5; mark(24.0, "rain")
    mix += pan(lp(noise(), 400, 2) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.3 * t)) * env(25.0, 25.8, 26.8, 28.0) * 0.08, 0); mark(25.0, "the flood")
    mix += choir([50, 57, 62, 66, 69, 74], 26.6, 29.6, 1.6, 0.8, 0.055, [-0.7, 0.5, -0.3, 0.2, 0.6, -0.5]); mark(27.0, "the blue marble: wide choir")
    mix += pan(chord_pad([38, 50, 57, 62, 66], 26.6, 29.9, 1.6, 0.6, 0.045, 1800), 0)
    # ---- sunrise
    sw2 = np.clip((t - 29.3) / 0.8, 0, 1) ** 2 * (t < 30.3)
    mix += np.stack([bp(noise(), 3000, 9000), bp(noise(), 3000, 9000)]) * sw2 * 0.05
    bell = sum(np.sin(2 * np.pi * hz(81) * r * np.clip(t - 30.1, 0, None)) * np.exp(-np.clip(t - 30.1, 0, None) / (1.6 / r)) for r in (1.0, 2.76, 5.4)) * (t >= 30.1)
    mix += pan(bell * 0.045, 0.2); mark(30.1, "sunrise over the limb: the bell")
    mix += choir([62, 66, 69, 73, 76], 30.1, 34.0, 0.5, 1.5, 0.045, [-0.4, 0.4, -0.1, 0.1, 0.5])
    # ---- the night side: typing, thunder
    for k_ in range(140):
        tk = 30.9 + 2.4 * RNG.random() ** 0.9; add(mix, click(0.05 + 0.04 * RNG.random()), tk, RNG.uniform(-0.8, 0.8))
    mark(30.9, "the cities type themselves (30.9-33.3)")
    for tf, _ in sky.FLASHES:
        add(mix, bp(RNG.standard_normal(int(0.08 * SR)), 1000, 8000) * np.exp(-np.arange(int(0.08 * SR)) / SR / 0.012) * 0.3, tf, 0.3)
        k = int(2.2 * SR); tt = np.arange(k) / SR
        add(mix, lp(RNG.standard_normal(k), 180, 3) * 4 * np.exp(-tt / 0.6) * (1 - np.exp(-tt / 0.08)), tf + 0.25, -0.2, 0.18)
        mark(tf, "lightning (thunder 0.25 s later)")
    # ---- the launch
    tl = rocket.T_LAUNCH; tpz = rocket.T_PASS
    add(mix, boom(1.5, 70, 35, 0.4, 0.6), tl); mark(tl, "the launch: ignition")
    roar = tvbp(noise(), 200 + 2400 * np.clip((t - tl) / (tpz - tl), 0, 1) ** 2, 0.8)
    rg = np.clip((t - tl) / (tpz - tl), 0, 1) ** 2 * (t < tpz) + np.exp(-np.clip(t - tpz, 0, None) / 0.25) * (t >= tpz)
    mix += np.stack([roar * (1 - 0.6 * np.clip(t - tpz, 0, 1)), roar * (0.4 + 0.6 * np.clip(t - tpz + 0.5, 0, 1))]) * rg * (t > tl) * 0.18
    mark(tpz, "the rocket passes the lens")
    # ---- the return and the resolve
    rr = np.clip((t - 36.0) / 2.2, 0, 1) ** 2.5 * (t < 38.2)
    mix += pan(tvbp(noise(), 200 + 4000 * np.clip((t - 36.0) / 2.2, 0, 1) ** 2, 2.0) * rr * 0.16, 0); mark(36.0, "the return: riser")
    mix += pan(chord_pad([38, 50, 57, 62, 66, 69], 35.5, 38.4, 1.5, 0.6, 0.05, 2000), 0)
    k = int(1.0 * SR); rb = boom(1.0, 95, 27, 0.5)[::-1] * np.linspace(0, 1, k) ** 2
    add(mix, rb, 39.2 - 1.0); mark(38.2, "the reversed bang: everything falls back into the caret")
    add(mix, click(0.22), 39.27, 0.1); mark(39.27, "key-click: the caret (the resolve; the loop)")
    return mix


def lufs(x):
    b, a = [1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585]
    y = signal.lfilter([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621], signal.lfilter(b, a, x, axis=1), axis=1)
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    ms = np.array([(y[:, i:i + blk] ** 2).mean(1).sum() for i in range(0, y.shape[1] - blk + 1, hop)])
    l = -0.691 + 10 * np.log10(ms + 1e-12); g = ms[l > -70]
    rel = -0.691 + 10 * np.log10(g.mean()) - 10; g = ms[(l > -70) & (l > rel)]
    return -0.691 + 10 * np.log10(g.mean())


def limit(x, ceiling_db=-2.0):
    c = 10 ** (ceiling_db / 20); up = np.abs(signal.resample_poly(x, 4, 1, axis=1)).max(0)
    pk = up.reshape(-1, 4).max(1)[: x.shape[1]]; g0 = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    w = int(0.004 * SR); g = uniform_filter1d(minimum_filter1d(g0, 2 * w + 1), w)
    return x * np.minimum(g, minimum_filter1d(g0, 3))[None]


if __name__ == "__main__":
    mix = reverb(build(), 2.6, 0.3)
    mix[:, :int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))[None]
    for _ in range(6):
        mix *= 10 ** ((-14.0 - lufs(mix)) / 20); mix = limit(mix)
    tp = 20 * np.log10(np.abs(signal.resample_poly(mix, 4, 1, axis=1)).max())
    print("integrated %.2f LUFS, true peak %.2f dBTP" % (lufs(mix), tp))
    pcm = (np.clip(mix.T, -1, 1) * (2 ** 23 - 1)).astype("<i4").tobytes()
    with wave.open(os.path.join(HERE, "score.wav"), "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR); w.writeframes(b"".join(pcm[i:i + 3] for i in range(0, len(pcm), 4)))
    json.dump(sorted(SYNC, key=lambda e: e["t"]), open(os.path.join(HERE, "sync.json"), "w"), indent=1)
    print(os.path.join(HERE, "score.wav"))
