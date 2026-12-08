# Far Light: prompts

## 1. Generic style prompts (shareable)

Use these with any image or video model, or as a style brief for code. Replace **[SUBJECT]** with your own scene. The "For video" line is optional motion guidance.

### 01 · Airbrushed Sci-Fi Paperback

```
[SUBJECT], painted as a 1970s airbrushed science-fiction paperback cover. Smooth airbrush gradients; a dusty pastel sky fading from deep teal above to warm peach at the horizon; hard-edged monumental structures with fine greeble and long linear panel streaks; soft atmospheric haze that makes distance feel enormous; a tiny lone figure for scale; a sun-faded palette with one saturated accent colour; faint painted grain. Quiet, awe-struck, vast.

For video: Wind rolling through the foreground, lights blinking on the far structure, dust glinting.
```

### 02 · Cobalt Machine Cathedral

```
[SUBJECT], as a near-monochrome painting in deep cobalt and cyan. Dense, intricate mechanical detail (gears, ducts, panels, cables) dissolving into blue darkness; a cool shaft of light pouring down from above; a few warm amber screens or lamps as the only warm colour; a small lone figure dwarfed by the structure. Painterly but sharp, cathedral-scale, hushed.

For video: Great gears turning very slowly, dust drifting in the light shaft, one dial ticking.
```

### 03 · Engraved Screen Print

```
[SUBJECT], as a limited-ink screen print: black linework plus hot vermilion red and sand orange on warm paper. Dense engraving-style hatching and contour lines describe every form; the sky is a fine stipple of tiny dots; slight misregistration between ink layers; visible paper grain. Mythic and dark, with one small flame as the focal glow.

For video: Reeds or cloth swaying, the flame flickering, embers rising; the printed texture stays locked.
```

### 04 · Two-Ink Risograph

```
[SUBJECT], as a two-colour risograph poster in ultramarine blue and fluorescent orange. Overprinted inks with riso grain and speckled coverage, deep purple-black where both inks overlap, dense hard-surface detail, orange rim light on blue forms, glittering orange stardust, a slight registration offset. Bold, graphic, retro sci-fi.

For video: Small craft gliding past, sparks flashing, stardust drifting in slow parallax.
```

### 05 · 1970s Halftone Print

```
[SUBJECT], reproduced like a photograph in a 1970s magazine: a visible halftone dot screen, saturated cobalt blue and warm white, slightly crushed blacks, a single saturated orange accent, paper tone and subtle print wear, faint misregistration. Night, stillness, a lone figure facing something vast.

For video: Light shimmering, grass and cloth stirring, stars twinkling; the dot screen stays fixed to the page.
```

### 06 · Naive Gouache Landscape

```
[SUBJECT], as a calm, meticulous naive gouache painting: trees reduced to soft rounded crowns built from many tiny dabs, rows of thin pale trunks, layered greens and blues, soft mist pooling in the valleys, a flat decorative composition, fine brush texture, and one small warm accent such as a red cart or a boat. Peaceful, patient, handmade.

For video: Mist drifting through the valleys, petals falling, a small figure walking, birds crossing.
```

## 2. The exact prompts used for the tests

Three agents each made two pieces. Each received the agent prompt below (with its own piece names), plus the shared brief in section 3. The reference images were the user's six inspiration images, used for medium and mood only.

### Agent: 01-the-visitor and 02-the-keeper

```
You are making two short animated style tests, drawn entirely by code. Read `far-light/BRIEF.md` first; it has the shared rules, quality bar, deliverables and the scene for each piece. Your pieces are **01-the-visitor** (reference `far-light/refs/1.jpg`) and **02-the-keeper** (reference `far-light/refs/2.jpg`). Look at your two reference images for medium and mood only, never to copy their subjects or composition.

Hard limits:
- Work only in `far-light/01-the-visitor/` and `far-light/02-the-keeper/`. You may read `far-light/BRIEF.md` and `far-light/refs/`. Do not read, list or search anything else in the repository or the home directory. Do not use git.
- Two other agents are rendering on this 4-core machine at the same time: use `nice` and at most 2 worker processes.

Do piece 01 fully (still critique rounds, then animation, then deliverables), then piece 02. Take the still critique seriously: view your still at full size and at crops, compare against the reference's medium, and iterate at least 3 times until it looks like a real painting or print rather than code.

When finished, reply with a short report per piece: the technique, what changed in each critique round, render time, the output paths, and honest weaknesses.
```

### Agent: 03-the-pilgrim and 04-the-yard

