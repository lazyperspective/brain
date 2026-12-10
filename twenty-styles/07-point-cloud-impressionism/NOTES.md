# 07 · Point-cloud impressionism: "The Falls That Rise"

A colossal waterfall at dusk drops into a deep gorge. A tiny hooded figure with a lantern crosses a rope bridge in front of it. The right-hand strand of the fall flows *upward*: it climbs the curtain, curls over the lip and unspools into a spiral arm of stars across the sky.

## Technique
- Pure Python (numpy + numba, single thread), with no assets. About 9 M points per frame: gorge walls, head wall, rim forests, far ridges, a dotted sky dome, the gorge floor, 760 k falling-water particles, 420 k rising particles, 1.1 M mist points, the bridge and the keeper.
- Surfaces are sampled and then thinned to a target screen density (about one dot per 3–4 px²), so near and far rock read as the same fine LiDAR-like grain. Near points get bigger dots, as in a real scan.
- Two-pass point splatting (soft z-buffer, then coverage-weighted colour average). Gaps between dots show the dark ground, as in the dithered-sculpture reference.
- Water, mist, spray and stars are additive splats with an opacity buffer, so dense spray veils the rock behind it. Falling and rising water are drawn as motion streaks, brighter at the head.
- Impressionist broken colour: every point is multiplied by one of five tints (warm, ultramarine, violet, teal, neutral). Neighbouring dots vibrate while the mass keeps its value.
- Light: cool sky ambient, cool light thrown by the white water onto nearby rock, a grazing amber dusk glow only on the upper rims, and one warm point light (the lantern) for the bridge, the keeper and the nearby spray. Depth haze, three-scale bloom, ACES tone map.
- The upward water "falls" upward under reversed gravity, so it accelerates. Above the lip each particle follows a Bézier path toward a target in a bowed star band that has noise "dust lanes". Most particles evaporate; about one in five settles as a twinkling star.
- Motion: the water flows continuously. The camera makes a slow 6° orbit pivoting on the keeper, so the gorge slides behind him with parallax. The keeper walks a few metres and slows to a stop. The mist billows up and the near spray drifts.

## Critique rounds (all at full 1080×1920)
1. **r0**: far too bright everywhere. The walls looked like glowing plastic plates with mechanical strata, the fall was a white block, the sky was noisy grain, the floor was a void, and the bridge and figure were invisible. A thinning bug also kept 11 M wall points (5 GB). Fixed the area bug, cut rock light by about 5×, and added the floor.
2. **r1**: much better, but the keeper sat at the frame edge. The lip was a hard glowing rectangle, the rising stream was a searchlight jet with a ring artifact, and bright wavy "crack" lines ran over the walls. An orange smear crossed both walls (the haze inherited the dusk glow), and the dusk was generic pink. Fixes: horseshoe lip with irregular height, speed-normalised brightness, clumps and sway in the strands, a calmer stratified sky, and an amber glow.
3. **r2/r3**: the orbit around the fall swept the near bridge across the whole frame, so I re-pivoted the orbit on the keeper. Removed the haze glow and softened the strata. Turned the star fan into a bowed Milky-Way band.
4. **r4**: the surreal turn finally read. Remaining problems: discontinuous strata made shelf highlights that looked like scratches, the mist was TV-static grain, the floor was a bright box, and the trees were cartoon cones. Fixes: sinusoidal strata, mist built from top-lit puffs, a darker floor, and smaller ragged spruce silhouettes.
5. **r5/r6**: the star arm looked like smoke, so most droplets now evaporate and a few become bright stars. Restricted the dusk light to true rims and shifted it warmer, just above the lip. The lantern was too small to anchor the warm/cool contrast.
6. **r7**: made the keeper a dark silhouette, dimmed the lower fall into blue mist so the lantern shows, and gave the lantern a bigger core and halo. This is the final look.

## Loop
This clip does not loop: the camera orbit eases to rest, and the keeper walks and slows to a stop. It ends on a calm hold while the water and stars keep moving. The water, mist and star motion are continuous.

## Render
See the render-time line at the end of this file.
