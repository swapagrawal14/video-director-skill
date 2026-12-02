# How studios actually animate, and how this repo does the same (read before planning any shot)

A cartoon like Doraemon, Shinchan or a Zack D. Films short is never "one good picture with the camera moving".
Every second on screen is many separate drawings (or poses) that differ from each other. The camera move is
the last 5 %, not the animation. **If a shot is one still + push/pan/zoom/shake + glows + labels, it is a
slideshow and `motion_qa.py --check` FAILS it (camera-only gate).**

## 1. The four real methods

| Method | How the studio does it | Where you see it | In this repo |
|---|---|---|---|
| **Frame by frame (cel / limited)** | Key animator draws the key poses (start, extreme, end) of each action, in-betweeners draw the frames between. Played on **twos** (12 drawings/s) or **threes** (8/s). Background is one painted plate; only the character cels change. Mouth flaps and blinks are small replacement drawings on a held body. | Doraemon, Shinchan, Ghibli, most anime and TV cartoons | Keys = image edits of the master (`posepack.py`), in-betweens = more drawn keys or `inbetween.py`, played with `acting.Gesture` on twos; mouths `scripts/mouth.py` + `acting.Face` |
| **Cut-out (puppet rig)** | The character is drawn ONCE as parts (head, jaw, upper arm, forearm, hand, eyes, mouth set). Each part has a pivot and a parent; the animator keys poses and the software interpolates with easing, anticipation and overshoot. Hands/mouths/eyes are swap sets. | South Park, Peppa Pig, many Indian kids' TV shows, explainer studios (Moho, Toon Boom Harmony) | **`motion2d/cutout.py`** `Rig` + `Act` (pose-to-pose, antic + overshoot, follow-through, breath, auto blink, lip-sync swaps). One picture only? `split_parts()` cuts it into parts and fills hidden areas. `warp.py` pins for soft bends |
| **Replacement / stop-motion** | Physical puppets or replacement faces, moved a little and photographed per frame, on twos. Tiny jitter, light flicker. | Aardman, Laika, clay shorts | `acting.StopMo` finish on any of the above; `claylib.py` |
| **3D pose-to-pose** | Rigged 3D model, animator keys poses, splines between. | Pixar, Zack D. Films (renders) | Raster first: pose packs of the 3D-look master (`posepack.py`) + cut-out parts of props; real three.js `template/` only when asked |

Objects follow the same rules: a scalpel that cuts is a cut-out on a pivot path, a swelling that grows is a
sequence of drawn states (image edits of the same plate: normal -> mild -> severe) cross-tweened, pus that
spreads is a mask that grows frame by frame, a tooth that is extracted lifts out as its own layer.

## 2. Pick the method per shot (write it in animation_plan.json)

| What the shot needs | Method |
|---|---|
| Character talks / reacts on a held body | cut-out rig (head tilt, jaw/mouth swaps, eyes, brows) or pose pack + `Face` |
| Character gestures (point, wave, shrug, hand on cheek) | pose pack keys (3-5 per gesture) or cut-out pose-to-pose |
| Character walks / runs / changes place | `acting.StepCycle` flip-book (4-8 drawings), never a still sliding |
| Big acting, squash and stretch, smear, toon style (Doraemon look) | frame by frame: drawn keys + in-betweens on twos, `inbetween.smear` |
| Procedure on an object (cut, drill, suture, drain) | object cut-outs on pivot paths + state edits of the same plate |
| Something spreads, grows, fills (infection, pus, light, liquid) | growing masks / particle paths frame by frame over the plate, plus a drawn state change at the end |
| Anatomy explanation | layered diagram: each structure its own layer that draws on, slides apart (exploded view), lifts, rotates; a still anatomy picture with a zoom is NOT this |
| UI / app tutorial | screencast engine (camera-only gate may be skipped with `--allow-camera-only "screencast"`) |

## 3. Drawing budget (be honest, this is normal)
- A character in a 5-8 min video: master + 6-8 gestures x 3-4 keys + 5-8 mouth shapes + 3 eye states
  = 30-50 drawings, or one cut-out rig with 10-20 parts + 3-5 swap sets.
- Each scene: at least ONE thing performs an action across the shot (not just appears).
- A scene with a single image file and no rig, no keys, no state edits = FAIL in `anim_plan.py`.
- On screen, the drawing must visibly change at least every ~1.5 s (holds with breath + blink + lip-sync are fine).

## 4. animation_plan.json (required before any render, checked by `scripts/anim_plan.py`)
```json
{"fps": 24, "shots": [
  {"id": "hook", "t": [0, 6.2], "method": "cutout", "rig": "chars/rohan/rig.json",
   "acting": ["hand to cheek on 'dard'", "wince", "head drop"], "objects": [], "camera": "slow push"},
  {"id": "spread", "t": [6.2, 14], "method": "state_edits",
   "drawings": ["plates/jaw_0.png", "plates/jaw_1.png", "plates/jaw_2.png"],
   "objects": [{"what": "pus path", "how": "growing mask"}], "camera": "whip in"},
  {"id": "walk_in", "t": [14, 18], "method": "frame_by_frame", "flipbook": "shots/walk", "acting": ["walks in, waves"]}
]}
```
methods: `frame_by_frame`, `posepack`, `cutout`, `state_edits`, `object_cutouts`, `handdrawn`, `screencast`,
`logo`, `title` (title cards max 6 % of runtime). `anim_plan.py` checks the files exist, counts drawings per
method (frame_by_frame >= 4, posepack >= 3, state_edits >= 2, cutout rig >= 4 parts with pivots), and fails
a plan where a shot has one picture and only a camera move.

## 5. Order of work (one shot = one pro video)
brief -> treatment -> look sheet -> **animation_plan.json** (`anim_plan.py` PASS) -> masters -> keys / rigs /
state edits / cut-out props -> storyboard stills -> creator's yes -> render -> **`scripts/finish.py`**
(lint, anim_plan, motion_qa --check incl. camera-only, qa.py) -> deliver only what finish.py printed SHIPPABLE.


## Frame by frame first
For a hero character, use `frame_by_frame` with a `flipbook` dir (docs/FLIPBOOK.md): every pose a new drawing
from the image model, edited from the model sheet. Cut-out rigs read as stiff paper puppets on a lead character.
