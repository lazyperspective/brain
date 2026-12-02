# The Code Is the Picture

A 2.5 s film whose every frame is made of its own source code. The listing of `codepic.py` sits in a dark editor, and its characters recolour, change weight and drift until, at a distance, they form a humpback whale swimming up toward the light. The whale's tail beats, its fin sculls and bubbles rise.

- `codepic.mp4`: 1080×1350, 30 fps, 2.5 s, H.264 CRF 16, no audio.
- `codepic.png`: best still, with the whale formed and the tail up.
- `codepic.py`: the program and the picture. Run `python codepic.py` to write the mp4, or `python codepic.py 1.6 2.0` to write stills (set `OUT=dir`).

## How it works
- **Reads itself.** `SRC = open(__file__).read()`. Python's own `tokenize` classifies every character (keyword, string, number, name, operator, comment, builtin, def-name) for syntax colours in a quiet night theme.
- **Layout.** JetBrains Mono at 13 px with a 16 px line height gives 84 lines × 131 columns, plus a dim line-number gutter. About 6,800 visible glyphs.
- **Glyph atlas.** Each glyph is rendered once per weight (ExtraLight / Regular / Bold / ExtraBold / Italic) at 2×. Frames are composited at 2× and box-downsampled, so text stays crisp while it moves in half-pixel steps.
- **The whale.** It is not an image. It is `whale(px, py, t)`, an analytic field evaluated at each glyph's centre:
  - a body built from top and bottom thickness profiles around a centreline, with a travelling wave that grows toward the tail
  - flukes pitched by the local slope of the wave
  - a long, knobbed pectoral fin
  - countershading (steel back, pale belly), a cyan rim light, throat grooves (alternate text lines dimmed), the eye and the mouth line

  The field returns inside/light values. These set each glyph's colour (80% image palette, 20% its syntax hue), its brightness and its font weight, and nudge it up to 5 px so text lines inside the body bend with it.
- **The sea.** Characters outside the whale are dimmer and lighter-weight in deep teal, with moving bands for god rays. Bubbles rising from the mouth are rings of brightened characters. A 1.2 px refraction wobble is applied in the image phase.
- **Timeline:**
  - 0–0.3 s: a plain editor with a current-line bar and a blinking caret on line 7.
  - About 0.3–1.2 s: each character lifts, swirls up to 7 px and settles, switching colour and weight as it passes halfway. The change ripples outward from the whale's centre with per-character jitter.
  - After that the whale swims (moving left about 44 px/s) and its tail beats at 0.72 Hz.
- **Glow.** A three-radius bloom of the brightest glyphs, computed at 1/6 resolution.
- **Margin essay.** Raw code is ragged, mostly indentation and short lines, so it left holes in the whale. The right-hand side of the source carries a margin essay written as comments. It explains, in the file itself, what the file is doing. It was woven in once at build time. It is part of the source the program reads, not something added at runtime.
- **Self-reference.** `whale()` is placed near the top of the file, so the brightest text in the whale is mostly the whale's own maths: the profiles, the tail wave, the groove term.

## What's great
- The "how?" moment: at thumbnail or arm's length it is clearly a humpback with its long white pectoral fin. Up close, every bright glyph is readable code, and the code you read *inside* the whale is the code that draws the whale.
- The drift-and-settle transition reads as the text deciding to become something.
- The tail beat is visible between frames, as fluke-up and fluke-down positions.

## What's weak
- **Holes in the silhouette:** gaps from indentation and short lines remain, most visibly on the rear body and the flukes. The flukes read as a sparse cluster of bright words rather than a crisp crescent.
- **The essay is a workaround for density.** Honest, but it is a choice I made for the picture.
- **Thin countershading:** the whale's palette is mostly near-white, and the steel-blue back is subtle.
- **Little motion:** the head barely moves, the travel is slow, and only one tail-beat cycle fits in the swim section. More travel would sell "swimming" better.
- **Only half the file is on screen.** The source is longer than 84 lines, so the screen shows the top half. The tokenizer, layout, atlas and frame loop below are not on screen.
- **No music or sound.**
- **Rendering cost:** about 75 frames × 1–2 s of Python compositing.
