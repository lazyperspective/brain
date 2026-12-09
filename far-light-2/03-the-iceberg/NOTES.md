# 03 · The Iceberg (autochrome, c. 1910)

## Technique
- `berg.py` (numba, 2 threads): a signed-distance iceberg, sphere-traced once. The silhouette is an asymmetric two-tower profile with a skewed pointed arch cut through it. On top of that sit cellular (Worley F2−F1) vertical flutes at three scales that start at ragged heights, ridged-noise fracture facets, a wave-cut notch at the waterline, base grottos and blue meltwater bands. Shading uses multi-scale AO, a soft shadow from a low rosy sun, bluish sky light and height-dependent fog. A second pass traces the mirror reflection for every water pixel. Both passes are cached as linear radiance (≈80 s at full res).
- `render.py`, per frame: water slopes come from deep-water waves with periods 2/n s, band-limited by pixel footprint. They drive screen-space reflection lookups (vertically smeared, like a long exposure) and Fresnel. On top of the water go drifting fog wisps (two drifting copies cross-faded so they loop), a vector-drawn rower whose mirrored reflection stays attached at the waterline, oar-drip ripple rings, arch drips, and gulls on a shared circle (each moves one slot per loop).
- Autochrome plate: the scene is pushed toward saturation, then goes through a lens that is soft and low-contrast (blur grows toward the edges, plus veiling glare and vignette). It is exposed through three filter sensitivities (orange, green, violet) with a reversal tone curve. Each filter's transmission is then shown through a **locked** coverage map of starch-grain clumps (three-colour mottle that stays fixed, with carbon-black packing). Last come a warm cream normalisation, a varnish-brown edge falloff, plate density/colour mottling, and fixed dust, hairs, pinholes and a faint scratch. The grain never re-randomises; only the scene under it changes.

## Critique rounds (still)
1. **r1**: the grain was a literal 1-px Voronoi of saturated dyes with big clumps. It read as RGB confetti with no image. Switched to sub-pixel grain statistics (each pixel averages dozens of grains, so what shows is clump mottle). The dye balance was lavender, so it is now auto-normalised to a warm cream white.
2. **r2**: it read as an autochrome but was milky and washed out, with blown pinkish highlights, a scratch that looked like a ruler line, and wobbly CG-looking reflections. Changes: denser exposure (×0.8), tone gamma 1.25, glare 16%→7%, a stronger warm vignette, smaller blemishes, a calmer swell, and an anisotropic blur on the reflections.
3. **r3/r4**: the colour was almost monochrome grey-lavender, because the warm cast ate the blues. Fixes: bluer sky light and zenith, glacial-blue albedo in cavities, greener water body and reflection tint, scene saturation pre-boost of 2.1, and a less yellow white point. The boat's reflection had detached from the hull (standing swell plus large oar-ripple slopes): the ripples were cut to a sixth, the swell removed, the reflection displacement damped near the waterline, and fog kept behind the boat.
4. **r5–r8**: stronger plate mottling gave the patchy green and rose cast of real plates. The flutes looked like dripping candle wax, so flute onsets were made ragged and gradual and the large flute was halved.
5. **r9/r10**: added ridged-noise fracture facets and fine roughness, so the ice now looks hewn rather than plastic. The gulls were invisible under grain and edge blur, so they were brought closer as tapered silhouettes. Pinholes were made fewer and irregular.

Loop check: lossless frame 59→0 differs by 0.23 (same as any adjacent pair). In the encoded MP4 the seam step is slightly larger than a normal frame step (see weaknesses).

## Render time (4-core box shared, `nice`, 2 threads)
- Static ray-march: about 80 s. Each frame (composite plus autochrome): about 4.1 s. Full clip: about 250 s. Total about 5.5 min.

## Known weaknesses
- **Loop seam:** H.264 re-codes the grain at the loop's I-frame. The mean step 59→0 is about 1.0/255, against about 0.28 for other adjacent frames (low frequencies: 0.37 against 0.2), so the grain may twinkle faintly once per loop. `-tune grain` reduced this but did not remove it.
- **Grain colour:** yuv420p chroma subsampling softens much of the grain's colour. At 1:1 the MP4 grain is less colourful than `still.png`.
- **Small motion:** the arch drips and oar drips are tiny. They read as faint glints in motion more than as visible drops. The fog drift is gentle and only noticeable in the arch and along the waterline.
- **Berg crest:** the summit still has a slightly soft, "snow-blob" quality.
- **Arch interior:** the inner wall is fairly featureless in deep shade.
- **Boat:** the hull and oars are simple vector silhouettes under the grain. They read as a photograph only because of their size.
