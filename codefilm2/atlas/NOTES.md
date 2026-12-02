# SOURCE II: ATLAS — notes

**The film.** Forty seconds, 1080×1920 at 30 fps (1200 frames), one continuous camera through six places on Earth at
night, every pixel a glyph of this folder's own Python. Frame 1199 is identical to frame 0, so the film loops, and
the score loops too.

```
python render.py --film                      # out/atlas_film.mp4 (1200 frames piped to ffmpeg, score muxed)
python render.py --strip 0 40 0.5            # work/strip_05s.png
python render.py --stills 5.6 9.5 ...        # full-resolution stills -> work/stills/
python render.py --film --step 6             # quick preview -> work/preview.mp4;  --range 7 14 for a part
python -m src.score                          # the score -> work/score.wav and the sync map work/sync.json
```

| t (s) | place | source file (its glyphs are its code) | passage into the next place, always through light |
|---|---|---|---|
| 0–7 | the fjord (the look test) | `world/fjord.py` and `terrain`, `aurora`, `water`, `cabin`, `sky`, `snow`, `mist` | looking straight up into the corona: its rays converge on a point, and rain falling toward the lens radiates from the same point |
| 7–14 | Kyoto in the rain | `world/kyoto.py` | the camera glides into the great paper lantern at the top of the path until its light fills the frame |
| 14–21 | the desert | `world/desert.py` | the long lens is inside the moon's light; at the end the wind blows streams of sand-code across the lens |
| 21–28 | the ocean | `world/ocean.py` | the streams turn to blue spray; at the end a wave breaks over the lens |
| 28–35 | the city | `world/city.py` | spray becomes neon rain; at the end we rise into the cloud deck, which is lit from below |
| 35–40 | above it all | `world/above.py` | out of the cloud to 38 km, the Earth's curve, its cities and the aurora on the limb; the fall forward into the aurora, and inside its light the fjord, descending to frame 0 |

`src/film.py` is the timeline: each bridge is about 0.6 s in which both places are rendered and blended while light
fills the frame in both. `src/score.py` holds the sync map that film and score share (`SYNC`): rain 6.0, gates 7.0,
lantern 13.9, moon 14.0, caravan 15.2, falling star 18.4, streams 20.9, waves 22.5/25.2/27.8, windows typing 29.0,
rise 31.0, clouds 34.8, space 36.4, the fall 38.6, home 39.97.

## New in the film (on top of the look test's engine below)

- **`engine/forms.py`**: typesetting on solid forms (planes, cylinders, ellipsoids), point-light shading,
  back-face fading, and nearest-wins compositing inside a layer. It builds the torii, the lanterns, the cabin-like
  forms and the towers.
- **`engine/land.py`**: the fjord's typeset-landscape method made general (any height function, any cameras,
  cached per place). The dunes use it, with a second fine typesetting of the caravan's ridge for the long lens,
  faded in only while the lens is long.
- **`engine/compose.py`**: the shared darkroom.
  - solid layers that occlude by their own ink;
  - glow made from a layer's own glyphs;
  - air: per-pixel in-scattering from any number of glyph lights;
  - point lamps' airlight in closed form (lantern halos in the rain, sodium and neon in the city, the surf's
    blue in the sea mist);
  - the same air seen in mirrors.
- **The water mirror is general.** Puddles on the stone path, wet sand and sea, and the rain-slicked avenue all reuse
  it, with surface maps for reflectance, roughness and body.
- **`world/rain.py`**: a world-anchored rain lattice that wraps round the camera, with drops lit by inverse square
  and drawn soft near the lens. It is shared by the fjord's end, Kyoto and the city.
- **Readable code in every place:**
  - the fjord: rays of scrolling code;
  - Kyoto: gilded vertical inscriptions on the pillars, which are the `#:` lines of `kyoto.py`
    (`for gate in path: walk_through(gate)`), and the great lantern's paper;
  - the desert: the moon's face under the long lens, and the falling star, a burning line of code;
  - the ocean: the wave sheets and their foam;
  - the city: every storey of every tower is a line of `city.py` typed window by window, and the neon signs read
    `while city.awake(): write(light)`;
  - above: the cloud deck at close range, and the aurora rays.

## The engine (from the look test)

**Scale and level of detail** (`engine/raster.py`, `engine/atlas.py`)
- A compiled (numba) rasteriser replaces SOURCE's numpy one. Each glyph takes one of three paths:
  - a **splat** under 2.6 px em: a point carrying exactly the glyph's ink area, drawn bilinearly (the far LOD);
  - a **glyph**: per-pixel bilinear sampling of the atlas level just above its screen size, through an inverse affine;
  - a **soft glyph**: a coarser atlas level, magnified, which is how mild defocus is drawn at no extra cost.
- Three orientations: billboards; **strands** (baseline along a world direction, facing the camera across it, used for
  auroral rays that converge in perspective); and **surface** glyphs (lying in a world plane: ripples, cabin walls).
