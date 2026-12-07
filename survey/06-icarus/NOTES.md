# 06-icarus

Icarus in an arched, arms-flung-back pose with raised wax wings. The lower limb of a vast sun sits behind his head like a halo. The HUD plots his fall and then finds out it was wrong.

## Technique

- **Figure (`rig.py`, `sdf.py`, `figure.py`).** About 330 signed-distance primitives, rebuilt for every time `t`:
  - Anatomy is made of round cones (limbs, neck, clavicles) and oriented ellipsoids (ribcage, pecs, abs, obliques, lats, glutes, deltoids, biceps and triceps, quads and vastus, sartorius, calves). Everything is smooth-unioned.
  - The head has its own frame: cranium, face mass, jaw, cheekbones, brow, a nose cone, lips, a carved mouth line, carved eye sockets with eyeballs and lids, and ears. About 90 curls sit on a Fibonacci sphere and are stretched up by the wind.
  - Each wing has 26 flight feathers. These are bent, tapered ellipsoids with a quill rod, shingled and fanning from the arm. On top are two rows of coverts and a wax strap along the arm.
  - The left wing is coming apart. It has missing feathers, bare quills where the vane has melted, and loose feathers that flutter. Its coverts are missing.
  - There is a loincloth shell with radial folds, plus one twisting cloth ribbon. The ribbon is a swept polyline with fold displacement.
  - A numba ray marcher (2 threads) marches orthographic rays at 2 px. Each primitive and each group has a bounding sphere for culling. It outputs a normal, AO and a soft shadow. Shading is a key from above and to the front-right, with a rim light from behind, a faint bounce from the sea and extra fill on the feathers.
  - All motion uses integer harmonics of the 8 s period: tumble, breathing, head turn, arm and leg sway, wing stir, feather flutter, hair sway and cloth waves.
- **Dither (`compose.py`).** The figure's luminance is resampled to **3 px cells with no gap**. It gets a normalised local-contrast boost (the engraver's edge emphasis) and is quantised with a 4x4 Bayer matrix into an "engraving" scale: shadows are sparse deep-amber stipple, midtones are gold dots on black, lights are gold going to pale gold. Per-frame noise makes it shimmer.
- **Depth planes.**
  - Back: stars, then the sun disc, corona and rays, then the sea, all at **6 px cells with a 1 px gap**.
  - Middle: wind streaks at 5 px.
  - The figure at 3 px, with a 2-cell black keyline around it.
  - Peeled feathers at 4 px.
  - Two large defocused foreground feathers at 8 px.
  - Twinkle stars sit behind the figure.
- **Motion field.** A drift `D(t)` moves the streaks and feather particles. They rise while he "falls" and reverse in the "rising" act. Net displacement over the loop is exactly one wrap period, so the loop is seamless.
- **Sun (`background.py`).** Engraved concentric rings and granulation (sums of sinusoids that are periodic in time), a bright limb, and corona tongues whose angle swirls with distance so they churn. 36 rays rotate by exactly one spacing per loop.
- **Accent (white-hot).** Used in two places only: melting wax cells and droplets at the wing root during MELT, and the sun's limb and corona during the reveal flare. Both get a glow.
- **HUD (`hud.py`).** Pillow, geometry drawn at 2x and then downsampled, text in JetBrains Mono at 1x. All geometry is derived from the rig:
  - a golden rectangle and spiral that converge on the eye
  - a gaze line from the eye to the sun centre, with its angle
  - a body axis with head-unit ticks and the canon in heads
  - the wing span
  - dashed sun circles with ticks
  - the trajectory parabola, passing through the centre of mass
  - the wing-root and melt-point positions
  - two insets: true crops of the composited frame at 2x

## The story (8 s)

