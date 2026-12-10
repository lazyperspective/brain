# 05 · Glitch impressionism: "The Night Express Lets Its Horses Out"

A night train stands at the platform of a vast iron-and-glass station. Its headlamp is the one hot light in a deep-blue vault. The steam pouring from the locomotive is luminous, and it breaks away into a small herd of galloping horses made of steam. They run along the platform over the heads of the waiting crowd, then dissolve into datamosh blocks. Their reflections gallop upside down across the wet stone.

## Technique (all code, Python + numpy/scipy/Pillow, one process)
- **Station** (`scene.py`): analytic ray casting of a barrel-vault shed (cylinder + walls), iron lattice trusses (rib planes with zig-zag bracing), glazed panes, platforms, track beds with rails and sleepers, a locomotive (cylindrical boiler, smokebox disc with brass ring, chimney, cab, tender) and two trains of carriages with lit windows. It is lit by 40 hanging amber lamps, a headlamp cone and a cool sky fill. This part is static, so it is computed once and cached.
- **Crowd**: 70 Victorian silhouettes (top hats, bowlers, bonnets and bell skirts, cases, canes) placed in perspective with depth and rim-lit from the headlamp side. A lone top-hatted figure stands at the platform edge.
- **Steam**: about 120 billow "puffs" on periodic conveyor paths (chimney column, churning canopy, hissing cylinder-cock jets, a low bank around the wheels). Each puff is shaded as a noise-bumped sphere: warm headlamp wrap and translucency, amber light from the hanging lamps, and cool moonlight gated by radial **light shafts** from the glass roof. They are depth-tested against the geometry.
- **Steam horses** (`horse.py`): a procedural galloping horse made of capsules (rotary-gallop leg cycle, nodding neck, flowing mane and tail), drawn in profile on a 3D path from the cloud to the foreground. They are rendered as steam: billow and fibre textures, a warm rim from the lamp, a cool top edge, a glow, noise dissolve at birth and death, and a smeared wake.
- **Wet floor**: a screen-space mirror reflection of the finished painting through a static lookup, with a puddle mask and ripple jitter.
- **Glitch brushwork** (`frame.py → Painter.glitch`), each effect confined to where it means something:
  - *temporal datamosh*: the previous frame is warped by 16-px block motion vectors (steam drifting up and out, wakes following the gallop) and bled into steam and wakes;
  - *DCT dabs*: 8/16-px blocks reduced to DC plus the first cosine terms, so each block is a small shaded dab. Its colour is pushed toward its own warm or cool pole for broken, vibrating orange and blue. A faint 8-px version textures the whole canvas;
  - *vertical pixel sorting* (3-px-wide strokes, coherent thresholds) on billow edges, so the steam rises in sorted streaks; *horizontal sorting* in the horses' wakes; *vertical sorting* of bright reflections on the floor;
  - *channel shift* (R and B pulled apart around bright light) and short, local *scanline tears* near the lamp for the flicker.
- **Finish**: bloom, soft tonemap, saturation and split tone (navy shadows, cream highlights), a vignette and grain.
- **Loop**: everything is periodic in 150 frames (puff conveyors, gallop period 15 frames, two horse cycles per loop, flicker harmonics, dab epochs, tear seeds). The datamosh feedback is primed by rendering frames 130 to 149 first, so frame 0 follows frame 149 seamlessly.

## Critique rounds (full-size stills)
1. **First still**: blown-out beige, not night at all. The horses were invisible, swallowed by overexposure and destroyed by horizontal sorting. The crowd was huge, blocky LEGO people. Tearing bands ran the full width. *Fixed:* exposure and light falloffs cut hard, a navy haze added, the crowd pushed back and redrawn with shoulders, coats and hats, and the horse bodies kept out of the sort.
2. **Horses readable, everything else muddy**: the steam was a murky violet mass, and the vertical sort made a hard-edged rectangular "box" with a bright shelf (the sort was dragging the headlamp upward). The floor was a CG tile grid. The loco was a black box. *Fixed:* lamp irradiance on the puffs, smoother billows, a ragged sort mask, the headlamp kept out of the sort, a cylindrical boiler with a smokebox ring, red marker lamps, a puddle reflection mask and softer joints.
3. **Pixel sort read as 1-px hair/noise, and dabs as random checkerboard noise**, not deliberate marks. Jets looked like cotton balls. A new steam bank swallowed the headlamp. *Fixed:* sorting done on 3-px columns with spatially coherent thresholds, so the strokes are broad and brush-like. Random-tint blocks became DCT dabs whose tint follows the local light. Jets were stretched, the bank shrunk, the horse lanes spread out and the right-side jets thinned so the crowd shows.
4. **Polish after the reference images** (bold limited palette, one warm light against deep blue, calm areas): the fog was darkened, the dab saturation and warm tint reined in (it was starting to read as fire), the headlamp core enlarged, and tearing made rare, short and local.

## Render
See the end of this file.

## Honest weaknesses
- The horses are 2D billboards in profile on a 3D path. They read clearly, but they never turn, and when two overlap they merge into one blob.
- The station geometry is simple: no columns, signage or clock. The roof glass is a regular pane grid that still reads as somewhat CG in the calm upper area.
- The crowd silhouettes are static and fairly generic, and most are veiled by steam.
- The locomotive is mostly hidden, and seen head-on it is little more than a dark disc with a lamp.
- The pixel-sort "organ pipe" column above the chimney is a recognisable glitch cliché, and the per-frame resorting makes the steam shimmer strongly in motion.
