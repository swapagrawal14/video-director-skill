"""Retro collage demo: "Why your toothbrush is lying to you" (9:16, Hinglish VO, ~19 s). docs/COLLAGE.md.

    python3 examples/collage-toothbrush-lies/render.py --still 1.9,4.4,6.8,9.4,11.2,15.9,18.2
    python3 examples/collage-toothbrush-lies/render.py --chunk k/4 for k=0..3 (one at a time), --concat 4, --audio --mux Toothbrush_lying.mp4

A new paper sheet on every beat (hard cuts with a flash stutter), kinetic type that drops / blurs in / zooms down / rises
from a mask, photo cut-outs with torn paper borders, a Win98 pop-up typing the rule, a 7-segment day counter over a
calendar whose days get crossed off, a constant slow push on every sheet, VHS + grain. No characters.
Facts (checked): ADA MouthHealthy "Toothbrushes" and "Brushing Your Teeth": replace every three to four months, or
sooner if the bristles are frayed; a worn toothbrush won't do as good a job cleaning. Credit: Dr. Swapnil Agrawal.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))

import cv2
import numpy as np
from PIL import Image, ImageDraw

from collage import (AnalogFinish, Kinetic, Win98Popup, breathe, counter_box, font, highlight_word, icon, label_bar,
                     paper_cutout, photo_print, stutter)
from comp import put, load_rgba
from motion import back, clamp, ease, ease_in, ease_out
from reel import Project, args
import textures as tx

A = lambda n: load_rgba(os.path.join(HERE, 'assets', n))
P = Project(HERE)
W, H, FPS = P.W, P.H, P.fps
S = [P.scene(i) for i in range(5)]
w = P.word
CREAM, INK, RUST, MUSTARD, TEAL = '#EDE6D6', '#1B1B1B', '#C8452B', '#E9C46A', '#2A9D8F'

# ---------------------------------------------------------------- assets
BRUSH_NEW = paper_cutout(A('brush_new.png').resize((760, 332), Image.LANCZOS), border=16, seed=1)
BRUSH_OLD = paper_cutout(A('brush_frayed.png').resize((780, 368), Image.LANCZOS), border=16, seed=2)
BRUSH_OLD_BIG = paper_cutout(A('brush_frayed.png'), border=20, seed=3)
POLY = paper_cutout(A('polygraph.png').resize((900, 436), Image.LANCZOS), border=12, seed=4)
MIRROR = photo_print(Image.open(os.path.join(HERE, 'assets', 'mirror_bw.jpg')).resize((520, 697), Image.LANCZOS), border=24, bw=True, seed=5, fade=0.15)


def calendar(n_crossed, seed=0):
    """printed month grid (correct numbers, drawn here) with red marker X's on the first n days"""
    cw, chh, cols = 112, 96, 7
    im = Image.new('RGBA', (cols * cw + 60, 5 * chh + 60), (0, 0, 0, 0))
    base = np.asarray(tx.paper(im.width, im.height, '#F1EADB', seed=9), np.uint8)
    im = Image.fromarray(np.dstack([base, np.full(base.shape[:2], 255, np.uint8)]))
    d = ImageDraw.Draw(im); f = font('grotesk', 44)
    for i in range(30):
        r, c = divmod(i, cols); x, y = 30 + c * cw, 30 + r * chh
        d.rectangle([x, y, x + cw, y + chh], outline=(90, 84, 74, 255), width=2)
        d.text((x + 10, y + 6), str(i + 1), font=f, fill=(30, 28, 26, 255))
        if i < n_crossed:
            rs = np.random.default_rng(seed + i); j = lambda: rs.uniform(-6, 6)
            d.line([(x + 18 + j(), y + 18 + j()), (x + cw - 18 + j(), y + chh - 14 + j())], fill=(200, 40, 30, 255), width=8)
            d.line([(x + cw - 18 + j(), y + 18 + j()), (x + 18 + j(), y + chh - 14 + j())], fill=(200, 40, 30, 255), width=8)
    return paper_cutout(im, border=10, seed=seed + 50)


CAL = [calendar(n, seed=11) for n in range(31)]
SHEETS = dict(grid=np.asarray(tx.grid_paper(W, H, '#D6D1C4', '#9A958B', seed=2), np.float32),
              terra=np.asarray(tx.paper(W, H, '#B9583A', seed=3), np.float32),
              mustard=np.asarray(tx.ruled_paper(W, H, '#E3B85A', '#A8662A', seed=4), np.float32),
              sky=np.asarray(tx.sky(W, H, '#5E9BD6', '#E6EEF4', seed=5), np.float32),
              black=np.asarray(tx.paper(W, H, '#151515', seed=6, amount=1.6), np.float32),
              red=np.asarray(tx.gradient(W, H, '#C23A26', '#6E1A12', radial=True), np.float32) * tx.paper_grain(W, H, 7, 0.8)[..., None])
