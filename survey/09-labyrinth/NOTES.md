# 09 — Labyrinth

Top-down view into a circular Cretan labyrinth that floats in a starfield. Theseus walks a moonlit
corridor with a torch, unspooling a glowing thread back to the gate; the Minotaur waits in the
central arena. Cyan dither, blood-red accent (only the Minotaur's eyes, at the key moment), HUD in
white / grey / saturated blue.

## Technique
- **Maze**: a theta (polar) maze generated in `maze.py`. It has 6 rings with 12-12-24-24-24-48 sectors and
  145 cells. A straight-biased randomised DFS gives long corridors, two arena doors, and a few opened
  walls to make loops. A brute-force search over seeds picks a layout that tells the story (seed 1363):
  Theseus' shortest route goes forward toward the north door. Once the Minotaur steps out of the south
  door, the shortest route goes *back* past Theseus through another corridor, which is the real re-route.
- **Geometry**: everything is a signed-distance field ray-marched in numba (`engine.py`, 2 threads).
  - The walls are the exact distance to arc and radial segments looked up from the wall tables and
    extruded to 7 m. They carry masonry courses and joints, per-block rustication, weathering noise,
    an irregular block-wise top and a few ruined stretches.
  - The floor has flagstones. The island tapers underneath, and floor fragments float around it.
- **Figures** (`figures.py`) are lists of smooth-unioned primitives built per frame from a pose:
  round cones, ellipsoids, a pleated skirt, a cloak sheet with folds, a crest torus and axe blades.
  - Theseus: helmet with crest and plume, cuirass, pteruges, cloak billowing with the stride,
    walking legs, a raised torch and the thread ball.
  - Minotaur: hunched bull-headed colossus with sweeping horns, muscle masses, loincloth, hooves
    and a labrys. He breathes and turns his head.
- **Lighting**: moon key light with soft shadows (k=22), modulated by drifting cloud shadows whose
  offset moves on a closed loop. Depth-graded sky light (bright at wall tops, dark at the floor)
  with AO gives the deep-well read. The torch is a flickering point light with shadows.
- **Dither**: each 5 px cell is the average of 2x2 rays. Tone curve, then 4-ink ordered (Bayer)
  dither with a periodic per-cell threshold shimmer. Figures use a pale marble ink and the eyes
  red ink. The insets use 4 px cells, with separate exposure for stone and figure.
- **Depth planes**:
  - main labyrinth (5 px cells);
  - floor fragments far below, with parallax from a slow periodic camera orbit;
  - fine 2 px dust motes in the air above the maze (they brighten near the torch);
  - embers rising from the torch;
  - a starfield with twinkle stars.
- **Insets** are real optical close-ups, not crops: two extra low-res renders per frame.
  - OPTIC 1 is a chase camera inside the corridor ahead of Theseus. It rises when the end wall
    forces it close.
  - OPTIC 2 is a fixed optic in the arena tracking the Minotaur. It shows his face in moonlight,
    then only red eyes in the dark corridor, then dither static (SIGNAL LOST).
- **HUD** (`hud.py`) projects real scene geometry. It shows:
  - ring walls as projected dashed ellipses, a 24-tick bearing circle, and a radial guide to
    Theseus with his live bearing θ;
  - the BFS search tree drawn along the actual corridor centre-lines, growing with live frontier
    dots and coordinates, with dead ends struck out (X plus a dashed blue branch, "DEAD END 03");
  - "PATH FOUND 13 CELLS 62 m" with packets travelling to the target;
  - "TARGET MOVING" with a velocity vector in m/s;
  - a fast re-route wave and "PATH UPDATED … VIA BACK CORRIDOR" while Theseus labels "TURN BACK";
  - "TARGET LOST", then "RESCAN" (an expanding ring) that clears the tree before the loop.
  - A bottom trace plots the Theseus→target distance over the loop with event ticks; there is
    also live thread length, torch level and solver state.
- **Loop**: every motion is a function of t mod 8 s. The gait has 9 whole cycles per loop, and
  flicker, shimmer, clouds, dust, embers and the camera orbit all use integer frequencies.

## Story timeline (8 s)
- 0–0.35 s: acquire Theseus.
- 0.35–3.25 s: BFS wave, with dead ends struck.
- 3.25 s: PATH FOUND. Theseus advances.
- 3.85–5.45 s: the Minotaur charges out of the south door (red eyes) and TARGET MOVING fires.
- 4.35–5.25 s: re-route wave.
- 4.75–5.45 s: Theseus stops and turns.
- 5.25 s: PATH UPDATED.
- 5.45–7.35 s: Theseus hurries back, rewinding the thread.
- 6.35–7.85 s: the Minotaur retreats into the dark. TARGET LOST at 6.75 s, RESCAN at 7.3 s.
- 7.35–8 s: Theseus turns to face forward again.

## Critique rounds
1. **Flat, cropped, invisible.** The first frame was one mid-cyan mosaic: floors, faces and tops at
   the same level, no blacks, and the disc cropped at the frame edge. Fixes: re-framed with lens shift
   and a stronger-perspective camera, added a black point to the tone curve, scaled the figures up
   (corridors about 2 m, walls 2.7× human height), lowered and strengthened the moon. Also removed
   per-wall pillars, which made the maze read like a circuit board.
2. **No depth.** The raw render still had uniform grey tops and black faces. Added sky light that
   fades with depth, so wall faces carry a vertical gradient into the dark: this is what made it read
   as deep stone. Also added cloud shadows, a darker low ink and bigger debris, and fixed two bugs:
   - soft-shadow terraces from large march steps;
   - a dither shimmer that pushed thresholds negative and lit empty void cells.
3. **HUD and insets.** With HUD and insets on, the dither was too dense, the tree lines vanished,
   labels collided with the mosaic, and one inset camera sat inside a wall. Fixes:
   - darkened mid-tones and boosted tree lines and frontier dots, and boxed every label;
   - removed the "ash" bokeh (it read as stains);
   - kept the floating rocks out of the data panel area.
4. **Figures.** Sculpt pass in a studio sheet (front, side, 3/4, back, top):
   - heroic torso with pauldrons, thighs and calves;
   - bent torch arm, fuller cloak with deeper folds, bigger crest;
   - heavier, longer Minotaur horns;
   - labrys blades turned to face the viewer.
   Inset tone now separates stone exposure from figure exposure, so the sculpture models in grey and
   white instead of flat white silhouettes. Optic 1 was redesigned as a low chase camera ahead of
   Theseus, so we see his face lit by his own torch, then his cloak as he hurries back.

## Honest weaknesses
- In the main view the figures are what the brief asks for, *tiny*: Theseus is a white torch-lit fleck
  with a cloak, the Minotaur a grey mass with horns that only really read in the optics. The sculpture
  lives in the insets, which at 63×63 cells are still coarse.
- The figures are primitive assemblies. Anatomy is plausible at inset scale but would not hold up
  large: the hands are spheres and the faces are simple.
- The Minotaur's retreat (6.4–7.9 s) is a reverse of his charge. It is partly hidden by darkness and
  SIGNAL LOST, but a careful viewer can see him walk back to his start.
- Theseus' route logic is staged: he walks forward again at loop start even though the last solution
  pointed backward. The RESCAN at the seam is the in-story excuse.
- Wall faces in shadow use a single cyan ink family, so very distant corridors merge into a texture
  rather than reading wall by wall.

## Render time (final)
- 240 frames in 1344 s (22.4 min) at 1080×1350, one process with 2 numba threads under `nice`.
  That is about 3.2 s per frame on an idle machine and 6–7 s per frame while the other agents
  were rendering.
- Per frame: the main view (432×540 rays), two optics (126×126 rays each), dither, particles and the
  HUD composite. Peak RAM about 0.8 GB.
- Encoded with H.264 at CRF 18, yuv420p and +faststart, with no audio. The seam frame difference
  (frame 239 to frame 0) equals a typical neighbouring-frame difference.
- `out/still.png` is frame 138 (t = 4.60 s): TARGET MOVING, red eyes in OPTIC 2, the re-route
  wave spreading.
