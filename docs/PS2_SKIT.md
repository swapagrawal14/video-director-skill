# PS2 skit: 60-second comedy skits that look like a 2003 PlayStation 2 cutscene

A recurring **original** 4-person cast, one situation in one setting, 14-18 hard-cut shots with one short line each,
yellow subtitles with the shouted word in CAPS, a deadpan straight man who wins every scene by doing nothing, and a
slowed + reverbed music bed very low under the voices. Vertical 1080x1920, about 60 s.

**Acting (default `acting: "talker"`, Rigpop Talk method, docs/CHARACTERS.md):** the jaw flap and blink are painted
into the still, then the whole still gets one smooth sub-pixel life transform (breathe, sway, loudness lift); the
action is a hard swap key a -> last key held 1.1-2.2 s and back, landed on the `on` word (no mid key b, no c<->b jabs).
A scene `"host": {"pack": "hosts/dentist", "x": .72, "y": 1.0, "h": .62}` draws a host pack with `hosts/talker.py` over
the still. `"acting": "legacy"` (project `ps2.acting` or per scene) keeps the old twos + stiff head snaps.

Raster only, like every engine here: each shot is **three image-model stills of one framing** (key a = talking,
b/c = the one small action), animated in code by `motion2d/ps2.py` (exaggerated PS2 jaw flap, blinks, stiff head
snaps, low-res + bloom + slight aliasing finish). No image-to-video model, no 3D engine, no paid clips needed.

| Piece | File |
|---|---|
| Helper (every step below) | `scripts/ps2_skit.py` |
| Animation kit | `motion2d/ps2.py` (`render_skit`, `jaw_flap`, `blink`, `stiff_head`, `ps2_finish`, `boxed_43`) |
| Subtitle look | `scripts/captions.py --preset ps2` (`docs/TEXT_STYLES.md`) |
| Grade for outside footage | `scripts/grade.py --look ps2 --lowres 0.5 --bloom 0.35 --vignette 0.2` |
| Voices | `scripts/tts_cartesia.py` (per-character `voice_env`, `speed`, `--timestamps`), `scripts/tts_free.py` (Edge fallback) |
| Worked example | `examples/ps2-skit-dentist/` (Hinglish, *Dentist ke apne rules...*) |
| Tests | `tests/test_ps2.py`, `tests/test_ps2_skit.py` |

---

## 1. The format rules (`ps2_skit.py check` enforces them)

| Rule | What check does |
|---|---|
| 14 to 18 shots, **one line per shot** | ERROR outside 14-18 |
| Every line **3 to 12 words** | ERROR per shot |
| Cast = 4 people: 1 `straight`, 2 `loud`, 1 `wildcard` (`cast.json` `role`) | ERROR on any other mix |
| The straight man answers with **"Mm."** plus a dry rule or fact, never raises his voice | ERROR if he never says "Mm." or shouts a `*WORD*`; WARN on "!" in his line |
| Most lines are the loud friends reacting | WARN under 40 % |
| **Escalate**: every shot a little more absurd | (writing rule, read it yourself) |
| A **callback** to an early line near the end | ERROR if no late line (last 40 %) repeats a key word of an early one (first 40 %); or declare `callback: 3 -> 16` |
| The **last line is the straight man's** and ends **cold** | ERROR if someone else ends it, or it has "!", "?" or a shout |
| **Title** 3 to 6 words ending in `"..."` (*The autobahn has rules...*) | ERROR |
| **One setting** per skit, reused in every still | WARN without a `setting:` line |
| About **60 s** | ERROR outside 40-80 s, WARN outside 50-70 s (estimated from words + speed, or `timing.json` once VO exists) |
| Few wide shots | WARN on more than 2 `wide` (see *Honest limits*) |
| Every shot has one small `action` | WARN when missing |

Timing (`ps2_skit.py plan` writes it per scene, `build_timing.py` reads it): each shot = `lead` + the VO + `hold`
(0.10 s). `lead` is 0.05 s, except a straight-man line that starts with "Mm.": 0.45 s, the beat of silence before
"Mm.". `outro_tail` 0.8 s. **Hard cut on the end of every line**, no gaps, no transitions, no camera moves.

Captions (`look.captions_preset: "ps2"`): Baloo 2 bold, PS2 yellow `#FFD400`, thick black outline, no box, bottom
centre above the Shorts/Reels UI, the **exact whole line for the whole shot**, hard on/off on the cut (no fades, no
karaoke, never two lines on screen). Mark the shouted word in `skit.md` as `*WORD*` or `[WORD]`: the subtitle shows
it in CAPS (`The SLOW lane?!`), the voice reads it plainly. `title_motion: "none"`: no titles in the video; the title +
1 emoji is the post caption (`project.json` `post_caption`), with the credit.

