# 03 · Peacock Nebula

A peacock in profile on true black. Its fanned train is a two-armed spiral galaxy: every train feather is a logarithmic-spiral star stream ending in an eyespot that is also a small nebula, and the train's edge thins into drifting stardust. The galactic core is the point where the train leaves the bird's back, so it rim-lights the bird from behind. The head sits in a dark lane between the arms and is the focal point.

## Technique (all procedural: `render.py`, Python + numpy + numba + scipy + Pillow)

- **Train / galaxy (numba per-pixel kernel).** Each pixel is mapped to tilted log-polar coordinates around the core (`u = ln r`, `θ`). Log-polar space is conformal, so a lattice of circles in `(u, θ)` gives eyes that stay round and grow toward the rim, as a real train does. There are 13 staggered rows of 34 eyes. Shafts are straight lines in that space, which makes them log spirals in the image. The pixel kernel composites the outer rows first and the inner rows on top, with three nearby feathers per row. Each feather has:
  - loose metallic barbs: angled filaments, each with its own brightness, broken into dashes with noise so they read as star streams;
  - a faint rachis;
  - an eyespot in peacock order (kidney-shaped indigo pupil, turquoise, bronze, emerald to green-gold, a thin lilac fringe), with radial barb fibres and a frayed edge;
  - nebular structure from tileable FFT noise in eye-local coordinates;
  - a small star cluster and a catch-light inside the pupil;
  - additive turquoise gas glow spilling past the eye.

  A two-armed spiral density field sets each eye's size and brightness, and its hue (arm A turquoise/gold, arm B amethyst/sapphire). Dark dust lanes cross the gold bulge.
- **Bird (numpy SDFs).** Breast, body and rump ellipses are smooth-unioned with a Bézier neck tube, a head, a down-curved beak, a drooping wing with chestnut primaries, legs with toes and a 10-plume crest. Normals come from a pseudo height field plus a scale micro-relief. Lighting has three parts: a dark key light; a gold rim from the galactic core, computed from the true direction to the core; and a cool turquoise rim from the arm behind the neck. The iridescent hue shifts with the normal. The wing has scalloped coverts with concentric zebra bars. The face has white bare-skin stripes and an eye with a catch-light. The rump fades into the core.
- **Glitter (numba splatting).** The sparkles are about 14k pin-points, 2.2k small 4-point crosses, 300 medium (4/6/8-point) and 26 large flares. They are sampled each drawing from a probability map: surface gloss × luminance^0.7. Each spike has a chromatic fringe (red reaches further than blue) and whitens near the core. Spikes are mostly upright crosses with about 18% diagonal, as from a star filter. The crest tips are pinned stars. Eyes that have just reopened get a hero flare.
- **Depth.** Far plane: 3.6k persistent deep-space pin-points with per-drawing twinkle. Mid plane: the sharp bird and galaxy. Near plane: 16 large soft bokeh discs with an aperture rim, drifting on loop-periodic paths. They are additive and placed in front of the fan, away from the head.
- **Post.** Four-scale bloom at half resolution, luminance filmic tonemap with chroma kept, a small black-point lift so empty areas stay true black, and sRGB output.

## Motion (all periodic over 4 s; the boil re-randomises freely)
- **Galaxy rotation.** The whole train turns by exactly one feather spacing per loop. Each eye's random attributes cross-fade from feather k to feather k+1, and so do its noise textures (with contrast renormalisation), so the loop is seamless without a pop.
- **Shiver.** A train-rattle ripple, at 6 and 13 cycles per loop, travels around the fan and is stronger in the outer rows.
- **Eyespot pulse.** Each eye pulses at 2 cycles per loop, with the phase travelling across the fan.
- **Head.** The head turns: its yaw foreshortens the beak and head, the eye shifts, and the crest follows a slight nod. The neck sways and the body breathes.
- **Stardust.** Particles leave the dissolving rim and drift outward on spiral paths, recycling every loop.
- **Light that travels.** A two-armed spiral band of brightness sweeps outward through the arms twice per loop. It boosts both the gas and the glitter probability.
- **Surreal turn (blinking).** The eyespots blink one by one in a wave that runs outward along the spiral, over roughly drawings 20–58. In each eye, an almond aperture closes over the iris and leaves a green lid with a glowing seam. It reopens over about 5 drawings, and the eye then flashes brighter with a hero flare. The blink timing depends on an eye's current position, not its index, so it stays loop-safe while the tail rotates.
- **Boil (per drawing).** Glitter is re-seeded, the far stars twinkle, a smooth displacement of about 0.7 px jitters every edge, eye hues and shapes drift slightly, and the dissolve grain moves.

