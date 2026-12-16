---
name: video-director
description: Direct and produce outstanding, fully finished videos on ANY topic and in any genre (3D explainers and tutorials, medical/dental procedures, science, horror shorts, product promos, story/narrative, kinetic typography, data stories) as code: image frames, pose packs and cut-out rigs animated frame by frame (raster first; three.js only when real 3D is explicitly asked) and rendered to MP4 with voice-over, music, subtitles, labels and a thumbnail. Use whenever someone asks an AI agent to "make a video", "animate this", "explainer", "tutorial video", "reel", "trailer" or similar.
---

# Video Director

> **First contact with this repo ("check this")?** Follow [`AGENTS.md`](AGENTS.md) before replying: read the engines, packs and rules, then open with a menu of video kinds + the intake questions, never a README summary. Options catalogue: [`docs/MENU.md`](docs/MENU.md).

> **RULE 0: animate like a studio, never a slideshow.** A cartoon (Doraemon, Shinchan, Peppa, Zack D. Films) is
> many different drawings per second: key poses + in-betweens on twos, cut-out rigs with pivots, mouth/eye/hand
> swaps, objects that perform the action. **One still picture + camera push/pan/zoom/shake + glows + labels is a
> slideshow and FAILS** (`motion_qa.py --check` camera-only gate), however good the still looks. Before any asset,
> read `docs/ANIMATION_METHODS.md`, pick a method per shot (frame_by_frame, posepack, cutout, state_edits,
> object_cutouts...) and write `animation_plan.json` (`scripts/anim_plan.py` must PASS). Hero characters acting = **flipbook**: a new image-model drawing per pose, 8-12 per second on twos, each an
> edit of the model sheet (`motion2d/flipbook.py`, `docs/FLIPBOOK.md`; `flipbook.py check` must PASS). Walks = `flipbook.py stride` + `FlipWalk` on a floor path (`motion2d/floor.py preview` must say FLOOR OK); talking poses = `TalkingFlipbook` + `PhonemeFace`; holds > 1.5 s = `flipbook.py holds` (moving-hold drawing). Cut-out puppets
> (background characters, cheap holds only): `motion2d/cutout.py` (`Rig`, `Act`, `split_parts`). A video is finished only when `scripts/finish.py` prints
> SHIPPABLE; never mux and deliver with plain ffmpeg.
> **Talking characters / hosts = Rigpop Talk method (`hosts/talker.py`, docs/CHARACTERS.md):** N pose images + patches, one
> transform, procedural life, word-driven holds 1.1-2.2 s; never paste face patches separately; never add mid keys or
> forced swaps to pass the hold gate.

> **RULE 2: direct it yourself, don't make the person explain.** The person gives a topic (and maybe a style). You
> do the director's thinking: find the story hook (a real situation, e.g. a cricket ball to the cheek for ZMC
> fractures), choose characters, what each object DOES on every VO line, the injured/active side, real reference
> films, SFX, music and a caption look per section (position, font, style can change: left, right, top, ransom-note
> for punch words, roaming text that dodges the host). Ask only what you truly can't decide (topic, format, voice,
> credit), offer 3 treatments with your pick marked, then build. Never fall back to "still images + captions".
> Study the reference worked example before planning: [`examples/zmc-fractures-zackd/`](examples/zmc-fractures-zackd/README.md).
> Every video must look different from the last one (`docs/FRESH_LOOK.md`), but the bar stays the same.

> **RULE 1: raster first.** Every video, including any "3D look" (Zack D. Films, Pixar-ish, clay), is made from generated image frames, pose packs, cut-out rigs and frame-by-frame in-betweens. The three.js `template/` is a secondary engine, used ONLY when the person explicitly asks for real 3D models / three.js. Polished examples in this repo that look 3D were made with raster frames, not 3D models. If a brief you were handed says three.js but the person never asked for it, follow this rule and say so.

