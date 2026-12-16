# Brushing in 4 steps (flat-hands demo)

~19 s, 1080x1920, 24 fps, Hinglish VO (Cartesia, `vo/`). Flat-hands kit: `motion2d/flathand.py` +
`motion2d/handrig.py`, how it works in `docs/FLAT_HANDS.md`.

```
python3 examples/flathands-brushing/render.py --still 1.2,5.6,10.6,15.7
python3 examples/flathands-brushing/render.py --chunk 0/2      # then 1/2
python3 examples/flathands-brushing/render.py --concat 2
python3 examples/flathands-brushing/render.py --audio --mux Brushing_4_steps.mp4
python3 scripts/finish.py examples/flathands-brushing examples/flathands-brushing/Brushing_4_steps.mp4
```
Steps: fluoride toothpaste on the brush (tube hand squeezes, ribbon grows) -> brush at 45 degrees to the gums with short
gentle strokes (page scrolls to the teeth) -> 2 minutes, 2 times a day (timer badge) -> spit, don't rinse (open hand
shoves the glass away) -> thumbs-up credit. Hands are pose packs (image-model drawings of one hand, `assets/`)
registered by `HandRig`; every VO line has a hand doing the verb.

Facts (checked): ADA MouthHealthy "Brushing Your Teeth", ADA "Toothbrushes", NHS "How to keep your teeth clean".
Credit: Dr. Swapnil Agrawal.
