# 02 · Moth Constellation

A sleeping face in profile, looking left, made of about 18,000 iridescent moths on true black. Light sweeps up the face, the eyelid (made of moths) half opens to show one great luminous moth as the eye, and the swarm dims around it while a ring of light spreads out. Then the lid closes and the face breathes out a plume of glitter and a few tiny moths.

## Technique
Everything is Python: numpy, numba, scipy and Pillow.

- **Face geometry (`face.py`).** The silhouette is a Catmull-Rom spline through hand-placed profile points (forehead, brow, nose, lips, chin, throat, nape). A height field is built from a distance-transform dome plus Gaussian features: brow ridge, eye socket, lid bulge and crease, cheekbone, nose, lips, mouth line, nasolabial fold, chin, jaw shadow, neck muscle, ear helix and concha. From it come the normals, a key light from upper left, a cool rim term, cavity occlusion and a contour flow field. The result is cached in `work/face.npz`.
- **Swarm layout (`render.py: build_scene`).** Moths are placed by rejection sampling on a density map: lit areas × focal spotlight × noisy fade toward the back of the head and the neck. There are five populations:
  - 6,400 surface moths, oriented along the contour flow blended with "up"
  - 10 large "hero" moths
  - about 900 rim moths along the front profile, which draw the silhouette
  - 9,000 deep micro-moths (2–6 px) for body and density
  - 1,150 loose moths dissolving off the back of the head and the crown, orbiting on periodic paths
  
  Colour script:
  - lit planes: rose-gold
  - midtones: ruby/magenta
  - shadows: sapphire/amethyst
  - rim: teal
  - lips: ruby
  - ear: magenta
  - accents: sparse emerald
- **Moth rasteriser (`raster.py`, numba).** Each moth is drawn per pixel. Fore and hind wings are rounded convex polygons (smooth-max of edge distances) in a pinned-specimen pose. Wing openness is foreshortened by the beat. The palette is a cyclic jewel palette shifted across the wing and by beat phase (iridescence). A sheen band travels along the wing as it beats, with a specular term on top. Each wing also has radial veins, a wavy postmedial line, a chequered margin fringe, eyespots (pupil, highlight, iris, rings) on larger moths, a furry segmented body and feathery antennae on the large ones. Scale glitter is re-seeded every drawing. The rasteriser also emits glint candidates weighted by sheen.
- **Glitter.** About 30–60k glint candidates per drawing are drawn by a star-filter renderer: a core plus a halo, and for the brightest a 4-, 6- or 8-point flare. Flare arms run up to 58 px with a chromatic fringe (red reaches further than blue). Flares are chosen by a fixed brightness threshold, so the travelling light raises their number where it passes.
- **Depth planes.**
  - far: twinkling micro-sparkle
  - subject: the swarm
  - near: soft saturated bokeh discs plus three large out-of-focus moths drifting on periodic paths (drawn at half resolution and blurred)
- **Motion. All of it is periodic over 4 s.**
  - Each moth beats 1–3 times per loop; loose moths beat 3–6 times.
  - Breathing scales and tilts the head ±1.6% and moves the loose cloud ±3.5%.
  - A diagonal light band sweeps up the face (reaching the eye at t = 0.30).
  - The lid opens from t = 0.37 to 0.49, holds, and closes by 0.74. The lid moths compress upward, the lash moths ride the lid line, and the eye moth is clipped to a wedge-shaped aperture in profile.
  - While the eye is open the swarm dims by about 35% and is warmed by the eye's glow, and a ring of light radiates outward.
  - Wing dust falls from the lower face and jaw as fading trails, using phase-offset particles so the loop is seamless.
  - The exhale (t = 0.53–1.0) releases a curling plume of glitter and 16 tiny moths.
- **Boil.** Every drawing re-seeds the glints, the scale glitter and the far-plane twinkle. Moth positions jitter by about 0.55 px, angles by about 2°, and hues drift slightly.
- **Post.** A thresholded multi-scale bloom, a filmic `1 − e^(−x)` tone curve, a small black-point toe so the background stays true black, and light grain. Encoded at 15 drawings per second with each drawing held for 2 frames (120 frames at 30 fps).