- Per frame the shot submits about 0.5 to 0.9 million glyphs, and then the whole world above the water a second time
  for the reflection. By element at t = 0 → 4.9 s: aurora 0.31 → 0.66 M, land 75k, sky 42k, ripples 54k → 8k,
  mist slots 116k (about a third drawn), snow 2k, cabin 2k. Most of them are splats, so the cost goes to the near, legible ones.
- **The terrain is typeset, not scattered** (`world/terrain.py`). From five reference cameras along the move, one ray
  is cast through every cell of a text grid. Where it strikes rock, a glyph is set there, sized for constant screen
  size within four distance bands (5.4 px near, 2.5 px at 7 km). Later cameras only fill cells the earlier ones left
  bare, so there are no holes and the parallax is real. The heightfield is ridged noise carved into aretes,
  couloirs, buttresses and a four-faced pyramid peak. It is tabulated for fast marching, and the placement is cached
  on disk (about 75k glyphs).
- The mountains occlude what is behind them by their own ink: each depth layer's coverage, blurred by about half a
  glyph and saturated, is the occluder. Silhouettes are made of letters.

**Glyphs as light sources, with real light transport** (`engine/light.py`, `world/aurora.py`)
- **The aurora** is modelled the way nature makes it. Each curtain is a folded base line 100 km up. From every point
  of it a ray rises along the magnetic field, a column of code scrolling upward at 9 km/s. The field dips at 62° to
  the north, so the rays are parallel, and perspective alone makes them converge into the **corona** when the
  spiral curtain overhead surges. Colour comes from height above the base: a pink N2 hem, O 557.7 nm green fading
  upward, violet and a breath of red in the tall rays. Brightness lives on the base line (travelling bundles, groups
  and single rays at three scales) and on the rays (pulses running up). There are four curtains. One is behind the
  camera: it is never seen, but it lights every face turned toward us.
- **Clustered emitters.** Each frame the auroral glyphs are grouped into about 270 clusters (position, radiant power
  in rgb).
- **Irradiance on the land.** For every terrain glyph, the light from every cluster is summed by the cosine law and
  the inverse square, and **shadowed by the land's horizon**. Every glyph stores the skyline's elevation in 16
  directions, ray-marched once and cached. Snow facing the green curtains goes green; up-facing snow under the
  corona goes violet; the far wall's foot sits in the near wall's shadow. A sky-dome fill and starlight are added.
  The cabin window is a point light with a facing lobe.
- **Volumetric haze.** Per pixel, at quarter resolution:
  - an exponential mist layer on the water plus a valley haze, giving the analytic transmittance to whatever the ray
    meets (land, water, sky);
  - single scattering of every cluster through a Henyey-Greenstein forward phase;
  - a Rayleigh tint on the haze's share;
  - the window's airlight, integrated in closed form along each ray.

  The mist glows where the light passes and around the lamp. The same air is applied to the reflection, looked up
  along the mirrored ray.
- **Mist banks** (`world/mist.py`) are wisps of faint code a few metres over the water. Each glyph is lit by the same
  scattering sum, and the layer is softened into vapour.

**Water** (`world/water.py`)
- A **true mirror**: the whole world above the water (sky, aurora, land, cabin) is drawn again mirrored in y = 0 at
  half resolution, with each glyph's down vector flipped so its letters are true mirror images.
- **Wave distortion**: 16 travelling waves, from 45 cm ripples to a 30 m swell. For each water pixel we compute the
  exact reflected ray off the local wave normal and fetch the reflection where that ray lands.
  - Waves finer than the pixel's footprint are filtered out (anisotropic, elongated along the view).
  - Their lost slope variance becomes a vertical smear, which is why distant reflections streak like real ones.
- **Fresnel**: black glass looking down, a mirror toward the horizon (Schlick's curve, lifted as a night exposure
  records it).
- **Ripples of code**: rows of `water.py` lying on the waves, on a clipmap. Rows sit on a 2 cm world grid, and a row's
  level is how many times its index halves. Levels fade in and out with distance and height, glyph sizes cross-fade
  by powers of two, and nothing ever slides. Each glyph tilts with its wave and shows what its own face reflects.

**Lens and finishing** (`engine/lens.py`, `world/snow.py`)
- Oval bokeh: snowflakes are drawn sharp into five layers by circle of confusion, and each layer is convolved with
  a vertically oval disc with a slightly bright rim.
- Per-glyph motion blur over a 180° shutter, from each glyph's world velocity and the camera's own motion (shutter
  open and close cameras). This covers streaking flakes, rays streaming up, and stars sliding as we tilt.
- Bloom (an energy-conserving pyramid).
- Halation (a red-orange fringe from the film base).
- Anamorphic streaks on point highlights only (a local-peak detector, so curtains do not streak and stars and the
  window do).
- Radial chromatic aberration and vignette.
- ACES filmic grade (Hill fit, with its input and output matrices) with a soft knee that approaches white but never
  reaches it.
- Luminance-dependent film grain, new every frame.

