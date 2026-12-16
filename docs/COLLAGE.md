# Retro collage reels (`motion2d/collage.py`)

Kinetic-type reels on paper: a new paper sheet on every beat, torn photo cut-outs, extruded caps that drop / blur in /
zoom down, a Win98 pop-up that types, a 7-segment counter, social-style icon tiles, constant slow push-in, film grain
and VHS. Use it for listicles, myth-busters, "X is lying to you" hooks, stats, Spotify-Wrapped-style recaps. No
characters needed: the type and the cut-outs are the actors.

Demo: `examples/collage-toothbrush-lies/` ("Why your toothbrush is lying to you", 9:16, Hinglish VO, ~19 s).

## Why it works (frame study of a 57 s retro collage reference)
Measured frame by frame (mean absolute difference between neighbouring frames, 29.97 fps source):
- **Hard cuts about every 2 s.** ~25 distinct cut moments in 57 s; nothing dissolves. Every beat of the VO gets a new
  sheet (grid, terracotta, red, black, sky, mustard ledger), so the eye never settles.
- **Flash stutters.** Some cuts come as 3–6 cuts inside 0.4 s (e.g. 30.86 → 31.26 s, 45.18 → 45.51 s): new shot,
  old shot, white flash, new shot. `stutter(t, t_cut)` reproduces that burst.
- **Never still.** ~24 unique frames a second and only 21% near-identical neighbours: every sheet has a constant slow
  push-in (`breathe`, +4–6% over the shot), plus grain and a 1 px gate weave per frame, so even a "hold" moves.
- **Type is the motion.** Words drop with motion blur and land with a squash, blur in from 1.25×, zoom down from
  ~3× with a short trail, or rise from behind a mask; they stagger word by word on the VO (`Kinetic`).
- **Torn photo cut-outs.** Real-looking objects (money bag, phone, cassettes, a B&W photo) sit on the sheet with a
  white paper border, a ragged torn edge and a soft drop shadow (`paper_cutout`, `photo_print`).
- **Retro UI props.** A grey bevelled pop-up that types letter by letter with a caret, a red 7-segment counter in a
  black box, rounded icon tiles (`Win98Popup`, `counter_box`, `icon`; drawn here, no OS or brand assets).
- **Analog finish.** Grain, chroma shift, scanlines, a rolling tracking band, soft vignette (`AnalogFinish`).

## Kit
```python
import sys; sys.path.insert(0, 'motion2d')
from collage import Kinetic, paper_cutout, photo_print, label_bar, Win98Popup, counter_box, icon, breathe, stutter, AnalogFinish
import textures as tx
sheet = np.asarray(tx.grid_paper(1080, 1920, seed=2), np.float32)        # also paper(), ruled_paper(), sky(), gradient()
K = Kinetic('YOUR\nTOOTHBRUSH', 'drop', t0=0.4, sizes=[150, 200], face='condensed', extrude=12, max_w=840)
fr = sheet.copy(); put(fr, paper_cutout(brush_png, seed=1), 620, 1560, rot=-14, shadow=(14, 18, 16, 0.4))
K.draw(fr, t, 540, 960); fr = breathe(fr, t - t_shot, shot_len, zoom=0.05)
out = AnalogFinish(1080, 1920)(fr, t)                                     # uint8 RGB
```
- Kinetic presets: `drop`, `blur-in`, `zoom-down`, `mask-up`, `stack`, `slide-mask`, `type`; per word or per letter.
  `max_w` scales the widest line down so extruded caps + squash + push-in never touch the frame edge (keep ≤ 840 px
  on a 1080 frame).
- Fonts: Archivo Black (`grotesk`), Anton (`condensed`), VT323 (`pixel`); OFL licences in `fonts/licenses/`.
- Photo cut-outs come from the image model (or the user's own photos), keyed to RGBA; never SVG.

## Directing rules
1. One sheet per VO beat; cut on the word, add a `stutter` on the 2–3 biggest cuts only.
2. The on-screen words ARE the captions: short caps, ≤ 3 words a card, every claim verified.
3. Push-in on every sheet; nothing sits frozen for more than a beat.
4. Signature gag per video (here: the polygraph needle spikes when the brush "lies").
5. `finish.py <proj> final.mp4` (no `--chars`: there are no characters) must print SHIPPABLE.

Credit: Dr. Swapnil Agrawal.
