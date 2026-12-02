# SOURCE II: ORIGIN

`out/origin_film.mp4`: 40.0 s, 1080×1920, 30 fps (1200 frames), H.264 CRF 18 with AAC 320k audio. The score is −14 LUFS integrated with a true peak of −1.3 dBTP. It **loops**: frame 1199 is pixel-identical to frame 0 (`python film.py --loopcheck` reports a max difference of 0).

**The universe compiles itself.** One camera, no cuts. A caret detonates into a shell of code; the shell cools into nebula pillars and falls into a galaxy. The camera dives into one knot of the galaxy's arm, where a star is born and a world forms, is struck and gets its moon. Rain fills its seas, clouds and cities write themselves across it, and a rocket climbs toward the lens. Then the camera pulls back through everything until the universe falls into the blinking caret of frame 0.

Every pixel is a glyph of the program's own source, read at runtime: 133,105 non-blank characters, read three times over to make 400,000 glyphs. Nothing else is drawn.

## Each subject is made of the code that defines it

| subject | source file | glyphs | what you can read on it |
|---|---|---|---|
| bang lines, pillars, galaxy | `origin.py` and the engine (`lux.py`, `fields.py` …) | about 260k | thrown lines (`rN = R_SHELL * …`), `def ignite(t, r):`, the galaxy's maths (`def omega(r):`, `"""the rotation curve…`) |
| the sun | `sun.py` | 28.9k | rows of the photosphere are its lines on latitudes; jets and prominence loops are its last lines, flowing along their arcs |
| the planet | `planet.py` | 21.9k | the crust is the file typeset on the globe; boulders are shells of consecutive lines |
| the moon | `moon.py` | 15.3k | impactor, debris ring and moon |
| the sea and rain | `ocean.py` | 11.3k | lines falling as rain; the sea surface is the file |
| the clouds and air | `sky.py` | 17.8k | swirling cloud bands, lightning, the limb glow; earlier, the solar wind |
| the cities | `city.py` | 13.1k | typeset into the night continent and typed out glyph by glyph |
| the rocket | `rocket.py` | 10.4k | its trail starts with `def launch(t):` and the lines that follow |

`cosmos.py` nests the frames of the world. Glyphs leave the galaxy for the star-forming knot and shrink with their frame:
- the galaxy
- the star system, 1/150 of it
- the planet's neighbourhood, a further 1/12

`lens.py` is the one camera: keyed poses per frame, joined by *geometric* dives, so a fall of five orders of magnitude feels like one push. `world.py` holds the shared surface tools: typesetting a globe, exact facing, and surface-oriented letters.

## Engine (`src/engine/lux.py`), new since the look test
- **Oriented glyphs:** a glyph can lie on a surface. The screen images of its baseline and down vectors give an exact per-glyph affine, with level of detail chosen from its larger singular value. The handedness is validated numerically: the text reads unmirrored on every globe.
- **`front` emitters:** a body's own light is never hidden by its own dust. Planets are dust *and* light, so a planet occludes the stars and the sun behind it.
- **`max_em`:** glyphs above a per-look screen size fade, so no giant letters smear the frame when a camera passes near matter.
- **Half-resolution previews:** set `FILM_SCALE=0.5`. All design is in 1080×1920 coordinates; padding, depth of field and lens effects scale.
- **God rays shadowed along the whole ray:** the dust's optical depth, resampled into the same polar grid, is accumulated along every ray.
- **Unchanged from the look test:**
  - level of detail (letters or energy-exact splats, with a letter budget)
  - true per-glyph motion blur
  - eight depth-of-field layers with oval anamorphic bokeh
  - dust absorption with front/back classification
  - glyph-to-glyph irradiance
  - in-scatter haze and polar god rays
  - glare, anamorphic streaks, halation and chromatic aberration
  - an ACES tone curve with a soft shoulder
  - grain

## Score (`audio/score.py`, numpy only), synced to the picture
The score reads the picture's own event times from the code (boulder strike times from `planet.py`, lightning from `sky.py`, the launch from `rocket.py`), so each hit lands on its frame. The full sync map is in `audio/sync.json`.

