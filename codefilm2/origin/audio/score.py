#!/usr/bin/env python3
"""score.py -- five seconds of score for ORIGIN, synthesised in numpy and nothing else.

  0.0  a near-silent hum: the machine idling in the void (a low drone, a breath of air)
  0.5  a single key-click: the caret's key, struck (two mechanical clicks a few ms apart, a little body)
  0.5  an inhale: reversed air rushes in for a tenth of a second
  0.6  the bang: a sub-boom (a sine falling from 95 to 27 Hz), a cracking transient, a saturated body thump,
       and a whoosh of noise whose band sweeps down and across the stereo field as the shell passes the lens
  1.0  the cooling cloud: a low rumble and a dark, slow-beating drone in D
  3.0  the galaxy: a formant choir ("ah") on D - A - D - F# - A - E, swelling, with a shimmer of high partials
       that rises an octave, into the held hero frame

  python audio/score.py   -> audio/score.wav (48 kHz, 24-bit stereo), normalised to -14 LUFS, true peak <= -1 dBTP
"""
import os, wave
import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
SR, DUR = 48000, 5.0
N = int(SR * DUR)
T_KEY, T_BANG = 0.50, 0.60
RNG = np.random.default_rng(1977)
t = np.arange(N) / SR


def hz(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)
def sos(kind, f, order=2): return signal.butter(order, f, kind, fs=SR, output="sos")
def lp(x, f, o=2): return signal.sosfilt(sos("lowpass", min(f, SR * 0.45), o), x)
def hp(x, f, o=2): return signal.sosfilt(sos("highpass", f, o), x)
def bp(x, lo, hi, o=2): return signal.sosfilt(sos("bandpass", [lo, min(hi, SR * 0.45)], o), x)
def env(x0, x1, a, b): return np.clip((t - x0) / max(a, 1e-4), 0, 1) * np.where(t > x1, np.exp(-(t - x1) / max(b, 1e-4)), 1.0)
def pan(m, p): return np.stack([m * np.cos((p + 1) * np.pi / 4), m * np.sin((p + 1) * np.pi / 4)]) * np.sqrt(2)


