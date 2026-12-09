# 02 - The Diver (coloured pencil on mid-blue toned paper)

## Technique
- Python/numpy/numba pencil simulation (`pencil.py`, scene in `render.py`). The paper is a flat
  mid-blue with a two-scale tooth field. Each pencil pass is a pressure map (0..1) turned into
  pigment coverage by `deposit()`: light pressure leaves a broken film on the tooth peaks and in
  stroke cores, heavy pressure fills the tooth, and a `burnish` term flattens the texture into
  waxy, smooth colour (helmet, throat, surface glow).
- Strokes are a directional field per region: line-integral convolution of noise along an angle
  field (finite grainy strokes), blended with quasi-parallel hatching lines broken into strokes of
  varying pressure. Large passages are built from several overlapping passes in different
  directions, as an artist layers.
- Palette is ~17 real-ish pencil colours (indigo, Prussian, blue-grey, teal, aqua, sky, white,
  cream, sand, ochre, brass, burnt umber, coral, olive, sepia), always laid in order dark to light
  with white pencil last for highlights.
- Whale: built in its own body frame (snout-to-tail x, back-to-belly y) with a depth profile,
  throat bulge, mouth line, eye, 19 ventral pleats (dark grooves with pale ridges that brighten
  where the sun shafts cross), mottling dabs, dorsal fin, flukes running off the frame, and a
  pale-bellied flipper on its own layer.
- Kelp: giant-kelp stipes with long ruffled ribbon blades and gas bladders, three depth planes
  (hazy blue far, olive-gold mid, dark front framing strands), each drawn at rest as a sprite.
- Diver: Mark V brass helmet (burnished, white specular), faceplate with guard bars, corselet
  bolts, creased canvas suit with per-limb form shading and aqua rim light, lead boots, air hose.
- Motion (loop-exact): kelp sprites are row-warped by a sway that grows up the stipe (strokes
  move with the kelp); sun shafts sway and ripple (travelling sine in time over a static stroke
  field, so texture stays on the paper); two bubble streams advance exactly two spacings per loop;
  fish turn about and back (sprite scaled through edge-on); the flipper sculls ±4.5° about its
  root; the whale bobs 2 px.

## Critique rounds on the still
1. First pass read as a children's-book digital painting: coarse "rain" streaks, a flat
   navy canoe for a whale with no flukes (lost in the vignette), kelp like wheat, a toy diver,
   a dark scribbled seabed band. -> new stroke model (hatching + LIC), softer deposit curve.
2. Hatching produced fingerprint moire where the angle field varied -> hatch phase uses the mean
   angle; kelp rebuilt as long ribbons; diver form shading; lighter seabed horizon.
3. Whale still a plank/surfboard seen from below -> redesigned as a 3/4-from-below profile
   (mouth line, eye, throat pleats, dorsal fin, flukes), larger, running off the frame so it reads
   as too big to fit.
4. Upper water a field of white "snow" speckle -> multi-pass layering, lower tooth contrast for
   glows, burnished white near the surface, darker whale so it silhouettes against the light,
   shafts with brighter cores.
5. Diver stubby, helmet too small, side port read as a second eye; flipper a dark blade; rocks
   flat ellipses -> re-proportioned diver with bigger helmet and faceplate, pale-bellied flipper,
   lit domed boulders with cast shadows, starfish and shells.

## Render time
Textures ~45 s once (cached during the run), static layers ~50 s per worker, then ~2.3 s per
frame; 60 frames in ~2.2 min with 2 niced workers.

## Known weaknesses
- At reduced size the light passes still read slightly "speckly"; a real finished drawing would
  be more densely layered and blended in the water.
- Mid-depth kelp strands are similar to each other; blades are a little regular.
- The diver is stiff and frontal (body facing out while the helmet looks up-right); the suit is
  simplified, with few seams and no lacing or knee pads.
- Whale mottling and the far back edge are understated; the body lacks the subtle muscle and
  skin rendering a patient illustrator would add.
- No graphite/undertone or erasure marks; edges trail off with a simple stroke-noise vignette.
