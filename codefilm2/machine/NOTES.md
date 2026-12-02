# SOURCE II: MACHINE — look test

5.0 s, 1080×1920, 30 fps, 150 frames. The inside of a hand-wound watch movement, filmed like a luxury commercial. Every solid in it is made of characters of this folder's own Python source, read at runtime.

| deliverable | path |
|---|---|
| film (H.264 CRF 18, AAC 320k) | `out/machine_test.mp4` |
| 4 hero stills, full resolution | `work/stills/` |
| contact strip, every 0.25 s, cut from the film | `work/strip.png` |
| score (48 kHz, 24-bit) | `audio/score.wav` |
| render log, with per-frame timings | `work/render_log.txt` |

`SCENE_GUIDE.md` and `TREATMENT.md` are SOURCE's original documents. They are kept for reference and are not part of this test.

```
python render.py --stills 1.0 2.0 3.4 5.0   # full-res stills -> work/stills/
python render.py --strip                    # half-res strip, every 0.25 s
python render.py --film                     # 150 frames piped to ffmpeg -> out/machine_silent.mp4
python audio/score.py                       # -> audio/score.wav
```

## The material

SOURCE's scene files are gone. The material is the 11 `.py` files under `src/`: the new engine (`src/machine/`) and its scene, about 83,000 characters. `corpus.py` pours the files into one stream, with whitespace runs collapsed. That stream is engraved, embossed, extruded and spun onto every surface. Two streams are cut from it:

- the capitals and digits, which give every tooth;
- whole source lines, which give the engravings. The balance cock is engraved with `TICK = 0.25 # the escapement ticks four times a second`. The barrel bridge carries `def balance_angle(...)` and the line that computes it. The train bridge carries `def stepper(...)`.

When the code changes, the watch changes.

## New engine features (`src/machine/`)

1. **Glyph solids from signed distance fields** (`glyphs.py`).
   - Each character of the corpus is cut once from FreeType at 256 px/em into a signed distance field (stored at 128 px/em, in SemiBold and ExtraBold), along with its gradient.
   - The engine never draws a glyph as a picture. It asks how far a point is from the letter's outline.
   - That one field gives:
     - extruded side walls;
     - the silhouette, anti-aliased analytically against the pixel footprint, crisp at any magnification;
     - a polished bevel on every letter;
     - the depth of engravings.

2. **A per-pixel ray tracer for stacked glyph slabs** (`tracer.py`, numba, 2 threads).
   - A movement is a stack of flat parts. Each part is a 2D SDF in its own rotating frame, swept between two heights.
   - Rays hit the top face analytically, then sphere-trace down the walls.
   - The result is real 3D extruded letters, with real parallax between layers:
     - every wheel tooth is a capital letter standing on the rim;
     - the balance's timing screws are the letter `T`;
     - the hairspring is an Archimedean spiral of code whose coils breathe with the balance (the collet turns, the stud holds).
   - Ruby jewels are analytic spherical caps.

3. **Physically based metals and glass.**
   - Schlick Fresnel with roughness, on measured-style F0s: gold, rhodium, polished steel, blued steel.
   - Roughness and anisotropy come from the finish. Anisotropic highlights use five taps along the brush binormal.
   - Every edge has an anglage: a 45° polished bevel whose share of the pixel is integrated over the footprint, so it reads as a steady line of light rather than sparks.
   - Ruby is a dielectric (n = 1.77) with refraction, Beer–Lambert absorption, a darker core, a pivot hole, and an internal glow that is brighter at the rim. Its dome is faceted by rings of letters.

4. **Micro-finishes made of tiny text**, about 2.9 million glyph cells over 71 parts:
   - **Perlage:** overlapping hexagonal whirls of micro code, each a shallow dish with circular brushing. The plate alone holds about 2.4M glyph cells.
   - **Geneva stripes:** rows of micro code in bands that run continuously across every bridge.
   - **Sunray:** log-polar code on the ratchets, so the letters grow as they leave the centre and keep their shape.
   - **Spiral code faces** on the wheels, **rings of code** on the balance rim, the chatons and the movement ring.

   Letters a pixel cannot resolve fade into roughness and cavity, so the finish never shimmers.

5. **An HDR studio made of glyphs** (`studio.py`).
   - Softboxes, strips, a ring around the zenith and a low kicker. Each is a window whose face is rows of code, looked up analytically in the reflected direction and filtered by a cone as wide as the surface is rough. A mirror-polished part reflects legible code; a frosted one sees a soft glow.
   - Each light has a GGX-like tail. The room below the horizon glows like a lit plate.
   - The key light follows the camera's elevation, as a gaffer would re-rig per setup, so every flat polished surface shows the softbox's soft edge as a gradient.
   - On the final tick, a strip light of code sweeps behind the subject.

6. **Shadows, contact shadows and AO.** Per pixel, three soft visibility rays are marched through the parts above:
   - one along the reflection;
   - one along the normal (ambient occlusion);
   - one toward the key light (soft contact shadows).

   Per-part occluder lists keep this cheap. A gear seen under its bridge reflects the bridge's dark underside, the way real macro photographs do.

7. **Per-glyph motion blur.**
   - Fast parts (the balance and the hairspring) are intersected at up to 24 instants across a 90° shutter.
   - Coverage comes from every instant; colour from at most six of them.
   - The sample count follows on-screen speed and is reduced when the part is out of focus anyway.

