#!/usr/bin/env python3
"""score.py -- the score for SOURCE, synthesised in numpy and nothing else.

Forty seconds, 120 BPM, a bar every two seconds, the first downbeat on Enter at 0.5 s (the same grid as the picture:
src/timeline.py).  D minor, turning to D major for the finale.  Every instrument is built from sine waves, noise and
filters: key clicks, a church bell, rain, a warm underwater pad, whale song and bubbles, a plucked arpeggio with a
sound for every animal morph, a four-on-the-floor drop with a sidechained sub, a pipe organ with a 32-foot pedal,
a formant choir, timpani and a finale, and the key clicks again as every glyph lands home.

  python audio/score.py         -> audio/score.wav (48 kHz, 24-bit stereo, -14 LUFS, true peak <= -1 dBTP)
                                   and plan/beats.json (the grid, every musical hit, and per-frame energy curves)
"""
import os, sys, json, wave
import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__)); PROJ = os.path.dirname(HERE)
sys.path.insert(0, PROJ)
from src import timeline as TL

SR, DUR = 48000, TL.DURATION
N = int(SR * DUR)
BEAT, T0 = TL.BEAT, TL.T0
RNG = np.random.default_rng(1977)
HITS = []                                         # (time, instrument, detail) -> beats.json


def bar(n): return T0 + 2.0 * (n - 1)            # start of bar n (1-based)
def hz(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)
def db(x): return 10 ** (x / 20)


class Bus:
    """a stereo bus with a dry signal and sends to two reverbs"""
    def __init__(self): self.x = np.zeros((2, N))

    def add(self, t, mono=None, stereo=None, pan=0.0, gain=1.0):
        i = int(round(t * SR))
        s = stereo if stereo is not None else np.stack([mono * np.cos((pan + 1) * np.pi / 4), mono * np.sin((pan + 1) * np.pi / 4)]) * np.sqrt(2)
        k = min(s.shape[1], int(0.02 * SR))                              # every sound ends on a short fade: no clicks
        if k > 1: s = s.copy(); s[:, -k:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, k)))[None]
        if i < 0: s = s[:, -i:]; i = 0
        n = min(s.shape[1], N - i)
        if n > 0: self.x[:, i:i + n] += gain * s[:, :n]


def env_adsr(n, a, d, s, r, hold=None):
    """attack/decay/sustain/release envelope over n samples (times in s); release starts at `hold` (default end - r)"""
    tt = np.arange(n) / SR; hold = (n / SR - r) if hold is None else hold
    e = np.where(tt < a, tt / max(a, 1e-4), s + (1 - s) * np.exp(-(tt - a) / max(d, 1e-4)))
    return e * np.where(tt > hold, np.exp(-(tt - hold) / max(r / 4, 1e-4)), 1.0)


def phase(freq):
    """oscillator phase (radians) for an instantaneous frequency array"""
    return 2 * np.pi * np.cumsum(freq) / SR


def additive(freq, n, amps, inharm=0.0, decays=None, rand_phase=True, fmax=SR * 0.45):
    """sum of harmonics h=1..len(amps) of a (possibly time-varying) fundamental, stopping above fmax (or Nyquist)"""
    f = np.broadcast_to(np.asarray(freq, float), (n,)); ph = phase(f); out = np.zeros(n); tt = np.arange(n) / SR
    for h, a in enumerate(amps, 1):
        if a == 0: continue
        ratio = h * np.sqrt(1 + inharm * h * h)
        if f.max() * ratio > min(fmax, SR * 0.45): break
        p0 = RNG.random() * 2 * np.pi if rand_phase else 0
        comp = a * np.sin(ratio * ph + p0)
        if decays is not None: comp = comp * np.exp(-tt / decays[h - 1])
        out += comp
    return out


def bp(x, lo, hi, order=2):
    return signal.sosfilt(signal.butter(order, [lo, min(hi, SR * 0.49)], "bandpass", fs=SR, output="sos"), x)

def lp(x, fc, order=2):
    return signal.sosfilt(signal.butter(order, min(fc, SR * 0.49), "lowpass", fs=SR, output="sos"), x)

def hp(x, fc, order=2):
    return signal.sosfilt(signal.butter(order, fc, "highpass", fs=SR, output="sos"), x)


