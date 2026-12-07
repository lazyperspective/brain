# 01 · Chandelier Meadow — notes

## Technique
Everything is drawn by code: Python, numpy, numba, scipy, Pillow.

- **`raster.py`**: a numba rasterizer that draws a flat list of primitives with signed distance fields and ~1px analytic anti-aliasing. It renders at 2× supersampling, then box-downsamples. The primitives:
  - pear drops (uneven capsule SDF)
  - octagon beads
  - pointed prism spears
  - faceted balls
  - stadium chain links
  - brass tubes
  - glass leaves
  - flames and emissive glows
- **Crystal shading.** Each pixel is assigned a *facet* (polar sectors and bands on drops, table and bevels on beads, kite and ridge faces on spears, lat/long cells on balls, crossing cuts on leaves). Each facet gets one flat normal with a small random jitter, and is shaded with:
  - three coherent key lights (cool moon, warm candles that follow the light wave, a rim kicker), each with per-channel dispersion so highlights split into rainbow fringes
  - a "random-lights environment" lookup on the quantized reflection vector. As a drop swings or twists, its facets cross cells and flash on and off, which is how the drops "catch light".
  - refractive spectral fire, pulled toward the glass tint for coloured crystal
  - a near-black tinted body, plus thin facet-edge and silhouette rim lines
- **Brass** is shaded as metal reflecting a dark sky with a warm horizon band, and its sharp lobes brighten with the candle wave.
- **`scene.py`**: procedural plant species, all analytic functions of the loop phase t:
  - **Chandeliers** are true 3D models (crown of spears, column with crystal balls, two tiers of S-curved arms with candles and bobeches, bead swags, four hoops of hanging strands, a finial). They are projected with a slight top-down tilt, a slow spin and a pendulum sway about the stem tip. Hanging strands are separate pendulums with lag and their own wobble.
  - **Stems** are brass chains of alternating face-on and edge-on links along shepherd's-crook Béziers, with glass leaves near the ground.
  - **Crystal lupines** are whorls of bell drops.
  - **Crystal alliums** are domes of chain rays tipped with beads.
  - **Glass grass.**
- **`render.py`**: layout and post-processing.
  - **Layout.** About 330 plants and grass clumps in four depth planes, composited back to front:
    - far: blur 1.3, dimmed
    - mid: blur 0.6
    - subject: sharp
    - near: blur 7. The near plane's bright points are re-emitted as lens-bokeh discs.
  - **Far plane.** 2,600 horizon glints (distant chandeliers) that also ignite with the wave.
  - **Glitter.** About 12,500 sparkles a drawing, importance-sampled from gloss × brightness × light wave, plus stars, risers and micro-dust. Each is splatted with a core, a halo with a blue fringe, and 4-, 6- or 8-point star-filter flares whose arm lengths differ per channel, giving chromatic tips.
  - **Grading.** Multi-radius bloom, a soft-knee tonemap with white-hot bleed, and a slight saturation lift.
- **Motion (periodic over 4 s).**
  - **Breeze.** A travelling breeze sways stems and chandeliers.
  - **Drops.** Drops swing with lag and twist.
  - **Spin.** Chandeliers turn slightly.
  - **Light wave.** A candle-light wave crosses left to right once per loop. It has a sharp ignition, a small flash, then an exponential decay, adjusted so it is continuous at the wrap. It drives flame size, crystal lighting, glitter density and brightness (on a diagonal, softened front), horizon glints and bokeh.
- **Surreal turn.** 38 tracks of rising drops leave the strand ends of the big chandelier (and of four medium ones) and drift upward, tumbling, shrinking and gaining glow and flare until they settle as fixed stars. Each track holds 3 drops spaced a third of a cycle apart, with a 12 s lifetime: the set is periodic over 4 s while each drop rises slowly. A track's star flares when a drop arrives.
- **Boil (every drawing).**
  - glitter, star twinkle and micro-dust are re-seeded
  - each primitive gets a small random hue rotation
  - 20% of facet brightness is re-randomized
  - flames flicker
  - a smooth random warp of about 0.75 px jitters the edges

