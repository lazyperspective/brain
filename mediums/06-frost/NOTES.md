# 06-frost: fern frost on a dawn window

## Technique
- `sim.py` grows the frost as a real dendrite simulation (numba). Each tip moves step by step, emits side branches at 60 degrees on alternating sides, and those emit barbs (4 levels). An occupancy grid stops a tip when it runs into another crystal, so the crystals compete for space. A soft guide field limits where crystals may grow (fir cones, the stag silhouette, a ground drift, the frame edges), and one stop time per colony gives the trees their cone taper from the growth timing itself. Main stems of the trees, the stag's limbs and the antlers follow guide paths; everything else grows freely. Stellar nuclei and stray feathers sit on the open glass. About 276k segments, each with its birth time and parent.
- Regrowth is replayed along the real branching tree. Inside the breath clearing, each segment's arrival time is its path time from where its branch entered the clearing (or from its nucleus), so the fronts creep in from the surviving frost and side branches lengthen behind the tips. Crystals also thicken after the front passes. This is a branching front, not a wipe.
- `render.py` treats the pane optically. The frost is a height field rasterised as rounded ridges, with a different thickness per colony. It refracts the defocused landscape behind it, scatters forward light (warm near the sun) plus cool room light, and gets bright edges and a per-branch facet brightness, so whole crystals flash together. Thick stems have glassier, clearer cores. On top of that: granular hoar film at the bottom and corners, a frosted film inside the stag, clear depletion halos around the crystals in the light ambient condensation, dust, wavy old glass, and twinkling glints that loop. Breath fog is a milky droplet layer. Melting frost thins (fine barbs go first) and leaves refracting water traces, which then evaporate. Camera: focus fall-off toward the top and bottom, bloom, vignette, ACES-style tone curve, tiny chromatic aberration, and grain that changes every frame.
- Surreal idea: the frost draws a forest and a stag that carries the low sun in its antler crown. When the breath melts the stag, the dawn sun dims; as the stag regrows, the light comes back.

## Timeline (150 frames, seamless loop)
136 -> 150 -> 74: the frost regrows into the clearing (the stag nucleates at the chest; body, legs, neck, head and antlers come in that order).
74-90: hold.
90-97: breath fog blooms.
95-126: the frost melts outward from the centre, thin parts first, into water traces.
103-146: fog and water evaporate from the edges inward.
Frame 150 equals frame 0 (the growth state is a pure function of the cyclic frame).

## Critique rounds (stills in work/still_r1..r6.png)
1. r1: The haze and background were far too bright, so the frost read as faint embossed glass. Sparkles were uniform code-star crosses, there were bokeh discs, and the frost was tan over a dark outside-stag. Fixes: much darker dawn backdrop, frost lit by room and forward light, fewer and smaller glints, bokeh removed.
2. r2: It looked like a Christmas card. The snowflake stars were evenly spaced clip art, the trunks were ruler-straight, the stag was boxy and the frost was evenly thick. Fixes: fewer and irregular stellar nuclei plus stray feathers, swaying trunks, a new stag anatomy (deep chest, arched neck, jointed legs, a royal antler crown), and thickness varied per colony.
3. r3: The sun moved into the antler crown, which became the surreal focus, but the image went milky and low in contrast and the stag sank into the bright horizon. Fixes: horizon raised so the dark treeline and the shaded snow sit behind the stag, wide glow and veiling bloom cut, ambient fog reduced.
4. r4/r5: Up close the stems looked like drawn outlines, there were no glints, the frost was greyish and the glass looked perfect. Fixes: thinner guided stems, glassy thick stems with bright edges, stronger facet variation, real pinpoint glints, wavy glass refraction, focus fall-off.
5. r6: The head and silhouette read weakly. Fixes: forehead, jaw and two ears, a clear-glass eye, and a frosted film inside the stag so it reads as a solid frosted shape; a trunk-curl bug fixed.
6. Animation pass: the breath fog was invisible (now a milky droplet layer), and the melt water looked like embossed worms (now clear lens-like traces with dark rims and small highlights).

## Render time
Full 150-frame render: 681 s (about 11.4 min) with one niced process at roughly 3-4.5 s per frame, piped straight to ffmpeg (no PNG sequence). Simulation: about 3.5 s. Scene setup: about 5 s. Peak memory: about 1.1 GB.

## Honest weaknesses
- The stag is still a little naive. The limbs are thin feathers and the head is simple; it reads as a frost drawing of a stag rather than an anatomical one.
- The trees are very regular "feather firs". Real fern frost is wilder, and has more overlap and more layers at different depths.
- Glass, fog and water are 2D approximations: refraction comes from gradients, and there is no true thin-film or caustic light.
- The growth speeds are tuned for a 5-second clip. Real frost growth is slower and more jittery.
- The breath fog edge noise can look a little cloud-like.
