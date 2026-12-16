# Genre recipes

Pick one. Each recipe sets camera language, pacing, overlays, music and type. Recipes are starting points: the colours, set and character come from this video's look sheet (`docs/FRESH_LOOK.md`), put into `project.json` `look` + `theme`.

---

## 1. Pixar Clinic (one option for tutorials & procedures, not the default for every dental video)
> Pick it only when it fits; most dental videos need their own set and palette (`docs/FRESH_LOOK.md`). Even with this recipe, build a new set, character and caption style: the example below is a quality reference only.
- **Look**: soft clearcoat plastics, warm key + cool rim, bokeh teal-to-peach backdrop, wooden bench + coloured mat. Chunky rounded models (typodont, organs, devices) slightly stylised but anatomically/technically correct.
- **Theme**: accent `#e2475b`, accent2 `#3b82c4`, highlight `#ffd23f`, background `["#24557a","#5fa6b8","#f2cfa8"]`.
- **Camera**: slow orbits 10–25°, push-in for every detail step, wide shot for "armamentarium"/parts.
- **Overlays**: step chip ("STEP 3 / 12 · BONDING"), 3D callout labels, timer badge for durations, list cards for rules.
- **Pacing**: 9–14 s scenes. Mascot at intro, rules, outro.
- **Music**: `calm` (or `upbeat` for younger audience), gain 0.5–0.6.
- **Example (quality reference only, never copy its set, mascot, colours or captions)**: `examples/braces-tutorial`. Using these exact theme colours needs `look.reuse_reason` or lint fails.

## 2. Blueprint Tech (engineering, software, systems)
- **Look**: dark navy `#0b1a2e` background (set `background` to three navy tones), cyan wireframe edges (`EdgesGeometry` + `LineBasicMaterial`) over matte solids, grid floor (`GridHelper`), glowing data packets (small emissive spheres moving along `CatmullRomCurve3`).
- **Theme**: accent `#22d3ee`, accent2 `#a78bfa`, highlight `#facc15`, bench/mat hidden (`bench.visible=false`).
- **Camera**: isometric-ish (`el` ≈ 0.6), smooth lateral tracks, exploded views (parts slide apart on their normals).
- **Overlays**: monospace-feel labels, code snippets on cards, flow arrows.
- **Music**: `lofi`.

## 3. Cinematic Horror (adult, genuinely unsettling)
- **Look**: near-black backdrop, single cold key light (`#9fb4ff`, low intensity) + flickering warm practical (point light whose intensity = noise(t) from a seeded table), heavy fog (`scene.fog = new THREE.FogExp2('#05070a', .012)`), desaturated grade (exposure .7), film grain + vignette drawn in the 2D overlay (pre-generate a few noise canvases, pick by frame).
- **Camera**: slow creeping dollies, low angles, long holds, a sudden whip/cut for the scare. Dutch tilt (camera.rotation.z) in tense beats.
- **Story**: cold open (strange detail) → normal world → wrongness escalates in 3 beats → reveal → unresolved sting. Never cartoon monsters; imply with silhouettes, doors, shadows, things that moved between shots.
- **Type**: no cute fonts; thin serif or condensed caps, white at 80% opacity, slow fades. No mascot, no progress bar, no step chips.
- **Audio**: `music.py horror` + `bash scripts/sfx_horror.sh <dir>/sfx` (sub drone, dark room tone, riser, stinger, heartbeat). Build → 0.5–1 s `mute` vacuum → stinger on the visual frame (docs/CRAFT.md §6).
- **Finish**: `grade.py --look horror --grain 14 --vignette 0.6 --ca 2` (optional `--bars 2.39`). Captions: `--style pop`, thin white, no yellow.

## 4. Product Hero (launch, promo, app demo)
- **Look**: studio cyclorama (light grey gradient), glossy hero product on a turntable, big soft area lights, reflections on floor (clearcoat floor plane).
- **Camera**: 360° turntable, macro push-ins on features, a final hero angle with logo.
- **Overlays**: bold feature callouts (one word + one line), price/CTA end card.
- **Pacing**: fast. 3–6 s shots, 30–90 s total. Cut on music beats: `beats.py` + `"beat_snap": true`. Grade `teal_orange --vignette 0.3`. Export youtube + shorts + square.
- **Music**: `upbeat` or `epic`.

## 5. Storybook (kids, fables, narrative)
- **Look**: toy-like world, pastel palette, everything round, characters with big eyes (reuse the mascot rig: eyes/lids/arms), paper-cut layers via flat planes at different depths for parallax.
- **Camera**: gentle side-scrolling tracks between "pages".
- **Overlays**: hand-written font (`fonts/caveat.ttf`) for narration text.
- **Music**: `calm`.

## 6. Kinetic Type (quotes, listicles, reels, shorts)
- **Look**: 2D first — draw typography in the overlay canvas, each word animated (scale-in with `back()`, slide, mask reveal), with a subtle 3D background (floating shapes, slow camera drift).
- **Format**: for reels set `width` 720 and use a 9:16 variant (change `H = W*16/9` and viewport in `_server.py`).
- **Pacing**: sync word appearance to VO: split `sub` into words and distribute over the scene's `vo` time.
- **Music**: `upbeat`.