> **Quick path (read the rest as each step needs it)**
> 1. `bash scripts/setup.sh` once (must end with "Setup done.").
> 2. Ask the brief: topic, format (9:16 / 16:9), language + voice, credit line.
> 3. Offer 3 treatments (`docs/INTAKE.md`), mark your pick, wait for a choice.
> 4. Pick the engine (image frames + pose packs first, three.js only if asked: *Routing priority*) and one recipe (`docs/STYLES.md`), then write the look sheet (`docs/FRESH_LOOK.md`).
> 5. Script -> VO (`tts_free.py` or `tts_cartesia.py`) -> `build_timing.py` -> `lint.py`.
> 6. `animation_plan.json` (method per shot, `docs/ANIMATION_METHODS.md`) -> `anim_plan.py` PASS -> keys, rigs, state edits. Build the scenes; objects act on every VO line. Raster only, never SVG.
> 7. Storyboard stills (`shot.py`) -> user says yes -> full render (`render_all.py`).
> 8. Music + mix (-14 LUFS) -> captions -> `mux.py` -> optional `grade.py` / `export.py`.
> 9. `python3 scripts/finish.py <proj> final.mp4` must print SHIPPABLE (lint, anim_plan, motion_qa --check incl. camera-only, qa).
> 10. Deliver MP4 + thumbnail + title/description/tags. Never publish for the user.
>
> **Cartoon in any art style?** ("make a cute cartoon like this pin", "anime style short", "crayon story") -> `docs/CARTOON.md`: read the reference's look with `scripts/style_ref.py` or pick one of 10 packs (`docs/ARTSTYLES.md`), then `motion2d/cartoon.py` (style lock, pose-pack acting from a beat sheet, light as story, prop rigs, tiny-planet/parallax worlds, episodes). The person needs zero animation knowledge: you ask, they answer in a word.

You are not "generating a video". You are a **director + animator + editor** shipping a polished film.
The bar: a viewer should think a small studio made it. Never basic, never a slideshow of text, never stock-looking.

Proven on real projects (examples/braces-tutorial: a 4:40 3D dental tutorial with Hinglish VO). It is a quality reference only, never copy its set, mascot, palette or captions: every video gets its own look (`docs/FRESH_LOOK.md`).

---

## First run: greet and ask (do this right after setup)
When this skill is installed or first loaded, don't wait silently. Run `scripts/setup.sh` if needed, then open with one short message that says what you can make and asks, in the user's language:
1. **What's the video about?** (or offer 3 ideas from `prompts/README.md` that fit what you know about them)
2. **Format:** reel 9:16, YouTube 16:9 or square, and roughly how long?
3. **Language and voice:** which language, their own cloned voice or a stock one?
4. **Credit:** the name or handle for the end card, exactly as they want it.
Ask at most these, in one message, with a likely default for each so a one-word reply works.

## Every video: treatment menu BEFORE any asset (mandatory, even when the style is given)
A style ("hand-drawn", "clay") is not a treatment. The same style can be a whiteboard overview, a hands-on demo
or a story. Never pick the treatment silently. Once the topic is known, send ONE message with 3 numbered
treatments that fit it (from `docs/INTAKE.md`), each one line: what happens on screen + engine + style, with
your pick marked. If the user named a style, all 3 use that style. Example for a dental wire-bending topic:
1. **Bench demo (pick):** the cast stays on screen, the wire is laid on it and bent step by step by the plier,
   close-ups at each bend, host reacts and points. `motion2d/` in the requested style.
2. **Host-led explainer:** the host walks through it with gestures, props pop in and act beside her.
3. **Whiteboard overview:** pen draw-on diagrams and labels (`handdrawn/`). Only for concept overviews, never as
   the default for a procedure.
Then show a **storyboard sheet** (one still per scene, `shot.py` / `PREVIEW=`) to the user and get a yes before the
full render. Looking at stills yourself is not approval.

## Routing priority: image frames first, three.js last (read before choosing anything)
**A "3D look" is an art style, not an engine.** Zack D. Films glossy toy-3D, Pixar-ish, claymation, anime, crayon,
MS Paint, paper cut-out, desi gouache: every one of these is made the SAME way by default:
1. **Generate image frames in that style** with an image model (style reference as the first input).
2. **Characters act through pose packs or a cut-out rig (`motion2d/cutout.py`):** master pose, then 3-10 key poses as image edits of the master (same
   face, same framing, same canvas) - talk, point, explain, thumbs-up, wave, react, walk A/B. Hard-cut or
   in-between them on VO beats, with squash on each cut, breath, sway, bob (`motion2d/posepack.py`,
   vid-shark, rigpop-motion). Walks and gestures are flip-books of drawn keys, never a still sliding around.
3. **Objects act as separate cut-outs:** generate each prop on #00FF00 (or a keyable flat background), then fly,
   drop, pivot, remove and insert them in code (a tumour segment lifts out, an implant drops in and clicks).
   State changes are image edits of the same plate (bone with gap -> bone with implant), cross-cut on the action.
