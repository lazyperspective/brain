# Glimmer: shared brief (batch 1, five pieces)

Five short animated loops in one shared format, each a different surreal scene. The format is inspired by the two clips in `refs/` (a glittering flower meadow and a glittering bouquet). Study how they work, then make something richer, more complex and more nuanced than they are. Never copy their subjects or compositions: flowers may appear only where your scene below calls for them.

## The format (what the references do)
- **Subject on pure black.** A dense, richly detailed, almost photographic subject fills the frame against true black. Colours are saturated jewel tones: ruby, sapphire, amethyst, gold, emerald, with an iridescent, holographic sheen on surfaces (hue shifting with angle across a petal or wing).
- **Glitter layer.** Thousands of tiny sparkle points sit on the subject's surfaces, denser on bright and glossy areas. They are multicoloured (white, gold, cyan, rose, violet). The brightest have star-filter flares: thin 4-point crosses, some 6 or 8-point, of varied length, with soft halos and a faint chromatic fringe. A fine dust of micro-sparkles also floats in the black.
- **Boil.** The animation is stop-motion: the image is redrawn at 15 drawings per second, and every drawing differs slightly. Sparkles are re-seeded so they twinkle on and off, hues drift a little, and edges jitter by a pixel or two. This shimmer is the signature of the style. It is the one place where re-randomising texture every drawing is correct.

## Push it further (this is the point)
The references are a static subject plus boil. Ours must also have:
- **Real motion under the boil:** the subject does something across the loop (opens, breathes, turns, unfolds, migrates), not just shimmer.
- **Depth:** at least three planes: soft out-of-focus glitter bokeh in front, the sharp subject, and a far plane of micro-sparkle. Sparkles in the near plane are large soft discs; far ones are pin-points.
- **Light that travels:** at least one wave or sweep of brightness that moves through the glitter, so the sparkle has rhythm and is not just noise.
- **A surreal turn:** one detail that rewards a second look (described per scene).
- **Composition and colour discipline:** a clear focal point and a colour script, not a uniform carpet of sparkle. Keep areas of rest (true black) so the glitter has contrast.

## Where things go
- Work only inside your own folder, `glimmer/NN-slug/`. You may read `glimmer/BRIEF.md` and `glimmer/refs/` (watch the clips by extracting frames with ffmpeg; frame sheets and a detail crop are also there). Do not read, list or search anything else in this repository or the home directory. Do not use git.
- Code in `NN-slug/`, scratch and frames in `NN-slug/work/`, finals in `NN-slug/out/`.

## Rules
- **Everything is drawn by code.** No image models, no downloaded images or textures, no reference pixels sampled into the output. Procedural geometry, ray marching, 2D painting, particles and post effects are all fine.
- **Tools:** Python 3 with numpy, numba, Pillow and scipy, or JavaScript with Canvas/WebGL in headless Chromium through Playwright (`require('playwright')` works; `chromium.launch()` needs no options). ffmpeg is installed. No GPU.
- **Format:** 1080×1350 (4:5 portrait). 60 drawings at 15 drawings per second = 4.0 s, seamless loop: underlying motion is periodic over 4 s (the boil itself may re-randomise freely). Encode at 30 fps with each drawing held for 2 frames (120 frames).
- **Machine:** 4 cores and 15 GB RAM shared with four other agents. Run renders under `nice`, use at most 2 worker processes, keep memory under 2.5 GB, and keep your folder under 300 MB. Delete PNG frame sequences after encoding.

## Quality bar
It should look like a real, breathtaking piece of art someone would stop scrolling for, not a particle demo. Before animating:
1. Render one full-resolution drawing.
2. Look at it at full size and at crops, and compare it honestly against the references and the "push it further" list: richness of the subject, glitter quality (are the flares crisp and varied, or uniform noise?), depth, composition, colour.
3. Write down what is weak, fix it, and repeat. At least 3 rounds; more while it still looks like code.
Then animate, and check several drawings in sequence plus the loop.

## Deliverables per piece
- `out/clip.mp4`: 1080×1350, 30 fps, 120 frames, H.264 CRF 18, yuv420p, +faststart, no audio.
- `out/still.png`: the best drawing at full resolution.
- `NOTES.md`: technique, critique rounds (what was weak and what changed), render time, honest weaknesses.

## The five pieces

### 01-chandelier-meadow
A night meadow where crystal chandeliers grow from the ground like wildflowers: stems of brass chain, leaves of cut glass, blooms of tiered crystal drops of every size, from tiny buds to one enormous chandelier at the focal point. Prisms throw rainbow glints.
Motion: the chandeliers sway as if in a breeze, crystal drops swing and catch light; a slow wave of candle-light ignites through the meadow from left to right.
Surreal turn: the crystal drops are falling upward, slowly drifting up off the chandeliers and becoming the stars.

### 02-moth-constellation
Thousands of iridescent moths, each wing patterned with eyespots and scale-glitter, swarm in a dense cloud that forms the shape of an enormous sleeping face in profile.
Motion: wings beat (each moth with its own phase), the swarm breathes so the face slowly inhales and exhales; wing dust sheds glitter that trails downward.
Surreal turn: at the loop's peak, the face's eyelid (made of moths) half opens, revealing an eye of one great luminous moth, then closes.

### 03-peacock-nebula
A peacock in profile whose fanned tail is a spiral galaxy: the feathers' eyespots are nebulae and star clusters, the barbs are star streams, and the tail edge dissolves into deep space.
Motion: the tail shivers and slowly rotates like a galaxy; the eyespots pulse; the bird turns its head slightly.
Surreal turn: the eyespots blink, one by one in a travelling wave, like real eyes.

### 04-reliquary
A cabinet of curiosities on black velvet: dozens of jewel beetles, butterflies, sea shells, a hummingbird, geodes and pinned flowers arranged in a symmetrical reliquary pattern, every surface iridescent.
Motion: the specimens are quietly alive: a beetle crawls, butterflies open and close, a shell's mother-of-pearl ripples, the hummingbird's wings blur.
Surreal turn: the pins are coming out, one by one: the arrangement is slowly freeing itself.

### 05-firework-bouquet
A hand in a dark sleeve holds a bouquet whose flowers are slow fireworks: each bloom is a firework frozen mid-burst, with petals made of sparks and trails, peonies, chrysanthemums, willows and falling-gold sprays.
Motion: each firework-bloom slowly opens and folds back in its own cycle, sparks trail and fall; smoke curls faintly.
Surreal turn: the falling sparks land on the sleeve and become tiny flowers.
