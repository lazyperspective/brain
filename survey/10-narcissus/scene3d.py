"""3D pass: story timing, ripples, per-frame ray-march into cached buffers."""
import os, sys, math, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdf, rig
import cam as C

LOOP = 8.0
FPS = 30
NF = 240
GW, GH = 270, 338          # dither cell grid (4px cells on 1080x1350)
SS = 2
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'work', 'cache')


def sstep(a, b, x):
    if b == a:
        return 1.0 if x >= b else 0.0
    u = min(max((x - a) / (b - a), 0.0), 1.0)
    return u * u * (3 - 2 * u)


# ---------------------------------------------------------------- story
def story(t):
    """t in [0, 8). returns dict with lag (s), gaze (0..1), head turn of the reflection"""
    t = t % LOOP
    lag = 0.62 * sstep(1.6, 4.6, t) * (1 - sstep(6.9, 7.8, t))
    gaze = sstep(4.9, 5.7, t) * (1 - sstep(6.8, 7.6, t))
    return dict(lag=lag, gaze=gaze)


# petals: (land time, x, z, fall duration, seed)
PETALS = [(0.6, 0.62, 0.62, 3.2, 1), (2.4, -0.18, 0.95, 3.6, 2), (3.9, 0.30, 1.25, 3.0, 3),
          (5.3, 0.78, 0.36, 3.4, 4), (6.9, -0.42, 0.70, 3.3, 5), (7.6, 0.12, 0.48, 2.8, 6)]
TOUCH_T = 1.3      # fingertip meets the water


def ripples(t, lag=0.0):
    rows = []
    for (tl, x, z, fd, sd) in PETALS:
        age = (t - tl) % LOOP
        amp = 0.0035 * math.exp(-age * 0.55) * (1 - sstep(6.5, 7.9, age))
        rows.append([x, z, age, amp, 0.045, 0.16])
    # fingertip contact: ring spreads from under the hand (the reflection sees it late as well)
    tip = rig.build_tip(t)
    age = (t - TOUCH_T) % LOOP
    amp = 0.0045 * math.exp(-age * 0.45) * (1 - sstep(6.0, 7.9, age))
    rows.append([tip[0], tip[2], age, amp, 0.05, 0.14])
    return np.array(rows, np.float64)


def petal_state(t, p):
    """3D position of a petal, its tumble angle, and alpha. p = PETALS entry"""
    tl, x, z, fd, sd = p
    rel = (t - tl) % LOOP            # time since landing
    pre = LOOP - rel                 # time until landing (if falling)
    rng = np.random.RandomState(sd)
    ph0 = rng.rand() * 6.28
    if pre < fd:
        u = 1 - pre / fd            # 0 at top .. 1 at landing
        y = 1.25 * (1 - u) ** 1.15
        sway = 0.10 * math.sin(u * 7.0 + ph0) * (1 - u * 0.6)
        dz = 0.05 * math.cos(u * 5.0 + ph0)
        pos = np.array([x + sway - 0.12 * (1 - u), max(y, 0.0), z + dz])
        tumble = u * 9.0 + ph0
        alpha = sstep(0.0, 0.12, u)
        return pos, tumble, alpha, False
    # floating
    drift = rel * 0.012
    pos = np.array([x + drift, 0.0, z + 0.3 * drift])
    alpha = 1 - sstep(2.5, 4.0, rel)
    return pos, 1.3 + 0.1 * math.sin(rel), alpha, True


WAVE = 0.00025


def render3d(fi, ss=SS, gw=GW, gh=GH, verbose=False):
    t = fi / FPS
    st = story(t)
    camv = C.make_cam(C.CAM_POS, C.CAM_TGT, C.VFOV)
    mc = C.CAM_POS.copy(); mc[1] = -mc[1]
    pa, ca, ea, JA = rig.build(t)
    pb, cb, eb, JB = rig.build(t, lag=st['lag'], gaze=st['gaze'], mirror_cam=mc)
    rip = ripples(t)
    ph = 2 * math.pi * t / LOOP
    t0 = time.time()
    tone, acc, wat, cov, dep = sdf.render(pa, ca, ea, pb, cb, eb, camv, gw, gh, ss, ph, C.LIGHTS, rip, WAVE)
    if verbose:
        print('frame', fi, 'march %.1fs' % (time.time() - t0))
    # inset cameras (rendered at higher detail), rolled so the face stands upright
    ins = {}
    full_th = math.tan(math.radians(C.VFOV) / 2)
    hA = JA['head'] + JA['Mh'] @ np.array([0, -0.02, 0.03])
    upA = JA['head'] + JA['Mh'] @ np.array([0, 0.10, 0.03])
    hB = JB['head'] + JB['Mh'] @ np.array([0, -0.02, 0.03])
    upB = JB['head'] + JB['Mh'] @ np.array([0, 0.10, 0.03])

    def roll_for(p0, p1, mirror):
        f = C.mirror_project if mirror else C.project
        a2 = f(camv, p0, 1080, 1350); b2 = f(camv, p1, 1080, 1350)
        d = b2 - a2   # image-space up vector of the face (y down)
        return math.atan2(d[0], -d[1]), a2
    rA, pA = roll_for(hA, upA, False)
    rB, pB = roll_for(hA, upA, True)       # expected reflection
    rBa, pBa = roll_for(hB, upB, True)     # actual reflection
    eyeB = (JB['eyeR'] + JB['eyeL']) / 2
    mirror = lambda q: np.array([q[0], -q[1], q[2]])
    real = (pa, ca, ea, pb, cb, eb)
    ideal = (pa, ca, ea, pa, ca, ea)
    jobs = (('insA', hA, rA, 80, real),
            ('insB', mirror(hA), rB, 80, real),
            ('insE', mirror(eyeB), rBa, 30, real),
            ('insX', mirror(hA), rB, 80, ideal))
    for name, tgt, roll, half, sets in jobs:
        vf = 2 * math.degrees(math.atan(full_th * half / 675.0))
        cw = C.make_cam_roll(C.CAM_POS, tgt, vf, roll)
        out = sdf.render(*sets, cw, 56, 56, 2, ph, C.LIGHTS, rip, WAVE)
        ins[name] = out[0]; ins[name + '_acc'] = out[1]; ins[name + '_cov'] = out[3]
        ins[name + '_roll'] = np.array([roll])
    ins['insA_box'] = np.r_[pA - 80, pA + 80]
    ins['insB_box'] = np.r_[pB - 80, pB + 80]
    keys = dict(ins)
    for k in ('head', 'eyeR', 'eyeL', 'nose', 'chin', 'crown', 'mouth', 'tipL', 'kneeR', 'kneeL', 'shR', 'shL',
              'elbL', 'wrR', 'wrL', 'hip', 'neck'):
        keys['A_' + k] = JA[k]
        keys['B_' + k] = JB[k]
    return dict(tone=tone, acc=acc, wat=wat, cov=cov, dep=dep, **keys)


def cached(fi, ss=SS):
    os.makedirs(CACHE, exist_ok=True)
    fn = os.path.join(CACHE, 'f%03d.npz' % fi)
    if os.path.exists(fn):
        return dict(np.load(fn))
    d = render3d(fi, ss)
    np.savez_compressed(fn, **d)
    return d


if __name__ == '__main__':
    a, b = int(sys.argv[1]), int(sys.argv[2])
    step = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    for fi in range(a, b, step):
        t0 = time.time()
        cached(fi)
        print(fi, '%.1fs' % (time.time() - t0), flush=True)
