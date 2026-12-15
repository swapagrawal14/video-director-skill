# Dentist ke apne rules... (PS2 skit, ~60 s, 9:16, Hinglish)

A 2003 PlayStation 2 cutscene comedy skit in one beige dental-clinic waiting room. Monty and Pinky panic about the
drill, the queue and a dental chair turning by itself; Nani jumps the queue and gets a toffee; Kabir answers every
panic with "Mm." and a clinic rule, then ends it cold: his appointment is tomorrow, he only came to drop off floss.

Original recurring cast for this repo (*Waiting Room Rules*): Kabir (straight man), Pinky and Monty (loud friends),
Nani (wildcard). 16 shots, one line each, callback 3 -> 16 (floss), 1 wide shot.

Source only (no stills, voices or renders are committed):

| File | What it is |
|---|---|
| `cast.json` | the cast: role, look (reused word for word in prompts), Cartesia `voice_env` + `speed`, Edge fallback voice |
| `skit.md` | title, setting, callback and the shot table (`*word*` = shouted, CAPS in the subtitle) |
| `project.json` | written by `python3 scripts/ps2_skit.py plan examples/ps2-skit-dentist/skit.md -o examples/ps2-skit-dentist --force` |
| `prompts/` | cast sheets + `shotNN_{a,b,c}.txt` for every still, all in `prompts/ALL.md` |

Make it: copy this folder to `projects/`, generate the stills from `prompts/`, then follow `docs/PS2_SKIT.md`
(`voices` -> `anchors --sheet` -> `sync` -> `music` -> `captions` -> storyboard -> `render` -> `finish.py` SHIPPABLE).
A quality bar for the format, never a template: a new skit gets its own situation, setting and lines.

Credit: Dr. Swapnil Agrawal.
