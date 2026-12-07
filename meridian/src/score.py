"""score.py -- sixty seconds of sound for MERIDIAN, synthesised in numpy and nothing else.

One theme (D, F#, A, E, then down to B and up to D: a rising sixth and a fall) is passed from instrument to instrument
as the camera passes from world to world, and every hero event has its sound on the frame the picture shows it.

  0 -  7  GLACIER   glass harmonica (sine partials, slow bowed attack, beating) over a cold low air; drips;
                    the sunrise a rising shimmer
  7 - 14  VOLCANO   deep brass swelling on D and A, taiko as the wave strikes the lava, the hiss of steam, surf
 14 - 21  TERRACES  bamboo flute (breathy sine with vibrato) playing the theme over monsoon rain, rising as the sun
                    breaks through; a distant train
 21 - 28  SALT      a solo voice (a sawtooth through vowel formants), the flamingos' wings and splashes
 28 - 35  CANYON    hand drum and wind in the slot; trickling sand; the rush up is a rising whoosh into a bright chord
 35 - 43  KELP      underwater rumble, a whale-like cello (portamento) as the shark passes, bubbles
 43 - 51  CITY      a pulsing synth at 120 bpm, rain, neon hum at the sign, the train, the dive and the climb
 51 - 60  SPACE     full choir on D major, swelling at the dawn; the fall; and the glass harmonica again, resolving
                    into the first second so the film loops in sound as it does in picture
Everything goes through one circular convolution reverb (its tail wraps round to the start, so the loop is seamless),
and the mix is set to -14 LUFS integrated (BS.1770) with true peak held under -1 dBTP by a look-ahead limiter.
"""
import os, wave, json, math
import numpy as np
from scipy import signal

SR = 48000
DUR = 60.0
N = int(SR * DUR)
T = np.arange(N) / SR
RNG = np.random.default_rng(2026)
SYNC = dict(glacier_macro=2.05, sunrise=2.6, mouth=6.8, wave_macro=8.9, strike=11.9, terrace_macro=16.2, sun_break=17.4,
            salt_macro=22.5, flamingos=24.4, canyon_macro=30.5, rush=33.2, sky=34.9, kelp_macro=37.0, shark=39.8,
            bubbles=40.6, sign=45.5, dive=46.8, train=47.6, climb=48.4, clouds=50.8, aurora=53.0, dawn=56.0, fall=56.6,
            home=59.97)
THEME = [62, 66, 69, 64, 59, 62]                  # D F# A E B D


def hz(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)


def seg(t0, dur):
    i0 = max(int(t0 * SR), 0); i1 = min(int((t0 + dur) * SR), N)
    return i0, i1, (np.arange(i0, i1) / SR) - t0


def add(out, i0, i1, x, p=0.0):
    """mix a mono segment into the stereo bed at pan p (-1 .. 1), wrapping round the loop"""
    g = np.array([math.cos((p + 1) * math.pi / 4), math.sin((p + 1) * math.pi / 4)]) * math.sqrt(2)
    idx = np.arange(i0, i1) % N
    out[0, idx] += x * g[0]; out[1, idx] += x * g[1]


def window(a, b, fa=0.5, fb=0.5):
    w = np.clip((T - a + fa) / fa, 0, 1) * np.clip((b + fb - T) / fb, 0, 1)
    return w * w * (3 - 2 * w)


def noise(lo, hi, n=N, order=2):
    b, a = signal.butter(order, [lo / (SR / 2), hi / (SR / 2)], "band")
    return signal.lfilter(b, a, RNG.standard_normal(n))


def adsr(x, a, r, dur):
    return np.clip(x / max(a, 1e-4), 0, 1) * np.clip((dur - x) / max(r, 1e-4), 0, 1)


# ---- instruments ---------------------------------------------------------------------------------------------------
def harmonica(out, t0, m, dur, amp, p=0.0):
    """glass harmonica: a wet rim bowed into a nearly pure tone, slow attack, slight beating"""
    i0, i1, x = seg(t0, dur + 1.5)
    f = hz(m)
    s = np.sin(2 * np.pi * f * x + 0.002 * np.sin(2 * np.pi * 5 * x)) + 0.25 * np.sin(2 * np.pi * f * 2.001 * x) \
        + 0.08 * np.sin(2 * np.pi * f * 3.003 * x) + 0.3 * np.sin(2 * np.pi * (f + 1.3) * x)
    e = np.clip(x / 0.35, 0, 1) ** 2 * np.where(x < dur, 1.0, np.exp(-(x - dur) / 0.5))
    add(out, i0, i1, s * e * amp * 0.5, p)


