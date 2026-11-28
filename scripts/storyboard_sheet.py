#!/usr/bin/env python3
"""Storyboard sheet for approval BEFORE any full render (raster / pose-pack videos).

Composites each scene from the real assets: background + work piece (cast etc.)
+ optional prop + the host pose for that scene + a starburst step number + caption
bubble, then lays the frames out as a 3-column sheet with a note under each.

Usage:
  python3 scripts/storyboard_sheet.py spec.json [out.jpg]

spec.json:
{
  "bg": "bench.png",                       # 9:16 background (e.g. 768x1376)
  "font": "handdrawn/fonts/Baloo2-800-normal.ttf",
  "piece": {"img": "cast.png", "x": 54, "y": 520, "w": 660},   # work piece, cut out
  "prop":  {"img": "plier.png", "x": 420, "y": 470, "w": 330}, # shown when scene.prop
  "poses": {"talk": "host_talk.png", "point": "host_point.png"},
  "hook":  "my_overlay.py",                # optional: def draw(frame, i, scene, ctx)
  "scenes": [
    {"caption": "U-loop at mesial third of canine", "pose": "talk",
     "step": 2, "prop": true, "note": "Plier bends wire up, loop forms"}
  ]
}
The hook draws per-scene state on the work piece (e.g. a procedurally bent wire);
ctx gives piece_xy and piece_size so the overlay sits in the piece's own coords.
Look at the sheet yourself, then send it to the user and wait for their yes.
"""
import json, math, sys, os, importlib.util
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage

def cutout(path, thr=238, include_bottom=False):
    """White background -> alpha. Flood-fills only from the top and the upper sides
    (and bottom only when include_bottom), so white INSIDE the figure (a lab coat
    cropped at the frame bottom) stays opaque. Use include_bottom=True and a lower
    thr (~215) for props/objects floating on white with off-white backgrounds."""
    im = Image.open(path).convert("RGBA"); a = np.array(im)
    lab, _ = ndimage.label(a[..., :3].min(axis=2) > thr)
    h = lab.shape[0]; up = int(h * 0.6)
    seeds = [lab[0], lab[:up, 0], lab[:up, -1]] + ([lab[-1], lab[:, 0], lab[:, -1]] if include_bottom else [])
    border = set(np.unique(np.concatenate(seeds))) - {0}
    a[..., 3] = np.where(np.isin(lab, list(border)), 0, 255).astype(np.uint8)
    im = Image.fromarray(a); im.putalpha(im.split()[3].filter(ImageFilter.GaussianBlur(1)))
    return im.crop(im.getbbox())

def burst(d, cx, cy, r, n, col, font):
    P = [(cx + (r if i % 2 == 0 else r * .62) * math.cos(i * math.pi / 12),
          cy + (r if i % 2 == 0 else r * .62) * math.sin(i * math.pi / 12)) for i in range(24)]
    d.polygon(P, fill=(255, 245, 120), outline=(20, 20, 20), width=5)
    f = ImageFont.truetype(font, int(r * 1.1)); tw = d.textlength(str(n), font=f)
    d.text((cx - tw / 2 + 4, cy - r * .62 + 4), str(n), fill=(20, 20, 20), font=f)
    d.text((cx - tw / 2, cy - r * .62), str(n), fill=col, font=f)

def main(spec_path, out="storyboard.jpg"):
    base = os.path.dirname(os.path.abspath(spec_path)); S = json.load(open(spec_path))
    P = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    FB = S.get("font", "handdrawn/fonts/Baloo2-800-normal.ttf")
    FB = FB if os.path.isabs(FB) else os.path.join(root, FB)
    bg = Image.open(P(S["bg"])).convert("RGBA"); BW, BH = bg.size
    pc = S.get("piece"); piece = None
    if pc:
        piece = cutout(P(pc["img"]), 215, True); piece = piece.resize((pc["w"], int(piece.height * pc["w"] / piece.width)))
    pr = S.get("prop"); prop = None
    if pr:
        prop = cutout(P(pr["img"]), 225, True); prop.thumbnail((pr["w"], pr["w"]))
    poses = {k: cutout(P(v)) for k, v in S.get("poses", {}).items()}
    hook = None
    if S.get("hook"):
        spec = importlib.util.spec_from_file_location("hook", P(S["hook"])); hook = importlib.util.module_from_spec(spec); spec.loader.exec_module(hook)
    cols = [(230, 50, 60), (130, 90, 220), (220, 40, 170)]
    frames = []
    for i, sc in enumerate(S["scenes"]):
        f = bg.copy()
        if piece: f.paste(piece, (pc["x"], pc["y"]), piece)
        if hook: hook.draw(f, i, sc, {"piece_xy": (pc["x"], pc["y"]) if pc else (0, 0), "piece_size": piece.size if piece else (0, 0)})
        d = ImageDraw.Draw(f)
        if prop and sc.get("prop"): f.paste(prop, (pr["x"], pr["y"]), prop)
        if sc.get("pose") in poses:
            p = poses[sc["pose"]].copy(); p.thumbnail((int(BW * .56), int(BH * .41)))
            f.paste(p, (BW - p.width + 20, BH - p.height), p)
        if sc.get("step"): burst(d, 120, 230, 85, sc["step"], cols[sc["step"] % 3], FB)
        fnt = ImageFont.truetype(FB, 40); lines = [""]
        for w in sc.get("caption", "").split():
            if d.textlength(lines[-1] + " " + w, font=fnt) > BW - 170: lines.append(w)
            else: lines[-1] = (lines[-1] + " " + w).strip()
        d.rounded_rectangle((40, 60, BW - 40, 80 + 50 * len(lines)), 40, fill="white", outline=(20, 20, 20), width=5)
        for j, l in enumerate(lines):
            d.text((BW / 2 - d.textlength(l, font=fnt) / 2, 66 + 50 * j), l, fill=(30, 20, 20), font=fnt)
        frames.append((f.convert("RGB"), sc.get("note", "")))
    TW, TH = BW // 2, BH // 2; rows = math.ceil(len(frames) / 3)
    board = Image.new("RGB", (TW * 3 + 80, (TH + 90) * rows + 40), (250, 236, 110)); d = ImageDraw.Draw(board)
    for i, (fr, note) in enumerate(frames):
        x = 20 + (i % 3) * (TW + 20); y = 20 + (i // 3) * (TH + 90)
        board.paste(fr.resize((TW, TH)), (x, y)); d.rectangle((x, y, x + TW, y + TH), outline=(20, 20, 20), width=5)
        d.text((x + 4, y + TH + 6), f"S{i}", fill=(200, 40, 60), font=ImageFont.truetype(FB, 30))
        d.text((x + 4, y + TH + 42), note, fill=(30, 20, 20), font=ImageFont.truetype(FB, 22))
    board.save(out, quality=86); print("wrote", out)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "storyboard.jpg")