Music: `ps2_skit.py music` slows (pitch drops with tempo, x0.85) and reverbs a bed; `music_gain` 0.16 keeps it very low
under the voices; the mix normalises to -14 LUFS. Use a track the user is allowed to use (`--src`), the procedural
lofi bed (default), or post without music and add the platform's library sound.

---

## 2. Workflow (end to end)

```bash
D=projects/my-skit                                   # git-ignored; examples/ keep source only
mkdir -p $D && cp examples/ps2-skit-dentist/cast.json $D/   # or write the user's own cast (section 3)
# 1. write $D/skit.md (format below), then:
python3 scripts/ps2_skit.py check $D                 # fix every ERROR before anything else
python3 scripts/ps2_skit.py plan  $D/skit.md -o $D   # project.json + prompts/ (ALL.md lists every still)
# 2. stills: generate prompts/cast_*.txt -> cast/<id>.png once per series,
#    then every prompts/shotNN_{a,b,c}.txt -> stills/shotNN_{a,b,c}.png (attach the sheets of everyone in frame)
# 3. voices: Cartesia per-character ids from env, else free Edge voices; then timing.json
python3 scripts/ps2_skit.py voices $D                # --engine cartesia|edge to force one
python3 scripts/ps2_skit.py check  $D                # again, now on the real timing.json duration
# 4. face anchors for the jaw flap + blinks; check the sheets by eye
python3 scripts/ps2_skit.py anchors $D --sheet       # --yunet face_detection_yunet_2023mar.onnx (or $PS2_YUNET_MODEL)
python3 scripts/ps2_skit.py anchors $D --set "09:mouth=0.48,0.44;mouth_w=0.05" --sheet   # fix a shot by hand
# 5. acting plan + word times, music, subtitles
python3 scripts/ps2_skit.py sync $D                  # animation_plan.json (posepack per shot) + ps2_words.json
python3 scripts/ps2_skit.py music $D [--src licensed_track.wav]
python3 scripts/ps2_skit.py captions $D              # captions.ass, preset ps2
# 6. storyboard stills -> the user's yes -> full render -> finish gate
python3 scripts/ps2_skit.py render $D --stills-at 1,8.5      # shots/*.png storyboard, no video
python3 scripts/ps2_skit.py render $D --placeholder --video-only   # animatic before stills exist (never deliver)
python3 scripts/ps2_skit.py render $D --name Skit.mp4        # video_only.mp4 + mix.py + mux.py
python3 scripts/finish.py $D $D/Skit.mp4 $D/captions.ass --chars  # must print SHIPPABLE
```

The normal SKILL.md gates still hold: treatment menu first, look sheet (`plan` fills `look` with the series
reuse reason), **storyboard stills approved by the user** before the full render, `finish.py` SHIPPABLE, never post.

`skit.md` format (one table, the header row names the columns; `on`, `with`, `vo` are optional):

```markdown
# Dentist ke apne rules...

setting: a small beige 2000s dental clinic waiting room, one green dental chair under a round lamp, ...
callback: 3 -> 16

| # | who | line | camera | expression | detail | action | on | with |
|---|---|---|---|---|---|---|---|---|
| 1 | MONTY | Bhai, drill ki *awaaz* sun ke hi dard ho raha hai! | close-up | wide-eyed, sweating | the bench | grips the bench edge | awaaz | |
```

- `camera`: `close-up`, `medium`, `two-shot`, `over-the-shoulder`, `wide` (aliases `cu`, `ms`, `ots`, `ws`).
- `detail`: the part of the one setting in view. `action`: the ONE small body action (keys b and c).
- `on`: the word the action lands on (else ~35 % into the line). `with`: who else is in frame (their sheet is attached).
- `vo`: what the voice reads, when it should differ from the subtitle (spelling for TTS).

---

## 3. Cast and voices

Build the cast once per series and reuse it in every skit. **Make your own cast; never copy another creator's
characters** (names, looks, catchphrases). `cast.json`:

```json
{"series": "...", "language": "hi", "credit": "Dr. Swapnil Agrawal", "emoji": "🦷", "frame": "9:16",
 "palette": ["#22262c", "#6d7568", "#bcae8a", "#ece4cf", "#FFD400"],
 "cast": [{"id": "KABIR", "name": "Kabir", "role": "straight", "age": "34-year-old man,",
           "personality": "...", "tic": "\"Mm.\" then a dry rule",
           "look": "exact outfit + hair, reused word for word in every image prompt",
           "voice_env": "CARTESIA_VOICE_ID_KABIR", "speed": 0.88,
           "edge_voice": "hi-IN-MadhurNeural", "edge_rate": "-12%", "edge_pitch": "-10Hz"}, ...]}
```

