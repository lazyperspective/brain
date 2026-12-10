# Twenty Styles: shared brief

Twenty short animated originals, each in one named digital art style. Ten impressionist styles first, then ten simpler graphic styles. Each piece is a fresh, original scene that is breathtaking to look at: the kind of image you would stop scrolling for. The animation can be anything that suits the style: a transformation, life moving inside the art, a living city view, a camera drift, weather.

## Where things go
- Work only inside your own folder, `twenty-styles/NN-slug/`. You may read `twenty-styles/BRIEF.md` and the user's reference images in `twenty-styles/refs/` (start with `refs/REFS.md`). Do not read, list or search anything else in this repository or the home directory. Do not use git.
- Code goes in `NN-slug/`. Frames, scratch and previews go in `NN-slug/work/`. Final files go in `NN-slug/out/`.
- You may search the web to remind yourself how real work in your style looks, for mood only. Never copy an existing artwork, and never put downloaded images, textures or fonts into the render.

## Rules
- **No lighthouses and no whales** anywhere, in any piece.
- **Everything is drawn by code.** No image models and no downloaded assets. Procedural geometry, ray marching, voxels, particles, simulation, 2D painting, print simulation and character rendering are all fine. System fonts only.
- **Tools:** Python 3 with numpy, numba, Pillow and scipy (all installed), or JavaScript with Canvas/WebGL in headless Chromium through Playwright (`require('playwright')` works and `chromium.launch()` needs no options). ffmpeg is installed. No GPU.
- **Format:** 1080×1920 (9:16 portrait), 30 fps, 150 frames (5.0 s). Loop seamlessly (frame 150 would equal frame 0) where the motion allows; otherwise end on a calm, resolved hold and say so in your notes.
- **Machine:** 4 cores and 15 GB RAM shared by ten agents. Always run renders under `nice -n 10` with **one** worker process, keep memory under 1.2 GB, and keep your folder under 300 MB. Pipe frames straight to ffmpeg, or delete PNG sequences after encoding. The machine is shared, so design a full render to finish in about 25 minutes or less.

## Quality bar
Breathtaking and high quality: rich colour, real light, depth, a strong composition and dense detail that holds up at full size. The style must be done with mastery, like the best real work in it, not a filter over a picture and not a code demo. Each scene should have one wondrous or surreal idea that rewards a second look.

Before animating:
1. Render one full-resolution still (save it to `work/` as you go; progress sheets are built from your newest full-size image).
2. Look at it at full size and in crops, and judge it honestly against the best real work in the style: colour, light, composition, detail density, and whether the wonder reads.
3. Write down what is weak, fix it, and repeat. Do at least 3 rounds, more while it still looks like code.

Then animate, and check several frames in sequence plus the loop seam.

## Deliverables
- `out/clip.mp4`: 1080×1920, 30 fps, 150 frames, H.264 CRF 18, yuv420p, +faststart, no audio.
- `out/still.png`: the best frame at full resolution.
- `NOTES.md`: the technique in a few lines, the critique rounds (what was weak and what changed), render time, and honest weaknesses.

## Batch 1: impressionism

The impressionist pieces share a goal: the look of light and atmosphere over hard outlines. Broken colour, visible marks, vibrating complementary colours, glowing light, and a sense of a fleeting moment. Each one makes its marks out of a different digital unit.

### 01-pixel-impressionism
Style: large chunky pixels used as brushstrokes. Each pixel cluster is a dab of broken colour, with neighbouring pixels of complementary hues, a limited but luminous palette, and dithered light that shimmers from frame to frame like heat haze.
Scene and motion: a colossal tree floating in a sunset sky, its roots trailing down through the clouds like a jellyfish's tentacles, a waterfall pouring from its roots into the cloud sea far below. Leaves ripple in the wind and catch the light, a flock of birds circles the crown, and the clouds drift.

### 02-ascii-impressionism
Style: a picture built entirely from coloured text characters on a dark ground. Character density and shape act as brushstrokes (dense glyphs for solid paint, sparse ones for haze), with a full impressionist colour palette per character and glowing light.
Scene and motion: a rain-soaked boulevard at dusk, lamplit, crowded with umbrellas, the wet street a mirror of warm lights. Rain falls as streams of characters, reflections ripple and shimmer, umbrellas drift along, and a lone figure under a red umbrella stands still at the centre. Surreal turn: the reflections in the puddles show the same street on a bright summer afternoon, full of flowers, instead of the rainy dusk.