8. **Adaptive supersampling.**
   - A first pass traces one ray per pixel.
   - Pixels that disagree with a neighbour by more than a hair (about 15–22% of them) get four rotated-grid samples.
   - A firefly clamp removes the few sub-pixel glints that are left.

9. **Lens and film stack** (`lens.py`), all on linear HDR, so it is derived from the glyphs' own light:
   - thin-lens depth of field: depth-binned layers, each convolved with a creamy anamorphic oval aperture (1.35:1) and composited back to front, so foreground glyphs veil the subject and hot speculars bloom into oval bokeh;
   - halation;
   - a bloom pyramid;
   - horizontal blue anamorphic streaks on the hottest speculars;
   - lateral chromatic aberration (Lanczos resampling, so no magenta fringing);
   - a teal and gold split tone;
   - the ACES RRT+ODT fit, with its asymptote scaled so nothing ever reaches code value 255;
   - luminance-weighted grain and dither.

   After the film was rendered, the final clamp was tightened to 254. The stills use it. In the film, a handful of grain-peak pixels per frame still touch 255; these are isolated grain specks, not clipped areas.

10. **Camera** (`shot.py`).
    - A spherical motion-control rig: target, azimuth, elevation and log-distance, through PCHIP keys, so the camera never stops or overshoots.
    - A separate focus-puller channel holds focus on the ruby, then racks to the going train.
    - The moves:
      - 0–2 s: an extreme macro glide over the balance rim and the breathing hairspring to the ruby;
      - 2–3.5 s: the focus pull; the balance melts into foreground bokeh and the escape wheel, lever and fourth and third wheels sharpen behind it;
      - 3.5–5 s: a pull-back from 12 mm to 90 mm, orbiting about 50°, with the hot sweep on the final tick at 4.5 s and the hero frame.

11. **Score** (`audio/score.py`, numpy and scipy only).
    - The escapement at 4 Hz, locked to the picture (the balance passes zero and every wheel steps on the same ticks). Each tick has the three real sounds: unlock, impulse and drop. Each is a transient exciting a bank of inharmonic steel modes plus a lower case resonance, with tick and tock alternating in pitch and pan.
    - A low string drone on D.
    - A rising band-passed whoosh with shimmering glissandi on the pull-back.
    - A final resonant tick struck as a bell, with a sub thump and a hall tail.
    - In the final mp4 (AAC): −14.1 LUFS integrated, true peak −1.2 dBTP, LRA 4.7 LU (BS.1770 meter plus a 4× oversampled limiter, verified with ffmpeg `ebur128`).

## Render cost

Times are CPU seconds per frame on 2 threads at 1080×1920. The trace includes motion-blur samples, the refine pass is adaptive supersampling, and post covers DOF, glow, grade and grain.

| section | trace + refine | post | per frame |
|---|---|---|---|
| macro on the moving balance (0–2 s, frames 0–59) | about 25 s + 15 s | 2 s | **44 s average** |
| focus pull (2–3.5 s, frames 60–104) | about 13 s + 12 s | 2 s | 30 s average |
| pull-back and hero (3.5–5 s, frames 105–149) | about 7 s + 7 s | 1.8 s | 18 s average |

All 150 frames: **32 s per frame on average, 80 min wall time** on 2 cores of a shared box (`work/render_log.txt`). The refine pass covers 15–25% of pixels and costs about as much as the first pass, so it is the first thing to trim for previews (`--norefine`, `--scale 0.5`: about 2–8 s per frame).

Compiling the tracer the first time takes about 20 s (numba caches it). The SDF atlas is built in 3 s and cached in `work/cache/`.

## What scales to a full film

- **Cost is per pixel, not per glyph.** Layouts (spirals, perlage, stripes, sunrays, rings) are analytic, so a surface of 2 million letters costs the same as one of 2,000. The movement could hold a hundred million glyphs at no extra cost. The cost drivers are:
  - pixels × parts overlapping each pixel;
  - motion-blur instants on fast parts;
  - the refined fraction.

  A 60 s film at this quality is about 1,800 frames × about 20 s, or roughly 10 CPU-hours: overnight on one 4-core box, or minutes on a render farm, since frames are independent pure functions of t.
- **Ready to reuse as-is:**
  - the SDF glyph atlas;
  - the slab tracer;
  - the studio of code lights;
  - the lens stack;
  - the rig and focus-puller;
  - the audio toolkit.

  New mechanisms (a tourbillon cage, a chronograph's column wheel, an automatic rotor) are new 2D shape functions plus a spin function.
- **Next steps for a full production:**
  - real curved geometry (domed crystals, arbors, a cylindrical tourbillon cage) as a second primitive type beside the slabs;
  - one bounce of inter-reflection between parts (gold reflected in steel);
  - a GPU port of `trace_pixel`, which is a pure function of pixel and time and maps directly onto a shader, for real-time look development;
  - more parts: the calibre has 71 (6 wheels and barrels, 3 differential wheels, 5 bridges, 9 jewels in gold chatons, 30 blued screws, and so on) and 732 letter-teeth; a "hundreds of parts" hero wants a full keyless works and an automatic rotor;
  - the per-glyph motion blur is exact but brute force; a velocity-buffer reconstruction for the fast parts would cut the macro frames to about 15 s.