| time (s) | sound |
|---|---|
| 0.50 | key-click |
| 0.60 | the bang (sub-boom, crack, whoosh) |
| 0.95–1.6 | swishes of the thrown lines |
| 1.3 | a dark choir |
| 4.6 | the `def ignite` whoosh |
| 5.4 | the choir opens into D major |
| 7.8 | a riser into the dive |
| 11.4–13.5 | the protostar's heartbeat |
| 13.55 | ignition: a reversed swell, a boom and the full chord |
| 15.6 | the flare cracks |
| 16.5 | solar wind |
| 18.7–21.3 | one thud per boulder strike |
| 22.35 | the giant impact |
| 24.0 | rain |
| 25.0 | the flood |
| 27.0 | the blue-marble choir |
| 30.8 | the sunrise bell |
| 31–34.6 | typing |
| each lightning flash | thunder |
| 33.6 | launch ignition, then a roar passing the lens at 35.95 |
| 36.0 | a riser on the return |
| 38.2 | the reversed bang |
| 39.27 | the caret's key-click (the resolve) |

The hum at the end matches the start, so the loop is seamless.

## Cost
The full render ran on 2 workers at nice 10, sharing 4 cores with another agent's renders (load average 8–9). Round 2: the full render took **4682 s wall for 1200 frames** and averaged **7.7 s CPU per frame**, single-threaded numpy per worker. The night-side re-render (29.3–37.6 s, 249 frames) took 779 s at 6.0 s per frame, spliced in at keyframes by stream copy.

| stretch | CPU per frame |
|---|---|
| caret | about 2.5 s |
| bang and pillars | 11–20 s (the most expensive: big letters and dense haze) |
| galaxy | about 6 s |
| sun and planet chapters | 5–9 s |
| half-resolution previews | about 1.5 s |

Disk: the folder (631 MB in all) holds `out/origin_film.mp4` (about 200 MB), the look test, a 328 MB glyph-atlas cache and the stills. No frame sequences are kept.

## Reproduce
```bash
nice python audio/score.py                       # audio/score.wav, audio/sync.json
FILM_SCALE=0.5 nice python film.py --strip       # half-res contact sheet, every 0.5 s
nice python film.py --stills 14.9 27.4           # full-res stills -> work/stills/
nice python film.py --loopcheck                  # frame 0 vs the last frame
nice python film.py --render                     # out/origin_film.mp4 (2 workers, nice)
```

## What would scale further
- **The rasteriser and the bokeh are the hot spots.**
  - Letters cost gather plus `bincount`; splats are cheap.
  - A GPU port of the same passes would make 4K and a million glyphs routine.
- **Frames are pure functions of t.** The film renders in any order on any number of machines.
- **Chapters are independent modules** with a small contract (`active`, `dress`, `look`), so new sequences can be added without touching the rest.
- **Limits of the current approach:**
  - Additive light means solid bodies must be built as surfaces, not volumes, or their light piles up.
  - The medium is screen-space. A real low-resolution 3D light volume would give god rays from many sources with parallax.


## Round 3 (the user's notes): smoothness, camera, colour
- **`src/lens.py` is now one C2 trajectory.** It is a clamped cubic spline through every key of the film. The offset is splined as log-distance plus direction, so a ×10 pull-back is as smooth as a drift and never dips toward the subject first.
  - The world's scale is a smootherstep "level".
  - The centre of attention moves on its own smootherstep clock, which cannot turn the view.
  - `audit.py --camera` plots speed, acceleration, jerk, turn rate, roll and focus to `work/camera_audit.png`.
- **`audit.py --spikes VIDEO`** measures the frame-to-frame difference against its local median, the same test the coordinator used. Every spike was traced to its cause; see `work/REVIEW.md` round 6.
- **`src/heavens.py` (new): colour behind everything**, all of it glyphs:
  - forty distant galaxies
  - star colours (blue-white, gold, red giants)
  - the local bubble's glowing walls (the arm's gas gathered round the star system)
  - the zodiacal light (this file)
  - the moon, placed to be in shot
- **New renderer pass, unresolved starlight** (`Look.sky`): designated far glyphs' light spread wide into a tinted glow, occluded by solid bodies. It gives every stretch a coloured depth, per scene: violet, teal, umber, blue.
- **Memory:** a streaking blast is about 44M splat samples per frame. Streak samples are now generated in chunks, so peak memory per worker fell from 6 GB to 1.2 GB. A worker was OOM-killed at 6 GB and hung the pool; that is fixed.
- **Sun:** `limb_extinction` (it dims and reddens as it sinks into the planet's air) and `edge_fade` (its glare cannot pop in at the frame edge).
