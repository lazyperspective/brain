# 08 · banknote: SOMNIVERA, 40 oreli

An invented note from Somnivera, a country that does not exist. The portrait is an old woman whose coiffure is a spiralling guilloché storm with her face at its eye. Her brooch is a clockwork rosette meshing with a second gear. Her shawl is an engraved sea that runs into the note's bottom frame. A small engraved three-master sails along that frame, climbs the shawl, crosses her cheek and disappears into her pupil. Its ghost is already in the paper as the watermark.

## Technique
- **Pure Python** (numpy, scipy, numba, Pillow; fonts are system DejaVu/Liberation). The page is built at 2× supersampling (2160×3840) and averaged down to 1080×1920.
- **Every engraved line is a level set.** For a field f, ink coverage is `clip(w/2 − |f − round f| / |∇f|)`. This gives analytically anti-aliased lines with controllable swelling width. Each layer uses a different field:
  - **Portrait:** a ray-marched SDF head (`portrait.py`: ellipsoid and capsule blends plus displacement wrinkles, an eyelid shell, AO and soft shadows). It is sliced by tilted planes through head-local 3D coordinates, mixed with screen height so the fields never form bullseye rings. Line width follows tone. Crosshatch appears in the darks, stipple dots sit between lines in the mid-tones, and lines break into flicks in the highlights.
  - **Hair and storm:** the imaginary part of a complex potential Σ mₖ(1+i bₖ)·log(z−zₖ) with integer windings. That makes conformal log-spiral line families, and integer windings keep the branch cuts seamless. Two interlaced families with a sinusoidal guilloché modulation run through a numba kernel. Where lines converge, an "engraver's line-drop" removes every other line in power-of-two steps, so lines never merge into grey mush.
  - **Gears, iris, borders, shawl:** polar or sinusoidal guilloché rosettes, gear tooth profiles and spokes, a rope braid, and travelling crested wave lines.
- **Print and material:** off-white cotton paper with a formation cloud, fibres, red and blue security fibres and light soiling. A rainbow offset underprint sits under three intaglio inks (black-indigo, teal, burgundy) plus a red letterpress serial. Other features: a multitone ship watermark with a bright electrotype "40", a windowed metallic security thread with negative microtext, invented microtext borders, and a fold crease that cracks the ink.
- **Relief and light:** the heightfield combines paper, blind embossing (blurred ink mass), raised ink ridges, the debossed serial, the watermark and the fold. A low raking lamp from the top left gives diffuse light, a satin ink sheen, a metallic thread highlight and horizon-traced micro-shadows behind ink ridges. The single fused numba shading kernel does compositing, lighting and 2× downsampling.
- **Camera:** lamp falloff, vignette, a tilted-plane macro depth of field focused on the eye, slight halation, mild lateral chromatic aberration and sensor grain.

## Motion (seamless 150-frame loop)
- **Gears:** an escapement tick, one tooth per second with an overshoot settle. A/B and C/D tick half a second apart and mesh with correct ratios. A loop turns each gear by exactly one symmetry period.
- **Storm hair:** the spiral line families advance by whole integers per loop, so the arms keep turning around her face. The guilloché ripples travel outward along the strands.
- **Shawl sea:** the crests travel one wavelength per loop. The iris rosettes counter-rotate and the thread foil shimmers.
- **Ship:** it enters from the right on the bottom frame and is arc-length parametrised along a Bézier into the pupil. It slows down and shrinks as it approaches, and the halo around it knocks out the other inks. The pupil dilates once as it swallows the ship, then everything holds calmly until the loop. The ship is off-frame at frame 0 and gone at frame 150, so the seam is clean.

## Critique rounds (stills in `work/round*.png`)
1. **round1 (first full-res render):**
   - Problems: the face was cut into noisy dashes everywhere and read like fur or woodcut, not engraving. The head looked bald with a flat-topped forehead. The neck was a dark pillar. Vortex cores glowed like white balls. The watermark was invisible. The braid bands were solid blocks. The chromatic aberration was too strong. The overall image was grey and dull. Peak memory was 2.2 GB.
2. **round2:**
   - Hair-on-head density raised.
   - The sea-shawl was redesigned with crested travelling waves.
   - The ship was made larger, with a tighter knock-out halo.
   - DOF, CA and paper relief were reduced.
   - The shading pipeline was refactored into strips.
3. **round3:**
   - The face now uses continuous swelling lines. The dash gate only applies in true highlights.
   - The hairline was arched and the eyelids lowered, which removed the staring look.
   - The neck was lightened.
   - Memory was fixed: strip-wise builders, mmap'd numpy buffers, and the static print folded into compact arrays (peak about 1.1 GB).
4. **round4:**
   - Serial moved to a vertical clear margin, ink deepened and exposure raised.
   - The watermark was remade as the ghost of the same ship plus a bright electrotype "40", and the storm is kept out of its oval.
   - A high lace collar now hides the neck.
   - A faint smile lifts the mouth corners.
   - Fused numba kernels replaced the numpy passes, taking the frame time from about 10 s to about 4 s.
5. **round5:** the remaining "smoky" grey zones in the storm came from tone-filled dense lines. They were replaced by the line-drop technique, so every area now shows real lines.
6. **round6:** the hair read as bristles standing on end. The source vortex now has a spiral component, so the hair sweeps around her face like a combed coiffure that turns into the storm. A lighter halo defines the silhouette.
7. **round7 and animation checks:**
   - Contact sheets showed the ship never actually reached the pupil, because the pupil target was misplaced and it shrank too early. Now the pupil is located from the rendered eye maps, the motion is arc-length parametrised with a slow approach, and the shrink is distance-based.
   - Light soiling and dust were added.

## Render
- Final render: **6.2 min** total under `nice -n 10`, single process. That breaks down into about 20 s to build the static print and about 2.3 s per frame. Frames are piped straight into ffmpeg (libx264, CRF 18, `-tune grain`, yuv420p, +faststart), so no PNG sequence is written. Peak RSS is about 1.1 GB.
- Run order: `python3 portrait.py` (head maps, about 10 s), then `SS=2 python3 render.py`. To render a single still: `SS=2 python3 still.py <tau> <out.png>`.
- `out/still.png` is frame 120, with the ship at her eye.
- Loop check: the luminance difference across the 149→0 seam (5.2) matches every other gear-tick transition (5.1 to 5.3). Raw rendered frames match too. An earlier encode without `-tune grain` showed a small grain pop at the I-frame, so the clip was re-encoded.

## Honest weaknesses
- The face is a procedural SDF and still reads a little like a mannequin. It has no real likeness, and the expression is stiff. The engraving line logic is simpler than a master engraver's: there is no flick-and-lozenge system that follows each form individually.
- The cranium hair is the same conformal field as the storm, so the hair has no real strands, parting or bun.
- Depth of field is a screen-space blend of three blur levels on a tilted plane, not a true lens.
- The ink relief is a heightfield shaded per pixel. It has no real specular microgeometry, and the paper fibres are shaded rather than being actual fibres.
- The ship sprite has fixed perspective: it stays in side view while "sailing away", and only scales and tilts.
- The camera is locked off. There is no handheld or slider move, so it reads as a tripod macro.
- The thread and some border detail at the far right and bottom fall into the DOF blur. The storm lines brush the "40" numerals.
