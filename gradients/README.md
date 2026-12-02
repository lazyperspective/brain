# Gradient Study

Twenty textured gradient strips, each 600 × 3000 px (1:5), plus a 2× export at 1200 × 6000. Every strip is drawn per pixel with JavaScript and Canvas in headless Chromium, and every one is deterministic from a fixed seed.

![overview](out/overview.png)

## The system

- **Format.** The gradient field is the top 600 × 2100 px (70 %). The spec block is the bottom 900 px.
- **Grid.** 40 px margins and 12 columns of 36 px with 8 px gutters. The baseline unit is 12 px: the original 8 px unit scaled ×1.5, like the type, and every baseline and rule in the block is a multiple of it. The spec block uses a hanging indent: labels and the index sit in columns 1–2, content starts at column 3. Every rule, row and size is fixed in `src/system.js` (`GS.LAYOUT`, `GS.TS`). Every value has a fixed number of line slots (TYPE 1, MODEL 2, TEXTURE 2, SCALE 2, STRENGTH 1, BLEND 1, SEED 1), so the 20 blocks line up exactly.
- **Type.** Fonts are loaded from the system files with `FontFace`. The name is Inter Display SemiBold 56 px (−0.026 em) on two balanced lines, and the index is Inter Display Light 56 px. The mood line is Inter 20 px and the technique Inter Medium 16 px. Labels are Inter SemiBold 13 px caps with +0.06 em tracking. JetBrains Mono 16 px sets all data (HEX, RGB, %, °, px), so the figures are tabular. Text is aligned to the edge of the glyph ink, not the glyph box. Long values wrap at the ` · ` separators within their slots. Guards throw an error on any overflow or collision rather than shrinking the type; `node render.js --check` runs them without rendering.
- **Spec block.** It shows the family and a location/time stamp, the index, the name and the mood line. Next comes the untextured base ramp, drawn as a bar with a tick at each stop, and then the stop table: swatch, HEX, RGB and position. Below that are type, model, texture technique, scale, strength, blend and seed, and the series mark `GRADIENT STUDY — NN/20`. The paper or ink colour of the block and the text colour are chosen per strip; the layout is the same on all of them.
- **Honesty.** The printed stops are exactly the stops the base gradient is drawn with. They are interpolated in **OKLab** through a 4096-entry linear-light LUT (`GS.Ramp`). Textures only modulate that base (luminance masks, quantisation, ink separation, displacement), which is why the block says “BASE STOPS EXACT · TEXTURE MODULATES”. Angles follow CSS conventions (0° = to top, clockwise; the line length is |w sin a| + |h cos a|).
- **No banding.** All work is done in float linear light. The result goes to 8-bit sRGB with a ±1 LSB triangular (TPDF) dither. The only stepped bands are the deliberate quantisations in 03 and 12.
- **Toolkit (`src/system.js`).** Seeded mulberry32 RNG and integer hashes, gradient noise, fbm, ridged fbm, Worley F1/F2, separable Gaussian and exact sub-pixel blur, ACES filmic, OKLab conversion, CSS-exact linear/radial/conic models, the spec-block renderer and metadata/CSS export.

## The strips

