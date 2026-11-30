# New Forms: prototype brief

Six prototypes, 2–3 s each. These are concepts where the rules of reality or the medium change, not a new drawing style. The user has seen a lot of polished work (paper pop-ups, tilt-shift miniatures, cross-stitch pixel art) and wants something genuinely different. Each prototype must make someone stop scrolling and think "how?". Polished and beautiful, not a tech demo.

## Rules
- Work only inside `/home/user/brain/new-forms/<your-folder>/`. Read nothing outside `new-forms/`, and do not use git.
- Machine: 4 cores, no GPU, and other agents are rendering at the same time, so use `nice`. Pipe frames straight into ffmpeg; never keep PNG sequences on disk.
- Tools: Python (numpy, scipy, PIL) and ffmpeg. Playwright + Chromium are pre-installed (`require('playwright')`, `chromium.launch()`, software WebGL only; do not install Playwright). three.js is available from npm if needed; install it locally in your folder.
- Format:
  - 1080×1350 (4:5 portrait, made for the X feed), 30 fps, 2–3 s.
  - H.264 CRF 16, yuv420p, `-movflags +faststart`.
  - No text overlays. Audio only where the concept needs it.

## Process
1. Prototype the key frame as a still first.
2. Look at it critically. Is it striking? Does the concept read without explanation? Iterate.
3. Render. Check a strip of frames from the encoded file.

## Output
- `<folder>/<name>.mp4`
- `<folder>/<name>.png`, the best still
- A short `<folder>/NOTES.md`

## Hand back
For each prototype: the paths, how it works, what's great, and an honest list of what's weak.
