"""Procedural dark-stained walnut board (linear RGB albedo + a satin-sheen mask)."""
import numpy as np
from scipy import ndimage as ndi

W, H = 1080, 1920


def noise(rng, gh, gw, H=H, W=W, order=3):
    """Smooth value noise: random grid of (gh, gw) cubic-upsampled to (H, W)."""
    g = rng.standard_normal((gh + 3, gw + 3)).astype(np.float32)
    yy = np.linspace(1, gh + 1, H, dtype=np.float32)
    xx = np.linspace(1, gw + 1, W, dtype=np.float32)
    Y, X = np.meshgrid(yy, xx, indexing="ij")
    return ndi.map_coordinates(g, [Y, X], order=order, mode="nearest").astype(np.float32)


def make_wood(seed=21):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    albedo = np.zeros((H, W, 3), np.float32)
    sheen = np.zeros((H, W), np.float32)
    height = np.zeros((H, W), np.float32)   # small relief for grain (used for spec breakup)

    seams = [0, 372, 731, W]
    plank_tint = [np.array([1.0, 1.0, 1.0]), np.array([1.08, 1.0, 0.93]), np.array([0.94, 0.97, 1.02])]
    for p in range(3):
        x0, x1 = seams[p], seams[p + 1]
        sl = (slice(None), slice(x0, x1))
        xs, ys = x[sl], y[sl]
        pw = x1 - x0
        # big warp field following the log (stretched vertically)
        warp = noise(rng, 5, 2, H, pw) * 14 + noise(rng, 40, 6, H, pw) * 1.5
        cath = [True, False, True][p]
        cx = x0 + pw * (rng.uniform(0.4, 0.6) if cath else rng.choice([-1.2, 2.2]))
        d0 = rng.uniform(60, 140) if cath else rng.uniform(200, 400)
        slope = rng.uniform(0.10, 0.16) * rng.choice([-1, 1])
        D = np.abs(d0 + slope * (ys - rng.uniform(0, H)) + noise(rng, 3, 2, H, pw) * 25)
        rho = np.sqrt((xs + warp - cx) ** 2 + D ** 2)
        freq = rng.uniform(0.11, 0.15)
        g = rho * freq + noise(rng, 14, 4, H, pw) * 0.25
        f = g - np.floor(g)
        ring = f ** 2.6                                   # earlywood light -> latewood dark, sharp reset
        ring = ring * (1 - np.clip((f - 0.965) / 0.035, 0, 1))
        # fine fibre streaks running with the grain
        st1 = noise(rng, 30, pw // 2, H, pw, order=1)
        st2 = noise(rng, 90, pw // 1, H, pw, order=1)
        streak = 0.6 * st1 + 0.4 * st2
        # pores: sparse dashes stretched along the grain
        pr = (rng.random((H, pw)) > 0.9965).astype(np.float32)
        pores = ndi.gaussian_filter(pr, (5.0, 0.6)) * 9.0
        pores = np.clip(pores, 0, 1)
        # medullary flecks / colour drift
        drift = noise(rng, 5, 3, H, pw)
        dark = 0.36 * ring + 0.20 * streak + 0.10 * drift + 0.55 * pores
        early = np.array([0.075, 0.038, 0.020], np.float32) * plank_tint[p]
        late = np.array([0.022, 0.010, 0.005], np.float32) * plank_tint[p]
        t = np.clip(0.25 + dark, 0, 1)[..., None]
        col = early * (1 - t) + late * t
        # stain soaks into latewood slightly redder
        col *= (1 + 0.10 * np.array([0.3, -0.1, -0.3], np.float32) * t)
        albedo[sl] = col
        # satin finish shimmer: chatoyance follows streaks
        sheen[sl] = 0.65 + 0.35 * np.clip(0.5 + 0.8 * streak - 0.6 * pores, 0, 1.2)
        height[sl] = ring * 0.6 + streak * 0.2
        # seam
    for sx in seams[1:-1]:
        d = np.abs(x - sx + 0.5)
        gap = np.exp(-(d / 1.1) ** 2)
        albedo *= (1 - 0.85 * gap)[..., None]
        # slight eased edge highlight on the left lip of each plank (light from upper left)
        lip = np.exp(-((x - (sx + 2.2)) / 1.2) ** 2)
        sheen += lip * 0.8
    # broad blotchy stain absorption
    blot = noise(rng, 12, 7)
    albedo *= (1 + 0.12 * blot)[..., None]
    return albedo.astype(np.float32), sheen.astype(np.float32), height.astype(np.float32)


if __name__ == "__main__":
    import time, sys
    from PIL import Image
    t0 = time.time()
    a, s, h = make_wood()
    print("wood", time.time() - t0)
    img = np.clip(a * 6.0, 0, 1) ** (1 / 2.2)
    Image.fromarray((img * 255).astype(np.uint8)).save(sys.argv[1] if len(sys.argv) > 1 else "work/wood_test.png")