def lp_sweep(x, fc, block=256, order=2):
    """lowpass with a time-varying cutoff (fc: array, one value per sample), filter state carried across blocks"""
    out = np.zeros_like(x); zi = None
    for i in range(0, len(x), block):
        sos = signal.butter(order, float(np.clip(fc[min(i + block // 2, len(x) - 1)], 30, SR * 0.45)), "lowpass", fs=SR, output="sos")
        if zi is None: zi = signal.sosfilt_zi(sos) * 0
        out[i:i + block], zi = signal.sosfilt(sos, x[i:i + block], zi=zi)
    return out


def resonator(x, f, bw, gain=1.0):
    """a two-pole resonant bandpass (formant) at f Hz with bandwidth bw Hz"""
    r = np.exp(-np.pi * bw / SR); th = 2 * np.pi * f / SR
    return gain * (1 - r) * signal.lfilter([1, 0, -1], [1, -2 * r * np.cos(th), r * r], x)


def reverb_ir(seconds, predelay=0.02, damp=6000.0, early=8, width=1.0, seed=3):
    """a synthetic stereo hall: early reflections and an exponentially decaying, darkening noise tail"""
    g = np.random.default_rng(seed); n = int(seconds * SR); tt = np.arange(n) / SR
    ir = np.zeros((2, n))
    for ch in range(2):
        noise = g.normal(size=n) * np.exp(-6.9 * tt / seconds)
        dark = lp(noise, damp) * 0.6 + lp(noise, damp / 4) * 0.4                   # high frequencies die sooner
        fade = np.minimum(tt / 0.03, 1)
        ir[ch] = dark * fade
        for k in range(early):
            d = int((predelay + 0.004 + g.random() * 0.06) * SR)
            if d < n: ir[ch, d] += (0.7 - 0.06 * k) * (1 if g.random() > 0.5 else -1) * 0.5
    ir[1] = ir[1] * width + ir[0] * (1 - width)
    pd = int(predelay * SR); ir = np.concatenate([np.zeros((2, pd)), ir[:, :n - pd]], 1)
    return ir / np.sqrt((ir ** 2).sum() / 2)


def convolve(x, ir):
    return np.stack([signal.fftconvolve(x[c], ir[c])[:N] for c in range(2)])


# =====================================================================================================================
# instruments
# =====================================================================================================================
def key_click(bus, t, heavy=False, gain=1.0, pan=0.0):
    """a mechanical key: the click of the switch, the thock of the keycap bottoming out, a little plastic ring"""
    n = int(0.12 * SR); tt = np.arange(n) / SR; g = np.random.default_rng(int(t * 1000) + 7)
    click = hp(g.normal(size=n), 2500) * np.exp(-tt / 0.0016) * 0.9
    f0 = (150 if heavy else 210) * (1 + 0.08 * g.random())
    thock = np.sin(2 * np.pi * np.cumsum(f0 * (1 + 0.8 * np.exp(-tt / 0.004))) / SR) * np.exp(-tt / (0.028 if heavy else 0.017))
    ring = bp(g.normal(size=n), 1600 + 900 * g.random(), 3600, 2) * np.exp(-tt / 0.012) * 0.6
    bot = lp(g.normal(size=n), 900) * np.exp(-tt / 0.006) * (0.9 if heavy else 0.5)
    x = click + thock * (1.3 if heavy else 0.9) + ring + bot
    bus.add(t - 0.002, x * gain * (1.6 if heavy else 1.0), pan=pan)
    HITS.append((round(t, 4), "click", "enter" if heavy else "key"))


def bell(bus, t, f0, gain=1.0, seconds=9.0):
    """a church bell: hum, prime, minor-third tierce, quint, nominal and the upper partials, each with its own decay"""
    n = int(seconds * SR); tt = np.arange(n) / SR
    parts = [(0.5, 0.55, 3.6), (1.0, 0.8, 3.0), (1.19, 0.55, 2.4), (1.5, 0.35, 2.0), (2.0, 0.9, 1.9), (2.52, 0.3, 1.2),
             (2.98, 0.32, 1.0), (4.07, 0.22, 0.7), (5.4, 0.12, 0.45), (6.8, 0.08, 0.3)]
    x = np.zeros(n)
    for r, a, d in parts:
        beat = 1 + 0.004 * np.sin(2 * np.pi * (0.7 + RNG.random()) * tt)            # partials beat slowly
        x += a * np.sin(2 * np.pi * f0 * r * tt * beat + RNG.random() * 6) * np.exp(-tt / d)
    strike = bp(RNG.normal(size=n), 1500, 7000) * np.exp(-tt / 0.008) * 0.4
    x = (x + strike) * np.minimum(tt / 0.002, 1)
    bus.add(t, x * gain * 0.5, pan=0.0)
    HITS.append((round(t, 4), "bell", "D"))


def pad(bus, t, dur, notes, gain=1.0, cutoff=900.0, voices=5, detune=12.0, attack=0.8, release=1.6, lfo=0.15, bright=None):
    """a warm ensemble pad: detuned band-limited saws, slow filter breathing, wide stereo"""
    n = int((dur + release) * SR); tt = np.arange(n) / SR
    L, R = np.zeros(n), np.zeros(n)
    for m in notes:
        for v in range(voices):
            cents = (v - (voices - 1) / 2) / max(voices - 1, 1) * 2 * detune + RNG.normal() * 2
            f = hz(m) * 2 ** (cents / 1200) * (1 + 0.0015 * np.sin(2 * np.pi * (0.2 + 0.1 * RNG.random()) * tt + RNG.random() * 6))
            x = additive(f, n, [1 / h for h in range(1, 40)], fmax=4 * cutoff)
            pan = (v / max(voices - 1, 1)) * 2 - 1
            L += x * np.cos((pan * 0.8 + 1) * np.pi / 4); R += x * np.sin((pan * 0.8 + 1) * np.pi / 4)
    fc = cutoff * (1 + 0.35 * np.sin(2 * np.pi * lfo * tt)) if bright is None else bright(tt)
    e = env_adsr(n, attack, 1.0, 1.0, release, hold=dur)
    s = np.stack([lp_sweep(L, fc), lp_sweep(R, fc)]) * e / (len(notes) * voices) ** 0.5
    bus.add(t, stereo=s, gain=gain * 0.22)


def pluck(bus, t, m, gain=1.0, dur=0.9, bright=1.0, pan=0.0, body=0.0):
    """a plucked string, modal: harmonics that decay faster the higher they are, a slight stiffness, a pick noise"""
    n = int(dur * SR); tt = np.arange(n) / SR; f = hz(m)
    amps = [(1 / h) * (0.5 + 0.5 * np.sin(np.pi * h * 0.23)) ** 2 + 0.02 for h in range(1, 24)]
    dec = [dur * 0.55 / (1 + 0.35 * (h - 1) / bright) for h in range(1, 24)]
    x = additive(f, n, amps, inharm=0.00012, decays=dec)
    x += bp(RNG.normal(size=n), min(f * 3, 9000), min(f * 9, 16000)) * np.exp(-tt / 0.004) * 0.25
    if body: x += body * np.sin(2 * np.pi * f / 2 * tt) * np.exp(-tt / (dur * 0.35))
    x *= np.minimum(tt / 0.0015, 1)
    bus.add(t, x * gain * 0.35, pan=pan)


def mallet(bus, t, m, gain=1.0, pan=0.0):
    """a glassy struck chime for the animal morphs: two inharmonic partials over a sine"""
    n = int(2.2 * SR); tt = np.arange(n) / SR; f = hz(m)
    x = (np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.9) + 0.45 * np.sin(2 * np.pi * f * 2.756 * tt) * np.exp(-tt / 0.35)
         + 0.25 * np.sin(2 * np.pi * f * 5.404 * tt) * np.exp(-tt / 0.15)) * np.minimum(tt / 0.001, 1)
    bus.add(t, x * gain * 0.3, pan=pan)


def swoosh(bus, t_end, dur, gain=1.0, lo=300.0, hi=6000.0, rise=True, pan=0.0):
    """filtered noise sweeping up (or down) into t_end: the sound of glyphs flying"""
    n = int(dur * SR); tt = np.arange(n) / SR; u = tt / dur
    fc = lo * (hi / lo) ** (u if rise else 1 - u)
    x = lp_sweep(RNG.normal(size=n), fc) - lp_sweep(RNG.normal(size=n), fc * 0.5) * 0.5
    e = (u ** 2.2 if rise else (1 - u) ** 1.5) * np.minimum((1 - u) / 0.04, 1) ** (1 if rise else 0)
    bus.add(t_end - dur, x * e * gain * 0.25, pan=pan)


def whale(bus, t, contour, dur, gain=1.0, pan=0.0):
    """humpback song: a voiced moan whose pitch follows `contour` (a function of 0..1 -> MIDI), with a formant body,
    a slow vibrato and a gravelly onset"""
    n = int(dur * SR); tt = np.arange(n) / SR; u = tt / dur
    m = contour(u) + 0.25 * np.sin(2 * np.pi * 4.3 * tt) * np.minimum(tt / 0.4, 1)
    f = hz(m)
    src = additive(f, n, [1.0, 0.7, 0.55, 0.4, 0.3, 0.22, 0.16, 0.12, 0.08, 0.05])
    grit = 1 + 0.35 * np.sin(2 * np.pi * 31 * tt) * np.exp(-tt / 0.25)               # a growl at the start
    x = src * grit
    x = resonator(x, 520, 160, 3) + resonator(x, 1150, 260, 1.6) + 0.15 * x
    e = np.sin(np.pi * np.clip(u, 0, 1)) ** 0.7
    bus.add(t, lp(x * e, 2600) * gain * 0.18, pan=pan)
    HITS.append((round(t, 4), "whale", "call"))


def bubble(bus, t, f0, gain=1.0, pan=0.0):
    n = int(0.09 * SR); tt = np.arange(n) / SR
    f = f0 * (1 + 2.6 * tt / 0.09)
    x = np.sin(phase(f)) * np.exp(-tt / 0.022) * np.minimum(tt / 0.002, 1)
    bus.add(t, x * gain * 0.2, pan=pan)


def droplet(bus, t, m, gain=1.0, pan=0.0):
    n = int(0.5 * SR); tt = np.arange(n) / SR; f = hz(m)
    x = np.sin(2 * np.pi * f * tt * (1 + 0.04 * np.exp(-tt / 0.01))) * np.exp(-tt / 0.12) * np.minimum(tt / 0.0008, 1)
    bus.add(t, x * gain * 0.22, pan=pan)


def kick(bus, t, gain=1.0):
    n = int(0.45 * SR); tt = np.arange(n) / SR
    f = 49 + 110 * np.exp(-tt / 0.035)
    x = np.sin(phase(f)) * np.exp(-tt / 0.22) + 0.35 * hp(RNG.normal(size=n), 3000) * np.exp(-tt / 0.003)
    x = np.tanh(1.6 * x) / np.tanh(1.6)
    bus.add(t, x * gain * 0.8)
    HITS.append((round(t, 4), "kick", ""))


def snare(bus, t, gain=1.0, pan=0.0):
    n = int(0.35 * SR); tt = np.arange(n) / SR
    body = np.sin(2 * np.pi * 190 * tt * (1 + 0.3 * np.exp(-tt / 0.01))) * np.exp(-tt / 0.06)
    clap = np.zeros(n)
    for k, d in enumerate((0.0, 0.009, 0.019)):
        i = int(d * SR); clap[i:] += np.exp(-(tt[:n - i]) / (0.008 if k < 2 else 0.09))
    noise = bp(RNG.normal(size=n), 900, 7500) * clap
    bus.add(t, (0.5 * body + noise) * gain * 0.5, pan=pan)
    HITS.append((round(t, 4), "snare", ""))


def hat(bus, t, gain=1.0, open_=False, pan=0.2):
    n = int((0.25 if open_ else 0.06) * SR); tt = np.arange(n) / SR
    x = hp(RNG.normal(size=n), 7500, 4) * np.exp(-tt / (0.07 if open_ else 0.012))
    bus.add(t, x * gain * 0.25, pan=pan)


def sub(bus, t, dur, m, gain=1.0, saw=0.0):
    n = int(dur * SR); tt = np.arange(n) / SR; f = hz(m)
    x = np.sin(2 * np.pi * f * tt) + saw * lp(additive(f, n, [1 / h for h in range(1, 12)]), 500)
    e = np.minimum(tt / 0.005, 1) * np.minimum((dur - tt) / 0.03, 1)
    bus.add(t, np.tanh(1.3 * x) * e * gain * 0.5)


def supersaw(bus, t, dur, notes, gain=1.0, cutoff=3000.0):
    n = int(dur * SR); tt = np.arange(n) / SR; L, R = np.zeros(n), np.zeros(n)
    for m in notes:
        for v in range(7):
            c = (v - 3) * 9 + RNG.normal() * 2; x = additive(hz(m) * 2 ** (c / 1200), n, [1 / h for h in range(1, 30)])
            p = (v / 6) * 2 - 1; L += x * (1 - p) / 2; R += x * (1 + p) / 2
    e = env_adsr(n, 0.004, 0.15, 0.35, 0.08)
    s = np.stack([lp(L, cutoff), lp(R, cutoff)]) * e / np.sqrt(len(notes) * 7)
    bus.add(t, stereo=s, gain=gain * 0.3)


ORGAN_STOPS = [(0.5, 0.55), (1.0, 1.0), (2.0, 0.6), (3.0, 0.28), (4.0, 0.38), (6.0, 0.12), (8.0, 0.1)]   # 16' 8' 4' 2 2/3' 2' mixture


def organ(bus, t, dur, notes, gain=1.0, stops=ORGAN_STOPS, pan_spread=0.6, chiff=0.5):
    """a pipe organ: each note sounds every stop (ranks at 16', 8', 4', 2 2/3', 2' and a mixture), each rank a flue pipe
    with its own few harmonics and a hair of detuning, a chiff of wind at the attack, the swell slightly slow"""
    n = int((dur + 0.35) * SR); tt = np.arange(n) / SR
    L, R = np.zeros(n), np.zeros(n)
    for i, m in enumerate(sorted(notes)):
        x = np.zeros(n); f = hz(m)
        for mult, a in stops:
            fr = f * mult * 2 ** (RNG.normal() * 0.6 / 1200)
            if fr > 9000 or fr < 27: continue                               # nothing below hearing, nothing shrill
            x += a * additive(fr, n, [1, 0.42, 0.2, 0.12, 0.06, 0.03])
        ch = bp(RNG.normal(size=n), min(f * 2, 8000), min(f * 6, 16000)) * np.exp(-tt / 0.03) * chiff
        x = x + ch
        p = (i / max(len(notes) - 1, 1) * 2 - 1) * pan_spread
        L += x * np.cos((p + 1) * np.pi / 4); R += x * np.sin((p + 1) * np.pi / 4)
    e = env_adsr(n, 0.05, 0.3, 0.92, 0.3, hold=dur)
    bus.add(t, stereo=np.stack([L, R]) * e / np.sqrt(len(notes)) * 0.16 * gain)
    HITS.append((round(t, 4), "organ", " ".join(str(int(m)) for m in notes)))


def choir(bus, t, dur, notes, gain=1.0, vowel="a", attack=0.6, release=1.2):
    """a choir: per note six singers (band-limited glottal source, own vibrato and pitch drift) through vowel formants"""
    F = {"a": [(800, 80, 1.0), (1150, 90, 0.5), (2900, 120, 0.25), (3900, 130, 0.12)],
         "o": [(450, 70, 1.0), (800, 80, 0.45), (2830, 100, 0.12), (3800, 120, 0.06)],
         "u": [(325, 50, 1.0), (700, 60, 0.3), (2530, 170, 0.06), (3500, 180, 0.03)]}[vowel]
    n = int((dur + release) * SR); tt = np.arange(n) / SR; L, R = np.zeros(n), np.zeros(n)
    for m in notes:
        for v in range(6):
            vib = 0.22 * np.sin(2 * np.pi * (5.0 + RNG.random()) * tt + RNG.random() * 6) * np.minimum(tt / 0.8, 1)
            drift = 0.08 * np.sin(2 * np.pi * (0.1 + 0.2 * RNG.random()) * tt + RNG.random() * 6)
            f = hz(m + vib + drift + RNG.normal() * 0.06)
            src = additive(f, n, [1 / h ** 1.15 for h in range(1, 60)], fmax=5200)
            src += 0.02 * RNG.normal(size=n)                                              # breath
            x = sum(resonator(src, fq, bw, a) for fq, bw, a in F)
            p = RNG.uniform(-0.8, 0.8); L += x * np.cos((p + 1) * np.pi / 4); R += x * np.sin((p + 1) * np.pi / 4)
    e = env_adsr(n, attack, 1.0, 1.0, release, hold=dur)
    bus.add(t, stereo=np.stack([L, R]) * e / np.sqrt(len(notes) * 6) * 0.9 * gain)


def timpani(bus, t, m, gain=1.0, roll=0.0):
    n = int(2.0 * SR); tt = np.arange(n) / SR; f = hz(m)
    x = (np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.8) + 0.5 * np.sin(2 * np.pi * f * 1.5 * tt) * np.exp(-tt / 0.4)
         + 0.3 * np.sin(2 * np.pi * f * 1.98 * tt) * np.exp(-tt / 0.3) + 0.4 * lp(RNG.normal(size=n), 700) * np.exp(-tt / 0.03))
    bus.add(t, x * gain * 0.55)
    HITS.append((round(t, 4), "timpani", ""))


def cymbal(bus, t, gain=1.0, swell=0.0):
    """a crash; with swell > 0 a reversed swell of that many seconds leading INTO t"""
    if swell:
        n = int(swell * SR); u = np.arange(n) / n
        x = hp(RNG.normal(size=n), 4000) * u ** 3
        bus.add(t - swell, np.stack([x, hp(RNG.normal(size=n), 4000) * u ** 3]).mean(0) * gain * 0.25)
        return
    n = int(3.5 * SR); tt = np.arange(n) / SR
    x = hp(RNG.normal(size=n), 3000) * np.exp(-tt / 1.1) + bp(RNG.normal(size=n), 5000, 12000) * np.exp(-tt / 0.3)
    bus.add(t, stereo=np.stack([x, np.roll(x, 37)]) * gain * 0.22)


def riser(bus, t_end, dur, gain=1.0, m0=50, m1=74):
    """noise and a rising tone into t_end"""
    n = int(dur * SR); tt = np.arange(n) / SR; u = tt / dur
    swoosh(bus, t_end, dur, gain=gain * 1.2, lo=200, hi=9000)
    f = hz(m0 + (m1 - m0) * u ** 1.5)
    x = additive(f, n, [1, 0.5, 0.33, 0.25]) * u ** 2
    bus.add(t_end - dur, lp(x, 4000) * gain * 0.12)


def plip(bus, t, m, gain=1.0, pan=0.0):
    """a line of code hitting the water: a tiny tick of impact and a pitched drop"""
    n = int(0.25 * SR); tt = np.arange(n) / SR; g = np.random.default_rng(int(t * 1e4) % 99991)
    f = hz(m)
    x = np.sin(2 * np.pi * f * tt * (1 - 0.12 * np.minimum(tt / 0.04, 1))) * np.exp(-tt / 0.07) * np.minimum(tt / 0.0006, 1)
    x += bp(g.normal(size=n), 1800, 7000) * np.exp(-tt / 0.004) * 0.5
    bus.add(t, x * gain * 0.16, pan=pan)


def splash(bus, t, gain=1.0, size=1.0):
    """a body breaking the surface: the thump, the crash of white water, and the spray falling back"""
    n = int(2.2 * SR); tt = np.arange(n) / SR; g = np.random.default_rng(int(t * 1000))
    thump = np.sin(2 * np.pi * np.cumsum(38 + 60 * np.exp(-tt / 0.06)) / SR) * np.exp(-tt / 0.18) * size
    crash = bp(g.normal(size=n), 250, 3500) * np.exp(-tt / (0.16 * size)) * np.minimum(tt / 0.004, 1)
    spray = hp(g.normal(size=n), 2500) * (np.minimum(tt / 0.05, 1) * np.exp(-tt / (0.55 * size))) * 0.45
    L = thump * 0.9 + crash + spray; R = thump * 0.9 + np.roll(crash, 61) + hp(g.normal(size=n), 2500) * np.minimum(tt / 0.05, 1) * np.exp(-tt / (0.55 * size)) * 0.45
    bus.add(t - 0.002, stereo=np.stack([L, R]), gain=gain * 0.45)
    HITS.append((round(t, 4), "splash", ""))


def surge(bus, t_peak, dur=1.2, gain=1.0, pan=0.0):
    """water pushed aside: a dark swell of noise and sub that peaks on t_peak"""
    n = int(dur * SR); tt = np.arange(n) / SR; u = tt / dur; g = np.random.default_rng(int(t_peak * 777))
    env = np.sin(np.pi * u) ** 2
    x = lp_sweep(g.normal(size=n), 120 + 900 * env) * env + 0.6 * np.sin(2 * np.pi * 45 * tt) * env
    bus.add(t_peak - dur / 2, x * gain * 0.35, pan=pan)


def scatter(bus, t, gain=1.0):
    """a bait ball parting: a flutter of tiny fins, bubbles and ticks spreading out in the stereo field"""
    g = np.random.default_rng(int(t * 313))
    for k in range(46):
        tk = t + 0.45 * g.random() ** 1.6
        if k % 3: bubble(bus, tk, 600 + 900 * g.random(), gain=0.25 * gain, pan=g.uniform(-1, 1))
        else: plip(bus, tk, 84 + int(g.integers(0, 10)), gain=0.35 * gain, pan=g.uniform(-1, 1))


def hoof(bus, t, gain=1.0, pan=0.0):
    """a hoof on the stage: the dull thud of the strike and the crack of horn"""
    n = int(0.25 * SR); tt = np.arange(n) / SR; g = np.random.default_rng(int(t * 1e4))
    thud = np.sin(2 * np.pi * np.cumsum(95 + 70 * np.exp(-tt / 0.01)) / SR) * np.exp(-tt / 0.055)
    thud += lp(g.normal(size=n), 500) * np.exp(-tt / 0.02) * 0.6
    crack = bp(g.normal(size=n), 1400, 3600) * np.exp(-tt / 0.006) * 0.55
    bus.add(t, (thud + crack) * gain * 0.42, pan=pan)
    HITS.append((round(t, 4), "hoof", ""))


def shatter_snd(bus, t, gain=1.0):
    """the stag breaks: shards of glassy code, bright pings scattering across the stereo field"""
    g = np.random.default_rng(1650); n = int(1.2 * SR); tt = np.arange(n) / SR
    L, R = np.zeros(n), np.zeros(n)
    for k in range(38):
        f = 1800 * 2 ** (g.random() * 2.2); d = 0.04 + 0.22 * g.random(); o = int(0.28 * g.random() ** 1.5 * SR)
        x = np.zeros(n); seg = np.sin(2 * np.pi * f * tt[:n - o]) * np.exp(-tt[:n - o] / d) * np.minimum(tt[:n - o] / 0.0005, 1)
        x[o:] = seg * (0.5 + 0.5 * g.random()); p = g.uniform(-1, 1)
        L += x * (1 - p) / 2; R += x * (1 + p) / 2
    burst = hp(g.normal(size=n), 3000) * np.exp(-tt / 0.05)
    bus.add(t, stereo=np.stack([L + burst * 0.6, R + burst * 0.6]), gain=gain * 0.16)
    HITS.append((round(t, 4), "shatter", ""))


def boom(bus, t, gain=1.0, f0=90.0, f1=34.0, dur=0.9, lead=0.45):
    """a sub drop with a reversed breath leading into it: the globe turning inside out"""
    n = int(dur * SR); tt = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-tt / (dur / 4))
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt / (dur / 2.5)) * np.minimum(tt / 0.004, 1)
    bus.add(t, np.tanh(1.4 * x) * gain * 0.55)
    swoosh(bus, t, lead, gain=0.55 * gain, lo=400, hi=6000, rise=True)
    HITS.append((round(t, 4), "boom", ""))


def rumble(bus, t0, t1, gain=1.0):
    """masonry falling: a deep rumble under a cascade of heavy, low thuds"""
    g = np.random.default_rng(2850); dur = t1 - t0 + 1.2; n = int(dur * SR); tt = np.arange(n) / SR
    env = np.minimum(tt / 0.08, 1) * np.exp(-np.maximum(tt - (t1 - t0), 0) / 0.5)
    x = lp(g.normal(size=n), 140, 4) * env * 1.6
    for k in range(22):
        o = int((t1 - t0) * g.random() ** 0.8 * SR); m = n - o; q = tt[:m]
        f = 48 + 30 * g.random()
        x[o:] += np.sin(2 * np.pi * np.cumsum(f * (1 + 0.6 * np.exp(-q / 0.02))) / SR) * np.exp(-q / 0.12) * (0.5 + 0.5 * g.random())
        x[o:] += bp(g.normal(size=m), 200, 900) * np.exp(-q / 0.03) * 0.3
    bus.add(t0, x * gain * 0.5, pan=0.1)
    HITS.append((round(t0, 4), "rumble", ""))


def rebuild_snd(bus, t0, t1, gain=1.0):
    """the stones fly back: a reversed swell and stone clicking into stone, rising in pitch as the wall closes"""
    g = np.random.default_rng(2900)
    swoosh(bus, t0 + 0.25, 0.4, gain=0.4 * gain, lo=200, hi=3000, rise=True)
    for k in range(26):
        u = (k + g.random()) / 26; tk = t0 + (t1 - t0) * u ** 0.9
        n = int(0.15 * SR); tt = np.arange(n) / SR; f = 700 + 900 * u + 200 * g.random()
        x = np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.025) + bp(g.normal(size=n), 1200, 4000) * np.exp(-tt / 0.006) * 0.8
        x += np.sin(2 * np.pi * 70 * tt) * np.exp(-tt / 0.05) * 0.5
        bus.add(tk, x * gain * 0.22 * (0.6 + 0.4 * u), pan=g.uniform(-0.6, 0.6))
    HITS.append((round(t0, 4), "rebuild", ""))


