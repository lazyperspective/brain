# Magic Eye Movie

An animated autostereogram. At first glance it's a seigaiha wave-and-scale ocean pattern. Diverge your eyes ("look through" the screen) and a humpback whale swims out of the screen. It beats its flukes twice and turns its nose toward you, with bubbles floating in front of it and behind it.

## Files
- `magiceye.mp4`: 1080×1350, 30 fps, 3 s, H.264 CRF 16
- `magiceye.png`: still (frame 45)
- `depth_preview.mp4`: the depth map video (white = near), so viewers know what to look for
- `decoded.png`: depth recovered from the **encoded mp4** for frames 10, 45 and 80 (top row) above the ground truth (bottom row)
- `decoded_frame45.png`: the full-size decoded depth of the still
- Code: `texture.py` (pattern), `whale.py` (SDF depth), `stereo.py` (stereogram + decoder), `render.py`, `verify.py`

## How it works
- **Depth**: an SDF whale, sphere-traced in numpy with an orthographic camera. The body is a tapered tube with a travelling fluke wave. It has swept fluke lobes, long humpback pectorals and a dorsal fin, joined with smooth-min. Eight spheres act as bubbles at depths from 0.24 to 0.97. Over the clip the whale climbs a gentle arc, yaws its nose toward the viewer and comes forward in depth.
- **Stereogram**: the Thimbleby/Inglis/Witten separation `s = E(1-μz)/(2-μz)`, with a far-plane period P = 120 px (W/9) and μ = 0.30. The separation is therefore 120 → 98.8 px, a moderate ~18% range. Each pixel's pair is centred on the depth sample, so the whale appears where the depth map puts it. The image is built centre-out to halve distortion, and the seed strip adapts per row, so there is no unconstrained seam.
- **No flicker**: each pixel carries a continuous texture coordinate `u`, copied with circular sub-pixel interpolation from its partner. Every frame samples the same fixed, band-limited (4× horizontal) texture with `u`. Only the depth-driven shifts change between frames. Mean frame-to-frame change is 0.89/255. For comparison, two decorrelated arrangements of this same pattern differ by ~45/255, which is roughly what regenerating the pattern every frame would produce.
- **Texture**: tileable in x with period exactly P (integer-frequency plane-wave noise, wrapped distances). It combines marbled water, contour "current" lines, ~560 irregular seigaiha wave-scales layered by y, coral sprigs and plankton sparkles. A vertical gradient runs from lit turquoise at the top to deep indigo at the bottom. That gradient is free, because vertical change never breaks horizontal matching. A random layout avoids internal sub-periods that would cause false fusion depths.
- **Decoder**: for each pixel, SSD over a 13×13 window across offsets 90–124 px. The argmin gets parabolic sub-pixel refinement, is inverted to depth and is moved to the pair midpoint.

## Verification (decoded from the encoded H.264 file)
| frame | median abs err | px within 0.05 | whale/bubble px within 0.05 | corr |
|---|---|---|---|---|
| 10 | 0.0002 | 98.7% | 87.2% | 0.951 |
| 45 | 0.0002 | 98.8% | 87.2% | 0.955 |
| 80 | 0.0002 | 98.8% | 87.1% | 0.960 |

The misses are silhouette edges and the occluded crescents beside near bubbles, which is normal for autostereograms.

## Weaknesses
- I can't free-view it myself. The decoder proves the geometry, but I haven't confirmed by eye how comfortable it is to fuse.
- There is no hidden-surface removal, so a thin occluded crescent sits beside each near bubble.
- The usual "echo" outlines of the whale repeat to the right and left every period. Look closely and you can see a faint whale-shaped seam in the pattern.
- On a phone the 120 px period is only ~7 mm. That makes it easy to diverge, but the depth detail is subtle at that size.
- The whale's head is a little pointed compared with a real humpback, and the far fluke lobe sits almost at background depth.
