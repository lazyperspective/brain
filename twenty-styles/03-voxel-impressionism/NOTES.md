# 03 — Voxel Impressionism: "The Sleeping Harbour"

A harbour city on terraced cliffs, built on the shell of a giant sleeping sea turtle, at golden hour. Seen at the classic
city-builder angle (orthographic, 30° elevation, 45° azimuth). The turtle's head rests in the water at the harbour mouth with its eye closed,
and a tiny figure in red with a lantern stands on its head. A fleet of red-sailed fishing boats glides home past its nose and into
a sea-gate arch cut into the shell cliff.

## Technique
- `scene.py` builds a 300×300×112 voxel world (about 0.72M solid voxels) with numpy. The parts are an elliptical shell dome cut into six terraces,
  hawksbill-tortoiseshell scutes on the rim cliff, masonry retaining walls, about 150 houses with gabled or flat roofs and lit windows,
  copper-roofed towers, windmills, orchards with fruit, cypresses, a quay market with striped awnings, piers, a carved sea-gate tunnel,
  a beacon on the flipper mole, and an SDF-sculpted head, neck and four flippers with Voronoi plates that have pale borders. Every voxel gets an
  impressionist colour jitter (value, warm/cool and green/magenta shifts, plus occasional complementary "broken" accents).
- `kernels.py` (numba) is a two-level DDA voxel ray caster. The static pass runs once, at 2×2 supersampling. It traces sun shadows with a
  jittered sun for soft edges, Minecraft-style vertex AO and 6 sky-visibility rays, a reflection ray and a refracted underwater ray
  per water pixel, and a smoothed normal (from a blurred occupancy field) blended with the face normal, so curved walls and skin light
  as forms and not as stripes. Brushwork inside each face: per-face and 2×2-dab hue shifts at near-constant luminance, a soft
  directional stroke, and a darker block seam. Light is a hot gold sun against a violet-blue sky in the shadows.
- The water is a flat plane quantized into voxel tiles. Each tile samples the cached reflection and underwater buffers at a
  wave-perturbed offset, so reflections break into painted dabs. It also has its own tint, looping waves, glitter on a sun path,
  breathing shore foam, boat V-wakes and ripple rings from the turtle's nostrils.
- `life.py` holds the moving parts. Each is a small voxel model traced per frame with a float origin, 2×2 supersampled, and it casts
  shadows and reflections. Models: the fishing fleet (rebuilt for 32 headings), docked ships and boats that bob, windmill sails
  re-voxelized each frame, and carts on three ring roads. Chimney smoke is semi-transparent cubes. Gulls and a distant skein of birds
  are 2D strokes. Bloom, ACES tonemap.
- Seamless loop: every motion is a function of phase t/T. The boats move one slot spacing per loop, the carts one slot per loop, the sails
  turn 90° (four identical blades), and the waves, glitter, foam, smoke, gulls and ripples all use integer cycle counts.

## Critique rounds (full-size stills in work/)
1. **r1:** the sea was grey (too much fog, neutral sky reflection), and the head read as a log. The city looked like a clean
   MagicaVoxel render, not a painting. The shell rim had vertical stripes like barrels, and the retaining walls looked fluted. → Reworked the fog curve,
   gave the sky reflection a teal-to-gold gradient, and made the water clearer with less absorption.
2. **r2:** the brushwork was too timid, the shadows were warm and brown, and there was low contrast. → Added hue-shift broken colour per face and per dab,
   a stronger sun, cool violet-blue sky ambient, tortoiseshell scutes with radiating streaks, and masonry with horizontal courses.
3. **r3–r7:** the head stayed unreadable. First it was a sausage, then a foreshortened bun, then its visible side faced away from the
   sun, so the eye drowned in shadow and voxel noise. I worked out which face orientations this sun can light, then laid the head across the
   harbour mouth with its lit flank to camera. I gave it a beak, mouth line, closed eye and plate pattern, and added smoothed normals.
   Raised all four flippers to the surface so the turtle silhouette reads from afar. Replaced the orange-over-teal haze (which turned muddy grey)
   with gold → pale cream → aqua.
4. **r8–r10 (with life):** the windmill sails were oversized brown lattices that read as dead trees, the boat sails were edge-on, the gulls
   were thick scribbles, the smoke was too faint, and the figure was invisible. → Smaller white sails, lugsails set at 58° with a gold sun emblem,
   thin gull strokes, bigger lilac smoke, and a 4-voxel red figure with a lantern. Bolder head plates (dark olive with pale gold borders)
   and a larger lidded eye.

Folded in from the user's references: a strong single silhouette surrounded by calm sea, a limited palette (gold light, teal sea,
terracotta accent), dense tactile marks up close, and a tiny warm figure and light.

## Render
See the end of this file for timing.
