# 06 — Digital pointillism: "Dawn Ascension"

A dawn balloon festival rising out of a mist-filled river valley. The hero is a giant
glowing jellyfish balloon (a burner flame burns in its bell like a warm heart, with a
tiny basket among the oral arms). A red zig-zag balloon floats at right, a balloon is
silhouetted against the rising sun, and a lone figure with a lantern watches from the
dark foreground hill.

## Technique
- `scene.py` renders a continuous-tone linear-RGB reference each frame (numpy + numba):
  teal-to-coral dawn sky with a sun glow, paper-cut valley layers that slope into the
  valley, billowing fog banks at their feet (fbm noise), a perspective meandering river
  with ripples and sun glints, procedural balloons (bodies of revolution with gores,
  chevrons and harlequin patterns, backlit translucency, burner bursts that light the
  envelope from inside), and the jellyfish (translucent fresnel bell, canals, coral
  gonads, beaded tentacles and frilled oral arms as splatted polylines).
- `dots.py` turns it into pointillism: a fixed hexagonal lattice of ~50,000 round dots
  (7 px pitch). Each dot is ONE pure pigment from a 20-colour Neo-Impressionist palette
  (no black, no greys), picked by Knoll pattern dithering in Oklab with a 4x4 Bayer
  order, so colours mix only in the eye. Extra rules: Seurat's "irradiation" halos
  (local luminance contrast), complementary dots (crimson/vermilion) sprinkled through
  the deep teal shadows, a dark underpainting showing between dots, a slight bead relief
  on each dot, and a bloom from emissive sources (sun, flames, jellyfish, lantern).
- Dots never move: motion shows as dots changing pigment (about 2% per frame), which
  reads like the shimmer of a painted surface.

## Critique rounds (on full-size stills)
1. r1: colour chaos. Knoll with a strong error multiplier sprayed red/orange/lilac dots
   everywhere; forms dissolved; the valley was a washed lilac haze with no river; the
   jellyfish's tentacles were finer than a dot and vanished. Fix: rebuilt the valley as
   bold paper-cut layers (after the user's reference images), thicker beaded tentacles,
   bigger coral gonads, lower error multiplier and higher chroma weight, trimmed palette
   to an orange/teal harmony with one coral/rose accent.
2. r2–r3: still noisy at phone size; the river looked like a road; sky had a crimson
   cloud stripe; tiny swarm of balloons became a blob. Fix: ordered (Bayer, no jitter)
   threshold for a crisp regular dot structure, brighter ground, higher exposure,
   removed the top cloud band, spread and enlarged the distant balloons, turned the
   valley floor into a glowing fog sea that the dark hill layers rise out of.
3. r4–r6: lantern figure lost (smaller than two dots); distant balloons dull grey-green;
   horizon all one gold. Fix: bigger figure with a raised lantern and halo, warmer
   backlit translucency on balloons, a rose-coral horizon with the gold kept near the sun,
   a balloon deliberately silhouetted in the sun disc.
4. r7–r12: river too pale; middle band mushy; dark shadows flat. Fix: rippled darker
   river with sparse sun glints, lit fog edges, darker floor between fog banks, and
   complementary crimson dots scattered through the deep shadows.

## Motion
Balloons rise (nearer ones faster) and sway with slow rotation of their gores; burners
fire in bursts; the jellyfish rises, its bell pulses twice and its tentacles undulate;
fog drifts; the sun lifts and its glow spreads; river ripples move. Not a loop: the rise
eases out from 3.5 s and the clip ends on a calm hold (only the jellyfish pulse, fog and
flames still move).

## Render
See the report at the bottom.
