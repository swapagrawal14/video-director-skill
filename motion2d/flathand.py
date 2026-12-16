"""Flat-hands kit: flat 2D recipe-style motion graphics where a solid-colour cartoon hand DOES each step (cut, pour,
whisk, crack, knead, squeeze, brush), with flat props, typewriter labels, number badges and a soft pastel ground
(docs/FLAT_HANDS.md). The hand itself is a registered pose pack driven by motion2d/handrig.py.

What makes the look (from a frame-by-frame study of a recipe reference, see docs/FLAT_HANDS.md "Why it works"):
  * one action per beat, performed by a hand whose forearm always runs off a frame edge (the body is implied)
  * drawn on ones/twos (~17-24 new pictures a second) with key poses for the action and in-betweens, eased with
    overshoot; repeated actions (saw, whisk) have 3-4 strokes with slightly different spacing
  * props slide in from the bottom with a back-ease overshoot, react with squash (a tube dents, a piece drops and
    bounces), and the whole layout SCROLLS vertically to the next step instead of cutting
  * a thin rounded label types on letter by letter at the top, holds, and deletes letter by letter when the step ends
  * number badges (190 C, 20 min) pop in with overshoot; soft flat pastel ground, no texture, no outlines on props

    import sys; sys.path.insert(0, 'motion2d')
    from flathand import pastel_bg, type_label, badge, slide_in, ribbon, Scroll
    from handrig import HandRig, HandTrack, verbs
    fr = pastel_bg(1080, 1920, '#CFE9DF', '#BFE0D4')
    put(fr, type_label('Fluoride toothpaste', t - 0.2, t_out=3.0), 540, 260)
    put(fr, badge('2 MIN', t - 6.0, ring=clamp((t - 6.2) / 2)), 820, 520)
    ribbon(fr, pts, width=26, color='#FFFFFF', grow=u)          # toothpaste / batter / sauce stream
Credit: Dr. Swapnil Agrawal.
"""
import math
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from comp import put, canvas
from motion import back, clamp, ease, ease_out
import textures as tx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LABEL_FONT = os.path.join(ROOT, 'fonts', 'quicksand.ttf')
BADGE_FONT = os.path.join(ROOT, 'fonts', 'fredoka.ttf')
_F = {}


def _font(path, size, weight=None):
    k = (path, size, weight)
    if k not in _F:
        f = ImageFont.truetype(path, size)
        if weight:
            try: f.set_variation_by_name(weight)
            except Exception: pass
        _F[k] = f
    return _F[k]


def pastel_bg(w, h, top='#CFE9DF', bottom=None, blob=None, blob_color=None, seed=0):
    """soft flat pastel ground: a very gentle vertical gradient and optional one big soft blob shape (no texture)."""
    fr = np.asarray(tx.gradient(w, h, top, bottom or top), np.float32)
    if blob:
        cx, cy, r = blob; yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        m = np.clip((r - np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)) / 3, 0, 1)[..., None]
        fr = fr * (1 - m) + np.array(tx.rgb(blob_color or bottom or top), np.float32) * m
    return fr


