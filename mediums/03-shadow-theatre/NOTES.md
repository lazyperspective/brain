# 03 — Shadow theatre: the whale-god with a city in its belly

## Technique
- Python (numpy, numba, scipy, Pillow). Every puppet is a flat leather Part. Its outline, dye areas, ink and punched holes are drawn with PIL at 3–4× supersampling in rest-pose screen coordinates. All layers then get the same smooth sub-pixel displacement, which makes the edges look hand-cut. Distance transforms supply the ink borders, the dotted inset lines and the clip regions for the filigree.
- Each Part becomes an RGB **transmission map**: amber hide × a transparent dye (red / saffron / jade / indigo / black ink). Several effects modulate it: blotchy dye strength with brush-direction streaks, low-frequency thickness, fibre grain and vein noise, and darker burnished cut edges. Holes transmit 1.
- A small scene graph handles the rods and pivots: whale → fin, flukes, spout; wave A → boat → rower → arm. The arm is solved so the hand stays on the sculling oar. Each frame, a numba bilinear warp places every Part, and all transmissions are **multiplied** like stacked leather on a screen. Overlapping pieces therefore darken, as real double layers do.
- Pieces lifted off the screen are blurred in proportion to their depth. Spatial lift maps soften fin, fluke and spout tips more when they move faster, so those pieces get soft halos. Rods are drawn as thin shadows that get softer and fainter with distance from the screen.
- The light is a point oil flame behind the screen: cos³ falloff plus a forward-scatter lobe, with a faint glow where the flame shows through the cloth. Periodic 1/f flicker drives intensity, position and colour temperature. The light is multiplied by a procedural plain-weave cotton screen with slubs, stains, a stitched hem, and a top hem laced to a beam with eyelets and cords. A carved wooden sill sits in front.
- The camera simulation adds a two-sample 180° shutter (slight motion blur), lens vignette, bloom and halation, a filmic per-channel curve (hotspot clips to warm yellow, edges fall to amber), and luma plus chroma grain.
- Every motion is built from integer harmonics of the 5 s period, so the clip loops exactly. The seam step is a normal flicker step.

## Critique rounds
1. **r1:** Read as a flat illustration on beige paper. The screen didn't glow, and the leather was as bright as the screen (pastel, opaque-looking). The whale was a thin diagonal fish with grey "tentacle" flame crown and catfish barbels. The waves looked like duck heads on striped wallpaper, with light slivers between bands. → I redesigned the whale as a fat horizontal humpback with a terraced belly. I removed the crown and barbels, rebuilt the waves as hooked crests, lowered the hide transmission and strengthened the hotspot.
2. **r2a–r2f:** The city looked like Lego / modern candy blocks and the screen was a dull beige. Foam looked like bird claws, the fin pivot read as a second eye, and the leather mottling looked like watercolour. → I changed the lamp to a true oil-flame colour (very low blue) and raised exposure so the screen glows yellow-amber. I made the city a golden night-sky belly with dark houses, sweeping red roofs and storeys of punched lit windows, plus pagodas, trees and a crescent-moon hole. Foam became curls, the rivet got smaller, and the texture moved from blotches to fibres, veins and brush streaks. The water lines were rebuilt so they never cross (no more mesh look).
3. **r3a–r3c:** Too clean and vector-like, with a plain head and no sign of a stage. → I added hand-cut edge wobble, ink borders of varying width, and knife-hatching plus dot rows on the head. I added the filigree spout holding a flaming pearl as a jointed piece, the laced top beam and hem, depth-dependent blur on the clouds and back wave, and less acid jade.
4. **r4a:** The blue walls read as modern and the lantern strings read as wires, so I removed both. I also tilted the fin swing so it doesn't park on a cloud.

## Render
- 150 frames in about 6 minutes (≈2.4 s/frame, one process under `nice -n 10`, peak RSS under 1 GB). The parts build once in about 20 s.
- `python3 render.py still <frame> <name>` renders one still to `work/`. `python3 render.py video` writes `out/clip.mp4`.

## Honest weaknesses
- The design language is still a little "illustrated": the houses are rectangles, and the wave water-lines are regular. Real piying carving is denser and more calligraphic.
- The colours are plausible but slightly too even. Real oiled hide has stronger local translucency changes and warping, and it isn't perfectly flat against the screen.
- The lower third of the sea, where two layers overlap, is a heavy dark mass with little to read in it.
- Flicker is global, with only a small hotspot drift. There is no visible flame shape and no lamp smoke shimmer.
- The rower is tiny and simple. There are no puppeteer hands or shadow-of-hand cues.