FIN = AnalogFinish(W, H, grain=7.5, vhs=0.45, vignette=0.34, soft=0.55)
POP = Win98Popup('ADA.exe', 'Replace your toothbrush every 3-4 months.', w=700, press_t=None, cps=34, scale=1.3)
ICONS = [icon(k, 150, '#F4EFE4', c) for k, c in (('heart', '#D63A3A'), ('comment', '#2A6FDB'), ('share', '#2A9D8F'), ('bookmark', '#E0A21A'))]

# ---------------------------------------------------------------- timeline: (start, name)
t_swap = w('par', scene=1) - 0.12
t_cal = w('har') - 0.1
SHOTS = [(0.0, 'lie'), (S[1][0], 'fine'), (t_swap, 'worn'), (S[2][0], 'ada'), (t_cal, 'days'), (S[3][0], 'frayed'), (S[4][0], 'end')]
POP_T0, POP_OK = S[2][1] + 0.05, t_cal - 0.3

K = dict(
    lie=Kinetic('YOUR\nTOOTHBRUSH', 'drop', max_w=840, t0=w('aapka') - 0.1, size=150, sizes=[150, 200], face='condensed', extrude=12, color=CREAM, extrude_color='#7A7366', stagger=0.42),
    lying=Kinetic('IS LYING', 'zoom-down', max_w=840, t0=w('jhooth') - 0.12, size=190, color=RUST, extrude=14, extrude_color='#5E1F12'),
    fine=Kinetic('LOOKS\nFINE?', 'blur-in', max_w=840, t0=w('dikhne') - 0.05, size=190, sizes=[150, 210], color=CREAM, extrude=12, extrude_color='#6B2D1C', stagger=0.55),
    worn=Kinetic('WORN', 'mask-up', max_w=840, t0=w('ghisa') - 0.1, size=300, unit='letter', color=INK, extrude=16, extrude_color='#8A5A1F', face='condensed', stagger=0.06),
    months=Kinetic('3-4\nMONTHS', 'drop', max_w=840, t0=w('teen') - 0.1, size=170, sizes=[230, 150], color=CREAM, extrude=12, extrude_color='#555048', stagger=0.5),
    frayed=Kinetic('FRAYED?', 'slide-mask', max_w=840, t0=w('bristles') - 0.05, size=140, color=CREAM, extrude=12, extrude_color='#4A120B', unit='letter', stagger=0.04),
    change=Kinetic('CHANGE IT', 'drop', max_w=840, t0=w('toh') - 0.1, size=150, color=INK, extrude=10, extrude_color='#7A2A1A', stagger=0.22),
    sooner=Kinetic('SOONER.', 'zoom-down', max_w=840, t0=w('pehle') - 0.12, size=180, color=CREAM, extrude=16, extrude_color='#4A120B'),
)


def shot_at(t):
    cur = SHOTS[0]
    for s in SHOTS:
        if t >= s[0]: cur = s
    return cur


def prev_shot(name):
    i = [s[1] for s in SHOTS].index(name); return SHOTS[max(0, i - 1)]


def scribble_circle(fr, cx, cy, rx, ry, u, color=(200, 40, 30), width=9, seed=0):
    """red marker circle drawn on (u 0..1), slightly overshooting its start like a hand-drawn loop"""
    if u <= 0: return
    rs = np.random.default_rng(seed); n = int(80 * u) + 2
    a0 = -2.2; pts = []
    for i in range(n):
        a = a0 + (2 * math.pi * 1.12) * i / 80; wob = 1 + 0.05 * math.sin(i * 0.37 + seed)
        pts.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a)))
    cv2.polylines(fr, [np.array(pts, np.int32)], False, color, width, cv2.LINE_AA)


