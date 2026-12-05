# Camera, cuts and faces: DepthCam, whip transitions, expression timing

Three small raster tools in `motion2d/` that make a painted-plate video feel shot and edited instead of
panned over:

| Module | What it does |
|---|---|
| `motion2d/depthcam.py` | 2.5D camera over ONE painted set: dolly, crane, orbit, truck, drone fly-through, with depth parallax (strongest with the ONNX model or a painted depth map) |
| `motion2d/transitions.py` | Whip-pan / zoom-whip / blur-whip between shots, an edit as a pure function of `t`, match cuts |
| `motion2d/faces.py` | Expression swaps with snap-overshoot-settle on word onsets, and a jaw drop for big reactions |

Raster only (numpy + OpenCV + Pillow), no 3D models, no SVG. Every frame is a pure function of `t`.

![DepthCam demo: crane down + dolly in on the aangan set, whip pan, fly-through on the power-cut set](img/depthcam-demo.gif)

*Demo (720x1280, 24 fps, 6 s, shown here as a small GIF): 3 s crane down + dolly in on
`examples/painted-duet/set-aangan.png`, a 5-frame whip pan, 3 s fly-through on `examples/powercut-cartoon/set.png`.
Heuristic depth, no model.*

**RULE 0 still holds.** A camera move over a still is a slideshow on its own. DepthCam is the camera for a shot
where something is already acting (pose packs, cut-outs, flipbook keys on top of the plate), or for a short
establishing beat (1-3 s) before the action. `motion_qa.py --check` still fails a camera-only video.

---

## 1. DepthCam (`motion2d/depthcam.py`)

```python
import sys; sys.path.insert(0, 'motion2d')
from depthcam import DepthCam

cam = DepthCam('set.png', size=(720, 1280))       # depth='auto': model if present, else heuristic
print(cam.depth_source)                           # 'onnx' | 'heuristic' | 'painted' | 'heuristic+painted' | 'array'
im = cam.frame(t, move='dolly_in', dur=3.0, amount=0.35)                    # PIL RGB at time t
im = cam.frame(t, move=['crane_down', 'dolly_in'], dur=3.0, ease='inout',
               crane_down={'amount': .25}, dolly_in={'amount': .3})        # combined, per-move amounts
im = cam.render(tz=0.2, ty=-0.1, yaw=4)                                     # raw pose
```

Draw characters and props on top of the returned frame as usual. Units: depth 1.0 = the nearest thing in the
set; `depth_range` (default 4) = how far the back wall is (bigger = stronger parallax).

### Moves

| Move | `amount` means (default) | Feels like | Use it for |
|---|---|---|---|
| `dolly_in` / `push_in` | forward travel (0.35) | walking in; near things grow faster than far | tension, "look at this" |
| `dolly_out` / `pull_out` | backward travel (0.35) | reveal of the room | endings, "and then everyone saw" |
| `crane_up` / `pedestal_up` | vertical travel (0.25), camera tilts to keep the focus | rising over the scene | openings, a release of tension |
| `crane_down` / `pedestal_down` | vertical travel (0.25) | settling into the scene | arriving somewhere |
| `orbit` / `arc` | max yaw in degrees (8), `focus` = pivot distance (1.6), `direction` = +1/-1 | circling a subject | hero moment, a reveal around a prop |
| `truck` / `truck_right` / `truck_left` | side travel (0.22) | sliding past | following action across the set |
| `flythrough` / `fly` / `drone` | forward glide (0.55), plus descent, small yaw drift and bank | drone shot | establishing shots, title openers |
| `hold` | - | still (raw pose 0) | a beat between moves |

Combine moves with a list: poses add up (zoom multiplies). `crane_down + dolly_in` is the classic arrival shot.
Keep amounts small: 0.2-0.4 for dolly/crane, 4-10 degrees for orbit. Bigger opens holes behind near objects.

### Eases (`ease=`)

`linear`, `smooth` (default, smoothstep), `inout` (cubic in-out), `out` (fast start, soft stop), `in` (slow start),
`drone` (quick start, long glide, soft landing), or any `f(u) -> u` callable. For a move that runs into a whip,
make the shot's `dur` a little longer than the shot itself (e.g. `dur=CUT + 0.15`) so the camera is still moving
on the cut.

### Depth sources (`depth=`)

| Source | How | Notes |
|---|---|---|
| `'auto'` (default) | Depth-Anything-V2-small ONNX if the model file exists and `onnxruntime` imports, else heuristic | `cam.depth_source` tells you which ran |
| `'onnx'` | Depth-Anything-V2-small (int8, ~27 MB, CPU). Optional, not shipped: `pip install onnxruntime` and `python3 motion2d/depthcam.py --download-model` once (cached in `~/.cache/vds-depth`, override with `VDS_DEPTH_MODEL=/path/model.onnx`) | raises if the model is missing |
| `'heuristic'` | vertical gradient: floor gets nearer toward the bottom, everything above the horizon is far | zero deps, always works; flat walls, no per-object depth |
| a PNG path | your painted depth map, white = near, black = far. An RGBA PNG only overrides where alpha > 0, so you can paint just the hero props over the auto map | best control for a hero shot |
| a numpy array | same convention (0..1 or 0..255) | |