```
You are making two short animated style tests, drawn entirely by code. Read `far-light/BRIEF.md` first; it has the shared rules, quality bar, deliverables and the scene for each piece. Your pieces are **03-the-pilgrim** (reference `far-light/refs/3.jpg`) and **04-the-yard** (reference `far-light/refs/4.jpg`). Look at your two reference images for medium and mood only, never to copy their subjects or composition.

Hard limits:
- Work only in `far-light/03-the-pilgrim/` and `far-light/04-the-yard/`. You may read `far-light/BRIEF.md` and `far-light/refs/`. Do not read, list or search anything else in the repository or the home directory. Do not use git.
- Two other agents are rendering on this 4-core machine at the same time: use `nice` and at most 2 worker processes.

Do piece 03 fully (still critique rounds, then animation, then deliverables), then piece 04. Take the still critique seriously: view your still at full size and at crops, compare against the reference's medium, and iterate at least 3 times until it looks like a real painting or print rather than code.

When finished, reply with a short report per piece: the technique, what changed in each critique round, render time, the output paths, and honest weaknesses.
```

### Agent: 05-the-eclipse and 06-the-carter

```
You are making two short animated style tests, drawn entirely by code. Read `far-light/BRIEF.md` first; it has the shared rules, quality bar, deliverables and the scene for each piece. Your pieces are **05-the-eclipse** (reference `far-light/refs/5.jpg`) and **06-the-carter** (reference `far-light/refs/6.jpg`). Look at your two reference images for medium and mood only, never to copy their subjects or composition.

Hard limits:
- Work only in `far-light/05-the-eclipse/` and `far-light/06-the-carter/`. You may read `far-light/BRIEF.md` and `far-light/refs/`. Do not read, list or search anything else in the repository or the home directory. Do not use git.
- Two other agents are rendering on this 4-core machine at the same time: use `nice` and at most 2 worker processes.

Do piece 05 fully (still critique rounds, then animation, then deliverables), then piece 06. Take the still critique seriously: view your still at full size and at crops, compare against the reference's medium, and iterate at least 3 times until it looks like a real painting or print rather than code.

When finished, reply with a short report per piece: the technique, what changed in each critique round, render time, the output paths, and honest weaknesses.
```

## 3. The shared brief (BRIEF.md, verbatim)

````markdown
# Far Light: shared brief

Six short animated style tests, each 2 seconds, each in a different painted or printed style and a different scene. All share one idea: **a lone small figure facing something vast**, a quiet sense of awe and scale.

The six images in `refs/` are inspiration for each piece's *medium and mood only*. Never copy their subjects, compositions or layouts. Your scene is the one written below, not the one in the reference.

## Where things go
- Work only inside your own piece folders, `far-light/NN-slug/`. Do not read anything outside `far-light/` (no other folder in this repository, nothing in the home directory). You may read `far-light/BRIEF.md` and `far-light/refs/`.
- Code goes in `NN-slug/` (for example `render.py` or `index.html` plus a small runner). Frames, scratch and previews go in `NN-slug/work/`. Final files go in `NN-slug/out/`.
- Do not use git.

## Rules
- **Everything is drawn by code.** No image models, no downloaded images or textures, no fonts beyond system ones, and no reference pixels sampled into the output. Procedural noise, geometry, ray marching, painterly brush simulation and print simulation are all fine.
- **Tools:** Python 3 with numpy, numba, Pillow and scipy, or JavaScript and Canvas/WebGL in headless Chromium through Playwright (Chromium is pre-installed; `require('playwright')` works, and `chromium.launch()` needs no options). ffmpeg is installed. No GPU.
- **Format:** 1080×1920 (9:16 portrait), 30 fps, 60 frames (2.0 s). It must loop seamlessly: frame 60 would equal frame 0, so every motion is periodic over 2 s or slow enough to cross-fade invisibly. Anything that travels (a cart, tugs, birds, petals) must either move in place (a walk or bob cycle with a tiny drift that is cross-faded) or be one of a stream of identical objects spaced so the stream repeats exactly every 2 s.
- **Motion:** subtle and alive, like a living painting. Drifting mist, swaying grass, flickering light, slow parallax, dust, birds, small machines. No camera cuts. No boiling noise: texture (grain, halftone dots, brush strokes, hatching) must stay locked to the image or move with the thing it belongs to, never re-randomise each frame.
- **Machine:** 4 cores, shared with other agents. Run renders under `nice`, use at most 2 worker processes, and keep each piece folder under 300 MB. Delete PNG frame sequences after encoding.

## Quality bar
Gallery quality. Each piece must look like a masterful real example of its medium, not a code demo of it. Before animating:
1. Render one full-resolution still.
2. Look at it at full size and at a crop, and compare it honestly against the reference's medium: the texture, the colour discipline, the detail density, the light and the sense of scale.
3. Write down what is weak, fix it, and repeat. Do at least 3 rounds of this on the still, and more if it still looks like code.
Then animate, and check a few frames plus the loop seam.

