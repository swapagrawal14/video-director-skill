# Why your toothbrush is lying to you (retro collage demo)

~19 s, 1080x1920, 24 fps, Hinglish VO (Cartesia, `vo/`). Retro collage kit: `motion2d/collage.py`, how it works in
`docs/COLLAGE.md`. No characters: torn photo cut-outs (two brushes, a polygraph strip, a B&W mirror photo; image-model
raster in `assets/`), kinetic type, a Win98 pop-up, a 7-segment day counter over a calendar, grain + VHS.

```
python3 examples/collage-toothbrush-lies/render.py --still 1.0,4.4,10.0,15.6,18.4          # storyboard stills
python3 examples/collage-toothbrush-lies/render.py --chunk 0/4                             # then 1/4, 2/4, 3/4, one at a time
python3 examples/collage-toothbrush-lies/render.py --concat 4
python3 examples/collage-toothbrush-lies/render.py --audio --mux Toothbrush_lying.mp4
python3 scripts/finish.py examples/collage-toothbrush-lies examples/collage-toothbrush-lies/Toothbrush_lying.mp4
```
Beats: polygraph strip slams in, YOUR / TOOTHBRUSH / IS LYING drop, needle circled -> LOOKS FINE? on terracotta ->
hard cut to the frayed brush, WORN rises, label types "A worn brush cleans worse" -> ADA.exe pop-up types the rule ->
counter runs to 120 DAYS as calendar days get crossed off, 3-4 MONTHS -> FRAYED? CHANGE IT SOONER. -> credit card.
Each cut has a flash stutter; every sheet pushes in slowly.

Facts (checked): ADA MouthHealthy "Brushing Your Teeth" (replace every three or four months, or sooner if the bristles
are frayed; a worn toothbrush won't do a good job of cleaning), https://www.mouthhealthy.org/all-topics-a-z/brushing-your-teeth
and ADA "Toothbrushes", https://www.ada.org/resources/ada-library/oral-health-topics/toothbrushes.
Credit: Dr. Swapnil Agrawal.
