"""Render the live spectrogram film from the analysed REAL audio (E.npy) and mux the audio.

usage: python render.py [still_time ...]   (with times: write stills only)
"""
import sys, os, subprocess
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d
import spectro as S
from design import H, PPS, DUR, semi2y

W, FPS = 1080, 30
NF = int(DUR * FPS)
X0, XP = 70.0, 880.0          # playhead starts at X0, travels right, then the page scrolls under it
HERE = S.HERE
E = np.load(os.path.join(S.SCR, "E.npy"))
REF = 20 * np.log10(np.percentile(E, 99.97))
V = S.to_level(E, REF).astype(np.float32)          # [H, cols] at COL_RATE
NC = V.shape[1]
BACK = S.backdrop(H, W).astype(np.float32)


def frame(t):
    xp = min(X0 + t * PPS, XP)
    xs = np.arange(W, dtype=np.float64)
    tau = t + (xs - xp) / PPS                       # time shown at each screen column
    c = tau * S.COL_RATE
    c0 = np.floor(c).astype(int); fr = (c - c0).astype(np.float32)
    ok = (tau >= 0) & (c0 + 1 < NC)
    c0c = np.clip(c0, 0, NC - 2)
    v = V[:, c0c] * (1 - fr) + V[:, c0c + 1] * fr
    age = (t - tau)                                  # seconds since this column was drawn
    vis = ok & (age >= 0)
    edge = np.clip(age * PPS / 2.5, 0, 1)            # anti-aliased leading edge
    v = v * (vis * edge)[None, :].astype(np.float32)
    # freshly drawn ink runs hot, then settles into the colour map
    heat = np.where(vis, np.exp(-np.maximum(age, 0) / 0.10), 0).astype(np.float32)
    v_hot = np.clip(v + 0.22 * v * heat[None, :], 0, 1)
    rgb = S.colorize(v_hot).astype(np.float32)
    img = BACK * (1 - np.clip(v * 3, 0, 1))[..., None] + rgb
    # moving time graticule (every 0.5 s), very faint, so empty sky still reads as scrolling
    for k in range(0, 7):
        xg = xp + (k * 0.5 - t) * PPS
        if 0 <= xg < W - 1 and k * 0.5 <= t:
            i = int(xg); f = xg - i
            img[:, i] += (1 - f) * np.array([0.004, 0.005, 0.014], np.float32)
            img[:, i + 1] += f * np.array([0.004, 0.005, 0.014], np.float32)
    # playhead: a thin warm line plus a hot "pen tip" where the current column has energy
    cur = V[:, int(np.clip(t * S.COL_RATE, 0, NC - 1))]
    xpi = int(xp); xf = xp - xpi
    prof = np.exp(-0.5 * ((xs - xp) / 1.1) ** 2).astype(np.float32)
    halo = np.exp(-0.5 * ((xs - xp) / 9.0) ** 2).astype(np.float32)
    line = 0.010 + 0.9 * cur ** 3
    img += line[:, None, None] * prof[None, :, None] * np.array([1.0, 0.85, 0.6], np.float32)
    img += (0.35 * cur ** 4)[:, None, None] * halo[None, :, None] * np.array([1.0, 0.55, 0.35], np.float32)
    out = S.bloom(img, 0.95)
    return S.to_srgb8(out)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        for a in sys.argv[1:]:
            Image.fromarray(frame(float(a))).save(os.path.join(S.SCR, f"fr_{a}.png"))
        sys.exit()
    aud = os.path.join(HERE, "audio.wav")
    mp4 = os.path.join(HERE, "spectrogram.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", aud, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "16", "-preset", "slow",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{DUR}",
           "-movflags", "+faststart", mp4]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(NF):
        t = (i + 0.5) / FPS
        p.stdin.write(frame(t).tobytes())
    p.stdin.close(); p.wait()
    print("wrote", mp4)
