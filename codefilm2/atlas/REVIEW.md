# SOURCE II: ATLAS — review

An honest critique, frame by frame, of each round. Times are film seconds; strips are every 0.5 s.

## Round 1 (the first whole-film strip, every 1 s, then every 0.5 s)

| t | what is on screen | verdict |
|---|---|---|
| 0–2 | fjord opening, arc over the peaks, reflections | readable, but too dark: the "brighter opening" was not there |
| 2.5–5 | the corona surges, mountains cool blue-white | strong, the best stretch of the film |
| 5.5–6.5 | tilt up into the corona, rain begins | works; the rain is faint until 6.2 |
| 6.5–7.0 | bridge to Kyoto | muddy: red-black blur of beams while looking up |
| 7.5–13 | the torii tunnel, lanterns, puddle reflections, gilded inscriptions | good and consistent, but repetitive; the gates are lit only near lanterns |
| 13.5–14 | lantern → moon | **weak**: a visible double exposure (lantern inside the moon), not light-to-light |
| 14–15.5 | the long-lens moon with the caravan | the best poster in the film, but the sky behind the moon was a flat lavender wash |
| 16–20 | turn to the Milky Way, the falling star, over the crest | **weak**: mostly black sky; the dunes read as a flat grey plane; the Milky Way too faint |
| 20.5–21.5 | sand streams → spray | **weak**: dark frames with thin streaks, a dead half-second |
| 21.5–27.5 | the beach, glowing surf | **weak**: only two breaks in seven seconds; 22.5–25 nearly black between them |
| 28–33 | the city: neon, rain, traffic trails, windows typing, the rise | good; the street-level opening is murky |
| 33.5–35 | into the cloud deck | the cloud reads as a pink ceiling with giant blurred letters: acceptable as a passage, not a poster |
| 35.5–36.5 | above the deck, aurora on the horizon | good |
| 37–38.5 | high above the Earth | **weak**: the planet below was black, a dead lower half (cities invisible) |
| 38.7–40 | the fall into the fjord, frame 1199 = frame 0 | works |

## What changed for round 2

- **Fjord.** Exposure ramps from 2.9 to 2.0 over the first 3.5 s, and the return uses the same 2.9, so the loop
  joins. The look test's colour separation and corona from round 2 are kept.
- **Kyoto → desert.** The camera accelerates into the great lantern, so its light fills the frame at the bridge.
- **Desert.**
  - The sky now has the deep blue of a moonlit night.
  - The Milky Way is far brighter.
  - The camera tilts less, so the dunes fill the lower 40 %.
  - The sand fill is up, and the moonlight swings round to light the faces we see.
  - The long-lens ridge is typeset separately from the dune field, so the two scales no longer clash.
- **Ocean.**
  - A wave arrives every 2.6 s (breaks at 22.5, 25.2, 27.8, on the score).
  - Foam glow persists twice as long.
  - Steepening waves sparkle before they break.
  - A 1250 px lens magnifies the surf.
  - The swash no longer washes over the lens.
- **Above.** The cities are drawn as light on top of the dark planet instead of being averaged into it, and the
  city mask is looser. The lower half now sparkles with town lights.

## Round 2 (the final render)

Judged from `work/strip_05s.png` and the eight hero stills of the delivered `out/atlas_film.mp4`.

| t | verdict |
|---|---|
| 0–2 | better: brighter opening, the arc and its reflection read; still the quietest frames of the film |
| 2.5–6.5 | **strong**: the corona burst with converging rays, cool blue-white walls, the peak mirrored. Poster quality (still 5.6) |
| 6.5–7 | the corona's rays turn to rain while we look straight up; the hand-off to Kyoto is still a red smear for ~4 frames |
| 7.5–13 | **good**: vermilion tunnel, amber lanterns, lanterns mirrored in puddles, gilded vertical inscriptions (still 9.5). Weak point: six seconds of the same composition; it wants a second beat (a turn of the path, a stone fox, a gust of petals) |
| 13.5–14 | **good** now: the great lantern fills the frame, its paper is legible code (still 13.6); the hand-off to the moon passes through a pale pink moment, a little milky |
| 14–15.5 | **strong**: the huge moon with the caravan walking across it (still 15.0), silver on indigo |
| 16–20 | **still the weakest place**: the dunes read as a flat lavender plane with a few LOD seams (vertical dashed stripes), and the Milky Way reads as glyph streaks rather than a soft band. The falling star works. Not poster quality |
| 20.5–21.5 | the sand-to-spray bridge is dark and thin for about a second: a dead-ish stretch |
| 21.5–28 | improved: a wave breaks every 2.6 s, its blue light mirrored in the wet sand; continuous light now. But it reads more as abstract glowing bands than as a beach: no palms in shot, no sense of the sand's shore line. Colour separation (electric blue on black) is good |
| 28–33 | **good**: neon, rain, red and white trail streaks, the windows typing themselves storey by storey, wet-avenue reflections (still 31.5). The street-level opening is murky |
| 33.5–35 | the cloud deck: a pink ceiling, then giant blurred letters inside it: acceptable as a passage, not a poster |
| 35.5–38.5 | **good** now: aurora on the limb, blue shell of air, the planet's cities glittering amber (still 37.0) |
| 38.7–40 | the fall into the aurora and the descent into the fjord; frame 1199 equals frame 0 exactly (verified on the raw frames) |