| # | Name | Gradient model | Texture technique |
|---|------|----------------|-------------------|
| 01 | Polar Night Aurora | Linear 180°, fold-warped so the bands follow the curtain hem | Aurora ray curtains: three fbm-folded sheets, 1D ray striation converging on a corona point, pink hems, stars, tiered spruce horizon, bloom |
| 02 | Neon City Rain | Linear 172°, carried by glyph size, weight and brightness | Code-as-image: a JetBrains Mono token field in syntax colours (violet keywords, green strings, orange numbers, slate comments), two-scale bloom, drip smear, 900 refracting lens drops |
| 03 | Desert Noon Shimmer | Linear 180°, screen space | Isometric 2:1 voxel dunes (painter's algorithm), hue-shifted face shading, 8×8 Bayer ordered dither, heat-shimmer row wobble, inferior mirage, pixel caravan |
| 04 | Bioluminescent Tide | Interference: vertical axis + three wave trains | Perspective breaker crests (6.2·ln z spacing), a domain-warped Worley F2−F1 caustic net on wet sand, plankton sparks, bloom |
| 05 | Kyoto Monsoon Dusk | Linear 200° | Hidden autostereogram (Thimbleby–Inglis–Witten links, 88 px period) of a torii, a pagoda and puddle ripples, in a rain-dash and lantern-bokeh pattern |
| 06 | Volcanic Glow | Multi-light: four inverse-square emitters | Warped Worley basalt crust with incandescent cracks, lit ash plume, embers, red-orange halation, ACES, grain |
| 07 | Redwood Cathedral | Radial, centre above the top-right corner | God rays (angular canopy-gap noise × haze), five trunk planes with aerial perspective, dust motes, ferns, ACES, film grain |
| 08 | Golden Hour Wheat | Linear 160° | Chalky gouache: 17k dry-brush bristle strokes on a flow field, impasto sun, cold-press paper tooth with pigment granulation |
| 09 | Nebula Birth | Domain-warped fbm blended with a radial core | Volumetric dust pillars and ridged lanes with τ reddening, rim light, emission bloom, a young cluster, anamorphic streak flares, ACES |
| 10 | Rainforest Canopy | Banded: 8 depth planes, plane k = ramp(k/7) | Cut cardstock pop-up: fronds, monstera with fenestrations, palm leaves, soft drop shadows, cut-edge light, paper fibre |
| 11 | Arctic Ice | Bilinear mesh, 2×3 nodes | Crisp low-poly: jittered triangulation of a ridged ice heightfield, flat Lambert facets, rare glints, 4-sample edge coverage |
| 12 | Cherry-Blossom Morning | Linear 135°, quantised to 12 floss colours | Cross-stitch on aida: 10 px cells, two-ply twisted X strands, checker twist, weave lines, corner holes, stitched sprigs, grain, 0.45 px blur |
| 13 | Summer Thunderstorm | Linear 90° along a log-frequency axis | Synthetic spectrogram: rain hiss and clicks, rolling rumble, seven broadband strikes, wind harmonics, 3×2 px bins |
| 14 | Lavender Field | Linear 20° | Needle felt: 150k wool fibres, wool tufts, perspective rows to a vanishing point, floret nubs, felting-needle dimples |
| 15 | Coral Reef | Conic from 158° | Tin-toy lithograph: CMYK separation with GCR, AM halftone at 15/75/0/45°, plate mis-registration, ink grain, tin sheen, wear chips, toy fish |
| 16 | Moonlit Snow | Radial on the moon | Snow-globe bokeh: 7-blade aperture discs with bubble rims, onion rings and chromatic fringing, sharp flakes, moonlit drifts, globe vignette |
| 17 | Solar Flare | Spiral: radial term + triangle-wave log spiral | Slit-scan time smear: each row is a later frame of rotating fbm plasma, with 10 frames integrated per pixel, vertical filaments and bloom |
| 18 | Autumn Maple | Linear 225°, sampled per tile | Escher-style metamorphosis: square tiles whose edge curves grow into interlocking leaf shapes, figure/ground tones, woodblock outline and inset, washi grain |
| 19 | Misty Fjord Dawn | Mirrored linear: t = distance from the horizon | Fjord-wall ridges in mist, a rowing boat, a mirror reflection with rippled wave distortion and glints, tilt-shift blur bands |
| 20 | First Frost | Cellular: Worley F1 to 15 crystal nuclei | Guilloché engraving: rosette rings and epicycloid spokes whose line width swells in the darks, frost feathers along the cell seams |

## Files

```
src/system.js          shared design-system module (grid, type, noise, colour, models, spec block)
src/strips/NN_slug.js  one file per strip: metadata, stops, model, texture spec, render()
render.js              Playwright runner; writes PNGs from canvas.toDataURL
out/NN_slug.png        the 20 strips, 600 × 3000 (deviceScaleFactor-1 page)
out/2x/NN_slug.png     2× exports, 1200 × 6000 (deviceScaleFactor-2 page)
out/overview.png       all 20 side by side, scaled down, with a title
out/palettes.json      name, stops (HEX, RGB, %), model/angle, geometry, texture spec, seed
out/palettes.css       CSS approximations of each base gradient (custom properties + classes)
```

## Rendering

```sh
nice -n 19 node render.js          # all strips + overview, JSON and CSS
nice -n 19 node render.js 3 12     # selected strips (then reassemble)
nice -n 19 node render.js --assemble
nice -n 19 node render.js --check  # lay out every spec block, report overflow/collisions
```

**About the 2× export.** The spec block is drawn natively at devicePixelRatio 2 as vector type, rules, swatches and a ramp bar at device resolution, so it is sharp at any zoom. The procedural field is computed once on its native 600 × 2100 grid, because every texture scale in the specs (halftone cell 8 px, aida cell 10 px, pixel 3 px, …) is defined on that grid. At 2× the field is enlarged: nearest-neighbour for the hard-pixel strips (03, 12, 13) and high-quality smoothing for the others.

`render.js` requires `playwright`. If it is not installed locally, it falls back to the global install.

`palettes.css` is an approximation. Linear, radial and conic models are reproduced as CSS gradients with `in oklab` interpolation. The mesh, interference, multi-light, domain-warp, banded, spiral, mirrored and cellular models get the nearest CSS gradient, and each one is labelled as such. No CSS gradient reproduces the textures.