## Critique rounds
1. **First full drawing.** The face did not read: it was a blob of pastel confetti, and a wide unthresholded bloom made the background milky grey. Eyespots looked like cartoon "smiley" dots, antennae were scratchy yellow strokes, the open eye was a white blow-out, and the bokeh was grey and too large. **Fix:** thresholded bloom only and less haze. Added rim moths along the profile, the deep micro-moth layer and a focal spotlight. More moths and smaller hue noise. Smaller, subtler eyespots, and antennae only on large moths.
2. **The head reads, but the moths look like four-leaf clovers.** The lit brow was blown out to white, a single 400 px flare crossed the face, the colours ran in a green "rainbow", and the eye moth was invisible because the surface moths were drawn over it. **Fix:**
   - Rebuilt the wings as rounded polygons in a pinned-specimen pose, checked on a test sheet (`work/moth_test.png`), with veins, a postmedial line and a margin fringe.
   - Capped flare length.
   - Recoloured lit → mid as gold → rose → ruby → magenta → sapphire, so the transition no longer passes through green.
   - Moved the eye moth above the surface layer and below the lid, enlarged the aperture and darkened the eye socket.
3. **Glitter too sparse.** With the light sweep elsewhere the face looked like a matte painted mosaic. Glitter died on the shadow side, the back of the head was a uniform magenta mass with no rest areas, the closed eye did not read, and the dust looked like rain. **Fix:**
   - Many more glint candidates with a brighter base intensity, glints in shadow at a lower rate, and a wing specular term.
   - A darker, sparser back and neck.
   - A lid crease, a warm lid and gold lashes.
   - Dust as fading trails with short streaks.
4. **Eye reveal unreadable at full frame.** The sweep, the eye glow and the ring all peaked together and whited out the cheek. Flares chosen by rank clustered around the eye. The halo was green and fogged the black. **Fix:**
   - Retimed the sweep to pass before the lid opens.
   - The swarm now dims while the eye is open, and the eye glow multiplies rather than adds.
   - A warm amber halo, threshold-based flare selection, and glints suppressed in the socket except the eye moth's own.
5. **Polish.** Replaced the needle-like exhale spray with a curling glitter plume plus exhaled moths. Removed the residual bloom lift so the black is truly black (measured RGB 0 away from the head). Shortened the brow shadow band that read as a mask slit. Kept bokeh off the head. Increased the breathing amplitude.

## Render time
About 3–5 s per drawing once compiled, plus about 25 s of numba JIT on the first drawing per process. The full 60 drawings take about 2.5 min wall-clock with 2 `nice` workers (about 2.5 min CPU in total). Peak memory is about 0.5 GB per worker (measured 492 MB RSS).

Reproduce with `python3 face.py` (optional, it is auto-cached), then `work/run_frames.sh`, then `ffmpeg -framerate 15 -i work/frames/f_%03d.png -vf fps=30 -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart -an out/clip.mp4`.

## Honest weaknesses
- **The face is generic and slightly mannequin-like.** The profile reads clearly, but the features (lips, nostril, ear) are soft. It reads as "a head made of moths" more than a specific, tender sleeping face.
- **The eye reveal is small.** The eye is about 70×30 px, so at full frame it reads as a warm glowing eye with a few blue eyespot "pupils". You only see that it is a moth (wing colour, several eyespots, the body as a slit) at close inspection.
- **Individual moths are only legible in crops.** At full frame the swarm reads as a glittering jewel-tone texture. The large hero moths are too few to carry the "moths" read at a glance.
- **The diagonal light sweep is fairly broad**, and the ring wave from the eye is subtle. It reads more as "the face brightens then dims" than as a crisp wave.
- **The back of the head and neck** are a lot of similar mid-value magenta speckle. The dissolve is effective but not very varied.
- **The near-plane bokeh** is a little sparse, and the blurred foreground moths are the only strong depth cue in front of the subject.
