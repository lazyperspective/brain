# 01 - Pixel impressionism: the floating tree

A colossal violet-and-orange tree floats in a teal sunset sky. Its root mass flares into a jellyfish bell, and tentacle roots with glowing tips trail toward a sea of pink and cream cumulus far below. A waterfall pours from the roots into the cloud sea and bursts into a mist plume. Birds circle the crown, and a tiny figure in red swings from a low limb beside a hanging lantern.

## Technique
- `piece.py` (Python, numpy and numba) renders at the pixel-grid resolution, 216x384, and each pixel is upscaled to a 5x5 block (nearest neighbour). The file is assembled from `work/head.py`, `work/mid.py` and `work/tail.py`. Edit those parts, then `cat` them together.
- The scene is a z-buffer of splatted spheres, ellipsoids and swept tubes:
  - Crown: 12 pads, built from about 150 sub-domes, built from about 4,500 leaf clumps.
  - Clouds: heaps of body spheres with cauliflower puffs.
  - Also roots, trunk, limbs and a waterfall ribbon.
- Lighting has three levels: clump normal, sub-dome normal and pad/heap form normal. The light is a low sun on the left, with screen-space AO from the z-buffer. Each material maps its light value through a hand-chosen ramp: violet into orange and gold for leaves, lavender into pink and cream for clouds, plum for bark.
- Quantization uses a fixed palette of 37 colours. Each pixel takes the nearest colour, and a second colour along the segment in OKLab. The mix is run through a steep transfer, so areas stay flat and dither appears only in narrow bands. Ordered Bayer dither is used in the sky. In matter, the threshold is shared by small random 1-4 pixel "dabs", so broken colour arrives as clusters, not noise. Per-clump hue jitter adds broken colour inside the crown.
- Motion loops exactly over 150 frames, because every motion is a whole-cycle function of t:
  - A travelling wind wave moves the leaf clumps and their light, so clusters flip between violet and orange as they "catch the light".
  - Tentacle roots undulate, and droplets fall from their tips.
  - Surface puffs on the clouds grow, drift and shrink in staggered life cycles, so the clouds boil and drift.
  - The waterfall streaks scroll, and the mist plume billows.
  - Birds orbit the crown in 3D and are hidden when they pass behind it. The swing and lantern sway.
  - The dither threshold breathes in rising waves, strongest around the sun, as heat-haze shimmer.
  - Measured change per frame is about 3.7% of pixels, and the 149 to 0 seam is the same 3.7%.

## Critique rounds
1. **r1:** the crown was separate gold balls on octopus branches. The cloud sea was giant smooth balloons filling half the frame. The tower cloud and sky streaks were speckled dither mush, because haze mixed teal into pink. The waterfall was a teal pillar, the roots were brown wax drips, and the birds were invisible. Changes: a pad-based umbrella crown, cumulus heaps with puffs, a steeper quantizer, and sculpted lighting by form. The user's references arrived here. Lessons taken from them: crisp clusters, sculpted cumulus, a teal/cream/violet/orange palette, calm sky, a tiny figure with a warm light.
2. **r2:** a bug in the strata mask sprayed pink speckle over the whole sky. The cloud sea read as gravel, because every sub-puff had its own highlight. The leaf texture was fur-noise, the branches were straight sticks and the trunk was too thin. Changes: fixed the mask, lit clouds mostly by heap form, spaced the rows wider, used larger clumps, cubic limbs, and a thicker trunk.
3. **r3:** the pads looked like corrugated bread loaves and the sun side was blown out to cream. The underside was a flat brown plate. The bark was noisy, and teal sky showed through gaps in the cloud sea. Changes: a three-level crown (pads, then sub-domes, then clumps), highlights capped at gold, limbs leaving the trunk at different heights, crisp bark with no jitter, and a haze fill below the horizon.
4. **r4 and r5:** the crown reached the reference polish, but the tower cloud crowded the tree silhouette and the green pads looked like growths. The lantern glow quantized into a brown or teal disc, the roots still hung like drips, and the mid clouds were pebbly. Changes: moved the tower right and lower, made all pads violet or magenta, drew the lantern as hand-placed halo rings, added a jellyfish bell with rim tentacles, fewer far rows, and bigger birds.
5. **r6 and r7:** the lit pads flattened into pale-gold blobs and the figure was unreadable. Changes: shifted weight to per-clump light and enlarged the figure to 3x9 pixels. Stronger aerial haze and fewer puffs on far heaps calmed the mid-distance.

## Render time
About 100 s for 150 frames (roughly 0.7 s per frame) in one process under `nice -n 10`. Peak memory is well under 1 GB.

## Honest weaknesses
- The trunk is a fairly plain pole, and the crown's underside limbs still read a little like umbrella spokes.
- The waterfall's upper half is mostly hidden behind the tentacles. Where it shows, it reads more as a glassy column than as falling water. The mist plume is a cluster of cream puffs rather than spray.
- The near cloud sea is good, but in places the big foreground spheres show long, almost straight edges and flat cream areas without cauliflower detail.
- The lantern halo is a fairly regular checker ring, and the figure on the swing is a second-look detail that is easy to miss.
- The heat-haze shimmer is subtle. It shows mostly as pixels flipping at sky-band and glow transitions, not as a strong visible effect.