def type_label(text, t, t_out=None, size=64, color='#FFFFFF', cps=16.0, del_cps=28.0, cursor=True, weight='Medium',
               font=None, tracking=0.04, box=None):
    """Typewriter label: letters type on (cps), a thin caret blinks, then at t_out the text deletes letter by letter
    (del_cps). t is seconds since typing starts. Returns a FIXED-size RGBA (paste by centre). box: optional (fill,
    pad, radius) rounded box behind the text."""
    f = _font(font or LABEL_FONT, size, weight)
    asc, desc = f.getmetrics(); tr = tracking * size
    widths = [f.getlength(c) for c in text]; tw = sum(widths) + tr * max(0, len(text) - 1)
    padx, pady = (box[1] if box else 10), (box[1] // 2 if box else 8)
    W, H = int(tw + 2 * padx + size * 0.3), int(asc + desc + 2 * pady)
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    if t < 0: return im
    n = min(len(text), int(t * cps) + 1)
    if t_out is not None and t >= t_out:
        n = max(0, len(text) - int((t - t_out) * del_cps))
        if n == 0: return im
    d = ImageDraw.Draw(im)
    if box: d.rounded_rectangle([0, 0, W - 1, H - 1], radius=box[2], fill=tx.rgb(box[0]) + (255,))
    x = W / 2 - tw / 2
    for c, wc in zip(text[:n], widths[:n]):
        d.text((x, pady), c, font=f, fill=tx.rgb(color) + (255,)); x += wc + tr
    typing = n < len(text) and (t_out is None or t < t_out)
    if cursor and (typing or int(t * 2.2) % 2 == 0) and (t_out is None or t < t_out + 0.05):
        d.rectangle([x + 2, pady + asc * 0.12, x + 2 + max(2, size // 18), pady + asc + desc * 0.4], fill=tx.rgb(color) + (255,))
    return im


def badge(text, t, sub=None, kind='circle', size=230, fill='#FFFFFF', ink='#F25C3C', ring=None, ring_color=None,
          font=None):
    """Number badge (190 C, 20 min, 2x): pops in with overshoot (scale baked into the layer), optional progress ring
    0..1 that sweeps around it (a timer filling). kind 'circle' or 'pill'. t = seconds since it starts.
    Returns RGBA of a fixed size."""
    S = int(size * 1.5); im = Image.new('RGBA', (S, S if kind == 'circle' else int(S * 0.62)), (0, 0, 0, 0))
    if t < 0: return im
    sc = back(clamp(t / 0.32), 2.2) if t < 0.32 else 1.0
    W, H = im.size; k = 3
    big = Image.new('RGBA', (W * k, H * k), (0, 0, 0, 0)); d = ImageDraw.Draw(big)
    cx, cy = W * k / 2, H * k / 2; r = size * k / 2 * sc
    if r < 2: return im
    if kind == 'circle':
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=tx.rgb(fill) + (255,))
        if ring is not None and ring > 0:
            rr = r * 1.12; w = max(4, int(size * k * 0.05))
            d.arc([cx - rr, cy - rr, cx + rr, cy + rr], -90, -90 + 360 * clamp(ring), fill=tx.rgb(ring_color or ink) + (255,), width=w)
    else:
        d.rounded_rectangle([cx - r * 1.25, cy - r * 0.5, cx + r * 1.25, cy + r * 0.5], radius=int(r * 0.5), fill=tx.rgb(fill) + (255,))
    f = _font(font or BADGE_FONT, max(8, int(size * k * (0.30 if len(text) > 3 else 0.38) * sc)))
    tw = f.getlength(text); asc, desc = f.getmetrics()
    ty = cy - (asc + desc) / 2 - (r * 0.12 if sub else 0)
    d.text((cx - tw / 2, ty), text, font=f, fill=tx.rgb(ink) + (255,))
    if sub:
        fs = _font(LABEL_FONT, max(8, int(size * k * 0.13 * sc)), 'Bold'); sw = fs.getlength(sub)
        d.text((cx - sw / 2, ty + asc + desc * 0.2), sub, font=fs, fill=tx.rgb(ink) + (255,))
    return big.resize((W, H), Image.LANCZOS)


def slide_in(t, t0, dur=0.5, dist=900, frm='bottom', overshoot=1.6):
    """offset (dx, dy) for a prop sliding in from an edge with a back-ease overshoot; (0, 0) once settled"""
    u = clamp((t - t0) / dur)
    o = (1 - back(u, overshoot)) * dist
    return {'bottom': (0, o), 'top': (0, -o), 'left': (-o, 0), 'right': (o, 0)}[frm]


def ribbon(fr, pts, width=24, color='#FFFFFF', grow=1.0, shade=None, cap=True, ss=2):
    """Draw a thick flat stream along a polyline, grown to `grow` (0..1) of its length: toothpaste, batter, sauce,
    a pour stream. Optional darker `shade` line on one side for a flat 2-tone look. Raster (cv2 polylines AA)."""
    if grow <= 0 or len(pts) < 2: return
    P = np.array(pts, np.float32); seg = np.hypot(*np.diff(P, axis=0).T); tot = seg.sum() * clamp(grow)
    out = [P[0]]; acc = 0.0
    for i, L in enumerate(seg):
        if acc + L >= tot:
            f = (tot - acc) / max(1e-6, L); out.append(P[i] + (P[i + 1] - P[i]) * f); break
        out.append(P[i + 1]); acc += L
    Q = np.array(out)
    x0, y0 = Q.min(0) - width * 2; x1, y1 = Q.max(0) + width * 2
    H, W = fr.shape[:2]; x0, y0 = int(max(0, x0)), int(max(0, y0)); x1, y1 = int(min(W, x1)), int(min(H, y1))
    if x1 <= x0 or y1 <= y0: return
    m = np.zeros(((y1 - y0) * ss, (x1 - x0) * ss), np.uint8)
    q = ((Q - [x0, y0]) * ss).astype(np.int32)
    cv2.polylines(m, [q], False, 255, int(width * ss), cv2.LINE_AA)
    if cap:
        for p in (q[0], q[-1]): cv2.circle(m, tuple(int(v) for v in p), int(width * ss / 2), 255, -1, cv2.LINE_AA)
    a = cv2.resize(m, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA).astype(np.float32)[..., None] / 255
    reg = fr[y0:y1, x0:x1]
    reg[:] = reg * (1 - a) + np.array(tx.rgb(color), np.float32) * a
    if shade:
        m2 = np.zeros_like(m); q2 = q + [int(width * ss * 0.18), int(width * ss * 0.18)]
        cv2.polylines(m2, [q2], False, 255, int(width * ss * 0.35), cv2.LINE_AA)
        a2 = cv2.resize(m2, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA).astype(np.float32)[..., None] / 255 * a
        reg[:] = reg * (1 - a2) + np.array(tx.rgb(shade), np.float32) * a2


class Scroll:
    """vertical layout scroll between steps (the reference never cuts inside a recipe: the page slides up).
    stops: [(t, y_offset)], each move eased with a small overshoot over `dur`. at(t) -> current y offset."""

    def __init__(self, stops, dur=0.55, overshoot=1.3):
        self.stops = sorted(stops); self.dur = dur; self.ov = overshoot

    def at(self, t):
        y = self.stops[0][1]
        for i in range(1, len(self.stops)):
            tb, yb = self.stops[i]; ya = self.stops[i - 1][1]
            if t < tb: return y
            if t < tb + self.dur: return ya + (yb - ya) * back((t - tb) / self.dur, self.ov)
            y = yb
        return y


def squash_pop(t, t_land, amt=0.12):
    """(sx, sy) for a prop that just landed: damped squash and stretch"""
    s = t - t_land
    if s < 0: return 1.0, 1.0
    v = math.exp(-s * 7) * math.sin(s * 22) * amt
    return 1 + v, 1 - v