## 7. Data Story (stats, finance, history)
- **Look**: clean white/cream backdrop, 3D bar/columns (`BoxGeometry` scaled by value with eased growth), lines as tubes, a globe from `SphereGeometry` with lat/long dots.
- **Rules**: every number on screen comes from a cited source; show the source in small text on the card.
- **Music**: `lofi` or `epic`.

## 8. PS2 Cutscene Skit (60 s comedy skits, recurring cast) -> `docs/PS2_SKIT.md`
- **Look**: a 2003 PlayStation 2 pre-rendered cutscene: low-poly characters with smooth shading, slightly glossy skin,
  soft bloom, muted colours, slight edge aliasing. Raster stills from an image model (3 keys per shot), animated by
  `motion2d/ps2.py` (exaggerated jaw flap, blinks, stiff head snaps), never image-to-video or three.js.
- **Cast**: an ORIGINAL recurring 4-person cast (`cast.json`): deadpan straight man ("Mm." + a dry rule), two loud
  panicking friends, one unbothered wildcard. Never copy another creator's characters.
- **Camera**: locked-off cutscene framings (close-up, two-shot, medium, over-the-shoulder; at most 2 wides), a hard cut on
  every line, no camera moves. ONE setting per skit.
- **Story**: 14-18 shots, one 3-12 word line each, escalation, a callback near the end, cold ending by the straight man.
  Title 3-6 words ending in "..." goes in the post caption (+ 1 emoji), not on screen.
- **Type**: `title_motion: none` + `captions_preset: ps2` (yellow bold, black outline, shouted word in CAPS).
- **Audio**: one Cartesia voice per character via env ids (Edge fallback voices), slowed + reverbed music bed very low.
- **Helper**: `python3 scripts/ps2_skit.py check | plan | voices | anchors | sync | music | captions | render`.
  Example: `examples/ps2-skit-dentist/`.

## 9. Retro Collage (myth-busters, listicles, recaps, hooks)
- **Look**: a new paper sheet on every beat (grid, cardstock, ledger, sky photo, black), torn photo cut-outs with paper borders, extruded caps that drop / blur in / zoom down, Win98 pop-up, 7-segment counter, icon tiles, grain + VHS.
- **Pacing**: hard cut about every 2 s on the VO, flash stutters on the biggest cuts, constant slow push-in on every sheet.
- **Kit**: `motion2d/collage.py` + `textures.py`; read `docs/COLLAGE.md`; demo `examples/collage-toothbrush-lies/`.
- **Music**: `lofi` or `upbeat`. The kinetic type is the caption.

## 10. Paper-Craft Stop Motion (procedures as a story, time passing, calm explainers)
- **Look**: layered cardstock diorama, one top-left key light, cast shadows that grow with depth, glowing cut-out windows, a paper hand that places pieces.
- **Pacing**: ~12–17 drawings a second with per-piece jitter, back-to-front pop-up builds, one push-through a frame into the next scene.
- **Kit**: `motion2d/papercraft.py` + `handrig.py`; read `docs/PAPERCRAFT.md`; demo `examples/papercraft-implant/`.
- **Music**: `calm`. Paper tags label the parts.

## 11. Flat Hands (how-to in N steps, recipes, product care)
- **Look**: soft flat pastel ground, flat props, a solid-colour cartoon hand (arm off the frame edge) doing every step, typewriter labels, number badges.
- **Pacing**: snappy (~24 drawings a second at 2–3 frame holds in motion), props overshoot in, the page scrolls to the next step instead of cutting.
- **Kit**: `motion2d/flathand.py` + `handrig.py`; read `docs/FLAT_HANDS.md`; demo `examples/flathands-brushing/`.
- **Music**: `upbeat`.

---

## Universal quality bar
- First 3 seconds must already be beautiful and moving (hook).
- Every scene has motion in 3D, not only text.
- Consistent palette and type across the whole video.
- Subtitles always readable (dark pill, ≤ 2 lines).
- End card: title ✓, one-line takeaway, credit.


## Finishing defaults per recipe
| Recipe | Grade | Captions | Exports |
|---|---|---|---|
| Pixar Clinic | `warm --mix 0.5` or none | engine `sub` (or `pop` for Shorts) | youtube + shorts cut of the best step |
| Blueprint Tech | `teal_orange --mix 0.5` | `karaoke` | youtube |
| Cinematic Horror | `horror --grain 14 --vignette 0.6 --ca 2` | `pop`, white only | youtube + shorts |
| Product Hero | `teal_orange --vignette 0.3` | `pop --upper` | youtube + shorts + square |
| Storybook | `warm --grain 6` | `karaoke` | youtube |
| Kinetic Type | none | the type IS the caption | shorts + portrait |
| Data Story | `bleach --mix 0.4` | `karaoke` | youtube + square |
| PS2 Cutscene Skit | baked by `motion2d/ps2.py` (outside footage: `ps2 --lowres 0.5 --bloom 0.35 --vignette 0.2`) | `ps2` | shorts (1080x1920) |
| Retro Collage | none (AnalogFinish is the grade) | the type IS the caption | shorts + portrait |
| Paper-Craft | none or `warm --mix 0.3` | paper tags, no burned captions | shorts + portrait |
| Flat Hands | none | typewriter labels | shorts + portrait |