**Sound** (`src/score.py`): numpy synthesis.
- Cold wind: wandering resonant band-passes in gusts, with a whistle.
- Water lapping, and small drops while we skim.
- A deep warm D pad, its filter opening as we rise.
- A high bell chime climbing D-major pentatonic as the corona blooms, echoed an octave up, with an air shimmer.
- A distant stick-slip ice creak and the dispersive "pew" of singing ice.
- Convolution reverb.
- BS.1770 loudness to −14.0 LUFS, and a look-ahead true-peak limiter: −2.2 dBTP measured (ffmpeg ebur128).

## Render cost

All figures are for the final render on the shared 4-core box: two worker processes, both niced, while two other
look tests were rendering.

| | |
|---|---|
| CPU per frame (state, both passes, light, air, post) | **9.7 s** (single thread) |
| Wall time per frame | **5.0 s** with 2 workers |
| Wall time for the whole film | 748 s |
| First run only: tabulating and typesetting the land | about 60 s, then cached in `work/cache/` |
| First run only: the glyph atlas (26 sizes × 7 weights) | about 4 s, 125 MB, cached |

Roughly a third of each frame goes to rasterising (main and mirror passes), a third to building the world
(aurora layout, ripples clipmap, clustering, irradiance) and a third to the air, the mirror lookup and the lens
stack, all at 1080×1920.

Deliverables:
- `out/atlas_test.mp4`: H.264 High, CRF 18, yuv420p, AAC 320k. The score is −14.0 LUFS and −2.2 dBTP, measured on
  the muxed file.
- `work/stills/`: hero stills at 1.0, 2.6, 3.6 and 4.93 s.
- `work/strip.png`: every 0.25 s.

## Round 2 changes

1. **Colour separation.**
   - The land's aurora light is kept at 60 % of its hue, as a tint on the faces it shines on. A cool blue-white
     sky fill (`S.SKYFILL`) lights every face that sees the sky.
   - Rock albedo is lowered to a near-black blue-grey.
   - The haze and mist scatter mostly cool light. `shot.desaturate` spares warm light, so the cabin glow stays
     amber.
   - The water body is a deep blue-black, the Milky Way is brighter and the wide aurora glow is reduced.
   - The aurora is now the only saturated green in the frame.
2. **The corona.**
   - There are now two folded spirals. Folds at three scales roll along them, and the base line rises and falls by
     ±9 km.
   - Brightness waves race along the curtains, with flicker at about 5 Hz and pulses running up the rays.
   - The ray tops are ragged.
   - Coronal rays are slotted in a warped height, a = W(e^(u/W) − 1) with growing letters, so the same few hundred
     characters per ray climb about 5000 km into the vanishing point. There they crowd into a glowing zenith term
     with white, violet and green light.
3. **The near walls.**
   - Deep couloirs (165 m spacing) and stronger buttresses, with snow filling the concave gullies.
   - Near bands are typeset in columns, and every glyph is turned each frame to the land's projected fall line, so
     the text runs down the gullies.

## Honest review of the frames

- **Works:**
  - the corona forming from perspective alone, with streaming rays of legible code;
  - the pink hem;
  - mirror reflections of peaks, curtains and the cabin window, broken by the waves;
  - mountains whose silhouettes and couloirs are letters;
  - the cabin's warm light on its snowy spit and its streak in the water;
  - haze between the mountain layers;
  - flaring stars;
  - snow in bokeh and motion blur.
- **Weaker, and next on the list:**
  - The first 1.5 s are very dark (a deliberate night opening, but the walls are dim).
  - The ripples near the lens are mostly motion-blurred at the start. Their code is readable in the middle distance
    and in the rippled reflection.
  - A dark speck of about 8 px remains exactly at the convergence point.
  - The far massif is a little regular.

## What scales to a full film

- **It is per-frame pure.** Every frame is a function of t alone, so a film parallelises across any number of
  machines with no state.
- **Everything is linear in glyph count and in pixels touched.** Most glyphs are cheap splats. The cost sits in
  the near, legible glyphs, in the half-resolution mirror pass and in the post stack.
  - On a 32-core box, a 3-minute film of this density renders in a few hours.
  - A GPU port of `_raster` (it is already a per-glyph loop) would make it real-time-ish.
- **Typeset landscapes generalise.** Any heightfield or SDF world can be typeset from reference cameras along a
  path. That is the way to scale to new locations (a glacier, a city, a forest of code). The horizon maps make
  shadows from any set of glyph lights affordable.
- **Glyph light transport generalises.** Any emissive glyph element (fireworks, a city's windows, bioluminescence)
  can drop its clusters into `irradiance` and `inscatter`, and everything else lights up and glows in the haze.
- **Mirror passes generalise.** Planar reflections of everything (water, wet streets, ice) cost one extra
  half-resolution pass.
- **What does not scale yet:**
  - per-frame clustering is O(glyphs) in numpy;
  - the ripple clipmap is rebuilt in Python each frame;
  - the terrain cache is per camera path (any change to the move re-typesets the land, about 1 minute);
  - the 125 MB glyph atlas would want sparse residency for bigger character sets.

  For a feature, the next steps are:
  - render in tiles;
  - keep the atlas as a GPU texture array;
  - cache light clusters hierarchically;
  - give the land a proper shadow-map cascade instead of horizon maps when the camera moves kilometres, not
    metres.
