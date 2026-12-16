# Host packs (reusable painted characters)

A host pack is one painted character as **raster** art (no SVG, no 3D): a set of gesture poses that are
pixel-aligned image edits of one base drawing, plus small face patches (mouths, blink) cut where the edits
differ from the base. Same format as `examples/screencast-wiki/host/` (built by `screencast.make_pack host`).

| pack | who | poses | mouths |
|---|---|---|---|
| `dentist/` | **Default doctor/dentist host.** Swapnil's pastel cartoon dentist: green scrubs, stethoscope, long black hair, blue mask under the chin | talk, point, explain, thumbs, wave, thinking | rest, A, O + blink, eyes.rest |

**Whenever a doctor or dentist appears in a video, use `hosts/dentist`** (she is drawn as herself). Generate
extra poses for it (see "Add a pose") instead of drawing a new doctor.

## Talking = `hosts/talker.py` (always)
**Talking characters = Rigpop Talk method: N pose images + patches, one transform, procedural life, word-driven holds 1.1-2.2 s; never paste face patches separately; never add mid keys or forced swaps to pass the hold gate.**
```python
import sys; sys.path.insert(0, 'hosts')
from talker import Talker
host = Talker('hosts/dentist', scale=0.64, words=WORDS, phonemes=PHON, env=ENV)
info = host.draw(frame_uint8, t, x, y_bottom); host.mark(log, k, 'host', info)
```
Any number of poses (every pose except the base is a gesture). Preview on a VO: `python3 hosts/demo_talker.py
--vo s01.wav --ts s01.ts.json -o demo.mp4 [--before-after ba.mp4]`. Details: docs/CHARACTERS.md "Talking characters".

## pack.json
```
poses       {name: file}            full-body PNGs, all the same size (already cropped to one shared box)
mouth       {rest|A|O|E: {file,x,y,w,h}}   patch + top-left offset inside the pose canvas
blink       {file,x,y,w,h}          eyes-closed patch;  eyes_rest = the open-eyes patch at the same box
crop        [x0,y0,x1,y1]           crop applied to the raw edits (info only)
```
A frame = `poses[pose]` → `mouth[shape]` at (x, y) → `blink` at (x, y), composited in the pose canvas, then ONE transform
for the whole drawing (`Talker` does this). Poses switch on hard cuts (base -> pose -> base); never morph between them.

## In screencast
Copy (or symlink) the pack to the project's `host/` dir and name poses per beat in `script.json`:
```
cp -r hosts/dentist <proj>/host          # or: ln -s ../../hosts/dentist <proj>/host
# script.json beats: {"vo": "...", "pose": "explain"}  -> talk | point | explain | thumbs | wave | thinking
python3 -m screencast all <proj>
```
`compose.Reel` loads `host/pack.json`, lip-syncs rest/O/A from VO loudness, blinks on a schedule, adds breath,
sway, talk bob and a squash-settle on each pose cut, and uses `wave` for the outro. `"host_scale"` in
script.json sets the size (default .46 of the 668×1125 canvas).

## In handdrawn (talking-explainer)
`handdrawn/examples/talking-explainer/render.py` builds a `talker.Pack.from_edits(char_base, mouths, blink)` from its
full-size edits and draws it with `Talker` (`--legacy-host` = the old resized-copy path). With a pack, in any handdrawn
render: `h = hd.host('dentist', scale=.64, words=WORDS, phonemes=PHON)` then `h.draw(f, t, x, y_bottom)`.
Never build `CHAR = {...}` dicts of separately resized images pasted with `over()` (the mouth slides 1 px).
In motion2d: `acting.talker('hosts/dentist', ...)`; in a PS2 skit: scene `"host": {"pack": "hosts/dentist", "x": .72, "h": .62}`.

## Build or extend a pack
1. Generate the base once on flat chroma green `#00FF00` (closed smile, eyes open, arms down, whole upper body in frame).
2. Make **image edits of that exact file** (base as the reference image), each changing one thing:
   one per pose (only the arms), one per mouth (A "aah", O "ooh", optional E "ee"), one blink. Ask the model to keep
   canvas, framing, face and background identical. Check alignment with `cv2.phaseCorrelate` on the head (≈0 px).
3. Build:
```
python3 hosts/build_host.py --base raw/base.png --pose point=raw/point.png --pose explain=raw/explain.png \
   --pose thumbs=raw/thumbs.png --pose wave=raw/wave.png --pose thinking=raw/thinking.png \
   --mouth A=raw/mA.png --mouth O=raw/mO.png --blink raw/blink.png -o hosts/<name>
```
`build_host.py` = chroma key (safe for green clothes) + **face lock** (the base face is feathered onto every pose so
all poses share one painted face) + edge-only despill, then `screencast.make_pack.build_host` for the pack.
(Plain `make_pack host` expects already-transparent PNGs and its despill greys out green clothing.)
4. Add a pose later: edit the **original raw base** again and rebuild the whole pack (offsets must come from one crop).
5. Composite one still on graph paper and look at it before using the pack.

The dentist raws (chroma green, 896×1200) were generated 2026-11-23: 1 base + 5 pose edits + 3 face edits.