### 03-voxel-impressionism
Style: a voxel world seen at an isometric angle like a classic city-building strategy game, but every voxel is painted with broken, jittered impressionist colour, so the scene reads like a painting from afar and like blocks up close. Warm golden-hour light, soft long shadows, glowing atmosphere.
Scene and motion: a living harbour city on terraced cliffs at golden hour: markets, a cathedral-less skyline of towers and windmills, ships in the harbour, orchards. Life moves: ships glide in, windmill sails turn, carts move along the roads, smoke rises from chimneys, birds cross. Surreal turn: the whole city is built on the back of a giant sleeping sea turtle, whose head rests in the water at the harbour mouth.

### 04-fractal-impressionism
Style: fractal geometry (Mandelbulb-like forms, iterated function systems, fractal trees and ferns) rendered with an impressionist painter's palette and soft, broken light, as if Monet painted a fractal world.
Scene and motion: a hillside meadow of red poppies under a summer sky, where every flower, leaf and cloud is a fractal. Wind sends waves through the meadow, and a towering fractal cumulus cloud slowly blooms and unfolds above the hill. A single small figure with a parasol stands in the meadow.

### 05-glitch-impressionism
Style: digital glitch effects (pixel sorting, datamoshing, channel shift, block corruption, scanline tearing) used as an impressionist's brushwork, so the corruptions dissolve forms into light, steam and colour instead of destroying them.
Scene and motion: a night train arriving at a vast iron-and-glass station, its locomotive lost in clouds of luminous steam, shafts of light from the glass roof, crowds on the platform. Steam billows and drifts as pixel-sorted streaks and datamoshed smears; the light flickers. Surreal turn: the steam forms a flock of luminous horses running along the platform.

### 06-digital-pointillism
Style: pure pointillism done digitally: thousands of small round dots of pure, unmixed colour placed side by side, so colours blend in the eye; complementary dots in the shadows, glowing halos around light, a crisp ordered dot structure.
Scene and motion: a hot-air balloon festival rising over a winding river valley at dawn, dozens of patterned balloons lifting through mist, the burner flames glowing. Balloons rise and sway, mist drifts, the sun's glow spreads. Surreal turn: one balloon is a giant glowing jellyfish drifting among the others.

### 07-point-cloud-impressionism
Style: a 3D point cloud (like a LiDAR scan or photogrammetry) of millions of coloured points, with an impressionist palette and glow, depth haze, and points that scatter and reform. Edges dissolve into spray.
Scene and motion: a colossal waterfall plunging into a deep gorge at dusk, mist and spray rising as clouds of points, a tiny figure with a lantern crossing a rope bridge in front of it. Water falls in streams of points, spray drifts, the camera slowly orbits. Surreal turn: part of the waterfall flows upward into the sky, its points scattering into stars.

### 08-digital-mosaic-impressionism
Style: a mosaic of small digital tiles (square and irregular tesserae with thin grout lines), each tile a single broken colour, arranged in flowing directional rows (like opus vermiculatum) that follow the forms, with shimmering, slightly varied tile reflectance in the light.
Scene and motion: a vast field of sunflowers stretching to the horizon under a turning sky; across the 5 seconds the sun arcs across the sky and every sunflower turns its head to follow it. Clouds drift and the light changes from morning gold to evening rose. Tiles flip and shimmer as the light moves over them.

### 09-algorithmic-impressionism
Style: generative brushstrokes driven by flow fields and algorithms: thousands of long, directional, textured strokes following the forms and the wind, thick impasto with lit ridges, swirling energetic skies, rich complementary colour.
Scene and motion: an orchard of blossoming cherry trees on a hill in a spring gale, petals tearing loose in great swirling ribbons. Strokes flow with the wind. Transformation: the storm of petals gathers into the shape of a running deer that bounds across the sky and scatters back into petals.

### 10-volumetric-impressionism
Style: volumetric light and atmosphere (fog, god rays, light scattering through mist) rendered with an impressionist painter's broken colour and soft dabs, so the air itself is the subject.
Scene and motion: a misty lake at dawn ringed by dark pines; through the fog walks a colossal giant made only of mist and light, its body lit by shafts of sunrise. A tiny rowboat with one figure sits on the mirror-still water. Fog curls, the light rays shift, the giant takes slow steps, ripples spread from its feet.

## Batch 2: graphic styles

These are simpler, cleaner graphic styles. Keep them pure and disciplined in their own rules (limited palettes, strict grids, real constraints of the style) and make them dazzling through composition, detail and motion.

