# GUST prototypes: shared brief

We are prototyping the four hardest shots of the film in `../SCRIPT.md`. Read the script first.

The style test is the bar to beat:
- render: `../out/sky_grin.mp4` and `../out/sky_grin.png`
- source: `../src/` (`engine.js` for brush/cel tools, `sky.js`, `kid.js`, `main.js`, `render.js`)
- style references: `../ref/ref_anime.jpg` and `../ref/ref_comic.jpg`. Match the STYLE only, never their characters.

## Rules
- Work only inside `/home/user/brain/sky-grin/`, and write only inside your own folder `protos/<shot>/`.
- `../src/` is shared and read-only. Import from it, or copy a file into your folder and modify the copy.
- Do not read or touch other prototype folders. No git. Read nothing outside `sky-grin/`.
- Playwright + Chromium are pre-installed (`require('playwright')`, `chromium.launch()`); do not install them. Pipe frames straight into ffmpeg, never as PNG sequences. 4 cores, no GPU, and 3 other agents are rendering at the same time, so use `nice`.

## Format (the film's final format)
- 1080×1920 vertical, 24 fps.
- Draw on twos: each drawing is held 2 frames, with fresh line boil on every new drawing.
- 2.5–3 s long. Loop is not required.
- H.264 CRF 16, yuv420p.

## Look
- hand-inked brush lines with taper, pressure and weight on the shadow side, plus overshoots and boil
- flat cel colour with one crisp shadow tone per colour
- paper grain
- smear frames and speed lines on fast motion
- the kid stays on-model with `../src/kid.js`: messy brown hair, red knitted scarf, white tee, mustard shorts, big toothy grin; eyes squeezed shut unless your shot says otherwise
- the wind is visible: laughs come out as hand-inked cream ribbons with a gold edge

## Process
1. Design key frames as stills first.
2. Look at them and compare side by side with the style test and the references. Iterate until the shot is breathtaking: real scale, depth, composition and appeal, not clip-art.
3. Then animate, check a frame strip, and render.

## Output
- `protos/<shot>/<shot>.mp4`
- `protos/<shot>/<shot>.png`, the best still

## Hand back
A short report: paths, what's great, and an honest list of what's weak.