## Critique rounds
1. **r1**
   - Weak:
     - drops read as grey "disco balls" (mid-grey facets, uniform grid lines)
     - thick brass hoops made the chandelier look like a gyroscope
     - candles were white clip-art sticks
     - the centre blew out from glows and sparkles
     - leaves were flat striped bands, and one floated in the sky
     - the meadow was a dull carpet of grass
     - sky flares were too many and too uniform
     - grey, muddy bokeh
     - rising drops invisible
   - Changed:
     - rewrote the crystal shading to be bimodal: a near-black body, sharp lobes and random environment flashes
     - added per-facet normal jitter and rim lines; weakened the edge lines
     - leaf facets became two crossing cut families shaded as glass
     - denser chandelier: 128 strands, hoop swags, bigger beads; hoops at a fifth of the old width; thinner arms; small candles
     - calmer glows; leaves only low on stems
2. **r2**
   - Weak:
     - the chandelier now read as real crystal, but the brass was too dark (it looked like floating crystals)
     - big lat/long balls were still disco balls that attracted glitter and bloom
     - rising drops were white blobs
     - the meadow was mostly grass
   - Changed:
     - larger-facet, damped balls and a smaller urn
     - glitter density and brightness capped on bright surfaces; higher bloom threshold
     - brighter gold brass
     - risers given less emission and coloured glows
     - 185 flower plants instead of 120, 150 grass clumps instead of 260, and dimmer grass
     - an ignition flash on the wave and the far horizon glint band
3. **r3**
   - Weak: a bright vertical stripe of glitter ran down the chandelier axis into the meadow. The wave's narrow flash band in the glitter density coincided with the glossy brass column.
   - Changed:
     - the glitter uses a diagonal, gaussian-softened wave front
     - lower gloss on brass
4. **r4**
   - Weak:
     - the bottom third was murky (dark grass, muddy blurred leaves)
     - the near plane was weak
     - many thin gold chain stems read as hanging threads
   - Changed:
     - added an out-of-focus rose chandelier in the near plane whose bright points become real bokeh discs
     - dimmer small chains, more glitter, saturation lift
5. **r5 and r6**
   - Weak:
     - glitter landed on the blurred near plane
     - the motion preview showed the whole scene, focal chandelier included, going dark for about a quarter of the loop
   - Changed:
     - glitter affinity weighted by each plane's focus
     - crystals keep a lit baseline of 0.3 while flames still ignite from about 0.2, so the wave reads as ignition, not a global pulse
     - slower decay
6. **r7**
   - Weak:
     - the ignition front blew out a patch beside the giant
     - the upper-left sky was not restful
   - Changed: capped the wave's influence on glitter and thinned the star field in the upper-left corner.

After animating I checked contact sheets across the loop, consecutive-drawing crops, and the encoded clip. Holds are 2 frames each, and the change from frame 119 to frame 0 matches an ordinary drawing-to-drawing change.

## Render
- 60 drawings at 2× supersampling took 495 s wall-clock with 2 niced workers, about 13–18 s per drawing on the shared machine.
- Peak RSS is about 520 MB per worker. Encoding takes about 30 s.
- Re-render the frames with `./anim.sh work/frames 2`, then encode with `ffmpeg -framerate 15 -i work/frames/d%03d.png -vf fps=30,format=yuv420p -c:v libx264 -crf 18 -movflags +faststart -an out/clip.mp4`.
- The still is `python3 render.py still 0.55 out.png 2`; it is drawing 33.

## Honest weaknesses
- The focal chandelier is near-centred and symmetric. The composition relies on the crook stem and the two flanking medium chandeliers for asymmetry, so it is a little static as a design.
- Crystal lupines read as bunches of beads or grapes more than as flowers. Alliums are small and get lost.
- The midground has many thin gold chain stems that still read a bit like rain or threads.
- The bottom fifth (grass plus near-plane blur) is the least rich area.
- At full brightness the ignition front still clumps glitter into a bright patch where it crosses the chandelier's dense lower tiers.
- The rising drops read well in motion, but in a single still they could pass for floating glitter. The "becoming stars" moment is a flare-up, not a clear transformation.
- Candles are simple wax capsules, and the column brass shows as a plain gold bar in places.
- Drop facets are a stylised star cut, not a real pear-drop cut.
