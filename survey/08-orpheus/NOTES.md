# 08-orpheus: notes

Orpheus climbs a steep stone stair out of the dark, lyre held against his chest. Six steps below him Eurydice follows as a fainter shade. A pale gold glint of daylight sits in the top-right corner. The analysis overlay watches his head angle while it creeps toward turning, measures the gap to her, and arms a "DO NOT TURN" rule. A heartbeat trace speeds up. Just before the turn completes, the loop rewinds.

## Technique

- **Scene (`scene.py`).** Every shape is an analytic signed distance field, ray-marched with numba on 2 threads. Each figure is built from joints: a pelvis/chest frame, two-bone IK arms and legs, and muscle bellies made from blended cones and ellipsoids.
  - **Head.** Cranium, jaw angle, a Greek nose line, almond sockets with lidded eyes, lips, ears, a curl-textured hair cap with framing curls, and a laurel wreath of 30 flat leaves (each leaf is its own small SDF in head-local space).
  - **Orpheus's clothes.** A himation band runs diagonally over his chest, a short wrap covers his thighs (its folds react to his knees), and a cloak is a fluttering heightfield sheet with pleats.
  - **Eurydice's clothes.** A peplos shaped as a flared bell that her knees push out, cloth hanging from the raised knee, a girdle, a hood, and a veil sheet aligned to her shoulders.
  - **Lyre.** A kithara: sound box, curved horns, yoke and bridge.
  - **Stair.** A sheared repetition of steps with worn, chipped nosings. A second, distant parallel stair sits far behind as a depth plane.
- **Lighting.** The key light comes from the exit (upper right), with a cold rim light from the abyss. Soft shadows and AO apply to Orpheus and the stair. The stair has its own key light, so its side faces fall to black and its treads catch light. It also fades in fog both down into the dark and toward the camera. Eurydice has a separate, softer key, a fresnel glow, and casts no shadow, so she reads as a shade.
- **Climbing in place.** He climbs 4 steps per loop. The camera follows him, so the stair treadmills under his planted feet. Feet are planted on real step positions with heel lift, IK knees, pelvis bob and sway, and torso twist. Everything is periodic over 8 s: the stair period, the gait, integer cloth-wave cycles, integer string frequencies, the step-hash for the chips (taken mod 4), and integer beats in the heartbeat.
- **Dither (`compose.py`).** The scene renders at 2x2 supersamples per 4 px cell (540x676 rays), then goes through a separate tone map for each material and a 6-level ordered (Bayer) dither in one violet hue. Each cell is drawn as a 3x3 dot.
  - The threshold shimmers every 2 frames.
  - Eurydice is blurred slightly (depth of field), and her dither is gated by a moving 8x8 Bayer screen. Its density flickers between solid and sparse, drops out briefly now and then, and fades further as his head turns toward her.
  - The lyre strings are a projected, depth-tested line layer that vibrates after each pluck.
  - Ash particles rise from the abyss toward the light on two parallax planes. The far plane uses single cells; the near plane uses faster 2x2 flakes.
  - The starfield and 4-point twinkle stars appear only on black.
- **Gold accent.** Pale gold is used only for the daylight in the corner, and for the strings at the climax, once his head yaw passes about 50°.
- **HUD (`hud.py`).** Drawn at 2x and downsampled, in JetBrains Mono, using only white, grey and saturated blue. The geometry comes from the scene:
  - A golden rectangle and spiral, with the spiral's eye pinned to his eye and the construction rotated so it unrolls toward her head.
  - An incline line through his footholds, with step ticks that slide down as he climbs and an "INCLINE 36.6°" readout.
  - A gaze ray from his eye, and a gap line from his eye to her head with one tick per step ("GAP 6 STEPS 2.06 m").
  - **Inset A** is a live re-render of his head through the same camera direction at about 3x detail, dithered the same way. It carries a protractor (0° reference, the 90° LIMIT ray, the current gaze), a yaw readout and a yaw bar.
  - **Inset B** is a re-render of Eurydice with her flicker applied, plus a presence trace.
  - **Inset C** is a diagram of the 7 strings showing which one was struck and its amplitude.
  - **Inset D** is a heartbeat trace whose BPM climbs from 58 to 124.
  - A log in the bottom-left records the story.
