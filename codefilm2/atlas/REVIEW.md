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

## Round 4 (the user's notes: movement, detail, transitions)

### Layers added per place (each moves on its own)

- **Kyoto**
  - Lantern flames flicker on two time scales, and the light on the gates breathes with them; the lanterns sway on
    their cords.
  - **Hero:** at 9.85 s a gust swings every lantern hard and blows a burst of 520 petals through the tunnel.
  - Rain falls in two depth layers. Drops striking the puddles throw crowns and spreading rings, and the mirror
    carries them.
  - Petals spin in the camera's wake.
  - Steam rolls low along the stones.
  - The stones are worn slabs with dark joints and moss.
  - On the terrace the pagoda's tiers are hung with lit eave lanterns. A bronze temple bell in its belfry is struck
    at 10.95 s and swings, settling.
- **Desert**
  - Sand streamers come off 900 crests out to 1.5 km, scaled with distance, sweeping across the frame.
  - Wind ripples crawl across the near sand.
  - The caravan's legs walk, the riders' robes stream, and the lead rider's banner flaps.
  - Long moon shadows fall toward the lens while the moon is low.
  - A heat-shimmer band wavers the horizon.
  - The stars twinkle.
  - Falling stars at 18.15 and 19.95 s, with long trails.
  - **Hero:** at 19.2 s a slip face 90–200 m away lets go: tongues of sand pour down, with a dust plume.
  - The near ground has footprints over the crest and dry scrub.
  - The camera tilts less, so the dunes fill more of the frame.
- **Ocean**
  - Waves now fade in far out and sink away, so none pops in.
  - **Hero:** every 2.6 s a wave curls, pitches, and its lip lands in an explosion of glowing whitewater.
  - Bioluminescent foam lace spreads behind each bore and fades.
  - The swash runs up the sand and drains back in glowing lace.
  - The wet-sand mirror gleams with each wash.
  - Palm fronds sway.
  - Ghost crabs scuttle on the wet sand.
  - A low waning moon throws a glint path across the sea.
  - The beach is lit from the first frame: the wave that breaks at 21.1 s is now in the water.
- **City**
  - Six lanes of traffic with light trails.
  - **Hero:** an elevated train crosses on its viaduct at 29.9 s.
  - The neon signs live: some type themselves out, some scroll a bar of light, some buzz and stutter.
  - Rain is lit by the neon, and splash rings form in the avenue.
  - Steam rises from vents.
  - Forty umbrella-carrying walkers.
  - Drones and aircraft with blinking navigation lights.
  - Windows type on as we pass.
- **Clouds / above**
  - The deck's underside billows in lobes, and its thin edges are backlit by the city.
  - Lightning flickers inside the deck at 32.9 and 34.05 s.
  - In orbit the Earth turns beneath us and its city lights twinkle.
  - A station crosses, catching the light.
  - A dawn rim swells on the eastern limb.
  - Three curtains ripple with brightness waves.

### Camera audit (`work/camera_audit.png`, `tools/camera_audit.py`) and what it found

| where | problem | fix |
|---|---|---|
| fjord 5.0 s | the rise after 5 s was `3*max(t-5,0)`: a kink (acceleration break) | smootherstep extension |
| fjord descent (loop, 38.6–40) | `k**3` descent: discontinuous acceleration where it meets the glide | smootherstep |
| Kyoto 6.4 s | speed jumped from 0 to 1.5 m/s at the bridge (`ss` walk ramp with a min() kink) | speed is a smootherstep ramp, integrated |
| Kyoto 11–13 s | the yaw swung left to the pagoda and back again (a reversal), then the path ran straight past it | one confident turn: the path itself bears left toward the pagoda and stays on that heading to the great lantern |
| Kyoto end | `ss` push into the lantern overshot past the paper | a soft-min that brings the camera to rest 0.42 m from the paper |
| desert 18.9–21 s | the height followed the ground under the walk (jerk spikes 10^10×) and the yaw reversed | height is one smootherstep glide; the yaw keeps turning the same way |
| ocean 27–28 s | a 40° yaw swing into the wave | 10° |
| city 28–29 s | the weave started with `ss` (acceleration break) | smootherstep |
| above 37.9 s | the dive used `ss**2.2` (acceleration break) | smootherstep |

