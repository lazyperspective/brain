"""Synthesise audio whose spectrogram draws design.py's picture, then analyse
that REAL audio with a constant-Q Gabor filterbank and render the display.

usage: python spectro.py target|synth|analyse|stills
"""
import sys, os, subprocess, re
import numpy as np
from scipy.special import erfc
from scipy.signal import stft, istft
from scipy.ndimage import gaussian_filter, gaussian_filter1d, zoom
from scipy.io import wavfile
from PIL import Image
import design as Dz
from design import SR, DUR, H, PPS, F_LO, PX_SEMI, y2f, f2y

HERE = os.path.dirname(os.path.abspath(__file__))
SCR = os.environ.get("SCR", HERE)
NS = int(SR * DUR)
RANGE_DB = 46.0

# --------------------------------------------------------------- colour map
STOPS = [(0.00, "#03040f"), (0.10, "#070b2c"), (0.24, "#151a5e"), (0.38, "#3b1d82"),
         (0.52, "#8a1f8f"), (0.64, "#cf2f83"), (0.75, "#f2566a"), (0.85, "#ff9a4a"),
         (0.93, "#ffd36e"), (1.00, "#fff6dc")]


def make_lut(n=1024):
    xs = np.array([s[0] for s in STOPS])
    cs = np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for _, h in STOPS], float) / 255
    q = np.linspace(0, 1, n)
    lin = lambda c: c ** 2.2
    return np.stack([np.interp(q, xs, lin(cs[:, k])) for k in range(3)], 1)  # linear-light


LUT = make_lut()


def colorize(v):
    """v in [0,1] -> linear RGB float"""
    return LUT[np.clip((v * (len(LUT) - 1)).astype(int), 0, len(LUT) - 1)]


