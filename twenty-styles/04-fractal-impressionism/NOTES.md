# 04 fractal impressionism: "The Cloud That Blooms"

A tiny woman in white, with a red parasol, stands on the crest of a poppy hill. Behind her a fractal
cumulus blooms and towers over the meadow. Wind waves run through the grass, and a few torn
poppy petals tumble up toward the cloud.

## Technique (Python, numpy + numba, no assets)
- **Cloud**: a recursive billow tree (a sphereflake-like IFS). About 90 hand-placed "main" billows (the base heap,
  a side turret, a leaning tower, and seven crown lobes that unfurl like petals). Each billow spawns 4 to 7 children
  on its upper and sunlit side, at 0.30 to 0.52 of its radius, down to about 6 px. This gives roughly 14k spheres. They are
  rasterised into a z-buffer each frame. The light blends each billow's own normal with a "blob" normal of the
  whole mass, plus a screen-space self-shadow march, crevice AO from blurred depth, a thin-edge rim, sky and
  meadow bounce, and a haze toward the flat base. The colour ramp runs blue-teal shadow, lilac, rose-cream, warm cream.
- **Marks**: everything is painted with a numba stroke engine (bristle texture across the stroke, dry-brush
  breakup at the tail, max-coverage compositing, a paint height map lit for impasto). Each cloud billow owns
  a fixed set of contour-following dabs in its own polar coordinates. The dabs grow with the billow and are
  clipped to its visible pixels, so the marks bloom with the cloud and never boil.
- **Sky**: long flow-line strokes traced through a stream-function field (drift, three calm eddies, and a wrap around
  the final cloud silhouette), with broken teal/aqua/lilac/cream colour. It is painted once and cached.
- **Meadow**: about 30k grass strokes in perspective (combed sideways far away, upright blades near). A travelling
  wind wave bends them and lights silver bands. Poppies are placed by **Soneira-Peebles fractal clustering** on
  the ground plane, seeded along drifts that lead to the figure. Far poppies are dabs, mid ones are three-dab cups,
  and near ones use a per-pixel **fractal poppy**: four petals whose rims are 6-octave Weierstrass sums, with veins,
  a black basal blotch and a seed pod. The foreground leaves are recursive pinnate fractals, the far treeline is
  recursive fractal trees, and the figure is drawn at 6x supersampling.
- **Timeline**: the crown's openness and the billows' birth times ease in over about 0 to 4.3 s. Every billow grows
  with an ease-out curve. Wind waves complete exactly 2 cycles in 5 s.
  **The clip does not loop**: the bloom is a one-way transformation, so it ends on a calm, near-still hold
  (about 4.4 to 5.0 s), with only the grass and the petals still moving.

## Critique rounds (full-size stills in work/r1..r7.png)
1. **r1**: the cloud was a grey-lilac "bone" pillar. The self-shadow was crushing it (median shadow factor about 0), there was no
   cream light, and the concentric arc strokes read as snail shells. The sky eddies were too busy (van Gogh, not calm).
   Red poppies carpeted the hill. *Fix*: re-normalised the shadow march, warmer ramp, shorter dabs, weaker eddies,
   half the poppy parents.
2. **r2**: the cloud was luminous but a boxy foam block. It was evenly lit, and the tiny bubbles were uniform everywhere, which looked procedural.
   The meadow was flat yellow-green. *Fix*: an asymmetric leaning tower with a side turret, children only on the
   tops and the lit side (smooth undersides), a raking light, and teal shadow swaths on the hill.
3. **r3 + crops**: the whole cloud was mid-value lilac, with no big light-to-shadow form, and the "ice-cream scoop" swirls remained.
   Small bubbles read as froth. Mid-distance poppies were dark sticker blobs with black dots. *Fix*: envelope
   (blob) normal blended in, smallest generation removed, pure cream lights with colourful shadows, and mid poppies as
   bright vermilion dabs.
4. **r4**: it looked like a glossy CG render, with an AO ring per puff (bubble wrap). *Fix*: the mass normal weighted 64%, short straight
   tangential dabs, less relief on the cloud, and brighter poppy petals.
5. **r5 (t=0 vs t=4.5)**: the bloom reads well, from a squat heap to a towering crown. The shadows were too purple for a
   teal and cream harmony, and the crown top was blocky. *Fix*: blue-teal shadow ramp, irregular lobe lengths, and a broken-up poppy drift.
6. **r6/r7**: the palette held. I added the figure's cast shadow, pulled the cloud off the right edge, and added tumbling petals as the link between the meadow and
   the cloud. A frame-sequence check showed coherent marks. One petal crossed the figure's face, so I moved their spawn area.

## Render
About 6 to 8 s per frame on one core (under nice). See the end of work/anim.log for the total.

## Honest weaknesses
- Up close, the cloud still has a slightly modelled, sculpted-sphere feel. It is more illustrative-polished than loose Monet.
- The mid-distance poppy dabs read as orange lumps in crops. The far drift is still a little saturated and uniform.
- The sky's flow-line texture is even and a bit mechanical compared with a hand-varied sky.
- The bloom is mostly vertical growth plus a widening crown. The "petal" lobes do not read as flower petals.
- There is no seamless loop, by design (it ends on a hold).
