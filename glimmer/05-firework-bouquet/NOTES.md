# 05 · Firework bouquet

A right hand in a dark sequined velvet sleeve holds up a bouquet whose flowers are slow fireworks. Each bloom opens and folds back on its own cycle. A fuse pulse runs up the stems and makes the blooms flare. Sparks drip from the willow and peony onto the sleeve, and where they land they turn into tiny five-petal flowers that glow and then fade.

## Technique
- **Python + numpy + numba + scipy**, no image inputs. `kernels.py` has numba kernels that add light into an HDR float buffer: gaussian splats, anti-aliased polyline strokes (constant line density), star-filter flares and polygon-aperture bokeh discs.
- **Blooms (`scene.py`)**: each bloom is a set of star shells. A star has a 3D direction (Fibonacci sphere plus jitter), and its position follows a drag and gravity trajectory `r(a) = v(1-e^{-ka})/k + g·a²`. The trail is that trajectory sampled back in time. Shells can be flattened toward the view plane, rotated in 3D and **lobed**: speed is modulated by azimuth, `1-d + d·(½+½cos(nφ))^0.6`, so shells read as petals. Bloom types:
  - peony: 3 lobed shells (ruby → rose → gold) plus a pistil;
  - chrysanthemum: long fine rays, tilted into a flattened disc;
  - willow: strong drag and heavy gravity;
  - champagne kamuro: crackle and discrete glitter sparks;
  - amethyst goblet: a cone of directions;
  - emerald palm, small buds, and gypsophila sprays of tiny bursts on branching hair-thin stems.
- **Bloom motion**: the age `a` is driven by a periodic openness curve that opens fast and folds back slowly, so the firework literally runs backwards into a bud. Each bloom's phase is set by when the ignition wave reaches it plus a per-bloom offset. Stems are quadratic Béziers from the fist and sway periodically. Back-row blooms go into a separate buffer that is blurred by 1.3 px and dimmed.
- **Hand and sleeve**: a 2.5D height field built from ~25 round-cone capsules (fingers, knuckle bumps, thumb, back of hand, wrist, cuff, sleeve), joined with a smooth max. Skin detail adds joint creases, knuckle wrinkles, a thumbnail and fine noise. Folds are gaussian ridges across and along the arm, and the cuff gets rib bumps. Normals come from the gradient, with cavity AO from blurred height.
- **Hand and sleeve shading**: every bloom is a coloured point light behind and above the hand. Skin uses diffuse, subsurface tint, spec and rim terms, followed by a chiaroscuro curve that drops weak light into shadow. The velvet is near-black with a grazing sheen tinted by a thin-film cosine palette. Sequins are discrete micro-mirrors with jittered normals that glint when the half-vector lines up with a bloom light.
- **Depth planes**:
  - far: re-seeded micro dust plus ten tiny distant bursts;
  - mid: sharp subject, with defocused back-row blooms;
  - near: 15 large soft 11-blade bokeh discs that drift on circles.
