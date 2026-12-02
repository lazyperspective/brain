# SOURCE II: ORIGIN — look test

`out/origin_test.mp4`: 5.0 s, 1080×1920, 30 fps (150 frames), H.264 CRF 18, yuv420p BT.709, with AAC 320k audio. The score is −14.0 LUFS integrated with a −1.3 dBTP true peak.

**The universe compiles itself.** A caret blinks in the void. A key-click, then the caret detonates: a shell of code races past the lens, cools along a black-body ramp into a nebula with dark dust lanes and god rays, and collapses into a spiral galaxy of a quarter million glyphs. Every pixel is glyph light. There are no sprites, images or overlays. Haze, rays, flares, halation and bokeh are all computed from the glyphs' own emission.

`work/stills/` holds the hero stills, and `work/strip.png` has a frame every 0.25 s.

## Material
- `src/engine/material.py` reads every `.py` under `src/` at runtime: about 57,800 non-blank characters.
- That listing is read again from the top as many times as needed to fill N = 250,000 glyphs (about 4.3 passes). Any run of consecutive ids is still readable code.
- SOURCE's scene files were deleted, so the material is this test's own engine plus `src/origin.py`.
- The caret is a real character: the `|` in `origin.py`'s docstring (`The caret:  |`). It becomes the galaxy's centre.
- The foreground stars are six of the `*` operators in the code.

## New engine: `src/engine/lux.py` (replaces SOURCE's `render.py`)
1. **Scale and level of detail.** All 250k glyphs are evaluated every frame.
   - A glyph that is big and sharp enough to read (em ≥ 3 px at its layer and circle of confusion < 0.6 em) is a *letter*, affine-sampled from the FreeType atlas.
   - Every other glyph is a *splat*: a bilinear point carrying exactly the glyph's ink energy. The new `atlas.inkarea` table holds that energy in em², so the level of detail never changes brightness.
   - A letter **budget** (14M samples per pass) demotes the smallest letters to splats when a frame fills with huge moving letters. Without it the bang frame took 108 s; with it, 13 s.
2. **True per-glyph motion blur.** Each glyph carries `prev`, its position half a frame earlier under the previous camera (a 180° shutter).
   - Letters are drawn as up to 6 copies along their screen streak, each affine-stretched along the motion so the copies join into a smear.
   - Splats are laid down as a dotted line one layer pixel apart, up to 384 samples.
   - In flight, glyphs also roll to lie along their streak.
3. **Depth of field with anamorphic oval bokeh.** There are 8 circle-of-confusion layers (0–96 px). The far layers are drawn at half or quarter resolution and FFT-convolved with an upright oval disc that brightens toward its rim.
4. **Dust (absorption).** Dust glyphs are rendered first as optical depth, together with its mean depth. Every emitter is classified as in front of or behind the local dust.
   - Light behind the dust is multiplied by `exp(-tau)`, where tau combines each dust letter's crisp ink with a soft body of fine dust around it (`dust_body`).
   - As a result, a dark lane has legible dark letters along its edges.
5. **Glyph light.**
   - Emitters are splatted into a 1/8-resolution irradiance field, blurred at three scales.
   - Glyphs with `albedo` (gas, dust) add back what falls on them, so gas beside the hot heart glows and dust lanes pick up a warm rim.
6. **Participating medium.**
   - *In-scatter:* a multi-scale glow of the frame's light, weighted by a gas-density map, so the nebula is its own haze.
   - *God rays:* the scene names its light-source glyphs (the hot heart, and every glyph during the flash). They are splatted into a quarter-resolution light buffer that is shadowed by the dust.
   - The rays are true radial scattering: the buffer is resampled into polar coordinates around the source, given a decaying cumulative sum along every ray (`lfilter`) and mapped back. Dust lanes therefore cast dark shafts.
7. **Lens:**
   - energy-conserving glare
   - anamorphic streaks from hot glyphs (two-sided exponential horizontal blur at three lengths, tinted blue)
   - red-orange **halation** around highlights
   - lateral **chromatic aberration**, growing with radius² (red out, blue in)
   - natural vignetting
8. **Film:**
   - an exposure "iris" that clamps on the flash
   - an **ACES-fitted** tone curve plus a soft shoulder, so highlights roll off and never clip flat
   - a split-tone grade (warm highlights, teal shadows) and a blue-black floor
   - luminance-weighted **grain** with a little chroma, none in the black, fixed per frame and deterministic