def echo_whale(bus, t, contour, dur, gain=1.0):
    """the projected whale's call, echoing off the stone of the square: the voice and its slapback reflections"""
    for d, a, p in ((0.0, 1.0, -0.2), (0.21, 0.42, 0.55), (0.43, 0.26, -0.6), (0.68, 0.15, 0.3), (0.97, 0.08, -0.1)):
        whale(bus, t + d, contour, dur, gain=gain * a, pan=p)


def crowd(bus, t, dur, gain=1.0):
    """a square full of people cheering softly: a chorus of open vowels, rising and falling, with applause in it"""
    g = np.random.default_rng(3450); n = int((dur + 1.5) * SR); tt = np.arange(n) / SR
    L, R = np.zeros(n), np.zeros(n)
    for k in range(18):                                                   # voices: noise through drifting formants
        f1 = 550 + 300 * g.random(); f2 = 1100 + 700 * g.random()
        src = g.normal(size=n) * (0.6 + 0.4 * np.sin(2 * np.pi * (0.7 + g.random()) * tt + g.random() * 6))
        v = resonator(src, f1, 90, 1.0) + resonator(src, f2, 130, 0.6)
        onset = 0.1 + 0.5 * g.random()
        e = np.clip((tt - onset) / 0.4, 0, 1) * np.exp(-np.maximum(tt - onset - 0.5, 0) / (0.9 + 0.8 * g.random()))
        p = g.uniform(-0.9, 0.9); L += v * e * (1 - p) / 2; R += v * e * (1 + p) / 2
    for k in range(int(26 * dur)):                                        # applause
        o = int(min(dur * g.random() ** 0.7, dur) * SR); m = min(int(0.03 * SR), n - o); q = np.arange(m) / SR
        c = bp(g.normal(size=m), 900, 5000) * np.exp(-q / 0.006) * (0.3 + 0.7 * g.random())
        p = g.uniform(-1, 1); L[o:o + m] += c * (1 - p); R[o:o + m] += c * (1 + p)
    bus.add(t, stereo=np.stack([L, R]), gain=gain * 0.05)
    HITS.append((round(t, 4), "crowd", ""))