def brass(out, t0, m, dur, amp, p=0.0):
    i0, i1, x = seg(t0, dur + 1.0)
    f = hz(m); s = np.zeros_like(x)
    for d in (-0.08, 0.0, 0.07):
        s += 2 * ((f * 2 ** (d / 12) * x + RNG.random()) % 1.0) - 1
    e = adsr(x, dur * 0.4, 1.0, dur + 1.0)
    cut = 250 + 900 * e
    b, a = signal.butter(2, 1200 / (SR / 2)); s = signal.lfilter(b, a, s) * (0.4 + 0.6 * cut / 1150)
    add(out, i0, i1, s * e * amp / 3, p)


def taiko(out, t0, amp, p=0.0, f0=62.0):
    i0, i1, x = seg(t0, 2.5)
    f = f0 * (1 + 0.6 * np.exp(-x / 0.04))
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x / 0.55) + noise(60, 800, len(x)) * np.exp(-x / 0.05) * 0.5
    add(out, i0, i1, s * amp, p)


def flute(out, t0, m, dur, amp, p=0.0):
    i0, i1, x = seg(t0, dur + 0.4)
    f = hz(m) * (1 + 0.006 * np.sin(2 * np.pi * 5.2 * x) * np.clip(x / 0.5, 0, 1))
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) + 0.12 * np.sin(2 * ph) + 0.4 * noise(hz(m) * 0.9, min(hz(m) * 3, 20000), len(x)) * 0.08
    e = adsr(x, 0.12, 0.35, dur + 0.4)
    add(out, i0, i1, s * e * amp, p)


FORMANTS = dict(a=((800, 1.0), (1150, 0.5), (2900, 0.25)), o=((450, 1.0), (800, 0.4), (2830, 0.15)),
                u=((325, 1.0), (700, 0.2), (2530, 0.1)))


def voice(out, t0, m, dur, amp, p=0.0, vowel="a", vib=0.012):
    i0, i1, x = seg(t0, dur + 0.6)
    f = hz(m) * (1 + vib * np.sin(2 * np.pi * 5.5 * x + RNG.random() * 6) * np.clip(x / 0.6, 0, 1))
    src = 2 * ((np.cumsum(f) / SR) % 1.0) - 1
    s = np.zeros_like(x)
    for fc, g in FORMANTS[vowel]:
        b, a = signal.butter(2, [fc * 0.85 / (SR / 2), fc * 1.15 / (SR / 2)], "band")
        s += signal.lfilter(b, a, src) * g
    e = adsr(x, 0.3, 0.6, dur + 0.6)
    add(out, i0, i1, s * e * amp, p)


def hand_drum(out, t0, amp, p=0.0, high=False):
    i0, i1, x = seg(t0, 0.8)
    f = (190.0 if high else 95.0) * (1 + 0.3 * np.exp(-x / 0.02))
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x / (0.09 if high else 0.22)) + noise(800, 5000, len(x)) * np.exp(-x / 0.01) * 0.4
    add(out, i0, i1, s * amp, p)


def cello(out, t0, m0, m1, dur, amp, p=0.0):
    """a whale-like cello: a bowed low string gliding between notes"""
    i0, i1, x = seg(t0, dur + 0.8)
    m = m0 + (m1 - m0) * np.clip(x / dur, 0, 1) ** 2 * (3 - 2 * np.clip(x / dur, 0, 1))
    f = hz(m) * (1 + 0.004 * np.sin(2 * np.pi * 4.8 * x))
    src = 2 * ((np.cumsum(f) / SR) % 1.0) - 1
    b, a = signal.butter(2, [hz(m0) * 0.6 / (SR / 2), 1800 / (SR / 2)], "band")
    s = signal.lfilter(b, a, src)
    e = adsr(x, 0.6, 0.8, dur + 0.8)
    add(out, i0, i1, s * e * amp, p)


