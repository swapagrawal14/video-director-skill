# Flat-hands step videos (`motion2d/flathand.py` + `motion2d/handrig.py`)

Recipe-style flat 2D motion graphics where a solid-colour cartoon hand does every step: squeeze, brush, pour, cut,
press, point. Flat props, typewriter labels, number badges, a soft pastel ground, and the page scrolls to the next step.
Best for "how to in N steps" (brushing, flossing, aligner care, mouthwash), product how-tos, recipes.

Demo: `examples/flathands-brushing/` (brushing in 4 steps, 9:16, Hinglish VO, ~19 s).

## Why it works (frame study of a 24 s flat-hands recipe reference)
Measured frame by frame (mean absolute difference between neighbouring frames, 60 fps source):
- **About 24 new drawings a second at 2–3 frame holds.** Holds are almost all 2 or 3 frames at 60 fps (≈20–30
  drawings/s while something moves; 17.5 unique frames/s averaged over the whole clip including still beats). Fast,
  snappy, but still visibly drawn, not tweened at 60.
- **Arm off the edge.** The hand's forearm always runs off a frame edge, so the body is implied and the hand can reach
  anywhere (`HandRig` extends the arm far past the edge).
- **Overshoot props.** Props slide in with a back-ease overshoot and react with squash (a tube dents, a glass tips)
  (`slide_in`, `squash_pop`).
- **Vertical page scroll.** No cuts inside the video (the study found zero hard cuts): the whole layout slides up to
  the next step with a small overshoot (`Scroll`).
- **Typewriter labels.** A thin rounded label types on letter by letter, holds, and deletes letter by letter when
  the step ends (`type_label`); number badges pop in with overshoot and a timer ring (`badge`).
- Actions are several drawn keys with spacing (hold → squeeze → hold, 3–4 strokes for brushing), never one still
  sliding about (`handrig.verbs`).

## Kit
```python
from flathand import pastel_bg, type_label, badge, slide_in, ribbon, Scroll, squash_pop
from handrig import HandRig, HandTrack, verbs
rig = HandRig({'open': im0, 'brush': im1}, edge='right', grip={'open': (220, 300), 'brush': (180, 330)})
keys = verbs.enter('open', (1400, 900), (600, 900), t0=0.2) + verbs.circles(['brush'], (560, 980), 30, t0=1.0, dur=2.0)
tr = HandTrack(rig, keys, tween=True)
fr = pastel_bg(1080, 1920, '#CFE9DF', '#BFE0D4'); tr.draw(fr, t)
put(fr, type_label('Fluoride toothpaste', t - 0.2, t_out=3.0), 540, 260)
```
Hands are a pose pack: image-model edits of ONE master hand with the forearm cut by an image edge; `HandRig` registers
them to one arm thickness and one grip pixel so swaps and flow in-betweens don't jump. Measure grips once per pose.

## Directing rules
1. One action per beat, performed by the hand; the label names it.
2. Draw on twos (12/s) for holds and ones/twos for fast actions; repeated strokes vary their spacing.
3. Scroll between steps, never cut. Labels type on and delete.
4. `HandTrack.log()` into the MotionLog so `motion_qa.py --check` sees the drawings; `finish.py` must print SHIPPABLE.

Credit: Dr. Swapnil Agrawal.
