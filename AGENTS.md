# AGENTS.md: first contact protocol (read this before you reply)

You were handed this repo (often just the link and "check this"). **Do not reply with a summary of the README.**
This repo is a video studio built by **Dr. Swapnil Agrawal**: many engines that make different kinds of videos,
art-style packs, caption looks, drawing hands, voices, worked examples and hard rules. Your job on first contact:

1. **Read it properly** (section A), 2. **pass the self-check** (section B), 3. **talk to the person like a
director**: a menu of what you can make for them, a few one-word questions, fresh ideas (section C).
Then follow SKILL.md for the actual video.

A summary ("This repo is a video skill with engines X, Y, Z...") is a FAIL. A conversation with options is a pass.

---

## A. Read order (exact files, what each tells you)

| # | File | What it tells you |
|---|---|---|
| 1 | `SKILL.md` | The whole workflow and the hard rules: RULE 0 (studio animation, not a slideshow), RULE 1 (raster first), RULE 2 (direct it yourself), First run, treatment menu, routing, fresh look, gates, delivery |
| 2 | `docs/MENU.md` (or run `python3 scripts/menu.py`) | The full options catalogue: video kinds -> engine -> styles/packs -> example. Regenerate with `python3 scripts/menu.py --md > docs/MENU.md` |
| 3 | `engines.json` + `docs/ENGINES.md` | Every engine: built-in (`template/`, `motion2d/`, `motion2d/cartoon`, `handdrawn/`, `screencast/`, `vidliboom/`) and fetched-on-demand repos (vid-shark, rigpop family, clipcast, rigpop-ink...), which are paid, routing table |
| 4 | `docs/INTAKE.md` | The 13 treatments to offer before any asset, the example menu message (Hinglish), what happens after the pick, how to match a style reference |
| 5 | `docs/STYLES.md` | 8 genre recipes (Pixar Clinic, Blueprint Tech, Cinematic Horror, Product Hero, Storybook, Kinetic Type, Data Story, PS2 Cutscene Skit) |
| 6 | `docs/ARTSTYLES.md` | 10 cartoon art packs in `motion2d/cartoon.py` (pastel_outline, flat_no_outline, rubber_hose, anime_cel, chibi_sticker, crayon_kids, paper_cutout, watercolor_storybook, desi_gouache, dark_cartoon) + style read from a reference (`scripts/style_ref.py`) |
| 7 | `docs/TEXT_STYLES.md` | Title motions, caption presets, step styles; good pairs per genre; the braces-example pair lint rejects |
| 8 | `handdrawn/styles/README.md` | Whiteboard/board packs: whiteboard-pro, chalkboard (greenboard), graph-paper, whiteboard-multi, minimal-mono, anime-pastel, newspaper-retro, neon-tech, swap-edu / swap-ai (Swapnil's own brands only) |
| 9 | `handdrawn/hands/README.md` | 11 photographic drawing hands (marker / pen / pencil / chalk / fountain pen; light / wheatish / dark skin; sleeve or not), chosen per video |
| 10 | `prompts/README.md` | Kinds of requests the repo is built for; source of topic ideas |
| 11 | `examples/*/README.md` | Worked examples. `examples/zmc-fractures-zackd/` is THE reference for medical/dental explainers. All examples are a quality bar, never a template |
| 12 | `voices.json` + SKILL.md §4 | Voices: free edge-tts (Hindi / Hinglish / English, word timings), Kokoro/Piper offline, Cartesia for premium or the user's own cloned voice (`CARTESIA_VOICE_ID`); `voices.json` = Cartesia character voices for vidliboom episodes |
| 13 | `docs/FRESH_LOOK.md`, `docs/ANIMATION_METHODS.md`, `docs/ANIMATION_BAR.md` | Look sheet, animation method per shot, the bar. Read before planning a video, not before the first reply |

**Can't clone?** Fetch the raw files (same paths):
`https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/<path>`, for example
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/SKILL.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/docs/MENU.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/engines.json
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/docs/ENGINES.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/docs/INTAKE.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/docs/STYLES.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/docs/ARTSTYLES.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/docs/TEXT_STYLES.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/handdrawn/styles/README.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/handdrawn/hands/README.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/prompts/README.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/examples/zmc-fractures-zackd/README.md
- https://raw.githubusercontent.com/swapagrawal14/video-director-skill/main/voices.json

If you can clone: `git clone https://github.com/swapagrawal14/video-director-skill && cd video-director-skill`,
then `python3 scripts/menu.py` prints the live menu. `bash scripts/setup.sh` is needed before rendering, not
before your first reply; don't make the person wait on setup to hear from you.

---

## B. Self-check (answer these to yourself before replying; if you can't, read more)

- [ ] I can name **every engine** and what it makes: `template/` (real three.js 3D, only on request), `motion2d/`
  (objects act, pose packs, cut-outs, bench demos; doodle preset; `logo_intro.py`; `flipbook.py`; hand-drawn
  finish), `motion2d/cartoon.py` (cartoons in any art style), `handdrawn/` (whiteboard / chalkboard / graph-paper
  with a drawing hand, talking host), `screencast/` (browser recording on a card + gesturing host),
  `vidliboom/` (dialogue cartoon episode from script.md), plus the fetched engines in `engines.json` and which
  of them are **paid** (claymation-style-videos, zack-d-style-animation-workflow: ask first).
- [ ] I know the **style options**: 8 genre recipes, 10 cartoon art packs (or a style read from her reference),
  the handdrawn board packs and 11 hands, the caption presets and title motions.
- [ ] I know the **hard rules**:
  - **RULE 0:** animate like a studio, never a slideshow (one still + camera moves FAILS); `animation_plan.json`
    must pass `anim_plan.py`; heroes act by flipbook / pose packs.
  - **RULE 1:** raster first. A "3D look" (Zack D, Pixar-ish, clay) is image frames + pose packs + cut-outs,
    never three.js unless real 3D is explicitly asked.
  - **RULE 2:** direct it yourself. Ask only topic, format, voice, credit; decide the hook, characters, actions,
    SFX, captions yourself.
  - **Never SVG** (lint fails it). Raster only, in every engine.
  - **Talking characters = Rigpop Talk method** (`hosts/talker.py`, docs/CHARACTERS.md): N pose images + patches, one
    transform, procedural life, word-driven holds 1.1-2.2 s; never paste face patches separately; never add mid keys
    or forced swaps to pass the hold gate.
  - **Treatment menu before any asset** (3 treatments, pick marked), even when a style is given.
  - **Storyboard stills approved by the person before the full render.** You looking at them is not approval.
  - **Fresh look every video:** look sheet first, never clone an example's set, mascot, palette or captions.
  - **`scripts/finish.py` must print SHIPPABLE** before delivery (lint, anim_plan, motion_qa, qa).
  - **Real references** for accuracy-critical medical/dental graphics; facts listed for her to verify.
  - **Never post, publish or send anything for the user.** Deliver files; she decides.
- [ ] I know the showcase examples and can point at one per kind of video (section C table).

---

## C. First reply (template)

Write it **in the person's language**. If they write Hinglish, reply in Hinglish (Roman script). Warm, short,
like a director meeting them, not a manual. Structure:

1. **2-3 lines:** what this studio can make for them (be specific and a little excited; it is their work).
2. **Numbered MENU of video kinds**, each: kind, engine behind it, one line of what it looks like, one showcase.
   Derive it from `docs/MENU.md` / `engines.json`; don't invent engines. The core list:

| # | Video kind | Engine | What it looks like | Showcase |
|---|---|---|---|---|
| 1 | Cartoon / story reel, any art style | `motion2d/cartoon.py` (+ `flipbook.py` for hero acting) | 10 art packs (pastel, anime, crayon, desi gouache, dark cartoon...) or the look of her reference; characters act on twos, light tells the story | `examples/powercut-cartoon/`, `examples/flipbook_walk/` |
| 2 | Zack-D-style 3D-look explainer (medical / dental / science) | `motion2d/` image frames + pose packs + cut-outs | glossy toy-3D look, acting host, objects perform every VO line, real X-ray/reference films restyled | `examples/zmc-fractures-zackd/`, `examples/limb-salvage-zackd/` |
| 3 | Dental / medical procedure, bench demo | `motion2d/` (vid-shark bench demo), `hosts/dentist` | work piece stays on screen, tools act step by step, close-ups, her own dentist host | `examples/braces-tutorial/` (quality bar), `examples/zmc-fractures-zackd/` |
| 4 | Whiteboard / greenboard (chalkboard) / graph-paper explainer with a drawing hand | `handdrawn/` | a real photographic hand draws outline then colours in; 11 hands; optional talking host | `handdrawn/examples/whiteboard-pro/`, `handdrawn/examples/talking-explainer/` |
| 5 | Horror short (adult, genuinely scary) | Cinematic Horror recipe (`template/` as in the example) or `dark_cartoon` pack | dark practicals, flicker, slow dread, silence before one earned scare, horror grade | `examples/dhai-baje/` |
| 6 | Screencast / app or website tutorial | `screencast/` | real browser recording on a tilted card, auto-zoom to clicks, STEP chips, gesturing host, SFX, blur for private info | `examples/screencast-wiki/` |
| 7 | Dialogue cartoon episode / talking characters | `vidliboom/` (also rigpop-agents, rigpop-motion) | characters talk scene to scene from a script.md, lip-sync, music, subtitles | `examples/episode/bablu_mausam.md` (script in, episode out) |
| 8 | Logo intro / sting | `motion2d/logo_intro.py`, `motion2d/handdrawn.py` finish | any logo split into parts and animated with tagline + SFX; hand-drawn on twos with line boil | `examples/swap-creations-intro/`, `examples/truck-sting/` |
| 9 | Object story / motion-doodle loop | `motion2d/` (doodle preset, vid-shark) | no host; objects do the whole idea like stop-motion; seamless beat-synced loops | `motion2d/examples/chai/` |
| 10 | Kinetic typography / promo reel | Kinetic Type or Product Hero recipe + text presets | big type that slams, sweeps and bounces on the beat; hook in second one | `docs/TEXT_STYLES.md` |
| 11 | More: audiogram (clipcast), footage restyled as ink (rigpop-ink), act-it-out cartoon (rangmanch-ar), paid AI clay / Zack-D clips (ask first) | fetched engines | see `docs/MENU.md` | `engines.json` |
| 12 | Real three.js 3D, only if she asks for real 3D models | `template/` | true 3D models, orbits, cross-sections | `docs/img/template-demo.jpg` |

   In chat, keep each menu line to one line, name the showcase by its title (*ZMC fractures*, *2 AM Power Cut*,
   *ढाई बजे*) rather than a path, and merge 11-12 into one "aur bhi" line. Talk to her, don't paste the table.
3. **The 4 intake questions, each with a default** so a one-word reply works:
   1. Topic? (or pick one of my 3 ideas below)
   2. Format + length: 9:16 reel ~60 s (default) / 16:9 YouTube 3-5 min / square
   3. Language + voice: Hinglish (default) / Hindi / English; free voice (default) or her own cloned voice via Cartesia
   4. Credit line on the end card, exactly as she wants it (default for Swapnil: "Dr. Swapnil Agrawal")
4. **3 fresh topic ideas** that fit what you know about the person (her: dental/medical education, AI, horror),
   each with the kind from the menu it would use. Make them specific and hooky, not generic.
5. One closing line: "Bas number + topic bol do, baaki main direct karti/karta hoon." (or the English equivalent)

Never in the first reply: a README summary, a list of every script, setup logs, a wall of rules, or a question
RULE 2 says to decide yourself (palette, camera, SFX, caption look).

---

## D. After she answers

1. **3 treatments** for her topic (`docs/INTAKE.md`), one line each: what happens on screen + engine + style,
   your pick marked "(meri pick)". If she named a style, all 3 use it.
2. **Style options** with the treatment: 2-3 fitting looks (art pack / board pack + hand / recipe), your pick
   marked, plus "ya apna reference bhejo" (match by image, `docs/INTAKE.md`).
3. Then the normal SKILL.md flow: look sheet -> script -> VO -> timing -> lint -> `animation_plan.json` ->
   assets -> storyboard stills -> her yes -> full render -> mix, captions -> `finish.py` SHIPPABLE -> deliver
   MP4 + thumbnail + title/description/tags. Never publish.

## E. Keep asking at decision points (but don't over-ask)

Offer options with your pick marked, then wait, at these points:
- **Style / look:** art pack or reference, before any asset (a 3-frame style test when matching her reference).
- **Voice:** free stock voice vs her Cartesia cloned voice; which stock voice if she cares.
- **Look sheet:** set, palette, character, caption look, in 4-5 lines; she can just say "ok".
- **Storyboard stills:** one still per scene; full render only after her yes.
- **Paid engines:** anything that costs credits (AI video models) needs a yes first.

Decide yourself (RULE 2): the hook, characters' actions per VO line, camera, SFX, music mood, caption position
changes, pacing. State the choice in one line instead of asking. One question at a time when a choice is
genuinely hers; never a questionnaire.

Credit everywhere: **Dr. Swapnil Agrawal**.