def tvbp(x, fc, q=2.0, block=256):
    """a band-pass whose centre follows fc (an array over time), applied block by block with carried state"""
    y = np.zeros_like(x); zi = None
    for i in range(0, len(x), block):
        f = float(np.clip(fc[min(i + block // 2, len(fc) - 1)], 30, SR * 0.4)); bw = f / q
        s = sos("bandpass", [max(f - bw / 2, 20), min(f + bw / 2, SR * 0.45)])
        if zi is None or zi.shape[0] != s.shape[0]: zi = np.zeros((s.shape[0], 2))
        y[i:i + block], zi = signal.sosfilt(s, x[i:i + block], zi=zi)
    return y


def reverb(st, decay=2.2, mix=0.3, pre=0.02):
    """a stereo reverb: convolution with decorrelated, exponentially decaying, darkening noise"""
    n = int(SR * decay * 1.5); tt = np.arange(n) / SR
    out = []
    for c in range(2):
        ir = RNG.standard_normal(n) * np.exp(-6.9 * tt / decay)
        ir = lp(ir, 6000) * 0.5 + lp(ir, 1500) * 0.5; ir[: int(pre * SR)] = 0; ir /= np.sqrt((ir ** 2).sum())
        out.append(signal.fftconvolve(st[c], ir)[:N])
    return st * (1 - mix) + np.array(out) * mix * 1.6


mix = np.zeros((2, N))
# ---- the void: a hum you feel more than hear
hum = (np.sin(2 * np.pi * 55 * t) * 0.5 + np.sin(2 * np.pi * 110.3 * t) * 0.2 + np.sin(2 * np.pi * 165 * t) * 0.05)
hum *= 0.010 * (0.6 + 0.4 * np.sin(2 * np.pi * 0.7 * t)) * (1 - 0.7 * np.clip((t - T_BANG) / 0.05, 0, 1))
air = lp(hp(RNG.standard_normal(N), 200), 2500) * 0.0025
mix += pan(hum, 0) + np.stack([air, lp(hp(RNG.standard_normal(N), 200), 2500) * 0.0025])
# ---- the key: two clicks and a little body
for dt, g in ((0.0, 1.0), (0.011, 0.55)):
    i = int((T_KEY + dt) * SR); k = int(0.025 * SR); tt = np.arange(k) / SR
    click = (bp(RNG.standard_normal(k), 1800, 9000) * np.exp(-tt / 0.0025) + np.sin(2 * np.pi * 320 * tt) * np.exp(-tt / 0.006) * 0.4) * g
    mix[:, i:i + k] += pan(click * 0.22, 0.1)
# ---- the inhale: reversed air rushing in to the bang
k = int(0.12 * SR); i = int(T_BANG * SR) - k
inh = bp(RNG.standard_normal(k), 400, 6000) * np.linspace(0, 1, k) ** 3
mix[:, i:i + k] += np.stack([inh, bp(RNG.standard_normal(k), 400, 6000) * np.linspace(0, 1, k) ** 3]) * 0.05
# ---- the bang
tb = np.clip(t - T_BANG, 0, None); on = (t >= T_BANG).astype(float)
f_sub = 27 + 68 * np.exp(-tb / 0.18)
sub = np.sin(2 * np.pi * np.cumsum(f_sub) / SR) * np.exp(-tb / 0.8) * on
thump = np.tanh(3.0 * np.sin(2 * np.pi * np.cumsum(55 + 90 * np.exp(-tb / 0.05)) / SR) * np.exp(-tb / 0.25)) * on * 0.5
crack = hp(RNG.standard_normal(N), 900) * np.exp(-tb / 0.03) * on * 0.6
mix += pan(sub * 0.9 + lp(thump, 400) * 0.6, 0) + np.stack([crack, hp(RNG.standard_normal(N), 900) * np.exp(-tb / 0.03) * on * 0.6])
fc = 200 + 5200 * np.exp(-tb / 0.35)                                 # the whoosh: a falling band, sweeping across
wl, wr = (tvbp(RNG.standard_normal(N), fc, 1.4) for _ in range(2))
wenv = (1 - np.exp(-tb / 0.03)) * np.exp(-tb / 0.6) * on
sweep = np.clip(tb / 0.5, 0, 1)
mix += np.stack([wl * (1.2 - 0.6 * sweep), wr * (0.6 + 0.6 * sweep)]) * wenv * 0.55
# ---- the cooling cloud: rumble and a dark drone in D
rum = lp(RNG.standard_normal(N), 90, 4) * 3.0 * env(0.7, 2.8, 0.4, 0.8)
drone = sum(np.sin(2 * np.pi * hz(m) * (1 + d) * t + RNG.random() * 6.3) * a
            for m, a in ((38, 0.5), (45, 0.3), (50, 0.25), (57, 0.12)) for d in (-0.002, 0.002))
mix += pan(rum * 0.10, 0) + pan(lp(drone, 700) * 0.06 * env(0.9, 3.6, 0.8, 1.0), 0)
# ---- lines of code whipping past the lens: short swishes, alternating sides
for k, (tw, pn) in enumerate(((1.02, -0.7), (1.16, 0.6), (1.31, -0.4), (1.47, 0.8), (1.62, -0.8))):
    n = int(0.22 * SR); tt = np.arange(n) / SR; i = int(tw * SR)
    sw = tvbp(RNG.standard_normal(n), 900 + 5000 * (tt / 0.22) ** 1.5, 2.5) * np.sin(np.pi * tt / 0.22) ** 2
    mix[:, i:i + n] += pan(sw * 0.10 * (1 - 0.1 * k), pn)
# ---- `def ignite(t, r):` sweeps across the frame: a bright whoosh panning right to left, and a glint
tw = np.clip((t - 3.0) / 0.95, 0, 1); wenv2 = np.sin(np.pi * tw) ** 2 * ((t > 3.0) & (t < 3.95))
wh = tvbp(RNG.standard_normal(N), 1800 + 2600 * np.sin(np.pi * tw), 2.0) * wenv2
mix += np.stack([wh * (0.3 + 0.7 * tw), wh * (1.0 - 0.7 * tw)]) * 0.10
gl = np.sin(2 * np.pi * hz(93) * t) * np.exp(-np.clip(t - 3.42, 0, None) / 0.5) * (t >= 3.42)
mix += pan(gl * 0.03, 0.0)
# ---- the galaxy: a choir swelling, a shimmer rising
def voice(m, t0, det, pn):
    f = hz(m) * (1 + det) * (1 + 0.004 * np.sin(2 * np.pi * (4.8 + det * 300) * t))     # vibrato
    ph = 2 * np.pi * np.cumsum(f) / SR; saw = sum(np.sin(h * ph) / h for h in range(1, 40) if hz(m) * h < 12000)
    v = sum(bp(saw, f0 * 0.85, f0 * 1.15) * g for f0, g in ((730, 1.0), (1090, 0.5), (2440, 0.25)))   # "ah"
    return pan(v * env(t0, 9.0, 1.4, 1.0), pn)
chord = [(50, -0.6), (57, 0.5), (62, -0.2), (66, 0.3), (69, -0.4), (76, 0.6)]
for i, (m, pn) in enumerate(chord):
    for det in (-0.003, 0.0035):
        mix += voice(m, 2.9 + 0.12 * i, det, pn) * 0.09 * (1 + 2.5 * np.clip((t - 2.9) / 2.0, 0, 1))
rise = 1 + np.clip((t - 3.0) / 2.0, 0, 1)                            # the shimmer climbs an octave
shim = sum(np.sin(2 * np.pi * np.cumsum(hz(m) * rise * np.ones(N)) / SR + k) * (0.5 + 0.5 * np.sin(2 * np.pi * (5 + k) * t))
           for k, m in enumerate((86, 90, 93, 97)))
mix += np.stack([shim, np.roll(shim, 240)]) * 0.03 * env(3.1, 9.0, 1.6, 1.0)
pad = sum(np.sin(2 * np.pi * hz(m) * t * (1 + d)) for m in (50, 57, 62, 69) for d in (-0.003, 0.003))
mix += pan(lp(pad, 1500), 0) * 0.05 * env(3.0, 9.0, 1.5, 1.0)
mix = reverb(mix, 2.6, 0.32)
mix *= np.clip((DUR - t) / 0.04, 0, 1)[None]                         # no click at the very end


# ---- loudness: ITU-R BS.1770 integrated loudness, then a true-peak limiter at -1 dBTP
def lufs(x):
    b, a = [1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585]
    b2, a2 = [1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621]
    y = signal.lfilter(b2, a2, signal.lfilter(b, a, x, axis=1), axis=1)
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    ms = np.array([(y[:, i:i + blk] ** 2).mean(1).sum() for i in range(0, y.shape[1] - blk + 1, hop)])
    l = -0.691 + 10 * np.log10(ms + 1e-12); g = ms[l > -70]
    if not len(g): return -99
    rel = -0.691 + 10 * np.log10(g.mean()) - 10; g = ms[(l > -70) & (l > rel)]
    return -0.691 + 10 * np.log10(g.mean())


def true_peak(x):
    return 20 * np.log10(np.abs(signal.resample_poly(x, 4, 1, axis=1)).max() + 1e-12)


def limit(x, ceiling_db=-1.3):
    c = 10 ** (ceiling_db / 20); up = np.abs(signal.resample_poly(x, 4, 1, axis=1)).max(0)
    pk = up.reshape(-1, 4).max(1)[: x.shape[1]]
    g = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    w = int(0.004 * SR); g = -np.convolve(-g, np.ones(1), "same")
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    g = minimum_filter1d(g, 2 * w + 1); g = uniform_filter1d(g, w)        # look-ahead and smooth release
    g = np.minimum(g, minimum_filter1d(np.minimum(1.0, c / np.maximum(pk, 1e-9)), 3))
    return x * g[None]


for _ in range(6):
    mix *= 10 ** ((-14.0 - lufs(mix)) / 20)
    mix = limit(mix)
print("integrated %.2f LUFS, true peak %.2f dBTP" % (lufs(mix), true_peak(mix)))
out = os.path.join(HERE, "score.wav")
pcm = (np.clip(mix.T, -1, 1) * (2 ** 23 - 1)).astype(np.int32)
b = pcm.astype("<i4").tobytes(); b = b"".join(b[i:i + 3] for i in range(0, len(b), 4))
with wave.open(out, "wb") as w:
    w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR); w.writeframes(b)
print(out)