Honest bottom line: five moments reach the hero bar (the fjord corona, Kyoto, the moon shot, the city, above). The desert's middle,
the desert-to-ocean bridge and the ocean's readability as a beach are below it and would be the next round's work.

## Round 3 (after the coordinator's notes on round 2)

What changed:
- **Desert, rebuilt.**
  - The dunes are ranks of transverse dunes (46–68 m) with cusp crests. Their skin is rows of code lying parallel
    to the crests, like wind ripples, with row spacing proportional to distance: one seamless level-of-detail
    system, so the stripe seams are gone.
  - Each row glyph has its own horizon map. Low raking moonlight from the left gives pale silver-gold lit flanks
    and deep indigo shadow flanks.
  - The moon is a soft luminous disk: broad maria, limb darkening, and its letters only faint under the long lens.
  - The Milky Way is drawn as a soft glowing band with its dust rift, not star streaks.
  - The streamers come off more crests and are moonlit.
  - The long-lens ridge is lit exactly like the field, and its coverage extends over the whole zoom.
- **Kyoto.**
  - The gates are 2.1 m apart. The camera is low and off-centre on a 760 px lens, so the gates pass with real
    parallax and dark forest shows between them.
  - Black lacquer on the kasagi tops and pillar bases.
  - Gilded inscriptions run down every pillar of every gate.
  - The rain is lit three times brighter by the lanterns.
  - Pink petals drift within a couple of metres of the lens.
  - At 4.3–5.8 s the tunnel ends on a lantern-lit terrace and the camera turns to a five-storey pagoda, black
    against the glow of the sky.
  - The camera eases into its walk, so there is no smear on the way in, and it comes to rest at the great lantern's
    paper.
  - The orange fog is reduced.
- **Ocean.**
  - The camera tracks along the shoreline, looking down the beach toward a sandy point with four palms, black
    against a band of sky.
  - Starlit sand, glossy wet sand mirroring the surf, a curling lip, and persistent foam.
  - The breaks are at 21.1, 23.7 and 26.4 s, and the score follows them.
  - The desert's lens streams are twice as dense and the spray twice as bright, to fill the 20.5–21.5 s hand-off.
- **City.**
  - The avenue is narrower (towers 9.5 m from the axis). The camera weaves 4–5 m from the facades for the first
    3.6 s, with a banked roll, on a 720 px lens.
  - There are 34 neon signs, larger.
  - The near towers are already typed when we arrive.
  - The cloud deck is drawn soft at half resolution, lit from below and blurred, and glyphs within 25–70 m of the
    lens fade out, so there are no giant letters.
- **Above.**
  - The camera climbs to orbital height (240 km), so the Earth's curve fills the frame.
  - The limb has a blue scattering band and a thin green airglow line.
  - Three folded, rippling curtains stand at 700, 1000 and 1450 km for depth.
  - The city lights are richer.
  - The fall is a 600 km rush, descending into the nearest curtain.

### Critique of the delivered round-3 film

`out/atlas_film.mp4`, rendered 09:41–11:12 UTC from the final code. Judged from `work/strip_05s.png` and the
stills.

| t | verdict |
|---|---|
| 0–6.5 | unchanged fjord and corona: the poster (still 5.6) |
| 6.5–7.5 | into Kyoto looking up through the gates with rain radiating: no smear now, a clean hand-off |
| 7.5–10.5 | **good**: gates pass with parallax, lanterns either side, inscriptions, petals and rain near the lens (still 9.5). Still on the dark side overall |
| 10.5–13 | **good**: out of the tunnel to the terrace and the pagoda silhouette against a violet sky (still 11.8), then the last gate |
| 13.5–14 | **strong**: the great lantern fills the frame and its paper is legible code, then the moon |
| 14–15.5 | **strong**: soft luminous moon, caravan along the crest (still 15.0) |
| 15.5–19.5 | **much improved**: silver-gold dune ranks with indigo shadows, the Milky Way as a soft band with its rift, the falling star (still 18.4). Weakness: the near foreground is one big smooth slope, and 15.5–17 still spend half the frame on dark sky |
| 20–21 | the wind streams across the lens; the hand-off is bright now |
| 21–22 | **weakest stretch left**: the beach opens dark (palms on a blue horizon band, little surf light) for about a second before the first break lights it |
| 22–28 | **better**: palm point, starry sky, glossy wet sand mirroring the breaking light, curling lips (still 24.0). It reads as a beach at night now, but the wave sheets are still more band than water |
| 28–32 | **good**: big towers close to the lens, neon, typing windows, reflections, traffic trails (still 29.5). Busy, with heavy motion blur on the weave |
| 32.5–34 | the cloud deck is softer and has no giant letters, but its underside still shows a coarse glyph texture |
| 34.5–38.5 | **good**: orbital height, the Earth's curve with blue and green airglow limb, three layered curtains, rich city lights (still 37.0) |
| 38.7–40 | the fall into the aurora and the descent into the fjord; frame 1199 = frame 0 exactly (verified: max difference 0 on the raw frames) |

Verified on the muxed file: 1200 frames, 1080×1920, −14.1 LUFS integrated, true peak −1.6 dBTP.

Still to do in another round:
- light the first second of the beach;
- give the ocean's wave faces more water and less band;
- soften the cloud underside further;
- break up the desert's foreground slope.
