# 08 digital mosaic impressionism: "The Turning Field"

A sunflower field at the height of summer, built entirely from tesserae. A huge
sunflower-like sun (a phyllotaxis core with parastichy spirals, iris rings and a
corona of gold petal rays) arcs from a gold sunrise on the left to a rose sunset
on the right. Every sunflower turns its head to follow it, and a tiny woman in a
red dress and straw hat stands on the path watching. The wonder is that the light
is laid tile by tile: as the glow moves, sky and field tesserae flip edge-on and
turn over to their next colour, so the day changes one tile at a time.

## Technique
- Python + numpy + numba, no assets. `mlib.py` holds the tile rasteriser and the
  layout engine. `scene.py` holds the scene. `render.py` pipes frames to ffmpeg.
- **Opus vermiculatum layout:** a distance field from the form edges (horizon,
  hills, path edges, wind curves, swirl motifs, cloud and leaf outlines) is traced
  along its level sets. Tiles are dropped at jittered arc-length spacing, oriented
  to the contour, and a gap-fill pass plugs the holes.
- **Two kinds of layout:** fixed layouts for the sky and far field, whose tiles never
  move and only change colour. Attached layouts for the sun (rings), clouds (contour
  rows), the figure, and ~190 sunflowers: 3D heads with phyllotaxis disks, petal
  tiles in rows along each petal, sepals, a back, stems, and leaves with contour rows.
  These tiles are transformed in 3D and projected, so the heads really turn.
- **Rasteriser:** convex quads with rounded corners, AA coverage, a grout bed per
  layer plus a grout border per tile, a per-tile random tilt, edge bevels, a raking
  directional light from the sun's side and a point light at the sun, with
  specular glints (gold tiles glint hardest). Bloom, vignette and a soft shoulder
  run in post.
- **Broken colour:** per-tile hue, saturation and value jitter in YIQ, plus rare
  analogous accent tiles. Sky gradients and the sun's glow are *optically mixed*:
  tiles are set as pure teal or pure gold, with probability following the
  gradient, instead of being averaged to grey.
- **Tile flips:** fixed tiles hold a quantised time-of-day colour. When the next
  step differs noticeably, the tile flips: it narrows edge-on, shows grout,
  glints at the quarter turns and lands on the new colour. Flips therefore follow
  the moving glow and the horizon colour change.
- **Timing:** progress is eased and holds from frame 138. Frames 138–149 are a calm
  evening hold with only cloud drift and gentle sway. The piece is not a loop,
  because the sun travels from sunrise to sunset.

## Critique rounds (on full-size stills and crops)
1. Black holes everywhere in the sky (30% of tiles mid-flip, near-black grout).
   Disc-shaped swirl features made grey bullseyes, the sun was pale, clouds were
   grey bricks, stems a bright green comb, and accents put candy pink and green in
   the petals. Fix: shorter flips, fewer swirls, a saturated teal/gold palette,
   a bolder sun, darker stems, more and larger leaves, smaller accent hue rotation.
2. Sky near the sun turned olive-grey (teal averaged with gold) and the sun's rays
   were invisible. Fix: optical mixing of pure tiles, teal halo tiles so the gold
   rays read, lighter warm grout, warm dithered clouds.
3. Gold confetti spread across the whole sky, the hills read as water, and a
   bottom-centre head blocked the path. Fix: a tighter glow dither, violet hills,
   that head removed so the path leads in from the bottom edge.
4. The evening was muddy and dark. Turned to the right, heads went edge-on (yaw was
   in world space). Fix: a luminous rose evening palette, yaw relative to the line
   of sight, teal-green evening leaves.
5. Camouflage-spotted clouds and dead black foliage gaps. Fix: sharper lit/shadow
   transitions, brighter foliage, sunflower parastichy spirals in the sun's core.
6. The sun passed behind a cloud mid-arc. Fix: clouds moved off the sun's arch.
7. Motion check: flips fired uniformly over the whole sky (static noise).
   Fix: only tiles whose colour really changes play a flip. Foreground leaves had
   30 px "crazy paving" tiles. Fix: leaf templates chosen by projected size, so
   tile size is consistent.

## Render
About 2.5 s per frame on one niced worker. The full clip took 377 s (6.3 min),
including the 1080x1920 H.264 encode.

## Honest weaknesses
- The far field just below the horizon is coarse, noisy pixel texture more than
  readable heads. The mid-field heads all share one design and repeat.
- Stems are straight tile columns and the leaves are simple ovals with contour
  rows. Neither has the drawn elegance of a master mosaicist's andamento.
- The vermiculatum tracer leaves occasional seams and small irregular gaps where
  rows meet, and some sky rows look generic rather than designed.
- Physically the flowers face the viewer while the sun is in front of them (a
  painterly cheat). The flips are fast (about 3 frames) and read as glitter, not as
  deliberate tile turns.
