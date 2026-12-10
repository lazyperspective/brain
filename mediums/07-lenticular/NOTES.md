# 07 · Lenticular souvenir postcard: "Greetings from KALUAVE"

## Technique
- `paint.py` paints the interlaced print as **15 views** (3 flip zones × 5 parallax views): calm → erupting → flowers.
  Each scene state is built from 10 depth layers (sky, plume, volcano, sea, shore, two palm groups, foliage, title, pop-out petals/embers). Each layer has its own disparity, so within a zone the views give real lenticular pop-out depth (the title and the drifting blossoms sit in front of the card, the sky behind it).
  The views then get a 70s offset-print pass: pushed saturation, an S-curve, the magenta and cyan plates shifted by 1–2 px, and ink grain. They are stored as linear uint16.
- `render.py` (numba, single thread) ray-traces every sub-pixel sample (3×2 jittered):
  - Each ray hits a **curled, slightly twisted 10×15 cm card** with 5.5 mm rounded corners and 0.55 mm thickness, lying on a teak table, or the table itself.
  - On the card it finds the **lenticule** (150 lenses, about 38 LPI) and the viewing angle across the lenses in the lens's own frame (refraction n=1.49). That angle chooses which interlaced strip of the print is magnified, so perspective and curl make the flip **sweep across the card as a diagonal band**, the way a real card does.
  - Physical faults are modelled: crosstalk between adjacent views; spherical aberration across each lens (a lens can show two views split down its width); a 6 % ghost of the neighbouring flip zone; R/B misregistration in view space, which gives colour fringes at flips; lens/print skew; and interlace-pitch banding.
  - Each ridge has a **cylindrical normal**, so a Fresnel reflection of a mullioned window gives thin specular lines on every ridge. Valleys are darker, and the plastic is slightly milky and yellowed.
  - The card also has dust, hairline scratches, a thumb smudge, worn edges, a bright plastic edge wall and a soft contact shadow. A few grains of beach sand lie on the table.
- Post: thin-lens depth of field from the depth buffer, halation/bloom, a filmic shoulder, a warm grade, vignette and per-frame grain.
- Motion: the camera arcs side to side about the card's long axis, -13° to +13°: `-cos` for a smooth back-and-forth, then remapped so it lingers a little on the middle (erupting) view. It goes calm → erupt → flowers → erupt → calm. Every motion term is periodic, so frame 150 = frame 0 and the clip loops seamlessly.

## Critique rounds (full-size stills in `work/`)
1. **r1_f000 / r1b_f000.** The camera rolled as it swung, so the card spun in frame. Fixed: the camera now arcs about the card's long axis.
   The whole image looked milky and pastel, because the sRGB views were treated as linear and then gamma-encoded twice. Fixed: the views are linearised.
   The table grain was huge and soft, like sand dunes. Fixed with finer, straight teak grain and pores.
   The volcano was a wide flat-lit lump with wavy code stripes, and the clouds were missing. Fixed: a steep concave stratovolcano with cone-azimuth shading, radial erosion gullies, embossed jungle canopy and haze, plus proper cumulus clusters.
2. **r2_f040, round2_still, r2b_f040.** Ridge highlights did not read. The window was too dim and too wide for the steep lenticule curvature. It is now a smaller, roughly 30× brighter window with mullions, so every ridge carries thin glinting lines in a band. The table sheen was a washy blob and is now subtle.
   Added: card edge wear, yellowed plastic, interlace banding, and a smaller, darker set of sand grains. The first version looked like snow.
3. **r3 sheet, r3_f075, round3_still (r3b_f075).** The erupting flanks were muddy olive, so I made them darker with the lava glowing.
   The flower rivers were too thin to read as a "waterfall of flowers", so they are now wider and denser.
   The middle view dwelled too long, which starved the flower climax, so the swing remap was eased from k=0.8 to 0.6.
   The wood grain was too regular, like corduroy. It now has irregular ring spacing and varying contrast.

## Render
- Painting the views: about 1.5 min. Video: 1345 s (22.4 min) for 150 frames, about 9 s per frame (6 spp at 1080×1920, single thread, shared machine). That is slightly over the 20-minute target; the cost is the 6 spp needed to keep the 1-px ridge highlights from shimmering. The caches (views.npy, table.npy, grime.npy) were deleted to stay under the folder limit: re-run `paint.py` before `render.py`.
- Peak memory: about 0.5 GB. Loop seam checked (frames 148, 149 → 0) and the flip sweep checked (frames 60–62).

## Honest weaknesses
- The art is a clean digital-airbrush illustration. A real 70s card is usually a photo of a painting or diorama, with softer, dirtier gradients. The palms and foliage still have a slightly vector look.
- Horizontal detail is quantised to the lens pitch, which is correct for the medium. High-frequency elements such as palm fronds and flower clusters break into stair-stepped, stripy mosaics at some angles, which reads as slightly digital up close.
- Pop-out depth is real but modest. Most of the visual change comes from the flips, so the 3D reads best on the foreground title and the blossoms.
- The camera is perfectly smooth and the light never changes. A real handheld-free move would have tiny exposure and focus breathing.
- The table is the only context: there are no props and no room reflection other than the window.