| Time | Phase |
| --- | --- |
| 0 to 1.1 s | ACQUIRE. A scan line sweeps and brackets close on the subject. |
| 1.1 to 2.7 s | LOCK ICARUS. The canon is measured, the parabola draws in (dashed past arc, solid white prediction, travelling blue chevrons) down to an IMPACT EST. marker on the sea. v_y, ALT, g, and an impact countdown appear. Insets: ZOOM GAZE, ZOOM LEAD FOOT. |
| 2.7 to 4.1 s | SEEK WING ROOT. The bracket hunts and then locks. Insets: ZOOM WING ROOT, and TRACK FEATHER nn following one peeled feather as it drifts. |
| 4.1 to 5.45 s | MELT POINT. The wax temperature climbs to 62 C, the wax glows white-hot and the FEATHERS LOST count rises. The countdown runs to T-00.1. |
| 5.45 to 6.2 s | RECALCULATING. The arc flickers, numbers scramble and search rays appear: CHECK SIGN(v_y), CHECK FRAME y-UP. |
| 6.2 to 7.4 s | ARC INVERTED. The predicted arc rotates 180 degrees about the centre of mass, so its future branch now rises from the sea through him into the sun: INTERCEPT. SIGN(v_y) = +1, NOT FALLING, RISING. The countdown becomes T+ ascent. The sun flares white-hot and the streaks and feathers reverse direction. |
| 7.4 to 8 s | RESET. The overlay fades and the arc rewinds to the idle construction. |

## Critique rounds (before animating)

1. **First test.** I started with a head-down falling pose. The face was upside down and tiny, the wax blobs read as warts, the feathers looked like leaf blades and the hair looked like antlers. I changed to an upright, arched pose: head thrown back and looking up at the sun, arms and wings raised in a V, legs trailing. This also makes the falling/rising ambiguity of the story believable. I also reworked the head, put curls on the cranium, flattened the coverts and removed the warty wax.
2. **First composite.** It was a muddy orange mosaic: six tone levels and no black in the midtones. The sun was a flat slab, the clouds were smudges and the face was lost against the disc. I moved to a 4-level engraving quantiser, an engraved dark sun with a bright limb, and wind streaks instead of clouds. The sun moved up so that its limb frames the head as a halo.
3. **Figure resolution.** At 4 px cells the shaded sculpture became a ghostly halftone. I compared 3 px and 4 px, with and without a gap. 3 px with no gap reads as sculpture, so the figure plane went to 3 px while the background stayed at 6 px. That makes the depth difference stronger. Drapery attempts kept failing: a bat-wing membrane, a cape that swallowed the head, a spear-like sash, a fan. I kept a narrower twisting ribbon. The pecs read as feminine, so I flattened them and stretched them by the raised arms, thickened the waist and added thigh muscles.
4. **First HUD frame.** The sun and sea competed with the figure, the parabola drew both branches and the inversion clipped at the horizon, the 3x insets were unreadable blocks, a blue dot sat on the face and the status block collided with a wing tip. Fixes: a thinner disc and corona, the falling branch only, inversion by rotating about the centre of mass (which lands it in the sun), 2x insets, rings instead of dots on the eye and melt point, the status block moved top-right, and the spiral and gaze lines cut short of the face.
5. **Lighting and particles.** Pure top light left blotchy wing shadows on the torso. Too many feather particles read as flames over the sun. A frontal key made everything flat gold. I settled on a front-top key with softened shadows and a linear tone map with local contrast. I cut the feathers to 24 near plus 2 foreground ones, with a darker shaft and fading over their life, fixed the glow threshold so the white-hot glow shows, and made the inset follow a single feather.

## Render time

- Stage 1, the figure G-buffer (`render_gb.py`, numba with 2 threads): 2418 s for 240 frames, about 10 s per frame. It is cached as float16 luminance, material and depth in `work/gb/` (about 48 MB).
- Stage 2, compositing, dither, HUD and PNG (`render_frames.py`, 2 workers): 222 s.
- ffmpeg encode: a few seconds.
- Total is about 44 min of wall time, run under `nice`.
- Loop seam: the mean absolute difference from frame 239 to frame 0 is 3.35, against 3.21 for an ordinary frame-to-frame step.
- `out/still.png` is frame 205 (t = 6.83 s, the reveal).

## Honest weaknesses

- The face is about 30 cells tall. It reads as an upturned classical profile, but the eyes and lips mostly dissolve in the dither.
- The drapery is the weakest element. It is a thin dark ribbon that sits mostly in the wings' shadow, and it does not read as boldly streaming cloth.
- The near thigh catches the key light as a broad pale plane with little muscle modelling.
- Hair moves only subtly (wind-stretched curls with slight sway). It does not visibly stream.
- The HUD is dense around the head, where the spiral, gaze line, parabola and sun circles all cross.
- The physics read-outs are a story device. They are not consistent kinematics: the altitude jumps to 1240 m at the reveal.