- **Glitter layer, re-seeded every drawing**: about 4600 points importance-sampled from the 4x-downsampled light buffer, weighted by the travelling wave. Intensities are Pareto (heavy-tailed). Points above a threshold get star-filter flares: mostly 4-point at a shared filter angle, some 6- and 8-point with alternating arm lengths. Flares have a tapered cube-falloff profile, a core, a halo, and a red-long/blue-short chromatic fringe. A random subset of firework star heads also gets flares.
- **Light that travels**: a ring wave expands from the fist once per loop. It is a fuse pulse on the stems, it boosts glitter density and brightness, and it triggers each bloom's ignition flash, so light rolls up and out through the bouquet.
- **Smoke**: ridged, domain-warped value noise at quarter resolution, lit by the bloom light field. It rises by cross-fading two copies offset by one loop of drift, which keeps it seamless.
- **Boil**: re-randomised every drawing: star-head intensities, trail crackle, discrete sparks, ±0.35 px star jitter, hand-edge sub-pixel shift, sequin normal shiver, dust and glitter.
- **Post**: two-scale glow at quarter resolution, per-channel exponential tonemap so hot cores go white, a slight saturation boost, gamma 1/1.7 and faint grain.
- **Loop**: everything under the boil is a function of `t mod 4 s`. That covers openness, sway, wave, smoke phase, bokeh drift and the spark-landing events (each event's fall plus flower life fits inside 4 s).

## Critique rounds
1. **First full drawing.**
   - Weak: the hand looked like a salmon clay toy, lit frontally and too bright. The sleeve read as a pink sparkly sweater because the sequins were dense and uniform. Star heads were soft LED blobs, and the peony was a ball with no petals. Smoke looked like brown marble, the bokeh were heavy stock-photo hexagons, the leaves were clip-art outlines, and the left kamuro copied the right willow.
   - Changed: lights moved behind and above the hand for rim lighting; darker velvet; 2.5x fewer sequins; crisper heads with smaller halos; peony shells flattened with deeper, interleaved 7-lobe petals; smoke dimmed; fewer and softer bokeh; leaves rebuilt from 44 curved spark veins; brighter, bigger sleeve flowers.
2. **Second drawing.**
   - Weak: the hand was still a grey-mauve mannequin (median skin luminance measured at 0.06, a flat mid-grey after gamma). The left spray, as a cone, looked like a comet or sparkler wand. The bouquet was sparse between blooms.
   - Changed: a chiaroscuro curve on skin luminance and less wrap; the kamuro back to a crackling champagne sphere; gypsophila sprays added (wave-triggered tiny pops); skin creases, knuckle wrinkles, thumbnail and pore noise added; warmer skin.
3. **Four phases side by side.**
   - Weak: wave-only triggering bunched every bloom's peak together, giving an overcrowded rainbow with no focal point at t=0. The chrysanthemum competed with the peony, and the bokeh were grey and dull.
   - Changed: per-bloom phase offsets; peony R 252 against chrysanthemum R 165, which is also dimmer; rounder, more luminous bokeh with faint ring texture.
4. **Still read as clip-art.**
   - Weak: every bloom was a frontal sphere at the same focus.
   - Changed: the chrysanthemum tilted into a flattened daisy, the dahlia turned into an upward goblet of rays (trail runs to the base so it stays attached), and the back row defocused. Sleeve flower petals were made crisper and the cuff ribs finer.
5. **Animation checks** (sequence sheets, loop seam 58→59→0→1, smoke at 3x exposure).
   - Weak: the smoke was invisible. The first fix produced a uniform brown haze that killed the black. When the wave reached empty sky it dropped big white flares into pure black.
   - Changed: ridged, sparse, larger-scale smoke confined near the blooms at 0.06 strength; wave sparkle weight gated by local light.

## Render time
About 2.5–3.5 s per drawing at 1080×1350 on one core under `nice`. All 60 drawings with 2 workers took 77–134 s of wall time, depending on load from the other agents. Peak RSS is about 450 MB per worker. Encoding: 15 drawings per second, each held 2 frames, so 120 frames at 30 fps, H.264 CRF 18, yuv420p, faststart.

Files: `scene.py` (scene and geometry), `kernels.py` (numba drawing), `render.py` (one drawing; `python render.py still N`), `run_all.py` (renders all drawings and encodes `out/clip.mp4`).

## Honest weaknesses
- The hand is still a capsule model. Under the dark rim lighting it holds up, but the thumb is lumpy and the fist is a bit stiff and doll-like up close. There is no proper palm or finger-tip geometry, and the stems pass behind the fist rather than being visibly gripped.
- The fireworks are more convincing than the "flower" reading for some blooms. The peony, goblet and gypsophila read as flowers; the chrysanthemum and kamuro read mainly as fireworks.
- The bouquet still leans toward a uniform carpet of sparkle at the moments when several blooms are open at once. The colour script is wide (ruby, sapphire, gold, amethyst, emerald) rather than restrained.
- Stems are thin even lines; they read as wires more than plant stems.
- Bokeh discs are decorative and mostly sit at the frame edges. They don't overlap the subject much, so the front plane is weaker than the far plane.
- The landing flowers sit at fixed positions found from upward-facing normals, so some line up along fold ridges. They grow, but they don't sway.
- The smoke is very faint and mostly visible only near the brighter blooms.
