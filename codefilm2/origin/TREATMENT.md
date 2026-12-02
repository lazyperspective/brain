# SOURCE: treatment

A 40-second film in which every pixel is a character of the film's own source code. Nothing else is ever drawn: no sprites, no image files, no shapes. The source text alone is recoloured, re-weighted, moved and lit until it becomes an ocean, animals, pure abstraction and a cathedral light show, and then it folds back into the editor it came from. Up close, every bright glyph is still real, readable code from this program. From arm's length it is a breathtaking film.

The prototype that won the user over is in `prototype_codepic.py` and `prototype_NOTES.md`: a 2.5 s humpback made of its own code. Read both. We keep its exact idea and DNA (a night editor theme, JetBrains Mono, syntax colours, weight as a brush, glyphs drifting to new homes) and push it as far as it will go.

## Non-negotiables
- **Self-reference is real.** The program reads its own source files at runtime, and those characters are the only material. The text on screen is the film's real source; when it needs more text than one file has, use the whole codebase (all modules). Margin essays written as comments are allowed if they are honest and about the film.
- **No holes.** The prototype's weakness was ragged code leaving gaps in silhouettes. Solve it properly:
  - a denser layout (smaller font with supersampling, and more lines)
  - glyphs that are free particles, able to leave their line and fill a silhouette
  - a full-screen glyph field, so every form is solid and crisp-edged
- **Real depth.** Glyphs can live in 3D: perspective size, depth-of-field blur, atmospheric fade, parallax. The camera can push, pull and orbit. Zooming in should reveal that a whale's eye or a cathedral rose window is legible code.
- **Continuity.** The film is one continuous material. There are no hard cuts between scenes. Every transition is the glyphs themselves flying, pouring, scattering and re-forming (a murmuration of characters, a dissolve-by-wind, a shatter-and-reassemble), choreographed and timed to the music.
- **Premium.** Bloom and glow on bright glyphs, rich colour, considered composition, confident motion, crisp anti-aliased text. No noise, no mush and no "tech demo" moments. Every frame should hold up as a still.
- **Format:** 1080×1350 (4:5) at 30 fps, about 40 s, with an original score. H.264 CRF 16, yuv420p, AAC 320k, −14 LUFS integrated, true peak ≤ −1 dBTP.
- **Loop.** The last frame is the first frame.

## The film
1. **0–3 s · THE EDITOR (hook).** A night editor full of this program's code. The caret types the final line, `run()`, and Enter is struck on the beat. At 0.5 s every character lifts off the page in a ripple from the caret: a breath-taking hook, with the text going weightless.
2. **3–10 s · THE DEEP.** The characters rain down and become an ocean. Lines of code bend into rolling swell, sunbeams are shafts of brighter glyphs, and plankton and bubbles drift by.
   - A humpback made of code glides through, far bigger and more solid than the prototype: countershaded, its pectoral fin sculling, its tail beating.
   - A manta ray banks past in the foreground, and a bait ball of thousands of single-glyph fish swirls and splits around the whale.
   - The camera pushes into the whale's eye until we can read the code inside it, then pulls out as the whale breaches upward.
3. **10–17 s · THE MENAGERIE.** The breach splash scatters into a murmuration of character-birds. The murmuration morphs on the beat through a chain of animals, each formed from the same glyphs and each moving:
   - a galloping horse
   - a leaping tiger
   - a hummingbird hovering at a flower
   - koi circling
   - a stag lifting its head, with antlers that grow like branching code

   Every morph is a single fluid flight of characters.
4. **17–23 s · ABSTRACTION (the drop).** The stag's antlers fracture into pure kinetic abstraction on the beat drop:
   - a flow field of syntax colour
   - a rotating 3D sphere of code that turns inside out
   - a tunnel of concentric rings of text the camera flies through
   - interference waves
   - a sacred-geometry mandala that blooms with the music

   This is the most purely musical and hypnotic section.
5. **23–36 s · THE CATHEDRAL (the hero).** The tunnel opens onto a night square. A towering Gothic cathedral, inspired by Vienna's great cathedral, stands built entirely of code glyphs. It has:
   - one soaring openwork spire
   - a steep roof with a bold zig-zag tile pattern
   - a rose window, pointed arches, pinnacles and buttresses
   - a dim crowd in the foreground, with a few raised phone screens glowing

   A projection-mapping light show plays ON the facade, the way the great European cathedral shows do:
   - scanning light lines trace every arch
   - the "stones" seem to fall out of the wall and rebuild
   - the rose window spins into a kaleidoscope
   - stained-glass colour floods each window
   - colour waves climb the spire
   - the building appears to breathe and turn transparent, revealing an interior of vaulted light
   - a finale of the whole facade bursting into colour with the music, with the crowd lit in its glow

   Push the camera here: a slow crane up the spire and a push into the rose window.
6. **36–40 s · RETURN (loop).** Every glyph lifts off the cathedral and streams home, like a reverse murmuration, landing back in its exact line and column in the editor. The caret blinks. The final frame equals frame 0.

## Score (original, synthesised in code)
- **The editor:** key clicks, then a single bell on Enter.
- **The deep:** a warm underwater pad, whale song and soft bubbles.
- **The menagerie:** a rhythmic plucked arpeggio, with a sound on every animal morph.
- **Abstraction:** a beat drop with pulses that drive the visuals.
- **The cathedral:** a pipe organ fused with synth bass and choir, building to a big finale.
- **Return:** it resolves back to key clicks.

All visual events are locked to beats. 120 BPM, so a bar is 2 s.
