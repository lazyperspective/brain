# 05 · The Eclipse

## Technique
- `scene.py` (numba) ray-marches a real 3D scene into a monochrome "photograph": a moor heightfield with tussocks and a worn path, 14 standing stones plus a fallen one and four boulders (each a smooth-max of random facet planes with fbm weathering, a granular bump and lichen/runnel albedo), and an SDF robed figure with sloped shoulders, a bunched hood and a head tilted back. Lighting: a low key light from the left, a back light from the eclipse direction that throws shadows toward the camera, sky ambient and AO, all with soft shadows. The camera is a long lens (f = 2000 px) looking up the hill.
- `render.py` adds the rest of the photo: about 330k grass blades in tussock fountains (wind sway is periodic over the loop), a corona of helmet streamers, polar plumes and fine striations, a twinkling star field, distant ridges, three drifting depth-masked mist sheets, depth of field focused on the ring, halation and static film grain.
- Print simulation: luminance is graded onto a cobalt → warm-white palette, with a separate saffron palette for the robe. A solved separation LUT (forward model: multiplicative ink transmittance on paper, K by GCR) converts that to CMYK. Each plate is screened with round dots at 4.8 px pitch and 15/75/0/45° angles, with ragged dot edges, dot gain, 1–2 px misregistration and ink-density mottle, then printed onto toned paper with fibre texture, edge yellowing and dust specks. The screens, paper and grain are generated once and stay locked to the page.

## Critique rounds (still)
1. **First full-res still:** Stones looked like smooth tombstones and the ring read as a line. Paper scratches looked like shooting stars, the sky was navy rather than black, the corona was a neon ring with a uniform sunburst, the foreground was a uniform blue carpet, and the GCR put 77% K into the mid-tones, so the crest became a dark trench. **Fixes:** faceted megalith SDFs placed by hand for the composition, a narrower lens and a new eye height, the GCR limited to the deep shadows, a reworked corona and a darker sky.
2. **Halftone looked like a mesh of crosses:** the cos-sum dot was in checkerboard over most of the image, the screen was too coarse at 6.2 px, the figure looked like an orange box, and dark areas went purple. **Fixes:** round dots at a 4.8 px pitch, less dot raggedness, a new figure (taller, sloped shoulders, hood, flared hem, train), a penalty on magenta in the separation solver, and a less saturated cobalt in the darks.
3. **Foreground mush and missing stars:** fine blades dissolved into the halftone, and a bug masked out every star more than 3 radii from the sun. The stones still looked like plaster, and a mist sheet's hard depth mask drew a bright slab inside the ring. **Fixes:** blades grouped into tussock fountains with lit-side shading, granular bump plus lichen crust and runnels on the stones, the star mask corrected and the star field thinned, mist streaked horizontally and soft-masked by depth, and a back light added for long shadows toward the viewer.
4. **Busy foreground competed with the eclipse:** **fixes:** stronger long-lens depth of field on the near grass, a darker fall-off toward the bottom edge, darker ground albedo and brighter backlit blade tips.

## Animation
The corona striations cross-fade between two fields with a per-angle phase, so they shimmer. A subset of stars twinkle. Grass sways under two travelling gust waves, both periodic over 2 s. The robe hem and lower robe move with the wind, re-rendered per frame inside the figure's bounding box. The mist sheets drift sideways, with a linear cross-fade between offsets one loop apart so the loop is seamless. The halftone screen, paper and grain never move. Seam check: the frame 59 → frame 0 difference equals a normal frame-to-frame step (mean abs 1.24 vs 1.24).

## Render time
About 60 s for the static ray-march (2 threads). Each frame takes about 9 s (figure re-render, 330k blades, compositing, separation, four screens), so 60 frames took about 5 min wall time on 2 worker processes.

## Known weaknesses
- The figure is small (about 120 px of visible height), and at that size the robe reads as a simple bell shape. The head is a plain ellipsoid.
- The far side of the ring floor is a fairly flat pale band with a straight upper edge.
- The foreground is still busy, and some magenta shows in the darkest blue shadows.
- Grass sway makes the halftone dots under the foreground change every frame. That is correct for a printed moving image, but the bottom third looks more animated than the rest.
- The mist drift is subtle, and the distant ridges barely register.
- The corona is far larger than a true eclipse would be at this focal length. That is an artistic choice.
