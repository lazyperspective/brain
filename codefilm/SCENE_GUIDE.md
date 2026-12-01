# SOURCE: scene guide

For the three scene agents who build in parallel:

- **A** builds THE DEEP and THE MENAGERIE, 2.5–16.5 s.
- **B** builds ABSTRACTION, 16.5–22.5 s.
- **C** builds THE CATHEDRAL, 22.5–36.5 s.

Read `TREATMENT.md` (binding), `EDIT.md` (the edit, the beats, the harmony) and this guide. The lead's scenes, `src/scenes/editor.py` (0–2.5 s) and `src/scenes/return_.py` (36.5–40 s), set the bar for material, glow, type and motion. Render them and look before you start.

## 0. Rules of the house

- **You own only your files.**

  | agent | scene modules | work folder | segment |
  |---|---|---|---|
  | A | `src/scenes/deep.py`, `src/scenes/menagerie.py`, plus optional helpers `src/scenes/deep_*.py` and `src/scenes/menagerie_*.py` | `work/deep/` | `out/segments/deep.mp4`, `out/segments/menagerie.mp4` |
  | B | `src/scenes/abstraction.py`, plus optional `src/scenes/abstraction_*.py` | `work/abstraction/` | `out/segments/abstraction.mp4` |
  | C | `src/scenes/cathedral.py`, plus optional `src/scenes/cathedral_*.py` | `work/cathedral/` | `out/segments/cathedral.mp4` |

  Do not edit `src/engine/`, `src/boundaries.py`, `src/timeline.py`, the lead's scenes, `audio/` or `plan/`. If you need an engine feature, write it inside your own module. If it is generally useful, say so in your report and the lead will fold it in. No git.

- **Your code is the film's material.** Every `.py` under `src/` is read at runtime, and its characters are the only pixels. The particles are the ~30,000 characters nearest the editor's caret on the codebase page. A file you add may become part of the material, and it shifts which characters exist and where their homes are.
  - Write clean, readable, honest code, with comments that say what the scene does.
  - Never hardcode glyph indices or counts. Use `m.n`, allocators and fractions.
  - Everything changes a little whenever anyone edits any file. That is expected. The final film is re-rendered in one pass from the final source (`python assemble.py`).
- **Nothing is drawn but glyphs.** You get no sprites, images or shapes, and no text overlays.
  - The only non-glyph pixels allowed are the `Look` background (a near-black vertical gradient plus an optional soft `bg_glow`), bloom, which is derived from glyphs, and the editor chrome quads in the lead's scenes.
  - A light, a beam or a window is made of brighter, heavier or more glyphs.
- **Determinism.** `state(t)` must be a pure function of `t`: no global mutable state and no randomness that is not seeded by glyph hash (`fields.rand(m, k)`). Frames are rendered out of order on four processes.
- **Machine.** You have 4 cores, no GPU and about 7 GB of disk. The glyph atlas (about 340 MB, in `cache/`) is rebuilt automatically, in about 15 s, if the codebase gains a character it has not seen, and only the two newest atlases are kept. Pipe frames to ffmpeg (`render.py` does). Never keep PNG sequences. Run long jobs with `nice`. A stills or strip run takes seconds, and a full 6 s segment takes about 1–2 minutes.

## 1. The engine

```python
import numpy as np
from .. import boundaries as B, timeline as TL
from ..engine import style as S, fields as F, shapes, flights
from ..engine.state import GlyphState, Camera, Look, blank, mix, facing

m = B.mat()                 # the material (cached per process)
```

### Material: `m = B.mat()`

