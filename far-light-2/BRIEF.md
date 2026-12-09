# Far Light II: shared brief

Six short animated style tests, each 2 seconds, each in a different painted, printed or photographic medium and a different scene. All share one idea: **a lone small figure facing something vast**, a quiet sense of awe and scale.

There are no reference images. Each medium is described below; draw on your own knowledge of how real examples of that medium look.

## Where things go
- Work only inside your own piece folders, `far-light-2/NN-slug/`. You may read `far-light-2/BRIEF.md`. Do not read, list or search anything else in this repository or the home directory. Do not use git.
- Code goes in `NN-slug/` (for example `render.py` or `index.html` plus a small runner). Frames, scratch and previews go in `NN-slug/work/`. Final files go in `NN-slug/out/`.

## Rules
- **Everything is drawn by code.** No image models, no downloaded images or textures, no fonts beyond system ones. Procedural noise, geometry, ray marching, painterly brush simulation and print simulation are all fine.
- **Tools:** Python 3 with numpy, numba, Pillow and scipy, or JavaScript and Canvas/WebGL in headless Chromium through Playwright (Chromium is pre-installed; `require('playwright')` works, and `chromium.launch()` needs no options). ffmpeg is installed. No GPU.
- **Format:** 1080×1920 (9:16 portrait), 30 fps, 60 frames (2.0 s). It must loop seamlessly: frame 60 would equal frame 0, so every motion is periodic over 2 s or slow enough to cross-fade invisibly. Anything that travels must either move in place (a bob or sway cycle with a tiny drift that is cross-faded) or be one of a stream of identical objects spaced so the stream repeats exactly every 2 s.
- **Motion:** subtle and alive, like a living painting. No camera cuts. No boiling noise: texture (grain, dots, pencil strokes, tile crackle, emulsion grain) must stay locked to the image or move with the thing it belongs to, never re-randomise each frame.
- **Machine:** 4 cores, shared with other agents. Run renders under `nice`, use at most 2 worker processes, and keep each piece folder under 300 MB. Delete PNG frame sequences after encoding.

## Quality bar
Gallery quality. Each piece must look like a masterful real example of its medium, not a code demo of it. Before animating:
1. Render one full-resolution still.
2. Look at it at full size and at crops, and judge it honestly against real examples of the medium: the texture, the colour discipline, the detail density, the light and the sense of scale.
3. Write down what is weak, fix it, and repeat. Do at least 3 rounds of this on the still, and more if it still looks like code.
Then animate, and check a few frames plus the loop seam.

## Deliverables for each piece
- `out/clip.mp4`: 1080×1920, 30 fps, 60 frames, H.264 CRF 18, yuv420p, +faststart, no audio.
- `out/still.png`: the best frame at full resolution.
- `NOTES.md` in the piece folder: the technique in a few lines, the critique rounds (what was weak and what changed), render time, and known weaknesses.

## The six pieces

### 01-the-dam (Art Deco lithographic travel poster, 1930s)
Medium: a stone-lithograph poster: large flat areas of colour with smooth airbrushed gradients, streamlined geometric simplification, bold radiating light rays, a restrained palette (deep teal, cream, burnt orange, slate, one gold), crisp shapes, subtle litho grain and slightly worn paper. Monumental, optimistic, heroic. No lettering.
Scene: a colossal curved concrete dam fills a deep canyon, seen from below and to one side, its face fluted with vertical buttresses and topped by streamlined intake towers. Great white plumes of water thunder from spillway gates at its foot. Sun rays fan out from behind the crest. On the narrow crest walkway, a lone engineer in a long coat stands at the railing, tiny.
Motion: the spillway plumes pour and churn; mist rises and drifts; light rays slowly breathe; a pair of birds circles in the canyon.

