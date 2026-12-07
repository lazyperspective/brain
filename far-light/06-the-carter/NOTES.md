# 06 · The Carter

## Technique
`render.py` paints the picture in 2D, back to front, with a numba "gouache dab" brush: an opaque ellipse with a lobed, hand-made edge, faint bristle streaks along its length and a little dry-brush thinning at the trailing end.
- The sky is a soft wash with a warm glow at the upper left and three blurred dry-brush cloud strokes.
- Six hill layers, each held as a premultiplied RGBA layer, have their crest lines defined as curves. Each layer gets a dark forest-interior fill, then rows of trees painted top row first. Every tree is a thin pale trunk (with a shadow side) under a dome-topped columnar crown. The crown is a smooth shaded superellipse overlaid with a fine stipple of small dabs that follow its shading, plus a few highlight touches. Crowns also carry hill-scale light: sunlit swathes from a large noise field, darker deeper down the slope, and a per-tree hue drift between blue and yellow-green. Detail and crown size scale with distance, and the two farthest ranges are softened for aerial depth.
- The road is a Catmull-Rom-smoothed ribbon (a shaded verge plus a cream body with a light dab texture), drawn only on each hill's visible face. It is threaded through four layers, with mown verges shaded darker at the forest edges, so it disappears over each brow and reappears smaller. Trees whose crown would overlap the road are not planted, which leaves rows of pale trunks along the edges.
- The blossom tree is a dark leaning trunk and limbs under about 2,000 pale pink-white dabs in six lobes.
- Valley mist is painted between the layers, so it pools at the foot of each further hill and the nearer hill cuts it off.
- A fixed paper tooth and chalky unevenness is multiplied over the whole image.

## Critique rounds (still)
1. **First full render:** The crowns read as broccoli or clover: lumpy silhouettes made of big circular dabs. A layering bug filled the meadow and road with dark interior colour, and the paper grain was too strong in the sky. **Fixes:** a smooth shaded superellipse under each crown with a fine stipple on top, a base fill painted before the meadow and road, and much less paper grain.
2. **Wide yellow-green meadow corridors looked like a golf course.** The road was drawn with its dab axes swapped, so it was hairline thin and kinked at the polyline vertices. The cart stood beside the road, and the hills had no large-scale light. **Fixes:** a darker, narrower meadow with edge shadow, roads smoothed with the brush orientation corrected and narrower widths, the cart laid out in a frame along the road (walker ahead, cart following), hill-scale light and per-tree hue variation, taller columnar crowns, and a bigger blossom tree.
3. **Far ranges glittered with speckles, and the sky was empty:** **fixes:** softer far palettes and a slight aerial blur on the two farthest layers. I added cloud strokes, which first looked like hard white contrails and were then softened into blurred bands. The road edge showed a comb-like fringe, so the road body became solid strokes with texture dabs only on top.
4. **The foreground road ended in a flat horizontal cut at the hill crest:** **fix:** a rounded brow in the near hill's crest, so the road goes over the hill.

## Animation
- The mist in five valleys drifts sideways at different speeds, using a linear cross-fade between texture offsets one loop apart.
- 16 petals fall from the blossom on periodic paths, with sway, spin and fade in and out, so the stream repeats exactly every 2 s.
- The carter walks in place: two steps per loop, a small bob, and the cart wheel's spokes turning.
- A flock of seven birds enters at the upper left and recedes into the far valley, shrinking and fading into the haze, with wingbeats at 5 per loop. It is fully invisible at the wrap point.

Seam check: the frame 59 → frame 0 difference matches a normal frame step.

## Render time
About 80 s to paint the six static layers. Each frame then takes about 2 s (layer compositing, mist, petals, birds, carter), so 60 frames took about 1 min wall time on 2 worker processes.

## Known weaknesses
- The birds cross fast (about 550 px/s at first, slowing as they recede), because one flock per loop over a long path forces the speed. They read as a quick passing flock rather than a slow glide.
- The carter walks in place with no net drift along the road, so it reads as walking rather than travelling.
- The far ranges are still somewhat pointillist compared with the reference's softer distant canopy.
- The trees lack the reference's tall, sweeping rhythm of stacked columns, and the near canopy is a little uniform in scale.
- The blossom crown edge is a scatter of individual dabs rather than lobed clusters.
- The wide empty sky band is a choice for the vertical format, but it is the least "painted" part of the picture.