| Role | Personality | Voice direction | Example (dentist cast) |
|---|---|---|---|
| `straight` | calm, deadpan, says very little, always in control; wins by doing nothing | low, slow (Cartesia `speed` ~0.88), a beat of silence before "Mm." | Kabir: `CARTESIA_VOICE_ID_KABIR`, Edge `hi-IN-MadhurNeural` -12 % / -10 Hz |
| `loud` | panics first, asks the obvious question loudly | high energy, fast (~1.15) | Pinky: `CARTESIA_VOICE_ID_PINKY`, Edge `hi-IN-SwaraNeural` +15 % / +15 Hz |
| `loud` | overreacts, takes it personally | high energy, fast (~1.18) | Monty: `CARTESIA_VOICE_ID_MONTY`, Edge `hi-IN-MadhurNeural` +18 % / +8 Hz |
| `wildcard` | unbothered, gets special treatment for no reason | relaxed (~0.92) | Nani: `CARTESIA_VOICE_ID_NANI`, Edge `hi-IN-SwaraNeural` -10 % / -20 Hz |

- **Cartesia (premium / the user's own voices):** set `CARTESIA_API_KEY` and one env var per character
  (`CARTESIA_VOICE_ID_KABIR` ...). `cast.json` stores only the env var's **name** (`voice_env`), so cloned voice ids
  and keys never enter the repo. `ps2_skit.py voices` uses Cartesia only when the key and every character's id are
  set; it runs `tts_cartesia.py --skip-existing --timestamps` (never re-bills a finished line; word + phoneme timings
  drive the lip flap and the subtitle). `python3 scripts/tts_cartesia.py $D --dry-run` shows which voice each shot
  would use without calling anything. A library voice the user may share can go in as `voice_id` instead.
- **Edge (free fallback):** per-character `edge_voice` / `edge_rate` / `edge_pitch` (two Hindi neural voices are
  enough for four people when rate and pitch differ clearly). Used when Cartesia is not set up, or for the lines a
  failed Cartesia run left missing. English casts: `en-US-GuyNeural`, `en-US-JennyNeural`, `en-GB-RyanNeural` etc.
- Every line becomes `vo/sNN.wav` (hardlinked to `vo/shotNN.wav`), then `timing.json`. Same voice every episode.

Stills: `prompts/cast_<id>.txt` makes one character sheet per person (full body, front, grey background). Attach the
sheets as references in **every** shot image so faces and outfits stay the same. Keys b and c of a shot keep key a's
exact framing; only the body does the action. Mouths stay closed in every still: `ps2.py` flaps the jaw.

---

## 4. 20 situations that fit the format

the autobahn · airport security · a drive-thru order · first day at the gym · a job interview · IKEA · a wedding speech · a parent-teacher meeting · a self-checkout · a hotel check-in · a speeding ticket ·
a haunted house · a car dealership · a fancy restaurant · jury duty · a dentist (`examples/ps2-skit-dentist/`) ·
a moving day · a camping trip · a bank · the straight man babysits

Pick one, keep ONE setting (the car, the counter, the waiting room) for every still, and let the straight man's rule
be the thing that escalates the panic. Hinglish works as well as English (`language` in `cast.json`).

---

## 5. Honest limits

- **Wide shots and small faces fail motion QA.** In a wide shot the face is a few dozen pixels, so the jaw flap and
  blinks barely change the picture: `motion_qa.py` can flag a **frozen picture** (nothing moves for too long) or
  **camera-only** (one still, only small global changes). Prefer close-ups, two-shots, mediums and
  over-the-shoulders; `check` warns on more than 2 wides. Give a wide shot a big action in keys b/c.
- **Face anchors.** `anchors` finds the mouth/eyes with OpenCV. The Haar cascades are missing on OpenCV 5.x builds,
  so there you need the **YuNet** model (`--yunet face_detection_yunet_2023mar.onnx` from opencv_zoo, Apache-2.0, or
  `$PS2_YUNET_MODEL`). Without it (or when a stylised face is not found) the shot falls back to default anchors:
  set them by hand with `--set "NN:mouth=x,y;mouth_w=w"` and **always look at `--sheet`** (`shots/anchors_NN.png`)
  before rendering. A wrong anchor flaps the chin of the wrong spot.
- **Stills are AI-generated.** Character consistency across 48 stills (16 shots x 3 keys) depends on the image
  model and the attached sheets; nothing here verifies that Kabir in shot 3 is the same Kabir in shot 16. Check
  every still **by eye** (outfit, hair, glasses, the setting) and regenerate off-model ones before the storyboard.
- It is a puppet lip flap, not real lip-sync: on purpose for the PS2 look, but do not promise mouth shapes per word.
- The music bed must be licensed for the user, or added on the platform when posting.

Credit: Dr. Swapnil Agrawal.