def firework(bus, launch, burst, gain=1.0, pan=0.0, size=1.0):
    """a shell: the launch whistle climbing into its burst, the bang, and the crackle of the stars burning out"""
    g = np.random.default_rng(int(burst * 1000))
    n = int((burst - launch) * SR); tt = np.arange(n) / SR; u = tt / max(burst - launch, 1e-3)
    f = 700 + 2400 * u ** 0.8 + 40 * np.sin(2 * np.pi * 23 * tt)
    wh = np.sin(phase(f)) * (0.25 + 0.75 * u) * np.minimum((1 - u) / 0.04, 1) + hp(g.normal(size=n), 4000) * 0.25 * u
    bus.add(launch, wh * gain * 0.06, pan=pan * 0.5)
    n2 = int(2.0 * SR); tt2 = np.arange(n2) / SR
    bang = np.sin(2 * np.pi * np.cumsum(35 + 70 * np.exp(-tt2 / 0.03)) / SR) * np.exp(-tt2 / 0.35) * size
    bang += lp(g.normal(size=n2), 900) * np.exp(-tt2 / 0.12) * 0.9 + hp(g.normal(size=n2), 3000) * np.exp(-tt2 / 0.02) * 0.6
    bus.add(burst, np.tanh(1.2 * bang) * gain * 0.42, pan=pan)
    for k in range(int(110 * size)):                                     # crackle
        tk = burst + 0.35 + 0.9 * g.random() ** 1.3; m = int(0.004 * SR); q = np.arange(m) / SR
        c = bp(g.normal(size=m), 2500, 9000) * np.exp(-q / 0.0012)
        bus.add(tk, c * gain * (0.10 + 0.12 * g.random()), pan=float(np.clip(pan + g.uniform(-0.6, 0.6), -1, 1)))
    HITS.append((round(launch, 4), "launch", "")); HITS.append((round(burst, 4), "firework", ""))