def bloom(rgb, strength=1.0):
    """soft glow: blurred bright parts at several radii (computed at 1/4 res)"""
    h, w, _ = rgb.shape
    small = rgb[: h // 4 * 4, : w // 4 * 4].reshape(h // 4, 4, w // 4, 4, 3).mean((1, 3))
    bright = np.clip(small - 0.06, 0, None)
    g = np.zeros_like(small)
    for sig, wgt in ((1.5, 0.55), (5, 0.35), (14, 0.25)):
        g += wgt * np.stack([gaussian_filter(bright[..., k], sig) for k in range(3)], -1)
    g = zoom(g, (h / g.shape[0], w / g.shape[1], 1), order=1)
    return rgb + strength * g


def to_srgb8(lin):
    lin = np.clip(lin, 0, None)
    lin = lin / (1 + 0.18 * lin)           # gentle shoulder so glow never clips hard
    return (np.clip(lin, 0, 1) ** (1 / 2.2) * 255 + 0.5).astype(np.uint8)


def to_level(E, ref):
    L = 20 * np.log10(E + 1e-9)
    v = np.clip((L - (ref - RANGE_DB)) / RANGE_DB, 0, 1)
    return v ** 1.15


def backdrop(h, w):
    yy = np.linspace(0, 1, h)[:, None]
    base = np.array([0.0012, 0.0014, 0.0060]) * (1 - 0.5 * yy[..., None]) + np.array([0.0030, 0.0010, 0.0060]) * yy[..., None]
    img = np.broadcast_to(base, (h, w, 3)).copy()
    # faint octave guides (G), like an instrument's graticule
    for s in range(12, 48, 12):
        y = int(round(Dz.semi2y(s)))
        img[y - 1:y + 1] += np.array([0.010, 0.012, 0.030])
    return img


# --------------------------------------------------------------- synthesis
def synth(D, seed=3):
    rng = np.random.default_rng(seed)
    out = np.zeros(NS + SR // 2)
    for p in D.partials:
        t, y, a = p["t"], p["y"], p["a"]
        n0, n1 = int(t[0] * SR), int(t[-1] * SR)
        n = np.arange(max(n0, 0), min(n1, len(out)))
        if len(n) < 4:
            continue
        ts = n / SR
        f = y2f(np.interp(ts, t, y))
        ph = 2 * np.pi * np.cumsum(f) / SR + rng.uniform(0, 2 * np.pi)
        out[n] += np.interp(ts, t, a) * np.sin(ph)
    # broadband bursts = walls: one very fast downward pitch sweep per wall (a kick-drum
    # gesture).  It dwells on each semitone for a time proportional to the analysis cell, so
    # the drawn line is straight, evenly bright and leans < 1 px per 100 px of height.
    for b in D.bursts:
        out_w, anchor = wall(b)
        c = int((b["t"] - anchor) * SR)
        s0 = max(c, 0); s1 = min(c + len(out_w), len(out))
        out[s0:s1] += out_w[: s1 - s0]
    # noise-filled regions via STFT masking
    if D.bands:
        nper, hop = 2048, 128
        noise = rng.standard_normal(len(out))
        f_, t_, Z = stft(noise, SR, nperseg=nper, noverlap=nper - hop)
        M = np.zeros(Z.shape)
        fy = f2y(np.maximum(f_, 1.0))
        for bd in D.bands:
            ytop = np.interp(t_, bd["t"], bd["ytop"], left=np.nan, right=np.nan)
            ybot = np.interp(t_, bd["t"], bd["ybot"], left=np.nan, right=np.nan)
            aa = np.interp(t_, bd["t"], bd["a"], left=0, right=0)
            ok = ~np.isnan(ytop)
            inside = smooth_in(fy[:, None], ytop[None, ok], ybot[None, ok], 6.0)
            M[:, ok] = np.maximum(M[:, ok], inside * aa[None, ok])
        _, nz = istft(Z * M, SR, nperseg=nper, noverlap=nper - hop)
        nz = nz[: len(out)]
        out[: len(nz)] += nz * 2.2
    return out[: NS + SR // 10]


WALL_C = 0.03


def wall(b):
    """One wall = one pitch sweep between the roof note and below the picture.
    Far from the roof it sweeps so fast it draws a straight vertical line (an impulse);
    near the roof it slows in proportion to the analysis cell, so no energy splashes above
    the roofline: the corner comes out rounded instead.  'down' (right walls) dives from the
    roof like a kick drum; 'up' (left walls) rises and settles into the roof note.
    returns (signal, seconds from signal start to the wall's vertical part)"""
    s_top = 12 * np.log2(y2f(b["ytop"]) / F_LO)
    s_bot = 12 * np.log2(y2f(b["ybot"]) / F_LO)
    ss = np.linspace(s_top, s_bot, 6000)                      # descending semitones
    f = F_LO * 2 ** (ss / 12)
    sig_t = 1 / (2 * np.pi * f * (2 ** (gabor_q(np.maximum(f, F_LO)) / 12) - 1))
    d = s_top - ss
    ease = 0.9 / (d + 0.45) * np.exp(-(d / 3.0) ** 2)
    if s_bot > 0:                                              # short on-screen bar: ease both ends
        d2 = ss - s_bot
        ease = ease + 0.9 / (d2 + 0.45) * np.exp(-(d2 / 3.0) ** 2)
    dwell = sig_t * (WALL_C + ease)
    dwell = np.where(ss < 0, np.maximum(dwell, 0.0035), dwell)    # off-screen: a slower kick tail
    tt = np.r_[0, np.cumsum(dwell[:-1] * np.abs(np.diff(ss)))]
    anchor = float(np.interp(min(5.0, 0.5 * (s_top - s_bot)), d, tt))
    if b.get("dir", "down") == "up":
        tt = tt[-1] - tt[::-1]; ss = ss[::-1]; f = f[::-1]; anchor = tt[-1] - anchor
    n = np.arange(int(tt[-1] * SR) + 1)
    fi = np.interp(n / SR, tt, f)
    si = np.interp(n / SR, tt, ss)
    ph = 2 * np.pi * np.cumsum(fi) / SR
    T = n[-1] / SR
    fade = max(np.interp(0.8, d, tt), 3.0 * sig_t[0])         # fade the roof end slowly
    tn = n / SR
    env = np.minimum(Dz.gstep(tn / max(fade, 1e-3)), Dz.gstep((T - tn) / max(fade, 1e-3)))
    env *= np.where(si < 0, np.exp(si / 7.0), 1.0)
    return b["amp"] * WALL_A * env * np.sin(ph), anchor


WALL_A = 0.4


def smooth01_(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def gabor_q(fc):
    """analysis bandwidth (semitones, Gaussian sigma) for a row at fc: a balanced Gabor cell,
    equal blur in display x and y"""
    return np.sqrt(PPS / (PX_SEMI * 2 * np.pi * (2 ** (1 / 12) - 1) * fc))


def smooth_in(y, ytop, ybot, w):
    return 1 / (1 + np.exp(np.clip(-(y - ytop) / w * 4, -50, 50))) / (1 + np.exp(np.clip((y - ybot) / w * 4, -50, 50)))


def measure_lufs(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr
    I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", txt)[-1])
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", txt)
    return I, float(tp[-1]) if tp else None


def soft_limit(x, ceil=0.86):
    return np.where(np.abs(x) < ceil * 0.7, x, np.sign(x) * (ceil * 0.7 + (ceil * 0.3) * np.tanh((np.abs(x) - ceil * 0.7) / (ceil * 0.3))))


# --------------------------------------------------------------- analysis
COL_RATE = 900      # stored columns per second (2 per display px)


def analyse(x):
    """constant-Q Gabor filterbank, one Gaussian band-pass per display row.
    returns envelope E[H, cols] at COL_RATE columns/s"""
    nfft = 1 << 18
    X = np.fft.fft(x, nfft)
    df = SR / nfft
    M = 16384
    rate = SR * M / nfft         # 3000 Hz
    ncol = int(DUR * rate) + 1
    E = np.zeros((H, ncol), np.float32)
    rows = np.arange(H) + 0.5
    for i, y in enumerate(rows):
        fc = float(y2f(y))
        q = gabor_q(fc)
        sf = fc * (2 ** (q / 12) - 1)
        k0, k1 = int((fc - 6 * sf) / df), int((fc + 6 * sf) / df) + 1
        k = np.arange(max(k0, 1), k1)
        g = np.exp(-0.5 * ((k * df - fc) / sf) ** 2)
        B = np.zeros(M, complex)
        kc = int(round(fc / df))
        B[(k - kc) % M] = X[k] * g
        y_ = np.fft.ifft(B) * (M / nfft) * 2
        E[i] = np.abs(y_[:ncol])
    # anti-alias along time to ~1 display px, then decimate to COL_RATE
    E = gaussian_filter1d(E, sigma=rate / PPS * 0.55, axis=1)
    tq = np.arange(int(DUR * COL_RATE)) / COL_RATE
    idx = tq * rate
    i0 = np.floor(idx).astype(int); fr_ = idx - i0
    E = E[:, i0] * (1 - fr_) + E[:, np.minimum(i0 + 1, ncol - 1)] * fr_
    return E.astype(np.float32)


# --------------------------------------------------------------- target picture
def target_canvas(D):
    W = int(DUR * PPS)
    A = np.zeros((H, W), np.float32)
    for p in D.partials:
        xs = p["t"] * PPS; ys = p["y"]
        tt = np.arange(p["t"][0], p["t"][-1], 0.25 / PPS)
        xs = tt * PPS; ys = np.interp(tt, p["t"], p["y"]); aa = np.interp(tt, p["t"], p["a"])
        xi = np.round(xs).astype(int); yi = np.round(ys).astype(int)
        ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
        np.maximum.at(A, (yi[ok], xi[ok]), aa[ok].astype(np.float32))
    A = gaussian_filter(A, (3.0, 1.0)) * np.sqrt(2 * np.pi) * 3.0
    B = np.zeros_like(A)
    for b in D.bursts:
        x = int(round(b["t"] * PPS))
        y0, y1 = int(max(b["ytop"], 0)), int(min(b["ybot"], H))
        if 0 <= x < W:
            B[y0:y1, x] = np.maximum(B[y0:y1, x], 0.09 * b["amp"])
    B = gaussian_filter(B, (1.0, 1.2)) * np.sqrt(2 * np.pi) * 1.2
    C = np.zeros_like(A)
    yy = np.arange(H)[:, None]
    for bd in D.bands:
        xs = np.arange(int(bd["t"][0] * PPS), int(bd["t"][-1] * PPS))
        ts = xs / PPS
        ok = (xs >= 0) & (xs < W)
        xs, ts = xs[ok], ts[ok]
        yt = np.interp(ts, bd["t"], bd["ytop"]); yb = np.interp(ts, bd["t"], bd["ybot"]); aa = np.interp(ts, bd["t"], bd["a"])
        C[:, xs] = np.maximum(C[:, xs], smooth_in(yy, yt[None], yb[None], 4) * aa[None] * 0.5)
    return np.maximum(np.maximum(A, B), C)


def render_full(E, ref, W=None):
    v = to_level(E, ref)
    rgb = colorize(v)
    img = backdrop(*v.shape) * (1 - np.clip(v * 3, 0, 1))[..., None] + rgb
    return to_srgb8(bloom(img, 0.9))


if __name__ == "__main__":
    stage = sys.argv[1]
    D = Dz.build()
    if stage == "target":
        A = target_canvas(D)
        Image.fromarray(render_full(A, 20 * np.log10(0.16))).save(os.path.join(HERE, "target.png"))
        print("partials", len(D.partials), "bursts", len(D.bursts), "bands", len(D.bands))
    if stage == "synth":
        x = synth(D)[:NS]
        x[-720:] *= np.linspace(1, 0, 720) ** 2          # 15 ms tail fade at 3.0 s
        raw = os.path.join(SCR, "raw.wav")
        x = x / np.abs(x).max() * 0.5
        wavfile.write(raw, SR, x.astype(np.float32))
        I, tp = measure_lufs(raw)
        y = x * 10 ** ((-16.0 - I) / 20)      # plain gain, no limiter: nothing may smear the picture
        fin = os.path.join(HERE, "audio.wav")
        wavfile.write(fin, SR, y.astype(np.float32))
        print("raw I", I, "-> final", measure_lufs(fin), "peak", np.abs(y).max())
    if stage == "analyse":
        sr, x = wavfile.read(os.path.join(HERE, "audio.wav"))
        x = x.astype(np.float64)
        if x.ndim > 1:
            x = x.mean(1)
        E = analyse(x[: NS])
        np.save(os.path.join(SCR, "E.npy"), E)
        print("E", E.shape, E.max())
    if stage == "stills":
        E = np.load(os.path.join(SCR, "E.npy"))
        ref = 20 * np.log10(np.percentile(E, 99.97))
        # downsample to 450 px/s for the full still
        Ed = E[:, : E.shape[1] // 2 * 2].reshape(H, -1, 2).mean(2)
        Image.fromarray(render_full(Ed, ref)).save(os.path.join(HERE, "real.png"))
        print("ref dB", ref)