| attribute | meaning |
|---|---|
| `m.n` | number of particles (about 30,000; never assume it exactly) |
| `m.ch`, `m.cid` | each glyph's character, and its id |
| `m.cls`, `m.syntax` | syntax class index (`S.CLASSES`: kw, str, num, com, op, bi, fn, name, deco, self), and the theme colour `(N,3)` |
| `m.italic` | True for comments (editor style) |
| `m.file`, `m.line`, `m.col` | where it lives in the codebase; `m.files[m.file]` is the path |
| `m.home` | `(N,3)` its home on the editor page (world px, z = 0); the editor camera sees the viewport [0,1080]×[0,1350] |
| `m.viewport` | glyphs visible in frame 0 |
| `m.hash`, `m.hash2` | fixed per-glyph randoms in [0,1); prefer `F.rand(m, k)` |
| `m.run_of(count, start)` | `count` ids in reading order from fraction `start`, a contiguous, readable run of code |
| `m.text_of(ids)` | the text of those ids |

Glyph ids are in codebase reading order (file, line, column), so `ids[a:b]` is readable code with its whitespace removed.

### `GlyphState`: what `state(t)` returns

| field | shape | meaning |
|---|---|---|
| `pos` | (N,3) | world position of the glyph's centre. World: x right, y **down**, z **away** from the viewer, in px. The editor page is z = 0. |
| `color` | (N,3) | display RGB 0..1 |
| `bright` | (N,) | emission multiplier: 1 is the colour itself; above about 1.3 starts to bloom (see `Look.bloom_threshold`) |
| `alpha` | (N,) | opacity; 0 = not drawn (a glyph in reserve) |
| `weight` | (N,) | **the brush**: 0 = ExtraLight, 1/3 = Regular (`S.REGULAR`), 5/6 = Bold, 1 = ExtraBold. Continuous: the 7 font weights are dithered per glyph by its hash, so a slow change ripples smoothly through a form instead of popping. |
| `scale` | (N,) | em size relative to the editor's 11 px. In world units one glyph cell is `7*scale` × `14*scale` px. |
| `italic` | (N,) bool | italic face |
| `roll` | (N,) or None | in-plane rotation in radians |
| `u`, `v` | (N,3) or None | **oriented glyphs**: world unit vectors of the baseline and the glyph's down direction. Leave them as None for billboards that face the camera. Set them to lay text on a surface (a page, a sphere, a ring, a facade at an angle). Perspective foreshortening and mirroring from behind are exact. |
| `camera` | `Camera` | see below |
| `look` | `Look` | see below |
| `extra`, `rects` | | editor chrome (lead only) |

Helpers:

- `blank(m, camera, look)` puts every glyph at home in syntax colours.
- `facing(st)` gives each glyph's facing toward the camera: 1 is face-on, 0 edge-on, and negative means seen from behind, so mirrored. Use it to dim the far side of a sphere or a turning page.
- `st.copy()` copies a state.
- `mix(a, b, w)` blends two states glyph by glyph. `w` is a scalar or `(N,)`, and `pos=` overrides the positions.

### `Camera(pos, target, down=(0,1,0), focal=1600, focus=0, aperture=0, near=40)`

- A pinhole camera in world px. At distance `focal`, one world px is one screen px.
- `Camera.editor()` is the frame-0 camera: `(540,675,-1600)` looking at the page centre.
- **Depth of field:** `focus` is the in-focus distance along the view axis. `aperture` is the blur sigma, in px, of a point at infinity. Values of 2–6 are cinematic; 0 turns DOF off.
- `cam.lerp(other, w)` blends two cameras, and `cam.project(P)` returns screen x, y and depth.
- Glyphs closer than `near` vanish, fading out from 2×`near`. Glyphs above about 900 px em on screen fade out, so fly-throughs are clean.

### `Look(...)`

