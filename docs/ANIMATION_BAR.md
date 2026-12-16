# The animation bar (hard gate, every video)

The quality bar is the author's vid-shark samples (`scripts/fetch_engine.sh vid-shark`, `docs/media/zebra.mp4`,
`varnish_sample.mp4`, `pawplay.mp4`): the girl really steps across the zebra crossing, the brush itself paints the
varnish, everything moves on twos with a stop-motion breath. A video made of still drawings that hard-cut, with
text pills doing the explaining, FAILS, however glossy the drawings are.

**No image-to-video models.** Smoothness comes the animator's way: more drawings. Every in-between is a drawn
key (an image edit of the master, master as first reference) or a code in-between (`motion2d/inbetween.py`
flow tween, `warp.py` pins). Never an AI video clip.

## 0. Talking characters (hosts): the Rigpop Talk method
**Talking characters = Rigpop Talk method: N pose images + patches, one transform, procedural life, word-driven holds 1.1-2.2 s; never paste face patches separately; never add mid keys or forced swaps to pass the hold gate.** `hosts/talker.py`, docs/CHARACTERS.md "Talking characters". The host's base pose may rest as long as
the VO needs: breathe / sway / loudness lift on the whole unit keep it alive (logged `life=True`, no hold limit),
and the face lip-syncs and blinks. Section 1 below (keys on twos) is for drawn ACTIONS in clay / stop-motion /
flipbook looks, not for a talking host.

## 1. A gesture is several drawings
One action = 3-5 keys: **anticipation -> action -> overshoot -> settle**. Point = hand pulls back, arm shoots
out, finger overshoots, settles. Generate the keys from the master pose (same face, canvas, scale, feet line;
`posepack.check_registration`). Play with `acting.Gesture(keys, times)` on twos (12 drawings/s), then the hold
pose stays alive (breath, sway, settle wobble). A hold longer than 1.5 s on one drawing FAILS.

**Gestures follow the words, not a timer** (Rigpop Talk approach). A gesture fires only when the VO says
something that means it: wave on hello/namaste, point on "important / dekho / pehla / tip", thumbs up on
"badhiya / sahi / best", open palms on "kyun / kya / kaise", warn on "galti / mat / never". Between those the
body RESTS in its base drawing and the face acts: lip-sync, blinks, and a head bob that follows the voice
loudness (`acting.HeadBob`). Build the track with `acting.speech_beats(words, gestures, rest)` from the VO
word timings (`scripts/align.py` / `words_whisper.py`). Cycling explain/point/thumb every ~1 s to beat the
hold gate FAILS: it reads as random twitching. A talking rest (>= 3 mouth shapes, changing) may hold up to
`--max-talk-hold` (5 s); a silent still still fails at 1.5 s.

Budget per character per video: master + 6-8 gestures x 3-4 keys = 20-35 drawings. That is normal.

## 2. Moving = a step cycle
A character that changes place walks: 4-8 drawings (contact, down, pass, up) via `acting.StepCycle`, travel
locked to the stride. A still sliding on x/y FAILS (`motion_qa.py --check`). Same for objects that "walk"
(a tooth character, a tool hopping): give them squash/hop keys.

## 3. A host talks and blinks
Every on-screen talking character gets lip-sync and blinks: visemes from `scripts/align.py` (MMS, works for
Hinglish) or the VO envelope, painted mouth patches of THAT face (`scripts/mouth.py`), held >= 3 frames, blinks
every 2-5 s (`acting.Face`). Fewer than 3 mouth shapes while talking FAILS.

## 4. Objects act, labels support
Before any asset, write the action sheet: per VO line `{"t", "action": "verb + object", "sfx"}` in
project.json (`lint.py` FAILS a VO scene with no `action`). The jaw opens and closes, the wire tightens and
twangs, the crack glows then knits, the plate slides in and screws turn. Labels/pills: max 1-2 words, max 2 on
screen, never the only thing moving. **Mute test:** with sound off and captions hidden, the video still teaches.

## 5. Stop-motion finish (3D-toy, clay, Zack D looks)
On twos, +-1 px plate jitter and tiny rotation per drawing, light flicker, grain, soft vignette:
`acting.StopMo(W, H)`. Camera push and parallax on top. Flat illustrated looks: `StopMo(amp=0, flicker=0)`.
**Never jitter a talking host:** `stop.plate(bg, t)` before the host is drawn, `stop.finish(fr, t)` after (grain and
flicker over the whole frame are fine, positional jitter on the character is not).

## 6. Machine gates
- `python3 scripts/lint.py <proj>`: action per VO line; custom renderers that draw characters must use the
  acting kit (Gesture or inbetween, Face/mouth, MotionLog). Kit bypass FAILS.
- Render writes `motion.json` through `acting.MotionLog`.
- `python3 scripts/motion_qa.py out.mp4 --check --chars`: FAILS frozen picture > 1.5 s, drawing held > 1.5 s
  (not for `life=True` hosts), slides, talking without lip-sync, missing motion.json, and the **POP gates**: the
  character's bbox jumps between frames with no logged pose swap, a host swaps poses more often than every 1 s
  (`--min-swap`), the mouth patch offset vs the body changes frame to frame (`--face-tol`).
- `motion_qa.py --check` also runs the **camera-only gate** (`scripts/camera_only.py`): > 10 % of the runtime that is one
  still moved by the camera FAILS. `scripts/anim_plan.py` FAILS a plan with a one-picture shot. See `docs/ANIMATION_METHODS.md`.
- Then look at strips (`motion_qa.py out.mp4 --at ...`) yourself. Then `qa.py` must print QA PASSED.

## 7. Order of work (do not skip)
treatment -> look sheet -> action sheet -> animation_plan.json (anim_plan.py) -> master + gesture keys + step cycles + mouths -> storyboard stills
-> creator's yes -> render -> strips -> `scripts/finish.py` SHIPPABLE -> deliver.
