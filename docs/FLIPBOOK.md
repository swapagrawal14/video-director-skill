# Flipbook animation (frame by frame, the Doraemon / Shinchan way)

A TV cartoon is a flipbook: every pose is a **new full drawing**. Cut-out rigs (`cutout.py`) are for
background characters and cheap holds only; a hero character on screen acting is frame by frame.

## Studio vocabulary
- **Model sheet**: one reference drawing (front, neutral). Every frame is an *edit* of it.
- **Keys**: the story poses (rest, arm up, landing). **Breakdowns**: the arc between keys (where the hand
  passes, the anticipation dip). **In-betweens**: spacing between those.
- **Timing**: anime draws 8-12 drawings per second, each held 2 frames at 24 fps ("on twos"); holds on
  threes, fast hits on ones. A 2 s wave = 10-12 drawings. A walk = 8-drawing loop.
- **Arcs, anticipation, follow-through, squash/stretch, drag** belong in the drawings themselves.

## Pipeline (`motion2d/flipbook.py`)
1. `python3 motion2d/flipbook.py plan --char "<look>" --action wave --out shots/wave`
   writes `flipbook.json`: the model-sheet prompt, one prompt per drawing (key/breakdown/in-between,
   what changes vs the previous drawing), hold frames, file names. Actions: wave, jump, walk, talk_gesture
   (or pass your own rows to `plan(..., custom=[...])`).
2. Generate `model.png`, then every `raw/NN_label.png` with the image tool as an **edit of `model.png` plus the
   previous drawing** (the `refs` field). Never text-to-image each frame fresh: the character drifts.
   Green #00FF00 background, full body, same framing.
3. `python3 motion2d/flipbook.py check shots/wave` keys the green, scales to the model sheet, puts the feet
   on one baseline (crouch/air/land keep their own height), and prints `REGEN frame N: <why>` for colour
   drift, size drift or a silhouette jump. Regenerate those and rerun until `FLIPBOOK CHECK PASS`.
4. Play: `Flipbook('shots/wave').at(t)` (PIL RGBA) and `drawing_id(t)` for `acting.MotionLog`;
   `flipbook.py preview shots/wave out.mp4 --bg room.png` for a quick look. Lip-sync: mouth swaps can still be
   pasted on talking holds, but body acting is drawings.
5. In `animation_plan.json`: `{"id": "hi", "t": [0, 2], "method": "frame_by_frame", "flipbook": "shots/wave",
   "acting": ["waves on 'Namaste'"]}`. `anim_plan.py` fails the shot until its flipbook check passes.

`inbetween.py` (optical flow) may fill one missing in-between between two close drawings; it never replaces
breakdowns or keys.