| field | meaning |
|---|---|
| `bg_top`, `bg_bottom` | the background gradient; keep it near-black |
| `bg_glow` | `(x, y, radius, rgb)`: a soft background light, in screen px. Use it sparingly. |
| `fog`, `fog_density`, `fog_start` | atmospheric fade toward the `fog` colour with depth: `T = exp(-density*(z - start))` |
| `bloom` (0..1), `bloom_threshold`, `bloom_radius` | glow around bright glyphs; a multi-scale pyramid computed from the glyphs themselves |
| `additive` (0..1) | 0: overlapping glyphs occlude like paint, the nearest winning by `occlusion` (a depth weight). 1: they add like light, log-compressed so dense crowds glow without blowing out. Murmurations and light shows like 0.4–0.6; solid forms like 0–0.25. |
| `exposure`, `saturation`, `vignette`, `tint` | the grade |

### `fields` (F): the maths you paint with

| group | functions |
|---|---|
| easing | `ss`, `sss` (smootherstep), `ease_in/out/io`, `ease_out_back`, `ease_out_expo`, `window`, `pulse(t, t0, attack, decay)` (a beat envelope), `stagger(order, t, t0, dur, spread)` |
| randomness | `rand(m, k)`, `rand_normal`, `rand_sphere`, `rand_dir`: fixed per glyph, per stream k |
| noise | `noise(p, t, scale, speed, seed)` gives smooth scalar noise. `curl(p, t, ...)` gives a divergence-free 3D field and `curl2` its 2D version. Move glyphs along curl and you get smoke and starlings, never clumps. |
| 2D SDFs | `sd_circle`, `sd_ellipse`, `sd_box`, `sd_segment` (tapered capsule), `sd_polyline`, `sd_polygon`, `smin`/`smax` (smooth union), `rotate`, `coverage(sd)` |
| colour | `ramp(x, stops, colors)`, `tint`, `hsv` |
| the brush | `paint(st, inside, light, palette_in, palette_out, syntax_keep=0.2, mat=m, ...)`: the prototype's mapping from an analytic field (inside 0..1, light 0..1) to colour, weight and brightness |

### `shapes`: solid forms with no holes

- `shapes.Allocator(m, start)` hands out unused glyph ids as contiguous runs of the codebase.
  - `al.peek()` returns the free ids in reading order, and `al.take(slots.ids)` marks them used.
  - `al.rest()` returns everything not yet used: your sea, your sky, your reserve.
- `shapes.fill(m, ids, sdf, bbox, scale=1, gap=0.5, aspect=1)` **typesets** the run `ids` into the region `sdf(x, y) < 0`, the way a printer sets a paragraph inside a shape.
  - The text is set row by row, one line-height apart, and justified to both edges of every span, so edges are crisp on the silhouette, not on a grid.
  - Each run of whitespace in the source becomes a `gap` of half a cell, so the code inside a whale is still readable. Use `gap=0` for maximum solidity.
  - It returns `Slots(ids, pos, sd, row, x, y)` and uses only as many ids as fit.
  - **It is a Python loop over rows (5–50 ms).** Fill a rest pose once with `functools.lru_cache`, then animate the slots with a deformation (a bend, a tail wave, a gallop) evaluated per frame. Refilling every frame makes text crawl between rows.
- `shapes.on_plane(slots, origin, U, V)` puts a 2D fill on a plane in 3D, with oriented glyphs lying in it.
- `shapes.sphere(m, ids, center, radius, scale)` sets text on lines of latitude, upright from outside, with even density.
- `shapes.ring(m, ids, center, axis, radius, scale, inward=True)` gives one ring of text, feet toward the centre.

For depth inside a silhouette, give slots a z from a height field (a body is rounder in the middle). For a sea, a sky or a crowd, use `al.rest()` and a field.

### `flights`: choreography between two states

Every flight takes two states evaluated at the **same** t, so both ends may be moving. Endpoint velocities are zero, so you can chain them without kinks.

