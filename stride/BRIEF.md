# Stride: prototype brief

Three 2–3 s prototypes inspired by the spirit of the Japanese running brand whose name stands for "Anima Sana In Corpore Sano" (a sound mind in a sound body): running, mind and body, Japanese craft, and movement lifting your mood.

**Inspired by, never branded:** no logos, no stripe marks, no brand names, no readable text anywhere. Shoes are generic, beautiful running shoes of our own design.

## Rules
- Work only inside `/home/user/brain/stride/<your-folder>/`. Read nothing outside `stride/`, and do not use git.
- Machine: 4 cores, no GPU, and several other agents are rendering at the same time, so use `nice`. Pipe frames straight into ffmpeg; never keep PNG sequences on disk.
- Tools: Python (numpy, scipy, PIL) and ffmpeg. Playwright + Chromium are pre-installed (`require('playwright')`, `chromium.launch()`, software WebGL; do not install Playwright). three.js can be installed locally from npm.
- Format:
  - 1080×1350 (4:5 portrait), 30 fps, 2–3 s.
  - H.264 CRF 16, yuv420p, `-movflags +faststart`.
  - No text.

## Quality bar
This should look like a premium sports-brand commercial frame: real depth, considered light and colour, confident motion, a single clear idea per shot. A tech demo or clip-art is not acceptable.

The runner must look like an athlete in motion:
- a believable stride cycle (contact, push-off, flight)
- arm swing
- lean
- weight

## Process
1. Make key frames as stills first.
2. Critique them honestly and iterate.
3. Animate, check a frame strip from the encoded file, then render.

## Output
- `<folder>/<name>.mp4`
- `<folder>/<name>.png`, the best still
- a short `<folder>/NOTES.md`

## Hand back
The paths, how it works, what's great, and an honest list of what's weak.
