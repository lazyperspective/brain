# SOURCE: the edit

40.0 s, 1200 frames at 30 fps (frame k is shown at t = k / 30). 120 BPM: a beat every 0.5 s and a bar every 2.0 s. **Enter falls on the first downbeat at 0.5 s**, so bar *n* starts at `0.5 + 2(n-1)` s and the half second before Enter is the pickup in which the caret types `run()`. Forty seconds is exactly twenty bars, so the film loops on the grid. The last frame (k = 1199) is identical to frame 0.

The machine-readable versions are `plan/edit.json` (scenes, boundaries, events), exported from `src/timeline.py`, and `plan/beats.json` (every beat, every musical hit, the chords, and per-frame energy curves), exported by `audio/score.py`. `src/timeline.py` is the source of truth.

## Scenes

| # | scene | module | owner | start | end | frames | bars | length |
|---|---|---|---|---|---|---|---|---|
| 1 | THE EDITOR (hook) | `src/scenes/editor.py` | lead | 0.0 | 2.5 | 0–74 | pickup + 1 | 2.5 s |
| 2 | THE DEEP | `src/scenes/deep.py` | A | 2.5 | 10.5 | 75–314 | 2–5 | 8.0 s |
| 3 | THE MENAGERIE | `src/scenes/menagerie.py` | A | 10.5 | 16.5 | 315–494 | 6–8 | 6.0 s |
| 4 | ABSTRACTION (the drop) | `src/scenes/abstraction.py` | B | 16.5 | 22.5 | 495–674 | 9–11 | 6.0 s |
| 5 | THE CATHEDRAL (hero) | `src/scenes/cathedral.py` | C | 22.5 | 36.5 | 675–1094 | 12–18 | 14.0 s |
| 6 | RETURN (loop) | `src/scenes/return_.py` | lead | 36.5 | 40.0 | 1095–1199 | 19–20 | 3.5 s |

The treatment's "about 3, 10, 17, 23, 36 s" moved by at most half a second so that every join lands on a downbeat.

## Boundaries (the joins)

| id | time | frame | state | from → to | defined by |
|---|---|---|---|---|---|
| B0 | 0.0 / 40.0 | 0 / 1199 | **home**: every glyph at its line and column, the caret lit on the last line, `run()` not yet typed | return → editor (the loop) | `boundaries.home(t)` (fixed) |
| B1 | 2.5 | 75 | **weightless**: the codebase lifted off its page as floating ribbons of code over a dark plain, camera laid back 56° and still drifting | editor → deep | `boundaries.weightless(t)` (fixed) |
| B2 | 10.5 | 315 | **breach**: A's own choice, inside A | deep → menagerie | `deep.final_form(t)` (A) |
| B3 | 16.5 | 495 | **stag**: A's stag at rest, antlers grown | menagerie → abstraction | `menagerie.final_form(t)` (A), stand-in until then |
| B4 | 22.5 | 675 | **tunnel**: every glyph on concentric rings of text along +z, camera flying down the axis at 1600 px/s | abstraction → cathedral | `boundaries.tunnel(t)` (fixed) |
| B5 | 36.5 | 1095 | **cathedral**: C's cathedral at rest after the finale | cathedral → return | `cathedral.final_form(t)` (C), stand-in until then |

Every scene **ends** in its boundary state and every scene **starts** by transforming the previous one. See `SCENE_GUIDE.md` for the exact contract.

## Transitions (all of them are the glyphs flying, never a cut)