def wind(bus, t0, t1, gain=1.0):
    """air rushing past: the camera's pull-back out of the square"""
    g = np.random.default_rng(3660); n = int((t1 - t0) * SR); tt = np.arange(n) / SR; u = tt / (t1 - t0)
    env = np.sin(np.pi * u) ** 1.5
    fc = 250 + 2600 * env
    L = lp_sweep(g.normal(size=n), fc) * env; R = lp_sweep(g.normal(size=n), fc * 1.1) * env
    bus.add(t0, stereo=np.stack([L, R]), gain=gain * 0.22)


# =====================================================================================================================
# the score
# =====================================================================================================================
CH = {"Dsus2": [50, 57, 62, 64, 69], "Dm9": [50, 57, 60, 64, 65, 69], "Bbmaj7": [46, 53, 57, 60, 62, 65], "Gm9": [43, 50, 53, 57, 58, 62],
      "A7sus4": [45, 52, 55, 62, 64], "A7": [45, 52, 55, 61, 64], "Dm": [50, 57, 62, 65, 69], "Bb": [46, 53, 58, 62, 65],
      "Gm": [43, 50, 55, 58, 62], "A": [45, 52, 57, 61, 64], "F": [41, 48, 53, 57, 60], "C": [48, 55, 60, 64, 67],
      "D": [38, 45, 50, 54, 57, 62, 66, 69]}
ROOT = {"Dsus2": 38, "Dm9": 38, "Bbmaj7": 34, "Gm9": 31, "A7sus4": 33, "A7": 33, "Dm": 38, "Bb": 34, "Gm": 31, "A": 33,
        "F": 29, "C": 36, "D": 38}


def sync():
    """the picture's own event times (audio/sync.py -> plan/sync.json); regenerated if missing"""
    p = os.path.join(PROJ, "plan", "sync.json")
    if not os.path.exists(p):
        import subprocess; subprocess.run([sys.executable, os.path.join(HERE, "sync.py")], check=True)
    return json.load(open(p))


