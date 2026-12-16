"""Flat-hands demo: brushing in 4 steps (9:16, Hinglish VO, ~19 s). docs/FLAT_HANDS.md.

    python3 examples/flathands-brushing/render.py --still 1.2,5.6,10.6,15.7     # storyboard stills
    python3 examples/flathands-brushing/render.py --chunk 0/2 & ... --chunk 1/2; --concat 2
    python3 examples/flathands-brushing/render.py --audio --mux Brushing_4_steps.mp4

Hands are pose packs (image-model drawings, motion2d/handrig.py): right hand open / brush-up / brush 45 a+b / thumbs,
left hand tube hold / squeeze, a pointing hand from the bottom. Every VO line has a hand doing the verb.
Facts (checked): ADA MouthHealthy "Brushing Your Teeth" (45-degree angle to the gums, short gentle strokes, twice a
day), ADA "Toothbrushes" (2 minutes, 2 times a day), NHS "How to keep your teeth clean" (fluoride toothpaste; spit,
don't rinse straight after). Credit: Dr. Swapnil Agrawal.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))

import cv2
import numpy as np
from PIL import Image

from acting import MotionLog
from comp import put, load_rgba, to_pil
from flathand import badge, pastel_bg, ribbon, slide_in, squash_pop, type_label, Scroll
from handrig import HandRig, HandTrack, verbs
from motion import back, clamp, ease, ease_out
from reel import Project, args

A = lambda n: load_rgba(os.path.join(HERE, 'assets', n))
P = Project(HERE)
W, H, FPS = P.W, P.H, P.fps
S = [P.scene(i) for i in range(5)]           # (t0, t_vo, t1) per scene
w = P.word
INK, WHITE, CORAL, MINT, COBALT = '#1D3B36', '#FFFFFF', '#F25C3C', '#CFE9DF', '#2F5BEA'

# ---------------------------------------------------------------- rigs (anchors measured on the asset pixels)
R = HandRig({'open': A('hand_open.png'), 'brush_up': A('hand_brush_up.png'), 'brush_45a': A('hand_brush_45a.png'),
             'brush_45b': A('hand_brush_45b.png'), 'thumbs': A('hand_thumbs.png')}, edge='right',
            grip={'open': (40, 150), 'brush_up': (62, 46), 'brush_45a': (78, 62), 'brush_45b': (66, 92), 'thumbs': (200, 300)},
            scale=0.78)
L = HandRig({'tube_hold': A('tube_hold.png'), 'tube_squeeze': A('tube_squeeze.png')}, edge='left',
            grip={'tube_hold': (1062, 446), 'tube_squeeze': (1078, 488)}, scale=0.80)
B = HandRig({'point': A('hand_point_up.png')}, edge='bottom', grip={'point': (114, 14)}, scale=0.82)
TEETH, GLASS = A('teeth.png'), A('glass.png')
k = verbs.k

# ---------------------------------------------------------------- timeline
t_sq1, t_sq2 = w('fluoride') - 0.12, w('toothpaste') - 0.05
paste_t0, paste_t1 = t_sq1 + 0.12, t_sq2 + 0.55
BR = (470, 1010)                                   # bristles of the brush_up pose (screen)
s1 = S[1][0]
GUM = (300, 868)                                   # upper gumline where the brush head works (screen, after scroll)
t_place = w('masoodon') - 0.05
t_45 = w('paintalis'); t_strokes = w('halke') - 0.1

brush_keys = (
    verbs.enter('brush_up', (1500, 1180), BR, 0.62, 0.4, rot=(8, 0)) +
    [k(t_sq1, 'brush_up', BR[0], BR[1]), k(t_sq1 + 0.2, 'brush_up', BR[0] + 3, BR[1] + 10, 0, 'out'),
     k(t_sq2, 'brush_up', BR[0], BR[1] + 2), k(t_sq2 + 0.2, 'brush_up', BR[0] + 3, BR[1] + 10, 0, 'out'),
     k(t_sq2 + 0.45, 'brush_up', BR[0], BR[1]), k(t_sq2 + 0.62, 'brush_45a', BR[0] + 20, BR[1] - 30, -4, 'back')] +
    # scroll to the teeth: lift, turn the brush to 45 degrees (in-between), land on the gumline
    [k(s1 + 0.15, 'brush_45b', BR[0] + 60, BR[1] - 120, -6, 'out'), k(t_place, 'brush_45a', GUM[0] + 60, GUM[1] - 60, 4, 'ease', 60),
     k(t_place + 0.18, 'brush_45a', GUM[0], GUM[1], 0, 'back')] +
    # "45 degree": tilt a little too steep, back to the angle (shows it is deliberate)
    [k(t_45 - 0.05, 'brush_45b', GUM[0] - 6, GUM[1] - 4, 2, 'ease'), k(t_45 + 0.35, 'brush_45b', GUM[0] - 8, GUM[1] - 6, 3, 'linear'),
     k(t_45 + 0.62, 'brush_45a', GUM[0], GUM[1], 0, 'back')] +
    # short, gentle tooth-wide strokes along the gumline
    verbs.saw(['brush_45a', 'brush_45b'], (GUM[0], GUM[1]), 0, 64, t_45 + 0.9, strokes=3, period=0.42) +
    verbs.saw(['brush_45b', 'brush_45a'], (GUM[0] + 170, GUM[1] - 4), 0, 64, t_strokes, strokes=4, period=0.36) +
    verbs.exit('brush_45a', (GUM[0] + 170, GUM[1] - 4), (1700, 1100), S[2][0] + 0.05, 0.4, arc=-40))
tube_keys = (
    verbs.enter('tube_hold', (-500, 760), (BR[0] - 60, BR[1] - 52), 0.3, 0.5, rot=(-10, 0)) +
    verbs.squeeze('tube_hold', 'tube_squeeze', (BR[0] - 60, BR[1] - 40), t_sq1, n=1, period=0.5) +
    [k(t_sq1 + 0.5, 'tube_hold', BR[0] - 20, BR[1] - 40, 0, 'ease')] +
    verbs.squeeze('tube_hold', 'tube_squeeze', (BR[0] + 30, BR[1] - 40), t_sq2, n=1, period=0.5) +
    [k(t_sq2 + 0.75, 'tube_hold', BR[0] + 70, BR[1] - 80, -4, 'out')] +
    verbs.exit('tube_hold', (BR[0] + 70, BR[1] - 80), (-700, 640), S[0][2] - 0.2, 0.4, rot=-4))
t_pt = S[2][1] - 0.1
point_keys = (verbs.enter('point', (300, 2400), (300, 1150), t_pt, 0.42) + verbs.point('point', (300, 1150), t_pt + 0.45, n=1, period=0.42, amp=22) +
              verbs.exit('point', (300, 1150), (300, 2500), w('do', 1, scene=2) - 0.62, 0.3))
s3 = S[3][0]
GL = (760, 1120)
t_push = w('kulla') - 0.15
open_keys = (verbs.enter('open', (1600, 1250), (840, 1200), t_push - 0.62, 0.4, rot=(10, 2)) +
             [k(t_push, 'open', GL[0] + 150, GL[1] + 20, 0, 'out'), k(t_push + 0.38, 'open', GL[0] - 300, GL[1] + 30, -6, 'in'),
              k(t_push + 0.5, 'open', GL[0] - 330, GL[1] + 30, -8, 'out')] +
             verbs.exit('open', (GL[0] - 330, GL[1] + 30), (1800, 1300), t_push + 0.52, 0.3))
PT2 = (520, 1180)            # pointing at the sink on "aakhir mein, thook do"
point2_keys = (verbs.enter('point', (560, 2500), PT2, s3 + 0.35, 0.4) + verbs.tap('point', PT2, s3 + 0.8, n=2, period=0.3, depth=26) +
               verbs.exit('point', PT2, (560, 2600), s3 + 1.45, 0.3))
thumbs_keys = (verbs.enter('open', (1600, 1300), (700, 1250), S[4][0] + 0.05, 0.4, rot=(12, 0)) +
               [k(S[4][0] + 0.6, 'open', 705, 1255, 3, 'ease'), k(S[4][0] + 0.75, 'thumbs', 690, 1240, 0, 'back')] + verbs.point('thumbs', (690, 1240), S[4][0] + 1.0, n=2, period=0.45, amp=14))

TR = dict(brush=HandTrack(R, brush_keys, tween=False, who='brush_hand'), tube=HandTrack(L, tube_keys, who='tube_hand'),
          point=HandTrack(B, point_keys, who='point_hand'), open=HandTrack(R, open_keys, who='open_hand'),
          thumbs=HandTrack(R, thumbs_keys, tween=False, who='thumbs_hand'), point2=HandTrack(B, point2_keys, who='point_hand_2'))
ON = dict(brush=(0.62, S[2][0] + 0.5), tube=(0.3, S[0][2] + 0.25), point=(t_pt, w('do', 1, scene=2) - 0.25),
          open=(t_push - 0.62, t_push + 0.92), point2=(s3 + 0.35, s3 + 1.83), thumbs=(S[4][0] + 0.05, P.dur + 1))
SCROLL = Scroll([(0, 0), (s1, -1920), (S[2][0], -3840), (s3, -5760), (S[4][0], -7680)], dur=0.6, overshoot=1.15)
LABELS = [('Fluoride toothpaste', 0.15, S[0][2] - 0.45), ('45° · short, gentle strokes', s1 + 0.45, S[1][2] - 0.5),
          ('2 min · 2x a day', S[2][0] + 0.35, S[2][2] - 0.4), ("Spit, don't rinse", s3 + 0.35, S[3][2] - 0.45)]


def cues():
    """SFX hits: one sound per action"""
    P.events = []
    for tr, (a, b) in ((TR['brush'], ON['brush']), (TR['tube'], ON['tube']), (TR['point'], ON['point']), (TR['point2'], ON['point2']), (TR['open'], ON['open'])):
        P.sfx(a + 0.05, 'whoosh', -30)
    P.sfx(t_sq1 + 0.15, 'squish', -26); P.sfx(t_sq2 + 0.15, 'squish', -26)
    P.sfx(t_place + 0.1, 'click', -30); P.sfx(t_45, 'pop', -28)
    for kk in brush_keys:
        if t_45 + 0.9 <= kk['t'] <= S[1][2] - 0.4: P.sfx(kk['t'], 'scrub', -32)
    for i in range(1, 4): P.sfx(SCROLL.stops[i][0], 'slide', -30)
    P.sfx(S[2][1] + 0.1, 'pop', -27); P.sfx(w('do', 1, scene=2), 'pop', -27)
    for i in range(6): P.sfx(S[2][1] + 0.25 + i * 0.22, 'tick', -34)
    for i in range(5): P.sfx(w('thook') - 0.1 + i * 0.11 + 0.42, 'plip', -31)
    P.sfx(t_push + 0.05, 'slide', -27); P.sfx(w('mat') + 0.02, 'pop', -28)
    P.sfx(S[4][0] + 0.75, 'pop', -27)
    for lab, a, b in LABELS + [('Dr. Swapnil Agrawal', S[4][0] + 0.3, None)]:
        for i in range(0, len(lab), 3): P.sfx(a + i / 16.0, 'key', -36)
    return P.events


def paste_path(t):
    """toothpaste ribbon: from the nozzle down onto the bristles, then along them as the tube hand moves right"""
    _, nx, ny, _, _ = TR['tube'].state(min(t, paste_t1))
    base = [(BR[0] - 52 + i * 16, BR[1] - 16 + 4 * math.sin(i * 1.3)) for i in range(8)]
    return base, nx, ny


def draw(t):
    sy = SCROLL.at(t)
    fr = pastel_bg(W, H, '#D3ECE2', '#BCE0D3')
    # soft flat blob that drifts with the page (a little parallax keeps the ground alive)
    for i, (bx, by, br) in enumerate(((860, 560, 240), (180, 1500, 300), (900, 1650, 160))):
        cv2.circle(fr, (int(bx + 40 * math.sin(t * 0.7 + i * 2)), int(by + 50 * math.cos(t * 0.55 + i) + sy * 0.06)), br, (196, 228, 216), -1, cv2.LINE_AA)
    # ---- step 1 page: teeth (slides up with the scroll)
    ty = 1000 + 1920 + sy
    if -600 < ty < H + 600:
        sx_, sy_ = squash_pop(t, s1 + 0.6, 0.05)
        put(fr, TEETH, 540, ty, scale=1.0, sx=sx_, sy=sy_, shadow=(0, 18, 18, 0.12))
        # foam: little flat bubbles where the brush has scrubbed
        if t > t_45 + 0.9:
            rs = np.random.default_rng(5)
            for i in range(26):
                bt = t_45 + 0.9 + i * 0.12
                if t < bt: break
                _, bx, by, _, _ = TR['brush'].state(bt)
                age = t - bt; r = int(7 + rs.uniform(0, 9)); r = int(r * min(1, age * 6))
                cx, cy = int(bx - 20 + rs.uniform(-30, 30)), int(by + 15 + rs.uniform(-20, 25) + (sy + 1920))
                if r > 1: cv2.circle(fr, (cx, cy), r, (255, 255, 255), -1, cv2.LINE_AA)
        put(fr, badge('45°', t - t_45 + 0.05, sub='to the gums', size=250, fill=WHITE, ink=COBALT), 540, ty + 470)
    # ---- step 2 page: big timer badge + 2x badge
    by_ = 900 + 3840 + sy
    if -600 < by_ < H + 600:
        ring = clamp((t - S[2][1] - 0.2) / 2.0)
        tick = (t - S[2][1]) * 2; pulse = 1 + 0.045 * math.exp(-(tick % 1) * 6) if t > S[2][1] + 0.35 else 1.0
        put(fr, badge('2', t - S[2][1] + 0.05, sub='MIN', size=400, ink=CORAL, ring=ring, ring_color=COBALT), 620, by_,
            scale=pulse, rot=2.5 * math.sin((t - S[2][1]) * 2.2))
        if t > S[2][1] + 0.3:
            a_ = -math.pi / 2 + 2 * math.pi * ring; c_ = (620, int(by_))
            cv2.line(fr, (int(c_[0] + 255 * math.cos(a_)), int(c_[1] + 255 * math.sin(a_))), (int(c_[0] + 320 * math.cos(a_)), int(c_[1] + 320 * math.sin(a_))), (234, 91, 47), 14, cv2.LINE_AA)
        put(fr, badge('2x', t - w('do', 1, scene=2) + 0.1, sub='a day', size=280, fill=COBALT, ink=WHITE), 640, by_ + 470)
    # ---- step 3 page: a flat sink, foam drops on "thook do", the glass pushed away
    gy = GL[1] + 5760 + sy
    if -600 < gy < H + 600:
        kx, ky = 380, int(gy + 250)
        cv2.ellipse(fr, (kx, ky + 30), (270, 210), 0, 0, 180, (226, 240, 236), -1, cv2.LINE_AA)        # bowl body
        cv2.ellipse(fr, (kx, ky + 30), (270, 210), 0, 20, 160, (205, 226, 220), 18, cv2.LINE_AA)       # flat shade
        cv2.ellipse(fr, (kx, ky), (290, 80), 0, 0, 360, (255, 255, 255), -1, cv2.LINE_AA)              # rim
        cv2.ellipse(fr, (kx, ky + 8), (240, 56), 0, 0, 360, (196, 226, 234), -1, cv2.LINE_AA)          # basin
        cv2.circle(fr, (kx, ky + 22), 14, (140, 172, 182), -1, cv2.LINE_AA)
        cv2.rectangle(fr, (kx - 26, ky - 150), (kx + 26, ky - 90), (176, 196, 204), -1, cv2.LINE_AA)   # tap
        cv2.ellipse(fr, (kx + 60, ky - 150), (90, 26), 0, 0, 360, (176, 196, 204), -1, cv2.LINE_AA)
        td = w('thook') - 0.1
        for i in range(5):
            u = (t - td - i * 0.11) / 0.42
            if 0 < u < 1:
                dx = kx - 60 + i * 30; dy = int(gy - 420 + (ky - 10 - gy + 420) * u * u)
                r = 30 - i * 2.5
                cv2.circle(fr, (int(dx), dy), int(r), (255, 255, 255), -1, cv2.LINE_AA)
                cv2.circle(fr, (int(dx - r * 0.3), int(dy - r * 0.3)), max(2, int(r * 0.35)), (190, 232, 216), -1, cv2.LINE_AA)
            elif u >= 1 and u < 2.2:   # splash ring in the basin
                rr = int(12 + 46 * (u - 1)); cv2.ellipse(fr, (kx - 60 + i * 30, ky + 8), (rr, rr // 3), 0, 0, 360, (255, 255, 255), 3, cv2.LINE_AA)
        gx = GL[0]; rot = 0.0
        if t > t_push:
            _, hx, _, _, _ = TR['open'].state(t)
            gx = min(GL[0], hx - 150); rot = 0
            if t > t_push + 0.38:      # glass keeps sliding off after the shove, tilting
                s_ = t - t_push - 0.38; gx = GL[0] - 450 - 900 * s_ ** 1.4; rot = 25 * min(1, s_ * 3)
        wob = math.sin((t - s3) * 3.1) * 1.5 if t < t_push else 0
        put(fr, GLASS, gx, gy, scale=0.9, rot=rot + wob, shadow=(0, 14, 10, 0.12))
        if t > w('mat') - 0.05:        # flat "no" sign pops over the glass as it leaves
            u = clamp((t - w('mat') + 0.05) / 0.3); s_ = back(u, 2.0)
            if s_ > 0.05:
                c = (int(GL[0] - 40), int(gy - 330))
                cv2.circle(fr, c, int(70 * s_), (60, 92, 242), 14, cv2.LINE_AA)
                d = int(49 * s_); cv2.line(fr, (c[0] - d, c[1] - d), (c[0] + d, c[1] + d), (60, 92, 242), 14, cv2.LINE_AA)
    # ---- step 0: paste ribbon on the brush (drawn before the tube hand so the hand overlaps it)
    if paste_t0 < t < S[0][2] - 0.2:
        base, nx, ny = paste_path(t)
        u = clamp((t - paste_t0) / (paste_t1 - paste_t0))
        ribbon(fr, base, width=32, color=WHITE, grow=u, shade='#9ED9C6')
        if t < paste_t1:   # stream from the nozzle
            ribbon(fr, [(nx, ny), (nx + 4, ny + 30), (BR[0] - 52 + 112 * u, BR[1] - 16)], width=20, color=WHITE, grow=1.0)
    # ---- hands
    for name in ('brush', 'tube', 'point', 'point2', 'open', 'thumbs'):
        a, b = ON[name]
        if a <= t <= b: TR[name].draw(fr, t)
    # ---- angle guide at "45": dashed gum line and an arc from it to the brush, drawn over the hand like a note
    if t_45 - 0.05 < t < t_45 + 1.5:
        u = clamp((t - t_45 + 0.05) / 0.3); _, hx, hy, _, _ = TR['brush'].state(t)
        px, py = int(hx), int(hy + 8)
        for i in range(0, int(190 * u), 26): cv2.line(fr, (px + i, py), (px + i + 14, py), (255, 255, 255), 5, cv2.LINE_AA)
        cv2.ellipse(fr, (px, py), (120, 120), 0, 0, 45 * u, (255, 255, 255), 5, cv2.LINE_AA)
    # ---- labels (type on / delete off)
    for lab, a, b in LABELS:
        if a - 0.01 <= t <= b + 1.2: put(fr, type_label(lab, t - a, t_out=b - a, size=66, color=INK, weight='SemiBold'), 540, 250)
    if t > S[4][0] + 0.2:
        put(fr, type_label('Dr. Swapnil Agrawal', t - S[4][0] - 0.3, size=70, color=WHITE, weight='Bold', box=(INK, 30, 26)), 540, 300)
    return np.clip(fr, 0, 255).astype(np.uint8)


def motion_log():
    log = MotionLog(FPS)
    for f in range(P.frames):
        t = f / FPS
        for name, (a, b) in ON.items():
            if a <= t <= b: TR[name].log(log, f, t, shoulder=(1400.0, 1300.0) if name != 'tube' else (-300.0, 900.0))
    log.save(os.path.join(HERE, 'motion.json'))


if __name__ == '__main__':
    a = args()
    if a.still:
        for s in a.still.split(','):
            to_pil(draw(float(s)).astype(np.float32)).save(os.path.join(HERE, f'still_{float(s):05.2f}.png')); print('still', s)
    elif a.chunk: print(P.render(draw, chunk=a.chunk))
    elif a.concat: P.concat(a.concat); motion_log(); print('video_only.mp4 + motion.json')
    elif a.audio: cues(); P.save_events(); print(P.audio(mood='upbeat', music_lufs=-30))
    if a.mux: print(P.mux(a.mux))
    if not any([a.still, a.chunk, a.concat, a.audio, a.mux]):
        print(P.render(draw)); motion_log(); cues(); P.save_events(); P.audio(mood='upbeat'); print(P.mux('Brushing_4_steps.mp4'))