### 11-halftone
Style: printed halftone: CMYK dot screens at the classic angles with rosettes, slight misregistration, ink spread and paper texture, like a vintage magazine or poster print, but with very rich colour.
Scene and motion: a rocket lifting off at sunset from a seaside launch pad, a huge column of billowing exhaust clouds lit orange and pink. The smoke billows and expands, the rocket climbs on a flame, seabirds scatter. Surreal turn: the exhaust clouds are full of blooming flowers.

### 12-dithering
Style: dithering with a strictly limited palette (1-bit black and white, or a tiny palette of 4 to 8 colours), using ordered (Bayer) and error-diffusion patterns to make rich gradients, light and texture.
Scene and motion: a camel caravan crossing vast dunes under an enormous rising moon, with a shooting star. The caravan walks in silhouette, sand blows off the dune crests, the moon rises. Surreal turn: the moon is a giant pocket watch face whose hands slowly turn.

### 13-stipple
Style: ink stipple illustration: images made only of thousands of tiny black ink dots on warm paper, tone from dot density, like a scientific or botanical engraving. One spot colour is allowed at most.
Scene and motion: a transformation: a single seed on bare earth cracks, sprouts and grows in 5 seconds into a great oak tree, its roots spreading below the soil line, dots flowing to build each new branch and leaf, ending in a calm hold on the full tree.

### 14-dot-matrix
Style: a giant LED dot-matrix display: a grid of round glowing LED dots with dark gaps, limited brightness levels and colours, bloom and glow on lit dots, the dark unlit LEDs faintly visible, filmed with a slight camera angle so you see the panel's surface.
Scene and motion: a koi pond: big koi swim in slow circles among lily pads, ripples spread from their mouths at the surface, lotus flowers open. Surreal turn: one koi leaps out and becomes a dragon of LED light that circles the panel before diving back.

### 15-ansi
Style: classic ANSI art from 1990s bulletin-board systems: block and shade characters (█ ▓ ▒ ░ ▀ ▄), a strict 16-colour palette on black, a character grid, hand-shaded gradients, strong outlines and drop-shadow lettering.
Scene and motion: a lone wanderer in a cloak on a cliff edge overlooking a valley of glowing towers at night in the rain, a huge moon behind the clouds. Rain falls in characters, tower windows flicker, the cloak blows, a flying ship crosses the sky.

### 16-braille
Style: art made only from Unicode Braille characters (each a 2×4 dot cell), giving a fine dot grid in one or two colours on a dark ground, with tone and motion from dot patterns.
Scene and motion: a starling murmuration over a marsh at dusk: tens of thousands of birds swirling as one flowing shape against the sky, reeds swaying below. Surreal turn: the flock briefly forms a giant face in profile that turns to look at the viewer before dissolving back into the swirl.

### 17-unicode
Style: art made from the full range of Unicode glyphs (box drawing, geometric shapes, arrows, astronomical and maths symbols, CJK and other scripts), each glyph chosen for its shape and colour, densely composed into an intricate image.
Scene and motion: a giant mechanical orrery floating in deep space: brass rings, gears and planets made of glyphs, all turning on their orbits, with the sun at the centre throwing light. Gears mesh and turn, planets orbit, moons circle, stars twinkle.

### 18-bitmap
Style: classic 1-bit bitmap art like early desktop computer painting programs: pure black and white pixels, fill patterns (bricks, dots, diagonal hatches) for tone, crisp pixel lines, at a chunky low resolution scaled up sharply.
Scene and motion: a giant tortoise walking slowly across a desert, carrying an entire village on its shell (houses, a well, trees, smoke from chimneys, washing lines). The tortoise's legs step, dust puffs, the tiny villagers go about their day, clouds drift.

### 19-mosaic
Style: classical stone and glass mosaic (Roman and Byzantine): real tesserae with grout, gold-leaf smalti that glint as the light moves, rows of tiles that follow the forms (andamento), slight unevenness in tile height and colour.
Scene and motion: a phoenix rising from its flames against a shimmering gold-tile sky, wings spreading, flames leaping in rows of red, orange and gold tiles. The tiles shift as the bird rises, the gold background glints as a slow light sweeps across it.

### 20-low-poly
Style: low-poly 3D: flat-shaded faceted triangles with clean colour gradients, soft lighting, a crisp, stylised look with careful use of atmosphere and light.
Scene and motion: an arctic fox leaping across drifting ice floes under a huge aurora that ripples across the sky, a glacier and mountains behind, the sea reflecting the aurora. The fox leaps, the floes bob, the aurora waves, snow drifts.
