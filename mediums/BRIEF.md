# Mediums: shared brief

Eight 5-second animated style tests. Each recreates a real physical medium we have never tried, at the highest fidelity you can reach, and uses it to show a surreal scene. The medium is not a filter laid over a picture: each one has a signature way of moving (pins sliding, sand being swept, threads re-winding, frost growing), and that motion is the point.

There are no reference images. Draw on your own knowledge of how real examples of the medium look, move and are lit.

## Where things go
- Work only inside your own folder, `mediums/NN-slug/`. You may read `mediums/BRIEF.md`. Do not read, list or search anything else in this repository or the home directory. Do not use git.
- Code goes in `NN-slug/`. Frames, scratch and previews go in `NN-slug/work/`. Final files go in `NN-slug/out/`.

## Rules
- **Everything is drawn by code.** No image models, no downloaded images or textures, no fonts beyond the system ones. Procedural geometry, ray marching, physical simulation (particles, fluids, growth, cloth), 2D painting and print simulation are all fine.
- **Tools:** Python 3 with numpy, numba, Pillow and scipy (all installed), or JavaScript with Canvas/WebGL in headless Chromium through Playwright (`require('playwright')` works and `chromium.launch()` needs no options). ffmpeg is installed. No GPU.
- **Format:** 1080×1920 (9:16 portrait), 30 fps, 150 frames (5.0 s). It should loop seamlessly (frame 150 would equal frame 0) unless the piece's own motion makes a loop impossible; then end on a calm, resolved hold and say so in your notes.
- **Machine:** 4 cores and 15 GB RAM shared by eight agents. Always run renders under `nice -n 10` with **one** worker process, keep memory under 1.5 GB, and keep your folder under 300 MB. Delete PNG frame sequences after encoding (pipe frames straight to ffmpeg where you can). Expect renders to be slower than usual because the machine is shared; design so a full render finishes in about 20 minutes or less.

## Quality bar
High fidelity and surreal. It should look like a real masterpiece in the medium, photographed or filmed for real, and the scene should hold one impossible, dreamlike idea that rewards a second look. Not a code demo, not a filter.

Before animating:
1. Render one full-resolution still (save it to `work/` as you go; progress sheets are built from your newest full-size image).
2. Look at it at full size and in crops, and judge it honestly against real examples of the medium: material, light, texture, detail density, composition, and whether the surreal idea reads.
3. Write down what is weak, fix it, and repeat. Do at least 3 rounds, more while it still looks like code.

Then animate, and check several frames in sequence plus the loop seam.

## Deliverables
- `out/clip.mp4`: 1080×1920, 30 fps, 150 frames, H.264 CRF 18, yuv420p, +faststart, no audio.
- `out/still.png`: the best frame at full resolution.
- `NOTES.md`: the technique in a few lines, the critique rounds (what was weak and what changed), render time, and honest weaknesses.

## The eight pieces

### 01-pinscreen
Medium: an Alexeieff-Parker pinscreen: a white board pierced by hundreds of thousands of fine steel pins, lit by a single low raking light. Each pin's shadow length sets the tone, so images are soft, velvety grey-to-black gradients like a mezzotint, with a fine regular pin texture visible up close and glints on the pin heads. Images change by pins sliding in and out, so forms melt into each other.
Scene and motion: a sleeping woman's face in profile slowly melts into a mountain range, its hair becoming a river valley; a tiny lit window appears in the mountain where her eye was, then the range dissolves back into the face. The raking light stays fixed; only the pins move.

### 02-sand-lightbox
Medium: sand animation on a backlit glass table, as performed live by sand artists. Warm white-gold light from below, black-brown sand silhouettes with granular soft edges, finger-drawn lines where light shows through, scattered individual grains, density building to full black.
Scene and motion: a lighthouse on a cliff; its beam sweeps, and where the beam passes, the sea becomes a sky full of flying fish. An invisible hand sweeps and pinches the sand: grains flow, pile and part along stroke paths (the sand must move as sand, never as a cross-fade).

### 03-shadow-theatre
Medium: Chinese / Javanese shadow puppetry: jointed puppets of translucent dyed leather (deep red, saffron, jade, indigo) with intricate filigree punchwork, pressed against a stretched cloth screen lit from behind by an oil flame. Warm glowing colour, visible weave of the cloth, the faint rods and pivot joints, soft shadow halos where a piece lifts from the screen, and a gently flickering light.
Scene and motion: a tiny boat with a rower on stylised waves, under a sky-sized whale-god whose belly holds a whole city of punched-out windows; the whale's fins move on their joints, the waves rock on rods, the boat bobs, the flame flickers.

### 04-string-art
Medium: string art: images made only of straight threads wound between nails hammered into a dark stained wooden board. Curves and tones emerge from thousands of tangent lines and their density; silk thread with a soft sheen, slightly taut-curved catenaries, real nail heads with highlights, the wood grain visible between threads. A few colours of thread at most.
Scene and motion: a heron made of white thread lifts off from a pond whose ripples are concentric thread rings; as it rises, threads unwind from its wingtips and re-wind elsewhere so it leaves a trail that becomes the moon. Threads must re-wind visibly, from nail to nail.

### 05-ferrofluid
Medium: ferrofluid: glossy jet-black magnetic liquid on a mirror-polished plate, sculpted by hidden magnets into spikes, ridges, rosettes and ripples. Liquid-chrome highlights, sharp reflections of a softbox studio, oily iridescent sheen, physically plausible surface tension and spike lattices. Shot like a luxury product macro: shallow depth of field.
Scene and motion: a black flower blooms out of a puddle, its petals rows of spikes, then its centre rises into a tiny spiked city skyline before everything collapses back into a mirror-smooth pool.

### 06-frost
Medium: fern frost growing on a cold window pane, backlit by a pale winter dawn: feathery dendritic ice crystals, branching fractal growth, glittering facets, thin and thick ice, crisp edges and soft fog where the glass is fogged, a blurred snowy landscape behind the glass.
Scene and motion: the frost grows across the glass and its patterns draw a frozen forest with a stag at its centre; a warm breath fogs a clearing, it melts back, and the frost grows in again. The growth must look like real crystal growth along branching fronts, not a reveal wipe.

### 07-lenticular
Medium: a 1970s lenticular souvenir postcard: ridged clear plastic over an interlaced print, with visible vertical ridges and their specular highlights, colours a little over-saturated and slightly misregistered, a doubled ghost image between views, a pop-out 3D depth effect, and the card's rounded corners and slight curl, filmed on a table as a hand-free camera tilts across it.
Scene and motion: a tropical island volcano; as the camera tilts, the card flips through views: calm, erupting, and in the last view the lava has become a waterfall of flowers. The card's tilt is the animation (a smooth back-and-forth that loops).

### 08-banknote
Medium: a banknote in intaglio engraving: guilloché rosettes and borders built from interlaced spirograph curves, fine engraved line portraits with crosshatching, microtext borders, a watermark visible in the paper, two or three ink colours, subtle embossing and paper fibres with a few security threads. Filmed in macro with a raking light.
Scene and motion: an invented note from a country that does not exist, its portrait an old woman whose hair is a guilloché storm; the rosettes rotate like clockwork gears, and a small engraved ship sails across the border into the portrait's eye. All text is invented or illegible microtext; no real currency, country or person.
