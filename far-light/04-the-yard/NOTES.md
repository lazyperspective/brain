# 04 - The Yard

A two-ink risograph look (ultramarine and fluorescent orange) on off-white paper, all drawn by code in Python (numpy, numba, scipy).

## Technique
- **Geometry** (`scene.py`): signed-distance fields, ray-marched once with shadows, AO and 5x supersampling at edges. The hull is a 10-sided prism with long plates, raised slabs, dense greeble clusters, corner trenches, conduits and two superstructure strips. The forward half is exposed ribs, stringers and a greebled core. A collar, three stern fins, five engine bells and a spire complete the ship. The dock is seven truss rings, two of them unfinished, plus 12 perforated longitudinal girders, radial arms and two lattice gantry towers with cantilevers. The foreground box-truss girder has cross frames, diagonals and an end plate.
- **Shading straight to ink densities**: blue density comes from inverse cool fill times AO. The orange plate takes the sun (hard key plus a fresnel rim) and also overprints into deep shadow, giving the near-black purple of a two-ink overprint. Tones are partly posterised so they read as drawn separations, not a render. `bake.py` caches this as `work/bake.npz` (about 22 s).
- **Ice giant**: an analytic far sphere with lat/lon band functions, ring-shadow projection and a ring plane occluded by the sphere.
- **Stardust**: clustered orange specks at two scales whose density follows hand-placed cloud bands. The blue plate is knocked out under them and trapped to the misregistered orange drum.
- **Riso print** (`render.py`): both separations are upsampled to 2x and screened against fixed, band-passed blue-noise threshold maps. Grain is strongest in midtones, while solids and paper stay clean. Fixed drum mottling, faint banding and ink voids are added, and the orange drum is misregistered by 1-2.5 px across the page. The 2x screen is downsampled and the two translucent inks are multiplied onto paper. Every grain map is generated once, so the texture never boils.
- **Motion** (exactly periodic over 2 s): five tug lanes, each a Bezier stream of identical tugs with exhaust streaks, spaced so tug k moves to slot k+1 in one loop and fading in and out at the lane ends. 16 weld points flash 1-3 times per loop with a white core, a four-point flare and ballistic sparks. Nav lights blink on the dock rings. 6,000 stardust glints, each living exactly 2 s, drift at two parallax speeds. The planet bands creep: two drifting copies cross-fade over the loop. The figure sways very slightly.

## Critique rounds on the still
1. **First still: the grain ate everything.** The screen was a white-noise threshold at high gain, so the whole image dissolved into speckle and white dots. The structure read as a wireframe ghost, and the ship was too small and too far away. **Fix:** re-framed the camera, ship and girder so the ship fills the frame. Gentler clustered grain with lower gain, and denser shading.
2. **Too pale and too orange.** Front lighting turned every face orange, which read like copper, not blue forms with orange rims. The planet sat off-frame, and the hull greeble was boxy noise. **Fix:** moved the sun so it lights the hull from the side at about 90 degrees to the axis (the first attempts ran along the ship axis and made no rim at all). Rebuilt the hull with long plates, slabs, trenches, clustered greeble and superstructure. Moved the planet into the upper left, made the giant's bands visible and toned down the rings. The screen now gives midtone-only grain at 2x.
3. **Dust read as brown gravel, and the figure was invisible.** Orange specks over blue printed as brown, and the paper gaps from misregistration looked embossed. The figure was 25 px of blue on blue. **Fix:** knocked the blue out under the dust, trapped to the orange drum, so the specks glitter orange. Moved the girder so its tip and figure sit against the orange-lit stern and dust cloud. Redrew the figure with a backpack, an orange rim and a visor glint. The girder became a dark overprinted silhouette with orange-lit inner faces.
4. **Still looked like a 3D render.** Smooth gradients on the plates. **Fix:** soft posterisation of both separations into 4-5 tones. Tugs got exhaust streaks so they read as moving ships, and the weld flashes got flares.

## Render time
- Structure bake: about 22 s (2 numba threads).
- Frames: about 3 s each. The 60 frames took 93 s wall time on 2 niced worker processes.
- To rebuild: `python3 bake.py`, then `./run_frames.sh`. `out/still.png` is frame 24.

## Known weaknesses
- Riso grain and misregistration are convincing at full size, but the large lit hull plates still look a little clean and CG next to a real hand-separated riso print. Real riso posters tend to use flatter shapes and fewer gradients.
- The engine bells at the lower left are pale, simple cylinders with little detail.
- Tugs are small 2D sprites placed in 3D. Their hull plates barely read, and up close they look like orange darts.
- The stardust cloud itself does not drift. Parallax motion comes only from the drifting glint particles, so the dust reads as mostly static.
- Weld flashes are fairly small and soft. At phone size they read as glints rather than welding arcs.