def synth_pulse(out, t0, t1, notes, amp):
    """the city: a filtered saw chord gated in sixteenths at 120 bpm, a kick on the beat ducking it"""
    i0, i1, x = seg(t0, t1 - t0)
    s = np.zeros_like(x)
    for m in notes:
        for d in (-0.06, 0.06):
            s += 2 * ((hz(m + d) * x + RNG.random()) % 1.0) - 1
    step = 0.125
    gate = np.exp(-(x % step) / 0.05)
    duck = 1 - 0.7 * np.exp(-(x % 0.5) / 0.12)
    sweep = 400 + 2200 * (0.5 + 0.5 * np.sin(2 * np.pi * x / 8))
    b, a = signal.butter(2, 1400 / (SR / 2)); s = signal.lfilter(b, a, s)
    e = np.clip(x / 0.8, 0, 1) * np.clip((t1 - t0 - x) / 1.0, 0, 1)
    add(out, i0, i1, s * gate * duck * e * amp / len(notes), 0.0)
    for k in np.arange(t0, t1, 0.5):
        j0, j1, y = seg(k, 0.4)
        add(out, j0, j1, np.sin(2 * np.pi * 52 * y * (1 + 2 * np.exp(-y / 0.03))) * np.exp(-y / 0.12) * amp * 1.6 * np.interp(k, [t0, t0 + 0.8, t1 - 1, t1], [0, 1, 1, 0]))


def choir(out, t0, dur, chord, amp):
    for m in chord:
        for k in range(4):
            voice(out, t0 + 0.05 * k, m + 0.04 * (k - 1.5), dur, amp / 4, p=-0.7 + 0.45 * k, vowel="o" if m < 60 else "a", vib=0.008)


def whoosh(out, t0, dur, amp, rise=True):
    i0, i1, x = seg(t0, dur)
    w = x / dur; shape = np.sin(np.pi * w) ** 2
    s = noise(300, 7000, len(x)) * shape
    b, a = signal.butter(1, (800 + 5000 * (w.mean() if rise else 0.5)) / (SR / 2))
    add(out, i0, i1, signal.lfilter(b, a, s) * amp, 0.0)


def bed(lo, hi, level, env_):
    return np.stack([noise(lo, hi), noise(lo, hi)]) * level * env_[None]


