# Dental implant in paper (paper-craft stop-motion demo)

~20 s, 1080x1920, stop motion on twos (12 drawings/s) at 24 fps, Hinglish VO (Cartesia, `vo/`). Paper-craft kit:
`motion2d/papercraft.py` + `motion2d/handrig.py`, how it works in `docs/PAPERCRAFT.md`.

```
python3 examples/papercraft-implant/render.py --still 1.0,4.6,7.6,10.5,15.4,18.6
python3 examples/papercraft-implant/render.py --chunk 0/2      # then 1/2
python3 examples/papercraft-implant/render.py --concat 2
python3 examples/papercraft-implant/render.py --audio --mux Implant_paper.mp4
python3 scripts/finish.py examples/papercraft-implant examples/papercraft-implant/Implant_paper.mp4
```
Story ("Ek daant gaya, aur gap reh gaya?"): a paper hand plucks a tooth out of a paper smile; the camera pushes through the gap into a jaw cross-section
that pops up layer by layer (bone, gum, teeth); the hand screws in the implant; sun and moon pass while new bone closes
around it; the hand fits the abutment and presses the crown on. Pieces are image-model cut-outs (`assets/`) turned
into paper with `paperify`, or code masks (`paper_shape`).

Facts (checked): EFP "Dental implants explained" and Johns Hopkins Medicine "Dental Implants" (titanium post in the
jaw, about two to six months of healing while bone fuses to it, then abutment and crown).
Credit: Dr. Swapnil Agrawal.