### 02-the-diver (coloured pencil on toned paper)
Medium: a highly finished coloured-pencil drawing on mid-blue toned paper: visible layered directional pencil strokes, burnished areas where colour is waxy and smooth, paper tooth showing through lighter passes, white pencil for highlights, a cool palette of blues and teals with warm brass and coral accents. Careful, patient, illustrative.
Scene: deep under clear tropical water. A lone diver in an old brass helmet and canvas suit stands on a sandy seabed among tall swaying kelp. Overhead, filling the upper half of the frame, a blue whale glides past, enormous, its belly pleats lit by shafts of sunlight from the surface far above.
Motion: kelp sways; sun shafts ripple; bubbles rise from the helmet in a repeating stream; small fish turn; the whale's pectoral fin moves slightly.

### 03-the-iceberg (autochrome, early colour photograph, c. 1910)
Medium: an autochrome glass-plate photograph: soft, dreamy, low-contrast colour built from a fine visible grain of tiny red-orange, green and violet starch specks; muted pastel greens, dusty rose and pale blue; slightly soft focus that falls off towards the edges; warm vignetting; faint plate blemishes. It should feel like a real old photograph, not a painting.
Scene: a calm grey-green polar sea in pale morning fog. A colossal iceberg with a cathedral-like arch through its middle rises from the water, its walls fluted and pale blue in the shadows. A lone rower in a small wooden boat sits on the water below the arch, oars raised.
Motion: gentle swell and reflections; fog drifts slowly through the arch; drips fall from the arch's edge; the boat bobs; a few seabirds wheel. The emulsion grain stays locked to the plate.

### 04-the-monolith (European ligne-claire comic panel)
Medium: a clean-line bande dessinée panel: uniform, confident black outlines of even weight, flat areas of colour with no hatching, very few soft gradients (sky only), a bright clear palette of sky blue, sand, white and pink-orange, meticulous detail in the architecture, a large calm sky. Printed on smooth paper, crisp. No speech balloons, no lettering.
Scene: a vast white salt flat under a clear sky. A colossal stone monolith floats above the horizon, carved with terraces and tiny windows, with long waterfalls pouring off its edges and dissolving into mist before they reach the ground. In the foreground, a lone rider sits on a tall long-legged bird, looking up at it.
Motion: the waterfalls flow and their mist trails drift; the monolith bobs very slowly; the bird shifts its weight and its plumes stir; the rider's scarf ripples; small clouds drift.

### 05-the-sleeper (Neo-Impressionist pointillism)
Medium: a pointillist oil painting: the whole image built from small separate dabs of pure colour laid side by side (complementary pairs vibrating: orange against blue, violet against yellow), visible canvas weave, a luminous, shimmering, hot summer light, careful stillness. The dots are painted strokes with slight variation in size and direction, not a printed screen.
Scene: a sunlit beach at midday. Half buried in the dunes lies a colossal sleeping stone head, its cheek resting on the sand, the sea glittering beyond. A lone child in a white smock stands at the water's edge near its lips, flying a small red kite.
Motion: the sea glitters and small waves wash in and out; the kite dips and tugs on its string; dune grass sways; a few gulls hover. The dabs stay locked to the canvas (moving things are repainted with their own dabs, never a sliding pattern).

### 06-the-serpent (Delft blue tin-glaze tile panel)
Medium: a large panel of hand-painted Delft tiles: cobalt blue on milky white tin glaze, painted with loose confident brushwork in washes and fine lines, a visible grid of square tiles with grout lines and slightly uneven edges, glaze sheen, fine crackle in the glaze, slight blur where the blue bled into the glaze. One colour only, in many tones.
Scene: a flat coastal landscape with a long dyke, a row of windmills and a tiny village church. Out at sea, colossal coils of a sea serpent arch out of the water, taller than the windmills, its head raised high and calm. On top of the dyke, a lone figure in a wide hat stands looking out at it.
Motion: the windmill sails turn; waves roll; the serpent's coils rise and settle slightly; gulls wheel. The tile grid, crackle and glaze stay locked.
