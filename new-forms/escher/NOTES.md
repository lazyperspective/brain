# Impossible Space (Penrose stairs)

`escher.mp4`: 1080×1350, 30 fps, 3.0 s (90 frames), a seamless loop, H.264 CRF 16. `escher.png` is the best still.

A sandstone tower rises out of sky-blue haze. Its roof is a square staircase that climbs on all four sides and never ends. Eight hooded terracotta figures climb it in procession; each one advances exactly 4 steps per loop, so the loop closes perfectly. The camera sways about ±3° in azimuth and ±1.6° in elevation, and the illusion survives the whole time.

**How it works (the cheat):** the staircase is real 3D geometry. It is an open spiral of 32 step columns (riser 0.32, tread about 1.0), and its two ends are separated by a vector `d` that points exactly along the orthographic line of sight. `d` projects to zero, so the top step lands on the bottom step on screen.
- **Following the camera:** every frame the geometry is re-solved for the current camera direction. The tread depths of the two near flights change by about 2% so the gap stays aligned with the view.
- **Where the seam sits:** the seam is in the middle of a flight that climbs *away* from the camera. There the higher, nearer piece already hides the lower, farther one, so the depth order is naturally correct.
- **Figures at the seam:** walkers cross the seam in "virtual" coordinates and jump by `-d` halfway through the stride. The jump is invisible because it is along the view ray.
- **Texture continuity:** stone courses, windows and haze are evaluated in virtual coordinates (`P - beta*d`), so the textures run straight across the seam.
- **Lighting:** the sun is chosen so that no shadow crosses the seam. A "ghost" copy of the last step is placed behind the first one, but only in the lighting maps, so the contact shading at the seam matches every other step.

**Renderer:** `render.py` is a numpy orthographic box and ellipsoid ray-caster, supersampled 2×. It uses a soft sun from 10 jittered shadow maps with bilinear PCF, sky light from 32 directional shadow maps (true ambient occlusion), a warm bounce, per-block stone tint, mortar lines, arched windows, and haze driven by virtual height. Render time is about 50 s per frame on one core.

Render with `python3 render.py video escher.mp4 2` or `python3 render.py still <frame> out.png`.
