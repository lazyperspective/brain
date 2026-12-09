# 04 · The Monolith (ligne-claire bande dessinée panel)

## Technique
- `scene.js` builds one SVG per time `t`. `run.js` rasterises it in headless Chromium (Playwright) and pipes the PNGs straight to ffmpeg. Everything is vector: uniform black ink lines, flat fills, and one gradient (the sky).
- **Monolith:** a small 3-D model drawn with flat tones. It is a stack of extruded, jittered superellipse plans. Full-width stone slabs alternate with recessed gallery slabs, so the overhang undersides read as dark bands and the galleries as shadowed colonnades. Below it hangs a faceted rocky cone. The model is projected with a level, rising-front camera, back-face culled and painter-sorted. Each face takes a lit, mid or shadow tone from the sun direction. Detail is mapped into face space: rows of tiny carved windows, arched doors with ledges, a carved stair, hanging pink-orange banners, strata lines and pillars. Rock facets get ink only where the tone changes, plus at the silhouette. On the crown sit a tower with a conical roof, a ribbed dome on a drum, pavilions and pennants.
- **Waterfalls:** white sheets with a blue shadow strip. Dashed blue flow lines scroll exactly two pattern lengths per loop. The water curls over the terrace lip, the wind leans the sheet, and it widens until it is swallowed by mist. The mist is drawn as blue-lined puffs (not black, so it reads as spray rather than cloud): a breathing core plus a stream of puffs that drift left, swell and shrink, spaced so the stream repeats every 2 s.
- **Clouds:** outer-contour-only cumulus with flat inked bases and a pale blue underside band.
- **Ground:** a hexagonal salt crust in true ground-plane perspective, with lighter, thinner lines with distance, three-toed tracks, and a flat blue shadow.
- **Bird and rider:** hand-built Bézier and ribbon shapes in a body frame that bobs and tilts while the feet stay planted, so the legs flex. Plumes and crest stir with phase-shifted sines. The scarf is a ribbon carrying travelling waves (periods 2 s and 1 s). The coat tails and tassels sway.
- **Other motion:** the monolith bobs 4 px with a 2 s period, and the clouds sway a few px. Every motion is exactly 2-s periodic: in lossless frames, t = 2.0 renders pixel-identical to t = 0.

## Critique rounds (still)
1. **s1:** the palace was a box sitting on a cone, not a monolith. The clouds were strings of identical beads, the mist under the rock was a bead row, and the bird was stiff with stilt legs. The rider floated above the saddle.
2. **s2:** rebuilt it as a carved rock (slab-and-gallery construction, face-mapped windows, faceted rock underside) and made the clouds cumulus with flat bases. Remaining problems: the crown was hidden by the parapet, the falls were rigid glass tubes, and the bird and rider were still weak.
3. **s3:** redrew the bird's anatomy (egg body, feathered thighs, backward heel joints, three-toed feet, S-neck, ruff, crest, plume tail) and the rider (seated astride, leg in a stirrup, coat skirt, hood, face turned up, reins).
4. **s4:** gave the clouds a visible underside band, thinned the far crust lines so the horizon wasn't a grey band, and raised and enlarged the dome and tower. An attempt to fray the falls into strands looked like jellyfish tentacles.
5. **s5:** spaced the arcades wider (they had looked like barcodes), replaced the scratch-like stair with a sunken carved stair, added banners and calmer strata, and removed the strands in favour of a widening sheet that disappears into mist.
6. **s6:** blue-lined the mist to separate spray from cloud, made the water curl over the lips, and gave the bird longer legs ("tall, long-legged").
7. **s7/s8:** closed hairline seams between rock facets, thickened the legs, made the tracks legible three-toed prints, and moved two clouds back toward the monolith so they stop crowding the mist.

## Render time
- About 0.2 s per frame in Chromium. Full 60-frame clip with encode: about 13 s.

## Known weaknesses
- The line is mechanically perfect. Real ligne claire has a slightly alive pen line and printed-colour character. This reads as a clean modern digital BD rather than a 1950s printed album.
- The rock underside is a low-poly faceted cone. Hergé and Jacobs rocks have more drawn cracks and character, so this is the most "3-D model" part of the panel.
- The windows are procedurally scattered. They are convincing at full view but repetitive at 1:1. The composition is fairly central and symmetrical.
- The falls are still fairly straight columns. The mist puffs lean toward a cartoon register.
- The bird is serviceable rather than elegant, and the folded wing's scalloped edge reads a little like torn paper.
- **Loop seam:** in the encoded MP4 the 59→0 step is 1.27 against a mean of 0.76 (the I-frame re-codes the flat colours and lines). The lossless frames are seamless.
