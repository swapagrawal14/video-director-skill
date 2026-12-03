# Hand-drawn / whiteboard engine (`handdrawn/`)

> Not the frame-by-frame finish: for on-twos boil, re-inked outlines and paper grain on motion2d/cartoon reels (`motion2d/handdrawn.py`), read `docs/HANDDRAWN_FINISH.md`.

Raster-only hand-drawn animation: no SVG, no vector shapes, no code-drawn doodles. Every element is a PNG
(AI-painted line art made with the pack's `imageStylePrompt`, or the user's own art) or text rendered from a real font,
and everything moves through masks. The look comes from the swap-studio **style packs**.

## What it gives you (`handdrawn/hd.py`)
| Function | Effect |
|---|---|
| `load_style(name)` | A pack in `handdrawn/styles/` (whiteboard-pro, graph-paper, chalkboard, whiteboard-multi, swap-edu, swap-ai, minimal-mono, anime-pastel, newspaper-retro, neon-tech) or your own copied from `_template`. `extends` works. |
| `paper(W, H, S)` | Paper or board background with fibre grain and a soft vignette |
| `DrawOn(png).frame(p)` | **Pen draw-on**: the ink lines grow along themselves (per stroke group, geodesic order), then the colour washes in |
| `boil(rgba, t)` | Hand-drawn line boil, redrawn 8 times a second |
| `text_img` + `write_on` | Text writes itself with a ragged ink edge |
| `marker_swipe` | Highlighter swipe behind a key word |
| `karaoke(...)` | Captions that pop the spoken word in the pack's accent colour (feed it words.json from TTS) |
| `end_card(...)` | Avatar, name writing on, handle |
| `encode(...)` | Frames to H.264 MP4, with optional audio |

## Pro whiteboard (hand + colour-in)
Demo: `handdrawn/examples/whiteboard-pro/render.py` (10 s, 16:9) · preview `docs/img/whiteboard-pro.gif`.

| Piece | What it does |
|---|---|
| `DrawOn(png, ink=S['inkMode']).pro(p)` | Returns `(rgba, tip)`. The black outline is drawn first by one continuous pen walk (pen lifts and travels between strokes), then the image's **own** colours are coloured in with marker rows that settle to the flat fill. `p >= 1` is the original PNG exactly. |
| `ink=` | `dark` black line art (default) · `pen` dark lines of any hue (blue pen) · `light` chalk lines (an opaque board picture gets alpha from brightness) · `alpha` every opaque pixel (text) |
| `DrawOn(text_img(...), ink='alpha', order='ltr').pro(p, 1.0)` | Hand-lettered text written left to right with the tip. `write_on_tip(rgba, p)` gives the tip for the old `write_on`. |
| `Hand(kind)` / `hand_for(S)` | Photographic hand PNG (`handdrawn/hands/`: marker, chalk, pen; tip anchor in `hands.json`) with soft shadow. The tool tip is pinned to the drawing tip every frame; wobble and a lagging lean rotate the hand *about* the tip, so it never leaves the line. |
| `HandPath(hand, [(t0, t1, tip_fn), ...])` | Enters from off-frame along its forearm before a draw, glides (lifted) between close draws, exits after. `tip_fn(t)` = frame position of `pro()`'s tip. |
| `accent_from(png)` | An accent colour taken from the picture's own fills. No fixed palette: titles and highlights follow the content. |

Which board: **whiteboard-pro** for general explainers (light grey board, black ink, marker hand); **chalkboard** for lessons and science (chalk dust board, chalk hand, `inkMode: light`); **graph-paper** for study notes, maths, planning (grid paper, blue pen hand, yellow highlighter). Generate pictures with the pack's `imageStylePrompt`: bold closed black outlines, flat fills in the subject's natural colours, plain background, no text. The Hand is opt-in: only packs with `"hand"` get one from `hand_for`, and the old `DrawOn.frame()` path is unchanged.

## Making a video
1. Pick a pack. Generate every illustration as a separate PNG with the pack's `imageStylePrompt`, using **bold dark outlines**, since `DrawOn` traces dark ink.
2. Make the VO and words.json with `scripts/tts_edge.py` or `scripts/tts_cartesia.py`.
3. Copy `handdrawn/examples/chai-doodle/render.py` and key each draw-on and write-on to the VO words.
4. Render with `python3 render.py <style> out.mp4`, then run `scripts/motion_qa.py out.mp4` and look at the strips before delivering.

`swap-edu` and `swap-ai` are Swapnil's own brand. Don't reuse them for anyone else; use a neutral pack or make a new one.

## Talking host (diff-patch face rig)
`handdrawn/examples/talking-explainer/` puts a painted cartoon host who talks and blinks under the pen draw-on scenes (a whiteboard tutorial-reel look). The mouth and blink frames are image edits of the one base drawing. Only the changed patch is pasted, so the body never drifts. Mouth shapes follow the VO loudness. Read its README.