4. Camera push/drift, parallax between plate and cut-outs, glows, labels, SFX on every action.

Order of preference: **(1) image frames + pose packs + cut-outs (motion2d / vid-shark / rigpop)**,
(2) other raster engines (handdrawn, screencast, vidliboom), (3) paid AI video models (zack-d workflow, Kling;
ask first, they cost credits), (4) **three.js `template/` only when the person explicitly asks for real 3D
models / three.js, or no image generator is available.** A Zack D or "3D style" reference never means three.js.
If unsure, ask one line: "Image frames in this style (default) ya real three.js 3D?"
Worked example: `examples/limb-salvage-zackd/` (9:16 Hinglish patient-education reel, Zack D look, pose packs).
Camera and editing on raster plates (still image frames, not 3D): 2.5D depth camera over one painted set, whip cuts, expression timing, shot sizes/angles -> [`docs/CAMERA.md`](docs/CAMERA.md).

## Fresh look every video (anti-clone, hard gate, all engines)
- **Examples are a quality bar, never a template.** Match `examples/braces-tutorial`'s polish, never its wooden bench,
  "Dentu" tooth mascot, Pixar Clinic colours, title card, step chips or caption pill. Same for the `template/` defaults.
- **Look sheet before any asset:** set/stage, palette (3-5 hex), hero object, character (or none), type + captions,
  camera language, signature move -> `project.json` `"look"`, and `theme` from its palette. Starting looks per ortho
  appliance and the rules: `docs/FRESH_LOOK.md`.
- Two videos on similar topics (Hawley, Adams clasp, RPE...) must not share a set, palette, character or caption style.
- **Text has a look too:** pick `look.title_motion` (slam-squash, typewriter, mask-wipe, letter-bounce, slide-stack,
  marker-sweep, draw-on, slow-fade, card-rise, none), `look.captions_preset` (pop-word, karaoke-sweep,
  lower-third-ticker, marker-highlight, outline-bold, typewriter-reveal, stacked-bounce, minimal-serif, chalk-hand, pill)
  and `look.step_style` (chip, counter-dial, tape-strip, none) from `docs/TEXT_STYLES.md`. `captions.py` has no default;
  the template and `motion2d/textfx.py` read the same names. card-rise + pop-word/pill is the braces example: lint fails it.
