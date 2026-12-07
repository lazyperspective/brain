# 03 - The Pilgrim

Three-ink screen print (black, vermilion, sand orange) on warm paper, all drawn by code in Python (numpy + numba).

## Technique
- **Statue**: a signed-distance model of a kneeling cowled figure (bell robe, sleeves, cupped hands, hollow cowl, a pavilion shrine on the hands), eroded with stretched 3D noise that makes vertical weathering drips. 36 roots are grown over it by walking down the surface. `statue.py` ray-marches it once at 2x (2160x3840) into a G-buffer: depth, normals, AO, and a soft-shadowed point light from the flame. `bake.py` caches the result, about 5 minutes on 2 threads.
- **Engraving**: the tone goes through engraved line screens that are locked to the form. The main lines follow screen-x, warped by noise sampled on the 3D surface, with an arcsine "unwrap" from the normal so lines bunch toward silhouettes. Cross-contours use world height on walls and depth on up-facing surfaces. A third diagonal set covers the deepest shadow. Line width carries the tone, as in a real engraving. Outlines come from depth and material edges. The shrine uses horizontal courses.
- **Sky**: a jittered-grid stipple. Black dots grow with density, then flip to light dots in black above 50% coverage.
- **Water**: horizontal engraved lines with log-spaced phase, so they tighten toward the horizon. Below the statue is a screen-space mirror reflection, torn by per-row ripple offsets. A broken glitter column sits under the flame, and travelling ring ripples come from the raft.
- **Reeds**: about 3,500 phragmites with stems, drooping leaves and feathery plumes, drawn as tapered strokes by a numba rasteriser straight into the ink separations as knockouts. Mid-ground beds are red with black shadow-side engraving. The foreground clumps are backlit: black with a red lit edge.
- **Print simulation**: the three separations are built as coverage at 2x. Each one gets edge roughening and pinholes, the red and orange are misregistered by 1-1.5 px, and all three are downsampled. They are then overprinted as semi-opaque inks (orange, then red, then black) onto paper with fibre noise and ink-density mottle.
- **Motion** (2 s loop, every term periodic in t/2s): a coherent gust sways the reeds and plumes. Moss strands sway. The flame shape flickers and its light intensity breathes; the engraved lines on the statue thin and thicken with it, while the line pattern itself stays fixed. The glow core pulses. Ripple rings spread from the raft. The pilgrim leans through a poling stroke and the raft bobs. 18 embers each live exactly 2 s. The water lines undulate.

## Critique rounds on the still
1. **First still: a black blob.** Dense fine hatching plus cross-hatching collapsed into a dotted grid that read as a halftone screen, not engraving. The shrine was a flat cream box. The sky was uniform grain, the overall colour was a muddy brown, and there was a meaningless sand slab beside the raft. **Fix:** wider line spacing (5 px at 1x), cross-hatching only in deep shadow, a much lighter tone curve with red dominant, the near islands removed, fewer pinholes, and a bigger flame.
2. **Red now, but flat.** Every surface had the same red and black stripe density, so the form did not read. Fine-scale warp made jittery "bark" lines. The stipple merged into worm-like blobs. The water was grey and the reflection invisible. **Fix:** added a key light from upper front-left (lambert times AO) so the arms, lap and cowl model. Coarse, flowing warp only. Inverse stipple for dark tones. A red reflection region with ripple tearing. Shrine-specific horizontal engraving.
3. **Strong image, local problems.** The reflection was a solid red slab, the glow was a flat orange disc, and the raft read as a comb. The pilgrim was a stiff cut-out. Material edges around the shrine were missing. **Fix:** reflection darkened and broken into dashes. The glow edge now follows the hatch phase, so red lines taper into the light like an engraved transition. Raft rebuilt from lashed logs with a dark waterline. Robe redrawn with a hood peak and a red rim on the flame side. Outlines added at material edges.
4. **Delta did not read: no islands visible.** The reed-bed islands were outside the camera frustum. **Fix:** islands re-placed in the visible wedge, leaving a channel from the raft to the statue. Dense mid-ground reed beds. Distant tree clumps and two tiny ruined pillars on the far bank for scale.
5. **Foreground reeds were weedy and merged with the red statue.** Leaves were arch-shaped hoops. **Fix:** foreground reeds became backlit black with a red edge. Broader, tapered leaves with varied droop. Larger plumes. Hanging moss strands added under the sleeves, hands and cowl.
6. **Animation check.** Embers were invisible (red on red), then too small. **Fix:** embers are now larger orange or paper knockouts. The loop seam was checked: the mean frame difference between frames 59 and 0 (2.95) equals that between neighbouring frames (2.96).

## Render time
- Statue G-buffer bake: about 5 min (2 numba threads, run once).
- Frames: about 10 s each per worker at 2x supersampling. The 60 frames took 300 s wall time on 2 niced worker processes (about 4 GB RAM each).
- To rebuild: `python3 bake.py` (the 340 MB G-buffer was deleted to stay under the size cap), then `./run_frames.sh`. `out/still.png` is frame 20.

## Known weaknesses
- The statue's engraving reads partly as wood grain: the line field comes from warped screen-x lines, not true curvature-aligned hatching. Its form is clear at full size but less sculpted than a master engraver's.
- The hanging moss mostly merges into the vertical hatching. The roots read as bulges, not distinct ropes.
- The reflection is a screen-space mirror, so it ignores the statue's depth extent. It is plausible, not exact.
- The pilgrim is a 2D silhouette; up close the arms and pole are a little schematic.
- The water's whole surface undulates slightly every frame. It reads as moving water, but it is the busiest motion in the piece.