Inspect or hand-paint a map: `python3 motion2d/depthcam.py set.png --save-depth set.depth.png`, paint over it,
then pass it as `depth='set.depth.png'`.

Other knobs: `overscan=1.12` (keeps the frame inside the painting during moves), `fov=52`, `work=0.5` (internal
splat scale: 0.5 = half res, fast), `inpaint='stretch'` (default) or `'telea'` (OpenCV inpaint of big holes).

CLI test clip: `python3 motion2d/depthcam.py set.png out.mp4 --move crane_down,dolly_in --secs 3 [--depth heuristic]`.

**Speed:** about 0.13-0.2 s per frame at 720x1280 on a laptop CPU with the default `work=0.5` (the 144-frame
demo above ran at ~0.09 s/frame on a fast server). A 3 s shot at 24 fps is 10-30 s; use
`motion2d/chunkrender.py` for long videos.

---

## 2. Transitions (`motion2d/transitions.py`)

```python
from transitions import whip, Cut, match_offset, match_cut

im = whip(a_im, b_im, u, kind='pan', direction='left')     # u in [0, 1]; the cut is at u = 0.5

film = Cut([(0.0, shot_a), (3.0, shot_b), (6.5, shot_c)],  # each shot: fn(t_local) -> image
           kind='pan', direction='left', frames=5, fps=24,
           joins=[{}, {'kind': 'zoom', 'frames': 6}])        # per-boundary overrides
im = film(t)                                               # pure function of t
for tc in film.whoosh_times(): sfx.append((tc, 'whoosh'))  # a whoosh on every cut
```

| `kind` | What you see | When |
|---|---|---|
| `pan` | A slides out and B slides in the same way, motion-blurred, blur peaks on the cut. `direction` = left / right / up / down | change of place, "meanwhile" |
| `zoom` | A punches in with a radial blur, B lands from closer and settles. `center=(x, y)` aims it | energy, going "into" something |
| `blur` | soft defocus dip with a small vertical drift | time passing, dream, softer change |
| `cut` | straight cut (handy inside `joins`) | most cuts |

Rules: whips are 4-6 frames (0.17-0.25 s at 24 fps); the camera should already be moving the same way at the end
of A and the start of B; one whoosh SFX exactly on the cut. Do not whip every cut: plain cuts are the default,
whips mark a change of place or energy.

**Match cut:** B's subject starts where A's subject was, then eases home.
`off = match_offset(a_last, b_first, pa=(x, y), pb=(x, y))` (or let phase correlation find it without points),
then `match_cut(b_frame, u, off, scale=1.0, settle=1.0)` for `u` from 0 at the cut. Use it for shape rhymes
(a round chai cup -> a round moon, a tooth -> a tooth chart).

Join two rendered clips: `python3 motion2d/transitions.py a.mp4 b.mp4 out.mp4 --kind pan --direction left --frames 5`
(picture only; mix audio afterwards).

---

## 3. Faces (`motion2d/faces.py`)

Faces must never sit still while someone talks: the head/face key swaps every 0.3-0.8 s, each swap snaps with a
small overshoot, and big beats get a jaw drop.

```python
from faces import expression_schedule, FaceTimeline, jaw_curve, JawRig

sched = expression_schedule([(0.4, 3.2), (4.0, 6.5)],              # speaking windows (s)
                            ['talk', 'smirk', 'explain', 'eyebrow'],
                            words=word_onsets, rest='listen', seed=3)  # snaps swaps to word onsets
FT = FaceTimeline(sched, tilts={'smirk': -4, 'eyebrow': 3}, pops={'eyebrow': 0.06})
s = FT.at(t)        # {'pose': 'smirk', 'rot': -4.3, 'sx': 1.02, 'sy': 0.98, 'dy': -1.5}
cast.draw(fr, t, s['pose'], rot=s['rot'], dy=s['dy'], sq=(s['sx'], s['sy']))
```

- `expression_schedule`: seeded (same input, same output), never the same key twice in a row, gap 0.3-0.8 s.
- `FaceTimeline.at(t)`: pose + tilt/squash/lift with snap-overshoot-settle on every swap (`snap_curve`).
- `jaw_curve(t, hit)`: 0 closed, ~1 open: small anticipation, snap open with overshoot, hold, eased close.
- `JawRig`: moves jaw, chin and beard of ONE painted head together with an MLS puppet warp (`warp.py`).
  Pins: `skull` (stays), `jaw`, `chin`, `hinge`, optional `beard` (follows with a small lag).
  `im = J.at(t, hits=[1.2, 4.1])`. Jaw drops are for big reactions (shock, laugh, "WHAT?"), one every few seconds.

