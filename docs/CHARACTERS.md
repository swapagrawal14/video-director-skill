# Characters: painted cutout rigs (the Rigpop Motion way)

## Talking characters (hosts, presenters, any character that talks to camera) - read first

**Talking characters = Rigpop Talk method: N pose images + patches, one transform, procedural life, word-driven holds 1.1-2.2 s; never paste face patches separately; never add mid keys or forced swaps to pass the hold gate.**

Module: `hosts/talker.py` (`Talker`, `Pack`, `GestureTrack`), the port of
[Rigpop Talk](https://github.com/swapagrawal14/rigpop-talk) `drawChar()` + `gestureStep()`. Raster only, no joints,
no limb rig, no puppet arms.

| Rule | Why it was needed |
|---|---|
| Pose + mouth patch + blink patch are composited **in the character's own canvas** (every pose x mouth x blink combo precomposed and cached), then the whole drawing gets **one** `cv2.warpAffine` (translate / rotate / scale, sub-pixel) | Resizing the pose and the mouth separately (`int()` sizes) and pasting each with `hd.over()` (which rounds each position on its own) while the body bobs by fractional px made the mouth slide 1 px against the face: double edges, "overlapping" faces |
| Procedural life on the **whole unit, every frame**: breathe (scale sine 0.6 %), slow sway (0.7 deg), small loudness-driven rotation / scale / lift. Smooth, never on twos, never random jitter | `HeadBob` on twos + `StopMo` jitter over the whole frame shook the host |
| Gestures = hard swaps **base -> pose -> base**, picked by the spoken words (Hinglish + Hindi lexicon `talker.LEXICON`) with a seeded random fallback; each pose held **1.1-2.2 s**, then a **1.2-3.6 s** gap. Optional 2-3 frame settle pop on the swap, on the whole unit | Mid-key drawings and `fix_holds`-style forced weight-shift swaps every ~1.3 s (to pass the old 1.5 s hold gate) flipped the arms constantly |
| Any number of poses: every pose in `pack.json` other than the base is a gesture (`gesture_poses=` to choose; `pose_for=` maps lexicon kinds wave/point/thumbs/open/think to pose names) | Rigpop Talk packs are not limited to 4 |

```python
import sys; sys.path.insert(0, 'hosts')
from talker import Talker
host = Talker('hosts/dentist', scale=0.64, words=WORDS, phonemes=PHON, env=ENV)   # visemes: phonemes > words > env
host.precompose()                                   # every combo cached once
info = host.draw(frame, t, x=1000, y=732)           # (x, y) = bottom centre of the canvas on screen
host.mark(log, k, 'host', info)                     # MotionLog row with host/life/bbox/face/swap for motion_qa
```
Full-size image edits instead of a pack (talking-explainer rig): `Pack.from_edits(base, mouths={'A': a, 'O': o}, blink=b, region=head_box)`.
With `acting.StopMo`: jitter only the plate (`stop.plate(bg, t)`) before drawing the host, `stop.finish(fr, t)` after.
Preview any pack on any VO, with the old path side by side: `python3 hosts/demo_talker.py --vo s01.wav --ts s01.ts.json -o demo.mp4 --before-after ba.mp4`.
QA: `motion_qa.py --check` POP gates (bbox jump outside a logged swap, swaps closer than 1 s, mouth offset vs body changing).
The old paths stay behind flags: `render.py --legacy-host` (talking-explainer), `acting="legacy"` (PS2 skit).

## Lessons that cost a rejected video (read first)

1. **Expression must never change by itself.** Pose packs where every drawing has its own face make each
   cut swap the expression at random. Default to `template/headrig3d.js`: headless painted body poses
   plus ONE painted head per character, with mouth, eye and brow sprites painted on that head. Every
   expression change is a directed key (`brows`, `mouth`, `eyes`, `tilt`).
2. **No generic pasted lips.** A mouth sprite must be painted for that exact head (an image edit of
   `head.png`), never a stock shape pasted on.
3. **Calm beats busy.** Hold one body pose per beat (1.5 s or more). Never cycle drawings inside a line.
   Remove wobble before adding motion.
4. **Watch it before shipping.** Run `scripts/motion_qa.py out.mp4 --check --chars` (hard gate, docs/ANIMATION_BAR.md), then on the render and look at the strips. A contact
   sheet of single frames hides every one of these problems.

Use `posepack3d.js` (below) only for packs whose drawings share one face.

`template/posepack3d.js` puts painted characters into the three.js engine using the pose-to-pose method from
[rigpop-motion](https://github.com/swapagrawal14/rigpop-motion) by Dr. Swapnil Agrawal.

**Pose first, motion second.** Every gesture is a fully drawn pose. Motion is the life laid on top of the
current drawing, never limbs swung by code.

## Hard rules

- **No SVG, ever.** No vector characters, no primitive-shape dolls (spheres and capsules), no puppet limbs.
  Characters are raster pose packs (PNG). `lint.py` fails any project that contains SVG.
- **Every beat names a drawn pose.** If the script needs a gesture that has no pack, generate the pose pack
  before rendering (`rigpop-motion poses <character>`). Never fake it with transforms.
- **Change drawings on a hard cut.** Never cross-dissolve two poses: you get ghosting and a double character.
  The settle after the cut, plus breath, blink and mouth, sells the change.
- **A speaking pose must have mouth patches** (`key*.m.{rest,M,A,E,O}.png`). A pack without them renders a
  dead mouth. `loadCast` marks such packs `talks:false`: use them only while that character is silent
  (think, listen).
- **New idea, new cast.** A new video gets its own characters and packs. Reuse the engine, sets and mouth
  shapes, not another reel's performance. Continuing a series is the one exception, and the script must say so.
- **Same character everywhere.** Use one style bible plus the model sheet in every pose prompt, and regenerate
  any pose that drifts.

- **Pose packs from a master.** Draw one master host first and get the user's yes. Every pose then uses the
  master as the FIRST image input (plus the user's style reference second, when there is one), keeps the same
  framing and crop, and changes one thing only: the pose. A pose that drifts in face, outfit or style is redrawn.
- **Cut out without eating the coat.** Remove a white background by flood-filling from the top and the upper
  sides only, so white inside the figure (a lab coat cropped at the frame bottom) stays opaque. For props on
  white, also fill from the bottom and use a lower threshold (about 215). `scripts/storyboard_sheet.py`
  has `cutout()` doing both.

## Asset layout (rigpop-motion format, copied as-is)

```
cast/<name>/<pose>/pack.json   key0.png  key0.blink.png  key0.eyes.png  key0.pupils.png  key0.m.{rest,M,A,E,O}.png
set-<place>.png                AI-painted backdrop in the same style as the cast (no people, no text)
```

Build packs with rigpop-motion (`poses`, then `faces`), then copy `characters/<name>/poses/<pose>/` into
`cast/<name>/<pose>/`. Face rects must sit exactly on the drawn eyes and mouth. Check them with the
rigpop-motion tools `face-rects.mjs` and `face-paste-preview.mjs`.

## API

```js
import { loadCast, makeActor, drawActor, speechTrack, paintedSet } from './posepack3d.js';
const set = paintedSet(await new THREE.TextureLoader().loadAsync('set-aangan.png'), cam, -3.2, 1.25, 1.2);
const SH = makeActor(await loadCast('cast/sharmaji', ['idle','talk','point','listen','laugh']), { height: 1.62, home: 'idle', tint: '#fff4e6' });
scene.add(set, SH.group);
const dir = {
  x: -.4, z: 0, seed: 3, flip: false, look: 1,               // look: eye darts lean toward the other speaker
  speech: speechTrack(TL.mouth.sharmaji, TL.fps),            // per-frame {lv, shape} from scripts/mouth.py
  acts: [{ t: 0, pose: 'idle' }, { t: 4.4, pose: 'listen' }, { t: 14.6, pose: 'laugh' }],      // pinned poses, hard cuts
  rotations: [{ t0: .6, t1: 4.4, poses: ['talk', 'point', 'talk'], hold: 1.25 }],              // speaking rotation
};
window.renderAt = t => { drawActor(SH, t, dir); renderer.render(scene, cam); };
```

- `makeActor` makes a camera-facing painted card with its pivot at the feet, plus a soft contact shadow.
  `height` is in world units from the feet to the top of the home pose. `tint` multiplies the art to match
  the scene light (warm for golden hour, blue-grey for night).
- `poseAt` and `drawActor` pick the drawing at `t`. A pinned `acts` entry holds until the next one. A
  `rotations` window cycles its poses every `hold` seconds (Rigpop `[K poses talk point talk 60s &]`). A
  multi-key pack (such as `talk` with three keys) cycles inside its own turn.
- The face layer is drawn onto the card every frame:
  - Blink: a seeded schedule, about one every 3.3 s, lasting 0.12 s.
  - Eye darts: the pupil sprite moves 1 to 2 px over flat sclera.
  - Mouth: the viseme patch pasted exactly over the drawn mouth.
- Secondary motion (offsets only): breathing scale, a slow sway, a talk bob, and an overshoot-and-settle
  squash after every cut.
- `flip: true` mirrors a character so that two speakers face each other.

## Lip-sync

```bash
python3 scripts/mouth.py vo/line0.mp3 --fps 30 -o /tmp/m0.json      # [{lv, shape}] per frame, shapes rest/M/A/E/O
```

Place each line's frames at that line's start in a per-speaker track (`timeline.json` → `mouth.<name>`). The
speaker who is silent gets `rest`. `examples/painted-duet/` shows the whole build: per-line edge-tts, a
timeline, captions, and a mix at -14 LUFS.

## Directing tips

- One pose per beat. On a line longer than about 3 s, rotate talk → gesture → talk. Do not put a resting
  pose (hands on hips, arms folded) in the middle of a sentence.
- The listener holds a `listen` or `think` pose, and their eye darts lean toward the speaker.
- Camera last: a slow push on the two-shot, a hard cut to a medium on the punchline, and a cut back wide for
  the reaction. The backdrop drifts at about 0.35 of the camera's x, which gives a little parallax.
- Framing for a full-body drawing in 9:16: feet about 15 to 20% up from the bottom of the frame, heads below
  the top third, and caption safe zone kept clear.
- Horror: make the set blue-grey with a cold tint, and use few poses with long holds. A single hard cut to a
  new drawing in near-darkness is scarier than any movement.


### Lip-sync = the voice itself (Rigpop Talk)
Pass the VO wav to Talker (`audio=pcm, audio_sr=16000, audio_t0=vo_start`). The mouth shape and the body lift come from the real audio every frame (`talker.audio_lips`, a 1:1 port of Rigpop Talk analyseBuffer + pickShape: RMS vs decaying peak, 0.4/0.6 smoothing, 80-450 / 450-1800 / 1800-6000 Hz bands, 0.07 s shape hold). Audio wins over phoneme/word timings whenever a wav exists; ps2 and demo_talker do this by default.