## Deliverables for each piece
- `out/clip.mp4`: 1080×1920, 30 fps, 60 frames, H.264 CRF 18, yuv420p, +faststart, no audio.
- `out/still.png`: the best frame at full resolution.
- `NOTES.md` in the piece folder: the technique in a few lines, the critique rounds (what was weak and what changed), render time, and known weaknesses.

## The six pieces

### 01-the-visitor (reference 1: 1970s airbrushed sci-fi paperback painting)
Medium: smooth airbrushed gradients, a dusty pastel sky that fades from teal at the top to peach at the horizon, crisp hard-edged megastructure with fine greeble and long linear panel streaks, soft atmospheric haze making distance enormous, a faint painted grain.
Scene: dusk on an endless savanna of tall pale-gold grass. A colossal, slightly tilted wedge-shaped vessel the size of a mountain range hangs low over the far plain, its underside lost in haze, tiny spires along its spine catching the last light. A huge pale planet with a soft terminator fills part of the sky behind it. In the foreground, a lone figure in a long ochre-red cloak and a walking staff stands among the grass, small.
Motion: wind rolls through the grass in waves; the vessel drifts imperceptibly and lights blink along its spine; dust motes glint.

### 02-the-keeper (reference 2: deep cobalt monochrome, dense mechanical detail)
Medium: nearly monochrome deep blues and cyans, with dense intricate mechanical detail (gears, ducts, panels, cables) that dissolves into blue darkness. A cool light pours from above, and a few warm amber screens are the only warm colour. Painterly but sharp.
Scene: inside a mountain, an immense hall holds a vertical clock mechanism: gears the size of buildings, escapement wheels, chains and counterweights falling into darkness, all lit by a shaft of blue light from a shaft high above. On a narrow gantry halfway up, a lone keeper in a dark coat sits at a small desk of glowing amber dials, tiny against the gears.
Motion: the great gears turn very slowly (period-matched to loop); a counterweight chain moves; dust drifts in the light shaft; one dial needle ticks.

### 03-the-pilgrim (reference 3: two-to-three-ink screen print with dense engraved line work)
Medium: a limited-ink screen print: black linework, a hot vermilion red and a sand orange on warm paper. Dense etching-like hatching and contour lines describe form; the sky is a fine stipple of tiny dots; slight ink misregistration between layers; paper grain.
Scene: a river delta of tall red reeds under a dark stippled sky. Rising from the water is a colossal kneeling stone figure, eroded and wrapped in roots and hanging moss, its face hidden by a cowl, a small shrine with a single flame cradled in its hands. A lone pilgrim in a hooded robe stands on a small raft in the foreground, poling toward it.
Motion: reeds sway; the shrine flame flickers and its glow breathes; slow ripples spread from the raft; a few embers drift up. The printed texture stays locked.

### 04-the-yard (reference 4: blue-and-orange duotone risograph sci-fi poster)
Medium: two dominant inks, ultramarine blue and fluorescent orange, overprinted with riso grain and slightly speckled coverage, very dense hard-surface greeble, rim light in orange on blue forms, glittering orange stardust clouds.
Scene: an orbital shipyard. A city-sized starship is being built inside an open scaffolding lattice of rings and girders, half its hull still exposed ribs. A blue ice giant with thin rings sits behind. Tiny orange tug ships ferry hull plates; welding sparks flash on the hull. A single tiny figure in a suit stands on the end of a long girder in the foreground, looking up.
Motion: tugs move along paths (looping); weld flashes pulse; stardust drifts in slow parallax; the giant planet's bands creep.

### 05-the-eclipse (reference 5: 1970s halftone-printed photo collage)
Medium: a vintage magazine print look: a visible halftone dot screen, slightly crushed blacks, saturated cobalt blue and warm white, a single saturated orange accent, a paper tone and subtle print wear. Reads like a photograph reproduced in print.
Scene: a high, windswept moor at night. A ring of ancient standing stones crowns a hill. Overhead, a total solar eclipse: a black disc with a white corona streaming out, stars visible around it. A lone figure in a long saffron-orange robe stands in the centre of the circle, back to us, looking up.
Motion: the corona streamers slowly shimmer; moor grass and the robe's hem move in the wind; a few stars twinkle; low cloud drifts past the stones. The halftone screen stays locked to the page.

### 06-the-carter (reference 6: naive, highly stylised gouache landscape painting)
Medium: a calm, meticulous naive painting: trees reduced to soft rounded crowns built from many small dabs, rows of thin pale trunks, rich layered greens and blues, soft drifting mist, and one small warm accent. Flat, decorative, peaceful, with fine brush texture.
Scene: rolling hills covered in rows of rounded trees, cut by a single narrow white road that winds from the foreground into the far valleys. Morning mist pools in the valleys between hills. One tree in blossom, pale pink-white, stands near the road. A tiny figure leads a red cart along the road.
Motion: the mist drifts slowly through the valleys; the cart creeps along the road; the blossom sheds a few petals; a small flock of birds crosses.
````
