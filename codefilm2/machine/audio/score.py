#!/usr/bin/env python3
"""score.py -- five seconds of sound for SOURCE II: MACHINE, synthesised in numpy and nothing else.

  the escapement   a tick every 0.25 s, locked to the picture (src/machine/shot.py TICKS).  Each tick is the three
                   sounds a real lever escapement makes: the unlock (pallet leaves the tooth), the impulse, and the
                   drop of the next tooth on the locking face, a few milliseconds apart.  Each sound is a transient of
                   filtered noise exciting a bank of inharmonic metal modes; ticks and tocks alternate in pitch.
  the drone        a low string pad on D (D2, A2, D3, F3), bowed noise through detuned saws, slowly opening
  the whoosh       the pull-back: band-passed noise sweeping up, with a shimmer of high glissandi
  the final tick   at 4.5 s: the same escapement, struck as a bell, with a sub thump and a long resonant tail

  python audio/score.py   -> audio/score.wav (48 kHz, 24-bit stereo, -14 LUFS integrated, true peak <= -1 dBTP)
"""
import os, sys, wave
import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
from src.machine import shot

SR, DUR = 48000, 5.0
N = int(SR * DUR)
RNG = np.random.default_rng(1957)


def db(x): return 10 ** (x / 20)
def hz(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)
def lp(x, fc, order=2): return signal.sosfilt(signal.butter(order, fc / (SR / 2), "low", output="sos"), x)
def hp(x, fc, order=2): return signal.sosfilt(signal.butter(order, fc / (SR / 2), "high", output="sos"), x)
def bp(x, lo, hi, order=2): return signal.sosfilt(signal.butter(order, [lo / (SR / 2), hi / (SR / 2)], "band", output="sos"), x)


def place(bus, t, x, pan=0.0, gain=1.0):
    """add mono x at time t to a stereo bus with constant-power pan"""
    i = int(round(t * SR)); n = min(len(x), N - i)
    if n <= 0: return
    a = (pan + 1) * np.pi / 4
    bus[0, i:i + n] += gain * np.cos(a) * np.sqrt(2) * x[:n]; bus[1, i:i + n] += gain * np.sin(a) * np.sqrt(2) * x[:n]


def modes(freqs, decays, amps, dur, exc):
    """a struck metal part: each mode an exponentially decaying sine, all excited by the same transient"""
    n = int(dur * SR); tt = np.arange(n) / SR; out = np.zeros(n)
    for f, d, a in zip(freqs, decays, amps):
        out += a * np.sin(2 * np.pi * f * tt + RNG.random() * 6.28) * np.exp(-tt / d)
    return signal.fftconvolve(out, exc)[:n] if exc is not None else out


def click(dur=0.003, lo=2500, hi=14000):
    n = int(dur * SR); e = RNG.normal(size=n) * np.exp(-np.arange(n) / (0.25 * n))
    return bp(e, lo, hi, 2)


def tick(bus, t, k, gain=1.0):
    """one beat of the escapement: unlock, impulse, drop"""
    tock = k % 2
    base = 1.0 if tock == 0 else 0.93
    # the steel pallet on the escape tooth: bright inharmonic modes
    f = np.array([3150, 4720, 6930, 9310, 11800]) * base
    body = modes(f, [0.018, 0.012, 0.009, 0.006, 0.004], [1.0, 0.7, 0.5, 0.35, 0.2], 0.09, click(0.0015))
    # the plate and case answering: a lower, woody resonance
    case = modes(np.array([820, 1270, 1930]) * base, [0.035, 0.025, 0.018], [0.6, 0.45, 0.3], 0.14, click(0.002, 300, 3000))
    pan = -0.18 if tock else 0.18
    place(bus, t - 0.006, click(0.0012, 4000, 15000) * 0.35, pan, gain)      # unlock
    imp = case * 0.8; imp[:len(body)] += body * 0.9
    place(bus, t, imp, pan, gain)                                            # impulse
    drop = body[:2000] * 0.3; drop[:48] += click(0.001, 5000, 16000) * 0.5
    place(bus, t + 0.0045, drop, pan * 0.5, gain)                            # drop