| at | transition | who | character |
|---|---|---|---|
| 0.5 | page → weightless | lead | Enter. A ripple leaves the caret at 1700 px/s; each line peels off the page from the end nearest the caret, flashes, goes ExtraLight and rises to its own height as a slowly rippling ribbon. The camera cranes back 56° over the plain from 0.65 s. |
| 2.5 | weightless → ocean | A | **pour / rain**: the floating characters rain down onto the plain, which becomes the swell; the camera sinks below the surface. |
| 10.0–10.5 | breach → murmuration | A | **shatter**: the breach splash scatters into a flock of character-birds on the downbeat. |
| 11.5, 12.5, 13.5, 14.5, 15.5 | animal → animal | A | **murmuration**: each morph is one fluid flight of the same glyphs, landing on the beat. |
| 16.5 | stag → flow | B | **shatter on the drop**: the antlers fracture into a flow field of syntax colour. |
| 17.5–21.5 | motif → motif | B | flow, sphere (turns inside out at 18.5), interference (19.5), mandala (20.5), tunnel (21.5): each change on a beat. |
| 22.5 | tunnel → square | C | **wind / pour**: the tunnel's rings open outward onto a night square; the glyphs stream into the facade, the crowd and the square. |
| 36.5 | cathedral → home | lead | **reverse murmuration**: a ripple of lift-off from the heart of the facade (echoing the caret's ripple), a flock that unfolds into the page, landings converging on the caret, `run()` swallowed by the caret. |

## Beat-locked events

The score sounds every one of these. Pictures must hit them on the frame (`frame = round(t * 30)`).

| t | frame | bar.beat | scene | event | sound |
|---|---|---|---|---|---|
| 0.10, 0.17, 0.24, 0.33, 0.40 | 3, 5, 7, 10, 12 | pickup | editor | caret types `r u n ( )` | key clicks |
| **0.50** | 15 | 1.1 | editor | **ENTER**: caret drops a line; the ripple of lift-off leaves the caret | heavy key, church bell (D4) |
| 0.6–2.5 | | 1 | editor | glints as the ripple passes; camera lays the page back | airy pad, glass droplets |
| **2.50** | 75 | 2.1 | deep | B1: the characters begin to rain | droplets in Dm9 |
| 3.50 | 105 | 2.3 | deep | the swell forms | noise swell |
| **4.50** | 135 | 3.1 | deep | the humpback enters | whale call |
| 5.50 | 165 | 3.3 | deep | the manta banks past in the foreground | whoosh, short call (5.7) |
| **6.50** | 195 | 4.1 | deep | the bait ball swirls and splits | whale call |
| 7.50 | 225 | 4.3 | deep | push into the whale's eye: legible code | swell |
| **8.50** | 255 | 5.1 | deep | pull out; the whale turns upward | whale call |
| 9.5–10.5 | | 5.3–4 | deep | the breach | riser |
| **10.50** | 315 | 6.1 | menagerie | B2: splash scatters into a murmuration | cymbal, spray of droplets; plucked arpeggio starts |
| 11.50 | 345 | 6.3 | menagerie | morph: galloping horse | swoosh + chime |
| **12.50** | 375 | 7.1 | menagerie | morph: leaping tiger | swoosh + chime |
| 13.50 | 405 | 7.3 | menagerie | morph: hummingbird at a flower | swoosh + chime |
| **14.50** | 435 | 8.1 | menagerie | morph: koi circling | swoosh + chime |
| 15.50 | 465 | 8.3 | menagerie | morph: stag; antlers grow like branching code until 16.5 | swoosh + chime, hats build, riser |
| **16.50** | 495 | 9.1 | abstraction | **THE DROP**: antlers fracture into a flow field (B3) | kick, crash; four on the floor from here |
| 17.50 | 525 | 9.3 | abstraction | a sphere of code forms and rotates | kick |
| **18.50** | 555 | 10.1 | abstraction | the sphere turns inside out | kick + snare |
| 19.50 | 585 | 10.3 | abstraction | interference waves | kick |
| **20.50** | 615 | 11.1 | abstraction | a sacred-geometry mandala blooms | kick + snare |
| 21.50 | 645 | 11.3 | abstraction | rings of text form a tunnel; the camera dives in | kick fill, riser |
| **22.50** | 675 | 12.1 | cathedral | B4: the tunnel opens onto a night square | organ (Dm), timpani |
| **24.50** | 735 | 13.1 | cathedral | the full facade; crane up the spire | organ (B♭) |
| **26.50** | 795 | 14.1 | cathedral | light show: scanning lines trace every arch | organ (F); synth bass pulses in 16ths |
| **28.50** | 855 | 15.1 | cathedral | the stones fall out of the wall and rebuild | organ (C) |
| **30.50** | 915 | 16.1 | cathedral | push into the rose window: kaleidoscope; stained glass floods the windows | organ (Gm) + choir |
| **32.50** | 975 | 17.1 | cathedral | colour waves climb the spire; the building breathes and turns transparent | organ (B♭ → A at 33.5), choir, timpani and snare rolls |
| **34.50** | 1035 | 18.1 | cathedral | **FINALE**: the whole facade bursts into colour; the crowd lit by it | tutti in **D major**: organ with 32' pedal, choir, timpani, crash |
| **36.50** | 1095 | 19.1 | return | B5: every glyph lifts off the cathedral | a falling glissando of plucks |
| 37.9–39.36 | | 19.4–20.3 | return | glyphs land home, converging on the caret | a cascade of key clicks (densest 38.5–39.2) |
| 39.22–39.36 | | | return | `r u n ( )` swallowed by the caret | five clicks |
| 39.45–40.0 | 1184–1199 | | return | the editor at rest; caret blinks, lit on the last frame | room settles to silence |

The organ melody (top voice, bars 12–17): D5 · E5 | F5 D5 | C5 · A4 | G4 E5 | D5 · B♭4 | F5 E5 | (bar 18) F♯5: the Picardy third.

## Harmony

| bar | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| start (s) | 0.5 | 2.5 | 4.5 | 6.5 | 8.5 | 10.5 | 12.5 | 14.5 | 16.5 | 18.5 | 20.5 | 22.5 | 24.5 | 26.5 | 28.5 | 30.5 | 32.5 | 34.5 | 36.5 | 38.5 |
| chord | Dsus2 | Dm9 | B♭maj7 | Gm9 | A7sus4→A7 | Dm | B♭ | Gm→A | Dm | B♭ | Gm | Dm | B♭ | F | C | Gm | B♭→A7 | **D** | D | (clicks) |

## Dynamics (short-term loudness by section, measured)

editor −14.8 LUFS · deep −16.5 · menagerie −14.3 · abstraction −11.5 · cathedral (bars 12–15) −16.1 · (16–17) −13.5 · finale −10.2 · return −15.3 → −17.4. Integrated −14.0 LUFS, true peak −1.4 dBTP (−1.2 dBTP after AAC encoding in the muxed film).