## The shot (`src/origin.py`)
- **0–0.6 s:** a 50 px caret blinks in absolute black. It draws in and heats white on the key-click at 0.5 s.
- **0.6 s:** the detonation is a point flash with an anamorphic bar. The shell races past the lens as motion-blurred, radially rolled code streaks, and huge letters fly by in the first frames.
- **0.8–3.0 s:** the shell cools along a black-body ramp (white, gold, orange, deep red, violet), and the cooling rate varies cloud by cloud.
  - Gas is drawn onto filaments: Newton steps onto the zero set of a noise on the sphere, which gives a supernova-remnant web.
  - Gas gathers into clouds by importance sampling.
  - Dust is 13 *ribbons*: pages of code, rows of consecutive glyphs, bent around the heart. They read as dark lanes, and the compact white-hot heart streams god rays through them.
- **3.0–4.4 s:** gravity collapses the cloud from the inside out. Every glyph spirals home in cylindrical coordinates while the camera rises and rolls. Star formation runs outward a beat behind the collapse.
- **4.4–5.0 s:** the hero holds while the galaxy turns on a flat rotation curve. It has:
  - a golden-white bulge
  - blue arms whose gas is lines of code laid along the log spiral, rolled to follow it
  - dust lanes through the arms
  - pink HII knots
  - an old-star disc
  - six foreground asterisks flaring across the lens
- **Camera:** one Catmull-Rom move through six keys, with focus pulls on every key, a short shudder at the blast, real parallax throughout and roll on the rise.

## Sound (`audio/score.py`, numpy only)
A near-silent 55 Hz hum leads to a double mechanical key-click at 0.50 s and a reversed-air inhale. The bang at 0.6 s is:
- a sub-boom falling from 95 to 27 Hz
- a saturated body thump and a noise crack
- a band-swept whoosh panning left to right

A dark drone and rumble follow. From 2.9 s a six-voice formant choir ("ah") on a D major add-9 swells, with a shimmer of high partials rising an octave. The master goes through a BS.1770 meter (in numpy) and a 4× oversampled true-peak limiter, and is checked with ffmpeg `ebur128`: −14.0 LUFS, −1.3 dBTP.

## Cost
The final render ran on 2 workers at nice 10 (the 4 cores were shared with two other tests). It took **530 s wall for 150 frames** and averaged **6.6 s CPU per frame**, single-threaded numpy per worker.

| part of the frame | CPU | notes |
|---|---|---|
| state | 0.5–2.8 s | evaluated twice per frame (t, and t − ½ frame for the shutter); noise/curl over 250k glyphs |
| prep and LOD | 0.03 s | |
| raster | 0.1–10 s | about 1.5 s for the galaxy; most at the bang, when about 25M splat samples and thousands of stretched letters stream past the lens |
| post | 1.3–1.6 s | medium (in-scatter and polar god rays), lens, film |

Typical frames:

| frame | CPU |
|---|---|
| caret | 2.5 s |
| bang | 9–13 s |
| nebula | 5–9 s |
| galaxy | 6–9 s |

Disk: the folder is 383 MB, of which the glyph atlas cache is 328 MB. No frame sequences are kept; frames are piped straight to ffmpeg.

To reproduce, from this folder:

```bash
nice python audio/score.py          # audio/score.wav
nice python film.py --stills 2.4    # full-res stills -> work/stills/
nice python film.py --strip         # work/strip.png
nice python film.py --render        # out/origin_test.mp4 (with audio)
```

## What scales to a full film
- **Scales as is:**
  - The renderer is resolution- and count-agnostic, and frames are pure functions of t, so they render in any order on any number of processes.
  - The level-of-detail system plus the letter budget keeps cost bounded by what is *legible on screen*, not by glyph count. A million glyphs is mostly splats, about +1 s per frame.
  - Post (medium, lens and film) is about 1.4 s per frame, flat, independent of content.
- **Should move to GPU (or numba) for a feature:**
  - the letter rasteriser (gather plus `bincount`)
  - the per-layer FFT bokeh
  
  Both are embarrassingly parallel. A CUDA or WebGPU port of the same passes would be about 100× faster and allow 4K.
- **Would improve with time:**
  - Depth-aware dust: one front/back split per glyph now; a few depth slices would be better.
  - The froxel medium is currently screen-space: a real 3D low-resolution light volume would let rays come from multiple sources with parallax.
  - Temporal accumulation for grain-free 4K masters.
  - An audio-reactive coupling: the score's energy curve driving glyph heat, as SOURCE's `beats.json` did.
- **Fragile points:**
  - God-ray strength depends on the light buffer's cap (`RAYCAP`) and on where the dust lies. They need art direction shot by shot, as on a live-action set.
  - The bang's first frames are the most expensive (8–13 s CPU) because thousands of large letters stream past the lens.
