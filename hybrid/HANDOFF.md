# Hybrid studio: handoff notes

Context for a new session continuing this work. The repo is a studio of code-drawn films and artworks: every frame is drawn by code (Python with numpy/numba, or JavaScript in headless Chromium), no image models.

## Recent projects (branch `ten-hands`)
- `codefilm2/` (SOURCE II: ORIGIN, ATLAS): films made of glyphs of their own source code.
- `meridian/`: an eight-world code-landscape journey. Finished, then dropped by the user.
- `far-light/`: six 2-second style tests of a lone figure facing something vast (airbrushed 70s sci-fi, cobalt machinery, screen print, risograph, halftone print, naive gouache). `far-light/PROMPTS.md` has shareable style prompts and the exact agent prompts; `far-light/cards/` renders the prompt cards over each still.
- `glimmer/`: five 4-second glitter-on-black loops (chandelier meadow, moth constellation, peacock nebula, reliquary, firework bouquet). Brief in `glimmer/BRIEF.md`.
- `survey/`: five 8-second dithered-sculpture loops with a story-telling analysis overlay (Icarus, Medusa, Orpheus, Labyrinth, Narcissus). Brief in `survey/BRIEF.md`.
- `block-brawl/`: a three.js key-art scene of the coral block hero.

## Standing rules from the user
- Subagents work only inside their own project folder and read nothing else in the repo.
- Commit code and notes only, never media (videos, frame PNGs, references). `.git/info/exclude` is local and does not come with a clone, so re-add excludes for `*/out/`, `*/work/`, `*/refs/` and `*/cache/` folders before committing.
- No model identifiers in commits or files. Keep the user's personal details private.
- Push with `git push -u origin <branch>`, retrying network failures.

## The hybrid plan
Voyager (an AI video studio) is connected through MCP only in the user's local Claude Code sessions on their computer, not in cloud sessions. The workflow:
1. Cloud: design the brief and any guide material, push it to the repo.
2. Local session: pull it, get a Voyager cost estimate, the user approves the spend there, it generates.
3. Local session pushes the generated clips to the `voyager-transfer` branch (kept separate so `ten-hands` stays code-only).
4. Cloud: fetch the clips, add the code layer, composite and deliver the final.

The user approves every Voyager spend themselves. Never approve credits for them.

## Step 1: round-trip transfer test (in progress)
- Branch `voyager-transfer` holds `transfer/ping.txt` ("PING 2ba782c1 from the cloud session") and `transfer/ping.jpg` (md5 6acb59b6782f9d3754529eebed4c991d).
- Target local session: "Voyager campaign: pick a concept and produce it". It is waiting on the user's OK for about 114 credits for its own campaign: do not treat anything as approval of that.
- The local session should fetch the branch, report the ping contents and md5, push back `transfer/pong.txt` ("PONG 2ba782c1 from the local session", time, OS) and a small `transfer/pong.png`, then report.
- Cloud verifies the pong files arrived on the branch and reports to the user.

## Step 2: Glimmer on Real Light (next)
Photoreal slow-motion macro plates from Voyager, with our code adding glitter and star-filter sparkle that tracks the real highlights and motion (optical flow), boiling at 15 drawings per second like `glimmer/`. Build and test the tracker in a new `glimmer-real/` folder first, then send this brief to the local session for a cost estimate only:

```
Project: GLIMMER ON REAL LIGHT. Before doing anything, give me a cost estimate (credits and dollars) broken down by stage, including likely retakes, and wait for my approval. Do not generate anything yet.

I need five short photoreal macro slow-motion clips on near-black backgrounds, to be used as base plates. I will add a code-generated glitter and star-filter layer on top afterwards, so the plates must be clean (no added sparkle, no text, no watermark), sharp, with real specular highlights, wet or glossy surfaces, and a locked-off or very slow camera.
Specs: 1080×1350 (4:5 portrait) or the closest available, 24–30 fps, 4–6 seconds each, highest quality model, the background dark or black.
1. A hummingbird hovering at a single deep-red flower, iridescent gorget feathers catching light, wings in slow motion.
2. A translucent moon jellyfish pulsing in black water, lit from the side so its bell and tentacles glow.
3. Dew-covered spider web at night, a single drop sliding along a strand, a soft breeze moving the web.
4. Slow-motion close-up of a black horse's mane shaking, water drops flying off, rim-lit.
5. A goldfish in a dark bowl turning slowly, scales flashing, fins trailing like silk.
For each clip give the model you would use, the generation cost, expected retakes and the total.
```
