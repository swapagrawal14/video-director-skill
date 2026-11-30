# Real references for accuracy-critical graphics (hard rule)

AI image models do not draw specific things right in one shot: an instrument (Adams plier vs Weingart vs
Howe), a radiograph view (OPG vs PA ceph vs lateral ceph vs Waters), a plate's hole pattern, a device, an
anatomy landmark. A wrong graphic in a teaching video is worse than no graphic. So:

**Anything that must be correct starts from a REAL image of that exact thing, is turned into the video's art
style, and is checked against the real image before it goes in the video.**

## Workflow
1. **List the accuracy-critical items** in the action sheet (`"ref": "lateral ceph"`): every named
   instrument, radiograph, film/sensor, device, appliance, landmark or anatomy view.
2. **Fetch real references**: `python3 scripts/ref_fetch.py "<exact name>" -o <proj>/refs/<item> -n 6`
   (Wikimedia Commons, free licences, author/licence saved in refs.json, never SVG). For items not on Commons,
   find a real image on the web (manufacturer page, textbook figure, journal open-access figure) and pass
   `--url`; record its licence by hand. Open `sheet.jpg` and pick the image that truly is the thing.
   Never use a reference you have not looked at.
3. **Turn it into the house look**, one of:
   - `scripts/ref_restyle.py ref.jpg out.png --style film` for **radiographs**: the real grey levels stay
     (they ARE the content), framed as a film on a lightbox with a thick doodle border. Never redraw an x-ray.
   - `--style kdoodle|riso|ink [--cutout]` for clean product shots of instruments/devices: outline comes from
     the real edges, fills from its real colours pastelised (or `--palette` of the look sheet).
   - **Image edit** for messy photos or when the look needs a true redraw: the REAL image is the FIRST
     reference, the look-sheet/style frame second; prompt "redraw exactly this <item>: same shape,
     proportions, parts and count; only change the rendering to <look>". Do not let the model invent parts.
4. **Gate**: `python3 scripts/ref_check.py ref.jpg styled.png` (edge-map correlation r, default min 0.5; a faithful restyle scores ~0.7-0.9, a different image ~0;
   writes a side-by-side + overlay sheet). FAIL = redo from the ref. Then look at the sheet yourself:
   count holes, tines, beaks; check the anatomy/landmarks are where they are on the real one.
5. **Credit**: add the refs.json lines to CREDITS.md (CC BY / BY-SA need attribution).

Labels on a real-based graphic point at what is really there (arrows to the real landmark), never at a
guessed spot.
