# 01 - The Dam (Art Deco stone-lithograph travel poster)

## Technique
- Pure numpy/Pillow vector compositing (`render.py`, geometry in `geom.py`). Every shape is an
  anti-aliased polygon or disc (4-8x supersampled masks) filled with a flat ink or a smooth
  airbrushed gradient, from a restrained palette of 5 inks on cream paper: deep teal, teal, slate,
  burnt orange, gold, plus cream.
- The dam is a real 3D model: a curved arch face with battered profile and 30 protruding
  buttress ribs, projected through a low, side-on, upward-tilted camera, so the fluting, crest
  curve and towers foreshorten correctly. Rib faces are classified lit / front / shade and filled
  with screen-space airbrush gradients plus one big diagonal light sweep across the whole face.
- Canyon walls are stacks of tall "prows": jagged ledge-notched edges, a lit canyon face and a
  turned shadow face, interrupted tilted strata with sunlit lips, fracture lines.
- Spillway plumes are cut-stencil Deco billows: lobes painted in three passes (shadow, mid,
  light cap, each clipped to its lobe), then thin scallop lines only where a nearer lobe overlaps
  one behind it.
- Print simulation, locked to the paper: litho stone grain that modulates ink density (strongest
  in mid-tone airbrush areas), paper fibre and mottling, edge yellowing, fold creases in thirds and
  half, rare ink-loss specks, and a hand-trimmed cream margin.
- Loop: rays breathe (sinusoids per ray + reach), plume lobes are streams that advance exactly
  2 spacings per loop (lobe shape is a function of position only, so the stream repeats),
  base lobes orbit/breathe, mist puffs fade in and out on staggered phases, river foam rows are a
  repeating stream, birds circle once with three wingbeats, the engineer's coat hem stirs.

## Critique rounds on the still
1. First pass: walls read as skyscrapers with scaffolding, plumes as a stack of eggs, sky muddy
   olive, the dam too small and its crest nearly flat; grain and white specks read as digital noise.
   -> moved the camera closer and lower (stronger crest curve, dam fills more), rebuilt sky as
   teal top / gold-cream halo, cut grain in darks, rare ink loss, added the paper margin.
2. Walls became faceted crystal ribbons (looked like a twisted column); jets were croquet-hoop
   arches with road-marking dashes; far "ridges" looked like buildings; corbel band read as a
   piano keyboard; rock shadows went mauve.
   -> plumes redesigned as billowing spray columns from the gate mouths with a churning base bank;
   low, pale mesas; subtler corbels; shadows pushed to teal.
3. Plumes like cauliflowers with ghostly alpha-faded tops; the wall a stack of boxes.
   -> lobes grow, stall and sink back behind newer lobes (no alpha fades); walls rebuilt as
   receding prows with notched ledges, interrupted strata, darker turned faces.
4. Sun had no disc and the figure didn't anchor the composition; plumes too tall; strata too
   regular; foreground rock muddy; birds invisible.
   -> crisp sun disc risen half above the crest with the engineer silhouetted on it (focal point of
   the rays); plumes lowered; fewer, tilted strata; teal foreground; gold rims on the right wall;
   river foam now drifts toward the viewer; larger gull silhouettes.
5. Plume interiors full of little dark "claws" -> multi-pass stencil shading plus visibility-tested
   scallop lines; new lobes grow from small instead of fading in.

## Render time
~2.9 s per frame per worker; 60 frames in ~2 min with 2 niced workers (static layers ~4 s).

## Known weaknesses
- Rock walls are convincing as poster stylisation but still a little regular (prow edges are
  similar in rhythm); the far-left dark strip is a bit empty.
- The far-right wall and upper-right prows are flatter and less designed than the lit left wall.
- Litho grain is a statistical stipple; it lacks the coarser, crayon-like character a real stone
  shows in some airbrushed passages. No plate misregistration is simulated.
- Mist puffs are soft gaussian blobs; at full size they are slightly generic.
- The dam's lower third is mostly hidden by spray, so the gates themselves are not visible.