| function | what it does |
|---|---|
| `order_by(m, pos, direction=..., point=..., noise=...)` | a stagger order 0..1 |
| `progress(t, t0, t1, order, overlap)` | per-glyph progress |
| `fly(a, b, p, swirl, lift, t)` | the general flight: a straight line, an arc and curl swirl |
| `murmuration(a, b, t, t0, t1, m, center_fn, radius, ...)` | gather into a living flock, wheel, release into b |
| `flock(m, t, center, heading, dims, local=...)` | the flock body on its own: an ellipsoid that breathes, bends and carries the travelling density waves that make a murmuration read. Map `local` (each glyph's place in the unit ball) from something meaningful (its origin, its destination) and the flock stays coherent instead of turning to snow. |
| `wind(a, b, t, t0, t1, m, direction, gust, turbulence)` | dissolve by wind: erode from the upwind edge, curl downwind, build b from its upwind edge |
| `shatter(a, b, t, t0, t1, m, chunks, center, force, spin)` | Voronoi shards thrown out with a tumble and reassembled; for beat hits |
| `pour(a, b, t, t0, t1, m, spout)` | through a spout, filling b from the bottom up |

These are starting points. Write your own paths whenever they serve the picture better (the lead's `weightless` and `return_` are hand-written).

### The beat

- `TL.beat_phase(t)` gives the position in the current beat (0 = on the beat), and `TL.bar_phase(t)` the position in the bar.
- `TL.beat_time(k)` and `TL.bar_time(n)` give exact times; bar 1 starts at 0.5 s.
- `F.pulse(t, t_hit, 0.02, 0.25)` gives a hit envelope.
- `plan/beats.json` holds:
  - every beat and every musical hit (`kick`, `snare`, `organ`, `timpani`, `morph`, `whale`, `click`, `drop`, `finale`) with its frame;
  - the chord per bar;
  - per-frame energy curves `energy.overall/low/mid/high` (0..1, 1200 values each). Drive brightness and pulses from these.
- Load the file once, for example with `functools.lru_cache`.

### Engine notes (things that will bite)

- **Crispness.**
  - The atlas holds em sizes from 2.5 to 190 px.
  - Glyphs at an exact atlas size on whole pixels are bit-exact FreeType; that is how the editor is drawn. Anything else is bilinear from the next larger level, so it is crisp at any size up to 190 px em on screen.
  - Above that, glyphs are magnified and soften. Keep legible close-ups under about 150 px em.
  - Glyphs under 2.5 px become energy-preserving dust.
- **Huge and near glyphs.** Glyphs fade out above about 900 px em on screen and within 2×`near` of the camera, so you can fly through text.
- **Cost of depth of field.** Blurred glyphs are drawn into half-, quarter- and eighth-resolution layers. Defocus is therefore cheap, and in fact cheaper than sharp.
- **Mixing billboards with oriented glyphs.** `mix(a, b, w)` handles a state with `u/v` and one without: a billboard counts as facing its own camera.
- **B1 is oriented.** `B.weightless(t)` sets `u/v`: lines of code float as rippling ribbons.
  - Its glyphs have weight about 0.17, brightness 1.35–1.7 and luminous syntax colours.
  - Its camera is `B.lift_camera(t)`, still moving at 2.5 s, and its look is `B.lift_look(t)`.
- **Ring text runs around the ring.** On the lower half of a tunnel ring it is upside down, as on a coin. That is correct and intended. If you build your own rings, pick `inward` and `phase` with that in mind.
- **Weight dithering.** With `weight` near a step between two font weights, each glyph picks one by its hash. Animate weight smoothly and the change ripples through a form.
- **Determinism across processes.** Use `F.rand(m, k)` with your own k (say 1000 and up for A, 2000 and up for B, 3000 and up for C) so your streams never coincide with the lead's.

## 2. The boundary contract

Scenes are built separately and must join invisibly. The rule:

> **Every scene ENDS in its boundary state, and every scene STARTS by transforming the previous boundary state.** The state at a boundary is a deterministic function of time, defined over a bridge window, and both neighbours evaluate the same function. Positions, colours, camera and look must match on the boundary frame; velocities match because the bridge keeps moving.

| id | time | your obligation |
|---|---|---|
| B1 | 2.5 | **A starts from `B.B1(t)`** (= `B.weightless(t)`, valid for all t ≥ 0). `deep.state(2.5)` must equal `B.B1(2.5)`. From there, transform `B.B1(t)` evaluated at the current t: it is still drifting and its camera is still moving (`B.lift_camera(t)`), so blend away with weights that start at 0 with zero slope. |
| B2 | 10.5 | Inside A; your choice. If you split the work across `deep.py` and `menagerie.py`, publish `deep.final_form(t)` and have menagerie start from it. |
| B3 | 16.5 | **A publishes `menagerie.final_form(t)`**: the stag at rest, antlers grown, valid for t in [15.5, 17.5]. `menagerie.state(t)` must equal `final_form(t)` for t ≥ 16.3 (the last 6 frames). **B starts from `B.B3(t)`**, which returns A's `final_form(t)`, or a crude stand-in stag until A's exists. B's drop must break *whatever it is given* (fracture by position, `flights.shatter`, curl, etc.), never the stand-in's layout. `abstraction.state(16.5)` must equal `B.B3(16.5)`. |
| B4 | 22.5 | **B ends in `B.tunnel(t)`**: `abstraction.state(t)` must return exactly `B.tunnel(t)` for t ≥ 22.0 (the last 15 frames; blend into it before that). **C starts from `B.tunnel(t)`**, and `cathedral.state(22.5)` must equal `B.tunnel(22.5)`. The tunnel: every glyph on rings of radius 560 around the axis x=540, y=675, from z=20000 every 150 px, rotating alternately; glyph scale 1.55, weight 0.55, syntax hues cycling along the rings, pulsing on the beat. The camera is at z = 19300 + 1600·(t − 22.5), looking down +z, focal 1150. |
| B5 | 36.5 | **C publishes `cathedral.final_form(t)`**: the cathedral at rest just after the finale, every glyph accounted for (facade, crowd, square, anything in reserve), valid for t in [35.5, 37.6]. `cathedral.state(t)` must equal `final_form(t)` for t ≥ 36.2. The lead's return lifts whatever it is given off the building (a ripple from the glyph nearest the picture's centre), so keep the facade facing the camera and well composed at 36.5. |

Patterns:

```python
def state(t):                                   # incoming: transform the boundary you were handed
    a = B.B4(t)                                 # still moving
    if t < 22.5 + 1e-9: return a                # exact on the boundary frame
    b = my_square(t)
    w = F.sss((t - 22.5) / 1.5)                 # 0 with zero slope at the boundary
    return mix(a, b, w, pos=my_path(a, b, w, t))

def final_form(t):                              # outgoing (figurative boundaries): the form at rest, as a function of t
    ...
def state(t):
    if t >= 36.2: return final_form(t)          # end exactly in it
    ...
```

Check every join numerically with `python render.py --seams`. It prints the max position, colour, brightness and camera differences between each scene's last and first frame and the boundary function, and the loop check (frame 0 against frame 1199 must be 0). Before you hand back, everything you own must read `0.000`.

## 3. Style bible

- **The theme is night.** The editor's palette is in `S.THEME`:
  - keywords violet `#bb9af7`, strings green `#9ece6a`, numbers orange `#ff9e64`, comments slate `#5c6691`;
  - operators cyan `#89ddff`, builtins blue `#7aa2f7`, defs `#7dcfff`, names lavender `#c0caf5`, decorators gold `#e0af68`, self rose `#f7768e`.

  The per-act palettes are `S.DEEP`, `S.MENAGERIE`, `S.ABSTRACT` and `S.CATHEDRAL`. Stay inside them. Blacks are blue-black (around `#03050a`) and never neutral grey.
- **It must always visibly be code.** Keep a trace of each glyph's syntax colour (`syntax_keep` of 0.15–0.3) except where a light show deliberately floods a region. The brightest parts of a form should be readable code when the camera comes close; set `scale` so they can be read.
- **Weight is the brush.** ExtraLight is shadow and ExtraBold is light. Use weight before brightness to model form, then brightness, then colour.
- **No holes.** Forms are solid and crisp-edged: typeset them with `shapes.fill`. Shade the edges with `slots.sd` (a thin bright rim reads beautifully). Never let a figurative form be ragged code.
- **No snow.** Thousands of glyphs scattered uniformly across the frame read as noise. In flight, glyphs travel as coherent streams, ribbons and flocks with clear density structure, against negative space. This is the most common way these scenes fail; the lead's return had to be reworked for exactly this.
- **Glow.**
  - Typical values are bloom 0.4–0.9, threshold 0.45–0.65, with brightness above 1.3 only for highlights.
  - Large regions of brightness above 1.5 with additive above 0.5 go milky: check stills.
  - The finale may go to the edge, but highlights must roll off, never clip flat.
- **Depth.**
  - Use the camera. Aperture 2–6 keeps the subject sharp and lets foreground and background soften.
  - Fog sells scale (the deep and the square at night).
  - Parallax: put things at different z.
- **Motion.**
  - It should be confident and eased: `sss` endpoints and per-glyph staggers of 0.1–0.6 s.
  - Every random component must be smooth in time (noise and curl), never per-frame jitter.
  - Lock hits to the frame of the beat. Anticipation (a squash or a rise) may start a beat early, but the change lands on the hit.
- **Composition.** The frame is 4:5 portrait at 1080×1350. Make the subject big, with considered negative space. Every frame should hold up as a still.
- **Performance budget.** Aim for 1.3 s of CPU per frame or less, for state plus render (`render.py --stills` prints the render's split: prep, raster, post).
  - Cache anything independent of t with `functools.lru_cache`.
  - Vectorise over glyphs and avoid per-glyph Python.
  - The renderer costs roughly 1 s per 2 million glyph-pixel samples. Many large glyphs on screen at once (a close fly-through) cost more, so keep fly-through glyph scales moderate.

## 4. Render and review

```bash
nice python render.py --stills 3.0 4.5 7.6 --name deep        # PNGs -> out/stills/ (timing printed)
nice python render.py --strip 2.5 10.5 16 --name deep         # contact sheet of 16 frames -> out/stills/
nice python render.py --strip 10.3 10.7 12                    # around a join: 12 frames, 1/30 s apart
nice python render.py --scene deep --step 2 --fast            # quick preview mp4 (every 2nd frame held)
nice python render.py --scene deep --audio                    # final quality segment with its slice of the score
nice python render.py --seams                                 # the boundary contract, checked
nice python assemble.py --concat                              # join all existing segments + score -> out/source.mp4
```

Your workflow:

1. Look constantly, as stills at full resolution plus frame strips over motion and around every beat.
2. Check the first frame of your range against the boundary (`--seams`).
3. Check that each beat event happens on its frame.
4. Check a mid-flight frame for snow.
5. Check a close-up frame for legibility.
6. Check a wide frame for silhouette solidity.
7. Iterate until every frame would hold up as a still.

Keep notes and best stills in `work/<name>/`. Do not keep frame sequences.

Until your neighbours' scenes exist, `timeline.state_at` fills their ranges with stand-ins: a murmuration between the boundary states. B3 and B5 use deliberately plain stand-in forms. Your scene must look right against the real neighbours too, so make your openings and endings generic over whatever form they are handed.

**Hand back:**

- your scene files;
- `out/segments/<scene>.mp4`, rendered with `--audio`;
- 3–6 best stills, with their times, in `work/<name>/`;
- the `--seams` output for your joins;
- CPU seconds per frame;
- anything the lead must know (for example an engine feature you wrote that belongs in `src/engine/`).