After the fixes the audit flags only two moments, both C2: 18.9 s (desert walk begins) and 26.9 s (ocean push
begins). Each is a smootherstep start from rest on that axis. Position, velocity and acceleration are continuous;
jerk steps, as it must at any start from rest.

### Transitions

Every bridge in `film.py` is now a 1.0–1.2 s smootherstep cross-dissolve, up from 0.6 s:
6.2–7.2, 13.3–14.5, 20.4–21.4, 27.4–28.4, 34.4–35.4 and 38.6–39.4. The grade (exposure, halation, streaks) blends
with the same weights.

Elements that appeared or vanished on one frame now fade:
- ocean waves fade in and out (the 26.33 s pop);
- whitewater fades in;
- the gust's petals and the avalanche ramp in;
- streamers fade out under the desert's long lens.

### Before / after: frame-difference spikes

Measured with `tools/spikes.py`: the ratio of each frame's difference to the local ±0.5 s median.

| t (s) | round 2 (`work/atlas_film_round2.mp4`) | round 4 (`out/atlas_film.mp4`) | what it was / what fixed it |
|---|---|---|---|
| 7.27–7.37 | 2.05 | ≤ 1.3 | the walk began at 1.5 m/s with a kink → speed ramp; the path is centred, so pillars no longer brush the lens |
| 8.13 | 1.55 | ≤ 1.3 | same |
| 11.63–11.73 | (new in the first round-4 render) 2.93 | ≤ 1.3 | the bent path walked the lens through a pillar of the last tunnel gate → the bend now starts only past the tunnel (`TUNNEL_END`) |
| 13.77–14.13 | 4.9–6.5 | ≤ 1.3 | the camera's push ended *inside* the great lantern (glyphs crossing the near plane) → it now stops 1.3 m short and the lens closes in (760→1500 px); the bridge is 1.2 s |
| 26.33 | 6.81 | 1.35 | a wave popped into existence 70 m out → waves fade in and out (`life`) |
| 27.47–27.57 | 1.88 | 1.67 | ocean → city hand-off; the bridge is now 1.0 s smootherstep, but the push into the wave is still a little fast. **Still just over 1.6** |
| 32.93 / 34.07 | – | 1.68 / 2.67 | **deliberate**: the two lightning flashes in the cloud deck |
| 35.07 | 1.5 | ≤ 1.3 | city → above: 1.0 s bridge |
| everywhere else | – | ≤ 1.5 | frames over 1.6: 17 before, 3 after (2 of them the lightning) |

### Render and splice

The full one-pass render of round 4 (`work/atlas_film_round3_full.mp4`, 8313 s) showed two defects: the pillar
pass at 11.7 s and the push into the lantern at 14 s. Both were fixed in `kyoto.py`, and frames 0–451 were
re-rendered. A spray-ramp change in the ocean (which did not help 27.5 s) re-rendered frames 771–830.

`tools/splice.py` decodes all three sources, picks every frame by index and encodes the film once more:
- One generation of re-encoding costs about 0.4 grey levels mean difference against the source.
- A stream-copy splice was tried first and abandoned: B-frame reordering shifted the timeline by a frame.

Checks on the delivered film:
- 1200 frames.
- Loop: raw frame 1199 equals frame 0 (max difference 0).
- Sound: −14.1 LUFS, true peak −1.9 dBTP.
- Camera audit (`work/camera_audit.png`): clean except the two C2 starts noted above.
- Score: re-synced to the gust (9.85 s), bell (10.95 s), falling stars (18.15 and 19.95 s), avalanche (19.2 s),
  train (29.9 s), lightning and thunder (32.9 and 34.05 s).

### Still weak (honest)

- **Ocean → city, 27.5 s:** the spike is 1.67, just over the 1.6 bar.
- **Kyoto terrace and desert foreground:** the stone path and the near sand are dark, and heavy motion blur on the
  near sand while walking hides the footprints and scrub.
- **Avalanche, 19.2 s:** visible but small. Not yet a true hero moment.
- **Ocean:** the foam lace near the lens reads as scattered blue blocks, and the wave faces are still more band
  than water.
- **City at the start of the climb:** very busy; the weave plus motion blur smears the facades.
- **Cloud deck:** at the first lightning flash (32.9 s) the deck goes close to white for a frame or two.
