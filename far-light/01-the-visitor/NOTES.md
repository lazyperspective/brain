# 01 · The Visitor

## Technique
Pure Python (numpy, scipy, numba, Pillow), `render.py`, run with `run.sh` (two `nice`d workers, then ffmpeg).
- **Sky / planet:** stacked smoothstep gradients (teal to peach) with an afterglow lobe on the right. The planet is a shaded sphere with a soft terminator. Its surface is noise plus craters mapped through sphere coordinates, then veiled by our own atmosphere and a static bloom.
- **Vessel:** rendered at 2x and box-downsampled for crisp edges. Three facets (top chamfer, side face, underside) converge on the prow. The side face is built in (along-the-hull px, across-the-hull v) space: airbrushed bands that step from light to dark, crisp ledge highlights with cast shadows, long panel lines that converge to the prow, greeble belts, trenches with rows of tiny windows, and rib bulkheads. The superstructure along the spine (block clusters, stepped towers, a command tower, rare needles) is drawn perpendicular to the tilted deck, with warm lit faces. Haze is mixed in by height and by distance along the hull.
- **Grass:** about 120k tapered, curved, anti-aliased blade strokes drawn by a numba rasterizer, placed by ground-plane perspective (camera 3.5 m up), with world-space light patches and darker foreground blades. Foreground panicles are a stem plus spikelets, posed each frame so the spikelets stay attached.
- **Figure:** supersampled polygons for the cloak, hood, hand and crooked staff, shaded with a rim light and folds.
- **Grain:** static fine noise plus sparse airbrush spatter and a static dither. All of it is locked to the canvas.

## Motion (all periodic over 60 frames)
Gust waves `phase = 2π(t + X/14m) + 2πZ/31m + static warp` bend the blades and brighten their bent sides, so bright bands roll through the field. The far plain gets the same wave as a brightness sheen. The vessel drifts on a sub-pixel cubic-resampled ellipse of about 1 px. Spine lights blink once or twice per loop. The prow glint pulses. The horizon haze and stratus streaks drift by crossfading two copies one period apart, normalised for variance. The cloak hem sways and dust motes circle and twinkle.

## Critique rounds
1. **v1 to v2:** The planet was a flat cyan disc with no terminator, so I moved the light vector and tightened the terminator. The underside was unbounded and showed as a box down to the horizon, so I clipped it. The trees looked like tables and became umbrella acacias built from clusters of ellipses. The camera dropped from 6 m to 3.5 m for depth and a bigger foreground. Near the figure, the grass is now lower (a trodden patch).
2. **v2 to v4:** The hull read as brushed-metal noise and barcode stripes. I rewrote it as broad bands with ledges, long panel lines, trench windows and ribs. Spires were evenly spaced thorns; they became city clusters with a command tower, and the lit faces are now thin. I lowered the vessel to close the empty haze gap. I added maria to the planet, redesigned the figure's silhouette (hood crown, shoulders, a trailing hem, a crook staff), and added mesas on the far horizon.
3. **v4 to v6:** The hull was still too busy and mid-grey, so I darkened it, lengthened the panels, confined greeble to a few belts and made the ledge highlights brighter. The underside is now darker, so it reads as solid and then dissolves. A static bloom gives an airbrush glow. The foreground stalks looked like vector cattail leaves; they were rebuilt as stems with feathery spikelets.
4. **v6 to v8:** The peach band under the vessel was empty, so stratus streaks now drift in front of the underside. I added a glint on the prow and made the dust motes brighter.

## Render time
About 11 s of static setup per worker, then about 2 s per frame. The full 60 frames took 77 s on 2 workers, plus 6 s to encode.

## Known weaknesses
- At full size the hull still reads a little like a procedural texture. Its detail is strictly linear, with no large-scale breaks such as bays or sponsons, so it is less sculpted than a real Berkey or Foss hull.
- The planet's maria are soft blotches. The surface has no true relief at the terminator.
- The grass stroke field is convincing but more "digital painting" than airbrush. Nothing in it imitates frisket masks or overspray texture.
- The gust waves are fairly brisk for a 2 s loop, because every blade completes one sway per loop.
