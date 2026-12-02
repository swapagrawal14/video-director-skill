# ZMC fractures & management: Zack D look, acting host + real films (9:16, Hinglish, 89.6 s)

**The reference worked example.** Agents: when asked for a medical/dental explainer, copy THIS pipeline (not `mandfx`-style static plates).

![storyboard](stills/storyboard_strip.jpg)

[Watch preview (540p MP4)](ZMC_Fractures_preview.mp4) · Credit on the end card: *Made by Dr. Swapnil Agrawal*

## The brief
"ZMC fractures & it's management, Zack D animation style, animation properly good."
Treatment menu (3 options) -> creator picked: **cricket ball hits cheek -> slow-mo -> zygoma breaks at 4 joints -> signs -> Waters/SMV/CT -> conservative / Gillies lift / 3-point ORIF -> recap**.

## Process, step by step
1. **Treatment menu first, storyboard stills before the full render** (repo rule). One clear story hook (cricket ball) beats a lecture.
2. **Script** (`vo.json`): 7 Hinglish lines, one on-screen action per phrase. Medical terms stay English (infraorbital rim, ZM buttress, ORIF).
3. **Voice** (`tts.py`): Cartesia `sonic-latest`, language `hi`, cloned voice, with `add_timestamps` **and** `add_phoneme_timestamps`. Keys from env (`CARTESIA_API_KEY`, `CARTESIA_VOICE_ID`), never committed. `sonic-2` returns 400. `speed.py` plays VO 1.12x (atempo) and rescales the timestamps; `timing.py` lays lines on one timeline (`ST`, `WORDS`, `PHON`).
4. **Look sheet** (`project.json`): palette #0B1E3A / #6FD3FF / #F4EBDD / #FF3B3B / #FFC23D, titles `slam-squash`, captions `outline-bold`. `lint.py` must pass before rendering.
5. **Characters = raster pose packs, not vectors.** Host and patient generated as glossy Zack D masters, then image-edited pose keys with the master as the only reference ("same framing, same size"):
   - host: master, point (+ mid key), open hands (+ mid), warn (+ mid), thumbs (+ mid), blink, mouths A/E/O/M
   - patient: master -> impact -> wince -> swollen -> swollen_wince
   - `prep_host.py` cuts them out and registers every pose to the master (`cut/host_reg.json`) so nothing slides.
   - Big arm moves get a **drawn mid key** (rest -> mid -> pose). Flow tweens turn big moves into mush.
6. **Acting kit** (`motion2d/acting.py`): gestures are triggered by VO words (`speech_beats` + `GESTURE_WORDS`), lip-sync from **phoneme timestamps** (`PhonemeFace`, now in the kit), blinks, loudness `HeadBob`, `StopMo` on twos, and every character frame logged with `MotionLog` for `motion_qa --check`.
7. **Real references, not invented anatomy** (`docs/REFERENCES.md`, see `CREDITS.md`):
   - skull front/side + isolated zygoma from BodyParts3D (CC BY-SA 2.1 JP), turned into the x-ray look **from their own pixels** (`prep_skull.py`). The zygoma is masked so it can actually push in, rotate and crack along the 4 sutures.
   - Waters, SMV (jug-handle) and coronal CT films: `ref_fetch` -> `ref_restyle --style film` -> `ref_check` (r = 0.81 / 0.66 / 0.95), license + author recorded.
   - miniplate cut from a real osteosynthesis photo (r = 0.63).
   - No free elevator photo existed, so the Gillies lift is drawn as a glowing path, not a fake instrument.
8. **Consistency rule:** pick the injured side once (patient's LEFT = image right) and mirror any asset that disagrees (impact frame was mirrored). Check every film's arrow side.
9. **Render** (`render.py`, `run.sh`): frames rendered in parallel chunks (`render.py video <start> <end> out.mp4`), stills with `render.py png <t> out.png` for the storyboard. Encode in `/tmp` or `out/` then copy (workspace writes can I/O-error).
10. **Audio** (`audio.py`): VO + SFX on every action (whoosh, crack, ping, plate clicks) + ducked music bed, loudness -14 LUFS, peak < -1 dBFS.
11. **Captions** (`captions.ass`): word-pop, outline-bold; long lines scaled to fit the frame width.
12. **Gates:** `qa.py` PASSED. `motion_qa --check` flagged 4 holds > 1.5 s (patient wince at 3.2 s, swollen_wince at 34.2 s, host rest at 50.5 s, end thumbs). **Lesson:** while the camera sits on one face for > 1.5 s, add an acting beat (a second wince key, a nod, a small head turn). Next video should fix these before delivery.

## Mistakes caught on the way (learn from them)
- Generated ball came with a green blob under it: always check alpha cut-outs on a contact sheet.
- `ref_fetch --loose` pulls unrelated hits: search specific titles.
- Lightbox film scenes can trip the frozen-picture gate: give films a slow drift and the host a gesture.

## Run
```
python3 tts.py && python3 speed.py      # needs CARTESIA_API_KEY, CARTESIA_VOICE_ID
python3 prep_host.py && python3 prep_skull.py
python3 audio.py
bash run.sh                             # renders out/c0..c2.mp4
# concat + mix + burn captions, then: motion_qa.py --check --chars --motion out/motion.json ; qa.py out/final.mp4 captions.ass
```
Image assets are not committed (AI-generated characters + CC films: regenerate/refetch with the steps above; sources in `CREDITS.md`).
Clinical content should be checked by a clinician before publishing.