Keep overshoot small (2-5 degrees, 3-6 % scale) or it reads as a glitch.

---

## 4. Film grammar (plan it in `project.json`)

### Shot sizes

| Key | Name | Frames | Use |
|---|---|---|---|
| `EWS` | extreme wide | the whole place, people tiny | where are we (opening, new location) |
| `WS` | wide | full bodies + the set | who is where, physical comedy |
| `MS` | medium | waist up | conversation, gestures |
| `MCU` | medium close-up | chest up | most dialogue, explaining |
| `CU` | close-up | face, or one object filling the frame | emotion, the key detail |
| `ECU` | extreme close-up | eyes, lips, a tooth, a button | the punch, the shock, the clue |

### Angles

| Key | Angle | Reads as |
|---|---|---|
| `eye` | eye level | neutral, honest |
| `high` | camera above, looking down | subject small, weak, overwhelmed |
| `low` | camera below, looking up | subject big, powerful, heroic or scary |
| `dutch` | camera rolled 10-25 degrees | unease, something is wrong |
| `ots` | over the shoulder (listener's shoulder in the foreground) | conversation, who listens to whom |
| `pov` | what the character sees | puts the viewer in their shoes |
| `top` | straight down (bird's eye) | maps, tables, procedures, a pattern |

### Prompting the set image for an angle

DepthCam moves a camera a little; it cannot change the angle of a painting. Generate the plate at the angle you
need and say it in the prompt, same style reference as the first input:

- **low:** "low angle, camera at knee height looking up, ceiling and beams visible, tall verticals converging upward"
- **high:** "high angle, camera above head height looking down at the floor, floor fills most of the frame"
- **top:** "top-down bird's-eye view, straight down, no horizon, floor pattern fills the frame"
- **dutch:** generate at eye level, then roll in code (`cam.render(roll=12)` or rotate the composite) so the
  characters can be rolled with it.
- **ots:** "over-the-shoulder view, blurred shoulder and back of head in the left foreground, the room beyond"
- **pov:** "first-person view, what a person sitting on the charpai would see, hands at the bottom of frame"
- **size:** say it too: "wide establishing shot of the whole courtyard", "close-up of the brass lota on the table".

Leave room for characters (no people baked in) unless the plate is the shot.

### Cutting rules

- **Change the size or the angle on every cut.** WS -> MCU, or eye -> low. Same size + same angle on the same
  subject is a jump cut.
- **30-degree rule:** if you cut on the same subject, move the camera at least 30 degrees around it (or change
  size a lot). Smaller changes look like a mistake.
- **Reaction shots:** about 1 shot in 4 is the listener reacting (a CU of the face that hears the line). Comedy
  lives in the reaction, not the line.
- Open a new place with a wide (`EWS`/`WS`), then go in. Save `ECU` for the punch.
- Cut on action (mid-gesture) and let the camera move carry across the cut (see whips above).

### Optional keys in `project.json`

```json
"scenes": [
  {"vo": "...", "action": "...", "angle": "eye",  "size": "WS"},
  {"vo": "...", "action": "...", "angle": "ots",  "size": "MCU"},
  {"vo": "...", "action": "...", "angle": "eye",  "size": "CU", "reaction": true},
  {"vo": "...", "action": "...", "angle": "low",  "size": "MS"}
]
```

`scripts/lint.py` reads them and only ever WARNS (never fails the build): the same angle + size on two
consecutive scenes, fewer than 1 reaction shot in 4 scenes (when there are 4+ scenes and any scene sets these
keys), and unknown values. Sizes: `ECU CU MCU MS WS EWS`; angles: `eye high low dutch ots pov top`. Leave the keys
out and lint says nothing.

---

## 5. Honest limitations

- **ONNX depth is untested here.** The Depth-Anything-V2 path is written and wired, but the demo and the tests run
  the heuristic. Check `cam.depth_source` and look at `--save-depth` before trusting it on a hero shot.
- **Heuristic depth has no objects.** Walls are flat at one depth and the floor is a ramp, so parallax is mostly
  floor-vs-wall. On an `orbit` straight walls and door frames visibly bend; keep orbits small (<= 6 degrees) or
  paint a depth map. Mild bending can show on fly-throughs too (a window frame at the edge of frame).
- **Big reveals smear.** Holes behind near objects are filled from the background (stretch, or OpenCV Telea with
  `inpaint='telea'`). Small moves look clean; large moves show stretched or smudged texture behind props.
- **A faint rim** can trail object edges during strong parallax (the depth edge is not exactly the ink line).
- **JawRig has no dark mouth interior.** It stretches the painted head; an open mouth shows skin, not a dark
  mouth. Paint an "open" mouth key or a mouth patch when the jaw drop must read as a scream.
- Camera moves are not acting: RULE 0 and the camera-only gate in `motion_qa.py` still apply.
