# 01-pinscreen: The Sleeper

An Alexeieff-Parker pinscreen, filmed. A woman lies asleep face-up in profile under the moon. Starting at her closed eye, her face melts into a moonlit mountain range: the profile becomes the ridge, the nose the highest peak, and the eye socket a dark cirque. Her hair becomes a valley with a river winding toward us, and the brightest strands of hair become its tributary streams. A tiny four-pane window lights up where her eye was. Then the range runs back into her face, with the eye forming last. The clip loops seamlessly: frames 0 and 150 are the same face.

## Technique (Python, numpy/numba/scipy)
- `scene.py` draws two greyscale "target" pictures at 1080x1920:
  - **Face:** a bas-relief depth map built from a Catmull-Rom profile curve and a set of anatomical bumps and hollows, shaded with wrap lighting. The hair is ~4000 strands traced through a flow field (they move away from the hairline, fall with gravity and wave in locks) and given Kajiya-Kay sheen.
  - **Mountains:** the ridge is the same profile curve made jagged, and the facets are lit by the slope of the ridge at several scales plus domain-warped ridged noise. Below that sit valley mist, eight layers of wooded spurs with fir-serrated crests, and a river along the hair's centreline.
- `pins.py` is the actual medium. There are 266k steel pins on a staggered 3 px grid, rendered at 3x supersampling. Each pin sticks out by an amount derived from the target tone through a measured tone curve. A single low lamp at the upper left (12° elevation) casts each pin's shadow as a soft-edged streak whose penumbra widens with distance; overlapping shadows multiply. Ambient occlusion deepens the blacks. The pin tips are dark steel discs with a glint on the lamp side. A tip is lit only if no upwind pin hides it, and glint strength varies from pin to pin with a heavy-tailed distribution. The pins also have slight positional scatter and length error.
- `render.py` handles calibration and the camera: lamp falloff across the board, halation, lens softness, a film curve with a deep toe, a warm print tone, a vignette and per-frame grain.
- `animate.py` runs the change as a front of moving pins:
  - The front spreads outward from her eye and, on the way back, closes in on it.
  - Within the front the old picture is smeared downward and displaced like running wax while the new one settles out of its own drip.
  - The pins in the front are briefly pushed out (dark) and slightly "boil".
  - The sky and moon never move. The lamp is fixed; only pin lengths change.

## Critique rounds (stills in `work/`)
1. **round1_still:** the medium already read as a photographed pinscreen, but the blacks were grey sandpaper. Glints on every pin tip swamped the dark sky (the stars were lost) and the lit steel tips raised the black floor to about 0.3. The hair was horizontal zigzags, and an unshadowed strip ran down the left edge (no pins upwind of it).
   - Fixes: made the glints rare and heavy-tailed, darkened the tip steel, widened the penumbra (larger lamp), added positional scatter to the pins, added a print toe to the film curve, and reduced the grain.
2. **round2_still:** the blacks were velvety and the face modelling read like charcoal mezzotint. Remaining problems: the hair waves were regular strata, the ear read as a ring or hole, the shading showed vertical bands (from the piecewise edge radius), and the mountain state was too dark and muddy.
   - Fixes: padded the pin grid, smoothed the relief, varied the hair-wave phase by lock, brightened the mountain tones and spread their values.
3. **round3_face / round3_mount:** the mountains looked like crumpled foil and lacked a lit and a shadow side.
   - Fixes: added facet lighting driven by the slope of the ridge at several scales (faces below ridges descending to the right look toward the moon), added fir-serrated spurs and mist, made the window a four-pane window in a darker cirque, and replaced the dissolve-like morph with the radial drip-melt.
4. **round4_still:** the hairline had a bright cut-out seam, because strands were traced into the skin and reached full brightness exactly at the boundary. The ear was still distracting, the closed eye was weak, and the crown had no silhouette against the sky.
   - Fixes: trimmed the strands to hair-only areas with dim roots, hid the ear under hair (only the lobe shows), strengthened the lash fringe and brow, and added a moonlit rim to the crown.

## Render
The full clip took 7.1 min (425 s, about 2.8 s per frame) under `nice -n 10` with one process, piped straight into ffmpeg (libx264 CRF 18, yuv420p, +faststart). Peak memory was about 0.6 GB. Building the scene tones takes another ~40 s. Final pass: the fir texture on the valley spurs read as rain streaks, so I softened it and re-rendered. The loop seam differs only by film grain (mean absolute difference of 2.5/255 between frames 149 and 0). `out/still.png` is frame 0. `work/alt_still_midmelt.png` (frame 34, the range half-risen out of the face) is the alternative still that best shows the idea.

## Honest weaknesses
- The face is a bas-relief model: lovely in the half-tones, but up close it can still look slightly sculpted or plastic rather than hand-worked by an artist's tools. There are no roller or needle tool marks.
- The hair waves are stylised and somewhat repetitive (the noodle-like ripples low in the cascade).
- The lower-right corner of the face state is an empty black area. The shoulder hint is too faint to see.
- The mid-transition is a well-disguised blend (drip smear + warp + front darkening), not a true correspondence morph. A few frames show both pictures at once.
- The window is only about 5x6 pins. That is correct for the medium, but it is small at phone size.
- The halftone-like regularity of the hex pin grid shows in flat mid-greys at 100 % zoom. Real screens show it too, but softer.