## Critique rounds
1. **r1.** Weaknesses: the bird was clip-art (a neck striped like tiles, stilt legs, a heron beak). Dim eyes were opaque dark discs. The barbs made a moiré mesh. The rings looked like rainbow targets, not peacock eyes. The edge dissolve was blotchy, like mould. There were too many grey bokeh, and the arms blew out to white. Changes: barbs became sparse, dashed, per-barb filaments. Eye opacity now scales with brightness. Rings were re-proportioned to peacock order and colours. The dissolve became a smooth fade with fine grain. There are fewer, saturated bokeh, and the bird was redrawn once.
2. **r2–r3.** The arms now read as a galaxy. Weaknesses: the eyes were flat discs with salt-and-pepper grain, the rachis made a wire starburst around the core, and the bird looked like chain mail. Changes: radial barb fibres, a frayed eye edge, smoother nebular noise, rachis lines only near the eye, and irregular scales.
3. **r3–r4.** Weaknesses: the eyes were too uniform, the bird's back did not connect to the core, the head was lost against the brightest arm, and the bokeh looked like polka dots. Changes: per-eye elongation, tilt and fibre count; star clusters in the pupils; a gas glow; and the arm phase solved so that an inter-arm dark lane sits behind the head. The body was re-posed to rise into the core.
4. **r5–r7.** Weaknesses: the gas glow leaked clouds into the corners, the plumage looked knitted, the wing was a pad, and the composition was bottom-heavy. I rendered the bird alone to judge it, and it had ostrich proportions. Changes: the glow now respects the dissolve; velvet plumage with fine streaks; dark backlit lighting with gold and turquoise rims; scalloped barred coverts; a shorter, thicker neck, fuller breast, shorter legs and a bigger head; and the whole composition was lifted 40 px.
5. **Animation check (r8–r9).** Consecutive drawings confirmed the boil and the sweep. A numeric check showed blinks in drawings 20–58, and the closed lids read clearly. The sweep frames blew out, so I lowered the sweep and flash gains and raised the bloom threshold.

## Render
- One process with 2 numba threads, under `nice`, peak RSS about 0.4 GB. A drawing takes about 6.5 s (tail kernel about 3 s, bird about 2.3 s, glitter about 0.4 s, post about 0.8 s). The 60 drawings take **389 s**, plus about 2 s to encode.
- Loop check: the mean absolute difference between blurred consecutive drawings is 4.10 at the 59→0 seam and 4.10 as the median across the loop, so the seam is invisible under the boil. My first full render had a seam jump (8.2) because the arm field was tied to eye indices and snapped back by one feather step. I fixed it by making the arms stationary density waves that the rotating feathers pass through, as they do in real galaxies, and I verified that every per-eye attribute wraps exactly (max error 1e-8).
- I also filtered out a few hero flares that fired on eyes beyond the dissolved rim, where they floated in the black, and re-rendered the 20 affected drawings.
- Outputs: `out/clip.mp4` (H.264 CRF 18, yuv420p, faststart, 1080×1350, 30 fps, 120 frames, each drawing held for 2 frames, no audio) and `out/still.png` (drawing 36, mid blink wave).
- Reproduce: `python render.py frames 0 60`, then `ffmpeg -framerate 15 -i work/frames/d_%03d.png -vf fps=30 -c:v libx264 -crf 18 -pix_fmt yuv420p -movflags +faststart -an out/clip.mp4`.

## Honest weaknesses
- The bird is the least convincing element. It reads as a peacock, but it is still an SDF model with a slightly CG-toy feel: a smooth silhouette, and plumage that is a sequinned texture, not real feather structure. The legs nearly vanish against the fan.
- The eye lattice is regular. Up close, the train reads as a beautiful pattern more than as a photographic object, and the references' "almost photographic" density is only partly reached.
- The bright arm under the bird is busy, and the lower body merges into it.
- The bokeh discs work as depth, but in the empty black they still look a little like bubbles.
- The blink wave covers only about two thirds of the loop. Eyes in the dim inter-arm regions blink too, as faint green lids that are easy to miss.
- At 15 drawings per second, the rotation (about 10.6° per loop) and the shiver are subtle beneath the boil. The arms are stationary density waves, so the "galaxy rotation" reads as feathers flowing through the arms, not as the whole spiral turning.
- The head turn is small: a yaw foreshortening, not a true 3D turn.
