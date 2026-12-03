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


## Walks: legs move, feet never slide (`stride`, `FlipWalk`)
A wave keeps the legs still on purpose. For a walk, draw an IN-PLACE cycle and let the code move the body.
1. `flipbook.py plan --action walk ...` (the model sheet is a SIDE PROFILE; draw all 8 drawings from it, they can be generated in parallel).
   Name the near leg and the far leg in every prompt, or the model swaps them. Never ask for the far leg
   "darker": the model paints it grey/black (seen on the first demo). `plan` adds `WALK_LEGS` to every walk prompt.
2. `flipbook.py check <shot>` (same drift gate; on the demo it caught a drawing with bright-blue shorts).
3. `flipbook.py stride <shot> --facing left` measures the planted shoe in every drawing and writes `stride.json`:
   body travel per drawing = how far that shoe slid back, so on screen it stays put. Rule: the stance foot only moves
   backward; at a contact drawing the old stance foot is the rear shoe, the new one is the front shoe.
4. Play it with `FlipWalk(shot, speed=2/3)`: `im, dx, dy = w.at(t)`; scale dx/dy by the same factor as the drawing.
   `time_to_cover(px)` tells you how long a walk to a mark takes. Never slide a walk drawing with a tween.
Demo: 8 real image-model drawings, planted shoe held within ~10 canvas px per stance, `motion_qa --check` PASSED.
Uneven travel between drawings is correct: it follows the drawings, not a constant speed.

## Talking poses: lip-sync on drawn poses (`face_anchors`, `TalkingFlipbook`)
The body acts with flipbook drawings; the mouth follows the VO (`acting.PhonemeFace` with Cartesia phoneme timestamps).
1. Draw the mouth set once (rest, a, e, o, m, f) as small patches cut from the model, skin included, so each covers the drawn mouth.
2. `face_anchors(shot, mouth_xy=(x, y), eyes_xy=(x, y))`: give the mouth point in drawing 0 (canvas px); every other drawing
   is template-matched, so the mouth rides the head when it tilts or bobs. Drawings where the face is turned or hidden
   (score < 0.55) are listed under `skip` and keep their own drawn mouth.
3. `TalkingFlipbook(shot, PhonemeFace(mouths, phon, eyes_closed=...))` plays like `Flipbook`; `viseme(t)` feeds `MotionLog`
   so `motion_qa` counts a talking hold correctly.

## Long holds -> moving holds (`flipbook.py holds <shot>`)
`motion_qa` fails any drawing shown > 1.5 s (the ZMC video had four). `holds` adds an `mh_prompt` for each long hold:
the same drawing with ONE tiny acting change (weight shift, head tilt, brows). Generate `raw/<i>_<label>_mh.png` as an
edit of that drawing, run `check`, and the player swaps it in every 0.75 s, so the hold breathes and never freezes.

## Floor lock: walk ON the floor, never up a wall (`motion2d/floor.py`)
The first walk demo put the feet on one straight line and the boy walked up the wall under the window. Now:
1. Per background, mark the floor polygon (where feet may stand) and the depth line in a scene json
   (`floor.poly`, `near_y`, `far_y`, `near_scale`, `far_scale`), plus waypoints for each walk. Example: `examples/flipbook_walk/room_scene.json`.
2. `python3 motion2d/floor.py preview scene.json bg.png out.png` draws the floor and paths and FAILS any path that leaves the floor
   (the example's `bad_wall` path is caught on purpose). Look at out.png before rendering.
3. Render with `walk_along(FlipWalk, path, t, base_scale)`: stride turns into distance along the path at the current depth scale
   (smaller far away, feet still locked), the drawing mirrors when the path turns, every foot point is re-checked (OffFloorError).
4. At the end of a path he stands on drawing 0: keep that hold under 1.5 s or give it a moving hold, or `motion_qa` fails it.
