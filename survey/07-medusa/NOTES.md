# 07 · Medusa

Jade dithered bust of Medusa with eyes lowered and twenty live serpents for hair. In the
background is Perseus' polished shield. An analysis machine tracks the serpents, maps her face
and keeps warning AVOID GAZE. At the climax she lifts her eyes to the viewer, her irises burn
crimson and the four inset feeds turn to stone one after another. They then crumble and
recalibrate, and the loop starts again.

Outputs: `out/clip.mp4` (1080×1350, 30 fps, 240 frames, H.264 CRF 18, yuv420p, faststart),
`out/still.png` (frame 188: eyes on the viewer, all four feeds petrified).

## Technique

Everything is computed. No image is sampled.

- **Bust (`bust.py`).** A signed-distance sculpture built from about 60 smooth-unioned and
  smooth-subtracted ellipsoids, capsules and round cones, and ray-marched in numba.
  - Head: a classical oval face with a Greek profile, sockets, eyelid shells cut by
    elevation planes, eyeballs with a drilled pupil and an engraved iris ring, sculpted lips
    with a cupid's bow, philtrum, nostrils and mentolabial sulcus.
  - Hair: wavy locks fanning from a centre part.
  - Body: neck, sternocleidomastoid, trapezius, clavicles, deltoids, breasts and a curved
    bust cut. A garment is modelled as a thickened shell over the body, limited to a
    diagonal region, with folds radiating from a round brooch on her left shoulder.
  - The marcher writes G-buffers (depth, normal, position, material, SDF ambient occlusion and
    a soft shadow from an improved penumbra estimate). These are cached at full resolution.
  - The eye window is cached for 13 eye states. Lid aperture and gaze pitch and yaw are
    interpolated from the lowered pose to the pose that looks at the camera.
  - A light-space depth map of the bust is also cached, so it can shade the snakes.
- **Serpents (`snakes.py`).** There are 20 snakes: 12 in the front crown and 8 in a smaller
  back layer behind the head.
  - Each centreline is integrated from curvature and torsion. A base S-curve has a travelling
    sine wave added on top (one cycle per loop), so the snakes slither and stay periodic.
  - The centrelines are pushed out of an ellipsoid in front of the face and then smoothed.
  - Bodies are rasterised as z-buffered sphere chains with exact sphere normals. Heads are
    analytic ray–ellipsoid intersections: skull, snout, an optional open jaw and sunken eyes.
  - The snake angle around the body drives a dorsal diamond pattern.
  - A per-frame light-space splat gives snake-on-bust and snake-on-snake shadows, filtered
    with 3×3 PCF.
- **Shading and dither (`render.py`).**
  - Lighting: a key light from the upper left, fill, rim and a weak specular term. AO comes
    from the cached SDF plus two screen-space depth AO terms.
  - A cavity/convexity term from the divergence of the screen-space normals engraves creases,
    hair grooves and fold valleys.
  - Pixels just behind a nearer silhouette go black. These cut-lines keep overlapping serpents
    readable.
  - A soft spotlight on the face gives chiaroscuro. The bust fades out at the bottom.
  - Dither: a 4 px cell grid with 3 px square dots and 8×8 Bayer. Below a threshold, tone is
    carried by dot density. Above it, tone is carried by four jade inks with dithered
    transitions. The dots shimmer with a periodic per-cell jitter.
  - Breathing is an image-space lift and widening of the chest buffers, two breaths per loop.
  - Stone flakes are rotating rectangles that peel off the cracked right shoulder (Voronoi
    fractures and chipped pits). They are drawn into the luminance buffer, so they are
    dithered with the figure.
- **Depth.** There are five planes:
  1. The starfield, with slight parallax.
  2. Perseus' shield, a relief height field (rim, running-wave band, flutes, boss). It is
     dithered on a coarser 6 px grid, dimmer and blurred, and drifts with parallax.
  3. The back layer of serpents.
  4. The bust and front serpents.
  5. A few large out-of-focus motes on an 8 px grid, right in front of the lens.
- **Accent.** Crimson appears only in her irises from the moment she looks up. The eyeballs
  also glow from inside, and the iris cells take crimson inks with a one-cell halo.
- **HUD (`hud.py`).** White, grey and saturated blue only.
  - Geometry is drawn at 2× and downsampled for antialiasing. Text is drawn at 1× in
    JetBrains Mono on dark backings.
  - Every construction line comes from the real 3D landmarks projected through the camera:
    - the facial axis and eye line, drawn outside the face only;
    - a facial-thirds ruler (hairline, brow, nose and chin);
    - the face oval;
    - a golden rectangle and spiral fitted so that its pole lands on her right eye;
    - the gaze ray, which rotates from pointing down her face to pointing out of the
      screen as expanding rings;
    - the serpent constellation: blue dots on all 20 heads, with hollow rings for heads
      hidden behind other geometry, and nearest-neighbour links;
    - the dashed reach circle with orbiting dots.
  - Lock brackets cycle through four serpents. Coordinates update live.
  - An event log tells the story.
  - The four insets are a real zoom lens: they re-dither the target region at twice the
    resolution. At petrification each inset freezes on its view at that frame, which is
    captured in a first pass, then turns grey and fractures.
