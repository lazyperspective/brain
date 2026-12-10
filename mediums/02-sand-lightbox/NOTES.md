# 02 · sand lightbox

## Technique
- Every grain is a particle: about 9.4 M at the start, about 11 M by the end (Python, numpy and numba, one thread). The picture is the grains' optical depth splatted onto the glass. Light from a warm, uneven light table passes through it with per-channel absorption (red passes most), so thin sand glows amber and thick sand goes to black.
- The camera model adds lens softness, a little light scattering in the sand, a faint top light that shows the relief of piles and ridges, bloom, vignette, a tone shoulder and sensor noise that changes every frame.
- The opening drawing is made the way a sand artist would make it. Density maps are poured as grains, then fingertip strokes push grains out of a moving disc, leaving lit lines with dark raised rims, a little residue and a small pile where each stroke ends. These strokes draw the waves, moon, halo rings, cloud wisps, star pokes, cliff ledges, grass flicks and lantern.
- The motion uses three hand actions, and all of them move grains:
  - **Palm edge (the beam).** The leading edge pushes the sea ahead into a dark bank. It leaves streaks of residue, and scoops up grains once the bank is full.
  - **Sprinkling fist.** Behind the beam it rains new grains over about 10 frames each, filling only where the sand is thinner than the sky it wants. This turns the sea into a lighter, cloud-mottled, upside-down sky and pokes new stars into it.
  - **Fish.** They were hidden in the sea from the start: their grains are sea grains, still carrying the wave lines. The beam ploughs around them, a fingertip pokes the eye and scratches the gill and fin rays, and then they fly with slow wing beats. Each grain follows its fish a fraction of a frame late (edge grains lag the most), and the edges shed grains as the fish go.
- The clip does not loop: sand performance cannot run backwards. It opens with a 6-frame hold, the beam sweeps from frame 6 to 86, and from then to frame 149 the beam is at rest and only the fish glide.

## Critique rounds (saved stills in `work/`)
1. **r1** looked like sand at once, but had these problems:
   - The setup sweep cleared the wrong wedge, leaving a second bright beam.
   - The sprinkle lagged so far behind that the beam looked double width.
   - The residue made regular venetian-blind stripes.
   - The halo rings were perfect vector circles, the moon was uniform noise, and the clouds were sausage tubes.
   - The windows read as letters, the surf curls read as "^^^" glyphs, the fish looked like WWII planes, and the colour was a dull sepia.

   Fixes: the setup wedge was corrected. The residue now comes from an irregular (radius, angle) streak table. The rings wobble and vary in pressure, the moon has patchy maria and crater pokes, and the clouds are tapered three-finger wisps. The fins were redesigned as ray fans with scalloped edges, the colour was made warmer and more saturated, and the mirrored fish frame was fixed.
2. **r2** fixed most of that. It still had these problems:
   - The cliff "rock faces" looked like a stone wall.
   - The lantern was dim and the lighthouse was lost against the dark sky.
   - A dark seam ran along the edge of the original beam.
   - The new sky had too little contrast against the beam.

   Fixes: the cliff now has strata ledges, with thinner sand just under each lip and a nail line on it. The lantern glass is cleared and has a thinned-sand glow around it plus nail rays. The beam now starts at the lantern, and the new sky is an upside-down gradient.
3. **r3/r4** (full timeline):
   - The right-facing fish flew awkwardly into the beam.
   - Two fish were never revealed, and the wakes were zig-zag scribbles.
   - The flapping was frantic, and the sky "full of fish" had only 6 fish.

   Fixes: there are now 10 fish, all rising up-left. Each fish is revealed once the beam passes its body, the sweep is faster, the flapping slower, and a per-grain pose lag was added.
4. **r5**: the seam along the old beam edge kept coming back as either a light line or a dark line. The fix: the sprinkle tops up the density towards a target instead of laying a fixed amount. That exposed fish-shaped holes in the dust, because the fish counted as existing sand, so fish and sprinkled grains are left out of the "existing" count.
5. **r6 (final)**: the lighthouse edges were warped slightly so they are not ruler-straight.

## Render
About 20 s of setup, then 150 frames at about 1.2 to 1.9 s each under `nice -n 10` on one core: 3 to 4.5 min wall time in all, with peak memory of about 0.8 GB measured during setup (the particle arrays are preallocated). The output is `out/clip.mp4` (1080×1920, 30 fps, 150 frames, H.264 CRF 18, yuv420p, faststart). `out/still.png` is frame 120.

## Honest weaknesses
- The fish move as near-rigid shapes with flapping fins. The lag and shedding help, but a real artist would redraw them, so their movement is more puppet-like than real sand footage.
- The hand never appears: no shadow and no fingers. Real performances nearly always show the hand.
- The drawing is cleaner and more graphic than most live sand art: straight beam edges, a geometric tower. Real sand piles also have more 3D surface sheen and dust than the faint top light gives.
- A faint broken line remains in the upper sky where the beam started. It reads as an old finger trace.
- Some fish leave the left edge of the frame or are cropped by it. Fish revealed late (bottom right of the school) barely move.
- The clip does not loop. It ends on a hold, with the beam at rest and the fish still gliding slowly.