# ---- the score -----------------------------------------------------------------------------------------------------
def render():
    out = np.zeros((2, N))
    w = window
    # air of each world: ice air, surf, monsoon rain, wind on the flat, canyon wind, the sea, city rain, the void
    out += bed(150, 900, 0.05, w(-1.0, 7.0, 1.0, 1.0) + w(57.0, 61.0, 1.0, 1.0))
    out += bed(80, 1500, 0.10, w(7.0, 14.2, 0.8, 1.0) * (0.6 + 0.4 * np.sin(2 * np.pi * T / 5.5) ** 2))
    out += bed(2500, 9000, 0.07, w(13.6, 21.2, 1.2, 1.0))
    out += bed(200, 1200, 0.04, w(20.8, 28.2, 1.0, 1.0))
    out += bed(300, 2200, 0.05, w(27.8, 34.8, 1.0, 0.6))
    out += bed(40, 300, 0.10, w(35.0, 43.0, 1.0, 1.0))
    out += bed(2500, 9000, 0.06, w(43.0, 51.0, 1.0, 1.0))
    # GLACIER: the theme on glass harmonica; drips; the sunrise shimmer
    for k, m in enumerate(THEME):
        harmonica(out, 0.2 + 1.05 * k, m + 12, 1.4, 0.10, p=-0.3 + 0.12 * k)
    harmonica(out, SYNC["sunrise"], 74, 3.5, 0.06, 0.4); harmonica(out, SYNC["sunrise"] + 0.4, 78, 3.0, 0.05, -0.4)
    harmonica(out, SYNC["sunrise"] + 0.8, 81, 2.6, 0.05, 0.1)
    for k in range(14):
        tk = 0.3 + 0.5 * k + 0.2 * RNG.random()
        if tk > 7: break
        i0, i1, x = seg(tk, 0.25)
        add(out, i0, i1, np.sin(2 * np.pi * (1800 + 900 * RNG.random()) * x * (1 + 2 * x)) * np.exp(-x / 0.03) * 0.05, RNG.uniform(-0.8, 0.8))
    # VOLCANO: deep brass, the crest, the strike
    brass(out, 6.6, 38, 7.4, 0.22, -0.2); brass(out, 7.4, 45, 6.6, 0.16, 0.2); brass(out, 10.8, 50, 3.6, 0.12, 0.0)
    whoosh(out, SYNC["wave_macro"] - 1.2, 2.4, 0.10)
    taiko(out, SYNC["strike"], 0.9); taiko(out, SYNC["strike"] + 0.42, 0.5, 0.3); taiko(out, SYNC["strike"] - 1.0, 0.35, -0.3, 80)
    i0, i1, x = seg(SYNC["strike"], 3.0)
    add(out, i0, i1, noise(1500, 9000, len(x)) * np.clip(x / 0.05, 0, 1) * np.exp(-x / 1.1) * 0.35, 0.1)
    # TERRACES: bamboo flute and the theme, rising at the sun break
    for k, m in enumerate(THEME):
        flute(out, 14.4 + 0.55 * k, m + 12, 0.6, 0.12, 0.2)
    for k, m in enumerate([74, 76, 78, 81, 83, 86]):
        flute(out, SYNC["sun_break"] + 0.35 * k, m, 0.5 if k < 5 else 2.2, 0.11, 0.1 - 0.05 * k)
    flute(out, 19.4, 81, 1.6, 0.08, 0.0); flute(out, 20.4, 78, 1.4, 0.07, 0.0)
    # SALT: the solo voice; wings and splashes at the take-off
    voice(out, 21.2, 62, 2.4, 0.16, -0.1); voice(out, 23.6, 69, 1.4, 0.15, 0.0); voice(out, 25.0, 74, 2.2, 0.14, 0.1)
    voice(out, 27.2, 71, 1.4, 0.11, 0.0, "o")
    for k in range(40):
        tk = SYNC["flamingos"] + 0.05 * k + 0.03 * RNG.random()
        i0, i1, x = seg(tk, 0.2)
        add(out, i0, i1, noise(400, 3000, len(x)) * np.exp(-x / 0.05) * 0.06 * (1 - k / 45), RNG.uniform(-0.6, 0.6))
    # CANYON: hand drum and wind; the rush up into a bright chord
    for k, tk in enumerate(np.arange(28.4, 34.0, 0.25)):
        if k % 8 in (0, 3, 6) or (tk > 32.0 and k % 2 == 0): hand_drum(out, tk, 0.25, -0.2, high=k % 8 == 3)
        if k % 8 == 5: hand_drum(out, tk, 0.15, 0.3, high=True)
    harmonica(out, SYNC["canyon_macro"] - 0.3, 69, 1.8, 0.05, 0.2)
    whoosh(out, SYNC["rush"] - 0.4, 2.2, 0.28)
    for m in (62, 66, 69, 74, 78):
        voice(out, SYNC["sky"] - 0.3, m, 1.2, 0.035, 0.0, "a", 0.004)
    # KELP: the whale-like cello as the shark passes; bubbles
    cello(out, 35.8, 38, 43, 2.6, 0.14, -0.2); cello(out, SYNC["shark"] - 1.3, 50, 45, 2.4, 0.16, 0.2)
    cello(out, SYNC["shark"] + 1.2, 43, 50, 2.2, 0.12, 0.0); cello(out, 41.8, 45, 54, 1.5, 0.08, 0.0)
    harmonica(out, SYNC["kelp_macro"] - 0.2, 66, 1.6, 0.04, -0.2)
    for k in range(60):
        tk = SYNC["bubbles"] + 0.05 * k + 0.02 * RNG.random()
        i0, i1, x = seg(tk, 0.08)
        add(out, i0, i1, np.sin(2 * np.pi * (500 + 1200 * RNG.random()) * x * (1 + 6 * x)) * np.exp(-x / 0.015) * 0.05, RNG.uniform(-0.7, 0.7))
    # CITY: the pulse, the hum of the sign, the dive, the train, the climb
    synth_pulse(out, 43.0, 51.2, [50, 57, 62, 66], 0.16)
    i0, i1, x = seg(SYNC["sign"] - 1.2, 2.4)
    add(out, i0, i1, (np.sin(2 * np.pi * 120 * x) + 0.5 * np.sin(2 * np.pi * 240 * x)) * np.sin(np.pi * x / 2.4) ** 2 * 0.05, 0.2)
    whoosh(out, SYNC["dive"] - 0.4, 1.4, 0.22)
    i0, i1, x = seg(SYNC["train"] - 1.0, 2.4)
    add(out, i0, i1, noise(40, 400, len(x)) * np.sin(np.pi * x / 2.4) ** 2 * 0.25, 0.0)
    whoosh(out, SYNC["climb"], 2.6, 0.18)
    # SPACE: the choir, the dawn, the fall, the glass harmonica again
    choir(out, 51.0, 4.6, [50, 57, 62, 66], 0.10)
    choir(out, 55.0, 2.4, [50, 57, 62, 69], 0.12)
    choir(out, SYNC["dawn"] - 0.2, 2.0, [54, 62, 66, 74], 0.13)
    harmonica(out, SYNC["aurora"] - 0.2, 78, 2.4, 0.04, 0.3)
    whoosh(out, SYNC["fall"], 2.0, 0.22)
    for k, m in enumerate([74, 69, 66]):
        harmonica(out, 57.6 + 0.7 * k, m, 1.4, 0.08, 0.2 - 0.2 * k)
    return out


