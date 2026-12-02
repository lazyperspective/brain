"""score.py -- forty seconds of sound for SOURCE II: ATLAS, synthesised in numpy and nothing else.

The score follows the picture's sync map (film.SYNC): every cue below is placed on an event the picture also uses.

  0 -  7  THE FJORD   cold wind in gusts with a whistle, water lapping, a deep warm pad in D, a distant creak of ice;
                      a high chime climbs as the corona blooms; from 5.6 s the rain comes in
  7 - 14  KYOTO       rain on stone and on paper, and a koto (plucked strings, Karplus-Strong) walking up the
                      in-scale (D Eb G A Bb) gate by gate; at the lantern a swell of light
 14 - 21  THE DESERT  a drone on D and A, slowly beating; dry wind; the caravan's bells; the falling star a rising
                      glass tone; the sand-wind gusting into the spray
 21 - 28  THE OCEAN   waves breaking on their frames, each with its shimmer (the living light), the hiss of the swash
 28 - 35  THE CITY    a pulse at 120 beats a minute under a sidechained pad, rain, and key clicks as the windows type
 35 - 40  ABOVE       a soaring swell on D major, strings of sine rising; the fall; and the fjord's wind again,
                      resolving into the first second, so the film loops in sound as it does in picture
Everything goes through one circular convolution reverb (its tail wraps round to the start, so the loop is seamless),
and the mix is set to -14 LUFS integrated (BS.1770) with true peak held under -1 dBTP by a look-ahead limiter.
"""
import os, wave, json, math
import numpy as np
from scipy import signal
from numba import njit

SR = 48000
DUR = 40.0
N = int(SR * DUR)
T = np.arange(N) / SR
RNG = np.random.default_rng(2026)
SYNC = dict(rain=6.0, gates=7.0, gust=9.85, bell=10.95, lantern=13.9, moon=14.0, caravan=15.2, star=18.15, avalanche=19.2,
            star2=19.95, streams=20.9, first_wave=21.1, train=29.9, lightning=32.9, lightning2=34.05,
            big_wave=23.7, through_wave=27.9, windows=29.0, rise=31.0, clouds=34.8, space=36.4, tip=37.6, dive=38.6,
            home=39.97)                                  # the picture's events (film.py uses this same map)
WAVES = [21.1, 23.7, 26.4]                                     # when the ocean's waves break on the bar (ocean.wave_state)


def hz(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)


def window(a, b, fa=0.5, fb=0.5):
    """1 between a and b with soft ramps; wraps round the loop"""
    w = np.clip((T - a + fa) / fa, 0, 1) * np.clip((b + fb - T) / fb, 0, 1)
    return w * w * (3 - 2 * w)


def env(t0, a, d):
    x = T - t0
    return np.where(x < 0, 0, np.where(x < a, x / max(a, 1e-4), np.exp(-(x - a) / d)))


def band(lo, hi, order=2, n=N):
    b, a = signal.butter(order, [lo / (SR / 2), hi / (SR / 2)], "band")
    return signal.lfilter(b, a, RNG.standard_normal(n))


def pan(x, p):
    return np.stack([x * np.cos((p + 1) * np.pi / 4), x * np.sin((p + 1) * np.pi / 4)]) * np.sqrt(2)


