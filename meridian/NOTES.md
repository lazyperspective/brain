# MERIDIAN -- engine notes

MERIDIAN is rendered by the ATLAS engine (`src/engine/`), upgraded for this film. Every pixel is a glyph of the
film's own source: the engine reads `src/**/*.py` at runtime (`material.py`) and each world draws itself with the
characters of its own file (`world/glacier.py` is written in `glacier.py`, and so on).

## Pipeline per frame
1. **Journey** (`journey.py`). There is one camera. Its orientation and focal length are sums of smootherstep steps,
   so they are C2, never overshoot and return exactly to their start for the loop. Each world flies its own `Path`
   (speed and heading tracks integrated at 400 Hz and fitted with a cubic spline). Frame 1799 is frame 0's instant.
2. **Typesetting** (`typeset.py`, new). Generic SDF typesetting: rays from 25-35 reference cameras along the path hit
   the world's SDF, and glyph lattices are laid per distance band (em 13 px near, 4 px far). There is occupancy
   culling so bands do not double up. Normals, ambient occlusion and soft sun shadows are baked into a cached
   `.npz` keyed by the SDF's source. That gives 120k-580k world-anchored glyphs per world.
3. **LOD at render**. Each glyph keeps the em it was typeset for and fades out when the camera makes it 0.42x or
   2.3x that size, so no holes and no dot clouds. Under 2.6 px a glyph becomes an ink-exact splat.
4. **Surfel visibility** (`raster.zsplat`). Solid glyphs are splatted as tangent-plane discs into a quarter-res
   depth buffer, and hidden glyphs fade out by 5-sample fractional visibility. Everything left adds as light.
5. **Lens** (`shot.py`). Per-glyph CoC goes into 6 defocus bins at half or quarter res, convolved with an oval
   anamorphic bokeh kernel with a bright rim. Gas layers (mist, steam, cloud, beams) are softened separately.
   Per-glyph motion blur comes from the shutter cameras plus glyph velocity.
6. **Air** (`volume.py`). Exponential height fog plus haze, with closed-form optical depth per glyph and per pixel,
   HG sun in-scatter and screen-space god rays (a numba radial march).
7. **Water** (`mirror.py`). The world is drawn mirrored at half res. Per-pixel wave normals feed the reflection
   fetch, with Schlick Fresnel, footprint-filtered roughness smear, wet mask from the depth buffer, and puddle maps.
8. **Finish** (`lens.py`). Bloom, halation, 4-scale anamorphic streaks, chromatic aberration, vignette, grade
   (tint, saturation, contrast, split toning), lift, ACES-like curve with a soft knee (no clipped whites), sRGB, grain.
9. **Film** (`film.py`). The cave's mouth shows the coast's own render (a portal), so those two share one coordinate
   system. The other worlds meet in 1.2 s smootherstep crossfades inside mist, glare, blinding sky, bubbles and
   cloud. Each world's light is multiplied by its own exposure before mixing, so brightness never jumps.

## New in this film
- Generic SDF typesetting with baked AO and sun shadow, and a source-keyed cache (replaces the old per-world land code).
- Hero lines: `material.line` returns one real line of a world's own file, and `kit.hero` lays it into the world.
  Lines can be projected onto curved stone (canyon), along a contour (terraces), on a wave lip (volcano), on a
  blade (kelp), on a neon sign (city) or on the hem of an aurora (space). `kit.fade` brings them in without pops.
- A direction-anchored sky dome of glyphs (`dome.py`) that never crawls, and shading functions per world
  (Snell's window, a sunset with mountains, the limb of the Earth).
- Wrapped particle lattices anchored to the world (`particles.py`): rain, dust, plankton, motes.
- 3D noise, Worley 2D and 3D.
- Fragments of the frame-difference spike check and a pipe of raw frames to ffmpeg. No PNG sequences.
- Score (`score.py`): 8 synthesised instruments, a theme passed between them, SFX on the picture's hero events,
  a circular reverb (the loop is seamless in sound), -14 LUFS and true peak under -1 dBTP.

## Engine fixes found by the critique loop
- `shot.Frame.render`: glyphs hand over from the sharp pass to the first bokeh bin across circle-of-confusion
  0.96-1.6 px (a crossfade), not at one threshold. A focus pull used to carry a whole sky across the threshold in
  one frame; the sharp pass draws ~50 % brighter than the bin, so the frame dimmed at once (kelp, 36.27 s).
- A faded solid glyph still writes depth and so still hides what is behind it (a black hole where it was). To
  remove a solid, drop it (`take`), or dissolve it glyph by glyph (canyon rim); do not lower its alpha. A global
  "under half alpha stops occluding" rule was tried and reverted: the LOD window fades alpha too, and the near
  ground of the terraces opened up.
- `typeset.trace` marches up to 2400 steps (was 600) for grazing rays over flat floors.
- `render.py`: numba's GNU OpenMP layer kills children forked from a process that already used it (the first it2
  render died at frame 811 after the main process re-typeset a world). The renderer uses the fork-safe
  `workqueue` layer and runs any missing typesetting in a separate process (4 threads) before forking workers.
- `journey`: per-world exposure can follow the camera (`kelp.look` stops down as the camera looks up into the
  surface).

## Render cost (measured)
- Preview (540x960, 3 workers, `veryfast`): 2.7-2.9 s CPU, 0.72-0.79 s wall per frame; 22-24 min for 1800 frames.
- Full-resolution stills: 2.6-6.3 s CPU per frame.
- Final film (1080x1920, 3 workers, x264 `slow` CRF 18): 2502 s wall (41.7 min), 4.56 s CPU / 1.39 s wall per frame.
- Typesetting (cached by source text and cameras): 1-6 min per world with 4 threads, only when a world's shape or
  flight changes.
