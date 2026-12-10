# 10 - Volumetric impressionism: "The Mist Walker"

A colossal giant made only of mist walks through a pine-ringed lake at sunrise. The low sun
sits behind its legs, so the light pours through the gap of its stride and its lifted leg
eclipses the sun mid-step. The sunbeams and the giant's own shadow wedge sweep across the
mist as it moves. A rower in a small boat, in a deep-red coat, sits in the gold path of
the sun's reflection and looks up at it.

## Technique
- **Reference pass (540x960, numba):** dawn sky with stratus bars, procedural pine silhouettes,
  distant hills. The giant is a 3D stick skeleton (2-bone IK legs, swinging arms, bowed head)
  projected to screen. Smooth-min tapered capsules give an SDF, which billow noise turns into
  cumulus edges, rising wisps and a mist curtain pouring off the lifted foot.
  - Lighting has two parts: a screen-space light march toward the sun gives transmittance, so
    the backlit legs glow where they are thin. A relief height field (rounded limbs plus
    cumulus lobes) gives gold sunlit planes and blue-violet shadow planes.
  - A second march from the sun through all occluders (giant, trees, fog band) gives the
    sunbeams and shadow beams in the air and over the water. A radial blur adds the halo.
  - The mirror lake reflects each layer about its own waterline: the banks about the shore,
    the giant about its feet. Perspective ripple rings come from footfalls (including older
    ones behind the giant) and from the boat. The water also has drifting mist wisps.
- **Paint pass (1080x1920, numba):** about 100k persistent brush dabs in three layers
  (underpaint, body, detail). Each dab takes its colour from the reference and is pushed
  toward a warm or cool accent hue, keeping the same luminance, to give broken colour.
  - Dabs follow a structure-tensor orientation field: horizontal on water, radial around the
    sun, and along the mist inside the giant. Detail dabs gather on silhouettes. Pines get a
    sharper underpaint.
  - Every dab has a lifetime. It fades out and is re-placed nearby, so the paint shimmers
    instead of boiling.
  - A radial "beam" stroke layer paints the light shafts.
  - The boat, rower, geese and sun glitter are painted last as hand-placed accents. Then soft
    bloom, a canvas weave and a vignette.
- No loop: the giant takes one full stride (foot lifts at 0.5 s, plants at 3.3 s with a mist
  puff and new ripple rings), then the clip ends on a calm settle while the mist, beams,
  ripples, glitter and geese keep moving.

## Critique rounds (full-size stills in work/)
1. **r1:** a huge white blowout between the legs, and the paint looked like an oil-paint filter
   (tiny fibrous marks). The giant was a blurry ghost, the foreground pines were smeared and
   their reflections were sheared. *Fixes:* a hue-preserving tone curve, bigger and crisper
   dabs, the foreground pines removed in favour of taller side groups, and relief shading for
   the giant.
2. **r2/r3:** the giant was still soft and uniform pink, the sky was noisy and multi-hued,
   the water was flat lilac and there were no visible rays. *Fixes:* lilac-blue versus gold
   modelling, calm broken colour in the sky, deeper blue water toward the bottom, edge-aware
   dab sizes, and a shadow-march beam pass.
3. **r4/r5:** the pines were smudgy, small white drips looked like glitches, the giant's
   interior was hairy with cyan specks, and the boat read as a disc. *Fixes:* a detail mask
   for the pines, drips removed, the teal accent replaced by periwinkle, broken colour
   reduced in the giant, a real hull shape, and beam strokes.
4. **r6-r9:** the beam edges were hard and straight far from the sun, and the bristles were
   too regular. *Fixes:* a penumbra that widens with distance from the sun, softer bristles
   and stubbier dabs. Chose t = 2.4 s for the still: the lifted leg is starting to eclipse
   the sun.

## Render time
About 5-6 s per frame, single thread under `nice -n 10`. The full clip took about 15 minutes
(see work/video.log).

## Honest weaknesses
- The giant's surface still reads a little lumpy and woolly at 1:1, more knitted than
  vaporous. The wisps are subtle, so it feels more like a sculpted cloud than drifting fog.
- The sunbeams are strongest only in the first half. Once the sun sits between the legs
  they shrink to a glow, so "the air itself as the subject" is carried more by glow than by
  shafts.
- The first frames show the legs passing each other, a column-like pose that reads less
  clearly as a walker. The clip does not loop.
- Some flat, bright yellow glow near the sun at the start, where the paint structure thins out.
- The boat and rower are crisper than the surrounding brushwork, which is deliberate as a
  focal accent but slightly vector-like up close.