- **Story timeline (frames).**

  | Frames | What happens |
  |---|---|
  | 0–40 | Acquire. Serpents are counted in and the reach circle builds. |
  | 14–146 | Four serpent locks. |
  | 40–110 | Face mapping, thirds, and the φ spiral fitted to her eye. |
  | 54–76 and 102–126 | Her eyelids twitch: gaze −38° and −31°. Brief AVOID GAZE warnings. |
  | 150–174 | The eyelids rise to 0°: CONTACT. Crimson irises, AVOID GAZE everywhere. |
  | 160 / 168 / 176 / 184 | The eye feed, serpent 13, the shoulder and serpent 18 are petrified. |
  | 200–228 | She lowers her eyes again. SIGNAL LOST. |
  | 204–235 | The stone feeds crumble cell by cell and come back live. |
  | 214–238 | The geometry unwinds. |
  | 232–239 | SYSTEM RESET. Frame 239 runs straight into frame 0. |

  Every motion is periodic over 240 frames: the snake waves, jaws, breath, flakes, motes,
  twinkles, shimmer and dash offsets.

## Critique rounds (what was weak → what changed)

1. **First dithered frame.**
   - Weak: every cell was lit, so the figure was a flat mid-green with no density variation.
     Specular highlights were plastic hot-spots. The snakes looked like branches. The head
     looked bald, because the forehead ellipsoid stuck out through the hair shell. The shield
     competed with the figure.
   - Changed: a new density-plus-colour-band dither (midtones as dot density, highlights as
     ink), a lower ambient, a face spotlight, and the forehead pulled in behind the hairline.
2. **Tone and texture.**
   - Weak: highlights were still blotchy and the hair grooves were invisible.
   - Changed: a cavity term from screen-space normal divergence. A first snake texture of
     cross-bands read as caterpillars, so it was reduced to subtle dorsal diamonds.
3. **Serpent readability.**
   - Weak: the heads read as duck bills or forks.
   - Changed: the heads were redesigned as a tapered skull plus snout with half-sunk eyes,
     and only 4 serpents open their jaws (in profile). An exposure change once collapsed
     the image to flat green, and that was fixed with linear exposure and better-separated
     inks. Black cut-lines were added behind silhouettes, and the bodies were made thinner.
4. **Hair and form.**
   - Weak: the hair read first as a feather headdress, then as a helmet.
   - Changed: locks now fan from the centre part. The key light moved further to the side,
     the pectoral seam was softened, the brooch was added and the mouth line deepened.
5. **HUD v1.**
   - Weak: construction lines covered the face; the leader lines of the serpent insets
     crossed the whole frame; the crimson was first invisible and then a pink blob.
   - Changed: the axis and eye line were cut out over the face, the thirds moved to a side
     ruler, the head ellipse was dropped, and the inset serpents were chosen near their
     insets. Occluded heads are now hollow rings. The eyes glow from inside, and the crimson
     follows the dither levels with a halo.
6. **Animation check.**
   - Weak: at the seam (239→0) two insets were still recalibrating and the log jumped. The
     insets were 2× nearest-neighbour blow-ups that showed no detail.
   - Changed: the reboot schedule moved earlier and the log collapses to SYSTEM RESET. The
     insets became a real zoom lens that re-dithers at twice the resolution, and the frozen
     feeds get fracture lines.

## Render time

- Cache (bust G-buffer, light map, 13 eye windows): about 45 s.
- Petrification pre-pass: 4 frames.
- Frames: about 2.5–6 s each, single-threaded, with 2 workers under `nice`. The first full
  render took 7.2 min. The final render took 13.2 min (790 s in total, including the 12 s
  petrification pre-pass), with the machine shared with other renders.
- Peak memory: about 1 GB per worker.

## Honest weaknesses

- At 4 px cells the face is clear in the lit half. The shadowed half (her left) is mostly
  lost, and the lips read only as a dark notch.
- The serpent heads are simple ellipsoid assemblies. They read as snakes at frame size, but up
  close they look rubbery rather than scaled. There are no tongues or fangs.
- The serpents never collide properly. They pass through each other, which the z-buffer hides
  as clean intersections.
- The hair locks converge into a messy tuft at the centre part. Snakes mostly cover it.
- Breathing is an image-space warp of cached buffers, not a re-sculpted chest. Its shading
  does not change.
- The tall column of back-layer serpents above her head reads a little like a plume.
- Eye states are cached at 13 steps, so the lid motion is slightly stepped. The dither mostly
  hides this.