def wind(level):
    g = np.interp(T, np.linspace(0, DUR, 41), 0.55 + 0.45 * RNG.random(41))
    g = signal.fftconvolve(g, np.hanning(SR // 2) / (SR / 4), "same")
    out = np.stack([band(200, 900) * 0.6 + band(700, 2400) * 0.3, band(220, 950) * 0.6 + band(650, 2200) * 0.3])
    return out * g * level


def pad(notes, level, cutoff=900.0):
    x = np.zeros((2, N))
    for i, m in enumerate(notes):
        for ch in range(2):
            for det in (-0.07, 0.0, 0.06):
                f = hz(m + det + 0.02 * ch); ph = RNG.random()
                x[ch] += (2 * ((f * T + ph) % 1.0) - 1) / 3 * (0.9 if i < 2 else 0.55)
    b, a = signal.butter(2, cutoff / (SR / 2))
    return signal.lfilter(b, a, x) * level


def bell(t0, m, amp, dec=1.2, p=0.0):
    x = T - t0; ok = x >= 0; s = np.zeros(N); f = hz(m)
    for r, a, d in ((1.0, 1.0, dec), (2.76, 0.45, dec * 0.45), (5.4, 0.25, dec * 0.22), (8.93, 0.12, dec * 0.11)):
        s[ok] += a * np.sin(2 * np.pi * f * r * x[ok]) * np.exp(-x[ok] / d)
    s[ok] *= np.clip(x[ok] / 0.003, 0, 1)
    return pan(s * amp, p)


@njit(cache=True)
def _ks(n, period, damp, seed):
    """Karplus-Strong: a burst of noise circulating in a delay line, averaged a little each pass (a plucked string)"""
    out = np.zeros(n); buf = np.zeros(period)
    s = seed
    for i in range(period):
        s = (s * 1103515245 + 12345) % 2147483648
        buf[i] = (s / 1073741824.0) - 1.0
    j = 0
    for i in range(n):
        a = buf[j]; b = buf[(j + 1) % period]
        out[i] = a
        buf[j] = damp * 0.5 * (a + b)
        j = (j + 1) % period
    return out


def koto(t0, m, amp, p=0.0):
    n = int(SR * 2.5); period = int(round(SR / hz(m)))
    s = _ks(n, period, 0.996, int(t0 * 1000) + int(m))
    b, a = signal.butter(2, [hz(m) * 0.8 / (SR / 2), min(9000, hz(m) * 9) / (SR / 2)], "band"); s = signal.lfilter(b, a, s)
    x = np.zeros(N); i = int(t0 * SR); k = min(n, N - i); x[i:i + k] = s[:k] * np.exp(-np.arange(k) / SR / 1.1)
    return pan(x * amp, p)


def rain(level):
    hiss = np.stack([band(2500, 9000), band(2600, 9500)]) * 0.5
    drops = np.zeros((2, N))
    idx = RNG.integers(0, N, 2600)
    for c in range(2):
        d = np.zeros(N); d[idx[c::2]] = RNG.random(len(idx[c::2])) * 0.8
        b, a = signal.butter(2, [1800 / (SR / 2), 6000 / (SR / 2)], "band")
        drops[c] = signal.lfilter(b, a, d) * 6
    return (hiss + drops) * level


def whoosh(t0, length, amp, up=True):
    w = np.clip((T - t0) / length, 0, 1); shape = np.sin(np.pi * w) ** 2 * (w < 1)
    x = band(300, 6000) * shape
    return np.stack([x, np.roll(x, 400)]) * amp


def breaker(t0, amp):
    x = (band(80, 700) * env(t0, 0.25, 0.9) + band(900, 5000) * env(t0 + 0.05, 0.1, 1.6) * 0.5)
    sh = np.zeros(N)
    for k in range(10):
        sh += np.sin(2 * np.pi * hz(86 + [0, 2, 4, 7, 9, 12, 14, 16, 19, 21][k]) * T) * env(t0 + 0.1 + 0.07 * k, 0.02, 0.7) * 0.08
    return pan(x * amp, -0.2) + pan(sh * amp, 0.3)


def city_pulse():
    out = np.zeros((2, N)); beat = 0.5
    kick = np.zeros(N); duck = np.ones(N)
    for k in range(int(28.0 / beat), int(35.0 / beat)):
        t0 = k * beat; x = T - t0; ok = (x >= 0) & (x < 0.4)
        kick[ok] += np.sin(2 * np.pi * (45 * x[ok] + 1.8 * (1 - np.exp(-x[ok] / 0.03)))) * np.exp(-x[ok] / 0.18)   # a falling thud
        duck[ok] = np.minimum(duck[ok], 0.35 + 0.65 * np.clip(x[ok] / 0.25, 0, 1))
    bass = np.sin(2 * np.pi * hz(38) * T) * 0.6 + np.sin(2 * np.pi * hz(50) * T) * 0.3
    clicks = np.zeros(N)
    for t0 in np.sort(28.6 + 5.8 * RNG.random(70)):
        i = int(t0 * SR); clicks[i:i + 300] += band(2000, 7000, n=300) * np.exp(-np.arange(300) / 60.0) * 0.6
    w = window(28.0, 35.0, 0.5, 0.6)
    return (pan(kick * 0.9, 0) + pan(bass * duck * 0.25, 0) + np.stack([clicks, np.roll(clicks, 900)])) * w


def render():
    out = np.zeros((2, N))
    # the fjord, at the start and at the close of the loop
    fj = window(0.0, 6.6, 0.01, 0.8) + window(38.8, 40.0, 0.6, 0.01)
    out += wind(0.55) * (0.35 + 0.65 * fj) * (1 - 0.6 * window(28.0, 35.0))
    out += pad([38, 45, 50, 54, 57, 64], 0.06, 700) * np.clip(fj + 0.25, 0, 1)
    for k, m in enumerate([86, 88, 90, 93, 95, 98, 100, 102]):
        out += bell(2.2 + 0.42 * k ** 1.15, m, 0.10 + 0.03 * k, 1.4, -0.4 + 0.1 * k)
    out += pan(band(60, 220) * env(1.5, 0.05, 0.6) * 0.4, 0.4)                       # the ice
    out += rain(0.17) * (window(5.8, 14.0, 0.8, 0.4) + 0.7 * window(28.0, 35.0, 0.3, 0.4))
    # Kyoto: the koto walks up the gates
    insen = [62, 63, 67, 69, 70, 74, 75, 79]
    for k in range(14):
        out += koto(7.2 + 0.47 * k, insen[(k * 3) % len(insen)] - (12 if k % 4 == 0 else 0), 0.55, -0.5 + (k % 5) * 0.25)
    out += pad([50, 57, 62, 65], 0.035, 1200) * window(7.0, 13.8, 0.6, 0.4)
    out += whoosh(13.3, 1.2, 0.20)
    out += bell(SYNC["lantern"], 81, 0.18, 2.5, 0.0)
    # the gust through the gates, and the temple bell on the terrace
    out += whoosh(SYNC["gust"] - 0.3, 1.6, 0.30) + wind(0.5) * window(SYNC["gust"] - 0.1, SYNC["gust"] + 0.9, 0.3, 0.8)
    out += bell(SYNC["bell"], 43, 0.55, 4.0, -0.4) + bell(SYNC["bell"], 55, 0.25, 3.0, -0.4)
    # the desert
    drone = np.sin(2 * np.pi * hz(38) * T) + 0.6 * np.sin(2 * np.pi * hz(45) * T * 1.002) + 0.3 * np.sin(2 * np.pi * hz(50) * T * 0.998)
    out += pan(drone * 0.12 * window(14.0, 21.0, 0.6, 0.5), 0.0)
    out += wind(0.35) * window(14.0, 21.0, 0.6, 0.5)
    for k in range(9):
        out += bell(SYNC["caravan"] + 0.55 * k, 83 + (k % 3) * 2, 0.05, 0.5, 0.6)
    g = np.clip((T - SYNC["star"]) / 0.8, 0, 1); ok = (T > SYNC["star"]) & (T < SYNC["star"] + 1.6)
    star = np.zeros(N); star[ok] = np.sin(2 * np.pi * np.cumsum(hz(96 + 12 * g[ok])) / SR) * np.exp(-(T[ok] - SYNC["star"]) / 0.6)
    out += pan(star * 0.12, 0.5)
    out += whoosh(20.2, 1.4, 0.35)
    out += pan(band(40, 400) * env(SYNC["avalanche"], 0.4, 1.0) * 0.6 + band(1500, 6000) * env(SYNC["avalanche"] + 0.2, 0.5, 0.8) * 0.15, 0.3)
    g2 = np.clip((T - SYNC["star2"]) / 0.8, 0, 1); ok2 = (T > SYNC["star2"]) & (T < SYNC["star2"] + 1.6)
    st2 = np.zeros(N); st2[ok2] = np.sin(2 * np.pi * np.cumsum(hz(98 + 12 * g2[ok2])) / SR) * np.exp(-(T[ok2] - SYNC["star2"]) / 0.6)
    out += pan(st2 * 0.10, -0.5)
    # the ocean
    for t0 in WAVES:
        out += breaker(t0, 0.55)
    out += np.stack([band(150, 1200), band(160, 1300)]) * 0.28 * window(21.0, 28.0, 0.5, 0.4)
    out += whoosh(27.4, 1.0, 0.45)
    # the city
    out += city_pulse() * 0.4
    tr = band(50, 300) * window(SYNC["train"] - 0.4, SYNC["train"] + 1.3, 0.4, 0.5)
    clack = np.zeros(N)
    for k in range(14):
        i = int((SYNC["train"] - 0.3 + 0.13 * k) * SR); clack[i:i + 600] += band(800, 3000, n=600) * np.exp(-np.arange(600) / 120.0)
    out += pan(tr * 0.5 + clack * 0.5, 0.2)
    for t0 in (SYNC["lightning"], SYNC["lightning2"]):
        out += pan(band(30, 220) * env(t0 + 0.5, 0.3, 1.4) * 0.7, -0.3)          # thunder, far off, after the flash
    out += pad([50, 57, 62, 66, 69], 0.05, 1800) * window(28.2, 35.0, 0.5, 0.5)
    # above it all: the swell, the fall
    sw = window(34.8, 39.4, 1.2, 0.8) * np.clip((T - 34.0) / 3.5, 0, 1)
    out += pad([38, 50, 54, 57, 62, 66, 69, 74], 0.09, 2600) * sw
    for k, m in enumerate([74, 78, 81, 86, 90, 93]):
        out += bell(35.4 + 0.5 * k, m, 0.08, 2.2, -0.5 + 0.2 * k)
    out += whoosh(SYNC["dive"] - 0.4, 1.4, 0.45)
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
        json.dump(dict(fps=30, events=SYNC, waves=WAVES), f, indent=1)
    print("score: %s  %.2f LUFS  %.2f dBTP" % (path, lufs(x), true_peak(x)))
    return path


if __name__ == "__main__":
    write(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work", "score.wav"))
