# Slit-Scan Time

A ferris wheel at dusk, with walkers on a reflective plaza. Each column of the frame is a different moment in time. The first 0.4 s is ordinary footage. Then the time displacement sweeps in: the spokes bend into a swirling dome of light trails, gondolas smear into tilted slabs, and walkers stretch into liquid figures with flared, smeared legs. Source time keeps running throughout, so the sculpture flows.

## Files
- `slitscan.mp4`: 1080×1350, 30 fps, 3 s, H.264 CRF 16
- `slitscan.png`: still (frame 84, full effect)
- Code: `scene.py` (procedural scene and renderer), `render.py` (timeline and encode)

## How it works
- **Rendered directly in slit-scan space.** The scene is analytic, so every pixel is evaluated at its own source time `tau(x) = t - k·(x - W/2)`. That makes `output(x,y) == source(x, y, tau(x))` exact. There is no frame buffer and no temporal staircase between columns, and nothing is written to disk.
- **The wheel is evaluated in its rotating frame.** The angle `phi - omega·tau(x)` is computed per column, and spokes, truss, rim and spoke bulbs are fields of that angle. Gondolas hang upright with their own swing, and each one is placed at its column's moment. Rendering is 2× horizontally supersampled.
- **Light trails are exact.** Each slit has an exposure window. Averaging a gaussian bulb over the arc it sweeps has a closed form (erf), so bulbs become smooth continuous streaks rather than dotted copies. The exposure rises from 1/60 s to 0.3 s along with the displacement.
- **Walkers** are capsule-SDF silhouettes with a walk cycle and bob, rendered per column at `tau(x)`. Leftward walkers stretch by `1/(1+v·k)` (≈2–3×) and rightward ones compress. Glowing balloons smear into coloured ovals.
- **Look**: a seven-stop dusk gradient sky with a sun glow, faint cloud streaks and early stars. There is a skyline silhouette with lit windows, and the plaza carries a blurred, fading mirror reflection. Chase lights run on the rim, pulses travel out along the spokes, and gondola windows glow warm. On top of that: three-scale bloom, ACES tone map, vignette and dither against banding.
- **Timeline**: k = 0 for 0.4 s. Then a smootherstep ramp over 1.6 s up to 5.5 s of source time spread across the frame width, which holds to the end.

## Weaknesses
- The walkers are the weakest part. They are flat black silhouettes, and at full displacement some fuse into chunky blob shapes ("mermaid tails", box-like torsos) rather than graceful liquid ribbons. A stronger setting (ΔT ≥ 7 s) made them uglier, so I capped it at 5.5 s.
- The long exposure on the rim merges the rim bulbs into a solid glowing ring. It is beautiful, but it reads partly as "long exposure" rather than purely as slit-scan. The bending spokes carry the slit-scan read.
- Bloom is applied in output space after the slit-scan rather than per slit. Physically that's a simplification, though it isn't visible.
- The dark steel structure isn't exposure-smeared, only the lights are. That's stylistic.
- There's no carousel, only the ferris wheel. The brief offered either.
- Render speed is ~9 s per frame per core (about 8 min for 90 frames with 2 workers).