def final_tick(bus, t):
    """the last tick, struck as a bell: the escapement's own modes, ringing"""
    f = np.array([3150, 4720, 6930, 9310]) * 0.5
    ring = modes(f, [0.9, 0.6, 0.4, 0.25], [1.0, 0.6, 0.4, 0.25], 0.5, click(0.002, 800, 12000))
    bell = modes(hz([62, 74, 81, 86]) * np.array([1, 1.003, 0.998, 1.001]), [1.6, 1.2, 0.9, 0.7], [0.8, 0.5, 0.35, 0.25], 0.5, None)
    bell *= np.minimum(np.arange(len(bell)) / (0.002 * SR), 1)
    n = int(0.45 * SR); tt = np.arange(n) / SR
    sub = np.sin(2 * np.pi * (48 * tt + 30 * (1 - np.exp(-tt / 0.03)) * 0.03)) * np.exp(-tt / 0.16) * np.minimum(tt / 0.003, 1)
    n2 = max(len(ring), len(bell)); x = np.zeros(n2); x[:len(ring)] += ring * 0.7; x[:len(bell)] += bell * 0.45
    place(bus, t, x, 0.0, 1.0)
    place(bus, t, sub * 0.9, 0.0, 1.0)
    tick(bus, t, 0, 1.3)


def drone(bus):
    """low strings on D: detuned saws through a slowly opening filter, with a bowed-noise edge"""
    tt = np.arange(N) / SR
    env = np.minimum(tt / 0.9, 1) ** 2 * (1 - 0.15 * np.clip((tt - 4.5) / 0.5, 0, 1))
    for m, g, pan in ((38, 1.0, 0.0), (45, 0.55, -0.3), (50, 0.45, 0.3), (53, 0.28, -0.15), (57, 0.18, 0.2)):
        x = np.zeros(N)
        for d in (-7, 0, 6):
            f = hz(m) * 2 ** (d / 1200) * (1 + 0.0015 * np.sin(2 * np.pi * 0.21 * tt + d))
            ph = np.cumsum(f) / SR
            x += 2 * (ph % 1) - 1
        bow = bp(RNG.normal(size=N), hz(m) * 2, hz(m) * 6) * 0.05
        x = x / 3 + bow
        fc = 260 + 900 * np.clip((tt - 0.5) / 4.0, 0, 1) ** 1.5
        y = np.zeros(N); blk = 2400; zi = None
        for i in range(0, N, blk):
            sos = signal.butter(2, fc[i] / (SR / 2), "low", output="sos")
            if zi is None: zi = signal.sosfilt_zi(sos) * 0
            y[i:i + blk], zi = signal.sosfilt(sos, x[i:i + blk], zi=zi)
        place(bus, 0.0, y * env * g * 0.22, pan)
    # the high harmonic air that arrives with the pull-back
    air = sum(np.sin(2 * np.pi * hz(m) * tt + k) * a for k, (m, a) in enumerate(((74, 0.5), (81, 0.35), (86, 0.25), (93, 0.12))))
    place(bus, 0.0, air * 0.02 * np.clip((tt - 3.3) / 1.0, 0, 1) ** 2 * (1 - 0.3 * np.clip((tt - 4.6) / 0.4, 0, 1)), 0.0)


def whoosh(bus, t0, t1):
    """the pull-back: noise swept up through a band-pass, and a shimmer of rising partials"""
    n = int((t1 - t0 + 0.6) * SR); tt = np.arange(n) / SR; T = t1 - t0
    x = RNG.normal(size=n)
    env = np.clip(tt / T, 0, 1) ** 2.2 * np.exp(-np.clip(tt - T, 0, None) / 0.18)
    y = np.zeros(n); blk = 1200
    for i in range(0, n, blk):
        c = 350 * (16 ** min(tt[i] / T, 1.0))
        y[i:i + blk] = bp(x[max(0, i - 4000):i + blk], c * 0.6, min(c * 1.8, 20000))[-len(x[i:i + blk]):]
    sh = np.zeros(n)
    for k in range(9):
        f0 = 1800 * 1.19 ** k; f = f0 * (1 + 0.8 * np.clip(tt / T, 0, 1.2) ** 2)
        sh += np.sin(2 * np.pi * np.cumsum(f) / SR + k) * (0.6 + 0.4 * np.sin(2 * np.pi * (5 + k) * tt)) / (1 + 0.15 * k)
    l = y * env * 0.55 + sh * env * 0.035
    r = np.roll(y, 240) * env * 0.55 + np.roll(sh, 410) * env * 0.035
    i = int(t0 * SR); m = min(n, N - i)
    bus[0, i:i + m] += l[:m]; bus[1, i:i + m] += r[:m]


