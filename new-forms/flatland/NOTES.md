# Flatland

`flatland.mp4`: 1080×1350, 30 fps, 3.0 s (90 frames), H.264 CRF 16. `flatland.png` is the best still (the reveal).

**Beat:** 0–1.0 s shows what a Flatlander sees: one glowing line of colour segments, dimmer with distance. A white-gold dot appears and widens into a segment. From 1.0 to about 2.3 s the camera rises out of the plane and tilts down. The line fades while the sheet opens up beneath it. The last 0.7 s holds on the reveal with a slow drift: a huge pearl sphere sinks through an infinite indigo sheet, a luminous ring burns where they meet, and a crowd of eyed polygons and pentagonal houses (Abbott's houses are pentagons) gathers around it.

**How it works:** `render.py` is pure numpy with no textures.
- **Line view:** a real 1D render. 2160 rays are cast inside the plane from the observer hexagon's eye against every polygon edge and the sphere's cross-section circle. The first hit wins, shading follows the angle to the edge, and fog sets brightness. That fog cue is how Abbott's Flatlanders read shapes.
- **3D:** an analytic ray-caster. The plane is a translucent glossy sheet. Beings, houses and the graph-paper grid are signed-distance shapes, evaluated per pixel using the pixel's footprint on the plane, so they stay anti-aliased at every distance.
- **Sphere:** pearl shading with an iridescent Fresnel edge and a sky reflection. The ring glow lights the sphere near the waterline and the sheet around the ring. The sheet reflects the sphere, and the half below the plane shows through the sheet.
- **Finishing:** depth of field from a layered blur driven by the per-pixel circle of confusion, then multi-scale bloom, ACES tone mapping and grain.

Render with `python3 render.py video flatland.mp4 2` (2 worker processes, frames piped to ffmpeg) or `python3 render.py still <frame> out.png`.
