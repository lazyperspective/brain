# Survey: shared brief (batch 2, five pieces)

Five animated loops in one shared format, each a different surreal mythic scene. The format is inspired by the two clips in `refs/` (two philosophers under a tree in green, and a herald angel with cherubs in ice blue). Study how they work, then make something richer, more complex and more nuanced than they are. Never copy their subjects or compositions.

## The format (what the references do)
- **Dithered sculpture.** Classical, marble-statue-like figures and scenes rendered as single-hue pixel dither on pure black: square pixel dots on a coarse grid, varying in density and brightness to model form, from deep-tone stipple to near-white highlights. It reads like a 1-bit engraving made of light. One hue per piece (green, ice blue, and so on).
- **Starfield.** Black background with fine stars, and a few brighter 4-point twinkle stars.
- **Analysis overlay (the HUD).** Thin white and grey construction geometry over the image: golden-ratio rectangles and spiral, dashed circles and ellipses, guide lines. Saturated blue dots travel along the geometry and are joined by thin lines. Tiny monospace labels show live-updating coordinates ("x: 212 y: 238"). Command labels in caps ("LOCK UPPER HAND", "SEEK LEFT FLAMES", "ZOOM RIGHT FOOT") point at details with small brackets. Small inset windows show zoomed crops of the actual image with their own captions.
- **Motion.** The dither shimmers subtly, dots orbit, labels update, insets cycle between targets, stars twinkle. The figures themselves barely move.

## Push it further (this is the point)
- **The figures move.** Real, slow, sculptural motion: drapery ripples, a head turns, wings stir, hair or snakes move, water flows. Still statues are not enough.
- **The HUD tells a story.** The analysis is not decoration: over the loop the machine searches, locks on, compares and discovers something about the scene (described per scene), and its labels, insets and geometry follow that arc. All text must be crisp, legible and meaningful, never random.
- **Depth.** At least two dither planes with parallax or depth-of-field difference (for example foreground figure and background), plus particles in the dither style (sparks, feathers, dust).
- **Two inks allowed.** Your main hue plus at most one accent colour used sparingly for the story's key moment. The HUD stays white, grey and saturated blue.
- **Richer geometry.** Construction lines that actually relate to the composition (they find the figure's real proportions, gaze lines, trajectories), not generic shapes.

## Where things go
- Work only inside your own folder, `survey/NN-slug/`. You may read `survey/BRIEF.md` and `survey/refs/` (extract frames from the clips with ffmpeg; frame sheets and a detail crop are also there). Do not read, list or search anything else in this repository or the home directory. Do not use git.
- Code in `NN-slug/`, scratch and frames in `NN-slug/work/`, finals in `NN-slug/out/`.

## Rules
- **Everything is drawn by code.** No image models, no downloaded images, models or textures, no reference pixels sampled into the output. The figures must be built by you, for example as signed-distance-field sculptures ray-marched to a depth and normal buffer and then dithered. Take real care with the figures: anatomy, drapery folds and faces carry the piece.
- **Fonts:** system fonts only, for example `/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf` or the JetBrains Mono files in `/usr/share/fonts/truetype/jetbrains-mono/`.
- **Tools:** Python 3 with numpy, numba, Pillow and scipy, or JavaScript with Canvas/WebGL in headless Chromium through Playwright (`require('playwright')` works; `chromium.launch()` needs no options). ffmpeg is installed. No GPU.
- **Format:** 1080×1350 (4:5 portrait), 30 fps, 240 frames (8.0 s), seamless loop: every motion and every HUD cycle is periodic over 8 s.
- **Machine:** 4 cores and 15 GB RAM shared with four other agents. Run renders under `nice`, use at most 2 worker processes, keep memory under 2.5 GB, and keep your folder under 300 MB. Delete PNG frame sequences after encoding. Cache expensive 3D renders so the per-frame cost is mostly dithering and overlay.

## Quality bar
It should look like a real, striking piece of digital art someone would stop scrolling for, not a code demo. Before animating:
1. Render one full-resolution frame.
2. Look at it at full size and at crops, and compare it honestly against the references and the "push it further" list: are the figures beautiful and readable as sculpture, is the dither crisp and well-toned, is the HUD clean, legible and meaningful, is there depth?
3. Write down what is weak, fix it, and repeat. At least 3 rounds; more while it still looks like code.
Then animate, and check several frames plus the loop seam.

## Deliverables per piece
- `out/clip.mp4`: 1080×1350, 30 fps, 240 frames, H.264 CRF 18, yuv420p, +faststart, no audio.
- `out/still.png`: the best frame at full resolution.
- `NOTES.md`: technique, critique rounds (what was weak and what changed), render time, honest weaknesses.

## The five pieces

### 06-icarus
Hue: amber gold; accent: white-hot. Icarus mid-fall, arms flung back, wax wings coming apart, a vast sun disc above.
Motion: feathers peel away and drift as dither particles; drapery and hair stream upward; the sun's corona churns.
HUD story: the machine plots his trajectory: a parabola, velocity labels, "SEEK WING ROOT", "MELT POINT", a countdown. At the end it recalculates and finds he is not falling but rising: the arc inverts.

### 07-medusa
Hue: jade green; accent: crimson. A bust of Medusa, eyes lowered, every snake of her hair alive.
Motion: the snakes coil and weave; her chest rises with breath; a few stone flakes drift off her shoulder.
HUD story: the machine tracks each snake ("LOCK SERPENT 07"), maps her face geometry, and repeatedly warns "AVOID GAZE". At the climax her eyes lift toward the viewer and the insets turn to stone one by one (their dither freezes and greys).

### 08-orpheus
Hue: violet; accent: pale gold. Orpheus climbs a long stair out of the underworld with his lyre; behind and below him, Eurydice follows as a fainter figure.
Motion: he climbs in place; the lyre strings vibrate; her figure flickers between solid and sparse dither.
HUD story: the machine measures the distance between them, "DO NOT TURN", a heartbeat-like signal; one inset watches his head angle. The tension builds as his head angle creeps toward turning, and the loop resets just before.

### 09-labyrinth
Hue: cyan; accent: blood red. A top-down view into the Cretan labyrinth: high dithered walls, Theseus as a tiny figure with a thread, and the Minotaur's silhouette somewhere in the dark.
Motion: Theseus moves along a corridor; torchlight flickers; the thread trails behind him.
HUD story: the machine solves the maze live: search-tree lines branch through the corridors, dead ends are struck out, "PATH FOUND", then "TARGET MOVING" as the Minotaur shifts and the solution re-routes.

### 10-narcissus
Hue: pearl white with a cold blue tint; accent: narcissus yellow. Narcissus kneels at a pool, leaning toward his reflection; the reflection fills the lower half.
Motion: the water ripples and the reflection warps; petals fall into the pool; his hair stirs.
HUD story: the machine compares the figure and the reflection with mirrored geometry, "SYMMETRY 99.8%", and slowly finds the reflection disagreeing: it moves a moment late, then its eyes look up at the viewer while his stay down.
