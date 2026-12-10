# 05 · Ferrofluid

## Technique
- `ferro.py`: a CPU ray tracer written in numba (single thread). The fluid is a 1600×1600 heightfield (about 1.6 µm-equivalent texels over a 2.6-unit plate patch), rebuilt every frame from analytic parts:
  - the puddle: a flat-topped pool with a tanh meniscus. Its outline scallops inward between the petals as fluid is drawn into them, and its depth drops as structure grows (rough volume conservation).
  - a Rosensweig onset: a warped hexagonal bump lattice that sweeps outward from the centre when the field switches on.
  - 7 spiral petals: raised ridges topped by about 330 hexagonally packed spikes. Each spike is a concave cone with a rounded tip, leaning slightly outward along its petal. Each rises on a damped spring, in sequence from the centre out.
  - 16 liquid towers: superellipse footprints with setbacks and near-vertical walls of constant slope, soft shoulders, a meniscus skirt, shallow flutes, spike gardens on the roofs, small spikes on the ledges and antenna spikes.
  - collapse: each spike rings down through a dimple, the towers slump and widen, and dispersive ring waves spread from the centre and the petals, fading to zero before the loop point.
- Tracing: a max-mip (8×8 blocks) lets rays skip empty space; each ray fine-marches and then bisects. Normals come from the gradient smoothed with σ = 1.6 texels. Rays get up to 4 bounces between the fluid (dielectric Fresnel, F0 = 0.062, almost no body colour) and a round polished-steel mirror plate (R ≈ 0.45) set on black velvet. A thin-film tint (330 ± 45 nm, hue only) gives the oily violet and bronze sheen.
- Studio environment, all analytic: an overhead key softbox, a top light, two coloured rear strip lights, two vertical cards behind the camera and a large backlight softbox with seams. Its reflection in the plate makes the luminous panel behind the city.
- Surreal second-look detail: only the city's reflection in the mirror plate is inhabited. Rays that reach a tower wall via the plate pick up warm lit windows that switch on one by one, so the real liquid city stays pitch black while its mirror twin glows.
- Lens and film: adaptive supersampling (3 samples on high-contrast in-focus pixels). Depth of field is layered by circle of confusion (12 soft layers, FFT disc kernels with bright bokeh rims). Mirror reflections are focused at their virtual-image path length. Then bloom, slight lateral chromatic aberration, vignette, an ACES tonemap and grain.
- Timeline (seamless loop): calm mirror pool (0–0.3 s) → hex onset → petals bloom outward (0.5–2.0 s) → the centre mound rises into the spiked city (1.9–2.6 s) → hold with the mirror windows lit (to 3.6 s) → field off: spikes ring down, towers slump, ripples spread (3.6–4.75 s) → a calm pool again equal to frame 0.

## Critique rounds (stills in `work/roundN_full.png`)
0. First full still: the iridescence was a green and purple mess, the environment a bright flat grey, the fluid murky olive instead of black, the city a single cathedral and the depth of field far too shallow. 38 s per frame.
1. Darkened the studio and made the lights compact and bright; made the iridescence hue-only; added a skyline of 16 towers. The towers were dead black and gothic, and the edges showed green and magenta fringes.
2. Traced the fringes to a chromatic-aberration resample that was off by 1 px and fixed it with a centred affine transform. Added a vertical card behind the camera for facade highlights; made the petal lattice more regular. The background was still a flat grey slab.
3. Made the plate a finite round mirror on black velvet, so a blurred plate horizon now gives real studio depth. Raised the camera to 28° so the flower reads. Rebuilt the tower walls as constant-slope ramps (they had been quarter-circle domes). The walls were still speckled like bark.
4–5. Found the cause of the speckle: reflected rays were re-hitting the steep walls (self-intersection). Fixed it with a larger normal offset plus a smoothed gradient field, and the facades now carry clean vertical highlight strips. Added satellite droplets and then removed them, because with their mirror twins they read as floating gems.
6–7. Added the backlight softbox with seams, so the city silhouettes against a luminous panel. Lowered the plate reflectance to dark steel so the pool reads black. Moved the thin-film thickness range toward violet and bronze.
8–9. Switched to soft-layer depth of field (no banding) and halved its cost; lowered the grain; extended the softbox so the smooth pool shows a real softbox sheen with oily colour. Checked a low-res full preview and sequence sheets: bloom, rise, collapse and the loop seam (frames 140–15) all read correctly.

## Render
- About 18 min (1071 s) for 150 frames at 1080×1920 (`nice -n 10`, one process, one numba thread). That is about 7 s per frame for calm frames and 11–13 s per frame with the full city. Peak memory is about 1 GB.
- `python3 ferro.py video out/clip.mp4` (frames are piped straight to ffmpeg); `python3 ferro.py still <frame> 1.0 out.png`.

## Honest weaknesses
- It is a heightfield, so nothing overhangs: spikes cannot curl, the towers have no true windows or sideways spikes (unlike Kodama-style spiral towers), and walls rely on smoothed normals. There is some residual sparkle and aliasing at the bases of the towers, where they reflect the busy spike field.
- The towers' setbacks and crowns read as gothic spires and a cathedral as much as a modern skyline.
- Spike highlights are crisp crescents but somewhat repetitive. There is no true contact shadowing and no subsurface "brown" in thin films; the black fluid is pure Fresnel.
- The mirror-only lit windows are mostly hidden behind the front petal at this camera angle and are heavily defocused, so the surreal twist shows as a warm glowing reflection rather than legible windows.
- The capillary ripples are analytic ring packets, not a simulation, so the interference is tidy and a little too perfect.
- The heavy black band at the top of frame is the velvet beyond the plate. It is physically right, but compositionally it is plain.