def reverb(x, seconds=2.6, mix=0.3):
    """circular: the tail of the end rings into the beginning, as the film loops"""
    n = int(SR * seconds); t = np.arange(n) / SR
    ir = RNG.standard_normal((2, n)) * np.exp(-t / (seconds / 6.9))[None]
    b, a = signal.butter(1, 6500 / (SR / 2)); ir = signal.lfilter(b, a, ir)
    ir /= np.sqrt((ir ** 2).sum(1, keepdims=True))
    wet = np.zeros_like(x)
    for c in range(2):
        pad_ir = np.zeros(N); pad_ir[:n] = ir[c]
        wet[c] = np.real(np.fft.ifft(np.fft.fft(x[c]) * np.fft.fft(pad_ir)))
    return x * (1 - mix) + wet * mix * 2.0


def k_weight(x):
    b1, a1 = [1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585]
    b2, a2 = [1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621]
    return signal.lfilter(b2, a2, signal.lfilter(b1, a1, x, axis=-1), axis=-1)


def lufs(x):
    y = k_weight(x); blk, hop = int(0.4 * SR), int(0.1 * SR)
    z = np.array([(y[:, i:i + blk] ** 2).mean(1).sum() for i in range(0, y.shape[1] - blk + 1, hop)])
    l = -0.691 + 10 * np.log10(np.maximum(z, 1e-12))
    g = z[l > -70]; lg = -0.691 + 10 * np.log10(g.mean())
    return -0.691 + 10 * np.log10(z[(l > -70) & (l > lg - 10)].mean())


def true_peak(x):
    return 20 * np.log10(np.abs(signal.resample_poly(x, 4, 1, axis=-1)).max() + 1e-12)


def limit(x, ceiling_db=-2.0):
    c = 10 ** (ceiling_db / 20)
    pk = np.abs(signal.resample_poly(x, 4, 1, axis=-1)).max(0).reshape(-1, 4).max(1)[:x.shape[1]]
    look = int(0.005 * SR)
    pk = np.lib.stride_tricks.sliding_window_view(np.pad(pk, (0, look), mode="wrap"), look + 1).max(1)   # look ahead
    gain = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    gain = np.minimum(gain, np.convolve(np.pad(gain, look, mode="wrap"), np.ones(look) / look, "same")[look:-look])
    return x * gain[None]


def write(path):
    x = reverb(render())
    for _ in range(4):
        x *= 10 ** ((-14.0 - lufs(x)) / 20)
        if true_peak(x) > -1.8: x = limit(x)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pcm = (np.clip(x, -1, 1) * 8388607).astype(np.int32).T
    raw = np.zeros((pcm.shape[0], 2, 3), np.uint8)
    for k in range(3): raw[..., k] = (pcm >> (8 * k)) & 0xFF
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(SR); w.writeframes(raw.tobytes())
    with open(os.path.join(os.path.dirname(path), "sync.json"), "w") as f:
        json.dump(dict(fps=30, events=SYNC), f, indent=1)
    print("score: %s  %.2f LUFS  %.2f dBTP" % (path, lufs(x), true_peak(x)))
    return path


if __name__ == "__main__":
    write(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work", "score.wav"))
