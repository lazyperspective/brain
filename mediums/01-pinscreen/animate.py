"""Animate the pinscreen: face -> mountains (+ lit window) -> face, 150 frames.

python3 animate.py            # full clip piped to ffmpeg -> out/clip.mp4
python3 animate.py 0 40 75    # just these frames as PNGs in work/
"""
import sys, time, subprocess
import numpy as np
from scipy import ndimage as ndi
from PIL import Image
import render as R
from scene import noise, smoothstep, EYE, XX, YY

N = 150
sc = np.load('work/scene.npz')
FACE, MOUNT, RECT, GLOW = sc['face'], sc['mount'], sc['rect'], sc['glow']
H, W = FACE.shape

# melt flow: mostly downward, like warm wax sliding, with a lateral swirl
SKYFIX = smoothstep(560, 700, YY)       # the sky and moon never move
MX = ((16 * noise(150, 901) + 7 * noise(60, 902)) * SKYFIX).astype(np.float32)
MY = ((30 + 16 * noise(150, 903) + 7 * noise(60, 904)) * SKYFIX).astype(np.float32)
# the change spreads out from her closed eye ...
de = np.hypot(XX - EYE[0], (YY - EYE[1]) * 0.8)
de = de / de.max()
DL_OUT = np.clip(0.62 * de ** 0.8 + 0.08 * noise(120, 905), 0, 0.68).astype(np.float32)
# ... and on the way back closes in on it, the eye settling last
DL_IN = np.clip(0.62 * (1 - de) ** 1.2 + 0.08 * noise(120, 906), 0, 0.68).astype(np.float32)

F_OUT = (12, 66)    # face -> mountains
F_IN = (98, 147)    # mountains -> face
WIN_ON = (70, 80)
WIN_OFF = (92, 100)


def local_progress(f, span, delay):
    tau = (f - span[0]) / float(span[1] - span[0])
    s = np.clip((tau - delay) / 0.32, 0, 1)
    return s * s * (3 - 2 * s)


LEVELS = np.array([0, 5, 12, 24, 42, 70], np.float32)


def drip_stack(img):
    """img smeared downward (as if running) by each length in LEVELS."""
    c = np.cumsum(np.vstack([np.zeros((1, W), np.float64), img.astype(np.float64)]), axis=0)
    out = []
    for L in LEVELS:
        n = int(L)
        if n < 1:
            out.append(img.astype(np.float32))
            continue
        ys = np.arange(H)
        lo = np.clip(ys - n, 0, None)
        sm = (c[ys + 1] - c[lo]) / (ys + 1 - lo)[:, None]
        out.append(sm.astype(np.float32))
    return np.stack(out)


STACK = {}


def smear(name, img, length):
    if name not in STACK:
        STACK[name] = drip_stack(img)
    st = STACK[name]
    fi = np.interp(length, LEVELS, np.arange(len(LEVELS))).astype(np.float32)
    i0 = np.clip(np.floor(fi).astype(int), 0, len(LEVELS) - 2)
    fr = fi - i0
    a = np.take_along_axis(st, i0[None], 0)[0]
    b = np.take_along_axis(st, (i0 + 1)[None], 0)[0]
    return a * (1 - fr) + b * fr


def warp(img, s, sign):
    yc = YY + sign * s * MY
    xc = XX + sign * s * MX
    return ndi.map_coordinates(img, [yc, xc], order=1, mode='nearest')


def morph(A, B, s, na, nb):
    drip = 70.0 * SKYFIX
    Aw = warp(smear(na, A, drip * np.sin(0.5 * np.pi * s)), s, -1.0)
    Bw = warp(smear(nb, B, drip * np.cos(0.5 * np.pi * s)), 1.0 - s, 1.0)
    w = smoothstep(0.25, 0.75, s)
    C = Aw * (1 - w) + Bw * w
    soft = np.sin(np.pi * s)
    Cb = ndi.gaussian_filter(C, 3.5)
    C = C * (1 - 0.6 * soft) + Cb * 0.6 * soft
    # the pins in the moving front are pushed out before they settle again
    C = C * (1 - 0.22 * soft * SKYFIX)
    return C, soft


def window_level(f):
    a = smoothstep(WIN_ON[0], WIN_ON[1], f)
    b = 1 - smoothstep(WIN_OFF[0], WIN_OFF[1], f)
    return float(a * b)


def frame_light(f):
    soft = np.zeros((H, W), np.float32)
    if f < F_OUT[0] or f >= F_IN[1]:
        light = FACE.copy()
    elif f <= F_OUT[1]:
        s = local_progress(f, F_OUT, DL_OUT)
        light, soft = morph(FACE, MOUNT, s, 'face', 'mount')
    elif f < F_IN[0]:
        light = MOUNT.copy()
    else:
        s = local_progress(f, F_IN, DL_IN)
        light, soft = morph(MOUNT, FACE, s, 'mount', 'face')
    wl = window_level(f)
    if wl > 0:
        # pins in the window slide back first; the glow spreads after
        light = np.maximum(light, RECT * min(1.0, wl * 1.4))
        light = light + 0.26 * GLOW * wl * (1 - RECT)
    return np.clip(light, 0, 1), soft


def render(f):
    light, soft = frame_light(f)
    L = R.lightness_to_L(R.to_pins(light))
    rng = np.random.default_rng(5000 + f)
    boil = R.to_pins(soft) * rng.normal(0, 1, L.shape).astype(np.float32) * 0.18 * R.PS
    L = np.clip(L + R.LJIT * 0.35 + boil, 0, None).astype(np.float32)
    return R.film(R.shade(L), f)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        for a in sys.argv[1:]:
            f = int(a)
            t = time.time()
            Image.fromarray(render(f)).save(f'work/frame_{f:03d}.png')
            print(f, time.time() - t, flush=True)
        sys.exit()
    t0 = time.time()
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{W}x{H}', '-r', '30', '-i', '-', '-c:v', 'libx264', '-preset', 'slow',
           '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-threads', '1',
           '-an', 'out/clip.mp4']
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in range(N):
        img = render(f)
        p.stdin.write(img.tobytes())
        if f % 10 == 0:
            print(f, round(time.time() - t0, 1), flush=True)
    p.stdin.close()
    p.wait()
    print('total', time.time() - t0)
