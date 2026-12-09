# 05 – The Sleeper (Neo-Impressionist pointillism)

## Technique
- `scene.py` builds a smooth full-resolution "painter's intent" image in linear RGB: a gradient sky with a
  procedurally built cumulus, a perspective sea, dunes shaded from an abstract height field, and the colossal
  head. The head is a closed lens-shaped surface with sculpted facial relief (brow, closed lids, nose, lips, chin,
  stylised hair). It is ray-cast per pixel (numba), and its self-shadows are ray-marched in object space. It is
  lit by a high summer sun, blue-violet sky light and a warm bounce from the sand.
- `paint.py` repaints that image as a Seurat-style canvas: a primed canvas with a woven height field, an
  underlayer of broad criss-cross strokes, then ~56k separate dots on jittered grids (plus ~17k underlayer strokes). The dabs come in three
  sizes, with finer dabs on the face and the child. Each dab has an irregular edge, bristle ridges, impasto
  height, and a dry edge that skips the valleys of the weave.
- Divisionist colour: every dab is ONE pure pigment (lemon, cadmium, orange, vermilion, rose, cobalt violet,
  violet, ultramarine, cobalt, cerulean, viridian, emerald, yellow-green) mixed only with white. Per dab, fixed
  random numbers pick between the two pigments bracketing the target hue. A share of complementary dabs is
  then added, sized so that the expected optical mix equals the target colour. Pigments too light for the
  target value are penalised, so darks are made of ultramarine, violet and madder, never of browned yellow.
  Seurat's "irradiation" halo is an unsharp mask on lightness before division.
- The final pass lights the paint relief and the weave from the upper left, with a faint oil specular.
- Motion (`sprites.py`, `render.py`): canvas dabs never move. In the sea and swash the dabs keep their
  places but take a new colour each frame from a periodic sea (travelling swell rows, two foam lines that walk in
  half a loop apart, a sheet of water washing up over the child's feet). Glitter is per-dab flashes on fixed
  integer-frequency rhythms. The kite (with its swinging tail), its string, the gulls, the dune grass blades and
  the child are separate dab sets that move with their objects. All motion is a sum of integer-frequency sines
  over 2 s, so frame 60 = frame 0.

## Critique rounds (still)
1. First dab render: the sea was painted over the top of the head, and the swash buried the child. The sand was
   lemon-yellow confetti, darks were muddy browns (darkened yellow pigment), and the sky had too many loud orange
   complements. Fixes: the sea mask now excludes the head, the child became her own sprite, and the colour
   division was rebalanced (exact optical-mean balance, greyed main dabs, a lightness-reach penalty, softer
   complements).
2. The head read as a yellow potato: the face was illegible, the nose's cast shadow looked like an open
   mouth, and the lower 40% of the frame was empty sand. Fixes: cooler, paler stone; violet sky-light in the
   shadows; a larger head lower in the frame; sand hue drift between rose and cool cream; grass rebuilt as
   deliberate clumps. Gulls moved over the sea, where they read.
3. The face was still weak, the grass dabs were drawn mirrored (fern-like chevrons) and the child was too small.
   Fixes: a more side-on sun, deeper eye sockets and larger lids, a lower and softer-shadowed nose, the child at
   1.22x scale with a reflection in the wet sand, gulls seen from below against the sky, and the head moved
   right to give the child room.
4. The sky was a monotonous field of dots and the canvas weave was invisible. Fixes: a summer cumulus with
   gold-lit tops and a lavender base; stronger weave relief; grass as chains of separate strokes; fewer
   complements in deep darks. Then a stronger swash after checking two phases side by side.

## Render time
Static scene ~33 s (head ray-cast, shadows, noise), then ~4.2 s per frame; 60 frames in ~135 s wall time
on 2 niced workers. Total under 3 minutes.

## Known weaknesses
- The nose's cast shadow is still a fairly hard dark violet wedge and draws a lot of attention.
- The dots are uniform in size and quite large, nearer Signac than late Seurat. At phone size the sky can read
  as even confetti rather than a modulated atmosphere.
- The grass blades are chains of similar oval dabs; close up they look beaded rather than brushed.
- The swash and foam are subtle at phone size; the wash reads mostly as a colour change at the waterline.
- The kite's tail bows are tiny and barely visible.