def draw_shot(name, t, t0, t1):
    tl = t - t0
    if name == 'lie':
        fr = SHEETS['grid'].copy()
        u = clamp((t - 0.05) / 0.3); feed = -60 * t                      # polygraph strip slaps in, then feeds left
        put(fr, POLY, 560 + feed, 430 - (1 - back(u, 1.4)) * 700, rot=-5, shadow=(12, 16, 14, 0.4), mblur=(0, 40 * (1 - u)) if u < 1 else None)
        scribble_circle(fr, int(600 + feed), 420, 170, 120, clamp((t - w('jhooth') + 0.05) / 0.35), seed=2)
        K['lie'].draw(fr, t, 540, 960)
        K['lying'].draw(fr, t, 540, 1250)
        ub = clamp((t - 0.55) / 0.4); shake = 4 * math.sin(t * 60) * math.exp(-(t - w('jhooth')) * 5) if t > w('jhooth') else 0
        put(fr, BRUSH_NEW, 620 + (1 - back(ub, 1.3)) * 900, 1560, rot=-14 + shake, shadow=(14, 18, 16, 0.4))
        return breathe(fr, tl, t1 - t0, zoom=0.05)
    if name == 'fine':
        fr = SHEETS['terra'].copy()
        K['fine'].draw(fr, t, 540, 620)
        ub = clamp((tl - 0.1) / 0.45); bob = 6 * math.sin(tl * 3)
        put(fr, BRUSH_NEW, 540, 1250 - (1 - back(ub, 1.6)) * 1300 + bob, rot=-8 + 2 * math.sin(tl * 2.2), shadow=(14, 20, 18, 0.45))
        # sparkle stickers (it LOOKS clean): little paper stars that pop on "theek"
        for i, (x, y) in enumerate(((300, 1080), (790, 1150), (700, 1380))):
            s = back(clamp((t - w('theek', scene=1) - i * 0.1) / 0.3), 2.0)
            if s > 0.05: put(fr, icon('heart' if i == 1 else 'eye', 110, '#F4EFE4', '#C8452B'), x, y, scale=s, rot=(i - 1) * 12, shadow=(6, 8, 6, 0.3))
        return breathe(fr, tl, t1 - t0, zoom=0.045, rot=0.6)
    if name == 'worn':
        fr = SHEETS['mustard'].copy()
        K['worn'].draw(fr, t, 540, 560)
        jit = 3 * math.sin(tl * 37) * math.exp(-tl * 4)
        put(fr, BRUSH_OLD, 540 + jit, 1060, rot=-8, shadow=(14, 20, 18, 0.45))
        lb = label_bar('A worn brush cleans worse', t - w('saaf') + 0.6, size=46, bar=INK, ink=CREAM, cps=22)
        put(fr, lb, 540, 1440, rot=-2)
        return breathe(fr, tl, t1 - t0, zoom=0.05, drift=(0.0, -0.01))
    if name == 'ada':
        fr = SHEETS['sky'].copy()
        pt = t - POP_T0
        if pt >= 0:
            POP.press_t = POP_OK - POP_T0
            sc = Win98Popup.pop_scale(pt) * (1 + 0.06 * ease(clamp(pt / 1.6)))       # camera creeps in on the dialog
            put(fr, POP.at(pt), 540, 960, scale=sc, shadow=(14, 18, 10, 0.5))
        lb = label_bar('ADA says', t - w('kehta') + 0.2, size=70, bar=RUST, ink=CREAM)
        put(fr, lb, 400, 520, rot=-3)
        return breathe(fr, tl, t1 - t0, zoom=0.04)
    if name == 'days':
        fr = SHEETS['black'].copy()
        days = int(clamp((t - t_cal) / (w('mahine') + 0.4 - t_cal)) * 120)
        put(fr, CAL[min(30, days * 30 // 120)], 540, 560, rot=4, scale=0.95, shadow=(12, 16, 14, 0.6))
        val = f'{days:3d}'
        put(fr, counter_box(val, 'DAYS', 190, on='#FF4436'), 540, 1020, rot=-2)
        K['months'].draw(fr, t, 540, 1400)
        ub = clamp((t - w('naya') + 0.05) / 0.3)
        if ub > 0: put(fr, BRUSH_NEW, 560 + (1 - back(ub, 1.5)) * -1200, 1770, rot=5, shadow=(14, 18, 14, 0.5), scale=0.72)   # clear of MONTHS
        return breathe(fr, tl, t1 - t0, zoom=0.05)
    if name == 'frayed':
        fr = SHEETS['red'].copy()
        um = clamp((t - w('phail') + 0.2) / 0.5)
        if um > 0: put(fr, MIRROR, 800, 760 - 30 * um, rot=8 + 2 * math.sin(tl * 1.4), opacity=um, shadow=(12, 16, 14, 0.5), scale=0.66)
        K['frayed'].draw(fr, t, 540, 300)
        ub = clamp((tl - 0.3) / 0.35)
        put(fr, BRUSH_OLD_BIG, 470, 1060, scale=0.85 * (2.2 - 1.2 * back(ub, 1.3)) if ub < 1 else 0.85, rot=-18 + 3 * math.sin(tl * 2),
            shadow=(16, 22, 20, 0.5), opacity=clamp(ub * 3), blur=6 * (1 - ub))
        K['change'].draw(fr, t, 540, 1420)
        K['sooner'].draw(fr, t, 540, 1630)
        return breathe(fr, tl, t1 - t0, zoom=0.06, rot=-0.8)
    if name == 'end':
        fr = SHEETS['grid'].copy()
        put(fr, MIRROR, 540, 840, rot=-4 + 1.5 * math.sin(tl * 1.2), shadow=(14, 20, 16, 0.45), scale=1.05)
        put(fr, label_bar('Dr. Swapnil Agrawal', tl - 0.25, size=66, bar=INK, ink=CREAM, upper=False), 540, 1420, rot=-2)
        for i, ic in enumerate(ICONS):
            s = back(clamp((tl - 0.5 - i * 0.12) / 0.3), 2.0); a = i * math.pi / 2 + tl * 0.8
            if s > 0.05: put(fr, ic, 540 + 380 * math.cos(a), 840 + 470 * math.sin(a), scale=s * 0.8, rot=12 * math.sin(tl * 2 + i), shadow=(6, 8, 6, 0.3))
        return breathe(fr, tl, t1 - t0, zoom=0.04)
    raise KeyError(name)


def draw(t):
    t0, name = shot_at(t)
    nxt = [s[0] for s in SHOTS if s[0] > t0]; t1 = nxt[0] if nxt else P.dur
    mode = stutter(t, t0) if t0 > 0 else 'B'
    if mode == 'flash':
        fr = np.full((H, W, 3), 238.0, np.float32)
    elif mode == 'A':
        p0, pn = prev_shot(name); fr = draw_shot(pn, t, p0, t0)
    else:
        fr = draw_shot(name, t, t0, t1)
    return FIN(fr, t)


def cues():
    P.events = []
    for t0, name in SHOTS[1:]: P.sfx(t0, 'shutter', -30); P.sfx(t0 + 0.02, 'whoosh', -31)
    P.sfx(0.08, 'slap', -27); P.sfx(w('jhooth') - 0.05, 'scratch', -28); P.sfx(w('jhooth') - 0.12, 'whoosh', -28)
    P.sfx(0.6, 'whoosh', -31)
    for kk in ('lie', 'fine', 'months', 'change'):
        for i in range(K[kk].n): P.sfx(K[kk].t0 + i * K[kk].stagger + 0.25, 'slap', -32)
    P.sfx(S[1][0] + 0.45, 'slap', -27); P.sfx(w('theek', scene=1), 'pop', -31)
    for i in range(4): P.sfx(K['worn'].t0 + i * 0.06 + 0.2, 'click', -33)
    for i in range(0, 25, 2): P.sfx(w('saaf') - 0.4 + i / 22, 'key', -35)
    P.sfx(POP_T0, 'ding', -29)
    for i in range(0, 41, 3): P.sfx(POP_T0 + 0.15 + i / 26, 'key', -36)
    P.sfx(POP_OK, 'click', -27)
    for i in range(12): P.sfx(t_cal + i * (w('mahine') + 0.4 - t_cal) / 12, 'tick', -33)
    P.sfx(w('naya') - 0.05, 'whoosh', -29)
    P.sfx(S[3][0] + 0.3, 'whoosh', -28); P.sfx(S[3][0] + 0.62, 'slap', -26)
    for i in range(7): P.sfx(K['frayed'].t0 + i * 0.04 + 0.2, 'click', -34)
    P.sfx(w('pehle') - 0.12, 'whoosh', -28); P.sfx(w('pehle') + 0.2, 'slap', -26)
    for i in range(0, 19, 2): P.sfx(S[4][0] + 0.25 + 0.2 + i / 20, 'key', -35)
    for i in range(4): P.sfx(S[4][0] + 0.5 + i * 0.12, 'pop', -32)
    return P.events


if __name__ == '__main__':
    a = args()
    if a.still:
        for s in a.still.split(','):
            Image.fromarray(draw(float(s))).save(os.path.join(HERE, f'still_{float(s):05.2f}.png')); print('still', s)
    elif a.chunk: print(P.render(draw, chunk=a.chunk))
    elif a.concat: P.concat(a.concat); print('video_only.mp4')
    elif a.audio: cues(); P.save_events(); print(P.audio(mood='lofi', music_lufs=-29))
    if a.mux: print(P.mux(a.mux))
