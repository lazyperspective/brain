# Spectrogram Film

A 3 s piece of sound whose spectrogram draws a gull in flight, then a city skyline with a rising sun. The film shows that spectrogram being drawn live as the sound plays.

- `spectrogram.mp4`: 1080×1350, 30 fps, 3.0 s, H.264 CRF 16, AAC 192k mono 48 kHz. Measured at −16.0 LUFS integrated, about −2.7 dBFS peak.
- `spectrogram.png`: the last frame (skyline and sun complete).
- `target.png`: the design, drawn straight from the primitives (3 s × 450 px/s, log-frequency rows).
- `real.png`: the same 3 s computed from the real audio, at the same scale, for comparison.
- `audio.wav`: the loudness-normalised soundtrack (float32).

## How it works
- `design.py` defines every sound as a primitive in display coordinates: x is time at 450 px/s, y is a log-frequency row from G4 (392 Hz) to G8 (6.3 kHz), 28 px per semitone.
  - **Gull:** a gliding leading-edge chirp, plus three parallel chirps a pentatonic interval below it that end at staggered points like primary feathers. A soft band of noise, cut to the wing shape, fills between them.
  - **Buildings:** each wall is one very fast pitch sweep. Each roof is a held pentatonic tone. The windows are short pentatonic notes with soft attacks.
  - **Sun:** three concentric rings, each a pair of glides with the arcs hidden behind the towers left out. The rays are short chirps, and the stars are quiet high glints.
  - **Pad:** a soft pad sits *below* the visible range (98–196 Hz) for warmth.
- `spectro.py synth` builds the audio by additive sine and chirp synthesis. No limiter is used, because clipping would smear the picture. The only gain change is a plain gain to −16 LUFS (measured with ffmpeg's ebur128).
- `spectro.py analyse` runs a constant-Q Gabor filterbank (one Gaussian band-pass per display row) on `audio.wav`. Each row's bandwidth is chosen so the blur is equal in x and y on screen.
- `render.py` works only from that analysis. The playhead travels right and then the page scrolls under it. Fresh ink is slightly hotter than settled ink. The colour map runs navy → indigo → magenta → coral → gold, with a three-radius bloom. It then muxes `audio.wav` into the video.
- Rebuild: `SCR=<tmp dir> python spectro.py target|synth|analyse|stills && SCR=<tmp dir> python render.py`

### Three physics problems solved along the way
- **Resolution:** the time-frequency uncertainty cell is large at low frequency. The first versions, sitting at 196 Hz and up, were mush, so the picture moved up an octave.
- **Walls:** a broadband click with a flat spectrum has a huge crest factor and/or speckle. A fast sweep is clean and quiet, but a sweep that is fast near the roof splashes energy above it. So each wall slows down as it nears its roof note. Left walls rise *into* the roof, right walls dive out of it like a kick drum. That is why the buildings have slightly rounded corners: it is the Gabor limit made visible.
- **Onsets:** every onset uses an erf (Gaussian-spectrum) envelope, so there are no spectral-splatter whiskers.

## What's great
- The display is genuine: the picture is the analysis of the audio track you hear, not the target image. `target.png` and `real.png` match closely, and the real one is arguably prettier because of the natural glow of the Gabor cells.
- The roof tones, window notes and pad are on G major pentatonic. The walls double as a kick-like pulse on a 16th-note grid.

## What's weak
- **The sound is pleasant, not beautiful.** The sun rings are continuous glides, so 2.0–2.4 s has a "whooping" siren chorus quality. The gull is a swooping whistle chord around 1.5–3 kHz.
- **Partly off-screen sound:** the warm low pad is real audio that sits off the bottom of the picture. Strictly, not every sound you hear is in the frame.
- **Imperfect shapes:**
  - The wall sweeps lean about 10 px toward the bottom.
  - Faint dotted interference appears where a window note sits right on a wall.
  - The bird's body (the V) is a little speckled from the noise fill.
- **Empty first second:** the frame is mostly empty sky for about 1 s while the gull draws. The bird is around 480 px wide, so the opening beat is less dense than the end.
- Mono audio.