def reverb_ir(seconds, predelay=0.012, damp=6000.0, seed=3):
    g = np.random.default_rng(seed); n = int(seconds * SR); tt = np.arange(n) / SR
    ir = np.stack([lp(g.normal(size=n) * np.exp(-6.9 * tt / seconds), damp) * np.minimum(tt / 0.01, 1) for _ in range(2)])
    pd = int(predelay * SR); ir = np.concatenate([np.zeros((2, pd)), ir[:, :n - pd]], 1)
    return ir / np.sqrt((ir ** 2).sum() / 2)


# ---- loudness: ITU-R BS.1770 / EBU R128 ------------------------------------------------------------------------------
def k_weight(x):
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]; a1 = [1.0, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]; a2 = [1.0, -1.99004745483398, 0.99007225036621]
    return signal.lfilter(b2, a2, signal.lfilter(b1, a1, x))


def lufs(x):
    y = np.stack([k_weight(c) for c in x]); blk, hop = int(0.4 * SR), int(0.1 * SR)
    ms = np.array([(y[:, i:i + blk] ** 2).mean(1).sum() for i in range(0, y.shape[1] - blk + 1, hop)])
    l = -0.691 + 10 * np.log10(np.maximum(ms, 1e-12)); g = ms[l > -70]
    rel = -0.691 + 10 * np.log10(g.mean()) - 10; g2 = ms[(l > -70) & (l > rel)]
    return -0.691 + 10 * np.log10(g2.mean())


def true_peak(x):
    return 20 * np.log10(max(np.abs(signal.resample_poly(c, 4, 1)).max() for c in x))


def limiter(x, ceiling_db=-1.3, look=0.003, hold=0.02):
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    pk = np.max([np.abs(signal.resample_poly(c, 4, 1))[:4 * x.shape[1]].reshape(-1, 4).max(1) for c in x], 0)
    need = np.minimum(1.0, db(ceiling_db) / np.maximum(pk, 1e-9))
    la, hd = int(look * SR), int(hold * SR)
    g = uniform_filter1d(minimum_filter1d(need, 2 * (la + hd) + 1), 2 * la + 1)
    return x * np.minimum(g, minimum_filter1d(need, 2 * la + 1))[None]


def compose():
    dry = np.zeros((2, N)); wet = np.zeros((2, N))
    for k, t in enumerate(shot.TICKS):
        if abs(t - shot.FINAL_TICK) < 1e-6: continue
        g = 0.55 + 0.45 * min(t / 0.5, 1) if t < 0.5 else 1.0
        if t > shot.FINAL_TICK: g = 0.35
        tick(dry, max(t, 0.008), k, g)
    final_tick(dry, shot.FINAL_TICK)
    pad = np.zeros((2, N)); drone(pad)
    wsh = np.zeros((2, N)); whoosh(wsh, 3.45, 4.5)
    room = reverb_ir(0.9, damp=8000, seed=5); hall = reverb_ir(2.8, damp=5000, seed=6)
    conv = lambda x, ir: np.stack([signal.fftconvolve(x[c], ir[c])[:N] for c in range(2)])
    mix = dry + pad + wsh + 0.22 * conv(dry, room) + 0.3 * conv(pad + wsh * 0.6 + dry * 0.25, hall)
    mix = hp(mix, 28, 4)
    fade = int(0.04 * SR); mix[:, :fade] *= np.linspace(0, 1, fade)[None]
    for _ in range(5):
        mix = mix * db(-14.0 - lufs(mix)); mix = limiter(mix, -1.3)
    return mix


def write_wav(path, x):
    y = (np.clip(x, -1, 1).T * (2 ** 23 - 1)).astype(np.int32)
    b = np.zeros((y.shape[0], 2, 3), np.uint8); v = y.view(np.uint32)
    for k in range(3): b[..., k] = (v >> (8 * k)) & 0xFF
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR); w.writeframes(b.tobytes())


if __name__ == "__main__":
    mix = compose()
    p = os.path.join(HERE, "score.wav"); write_wav(p, mix)
    print("%s  %.2f LUFS  true peak %.2f dBTP" % (p, lufs(mix), true_peak(mix)))
