# Paper-craft stop motion (`motion2d/papercraft.py`)

Layered cardstock dioramas shot like stop motion: every piece is a separate sheet with thickness and a cast shadow from
one key light, pieces pop up like a pop-up book, a paper hand places and presses them, and the camera pushes through a
frame into the next layered scene. Good for procedures told as a story (implant, extraction, healing), seasons/time
passing, calm explainers.

Demo: `examples/papercraft-implant/` (dental implant in paper, 9:16, Hinglish VO, ~20 s).

## Why it works (frame study of a 9.6 s paper-craft reference)
Measured frame by frame (mean absolute difference between neighbouring frames, 30 fps source):
- **About 15–17 new drawings a second.** 17.3 unique frames/s, 42% of neighbours identical, holds mostly 1–3 frames:
  stop motion on twos/threes, never smooth 24/30 fps tweening. `StopMo(12)` snaps time to 12 drawings a second and
  re-places every piece by a hair on each drawing (hand-placed jitter), with a tiny light flicker.
- **Back-to-front stepped pop-ups.** The world builds on camera: far pieces first, then nearer ones, each unfolding
  from its base in a few stepped increments with one overshoot wobble (`popup`, combined with `StopMo`).
- **Top-left key light.** One light for everything: lit top edges, darker cut edges, cast shadows thrown down-right
  whose offset and softness grow with the gap to the layer below (`PaperStage`, `z`/`gap` per layer).
- **Glowing windows.** Light comes through cut-outs: warm glow behind holes (`glow=(color, radius, strength)`).
- **Paper hand.** A paper hand enters from an edge, places / presses / removes a piece and leaves (pose pack driven by
  `motion2d/handrig.py`).
- **Push-through.** The camera eases into a window/gap and rushes through it (near layers scale first), then the next
  scene rises in; the reference's run of cuts at 5.07–5.50 s is that push (`push_through`).
- Matte paper backdrop with a soft vignette and fine grain (`PaperStage.finish`).

## Kit
```python
from papercraft import paperify, paper_shape, wavy_strip_mask, PaperStage, StopMo, popup, push_through
gum = paper_shape(wavy_strip_mask(1000, 260, amp=30, seed=2), '#E98A93')   # code mask -> paper piece
crown = paperify(Image.open('crown.png'))                                   # image-model cut-out -> paper piece
stage = PaperStage(1080, 1920, backdrop=textures.paper(1080, 1920, '#24414F'), stopmo=StopMo(12))
layers = [dict(id='gum', im=gum, x=540, y=1180, z=2, **popup(t, 0.4, h=gum.height))]
fr = stage.finish(stage.render(layers, t, cam=push_through(t, 6.0, 0.8, 540, 900)), t)
```
Masks: `wavy_strip_mask`, `rounded_mask`, `ellipse_mask`, `star_mask`, `cloud_mask`, `porous_mask` (bone).

## Directing rules
1. Render on twos (`StopMo(12)`), never smooth; keep the jitter small (≈1 px, 0.3°).
2. Build every scene on camera, back to front; take it apart (`fold_down`) at the end if there is time.
3. One light, top-left. One push-through per video, into a gap that matters (the tooth gap).
4. Every VO line has the hand or a piece doing the verb; `finish.py` must print SHIPPABLE.

Credit: Dr. Swapnil Agrawal.
