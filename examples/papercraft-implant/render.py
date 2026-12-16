"""Paper-craft demo: a dental implant, told in layered paper (9:16, Hinglish VO, ~20 s). docs/PAPERCRAFT.md.

    python3 examples/papercraft-implant/render.py --still 1.0,4.6,7.6,10.5,15.4,18.6
    python3 examples/papercraft-implant/render.py --chunk 0/2  (and 1/2), then --concat 2, then --audio --mux Implant_paper.mp4

Story: a paper hand plucks a tooth out of a paper smile, the camera pushes through the gap into a jaw cross-section that
pops up layer by layer; the hand screws in the implant, sun and moon pass while new bone closes around it, then the
hand fits the abutment and presses the crown on. Stop motion on twos (12 drawings/s) with per-piece jitter.
Facts (checked): EFP "Dental implants explained" (titanium or zirconia screw in the jaw, 2-6 months of healing while
bone fuses to it = osseointegration, then abutment + crown); Johns Hopkins Medicine "Dental Implants" (titanium post,
two to six months). Credit: Dr. Swapnil Agrawal.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from acting import MotionLog
from comp import put, load_rgba, to_pil
from handrig import HandRig, HandTrack, verbs
from motion import back, clamp, ease, ease_out
from papercraft import (PaperStage, StopMo, paperify, paper_shape, popup, fold_down, push_through, wavy_strip_mask,
                        rounded_mask, ellipse_mask, star_mask, porous_mask)
from reel import Project, args
import textures as tx

A = lambda n: load_rgba(os.path.join(HERE, 'assets', n))
P = Project(HERE)
W, H, FPS = P.W, P.H, P.fps
S = [P.scene(i) for i in range(5)]
w = P.word
SM = StopMo(fps=12, amp=1.4, rot=0.35, flicker=0.02)
k = verbs.k

# ---------------------------------------------------------------- paper pieces
SMILE = Image.open(os.path.join(HERE, 'assets', 'smile.jpg')).convert('RGB')
sc = max(W / SMILE.width, H / SMILE.height)
SMILE = SMILE.resize((round(SMILE.width * sc), round(SMILE.height * sc)), Image.LANCZOS)
SMILE_A = np.asarray(SMILE, np.float32)[(SMILE.height - H) // 2:(SMILE.height - H) // 2 + H, (SMILE.width - W) // 2:(SMILE.width - W) // 2 + W]
GAP = (342 * sc - (SMILE.width - W) / 2, 655 * sc - (SMILE.height - H) / 2)        # missing tooth in the smile


def incisor_mask(w_, h_):
    im = Image.new('L', (w_ * 3, h_ * 3), 0); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, h_ * 3 * 0.42, w_ * 3, h_ * 3], radius=int(w_ * 0.9), fill=255)        # crown (bottom)
    d.polygon([(w_ * 0.45, h_ * 1.4), (w_ * 2.55, h_ * 1.4), (w_ * 1.9, 0), (w_ * 1.1, 0)], fill=255)  # root (up)
    return im.resize((w_, h_), Image.LANCZOS)


LOOSE = paper_shape(incisor_mask(118, 250), '#F7F4EE', thickness=3, seed=5)
BONE_BACK = paper_shape(rounded_mask(1120, 640, 0.04), '#B8925E', seed=1, thickness=0, bevel=0.4)
socket = np.zeros((640, 1120), np.float32)
cv2.rectangle(socket, (1120 // 2 - 92, 0), (1120 // 2 + 92, 330), 1.0, -1)
cv2.circle(socket, (1120 // 2, 330), 92, 1.0, -1)
socket = cv2.GaussianBlur(socket, (0, 0), 1.2)
BONE = paper_shape(rounded_mask(1120, 640, 0.04), '#E2C595', seed=2, holes=socket, thickness=5)
PORES = paper_shape(porous_mask(1120, 640, density=0.0016, rmin=6, rmax=15, seed=4), '#C9A673', seed=6, thickness=0, bevel=0.6)
CORTEX = paper_shape(wavy_strip_mask(1120, 70, amp=10, waves=2.0, seed=8), '#F1DEB8', seed=9, thickness=3)
GUM = paper_shape(wavy_strip_mask(1120, 250, amp=34, waves=2.0, seed=2, notch=(560, 230, 120)), '#E98A93', seed=10, thickness=5)
TOOTH = paperify(A('tooth.png'), grain=0.6, thickness=4, seed=12, saturate=0.25, tint=(246, 240, 228, 0.25))
TOOTH_R = ImageOps.mirror(TOOTH)
IMPLANT = paperify(A('implant.png'), grain=0.5, thickness=3, seed=13)
CROWN = paperify(A('crown.png'), grain=0.6, thickness=4, seed=14, saturate=0.3, tint=(246, 240, 228, 0.3))
abut = Image.new('L', (330, 330), 0); ImageDraw.Draw(abut).polygon([(60, 330), (270, 330), (225, 30), (105, 30)], fill=255)
ABUT = paper_shape(abut.resize((150, 150), Image.LANCZOS), '#A9B3BC', seed=15, thickness=3)
SUN = paper_shape(ellipse_mask(230, 230), '#F2C14E', seed=16, thickness=4)
MOON = paper_shape(ellipse_mask(200, 200), '#EDE8D8', seed=17, thickness=4, holes=None)
mo = np.asarray(ellipse_mask(200, 200), np.float32) / 255; cut = np.zeros_like(mo); cv2.circle(cut, (140, 80), 88, 1, -1)
MOON = paper_shape((mo * (1 - cut) * 255).astype(np.uint8), '#EDE8D8', seed=17, thickness=4)
STAR = paper_shape(star_mask(110), '#F2C14E', seed=18, thickness=3)
BITS = [paper_shape(ellipse_mask(int(26 + 10 * (i % 3)), int(30 + 12 * (i % 2))), '#E6CB9A', seed=30 + i, thickness=2, bevel=0.5) for i in range(30)]
F_TAG = ImageFont.truetype(os.path.join(ROOT, 'fonts', 'fredoka.ttf'), 46)


def tag(text, sub=None, color='#F3E9D8', ink='#1F3A44'):
    f2 = ImageFont.truetype(os.path.join(ROOT, 'fonts', 'quicksand.ttf'), 34)
    tw = max(F_TAG.getlength(text), f2.getlength(sub) if sub else 0) + 70; th = 92 + (44 if sub else 0)
    m = Image.new('L', (int(tw), th), 0); d = ImageDraw.Draw(m); d.rounded_rectangle([0, 0, tw - 1, th - 1], radius=24, fill=255)
    d.ellipse([22, th / 2 - 9, 40, th / 2 + 9], fill=0)                      # punched string hole
    pc = paper_shape(m, color, seed=40, thickness=3)
    d2 = ImageDraw.Draw(pc); off = (pc.width - tw) / 2
    d2.text((off + 56, off + 18), text, font=F_TAG, fill=tx.rgb(ink))
    if sub: d2.text((off + 56, off + 72), sub, font=f2, fill=tx.rgb(ink))
    return pc


TAGS = dict(implant=tag('IMPLANT', 'usually titanium'), months=tag('2-6 MONTHS', 'bone fuses to it'), abut=tag('ABUTMENT'), crown=tag('CROWN'),
            credit=tag('Dr. Swapnil Agrawal'))
BG_DAY = np.asarray(tx.paper(W, H, '#24505C', seed=21), np.float32) * tx.vignette_mask(W, H, 0.25)
BG_NIGHT = np.asarray(tx.paper(W, H, '#15283A', seed=22), np.float32) * tx.vignette_mask(W, H, 0.3)
stage = PaperStage(W, H, backdrop=Image.fromarray(BG_DAY.astype(np.uint8)), stopmo=SM, shadow_px=11, shadow_blur=5, shadow_op=0.45)

# ---------------------------------------------------------------- hand
R = HandRig({'open': A('hand_open.png'), 'pinch': A('hand_pinch.png'), 'press': A('hand_press.png')}, edge='right',
            grip={'open': (40, 150), 'pinch': (55, 335), 'press': (32, 398)}, scale=0.62)
CX = 540                                                    # implant site (stage x)
BONE_Y, GUM_Y = 1420, 1130
IMP_END = (CX, 1300)                                        # implant seated: top at the bone crest
t_pluck = w('daant') - 0.05
t_imp = w('implant')
t_press = w('jawbone') - 0.2
t_ab, t_cr = w('abutment') - 0.25, w('crown') - 0.1
hand_keys = (
    # scene 0: reach in, pinch the loose tooth, pull it down and away
    verbs.enter('open', (1500, GAP[1] + 300), (GAP[0] + 40, GAP[1] + 70), 0.15, 0.45, rot=(8, 0)) +
    [k(t_pluck - 0.05, 'open', GAP[0] + 12, GAP[1] + 64), k(t_pluck + 0.12, 'pinch', GAP[0], GAP[1] + 60, 0, 'out'),
     k(t_pluck + 0.35, 'pinch', GAP[0] + 4, GAP[1] + 40, -3, 'out'),                      # wiggle it loose (anticipation)
     k(t_pluck + 0.55, 'pinch', GAP[0] - 4, GAP[1] + 70, 3, 'ease'),
     k(t_pluck + 1.05, 'pinch', 1500, GAP[1] + 600, 12, 'in', -80)] +
    # scene 1: bring the implant in, lower it into the socket, let go, come back and press it home
    [k(t_imp - 0.1, 'pinch', 1500, 700, 10), k(t_imp + 0.55, 'pinch', CX + 6, 860, 0, 'back', 80),
     k(t_imp + 0.85, 'pinch', CX, 950, 0, 'ease'), k(t_imp + 1.0, 'press', CX, 960, 0, 'ease'), k(t_imp + 1.6, 'press', CX, 1080, 0, 'ease'),
     k(t_imp + 1.85, 'open', CX + 30, 1050, 4, 'out'), k(t_imp + 2.4, 'open', 1500, 900, 8, 'in', 60),
     k(t_press - 0.5, 'open', 1500, 800, 8), k(t_press - 0.1, 'open', CX + 60, 1020, 0, 'out', 40),
     k(t_press + 0.05, 'press', CX + 6, 1040, 0, 'ease'), k(t_press + 0.35, 'press', CX, 1110, 0, 'in'),
     k(t_press + 0.6, 'press', CX, 1095, 0, 'out'), k(t_press + 0.85, 'press', CX, 1120, 0, 'in'),
     k(t_press + 1.1, 'open', CX + 40, 1060, 3, 'out'), k(t_press + 1.5, 'open', 1500, 950, 8, 'in')] +
    # scene 3: abutment, then the crown, pressed on
    [k(t_ab - 0.6, 'pinch', 1500, 760, 10), k(t_ab, 'pinch', CX, 960, 0, 'back', 70), k(t_ab + 0.3, 'pinch', CX, 1040, 0, 'ease'),
     k(t_ab + 0.5, 'open', CX + 30, 1010, 4, 'out'), k(t_ab + 0.85, 'open', 1500, 900, 8, 'in')] +
    [k(t_cr - 0.25, 'pinch', 1500, 640, 10), k(t_cr + 0.35, 'pinch', CX, 860, 0, 'back', 70), k(t_cr + 0.6, 'pinch', CX, 905, 0, 'ease'),
     k(t_cr + 0.75, 'press', CX + 8, 840, 0, 'out'), k(t_cr + 0.95, 'press', CX, 880, 0, 'in'), k(t_cr + 1.2, 'press', CX, 866, 0, 'out'),
     k(t_cr + 1.45, 'open', CX + 40, 820, 3, 'out'), k(t_cr + 1.85, 'open', 1500, 700, 8, 'in')])
HAND = HandTrack(R, hand_keys, who='paper_hand')
HAND_ON = [(0.15, t_pluck + 1.1), (t_imp - 0.1, t_imp + 2.45), (t_press - 0.5, t_press + 1.55), (t_ab - 0.6, t_ab + 0.9), (t_cr - 0.25, t_cr + 1.9)]
t_cut = S[1][0]                                            # hard cut from the push-through into the jaw
JAW_CAM = dict(cx=540, cy=1100, zoom=1.16, par=0.0, oy=-150)


def hand_on(t): return any(a <= t <= b for a, b in HAND_ON)


def hand_layer(t, z=6.0):
    d, x, y, r, _ = HAND.state(t)
    return dict(id='hand', im=R.im[d], pivot=R.grip[d], x=x, y=y, rot=r, scale=R.scale, z=z, gap=2.2), (d, x, y, r)


def implant_pos(t):
    """where the implant is: in the hand, sinking in two pushes, seated"""
    if t < t_imp + 1.6:
        _, x, y, r, _ = HAND.state(t); return x, y + 150, r
    if t < t_press + 0.35: return CX, 1230 + 40 * clamp((t - t_imp - 1.6) / 0.3), 0
    if t < t_press + 0.9: return CX, 1270 + 18 * clamp((t - t_press - 0.35) / 0.25), 0
    return IMP_END[0], IMP_END[1], 0


def jaw_layers(t, tb):
    """the cross-section, popping up back to front from tb (scene 1 start)"""
    L = []
    up = lambda i, h_: popup(t, tb + 0.12 * i, 0.42, h=h_, rise=60)
    fd = lambda h_: {}
    L.append(dict(id='bone_back', im=BONE_BACK, x=CX, y=BONE_Y + 40, z=0.4, **{**up(0, 640), **fd(640)}))
    if t > tb + 0.3:
        x, y, r = implant_pos(t)
        if t > t_imp - 0.1: L.append(dict(id='implant', im=IMPLANT, x=x, y=y, rot=r, scale=0.6, z=1.0 if t > t_imp + 0.85 else 5.8, gap=0.6))
    L.append(dict(id='tooth_l', im=TOOTH, x=CX - 300, y=1040, scale=0.78, z=0.9, **{**up(1, 500), **fd(500)}))
    L.append(dict(id='tooth_r', im=TOOTH_R, x=CX + 300, y=1040, scale=0.78, z=0.9, **{**up(1.5, 500), **fd(500)}))
    L.append(dict(id='bone', im=BONE, x=CX, y=BONE_Y, z=1.6, **{**up(2, 640), **fd(640)}))
    L.append(dict(id='pores', im=PORES, x=CX, y=BONE_Y, z=1.65, shadow=False, **{**up(2, 640), **fd(640)}))
    # new bone closes in around the implant (osseointegration), one piece per drawing
    t0b, t1b = S[2][1] + 0.6, w('jud') + 0.3
    if t > t0b:
        n = int(clamp((t - t0b) / (t1b - t0b)) * len(BITS))
        rs = np.random.default_rng(3)
        for i in range(len(BITS)):
            bx = CX + (1 if i % 2 else -1) * rs.uniform(78, 96); by = 1160 + (i // 2) / 15 * 300 + rs.uniform(-8, 8)
            if i < n: L.append(dict(id=f'bit{i}', im=BITS[i], x=bx, y=by, rot=rs.uniform(-30, 30), z=1.62, gap=0.3, **fd(40)))
    L.append(dict(id='cortex', im=CORTEX, x=CX, y=BONE_Y - 300, z=1.7, **{**up(2.5, 70), **fd(70)}))
    L.append(dict(id='gum', im=GUM, x=CX, y=GUM_Y, z=2.2, **{**up(3, 250), **fd(250)}))
    if t > t_ab - 0.6:
        if t < t_ab + 0.5: _, x, y, r, _ = HAND.state(t); ab = (x, y + 70, r)
        else: ab = (CX, 1052 + 8 * clamp((t - t_ab - 0.5) / 0.15), 0)
        L.append(dict(id='abut', im=ABUT, x=ab[0], y=ab[1], rot=ab[2], z=2.3 if t > t_ab + 0.5 else 5.8, gap=0.6, **fd(110)))
    if t > t_cr - 0.25:
        if t < t_cr + 0.6: _, x, y, r, _ = HAND.state(t); cr = (x, y + 92, r)
        elif t < t_cr + 1.2: cr = (CX, 997 + 16 * clamp((t - t_cr - 0.75) / 0.2), 0)
        else: cr = (CX, 1013, 0)
        L.append(dict(id='crown', im=CROWN, x=cr[0], y=cr[1], rot=cr[2], scale=0.5, z=2.4 if t > t_cr + 0.6 else 5.8, gap=0.8, **fd(250)))
    return L


def sky_layers(t):
    """scene 2: sun and moon arc over the jaw, two days... months pass (time-lapse, one position per drawing)"""
    L = []
    t0, t1 = S[2][0] + 0.1, S[3][0] + 0.2
    if t0 < t < t1:
        u = (t - t0) / 1.05; i = int(u); f = u - i
        ang = math.pi * (1 - f); x = CX + 470 * math.cos(ang); y = 760 - 470 * math.sin(ang)
        L.append(dict(id=f'sky{i}', im=SUN if i % 2 == 0 else MOON, x=x, y=y, z=0.2, gap=1.5, rot=f * 40))
    return L


def tags(t):
    L = []
    def hang(key, x, y, t_in, t_out, z=4.0):
        if t_in <= t <= t_out:
            s = t - t_in; rot = 18 * math.exp(-s * 3) * math.cos(s * 9)
            return [dict(id='tag_' + key, im=TAGS[key], x=x, y=y + 60 * (1 - back(clamp(s / 0.35), 1.6)), rot=rot, z=z, gap=1.4,
                         opacity=1.0 if t < t_out - 0.1 else 0.0)]
        return []
    L += hang('implant', 780, 560, w('titanium') - 0.2, S[2][0] + 0.2)
    L += hang('months', 540, 330, w('mahine') - 0.25, S[3][0] + 0.1)
    L += hang('abut', 300, 560, w('abutment'), w('crown') - 0.15)
    L += hang('crown', 780, 560, w('crown') + 0.1, S[4][0] + 0.1)
    if t > S[3][1] + 2.2:                                   # "naya daant taiyaar": paper stars pop round the crown
        for i, (dx, dy) in enumerate(((-200, -170), (210, -120), (-150, 60), (240, 90))):
            s = clamp((t - S[3][1] - 2.2 - i * 0.12) / 0.3)
            if s > 0: L.append(dict(id=f'star{i}', im=STAR, x=CX + dx, y=960 + dy, scale=0.4 + 0.6 * back(s, 2.0), rot=i * 20 + t * 30, z=3.0, gap=1.0))
    if t > S[4][0] + 0.1:
        s = t - S[4][0] - 0.1; rot = 25 * math.exp(-s * 2.2) * math.cos(s * 7)
        L.append(dict(id='credit', im=TAGS['credit'], x=CX, y=480 - 520 * (1 - back(clamp(s / 0.5), 1.4)), rot=rot, z=5.0, gap=2.0,
                      pivot=(TAGS['credit'].width / 2, -60)))
    return L


def draw(t):
    t = SM.q(t)
    if t < t_cut:
        # scene 0: the smile plate (already a layered paper photo), the loose tooth in the gap, the hand, push-through
        cam = push_through(t, w('gap') - 0.1, t_cut - w('gap') + 0.1, GAP[0], GAP[1] - 10, zoom_to=9.0, par=0.0)
        z = cam['zoom']
        M = cv2.getRotationMatrix2D((cam['cx'], cam['cy']), 0, z)
        fr = cv2.warpAffine(SMILE_A, M, (W, H), borderMode=cv2.BORDER_REFLECT)
        jx, jy, jr = SM.jit('smile', t); fr = cv2.warpAffine(fr, np.float32([[1, 0, jx * 0.6], [0, 1, jy * 0.6]]), (W, H), borderMode=cv2.BORDER_REFLECT)
        layers = []
        if t < t_pluck + 0.12:
            tx_, ty_ = GAP[0], GAP[1] - 30
        else:
            _, hx, hy, hr, _ = HAND.state(t); tx_, ty_ = hx, hy - 90
        if t < t_pluck + 1.1:
            layers.append(dict(id='loose', im=LOOSE, x=cam['cx'] + (tx_ - cam['cx']) * z, y=cam['cy'] + (ty_ - cam['cy']) * z, scale=1.18 * z, z=1.0,
                               rot=0 if t < t_pluck + 0.12 else HAND.state(t)[3]))
        if hand_on(t):
            hl, _ = hand_layer(t); hl['x'] = cam['cx'] + (hl['x'] - cam['cx']) * z; hl['y'] = cam['cy'] + (hl['y'] - cam['cy']) * z; hl['scale'] *= z
            layers.append(hl)
        st = PaperStage(W, H, backdrop=None, stopmo=SM, shadow_px=9, vignette=0, grain=0)
        st.bg = fr
        out = st.render(layers[:1], t) if layers and layers[0]['id'] == 'loose' else fr.copy()
        if t < t_pluck + 0.3:                            # root still under the gum: restore the gum over it
            gy = int(cam['cy'] + (GAP[1] - 62 - cam['cy']) * z); x0 = int(cam['cx'] + (GAP[0] - 90 - cam['cx']) * z); x1 = int(cam['cx'] + (GAP[0] + 90 - cam['cx']) * z)
            out[:max(0, gy), max(0, x0):max(0, x1)] = fr[:max(0, gy), max(0, x0):max(0, x1)]
        out = st.render([l for l in layers if l['id'] != 'loose'], t, backdrop=False, base=out)
        if z > 4: out = out * (1 - clamp((z - 4) / 5) * 0.85)               # into the dark of the gap
        return stage.finish(out, t)
    night = False
    if S[2][0] + 0.1 < t < S[3][0] + 0.2: night = int((t - S[2][0] - 0.1) / 1.05) % 2 == 1
    stage.bg = BG_NIGHT if night else BG_DAY
    layers = jaw_layers(t, t_cut)
    if hand_on(t): layers.append(hand_layer(t)[0])
    fr = stage.render(layers, t, cam=JAW_CAM)
    if t > S[4][0] + 0.1:                                   # the credit tag's string
        s_ = t - S[4][0] - 0.1; yb = 480 - 520 * (1 - back(clamp(s_ / 0.5), 1.4))
        cv2.line(fr, (CX, 0), (CX, int(yb) + 62), (225, 214, 190), 3, cv2.LINE_AA)
    fr = stage.render(sky_layers(t) + tags(t), t, cam=None, backdrop=False, base=fr)
    if t < t_cut + 0.25: fr = fr * clamp((t - t_cut) / 0.25 + 0.15)       # out of the dark
    return stage.finish(fr, t)


def cues():
    P.events = []
    P.sfx(0.18, 'whoosh', -30); P.sfx(t_pluck + 0.15, 'click', -28); P.sfx(t_pluck + 0.4, 'rustle', -30); P.sfx(t_pluck + 0.6, 'pop', -27)
    P.sfx(w('gap') - 0.05, 'whoosh', -27)
    for i in range(5): P.sfx(t_cut + 0.12 * i, 'rustle', -31)
    P.sfx(t_imp - 0.4, 'whoosh', -30); P.sfx(t_imp + 1.6, 'squish', -28); P.sfx(t_press + 0.35, 'click', -26); P.sfx(t_press + 0.85, 'click', -26)
    for key, tt in (('titanium', -0.2), ('mahine', -0.25), ('abutment', 0.0), ('crown', 0.1)): P.sfx(w(key) + tt, 'rustle', -32)
    for i in range(4): P.sfx(S[2][0] + 0.1 + i * 1.05, 'tick', -32)
    t0b, t1b = S[2][1] + 0.6, w('jud') + 0.3
    for i in range(len(BITS)): P.sfx(t0b + (t1b - t0b) * i / len(BITS), 'dab', -34)
    P.sfx(t_ab + 0.5, 'click', -27); P.sfx(t_cr + 0.95, 'click', -25); P.sfx(S[3][1] + 2.2, 'ding', -30)
    for i in range(4): P.sfx(S[3][1] + 2.2 + i * 0.12, 'pop', -31)
    P.sfx(S[4][0] + 0.1, 'whoosh', -30); P.sfx(S[4][0] + 0.9, 'rustle', -30)
    return P.events


def motion_log():
    log = MotionLog(FPS)
    for f in range(P.frames):
        t = SM.q(f / FPS)
        if hand_on(t): HAND.log(log, f, t, shoulder=(1500.0, 900.0))
    log.save(os.path.join(HERE, 'motion.json'))


if __name__ == '__main__':
    a = args()
    if a.still:
        for s in a.still.split(','):
            Image.fromarray(draw(float(s))).save(os.path.join(HERE, f'still_{float(s):05.2f}.png')); print('still', s)
    elif a.chunk: print(P.render(draw, chunk=a.chunk, step_fps=12))
    elif a.concat: P.concat(a.concat); motion_log(); print('video_only.mp4 + motion.json')
    elif a.audio: cues(); P.save_events(); print(P.audio(mood='calm', music_lufs=-30))
    if a.mux: print(P.mux(a.mux))
