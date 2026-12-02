"""score.py -- five seconds of sound for the look test, synthesised in numpy and nothing else.

  cold wind      noise through slowly wandering resonant band-passes, in gusts, wide in the stereo field, with a thin
                 whistle riding the strongest gust
  water          soft laps against the hull of the shore: low-passed noise swells with slow attacks, and a few small
                 drops of sound (decaying sine chirps) near the lens while we skim
  the pad        a deep warm chord (D, A, D, F#, A, E), detuned sawtooths under a low-pass that opens as we rise
  the chime      a high shimmer of bell partials climbing a D major pentatonic as the corona blooms, each struck
                 note echoed an octave up
  the ice        far off at 1.5 s, the fjord's ice creaks: a stick-slip groan sliding down in pitch, then the long
                 dispersive 'pew' that frozen water sings when it cracks
Everything goes through one convolution reverb (an impulse response of decaying stereo noise), then is set to
-14 LUFS integrated (ITU-R BS.1770: K-weighting, 400 ms blocks, gating) with true peak at or under -1 dBTP (measured
four times oversampled, held there by a look-ahead limiter).
"""
import os, wave
import numpy as np
from scipy import signal

SR, DUR = 48000, 5.0
N = int(SR * DUR)
T = np.arange(N) / SR
RNG = np.random.default_rng(2026)


def hz(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)


def env(t0, a, d, sustain=0.0, length=None):
    """an attack-decay envelope starting at t0 (seconds)"""
    x = T - t0; e = np.where(x < 0, 0, np.where(x < a, x / max(a, 1e-4), np.exp(-(x - a) / d) * (1 - sustain) + sustain))
    if length is not None: e *= np.clip((t0 + length - T) / 0.2, 0, 1)
    return e


def bandnoise(lo, hi, n=N, order=2, rng=RNG):
    b, a = signal.butter(order, [lo / (SR / 2), hi / (SR / 2)], "band")
    return signal.lfilter(b, a, rng.standard_normal(n))