def compose():
    dry, room, hall, side = Bus(), Bus(), Bus(), Bus()          # side: things the kick ducks
    ev = sync()
    # ---- 0: the editor ------------------------------------------------------------------------------------------
    for k, tk in enumerate([0.10, 0.17, 0.24, 0.33, 0.40]): key_click(room, tk, gain=0.9, pan=-0.15 + 0.07 * k)
    key_click(room, 0.5, heavy=True, gain=1.2)
    bell(hall, 0.5, hz(62), gain=0.6)                                   # D4, the film's first note
    pad(hall, 0.55, 2.2, [62, 69, 74, 76], gain=0.22, cutoff=2400, attack=1.4, release=1.6, voices=4, detune=8)   # air
    for k in range(26):                                                 # glints as the ripple passes
        tg = 0.6 + 1.9 * (k / 26) ** 1.2 + RNG.random() * 0.05
        droplet(hall, tg, RNG.choice([74, 76, 78, 81, 83, 86, 88]), gain=0.25 + 0.2 * RNG.random(), pan=RNG.uniform(-0.8, 0.8))
    # ---- 2.5: the deep ---------------------------------------------------------------------------------------------
    deep = [("Dm9", 2), ("Bbmaj7", 3), ("Gm9", 4), ("A7sus4", 5)]
    for name, b in deep:
        pad(hall, bar(b) - 0.1, 2.1 if b < 5 else 1.0, CH[name], gain=1.1, cutoff=1000, attack=0.9, release=1.6)
        sub(dry, bar(b), 1.98 if b < 5 else 1.0, ROOT[name] + 12, gain=0.2)
    pad(hall, bar(5) + 0.9, 1.1, CH["A7"], gain=0.85, cutoff=1000, attack=0.2, release=1.2)
    sub(dry, bar(5) + 1.0, 0.95, 45, gain=0.2)
    hits = np.array(ev["rain_hits"])                                    # the rain: one drop for each line that lands
    pick = hits[np.linspace(0, len(hits) - 1, min(len(hits), 120)).astype(int)]
    for k, tr in enumerate(pick):
        plip(hall, tr, int(RNG.choice([62, 64, 65, 69, 72, 74, 76, 77, 81, 84])), gain=0.9 - 0.4 * k / len(pick), pan=RNG.uniform(-0.9, 0.9))
    dens = np.histogram(hits, bins=np.arange(2.5, 4.6, 0.02))[0].astype(float)  # and the hiss of it all on the water
    n = int(2.2 * SR); tt = np.arange(n) / SR
    env = np.interp(2.5 + tt, np.arange(2.5, 4.58, 0.02) + 0.01, dens / max(dens.max(), 1)) ** 0.7
    hall.add(2.5, stereo=np.stack([hp(RNG.normal(size=n), 3000), hp(RNG.normal(size=n), 3000)]) * env[None], gain=0.05)
    HITS.append((ev["rain_peak"], "rain", "peak"))
    swoosh(hall, 3.6, 1.2, gain=0.6, lo=150, hi=1600, rise=True)        # the swell forms
    swoosh(room, ev["eye_in"] + 0.55, 0.9, gain=0.45, lo=150, hi=1400, rise=True)   # the push into the eye: a swell
    pad(room, ev["eye_in"] + 0.35, 1.0, [86, 88, 93], gain=0.12, cutoff=5000, attack=0.5, release=0.8, voices=3, detune=6)
    surge(hall, ev["lunge"], 1.3, gain=1.0, pan=0.2); scatter(hall, ev["lunge"] - 0.05, gain=1.0)   # the lunge
    HITS.append((ev["lunge"], "lunge", ""))
    whale(hall, 4.5, lambda u: 50 + 7 * np.sin(np.pi * u) ** 1.5 - 2 * u, 2.4, gain=0.7, pan=-0.2)
    whale(hall, 5.7, lambda u: 57 + 5 * u - 3 * u ** 2, 0.8, gain=0.5, pan=0.3)
    whale(hall, 6.5, lambda u: 45 + 12 * u ** 0.6 - 4 * u ** 3, 2.0, gain=0.8, pan=0.25)
    whale(hall, 8.5, lambda u: 52 + 5 * np.sin(2 * np.pi * u) - 2 * u, 1.6, gain=0.7, pan=-0.3)
    swoosh(hall, 5.6, 0.7, gain=0.5, lo=200, hi=2500, rise=True, pan=0.5)   # the manta's wing
    for k in range(70):                                                 # bubbles
        tb = 2.9 + RNG.random() * 7.4
        bubble(hall, tb, 280 + 700 * RNG.random(), gain=0.35 + 0.4 * RNG.random(), pan=RNG.uniform(-0.9, 0.9))
    riser(hall, ev["splash"], 1.25, gain=0.9, m0=45, m1=69)              # the run to the surface
    splash(hall, ev["splash"], gain=1.3, size=1.4)                       # the breach
    for k in range(40):                                                  # the spray falling back
        droplet(hall, ev["splash"] + 0.25 + 0.9 * RNG.random() ** 0.8, RNG.choice([74, 77, 81, 86, 89]), gain=0.35, pan=RNG.uniform(-1, 1))
    # ---- 10.5: the menagerie ---------------------------------------------------------------------------------------
    cymbal(hall, 10.5, gain=0.45)
    men = [("Dm", 6, 0), ("Bb", 7, 0), ("Gm", 8, 0), ("A", 8, 1.0)]
    for name, b, off in men:
        d = 2.0 if off == 0 and b < 8 else 1.0
        tones = sorted(CH[name][1:]) + [CH[name][1] + 12, CH[name][2] + 12]
        pat = [0, 2, 4, 1, 3, 5, 2, 4]                                   # a rolling up-and-down figure
        for s in range(int(d / 0.125)):
            tt_ = bar(b) + off + s * 0.125
            m = tones[pat[s % 8] % len(tones)] + (12 if (s // 8) % 2 else 0)
            pluck(room, tt_, m, gain=1.05 if s % 4 == 0 else 0.75, dur=0.7, bright=1.4, pan=0.5 * np.sin(s * 0.9))
            pluck(hall, tt_ + 0.375, m, gain=0.18, dur=0.5, pan=-0.6 * np.sin(s * 0.9))   # dotted-eighth echo
        pluck(room, bar(b) + off, ROOT[name] + 12, gain=0.9, dur=1.6, bright=0.6, body=0.6)
        pad(hall, bar(b) + off, d, CH[name], gain=0.4, cutoff=1300, attack=0.3, release=0.9)
    for th, leg in ev["hooves"]: hoof(room, th, gain=1.0, pan={"NH": -0.25, "FH": -0.1, "NF": 0.1, "FF": 0.25}[leg])
    for k, mo in enumerate(ev["morphs"]):                                # a sound for every morph
        tm = mo["t"]
        swoosh(hall, tm, mo["flight"] + 0.02, gain=0.75, lo=500, hi=7000, pan=(-1) ** k * 0.4)
        mallet(hall, tm, [81, 77, 86, 79, 81][k], gain=0.9, pan=(-1) ** k * 0.3)
        HITS.append((tm, "morph", ["horse", "tiger", "hummingbird", "koi", "stag"][k]))
    for s in range(8): hat(room, 15.5 + s * 0.125, gain=0.25 + 0.08 * s, pan=0.3)
    riser(hall, 16.5, 1.0, gain=1.0, m0=57, m1=81)
    # ---- 16.5: abstraction, the drop ------------------------------------------------------------------------------------
    drop = [("Dm", 9), ("Bb", 10), ("Gm", 11)]
    for name, b in drop:
        for k in range(4):
            tb = bar(b) + k * BEAT
            if not (b == 11 and k == 3):
                kick(dry, tb, gain=1.35)
            if k in (1, 3): snare(room, tb, gain=1.1 if not (b == 11 and k == 3) else 0.0)
            hat(room, tb + 0.25, gain=0.5, open_=(k == 3), pan=0.25)
            for q in (0.125, 0.375): hat(room, tb + q, gain=0.18, pan=-0.25)
        root = ROOT[name] if name != "Gm" else 31
        for e in range(16):                                              # sub bass in eighths, ducked by the kick
            sub(side, bar(b) + e * 0.125 * 2 * 0.5 + (0 if e < 8 else 0), 0.11, root + (12 if e % 4 == 2 else 0), gain=0.75, saw=0.3)
        for k in range(4): supersaw(side, bar(b) + k * BEAT + 0.25, 0.22, CH[name][1:], gain=2.2, cutoff=2400 + 600 * k)
        tones = sorted(CH[name][1:])
        for s in range(16):
            m = tones[[0, 2, 4, 2, 1, 3, 4, 3][s % 8] % len(tones)] + 12
            pluck(room, bar(b) + s * 0.125, m, gain=0.35, dur=0.35, bright=2.0, pan=0.4 * np.cos(s))
    cymbal(dry, bar(9), gain=0.8); HITS.append((bar(9), "drop", "B3"))
    shatter_snd(hall, ev["drop"], gain=1.0)                              # the stag breaks
    swoosh(hall, ev["wind"][1], ev["wind"][1] - ev["wind"][0], gain=0.45, lo=300, hi=5000)   # rivers wound onto the globe
    boom(dry, ev["evert"], gain=1.0)                                     # inside out
    swoosh(hall, ev["unroll"][1], 0.45, gain=0.35, lo=500, hi=6000, rise=False, pan=-0.3)
    swoosh(hall, ev["roll"][1], 0.45, gain=0.35, lo=400, hi=6000, pan=0.3)
    kick(dry, bar(11) + 1.25, gain=0.6); kick(dry, bar(11) + 1.375, gain=0.5)
    riser(hall, 22.5, 1.0, gain=1.1, m0=50, m1=86)
    cymbal(hall, 22.5, gain=0.4, swell=1.0)
    # ---- 22.5: the cathedral -----------------------------------------------------------------------------------------
    cat = [("Dm", 12), ("Bb", 13), ("F", 14), ("C", 15), ("Gm", 16)]
    for name, b in cat:
        organ(hall, bar(b), 1.95, CH[name] + [ROOT[name]], gain=1.0 + 0.2 * (b - 12))
    organ(hall, bar(17), 0.95, CH["Bb"] + [34], gain=1.6); organ(hall, bar(17) + 1.0, 0.95, CH["A7"] + [33], gain=1.7)
    melody = [(12, 0, 1.5, 74), (12, 1.5, 0.5, 76), (13, 0, 1.0, 77), (13, 1.0, 1.0, 74), (14, 0, 1.5, 72), (14, 1.5, 0.5, 69),
              (15, 0, 1.0, 67), (15, 1.0, 1.0, 76), (16, 0, 1.5, 74), (16, 1.5, 0.5, 70), (17, 0, 1.0, 77), (17, 1.0, 1.0, 76)]
    for b, off, d, m in melody:
        organ(hall, bar(b) + off, d - 0.04, [m], gain=0.9 + 0.08 * (b - 12), stops=[(1.0, 1.0), (2.0, 0.5), (4.0, 0.3)], chiff=0.8)
    timpani(hall, 22.5, 38, gain=1.0)
    echo_whale(hall, ev["projected_whale"][0], lambda u: 50 + 7 * np.sin(np.pi * u) ** 1.4 - 3 * u, 1.05, gain=0.55)
    HITS.append((ev["projected_whale"][0], "whale", "projected"))
    rumble(hall, ev["stones_fall"][0], ev["stones_fall"][1], gain=1.1)
    rebuild_snd(hall, ev["stones_rebuild"][0], ev["stones_rebuild"][1], gain=1.0)
    for b in range(14, 18):                                              # synth bass pulses in eighths from bar 14
        name = {14: "F", 15: "C", 16: "Gm", 17: "Bb"}[b]
        for e in range(16):
            r = ROOT[name] if not (b == 17 and e >= 8) else 33
            sub(side, bar(b) + e * 0.125, 0.1, r + 12, gain=0.32 + 0.04 * (b - 14), saw=0.6)
        for k in (0, 2): kick(dry, bar(b) + k * BEAT, gain=0.55 + 0.1 * (b - 14))
    for b in (16, 17):
        name = "Gm" if b == 16 else "Bb"
        choir(hall, bar(b), 1.95 if b == 16 else 0.98, [m + 12 for m in CH[name][2:]], gain=0.9 + 0.3 * (b - 16), vowel="a")
    choir(hall, bar(17) + 1.0, 0.98, [m + 12 for m in CH["A7"][2:]], gain=1.3, vowel="a")
    for k in range(8): timpani(hall, bar(17) + 1.0 + k * 0.125, 33, gain=0.25 + 0.08 * k)   # a roll into the finale
    for k in range(12): snare(room, bar(17) + 0.5 + k * 0.125, gain=0.15 + 0.05 * k, pan=0.1)
    cymbal(hall, bar(18), gain=0.9, swell=1.5)
    # ---- 34.5: the finale, D major --------------------------------------------------------------------------------------
    D = CH["D"]
    organ(hall, bar(18), 2.15, D + [26, 74, 78, 81], gain=2.8, stops=ORGAN_STOPS + [(0.25, 0.4)])
    choir(hall, bar(18), 2.0, [66, 69, 74, 78, 81], gain=1.9, vowel="a", attack=0.15, release=1.6)
    timpani(hall, bar(18), 38, gain=0.8); cymbal(hall, bar(18), gain=1.0); kick(dry, bar(18), gain=1.0)
    sub(dry, bar(18), 2.0, 38, gain=0.5, saw=0.3)
    for k in (1, 2, 3): kick(dry, bar(18) + k * BEAT, gain=0.6); timpani(hall, bar(18) + k * BEAT, 45 if k % 2 else 38, gain=0.35)
    for k in range(16):
        m = [74, 78, 81, 86][k % 4] + (0 if k < 8 else 12)
        pluck(hall, bar(18) + k * 0.125, m, gain=0.4, dur=0.6, bright=2.0, pan=0.6 * np.sin(k))
    HITS.append((bar(18), "finale", "D major"))
    crowd(hall, ev["finale"] + 0.1, 2.0, gain=1.0)
    for k, fw in enumerate(ev["fireworks"]):
        firework(hall, fw["launch"], fw["burst"], gain=0.9, pan=[0.25, -0.45, 0.6, 0.0][k % 4], size=fw["radius"] / 40.0)
    # ---- 36.5: the return ------------------------------------------------------------------------------------------
    p0, p1 = ev["return_peel"]
    for k in range(24):                                                  # lines peel off the stone: a falling glissando
        tg = p0 + (p1 - p0) * k / 23
        pluck(hall, tg, [93, 90, 86, 81, 78, 74][k % 6] - 12 * (k // 12), gain=0.2 * (1 - k / 30), dur=0.8, bright=1.5, pan=np.sin(k * 0.7) * 0.7)
    wind(hall, 36.6, 38.4, gain=1.0)                                     # the pull-back out of the square
    pad(hall, 36.3, 2.2, [50, 57, 62, 66, 69], gain=0.22, cutoff=1600, attack=0.4, release=1.5)
    choir(hall, 36.4, 1.6, [62, 66, 69], gain=0.16, vowel="o", attack=0.3, release=1.4)
    off = np.array(ev["return_offscreen"])                               # the codebase lands out of frame: a soft patter
    for tl in off[np.linspace(0, len(off) - 1, min(len(off), 40)).astype(int)]:
        key_click(room, tl, gain=0.08 + 0.06 * RNG.random(), pan=RNG.uniform(-1, 1))
    for r in ev["return_rows"]:                                          # every row of the page lands with a key click
        g_ = 0.15 + 0.15 * min(r["glyphs"] / 80.0, 1.0)
        key_click(room, r["t"], gain=g_, pan=-0.5 + r["row"] / 91.0)
    if ev["return_caret"]: key_click(room, ev["return_caret"] + 0.05, gain=0.25, pan=-0.45)   # run(), swallowed
    hush = 1 - 0.45 * np.clip(np.interp(np.arange(N) / SR, [ev["eye_in"], ev["eye_in"] + 0.3, ev["eye_out"] - 0.35, ev["eye_out"]],
                                         [0, 1, 1, 0]), 0, 1)
    hall.x *= hush[None]                                                 # inside the eye the sea goes quiet
    return dry, room, hall, side


def sidechain(side):
    """duck the side bus after every kick (the pump of the drop and of the cathedral's bass)"""
    g = np.ones(N); tt = np.arange(int(0.3 * SR)) / SR; duck = 1 - 0.85 * np.exp(-tt / 0.09) * np.minimum(tt / 0.004, 1)
    for t, kind, _ in HITS:
        if kind == "kick":
            i = int(t * SR); n = min(len(duck), N - i); g[i:i + n] = np.minimum(g[i:i + n], duck[:n])
    return side.x * g[None]


# ---- loudness: ITU-R BS.1770 / EBU R128 ---------------------------------------------------------------------------------
def k_weight(x):
    sos1 = signal.iirfilter(2, 1500 / (SR / 2), btype="highpass", ftype="butter", output="sos")
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]; a1 = [1.0, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]; a2 = [1.0, -1.99004745483398, 0.99007225036621]
    return signal.lfilter(b2, a2, signal.lfilter(b1, a1, x))


def lufs(x):
    y = np.stack([k_weight(c) for c in x]); blk, hop = int(0.4 * SR), int(0.1 * SR)
    ms = np.array([(y[:, i:i + blk] ** 2).mean(1).sum() for i in range(0, y.shape[1] - blk, hop)])
    l = -0.691 + 10 * np.log10(np.maximum(ms, 1e-12)); g = ms[l > -70]
    if not len(g): return -70.0
    rel = -0.691 + 10 * np.log10(g.mean()) - 10; g2 = ms[(l > -70) & (l > rel)]
    return -0.691 + 10 * np.log10(g2.mean())


def true_peak(x):
    return 20 * np.log10(max(np.abs(signal.resample_poly(c, 4, 1)).max() for c in x))


def limiter(x, ceiling_db=-1.3, look=0.004, hold=0.03):
    """lookahead peak limiter driven by the 4x-oversampled peak, so inter-sample peaks are caught: the gain needed at
    every sample is held over the lookahead and a short hold, then smoothed (the smoothing never lets a peak through)"""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    pk = np.max([np.abs(signal.resample_poly(c, 4, 1))[:4 * x.shape[1]].reshape(-1, 4).max(1) for c in x], 0)
    need = np.minimum(1.0, db(ceiling_db) / np.maximum(pk, 1e-9))
    la, hd = int(look * SR), int(hold * SR)
    g = minimum_filter1d(need, 2 * (la + hd) + 1)
    g = uniform_filter1d(g, 2 * la + 1)
    return x * np.minimum(g, minimum_filter1d(need, 2 * la + 1))[None]


def master(dry, room, hall, side):
    room_ir, hall_ir = reverb_ir(0.6, predelay=0.006, damp=7000, seed=5), reverb_ir(4.2, predelay=0.03, damp=5200, seed=6)
    sc = sidechain(side)
    mix = dry.x + sc + room.x * 0.85 + hall.x * 0.6
    mix = mix + 0.18 * convolve(room.x + sc * 0.3 + dry.x * 0.05, room_ir) + 0.34 * convolve(hall.x + sc * 0.15 + room.x * 0.15, hall_ir)
    mix = hp(mix, 31, 4)                                                  # nothing below the pedal's D: a clean floor
    mix[:, -int(0.3 * SR):] *= np.linspace(1, 0, int(0.3 * SR))[None] ** 2   # the room settles before the loop
    for _ in range(4):                                                    # normalise, limit, measure, repeat
        mix = mix * db(-14.0 - lufs(mix)); mix = limiter(mix, -1.4)
    return mix


def write_wav(path, x):
    y = np.clip(x, -1, 1); y = (y.T * (2 ** 23 - 1)).astype(np.int32)
    b = np.zeros((y.shape[0], 2, 3), np.uint8); v = y.view(np.uint32)
    for k in range(3): b[..., k] = (v >> (8 * k)) & 0xFF
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR); w.writeframes(b.tobytes())


def envelopes(dry, room, hall, side, mix):
    """per-frame energy curves for the picture, 0..1: overall, low (kick, sub, pedal), mid, high (clicks, hats, glints)"""
    fps = TL.FPS; hop = SR // fps; nf = TL.NFRAMES; mono = mix.mean(0)
    def rms(x):
        x = x[:nf * hop].reshape(nf, hop); r = np.sqrt((x ** 2).mean(1)); return r / max(r.max(), 1e-9)
    return dict(overall=rms(mono), low=rms(lp(mono, 160, 4)), mid=rms(bp(mono, 300, 3000, 2)), high=rms(hp(mono, 5000, 4)))


def main():
    dry, room, hall, side = compose()
    mix = master(dry, room, hall, side)
    out = os.path.join(HERE, "score.wav"); write_wav(out, mix)
    L, tp = lufs(mix), true_peak(mix)
    print("wrote %s  %.2f LUFS integrated, true peak %.2f dBTP" % (out, L, tp))
    for a_, b_, nm in [(0, 2.5, "editor"), (2.5, 10.5, "deep"), (10.5, 16.5, "menagerie"), (16.5, 22.5, "abstraction"),
                       (22.5, 30.5, "cathedral a"), (30.5, 34.5, "cathedral b"), (34.5, 36.5, "finale"), (36.5, 38.5, "return a"), (38.5, 40, "return b")]:
        seg = mix[:, int(a_ * SR):int(b_ * SR)]; print("  %-12s %6.1f LUFS" % (nm, lufs(seg)))
    e, grid = TL.export()
    env = envelopes(dry, room, hall, side, mix)
    beats = dict(bpm=TL.BPM, beat=TL.BEAT, bar=TL.BAR, first_downbeat=TL.T0, fps=TL.FPS, beats=grid,
                 hits=[dict(time=t, frame=int(round(t * TL.FPS)), kind=k, detail=d) for t, k, d in sorted(HITS)],
                 chords=[dict(bar=b, time=bar(b), chord=c) for b, c in [(1, "Dsus2"), (2, "Dm9"), (3, "Bbmaj7"), (4, "Gm9"), (5, "A7sus4/A7"),
                         (6, "Dm"), (7, "Bb"), (8, "Gm/A"), (9, "Dm"), (10, "Bb"), (11, "Gm"), (12, "Dm"), (13, "Bb"), (14, "F"),
                         (15, "C"), (16, "Gm"), (17, "Bb/A7"), (18, "D"), (19, "D"), (20, "D")]],
                 energy={k: [round(float(v), 4) for v in vals] for k, vals in env.items()},
                 loudness=dict(integrated_lufs=round(L, 2), true_peak_dbtp=round(tp, 2)))
    json.dump(beats, open(os.path.join(PROJ, "plan", "beats.json"), "w"), indent=0)
    print("wrote plan/beats.json (%d hits) and plan/edit.json" % len(HITS))


if __name__ == "__main__":
    main()
