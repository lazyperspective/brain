# 02 · The Keeper

## Technique
Pure Python (numpy, scipy, Pillow), `render.py`, run with `run.sh` (two `nice`d workers, then ffmpeg).
- **Relief renderer:** every object is a height field built from hard-edged primitives at 2x. The shading uses gradient normals, a fixed light from the shaft above, a cavity-based ambient occlusion term and an upward-facing rim light. Depth fog pulls each layer into blue darkness. A single cobalt palette ramp maps the result from near-black navy to cyan-white. The only warm colour is additive amber from the screens.
- **Gears:** procedural in polar coordinates every frame, covering teeth (trapezoid, or hooked for the escape wheel), rims, spokes, holes, ribs, plates, bolts and rings. Each gear casts a blurred drop shadow downward onto the layers behind it and has an extruded thickness edge. The great wheel A meshes pinion P1 (tooth and gap phase-aligned). P1 is coaxial with the spoked wheel B, and B meshes P2.
- **Static layers:** a far greeble wall with a deep void behind the mechanism, mid-depth buttresses, near side walls, a ceiling ring around the opening, drooping cables, scattered amber indicator lights, and the gantry, desk and keeper (supersampled polygons with a warm screen rim and a cool shaft rim).
- **Air:** a volumetric shaft with static god-ray streaks, bloom, and a falloff into darkness toward the bottom. Canvas grain and a brush-stroke texture are locked to the frame.

## Motion and how it loops
Each gear advances an exact whole number p of teeth per loop. Every angular feature count n satisfies n·p/T ∈ ℤ, and the code asserts this, so the frame after the last equals frame 0. The great wheel turns 6° per loop (3°/s). The escape wheel ticks once a second, half a tooth per tick, with a little recoil, and the anchor rocks in sync. Chains slide exactly 2 link pitches per loop, and the counterweights sway on a sine. The dial needle tick-tocks between two positions with a damped wobble. Dust motes fall through the shaft on wrapped paths that fade to zero exactly at the wrap. The screens flicker on sinusoids that are periodic over the loop. Measured seam difference (frame 59 to 0) is 0.63, against a mean of 0.63 between consecutive frames.

## Critique rounds
1. **v1 to v2:** Almost black and muddy, with the walls invisible and the keeper reading as an orange outline. I raised the ambient and shaft light and added rim lighting. The keeper was redrawn hunched with an arm reaching the console, and the rims now sit only on the screen side and the top.
2. **v2 to v3:** Everything looked like an embossed wallpaper on one plane. Ambient went down for contrast, and gears gained drop shadows and an extruded thickness. The fog is now driven by depth. The side walls became straight architecture instead of wavy bands.
3. **v3 to v4:** The hall had no depth or space. I darkened a deep void behind the mechanism, added mid-depth buttresses and a ceiling ring around the opening, made the bottom fall into darkness, and added plate and rivet detail rings to the gears.
4. **v4 to v6:** The lower half was empty. Great counterweight chains now fall from the ceiling through the shaft to a ribbed weight, the sprocket chains run off into the dark, and the escape wheel moved into the light with a bolder anchor. Amber indicator lights and cables were added.
5. **v6 to v8:** The weight read as a flat filing cabinet, so it got cylinder albedo and specular bands. The shaft decays more slowly, and a brush texture was added.

## Render time
About 12 s of static setup per worker, then about 4.4 s per frame. The full 60 frames took 173 s on 2 workers, plus 7 s to encode.

## Known weaknesses
- It still reads more as a crisp 3D relief render than a painting. The surfaces are clean, and only global grain and brush texture suggest paint.
- The composition is frontal and orthographic. The hall's depth comes from fog and darkness, not perspective, so it feels more like a deep well than a hall inside a mountain.
- The great wheel's 60-fold symmetric decoration, which the seamless-loop constraint forces, makes it look a bit like a mandala.
- The keeper is about 50 px tall and very simple, a mannequin-like silhouette.
- The far greeble walls are random rectangles and read as generic. Detail density is below the reference's.