- **Story (one 8 s loop).** SEEK ASCENT VECTOR → LOCK HEAD → LOCK LYRE STRINGS → SEEK FOLLOWER (signal weak) → LOCK EURYDICE (flicker) → MEASURE GAP → RULE: DO NOT TURN (armed, flashing faster and faster) → HEAD YAW RISING (warn) → TURN IMMINENT. At 7.3 s the head angle reaches 78°, still under the 90° limit, and the loop resets:
  - the head snaps back;
  - "LOOP RESET" appears with a few frames of horizontal band glitch;
  - the HUD clears back to its opening state.

## Critique rounds

1. **First dithered frame.** The stair dominated as huge neon stripes, and the tone map was flat mid-violet, so the head was a white blob. Eurydice dissolved into white-noise static, and the gold corner was a big smear. The camera saw his face only in lost profile from above.
   - **Fixes.** A key/fill split, darker stair side faces and fog, a contrast curve, a smaller gold glow, an ordered (Bayer) screen instead of noise for her flicker, and a more frontal camera.
2. **Second round.** The tone curve now crushed everything to black, and the face still did not read at about 28 cells.
   - **Fixes.** A separate tone map for each material, built from luminance percentiles of each figure, and a 10% larger head. The real fix was **inset A**, a dedicated high-detail re-render of the head, so the turn is legible.
   - **Eurydice.** She was a flat cone. The causes were the veil sheet spanning world z, wide inflated hips, star-shaped knee folds, and her own luminance range of 0.07 to 0.33. I rebuilt her peplos as a bell and narrowed and re-aligned the veil. I gave her a softer key of her own and turned her 25° toward the camera, then stretched her tone range.
3. **First HUD frame.** Crop insets at 2x nearest showed giant blocks, the golden spiral went the wrong way, labels collided with insets, and the cloak touched her hand. The bokeh circles also looked like dust on a lens.
   - **Fixes.** Re-rendered zoom insets for both figures and a diagnostic string diagram instead of a crop. The spiral construction is now rotated to the eye→her vector. The cloak is shorter and drapes down, which opens the gap between them that the HUD measures. The bokeh was replaced by a near plane of faster ash flakes, and the labels were relaid.
4. **Fourth round, seam and details.** I made the step-chip hash periodic (mod 4), made the string frequencies integer per loop, added cloth falling from her raised knee, and changed her reach.
5. **After the full render, the loop seam.** The mean difference from frame 239 to frame 0 was 8.4, against about 3.6 for a normal frame step. The cause was that after the reset flash the insets and locks faded back in, but frame 0 starts without them. Story elements now stay off after the reset. The base geometry (spiral, incline line, log) retracts to its opening state over the last 5% of the loop. Frames 220–239 were re-rendered. The seam difference is now 3.8, the same as an ordinary frame step.

## Render

12–18 s per frame on one niced process with 2 numba threads. Each frame is one 540x676 ray-march, two inset re-renders (148² and 94² rays), the dither and the HUD at 2x. 240 frames took 49.7 min, plus 2.8 min to re-render frames 220–239 after the seam fix. Peak memory was about 200 MB. Encoding: H.264, CRF 18, yuv420p, +faststart, no audio. `out/still.png` is frame 212 (head yaw 74.6°, DO NOT TURN lit, gold strings).

To reproduce: `python3 render_all.py 0 240`, then ffmpeg on `work/frames/%03d.png`. Use `frame.py N out.png [nohud]` for a single frame.

## Honest weaknesses

- At the main scale, Orpheus's face is about 28 dither cells tall and reads as a classical head, not a face. Inset A carries the facial read and the turn.
- Eurydice is a credible veiled shade but stiff. Her reaching arm is a simple two-bone limb, and her body reads as a column from this camera.
- Cloth is procedural displacement (sines plus sheet heightfields), not simulated. The cloak and veil ripple but do not interact with the bodies.
- The lyre horns are thin at this resolution. Most of the lyre's read comes from the strings layer.
- The overlay is dense. In the middle of the loop, the golden construction, gap line and labels sit on top of Orpheus's torso.
- The reset is a deliberate hard rewind of the head (about 0.7 s), not a seamless motion. The video loop itself is seamless.