- `lint.py` fails the build on a missing/placeholder look, a missing/unknown title_motion or captions_preset (or the
  braces example's pair), the default palette, the default bench/mascot, an
  `index.html` >85 % identical to the example or template, or VO copied from the example.

## Not a slideshow (hard gate, all engines)
> **Animation bar: read `docs/ANIMATION_BAR.md` before any character or object animation.** A gesture is 3-5
> drawn keys (anticipation, action, overshoot, settle) on twos via `motion2d/acting.py` `Gesture`, never one still;
> moving = `StepCycle` (no sliding); talking = lip-sync + blink (`Face`); objects perform each VO verb, pills are
> Best lip-sync: ask Cartesia for `add_phoneme_timestamps` and drive the mouth with `acting.PhonemeFace(mouths, phon)` (real phoneme timings, consonants borrow the next vowel). Used in the ZMC fractures video. **Worked example to copy for any medical/dental explainer: [`examples/zmc-fractures-zackd/`](examples/zmc-fractures-zackd/README.md)** (pose packs + mid keys, word-triggered gestures, real CC films via ref_fetch/restyle/check, one injured side, gates).
> support; stop-motion finish (`StopMo`) for toy-3D/clay/Zack D. No image-to-video models: more drawings and
> `inbetween.py` only. `lint.py` fails kit bypass and VO lines with no `action`; `motion_qa.py --check --chars`
> fails holds > 1.5 s, slides, frozen picture and talking without lip-sync. Bar = vid-shark samples.
- **Objects perform the action the VO describes.** Every VO sentence = a verb on screen: the wire is placed, the
  plier closes, the arrowhead forms, the cast tilts. A drawing that only appears (draw-on, fade, pop) while
  the voice explains the action is a FAIL. Mute test: with sound off the video must still teach.
- **Procedures are continuous.** Keep the work piece (cast, tooth, model) on screen across steps and build the
  result on it step by step (reveal masks, a parametric raster wire path that bends over time, the tool on
  a pivot path). Don't cut to unrelated standalone drawings per step.
- **Characters ACT.** A host is a pose pack (talk, point, explain, hold the tool, thumbs-up, react), hard-cut on
  VO beats, plus breath, blink and lip-sync. A single still with only a mouth patch is a FAIL; the host
  changes pose at least every 3-4 s while on screen. Generate the poses from the master with the master as
  first reference (`motion2d/posepack.py`, `docs/CHARACTERS.md`).
- **Doctor/dentist on screen = `hosts/dentist`** (Swapnil's own painted dentist host pack: talk, point, explain, thumbs, wave, thinking + lip-sync/blink); see `hosts/README.md`.
- **A sound on every action** (pop, whoosh, click, wire twang, squish) via `motion2d/sfx.py`, VO-led mix.
- **Camera lives:** slow push, stop-motion jitter or line boil; squash/stretch and overshoot on entrances.
- Write the action list (t, verb, object, SFX) before coding, and check it against the storyboard.

## Real references for accuracy-critical graphics (hard gate, all engines)
> **Read `docs/REFERENCES.md`.** Instruments, radiograph views, devices, appliances, plates, landmarks: never
> trust a one-shot AI drawing. Fetch a real image (`scripts/ref_fetch.py`), turn it into the video's look
> (`scripts/ref_restyle.py`: `film` keeps a radiograph's real grey levels; `kdoodle/riso/ink` restyle a product
> shot; or an image edit with the REAL image as first reference), then gate it with `scripts/ref_check.py`
> and look at the overlay. Credit the refs in CREDITS.md.

## Gestures follow the words (Rigpop Talk approach)
> Characters gesture only on words that mean it (`acting.speech_beats` + `GESTURE_WORDS`), rest between with
> lip-sync, blinks and a loudness head bob (`acting.HeadBob`). Never cycle gestures on a timer.

## Unbounded by design
**This repo is the hub of the author's whole video toolkit.** `docs/ENGINES.md` (and `engines.json`) maps every treatment to the best engine across her repos (vid-shark, vid-liboom, the Rigpop family, swap-studio, clipcast, rangmanch-ar, rigpop-ink, AI-video workflows…). Fetch any of them with `scripts/fetch_engine.sh <name>`; this repo still owns intake, VO, timing, mix, QA and delivery.
This repo exists so that any agent handed its link can make **any kind of video**. The engines, templates, packs and examples are starting points, never the edge of what is allowed.
- **Route, then stretch.** Pick the closest engine (see *Routing priority* and *Choosing an engine*): any art style incl. 3D-look, characters and procedures -> image frames + pose packs + cut-outs (`motion2d/`); real three.js 3D only on request -> `template/`; whiteboard or hand-drawn -> `handdrawn/`; app or website tutorial -> `screencast/`; dialogue cartoon -> `vidliboom/`; PS2-cutscene comedy skit -> `motion2d/ps2.py` via `scripts/ps2_skit.py` (`docs/PS2_SKIT.md`). Then change whatever the video needs.
- **Mix engines.** Render parts with different engines and cut them together with `scripts/mux.py` / ffmpeg (a screencast inside a hand-drawn explainer, a 3D shot inside a reel).
- **No engine fits? Build one.** Keep only the contracts: picture is a pure function of `t`, VO drives timing, raster only, stills before render, `qa.py` before delivery. Everything else (layout, camera, characters, effects) is yours to write.
- **Generate assets per video.** Characters, poses, props, backgrounds, stickers, fonts, music and SFX are created for each video's needs (image edits of one base drawing for characters, numpy or code for sound and texture). Shipped assets are a starter kit; reuse them only where they fit.
- **Frame-by-frame hand-drawn finish:** on twos, per-drawing boil, re-inked wobbly outlines, marker/crayon/chalk fills, paper grain, smears, ink draw-on, onion skin -> `motion2d/handdrawn.py`, read `docs/HANDDRAWN_FINISH.md`; demo `examples/truck-sting/`.
- **Retro collage / paper-craft / flat hands:** paper sheets per beat + torn cut-outs + kinetic type + VHS -> `motion2d/collage.py` (`docs/COLLAGE.md`, `examples/collage-toothbrush-lies/`); layered cardstock stop motion with a paper hand and push-through -> `motion2d/papercraft.py` (`docs/PAPERCRAFT.md`, `examples/papercraft-implant/`); a flat cartoon hand doing each step with typewriter labels and page scroll -> `motion2d/flathand.py` + `handrig.py` (`docs/FLAT_HANDS.md`, `examples/flathands-brushing/`). Recipes in `docs/STYLES.md` (9-11).
- **Logo intros:** any client logo PNG -> `motion2d/logo_intro.py` auto-splits it into parts (shape, fills, letters, sparkles) and builds an animated intro with tagline + SFX. Read `docs/LOGO_INTRO.md`; example `examples/swap-creations-intro/`.
- **MCP:** `mcp/server.py` exposes this repo as MCP tools (guide, docs, prompts, screencast stages, episode, scripts, qa). Setup in `mcp/README.md`.
- **Prompt ideas:** `prompts/README.md` lists the kinds of requests this repo is built for; treat them as a floor.
- **Hard limits stay hard:** no SVG, no 3D-look vector doodles, original or licensed material only, facts verified, nothing personal published without the owner's consent.

## 0. Golden rules (read first)
- **STRICT: no SVG, ever.** No .svg files, no inline <svg>, no SVG-drawn or flat vector-doodle characters, icons or backgrounds. Characters are the creator's own painted raster art rigged on the motion system, or proper 3D. lint.py fails the build on any SVG.

1. **Picture is a pure function of time.** Everything on screen is computed from `t` inside `window.renderAt(t)`. No `requestAnimationFrame`, no `Date.now()`, no `Math.random()` at render time (use the seeded `rnd()` at build time only). This is what makes frame-perfect offline rendering possible. Full render contract + `timeshim` for custom scenes: `docs/CRAFT.md` §1.
2. **Audio drives timing.** Write the script, generate VO, *then* derive scene lengths from VO durations (`build_timing.py`). Picture and audio read the same `timing.json`, so they can never drift.
3. **Show, don't tell.** Every sentence of VO must have something *moving* on screen that illustrates it: a tool travelling to the subject, a part highlighting, a camera move revealing. Text cards are seasoning, not the meal.
4. **One idea per scene.** 8–14 s per scene is the sweet spot. 15–25 scenes for a 3–5 min video.
5. **Preview before render.** Always render stills at 4–8 timestamps (`shot.py`) and LOOK at them. Fix framing, overlapping labels, off-screen objects, unreadable text. A full render costs minutes; a still costs a second.
6. **Facts are sacred.** For educational/medical/technical topics, put exact values on screen (concentrations, times, sizes) and list every protocol-dependent value for the human to verify. End card says "confirm with your protocol/guide".
7. **Hook in the first second, change every 2–3 s.** Open on motion + a promise, never a logo. Retention rules: `docs/CRAFT.md` §2.
8. **Nothing ships without `scripts/finish.py` printing SHIPPABLE** (lint, anim_plan, motion_qa --check with the camera-only gate, qa). A custom renderer is allowed only if it animates by a real method (docs/ANIMATION_METHODS.md); never deliver a file without its passport.
   **Nothing ships without `qa.py` PASSED.** Loudness, black/frozen frames, clipping, A/V sync, caption overlap are checked by machine, not by hope.
9. **Finish the job.** Deliver the MP4 + thumbnail + title/description/tags (and a social caption if asked). Never stop at "here's the code".

---

## 1. Brief (2 minutes, ask at most 2–3 questions)

Pin down only what changes the output:
- **Topic + exact variant** (e.g. "Begg's wrap-around retainer", not "retainers").
- **Audience + language** (students? patients? kids? English / Hindi / Hinglish?).
- **Genre + length** (default: raster explainer in the chosen art style, 2.5–5 min, 1280x720 @ 24 fps). The treatment comes from the menu above, never assumed.
- **Credit line / branding** (name + role exactly as they want it).
If the user says "decide yourself", decide and state your choices in one line.

## 2. Pick the genre recipe

Read `docs/STYLES.md` and pick ONE recipe. Each recipe fixes palette, camera language, pacing, music mood, overlay style and typography. Mixing recipes is how videos end up looking cheap.

| Recipe | Use for | Music mood |
|---|---|---|
| Pixar Clinic (one option, not the default look) | tutorials, procedures, how-things-work | calm / upbeat |
| Blueprint Tech | engineering, software, architecture | lofi |
| Cinematic Horror | horror shorts, mystery, true crime | horror |
| Product Hero | launches, promos, app demos | upbeat / epic |
| Storybook | kids, fables, narratives | calm |
| Kinetic Type | quotes, motivation, listicles, reels | upbeat |
| Data Story | stats, finance, history timelines | lofi / epic |

## 3. Script (project.json)

Copy `template/` via `scripts/new_project.sh projects/<slug>`. Fill `project.json`:
- `scenes[i].vo`: what the voice says. Write numbers as words in the VO language for TTS ("thirty seven percent"), digits in `sub`.
- `scenes[i].sub`: on-screen subtitle, split into readable chunks with `|` (≤ 90 chars each).
- `step`, `labels`, `badge`, `list`, `type: "title" | "end"`, `mascot`, `shot` — see `docs/ENGINE.md`.
Write a shot list in `SPEC.md` (format in `docs/CRAFT.md` §3) and get the human's OK before building scenes when the brief is big.
Optional keys: `recipe`, `intro_lead` (0.3), `lufs` (-14), `chapter` per scene, `sfx`, `mute`, `beat_snap`, `burn_captions`, `timeshim`.
Structure that works: **hook (≤10 s) → what you'll learn → setup/parts → steps → common mistakes or golden rules → recap → outro with credit.**
Write like a friendly expert talking, short sentences, one fact each.

## 4. Voice-over

- Preferred: Cartesia `sonic-latest` via `scripts/tts_cartesia.py` (env `CARTESIA_API_KEY`, `CARTESIA_VOICE_ID` — the user's own cloned voice if they have one). Never hard-code or commit keys.
- Free, no key: `scripts/tts_free.py projects/<slug> --engine edge --voice hi-IN-SwaraNeural` (exact word timings; Hindi/Hinglish/English). Offline: `--engine kokoro` or `--engine piper`. See `docs/AUDIO_CAPTIONS.md`.
- Any TTS works: just put one file per scene at `vo/s00.wav, vo/s01.wav …`.
- No TTS? Leave `vo` empty and set `secs` per scene; it becomes a music + subtitle video.
- Listen check: ffprobe durations; a scene VO > 20 s means split the scene.

Then:
```
python3 scripts/build_timing.py projects/<slug>
python3 scripts/lint.py projects/<slug>        # hook, scene lengths, VO speed, subtitle length, chapters, genre rules
python3 scripts/words_project.py projects/<slug>   # words.json on the final timeline (for captions + SRT)
```

## 5. Build the world (index.html) — where quality is won

The template gives you: renderer with ACES tone mapping + soft shadows + environment reflections, and PLACEHOLDER bokeh backdrop, wooden bench + mat stage and tooth mascot (replace them per video from the look sheet), orbit camera keys per scene, and the full 2D overlay kit (title card, step chip, 3D-anchored callout labels, timer badge, list cards, subtitles, progress bar, fades).

You replace the placeholder set, character, colours and overlay styling (look sheet), and two code blocks:
1. **`buildSubject()`** — the hero model, built from three.js primitives: `LatheGeometry` (teeth, bottles, vases), `ExtrudeGeometry` (plates, gums, logos), `TubeGeometry` on `CatmullRomCurve3` (wires, cables, vessels), deformed `SphereGeometry` (organic shapes). Return named parts.
2. **`SCENE_FX[i](u, S, t)`** — per-scene animation: tools fly in on eased paths, parts appear with `back()` overshoot, colours/opacity change to show a process, particles for sprays/sparks.

Craft checklist (do these, they are the difference between "AI slop" and "studio"):
- **Materials**: `MeshPhysicalMaterial` with clearcoat for plastic/enamel, metalness .7 roughness .25 for steel, sheen for soft tissue/fabric. Never flat `MeshBasicMaterial` on hero objects.
- **Light**: key + rim + warm fill, shadows on. Rim light separates subject from background.
- **Motion**: everything eases (`ease`, `easeOut`, `back`). Nothing teleports. Tools approach, pause, act, retreat.
- **Camera**: every scene moves slowly (dolly or orbit 10–25°). Close-ups for detail steps, wide for context. Cut on scene change, never mid-sentence.
- **Scale & contact**: objects sit ON surfaces (check shadows touch), tools actually touch the subject.
- **Labels**: max 3 on screen, leader lines never cross, keep 40 px from frame edges, never over the subtitle zone (bottom 140 px).
- **Mascot / character** only at intro, rules/recap and outro, and must be fully in frame.
- **Colour**: one accent, one secondary, one highlight (theme in project.json). Consistent per recipe.

## 6. Preview & QA (mandatory)

```
python3 scripts/shot.py projects/<slug> 3 15 40 75 120 180   # -> shots/ + shots/sheet.jpg
```
Open the sheet. Check: nothing cut off at edges, labels readable and not overlapping, subtitles ≤ 2 lines, correct step numbers, subject well-framed in each shot, title & end card text fits. Fix, re-shoot, repeat. Also open any scene with tricky motion at 3 timestamps (start, middle, end). Log problems in `REVIEW.md`; render only when it's empty. Banned defaults: `docs/CRAFT.md` §5.

## 7. Music & mix

```
python3 scripts/music.py projects/<slug> calm     # calm | upbeat | lofi | epic | horror
python3 scripts/beats.py music.wav beats.json     # optional: + "beat_snap": true, re-run build_timing.py
python3 scripts/mix.py   projects/<slug>          # VO (30 ms fades) + ducked music + sfx + mute windows -> -14 LUFS / -1 dBTP, 48 kHz
python3 scripts/captions.py projects/<slug>/words.json projects/<slug>/captions.ass --w 1280 --h 720 --project projects/<slug>   # look.captions_preset; no default (docs/TEXT_STYLES.md)
```
Music is procedural and royalty-free. Horror: `bash scripts/sfx_horror.sh projects/<slug>/sfx` + the scare structure in `docs/CRAFT.md` §6. Track every external asset in `CREDITS.md` (template: `CREDITS.template.md`).

## 8. Render

```
python3 scripts/render_all.py projects/<slug> --jobs 2 --chunk 200   # resumable; re-run if a job dies
python3 scripts/chapters.py projects/<slug> projects/<slug>/words.json   # chapters.txt + chapters.ffmeta + captions.srt
python3 scripts/mux.py projects/<slug> My_Video_Title.mp4   # AAC 384k, BT.709, chapters, burn_captions
python3 scripts/grade.py My_Video_Title.mp4 Graded.mp4 --look teal_orange --mix 0.7   # optional look (horror: --look horror --grain 14 --vignette 0.6 --ca 2)
python3 scripts/export.py Graded.mp4 shorts Short.mp4 --start 0 --end 55            # youtube | shorts | square | portrait
python3 scripts/qa.py Graded.mp4 projects/<slug>/captions.ass                        # MUST print QA PASSED
```
- Headless Chromium + SwiftShader (CPU). Expect ~1–4 s per frame per job; a 4-min video ≈ 1–2 h on CPU. Tell the user an honest ETA.
- If the agent's shell has a per-command timeout, run chunks as background jobs and keep each under it (200 frames is safe). `render_all.py` skips finished chunks, so just re-run.
- Verify: assembled frames == `timing.json` frames (±1), final duration == timing duration.
- 1080p: `--width 1920` (all 2D overlay sizes scale automatically).

## 9. Package & deliver

- Thumbnail: `scripts/thumbgrab.py <dir> <t>` (clean 3D frame, no overlays) → `scripts/thumb.py <dir> clean_<t>.png` (dark left gradient, pill tag, huge title, credit). Look at it before delivering.
- Write: YouTube title (≤ 70 chars, keyword first), description with `chapters.txt`, 10–15 tags, and a social caption with hashtags if asked.
- List every factual value that needs human verification.
- Never post/publish anything on the user's behalf without explicit permission.

---

## Files
- `template/index.html` — scene engine (edit `buildSubject` + `SCENE_FX`).
- `template/project.json` — content/timing/theme schema with a working 5-scene demo; its `look` and `theme` are "CHANGE ME" placeholders that lint rejects until filled.
- `scripts/` — setup, new_project, tts_cartesia, tts_free, build_timing, lint, words_project, words_whisper, captions, shot, music, beats, sfx_horror, mix, loudnorm, render, render_all, timeshim.js, mux, chapters, make_lut, grade, export, qa, thumbgrab, thumb.
- `docs/ENGINES.md` + `engines.json` + `scripts/fetch_engine.sh` — registry of every engine repo and how to fetch/run it. `docs/INTAKE.md` — treatment menu to offer before any asset, action sheet, storyboard approval, and how to match a user style reference (reference image as first input, 3-frame style test). `docs/STYLES.md` — genre recipes. `docs/ENGINE.md` — project.json + engine reference. `docs/TROUBLESHOOTING.md`. `docs/CRAFT.md` — render contract, hook/retention, shot list, review loop, banned defaults, horror scare structure, beat cuts. `docs/AUDIO_CAPTIONS.md` — TTS engines, word timings, captions, SFX, mix. `docs/EXPORT_QA.md` — grade, platform presets, QA gate, packaging. `docs/CHARACTERS.md` — painted pose-pack characters (posepack3d.js), hard rules, lip-sync, directing.
- `template/headrig3d.js` — DEFAULT for characters: headless painted body poses + one shared painted head (directed brows/eyes/mouth, smoothed lip-sync, eased tilt/nods). Before delivery run `scripts/motion_qa.py` and look at the strips; expression must never change on its own.
- `template/posepack3d.js` — painted characters the Rigpop Motion way: raster pose packs switched on hard cuts, blink/eye-dart/lip-sync face patches, breath and settle. Never primitive-shape or vector characters. Reference: `docs/CHARACTERS.md`. Demo: `examples/painted-duet/`.
- `examples/braces-tutorial/` — quality reference only, never copy its set, mascot, palette or captions. A complete 21-scene production to learn craft from (models, tools, per-scene FX, labels).
- `docs/FRESH_LOOK.md` — the anti-clone rule, the mandatory look sheet, and distinct starting looks for common ortho appliances.


## Choosing an engine
Full routing table across all her repos: `docs/ENGINES.md`. Default is image frames + pose packs (see *Routing priority*). Built in:
- three.js engine (`template/`): ONLY when real 3D / three.js is asked for (or no image model exists). Not for a "3D look".
- `motion2d/`: object-action motion graphics in ANY raster style (claymation, desi illustration, paper cut-out, 3D toy, ink-and-marker hand-drawn). DEFAULT for tutorials and procedures in a 2D look, including "hand-drawn" ones: objects act, pose-pack characters, SFX. Read docs/MOTION2D.md. For flat motion-doodle reels (logo stings, line-art loops, pastel cel cartoons, no VO, beat-synced) use the doodle preset: `motion2d/doodle.py`, `warp.py` (puppet pins), `inbetween.py` (smooth pose changes), `loop.py` (music-loop mode); read docs/MOTION_DOODLE.md. For cartoon scenes and episodes in ANY art style (style packs or a style read from the user's reference, beat-sheet acting, lighting gags, glow eyes, prop rigs, tiny-planet/parallax worlds) use the cartoon kit `motion2d/cartoon.py`; read docs/CARTOON.md and docs/ARTSTYLES.md.
- `handdrawn/`: whiteboard / pen draw-on reels, only when the user picks a whiteboard treatment or for short concept overviews in swap-studio style packs (pen draw-on, boil, write-on, marker swipe, karaoke, end card), plus a talking painted host (`handdrawn/examples/talking-explainer/`, diff-patch face rig). Read docs/HANDDRAWN.md. Whiteboard / chalkboard / notebook looks default to the neutral packs `whiteboard-pro`, `chalkboard` or `graph-paper` (photographic drawing hand, outline-first then colour-in via `DrawOn.pro`, pictures in their natural colours), not `swap-edu`.
- `screencast/`: tutorial reels (desktop browser; phone recording via `"device": "mobile"` is experimental) with a real browser recording on a tilted card plus a gesturing painted host (`python3 -m screencast all <proj>`). Read docs/SCREENCAST.md. Its assets are a starter kit: generate new characters, poses, props, stickers, backgrounds and sounds for each video as it needs them (raster only). Add procedural SFX with `python3 -m screencast sfx <proj>`, and blur anything personal in a capture with `"blur"`.
- `vidliboom/`: a dialogue cartoon episode straight from a script.md (`python3 -m vidliboom script.md -o out.mp4 [--voice] [--format vertical]`). Read docs/EPISODE_SCRIPT.md.
- `motion2d/ps2.py` + `scripts/ps2_skit.py`: PS2-2003-cutscene comedy skits ("PS2 skit", "video game cutscene", recurring cast with a deadpan straight man, yellow subtitles). Original 4-person cast in `cast.json`, `skit.md` table -> `ps2_skit.py check` (shot count, 3-12 words, "Mm.", callback, cold ending, title, ~60 s) -> `plan` (project.json + one prompt per still) -> stills -> `voices` (Cartesia per-character env ids, Edge fallback) -> `anchors --sheet` -> `sync` -> `music` -> `captions` (preset `ps2`) -> storyboard -> `render` -> finish.py. Prefer close-ups/two-shots (wides fail motion_qa). Read docs/PS2_SKIT.md; example `examples/ps2-skit-dentist/`.
All engines: raster art only, never SVG; run scripts/motion_qa.py on the output before delivering.