def wind():
    out = np.zeros((2, N))
    gust = 0.55 + 0.45 * np.interp(T, np.linspace(0, DUR, 9), RNG.random(9))
    gust = signal.fftconvolve(gust, np.hanning(SR // 2) / (SR / 4), "same")
    for ch in range(2):
        x = np.zeros(N)
        for k, (lo, hi) in enumerate(((180, 700), (500, 1600), (1200, 3600))):
            # a band-pass whose centre wanders: filter in blocks with a moving centre
            src = RNG.standard_normal(N); y = np.zeros(N); blk = 2400
            for i in range(0, N, blk):
                c = (lo + hi) / 2 * (1 + 0.35 * np.sin(2 * np.pi * (0.13 + 0.07 * k) * i / SR + ch + k))
                bw = (hi - lo) * 0.5
                b, a = signal.butter(2, [max(c - bw / 2, 40) / (SR / 2), min(c + bw / 2, 20000) / (SR / 2)], "band")
                seg = src[max(i - 2000, 0):i + blk]
                y[i:i + blk] = signal.lfilter(b, a, seg)[-len(y[i:i + blk]):]
            x += y * (0.6, 0.35, 0.12)[k]
        out[ch] = x * gust * (0.85 + 0.3 * ch)
    whistle = bandnoise(1350, 1420, order=3) * env(1.8, 0.8, 1.2) * 0.9
    out += np.stack([whistle * 0.6, whistle])
    return out * 0.20


def water():
    out = np.zeros((2, N))
    for k in range(9):
        t0 = 0.05 + k * 0.48 + 0.2 * RNG.random()
        lap = bandnoise(120, 520, order=2) * env(t0, 0.18, 0.35) * (1.0 - 0.6 * min(t0 / 4.0, 1))
        pan = 0.5 + 0.35 * (RNG.random() - 0.5)
        out += np.stack([lap * (1 - pan), lap * pan]) * 1.6
    for k in range(14):                                         # small drops while we skim the surface
        t0 = 0.1 + 2.4 * RNG.random(); f0 = 700 + 900 * RNG.random()
        x = T - t0; m = x >= 0
        drop = np.zeros(N); drop[m] = np.sin(2 * np.pi * (f0 * x[m] + 900 * x[m] ** 2)) * np.exp(-x[m] / 0.035)
        pan = RNG.random(); out += np.stack([drop * (1 - pan), drop * pan]) * 0.09
    return out * 0.5


def pad():
    notes = [38, 45, 50, 54, 57, 64]                           # D2 A2 D3 F#3 A3 E4
    x = np.zeros((2, N))
    for i, m in enumerate(notes):
        for ch in range(2):
            for det in (-0.08, 0.0, 0.07):
                f = hz(m + det + 0.02 * ch)
                ph = 2 * np.pi * RNG.random()
                saw = 2 * ((f * T + ph / (2 * np.pi)) % 1.0) - 1
                x[ch] += saw * (0.9 if i < 2 else 0.55) / 3
    # the filter opens as we rise and the corona blooms
    cutoff = 280 + 2200 * np.clip((T - 0.5) / 4.0, 0, 1) ** 1.6
    y = np.zeros_like(x); blk = 1200
    for ch in range(2):
        zi = None
        for i in range(0, N, blk):
            b, a = signal.butter(2, cutoff[i] / (SR / 2))
            if zi is None: zi = signal.lfilter_zi(b, a) * 0
            y[ch, i:i + blk], zi = signal.lfilter(b, a, x[ch, i:i + blk], zi=zi)
    swell = np.clip(T / 1.6, 0, 1) ** 1.5 * (0.75 + 0.25 * np.clip((T - 2.5) / 2.0, 0, 1))
    return y * swell * 0.16


def chime():
    scale = [86, 88, 90, 93, 95, 98, 100, 102, 105]             # D6 E6 F#6 A6 B6 D7 E7 F#7 A7
    out = np.zeros((2, N))
    times = 2.15 + 2.6 * (np.linspace(0, 1, len(scale)) ** 1.35)
    for k, (t0, m) in enumerate(zip(times, scale)):
        for oct_, g, dly in ((0, 1.0, 0.0), (12, 0.35, 0.11)):
            f = hz(m + oct_); x = T - t0 - dly; mm = x >= 0
            s = np.zeros(N)
            for ratio, amp, dec in ((1.0, 1.0, 1.4), (2.76, 0.45, 0.6), (5.40, 0.25, 0.3), (8.93, 0.12, 0.15)):
                s[mm] += amp * np.sin(2 * np.pi * f * ratio * x[mm] + k) * np.exp(-x[mm] / dec)
            s[mm] *= np.clip(x[mm] / 0.004, 0, 1)
            pan = 0.2 + 0.6 * (k % 3) / 2
            out += np.stack([s * (1 - pan), s * pan]) * g * (0.5 + 0.5 * k / len(scale))
    shimmer = bandnoise(6000, 11000) * np.clip((T - 2.5) / 2.0, 0, 1) ** 2 * 0.25
    out += np.stack([shimmer, np.roll(shimmer, 311)])
    return out * 0.10


def ice():
    out = np.zeros((2, N))
    # the creak: stick-slip pulses through a resonance sliding down in pitch
    t0, L = 1.45, 0.75
    x = T - t0; m = (x >= 0) & (x < L)
    rate = 38 - 20 * np.clip(x / L, 0, 1)
    phase = np.cumsum(np.where(m, rate, 0)) / SR
    pulses = np.where(m & (np.diff(np.floor(phase), prepend=0) > 0), 1.0, 0.0) * (0.6 + 0.4 * RNG.random(N))
    groan = np.zeros(N); f = 210 - 120 * np.clip(x / L, 0, 1)
    blk = 600; zi = np.zeros(2)
    for i in range(0, N, blk):
        r = 0.995; w = 2 * np.pi * f[i] / SR
        b, a = [1 - r], [1, -2 * r * np.cos(w), r * r]
        groan[i:i + blk], zi = signal.lfilter(b, a, pulses[i:i + blk], zi=zi)
    groan *= np.clip(x / 0.05, 0, 1) * np.clip((L - x) / 0.2, 0, 1) * m
    # the song of the ice: a dispersive chirp falling from high to low
    x2 = T - 2.05; m2 = x2 >= 0
    pew = np.zeros(N)
    pew[m2] = np.sin(2 * np.pi * (2400 * x2[m2] - 2600 * x2[m2] ** 2 / (1 + 4 * x2[m2]))) * np.exp(-x2[m2] / 0.3)
    b, a = signal.butter(2, [150 / (SR / 2), 3000 / (SR / 2)], "band"); pew = signal.lfilter(b, a, pew)
    out += np.stack([groan * 0.8, groan]) * 2.5 + np.stack([pew, pew * 0.7]) * 0.05
    return out * 0.6


def reverb(x, seconds=2.4, mix=0.32):
    n = int(SR * seconds); t = np.arange(n) / SR
    ir = RNG.standard_normal((2, n)) * np.exp(-t / (seconds / 6.9))[None]
    b, a = signal.butter(1, 6000 / (SR / 2)); ir = signal.lfilter(b, a, ir)
    ir /= np.sqrt((ir ** 2).sum(1, keepdims=True))
    wet = np.stack([signal.fftconvolve(x[c], ir[c])[:N] for c in range(2)])
    return x * (1 - mix) + wet * mix * 2.0


def k_weight(x):
    """ITU-R BS.1770 K-weighting at 48 kHz (pre-filter shelf and RLB high-pass)"""
    b1, a1 = [1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585]
    b2, a2 = [1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621]
    return signal.lfilter(b2, a2, signal.lfilter(b1, a1, x, axis=-1), axis=-1)


def lufs(x):
    y = k_weight(x); blk, hop = int(0.4 * SR), int(0.1 * SR)
    z = np.array([(y[:, i:i + blk] ** 2).mean(1).sum() for i in range(0, y.shape[1] - blk + 1, hop)])
    l = -0.691 + 10 * np.log10(np.maximum(z, 1e-12))
    g = z[l > -70]; lg = -0.691 + 10 * np.log10(g.mean())
    g2 = z[(l > -70) & (l > lg - 10)]
    return -0.691 + 10 * np.log10(g2.mean())


def true_peak(x):
    return 20 * np.log10(np.abs(signal.resample_poly(x, 4, 1, axis=-1)).max() + 1e-12)


def limit(x, ceiling_db=-1.3):
    """look-ahead peak limiter on the 4x oversampled signal's envelope"""
    c = 10 ** (ceiling_db / 20)
    up = np.abs(signal.resample_poly(x, 4, 1, axis=-1)).max(0)
    pk = up.reshape(-1, 4).max(1)[:x.shape[1]]
    look = int(0.005 * SR)
    pk = np.lib.stride_tricks.sliding_window_view(np.pad(pk, (0, look), mode="edge"), look + 1).max(1)   # look ahead
    gain = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    gain = np.minimum(gain, np.convolve(gain, np.ones(look) / look, "same"))
    return x * gain[None]


def render():
    mix = wind() + water() + pad() + chime() + ice()
    mix = reverb(mix)
    fade = np.clip(T / 0.06, 0, 1) * np.clip((DUR - T) / 0.25, 0, 1)
    mix *= fade[None]
    for _ in range(4):                                         # loudness to -14 LUFS, peaks held under -1 dBTP
        mix *= 10 ** ((-14.0 - lufs(mix)) / 20)
        if true_peak(mix) > -1.05: mix = limit(mix)
    return mix


def write(path):
    x = render()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pcm = (np.clip(x, -1, 1) * 8388607).astype(np.int32).T
    raw = np.zeros((pcm.shape[0], 2, 3), np.uint8)
    for k in range(3): raw[..., k] = (pcm >> (8 * k)) & 0xFF
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR); w.writeframes(raw.tobytes())
    print("score: %s  %.2f LUFS  %.2f dBTP" % (path, lufs(x), true_peak(x)))
    return path


if __name__ == "__main__":
    write(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work", "score.wav"))
