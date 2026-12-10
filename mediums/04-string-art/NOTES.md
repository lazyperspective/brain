# 04 — String art: the heron that winds the moon

## Technique
- Pure Python (numpy + numba + scipy), CPU only, piped straight into ffmpeg. Single process.
- **Board**: procedural flat-sawn walnut across three glued planks (growth-ring "cathedral" field from a warped log-radius function, fibre streaks, pores, stain blotching, plank seams), lit by a soft upper-left key with a faint satin-finish sheen.
- **Threads**: every visible line is a nail-to-nail segment drawn by a numba rasteriser with analytic coverage AA, a cylinder cross-profile, a ply-twist ripple along the length and Kajiya-Kay silk sheen, so a thread's brightness depends on its direction relative to the light. Long threads sag a little (catenary bow); slack threads in motion bow more. Each thread casts a soft offset shadow on the wood (`wood x (1 - blurred mask)`).
- **Nails**: brass/steel domed heads with spec glints, a little wrap of wound thread around the shaft, shaft shadows. Nail holes are punched into the wood where the heron's nails were pulled out.
- **Heron**: a 3D rig (body, S-neck, head, plume, ochre beak and legs, two wings with curve-stitched fill, fan fill and splayed primaries) projected each frame. The thread topology is fixed, so threads travel with their nails. As it lifts, the whole figure rises off the board: its shadow slides away and softens, and its scale grows slightly.
- **Moon**: a greedy "thread portrait" (the algorithm behind real single-thread string-art portraits). It is one continuous thread of 560 chords on a 200-nail circle that approximates a procedural full moon with maria and a rayed crater. It is wound in sequence, slowly at first and then accelerating like a winding time-lapse.
- **Motion**: pond ripples are stitched outward ring by ring. Wing fill chords unwind tip-first while the wingtip threads lay a woven ribbon trail (two threads stitching A_i to B_(i+3) between two nail rows). The ribbon is then reeled back from its pond end, nail by nail, and the wingtip thread winds the moon. A glitter path is stitched into the pond under it. Heron and tethers use a 3-sample 180° shutter motion blur. There is temporal grain, a little bloom and halation on the moon, vignette and slight lateral CA.

## Loop
**Not a loop.** The story is one-way (the heron's thread becomes the moon), so the clip ends on a calm hold. The moon is complete and the heron glides beside it on a slow bob, tethered by two threads.

## Critique rounds (full-size stills in `work/`)
1. `r0_f120.png`: the heron read as a duck. Wings were foreshortened to nothing for most of the flap (3/4 yaw, shallow camera tilt), the neck was hidden, and the bird was too small. The pond was a pale, over-bright blanket of blue. Long horizontal "water" threads read as stray wires. The wood figure was cartoonish. Fixes: steeper camera tilt and smaller yaw, a larger span and chord, a bigger bird, darker blue, thin envelope bands, no water lines, and finer and darker wood grain.
2. `r1_f149.png`: thread, sheen, pins and shadows looked real, but the moon was an overexposed white ball with no maria. The pond rings looked like extruded blue plastic tubes with pearl-bright nails. The body was a white doily, and there was a bullseye in the grain. Fixes: fewer and thinner moon chords with a higher-contrast target, single-family pond bands with dimmer steel pins, a new wood seed, and ochre reeds and cattails to frame the pond.
3. `r2_f149.png` / `r3_f149.png`: the glide wing read as a **sailboat sail** (a straight vertical leading edge acting as a mast). Then a yaw experiment turned the near wing into a horizontal spear, and one body skip value left a donut hole. Fixes: a forward-bulging arm with a strongly swept-back hand (a real wrist bend), the glide ending at the top of the upstroke (the classic raised-wing heron pose), and a denser body centre.
4. `r5_f149.png` / `r6_*.png`: the near primaries formed a parallel comb, the body was the brightest blown-out object, the neck was swan-short, and the final heron was cut by the frame edge. Fixes: fanned primaries, a toned-down body, a longer neck, a moved end position, and a moon-glitter reflection stitched into the pond.
5. Trail: the first version was a narrow zig-zag "ladder" hanging under the belly. A literal wingtip-path version read as stray vertical scribbles. The final version (`r9_f090.png`) is a tapering woven ribbon in offset stitching, which reads as string art.

## Render time
Full clip: 337 s (about 2.25 s per frame, 1080x1920, nice -n 10, one process, numba single-thread, 3 heron sub-frames for motion blur) piped straight into libx264 (CRF 18, yuv420p, +faststart). Peak memory is well under 1 GB. The moon thread sequence (greedy, 560 chords) is precomputed in under 1 s by `moon.py`, and the wood is cached on first run.

Reproduce: `python3 moon.py && python3 render.py video out/clip.mp4` (still: `python3 render.py still 149 out/still.png`).

## Honest weaknesses
- The heron is more convincing in flight than at the start. The opening standing pose with half-raised wings is stiff, and the downstroke frames briefly wrap the body in a wing "cloak".
- The ribbon trail reads as a streamer of thread, but its link to the wingtips is mostly conceptual: the wing fills visibly thin, but the tethers from tip to ribbon are lost among the wing threads.
- The moon winds very fast in its second half (time-lapse speed), so individual nail-to-nail hops are only clearly visible in the first second of winding and in the ribbon reeling back.
- Geometry is very clean, as machine-made string art is. A hand-made board would have more irregular nail spacing and a few loose or fuzzy threads.
- There is no depth of field or camera motion: it is a locked-off, evenly focused shot.
