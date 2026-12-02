import os as _os
REPO = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '..', '..'))
"""ZMC fractures & management - 9:16 Zack D-style reel (Hinglish, Dr. Swapnil Agrawal).
Built on the video-director acting kit (docs/ANIMATION_BAR.md):
  * host = glossy CGI pose pack; gestures come from the VO words (acting.speech_beats + GESTURE_WORDS, Rigpop Talk),
    each gesture is drawn keys (rest -> mid -> pose) played by acting.Gesture; rests with lip-sync driven by the
    Cartesia PHONEME timestamps (PhonemeFace, a Face subclass), blinks (Face.blinking) and a loudness HeadBob.
  * patient = drawn reaction keys (acting.Gesture for the impact: alarm -> impact -> wince) and word-cued keys after.
  * every character frame is logged with acting.MotionLog; plates get acting.StopMo on twos.
Real references (docs/REFERENCES.md): skull + isolated zygoma (BodyParts3D/Anatomography, CC BY-SA 2.1 JP) turned
into x-ray look from their own pixels; Waters / SMV / coronal CT films via ref_restyle --style film (ref_check passed);
miniplate cut from a real osteosynthesis photo (ref_check passed). Injured side = patient's LEFT everywhere
(image right on frontal faces, frontal skull and radiological-convention films; lateral skull shows the left side)."""
import sys, json, math, os, subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
sys.path.insert(0, REPO + '/motion2d'); sys.path.insert(0, REPO + '/scripts')
from acting import Gesture, Face, HeadBob, MotionLog, StopMo, speech_beats, acting_track, GESTURE_WORDS, on_twos
from textfx import text_fx
from timing import N, durs, LEAD, SD, ST, TOT, WORDS, PHON, wt, talking

os.chdir(os.path.dirname(os.path.abspath(__file__)))
W, H, FPS = 1080, 1920, 24
NAVY = (11, 30, 58); CYAN = (111, 211, 255); IVORY = (244, 235, 221); RED = (255, 59, 59); GOLD = (255, 194, 61); INK = (8, 14, 28)
PAL = ['#0B1E3A', '#6FD3FF', '#F4EBDD', '#FF3B3B', '#FFC23D']
FONT = REPO + '/fonts/baloo2.ttf'; FRED = REPO + '/fonts/fredoka.ttf'
_FC = {}
def F(s, f=FONT):
    if (s, f) not in _FC:
        ft = ImageFont.truetype(f, s)
        try: ft.set_variation_by_axes([700])
        except Exception: pass
        _FC[(s, f)] = ft
    return _FC[(s, f)]
cl = lambda x: 0.0 if x <= 0 else 1.0 if x >= 1 else x
ease = lambda x: (lambda y: y * y * (3 - 2 * y))(cl(x))
eo = lambda x: 1 - (1 - cl(x)) ** 3
def back(x, s=1.8):
    x = cl(x) - 1; return x * x * ((s + 1) * x + s) + 1
lerp = lambda a, b, k: a + (b - a) * k

# ------------------------------------------------------------------ camera: draw a source plate through a zoom
def view(img, cx, cy, z, fill=(0, 0, 0), rot=0.0):
    hw, hh = W / 2 / z, H / 2 / z
    if rot:
        img = img.rotate(rot, resample=Image.BICUBIC, center=(cx, cy), fillcolor=fill)
    return img.transform((W, H), Image.EXTENT, (cx - hw, cy - hh, cx + hw, cy + hh), Image.BILINEAR, fillcolor=fill)
def to_screen(p, cx, cy, z):
    return (W / 2 + (p[0] - cx) * z, H / 2 + (p[1] - cy) * z)

# ------------------------------------------------------------------ x-ray skull from the real BodyParts3D renders
def xray(path):
    g = np.asarray(Image.open(path).convert('L')).astype(np.float32) / 255
    from scipy import ndimage
    m = ndimage.binary_fill_holes(ndimage.binary_closing(g < 0.965, iterations=3)).astype(np.float32)
    g = np.asarray(Image.fromarray((g * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.6))).astype(np.float32) / 255
    m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32) / 255
    gy, gx = np.gradient(np.asarray(Image.fromarray((g * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0))).astype(np.float32) / 255)
    e = np.clip(np.hypot(gx, gy) * 7, 0, 1)
    inten = np.clip((0.22 + 0.62 * g) + 0.55 * e, 0, 1) * m
    yy, xx = np.mgrid[0:g.shape[0], 0:g.shape[1]]; r = np.hypot((xx - g.shape[1] / 2) / g.shape[1], (yy - g.shape[0] / 2) / g.shape[0])
    bg = np.array(NAVY, np.float32)[None, None] * (1.15 - 0.6 * r[..., None])
    col = np.array(CYAN, np.float32) * (1 - inten[..., None] ** 1.5) + np.array(IVORY, np.float32) * inten[..., None] ** 1.5
    out = bg * (1 - inten[..., None]) + col * inten[..., None]
    glow = np.asarray(Image.fromarray((inten * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))).astype(np.float32) / 255
    out = out + glow[..., None] * np.array(CYAN, np.float32) * 0.45 * (1 - m[..., None] * 0.6)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), m

XF, MF = xray('film/skullF.png'); XL, ML = xray('film/skullL.png')
XFA = XF.convert('RGBA')
# isolated real zygoma (Left zygomatic bone close-up anterior) registered onto the skull by edge fit (fitz.py)
_s, _x, _y = [float(v) for v in open('cut/zyg_fit.txt').read().split()]; _x, _y = int(_x), int(_y)
_Z = Image.open('cut/zyg_raw.png'); _Z = _Z.resize((int(_Z.width * _s), int(_Z.height * _s)), Image.LANCZOS)
ZM = Image.new('L', XF.size, 0); ZM.paste(_Z.getchannel('A'), (_x, _y))
ZMn = np.asarray(ZM).astype(np.float32) / 255
ys_, xs_ = np.where(ZMn > 0.5); ZC = (float(xs_.mean()), float(ys_.mean()))
FRAG = XFA.copy(); FRAG.putalpha(ZM)
_bx = (int(xs_.min()) - 60, int(ys_.min()) - 60, int(xs_.max()) + 60, int(ys_.max()) + 60)
FRAGC = FRAG.crop(_bx)
def _hole():
    a = np.asarray(XF).astype(np.float32); mm = ZMn[..., None]
    sock = np.array(NAVY, np.float32) * 0.45
    inner = np.asarray(ZM.filter(ImageFilter.GaussianBlur(10))).astype(np.float32)[..., None] / 255
    a = a * (1 - mm) + (sock * (0.6 + 0.4 * inner)) * mm
    return Image.fromarray(a.astype(np.uint8))
HOLE = _hole()
EDGE = np.asarray(ZM.filter(ImageFilter.MaxFilter(5))).astype(np.float32) / 255 - np.asarray(ZM.filter(ImageFilter.MinFilter(5))).astype(np.float32) / 255
def snap(p):
    ys, xs = np.where(EDGE > 0.5); d = (xs - p[0]) ** 2 + (ys - p[1]) ** 2; k = int(d.argmin()); return (float(xs[k]), float(ys[k]))
JOINTS = {'fz': snap((918, 604)), 'io': snap((842, 782)), 'zmb': snap((884, 898)), 'arch': snap((990, 800))}
JNAME = {'fz': 'FZ suture', 'io': 'Infraorbital rim', 'zmb': 'ZM buttress', 'arch': 'Zygomatic arch'}
_yy, _xx = np.mgrid[0:XF.size[1], 0:XF.size[0]]
CRACK = {k: np.hypot(_xx - p[0], _yy - p[1]).astype(np.float32) for k, p in JOINTS.items()}

SKC = {}
def skull_src(disp=0.0, cracks=None, plates=None, floor=0.0, t=0.0):
    """frontal x-ray skull source image: disp 0..1 = zygoma displaced inward/rotated; cracks {joint: 0..1}."""
    cracks = cracks or {}
    key = (round(disp, 2), tuple(sorted((k, round(v, 2)) for k, v in cracks.items())))
    if plates is None and floor == 0 and key in SKC: return SKC[key]
    if key in SKC: im = SKC[key].copy()
    else:
        if disp <= 0.001: im = XF.copy()
        else:
            im = HOLE.copy()
            fr = FRAGC.rotate(-10 * disp, resample=Image.BICUBIC, center=(ZC[0] - _bx[0], ZC[1] - _bx[1]))
            sc = 1 - 0.05 * disp
            if sc != 1: fr = fr.resize((int(fr.width * sc), int(fr.height * sc)), Image.BILINEAR)
            ox = _bx[0] + (FRAGC.width - fr.width) / 2 - 20 * disp; oy = _bx[1] + (FRAGC.height - fr.height) / 2 + 26 * disp
            im = im.convert('RGBA'); im.alpha_composite(fr, (int(ox), int(oy))); im = im.convert('RGB')
        if cracks:
            m = np.zeros(EDGE.shape, np.float32)
            for k, v in cracks.items():
                if v > 0: m = np.maximum(m, EDGE * (CRACK[k] < 6 + 46 * v))
            if m.max() > 0:
                a = np.asarray(im).astype(np.float32)
                glow = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(7))).astype(np.float32)[..., None] / 255
                a = a + glow * np.array(RED, np.float32) * 1.6
                a = a * (1 - m[..., None]) + m[..., None] * np.array((255, 236, 200), np.float32)
                im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        if len(SKC) > 90: SKC.clear()
        SKC[key] = im
        if plates is None and floor == 0: return im
        im = im.copy()
    if floor > 0: orbital_patch(im, floor, t)
    if plates: draw_plates(im, plates, t)
    return im

# ------------------------------------------------------------------ miniplate (cut from a real osteosynthesis photo)
PLATE = Image.open('cut/plate.png').convert('RGBA')
PL_SITES = {'fz': (JOINTS['fz'], 92), 'io': (JOINTS['io'], 18), 'zmb': (JOINTS['zmb'], 72)}
PLC = {}
def plate_img(ang, L=118):
    k = (round(ang), L)
    if k not in PLC:
        p = PLATE.resize((L, int(PLATE.height * L / PLATE.width)), Image.LANCZOS)
        PLC[k] = p.rotate(ang, resample=Image.BICUBIC, expand=True)
    return PLC[k]
def draw_plates(im, plates, t):
    """plates: {site: (k_fly 0..1, k_screw 0..1)} drawn in skull source coords"""
    im2 = im.convert('RGBA') if im.mode != 'RGBA' else im
    d = ImageDraw.Draw(im2)
    for site, (kf, ks) in plates.items():
        if kf <= 0: continue
        (px, py), ang = PL_SITES[site]
        sx, sy = px + 260 * (1 - eo(kf)), py - 300 * (1 - eo(kf))
        sq = 1 + 0.25 * math.sin(cl((kf - 0.85) / 0.15) * math.pi) if kf > 0.85 else 1
        p = plate_img(ang + 25 * (1 - eo(kf)), int(118 * sq))
        im2.alpha_composite(p, (int(sx - p.width / 2), int(sy - p.height / 2)))
        if ks > 0 and kf >= 1:   # four screws turn in one after another: sparkle per hole
            r = math.radians(ang)
            for j in range(4):
                kj = cl(ks * 4 - j)
                if 0 < kj < 1:
                    off = (-0.39 + 0.26 * j) * 118; hx, hy = px + off * math.cos(r), py - off * math.sin(r)
                    rr = 6 + 10 * kj; d.ellipse([hx - rr, hy - rr, hx + rr, hy + rr], outline=(255, 255, 210, int(255 * (1 - kj))), width=3)
    if im.mode != 'RGBA': im.paste(im2.convert('RGB'))

def orbital_patch(im, k, t):
    L = Image.new('RGBA', im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    x0 = 900 - 160 * eo(k)
    pts = [(x0, 768), (x0 + 60, 778), (x0 + 120, 776), (896, 770), (900, 786), (x0 + 120, 794), (x0, 788)]
    a = int(150 + 50 * math.sin(t * 6))
    d.polygon(pts, fill=(200, 230, 255, a)); d.line(pts + [pts[0]], fill=(255, 255, 255, 230), width=3)
    for j in range(6):
        xx = x0 + 15 + j * 25
        if xx < 892: d.ellipse([xx - 3, 779, xx + 3, 785], fill=(60, 90, 140, 200))
    im.paste(Image.alpha_composite(im.convert('RGBA'), L).convert('RGB'))

# ------------------------------------------------------------------ films (ref_restyle film + ref_check passed)
def load_film(n):
    im = Image.open(f'film/{n}.png').convert('RGBA'); box = json.load(open(f'film/{n}.png.box.json'))['box']; return im, box
FILMS = {n: load_film(n) for n in ('waters', 'sygoma', 'orbfloor')}
RAWSZ = {'sygoma': (797, 589), 'orbfloor': (754, 572), 'waters': (920, 601)}
FC = {}
def film_at(fr, n, c, w, k, tilt=0.0):
    if k <= 0: return None
    im, box = FILMS[n]; s = w / im.width * max(0.05, back(k)); key = (n, int(w * max(0.05, back(k))), round(tilt))
    if key not in FC:
        if len(FC) > 40: FC.clear()
        FC[key] = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS).rotate(tilt, resample=Image.BICUBIC, expand=True)
    j = FC[key]; fr.alpha_composite(j, (int(c[0] - j.width / 2), int(c[1] - j.height / 2)))
    # map raw-image px -> screen (no tilt)
    def m(p):
        rw, rh = RAWSZ[n]; bx0, by0, bx1, by1 = box
        return (c[0] - im.width * s / 2 + (bx0 + p[0] / rw * (bx1 - bx0)) * s, c[1] - im.height * s / 2 + (by0 + p[1] / rh * (by1 - by0)) * s)
    return m

# ------------------------------------------------------------------ graphics helpers
PILLC = {}
def pill(fr, text, xy, k, size=52, fill=(255, 255, 255), fg=INK, outline=INK):
    if k <= 0: return
    key = (text, size, fill, fg)
    if key not in PILLC:
        f = F(size); bb = f.getbbox(text); w, h = bb[2] - bb[0] + 56, int(size * 1.5)
        im = Image.new('RGBA', (w + 16, h + 16), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle([8, 12, w + 8, h + 12], h // 2, fill=(0, 0, 0, 90))
        d.rounded_rectangle([8, 8, w + 8, h + 8], h // 2, fill=fill + (255,), outline=outline, width=5)
        d.text((w / 2 + 8, h / 2 + 8), text, font=F(size), fill=fg, anchor='mm'); PILLC[key] = im
    im = PILLC[key]; s = max(0.05, back(cl(k)))
    if s != 1: im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.BILINEAR)
    fr.alpha_composite(im, (int(xy[0] - im.width / 2), int(xy[1] - im.height / 2)))

def ring(fr, c, r, k, t, col=RED, width=8):
    if k <= 0: return
    L = Image.new('RGBA', fr.size, (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    rr = r * back(k) * (1 + 0.06 * math.sin(t * 8))
    d.ellipse([c[0] - rr, c[1] - rr, c[0] + rr, c[1] + rr], outline=col + (235,), width=width)
    g = L.filter(ImageFilter.GaussianBlur(6)); fr.alpha_composite(g); fr.alpha_composite(L)

def glow_line(fr, pts, k, col, width=8, blur=8):
    if k <= 0 or len(pts) < 2: return
    n = len(pts) - 1; m = k * n; ii = int(m); seg = pts[:ii + 1]
    if ii < n: f = m - ii; seg = seg + [(lerp(pts[ii][0], pts[ii + 1][0], f), lerp(pts[ii][1], pts[ii + 1][1], f))]
    if len(seg) < 2: return
    L = Image.new('RGBA', fr.size, (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    d.line(seg, fill=col + (255,), width=width, joint='curve'); g = L.filter(ImageFilter.GaussianBlur(blur))
    fr.alpha_composite(g); fr.alpha_composite(g); d2 = ImageDraw.Draw(L); d2.line(seg, fill=(255, 255, 240, 255), width=max(2, width // 3))
    fr.alpha_composite(L)

def dashed(d, pts, col, width=6, dash=18):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0); n = max(1, int(L / dash))
        for j in range(0, n, 2):
            a, b = j / n, min(1, (j + 1) / n); d.line([(lerp(x0, x1, a), lerp(y0, y1, a)), (lerp(x0, x1, b), lerp(y0, y1, b))], fill=col, width=width)

def arc_pts(c, r, a0, a1, n=24, sq=1.0):
    return [(c[0] + r * math.cos(math.radians(a)), c[1] + r * sq * math.sin(math.radians(a))) for a in np.linspace(a0, a1, n)]

TXC = {}
def slam(fr, text, tl, c, size=120):
    if tl < 0: return
    tq = min(round(tl * 12) / 12, 1.5); key = (text, tq, size)
    if key not in TXC:
        if len(TXC) > 80: TXC.clear()
        TXC[key] = text_fx('slam-squash', text, tq, size=size, palette=PAL, font_path=FRED)
    im = TXC[key]; fr.alpha_composite(im, (int(c[0] - im.width / 2), int(c[1] - im.height / 2)))

def label(fr, text, xy, k, size=46, col=(255, 255, 255)):
    if k <= 0: return
    pill(fr, text, xy, k, size, fill=col)

# ------------------------------------------------------------------ patient (drawn reaction keys)
PAT = {}
def pat(n):
    if n not in PAT: PAT[n] = Image.open(f'img/zmc_patient_{n}.png').convert('RGB')
    return PAT[n]
PZ = 1080 / 768
IMPACT = Gesture(['alarm', 'impact_L', 'wince'], [1.25, 1.25])   # antic (sees ball) -> impact -> settle (wince)
def pat_view(name, cx, cy, z, rot=0.0):
    return view(pat(name), cx, cy, z, fill=(120, 200, 235), rot=rot).convert('RGBA')

# blinks for the patient's held drawings (an injured, watering eye blinks often)
_rng = np.random.default_rng(5); PBL = []; _t = 0.6
while _t < TOT: PBL.append(_t); _t += _rng.uniform(1.0, 1.35)
def pblink(t): return any(0 <= t - b < 0.125 for b in PBL)

# ------------------------------------------------------------------ host (acting kit)
REG = json.load(open('cut/host_reg.json')); MB = REG['mouth_box']; EB = REG['eye_box']
HCUT = {}
def hcut(n, s):
    k = (n, s)
    if k not in HCUT:
        im = Image.open(f'cut/{n}.png').convert('RGBA'); HCUT[k] = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    return HCUT[k]
MOUTH = {v: Image.open(f'cut/mouth_{v}.png').convert('RGBA') for v in ('a', 'e', 'o', 'm')}
EYES = Image.open('cut/eyes_closed.png').convert('RGBA')
REST = 'host_master'
G = {'point': Gesture([REST, 'host_point_mid', 'host_point'], [0.17, 0.17]),
     'open': Gesture([REST, 'host_open_mid', 'host_open'], [0.17, 0.17]),
     'thumbs': Gesture([REST, 'host_thumbs_mid', 'host_thumbs'], [0.17, 0.17]),
     'warn': Gesture([REST, 'host_warn_mid', 'host_warn'], [0.17, 0.17])}
LEX = {k: list(v) for k, v in GESTURE_WORDS.items()}
LEX['point'] += ['signs', 'imaging', 'gold', 'three', 'infraorbital', 'orbital', 'displaced', 'chaar']
LEX['open'] += ['treatment']; LEX['thumbs'] += ['conservative', 'review']; LEX['warn'] += ['toota', 'dabne']
HOST_FROM = ST[2]
_W = [w for w in WORDS if w['start'] >= HOST_FROM]
_B = speech_beats(_W, G, REST, lexicon=LEX, min_gap=2.3, hold=1.0, idle_every=4.0)
_B[0] = (0.0, REST)
TRACK = acting_track(_B)

VIS = {'a': 'a', 'ɑː': 'a', 'ʌ': 'a', 'ɐ': 'a', 'aɪ': 'a', 'aɪə': 'a', 'ɒ': 'o', 'ɔː': 'o', 'əʊ': 'o', 'uː': 'o', 'ɔɪ': 'o', 'w': 'o',
       'ɪ': 'e', 'iː': 'e', 'i': 'e', 'eɪ': 'e', 'ɛ': 'e', 'eə': 'e', 'ə': 'e', 'əl': 'e', 'ɜː': 'e', 'j': 'e', 's': 'e', 'z': 'e', 'tʃ': 'e', 'dʒ': 'e', 'ʃ': 'e', 'ʒ': 'e',
       'm': 'm', 'b': 'm', 'p': 'm', 'f': 'f', 'v': 'f'}
class PhonemeFace(Face):
    """Face whose mouth comes from Cartesia phoneme timestamps (held >= 3 frames like Face.viseme)."""
    def __init__(self, phon, **kw):
        super().__init__(MOUTH, eyes_closed=EYES, **kw); self.ph = phon; self.st = np.array([p['start'] for p in phon])
    def viseme(self, t):
        tq = int(t * 8) / 8
        i = int(np.searchsorted(self.st, tq + 0.0625, 'right')) - 1
        if i < 0: return 'rest'
        p = self.ph[i]
        if tq + 0.0625 > p['end'] + 0.08: return 'rest'
        v = VIS.get(p['p'])
        if v is None:   # consonant: take the shape of the next vowel in the word (coarticulation)
            for q in self.ph[i + 1:i + 3]:
                if q['start'] - p['end'] < 0.05 and VIS.get(q['p']) in ('a', 'e', 'o'): v = VIS[q['p']]; break
            v = v or 'e'
        return v
def env_all():
    out = np.zeros(int(TOT * 100) + 10)
    for i in range(N):
        r = subprocess.run(['ffmpeg', '-v', 'error', '-i', f'vo/f{i:02d}.wav', '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True).stdout
        e = Face.envelope(np.frombuffer(r, np.float32), 16000); s = int((ST[i] + LEAD) * 100); out[s:s + len(e)] = e[:len(out) - s]
    return out
ENV = env_all()
FACE = PhonemeFace(PHON); BOB = HeadBob(ENV, amp_px=5, amp_rot=1.0)
FPC = {}
def draw_host(fr, t, log, fi, x, y, s, wave_end=False):
    name, tl, g = TRACK(t)
    if wave_end and t > TOT - 2.2:   # sign-off: thumbs up held with a small bounce (end card)
        name = G['thumbs'].at(t - (TOT - 2.2)); tl = t - (TOT - 2.2); g = G['thumbs']
    talk = talking(t)
    dy, rot = BOB.at(t) if talk else (0.0, 0.0)
    tq, _ = on_twos(t); dy += 3 * math.sin(tq * 2.2); rot += 0.4 * math.sin(tq * 1.05)
    wob = g.wobble(tl) if g else 0.0
    vis = FACE.viseme(t) if talk else 'rest'
    vis = 'e' if vis == 'f' else vis
    bl = FACE.blinking(t)
    key = (name, vis, bl, s)
    if key not in FPC:
        if len(FPC) > 80: FPC.clear()
        im = Image.open(f'cut/{name}.png').convert('RGBA')
        if vis != 'rest': im.alpha_composite(MOUTH[vis], (MB[0], MB[1]))
        if bl: im.alpha_composite(EYES, (EB[0], EB[1]))
        FPC[key] = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    im = FPC[key]
    if abs(rot + wob) > 0.05: im = im.rotate(rot + wob, resample=Image.BICUBIC, center=(im.width // 2, int(im.height * 0.8)))
    sh = Image.new('RGBA', im.size, (0, 0, 0, 0)); sh.putalpha(im.getchannel('A').point(lambda v: v // 3)); sh = sh.filter(ImageFilter.GaussianBlur(10))
    fr.alpha_composite(sh, (int(x + 10), int(y + dy + 14))); fr.alpha_composite(im, (int(x), int(y + dy)))
    log.mark(fi, 'host', name + ('~blink' if bl else ''), x, y, viseme=vis if talk else None, talk=talk)

# ------------------------------------------------------------------ bokeh studio background
_yy2, _xx2 = np.mgrid[0:H, 0:W]
_r2 = np.hypot((_xx2 - W / 2) / W, (_yy2 - H * 0.4) / H)
STUDIO = Image.fromarray(np.clip(np.array((205, 240, 255), np.float32) * (1 - _r2[..., None] * 0.9) + np.array((40, 150, 210), np.float32) * _r2[..., None] * 0.9, 0, 255).astype(np.uint8)).convert('RGBA')
LIGHTBOX = Image.fromarray(np.clip(np.array(NAVY, np.float32) * (1.3 - _r2[..., None] * 0.8), 0, 255).astype(np.uint8)).convert('RGBA')

BALL = Image.open('cut/ball.png').convert('RGBA')
BOWL = Image.open('img/zmc_bowl.png').convert('RGBA'); _bb = BOWL.getbbox(); BOWL = BOWL.crop(_bb)

def scan_wipe(fr, under, k):
    """x-ray scan bar sweeps down: above it the x-ray `under`, below it the current frame"""
    if k <= 0: return fr
    y = int(H * eo(k)); out = fr.copy(); out.paste(under.crop((0, 0, W, y)), (0, 0))
    L = Image.new('RGBA', (W, 90), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    for j in range(90): d.line([(0, j), (W, j)], fill=CYAN + (int(220 * math.exp(-abs(j - 45) / 10)),))
    out.alpha_composite(L, (0, y - 45)); return out

# ==================================================================== scenes
SH = {'hook': None}
def sc0(fr, u, t, log, fi):
    t_hit = wt(0, 'gaal') - 0.05; t_wince = t_hit + 1.25
    # patient keys: master -> alarm (ball approaching) -> impact (on the word) -> wince
    name = 'master' if u < t_hit - 1.25 else IMPACT.at(u - (t_hit - 1.25))
    slow = 1.0 if u < t_hit else 1.0
    z = PZ * (1.0 + 0.05 * u / SD[0]); cx, cy = 384, 690
    shake = 0
    if 0 <= u - t_hit < 0.6: shake = 14 * math.exp(-(u - t_hit) * 7) * math.sin((u - t_hit) * 90)
    z_p = z * (1 + 0.18 * math.exp(-max(0, u - t_hit) * 3) * (u > t_hit))
    ccx, ccy = (cx + (440 - cx) * (u > t_hit) * 0.5, cy + (560 - cy) * (u > t_hit) * 0.3)
    im = pat_view(name, ccx + shake, ccy, z_p, rot=shake * 0.15)
    fr.alpha_composite(im)
    log.mark(fi, 'patient', name, 0, 0)
    cheek = to_screen((500, 548), ccx + shake, ccy, z_p)
    # ball: slow-mo flight from the right toward the LEFT cheek (image right), then rebounds
    if u < t_hit:
        k = cl((u - (t_hit - 2.0)) / 2.0); kk = k ** 2.2
        bx, by = lerp(W + 400, cheek[0] + 60, kk), lerp(200, cheek[1], kk)
        bs = lerp(80, 330, kk); rot = -u * 120
        for j in range(5, 0, -1):   # motion trail
            kj = cl(k - j * 0.025) ** 2.2; tx, ty = lerp(W + 400, cheek[0] + 60, kj), lerp(200, cheek[1], kj)
            b = BALL.resize((int(lerp(80, 330, kj)),) * 2, Image.BILINEAR); b.putalpha(b.getchannel('A').point(lambda v: v * (6 - j) // 14))
            fr.alpha_composite(b, (int(tx - b.width / 2), int(ty - b.height / 2)))
        b = BALL.resize((int(bs), int(bs)), Image.BILINEAR).rotate(rot, resample=Image.BICUBIC)
        fr.alpha_composite(b, (int(bx - bs / 2), int(by - bs / 2)))
    elif u < t_hit + 1.4:
        k = (u - t_hit) / 1.4; bs = 330 * (1 + 0.6 * k)
        b = BALL.resize((int(bs), int(bs * (1 - 0.25 * math.exp(-k * 12)))), Image.BILINEAR).rotate(-u * 60, resample=Image.BICUBIC, expand=True)
        fr.alpha_composite(b, (int(cheek[0] + 80 + 700 * k ** 1.5 - b.width / 2), int(cheek[1] - 300 * k - b.height / 2)))
    # impact: flash, shockwave ripples in the skin
    if 0 <= u - t_hit < 1.2:
        kk = (u - t_hit)
        L = Image.new('RGBA', fr.size, (0, 0, 0, 0)); d = ImageDraw.Draw(L)
        for j in range(3):
            r = 40 + 520 * cl((kk - j * 0.12) / 0.9); a = int(220 * (1 - cl((kk - j * 0.12) / 0.9)))
            if a > 0: d.ellipse([cheek[0] - r, cheek[1] - r * 0.8, cheek[0] + r, cheek[1] + r * 0.8], outline=(255, 255, 255, a), width=10)
        fr.alpha_composite(L.filter(ImageFilter.GaussianBlur(2)))
        if kk < 0.12: fr.alpha_composite(Image.new('RGBA', fr.size, (255, 255, 255, int(200 * (1 - kk / 0.12)))))
    slam(fr, 'CRACK!', u - t_hit - 0.05, (W / 2, 330), 150) if u < t_hit + 1.6 else None
    # "haddi khisak jaati hai": x-ray scan sweep reveals the skull underneath
    tk = wt(0, 'haddi')
    if u > tk:
        sk = view(skull_src(0), 640, 700, 1.25, fill=NAVY).convert('RGBA'); return scan_wipe(fr, sk, (u - tk) / 1.3)
    return fr

def sc1(fr, u, t, log, fi):
    T = {k: wt(1, w) for k, w in (('fz', 'frontozygomatic'), ('io', 'infraorbital'), ('zmb', 'zygomaticomaxillary'), ('arch', 'zygomatic'), ('chot', 'chot'), ('andar', 'andar', ), ('zmc', 'zmc'))}
    T['arch'] = wt(1, 'zygomatic', 1); T['andar'] = wt(1, 'andar', 1)
    # camera: full skull -> push to the LEFT zygoma (image right) -> hold close
    kz = ease((u - wt(1, 'zygoma')) / 2.0)
    cx, cy, z = lerp(640, 900, kz), lerp(700, 760, kz), lerp(1.25, 2.6, kz)
    cr = {k: ease((u - T['chot'] - 0.25 * j) / 0.5) for j, k in enumerate(('fz', 'io', 'zmb', 'arch'))}
    disp = ease((u - T['andar']) / 1.4)
    src = skull_src(disp, cr if u > T['chot'] else None)
    if u > T['chot'] and u < T['chot'] + 1.4: cx += 5 * math.sin(u * 60) * math.exp(-(u - T['chot']) * 2)
    fr.alpha_composite(view(src, cx, cy, z, fill=NAVY).convert('RGBA'))
    # joint markers on their words
    if u < T['chot'] + 0.3:
        for k in ('fz', 'io', 'zmb', 'arch'):
            kk = (u - T[k]) / 0.35
            if kk > 0:
                p = to_screen(JOINTS[k], cx, cy, z); ring(fr, p, 34, cl(kk), u, GOLD, 7)
        last = max([k for k in ('fz', 'io', 'zmb', 'arch') if u > T[k]] or [None], key=lambda k: T[k] if k else -1)
        if last:
            pill(fr, JNAME[last], (W / 2, 1120), ease((u - T[last]) / 0.3), 60, fill=GOLD)
    else:
        if u < T['zmc']:
            pill(fr, '4 jodd toote', (W / 2, 1120), ease((u - T['chot']) / 0.3), 60, fill=(255, 140, 140))
        if T['andar'] < u < T['zmc'] + 0.2:
            # arrow showing inward (medial) + backward rotation of the fragment
            p = to_screen((ZC[0] + 40, ZC[1]), cx, cy, z); q = to_screen((ZC[0] - 40, ZC[1] + 40), cx, cy, z)
            glow_line(fr, [p, ((p[0] + q[0]) / 2, p[1] - 30), q], ease((u - T['andar']) / 0.6), RED, 12)
    if u > T['zmc'] - 0.15:
        slam(fr, 'ZMC FRACTURE', u - T['zmc'] + 0.15, (W / 2, 300), 120)
        pill(fr, 'tetrapod / tripod', (W / 2, 450), ease((u - wt(1, 'tetrapod')) / 0.3), 48, fill=(255, 255, 255))
    return fr

def pname_swollen(u, cues):
    """word-cued patient keys + blinks: cues = [(t_local, drawing)]"""
    name = 'swollen'
    for tc, n in cues:
        if u >= tc: name = n
    return name

def sc2(fr, u, t, log, fi):
    cues = [(wt(2, 'sujan'), 'swollen_wince'), (wt(2, 'sujan') + 1.2, 'swollen'), (wt(2, 'laal') + 0.8, 'swollen_wince'), (wt(2, 'step') + 0.4, 'swollen')]
    name = pname_swollen(u, cues)
    if pblink(t) and name == 'swollen': name = 'swollen_blink'
    # camera: medium on face, then push to the eye for bruise / blood / step
    ke = ease((u - wt(2, 'aankh')) / 1.0)
    cx, cy, z = lerp(410, 455, ke), lerp(600, 500, ke), lerp(PZ * 1.15, PZ * 2.1, ke)
    fr.alpha_composite(pat_view(name, cx, cy, z)); log.mark(fi, 'patient', name, 0, 0)
    S = lambda p: to_screen(p, cx, cy, z)
    d = ImageDraw.Draw(fr)
    tg, ts = wt(2, 'gaal'), wt(2, 'sujan')
    if tg < u < wt(2, 'aankh') + 0.3:
        # flattened bone contour (cyan) sinks in; swelling contour (red) bulges over it
        kf = ease((u - tg) / 0.8); kb = ease((u - ts) / 0.8)
        base = [(520, 470), (548, 520), (552, 570), (538, 620)]
        flat = [(x - 26 * kf * math.sin(math.pi * j / 3), y) for j, (x, y) in enumerate(base)]
        swell = [(x + 30 * kb * math.sin(math.pi * j / 3), y) for j, (x, y) in enumerate(base)]
        glow_line(fr, [S(p) for p in flat], cl((u - tg) / 0.4), CYAN, 9)
        if kb > 0: glow_line(fr, [S(p) for p in swell], kb, RED, 9)
        pill(fr, 'Gaal chapta', (300, 1060), ease((u - tg) / 0.3), 52, fill=CYAN)
        if kb > 0: pill(fr, 'sujan chhupa deti', (300, 1150), kb, 46, fill=(255, 160, 160))
    ring(fr, S((465, 492)), 70, ease((u - wt(2, 'neela')) / 0.35), u, (150, 90, 255), 9)
    ring(fr, S((470, 472)), 26, ease((u - wt(2, 'laal')) / 0.35), u, RED, 7)
    ks = ease((u - wt(2, 'step')) / 0.5)
    if ks > 0: glow_line(fr, [S(p) for p in [(418, 515), (448, 516), (450, 526), (500, 528)]], ks, GOLD, 8)
    lab = None
    for w_, s_ in (('neela', 'Periorbital ecchymosis'), ('laal', 'Subconjunctival bleed'), ('step', 'Infraorbital step')):
        if u > wt(2, w_): lab = (w_, s_)
    if lab: pill(fr, lab[1], (W / 2, 260), ease((u - wt(2, lab[0])) / 0.3), 52, fill=(255, 255, 255))
    if u < 0.9: slam(fr, 'SIGNS', u - 0.05, (W / 2, 220), 110)
    return fr

NERVE = [[(448, 532), (480, 548), (520, 566), (548, 590)], [(448, 532), (470, 566), (492, 600), (500, 640)],
         [(448, 532), (436, 570), (424, 610), (418, 640)], [(448, 532), (430, 548), (418, 560)]]
LAT = {'arch': np.asarray(Image.open('film/skullL_mask_l_zptemp.png')) > 128, 'cor': np.asarray(Image.open('film/skullL_mask_l_coronoid.png')) > 128}
XLA = XL.convert('RGBA')
_am = Image.fromarray((LAT['arch'] * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(9)); ARCHL = XLA.copy(); ARCHL.putalpha(_am)
XL_HOLE = Image.composite(Image.new('RGB', XL.size, tuple(int(c * 0.5) for c in NAVY)), XL, _am.filter(ImageFilter.MinFilter(5)))
def sc3(fr, u, t, log, fi):
    ti, ta, to = wt(3, 'infraorbital'), wt(3, 'arch'), wt(3, 'orbital')
    if u < ta - 0.1:   # numbness map on the face
        name = 'swollen_wince' if u > wt(3, 'dabne') else 'swollen'
        if pblink(t) and name == 'swollen': name = 'swollen_blink'
        cx, cy, z = 450, 575, PZ * (1.9 + 0.1 * u / 4)
        fr.alpha_composite(pat_view(name, cx, cy, z)); log.mark(fi, 'patient', name, 0, 0)
        S = lambda p: to_screen(p, cx, cy, z)
        kn = ease((u - ti) / 0.9)
        for j, br in enumerate(NERVE): glow_line(fr, [S(p) for p in br], cl(kn * 1.2 - j * 0.1), GOLD, 7, 6)
        zones = [('gaal', (520, 580), 60), ('honth', (420, 630), 40), ('naak', (420, 555), 30)]
        L = Image.new('RGBA', fr.size, (0, 0, 0, 0)); d = ImageDraw.Draw(L); any_ = False
        for w_, c, r in zones:
            k = ease((u - wt(3, w_)) / 0.4)
            if k > 0:
                any_ = True; p = S(c); rr = r * z * k
                d.ellipse([p[0] - rr, p[1] - rr * 0.8, p[0] + rr, p[1] + rr * 0.8], fill=(140, 200, 255, int(90 + 30 * math.sin(u * 7))))
                for q in range(5):
                    a = q * 1.26 + u * 3; sx, sy = p[0] + rr * 0.7 * math.cos(a), p[1] + rr * 0.55 * math.sin(a * 1.3)
                    d.text((sx, sy), '*', font=F(40), fill=(255, 255, 255, 220), anchor='mm')
        if any_: fr.alpha_composite(L.filter(ImageFilter.GaussianBlur(3)))
        pill(fr, 'Infraorbital nerve', (W / 2, 260), ease((u - ti) / 0.3), 54, fill=GOLD)
        pill(fr, 'Sunn: gaal, honth, naak', (W / 2, 1120), ease((u - wt(3, 'sunn')) / 0.3), 48, fill=(200, 230, 255))
    elif u < to - 0.1:   # lateral x-ray: arch pushed in onto the coronoid -> trismus
        tm = wt(3, 'mooh')
        if u < tm - 0.2:
            kd = ease((u - ta - 0.3) / 0.8)
            src = XL_HOLE.copy().convert('RGBA'); src.alpha_composite(ARCHL, (0, int(14 * kd)))
            cx, cy, z = 520, 790, 2.1 + 0.15 * cl((u - ta) / 3)
            if kd > 0.5:   # coronoid blocked: red pulse
                a = np.asarray(src).astype(np.float32); mm = LAT['cor'][..., None] * (0.5 + 0.5 * math.sin(u * 10))
                a[..., :3] = a[..., :3] * (1 - 0.6 * mm) + np.array(RED, np.float32) * 0.6 * mm; src = Image.fromarray(a.astype(np.uint8))
            fr.alpha_composite(view(src.convert('RGB'), cx, cy, z, fill=NAVY).convert('RGBA'))
            pill(fr, 'Arch -> coronoid', (W / 2, 260), ease((u - ta) / 0.3), 54, fill=GOLD)
            pill(fr, 'Coronoid', to_screen((420, 960), cx, cy, z), ease((u - wt(3, 'coronoid')) / 0.3), 44, fill=(255, 160, 160))
        else:   # patient strains to open: only one finger
            ks = u - tm + 0.2
            name = 'swollen_trismus' if (ks % 1.2) < 0.9 else 'swollen'
            cx, cy, z = 395, 620, PZ * 1.8
            fr.alpha_composite(pat_view(name, cx, cy, z)); log.mark(fi, 'patient', name, 0, 0)
            p = to_screen((388, 650), cx, cy, z); d = ImageDraw.Draw(fr)
            g = 40 + 18 * abs(math.sin(ks * 4)); ax = p[0] + 300
            d.line([(ax, p[1] - g), (ax, p[1] + g)], fill=RED, width=16)
            for s_ in (-1, 1): d.polygon([(ax, p[1] + s_ * (g + 44)), (ax - 28, p[1] + s_ * g), (ax + 28, p[1] + s_ * g)], fill=RED)
            pill(fr, '1 ungli', (ax, p[1] + g + 110), ease(ks / 0.3), 44, fill=(255, 255, 255))
            pill(fr, 'Trismus', (W / 2, 260), ease(ks / 0.3), 60, fill=(255, 160, 160))
    else:   # orbital floor: diplopia (doubled view) + eye sinks (enophthalmos)
        name = 'swollen'
        if pblink(t): name = 'swollen_blink'
        cx, cy, z = 440, 520, PZ * 2.0
        base = pat_view(name, cx, cy, z)
        kd = ease((u - wt(3, 'double')) / 0.5)
        if kd > 0:
            ghost = pat_view(name, cx - 26 * kd * (1 + 0.3 * math.sin(u * 3)) / z, cy - 10 * kd / z, z)
            m = Image.new('L', (W, H), 0); e1 = to_screen((330, 470), cx, cy, z); e2 = to_screen((475, 470), cx, cy, z)
            ImageDraw.Draw(m).rounded_rectangle([e1[0] - 150, e1[1] - 90, e2[0] + 150, e2[1] + 90], 80, fill=int(120 * kd))
            ghost.putalpha(m.filter(ImageFilter.GaussianBlur(25))); base.alpha_composite(ghost)
        fr.alpha_composite(base); log.mark(fi, 'patient', name, 0, 0)
        pill(fr, 'Orbital floor', (W / 2, 260), ease((u - to) / 0.3), 54, fill=GOLD)
        if kd > 0: pill(fr, 'Diplopia', (300, 1060), kd, 52, fill=(255, 255, 255))
        ke = ease((u - wt(3, 'dhans')) / 0.5)
        if ke > 0:
            pill(fr, 'Enophthalmos', (720, 1150), ke, 52, fill=(255, 160, 160))
            p = to_screen((470, 472), cx, cy, z); glow_line(fr, [(p[0] + 150, p[1]), (p[0] + 60, p[1])], ke, RED, 10)
    return fr

def sc4(fr, u, t, log, fi):
    fr.alpha_composite(LIGHTBOX)
    tw, ts, tc = wt(4, 'waters'), wt(4, 'submentovertex'), wt(4, 'gold')
    drift = 6 * math.sin(u * 1.3)
    k1 = ease((u - ts) / 0.6)     # Waters: big centre, then parks top-left
    film_at(fr, 'waters', (lerp(W / 2, 285, k1), lerp(700, 330, k1) + drift), lerp(980, 500, k1), cl((u - tw + 0.3) / 0.45), lerp(0, -4, k1))
    pill(fr, 'Waters view (OM)', (lerp(W / 2, 285, k1), lerp(1110, 545, k1)), ease((u - tw) / 0.3), int(lerp(54, 36, k1)), fill=(255, 255, 255))
    k2 = ease((u - tc) / 0.6)     # SMV: big centre with the jug-handle arrow, then parks top-right
    if u > ts - 0.2:
        m = film_at(fr, 'sygoma', (lerp(W / 2, 800, k2), lerp(700, 330, k2) - drift), lerp(980, 500, k2), cl((u - ts + 0.2) / 0.45), lerp(0, 4, k2))
        if m and k2 < 0.3:
            p = m((640, 330)); kk = ease((u - wt(4, 'jug')) / 0.4)
            glow_line(fr, [(p[0] + 140, p[1] - 120), (p[0] + 25, p[1] - 15)], kk, GOLD, 10)
        pill(fr, 'SMV: jug-handle', (lerp(W / 2, 800, k2), lerp(1110, 545, k2)), ease((u - ts) / 0.3), int(lerp(54, 36, k2)), fill=(255, 255, 255))
    if u > tc - 0.2:
        m = film_at(fr, 'orbfloor', (W / 2, 900), 760, cl((u - tc + 0.2) / 0.45))
        if m:
            p = m((543, 317)); ring(fr, p, 46, ease((u - tc - 0.4) / 0.4), u, RED, 8)
        slam(fr, 'GOLD STANDARD', u - tc, (W / 2, 1210), 80)
        pill(fr, 'CT scan', (W / 2, 640), ease((u - wt(4, 'ct')) / 0.3), 50, fill=GOLD)
    if u < 1.0: slam(fr, 'IMAGING', u - 0.05, (W / 2, 140), 100)
    return fr

def sc5(fr, u, t, log, fi):
    tg = wt(5, 'sirf')
    if u < tg - 0.15:   # conservative care on the patient
        name = 'swollen'
        if pblink(t): name = 'swollen_blink'
        if wt(5, 'pressure') < u < wt(5, 'pressure') + 0.9: name = 'swollen_wince'
        cx, cy, z = 410, 640, PZ * 1.3
        fr.alpha_composite(pat_view(name, cx, cy, z)); log.mark(fi, 'patient', name, 0, 0)
        kb = cl((u - wt(5, 'soft')) / 0.6)
        if kb > 0:
            bw = 420; b = BOWL.resize((bw, int(BOWL.height * bw / BOWL.width)), Image.LANCZOS)
            y = lerp(-300, 980, eo(kb)); sq = 1 + 0.15 * math.sin(cl((kb - 0.8) / 0.2) * math.pi)
            b = b.resize((int(b.width * (2 - sq)), int(b.height * sq)), Image.BILINEAR)
            fr.alpha_composite(b, (int(250 - b.width / 2), int(y - b.height / 2)))
            pill(fr, 'Soft diet', (250, 1150), ease((u - wt(5, 'soft')) / 0.3), 50, fill=(255, 236, 190))
        p = to_screen((515, 560), cx, cy, z); kp = ease((u - wt(5, 'pressure')) / 0.35)
        if kp > 0:
            ring(fr, p, 110, kp, u, RED, 12); d = ImageDraw.Draw(fr); r = 78 * kp
            d.line([(p[0] - r, p[1] - r), (p[0] + r, p[1] + r)], fill=RED, width=12)
            pill(fr, 'No pressure', (p[0], p[1] + 190), kp, 46, fill=(255, 190, 190))
        kr = ease((u - wt(5, 'review')) / 0.3)
        if kr > 0:
            pill(fr, 'Review', (820, 1150), kr, 50, fill=(200, 255, 220))
            d = ImageDraw.Draw(fr); n = int(3 + (u - wt(5, 'review')) * 6) % 31 + 1
            d.rounded_rectangle([745, 1000, 895, 1150], 18, fill=(255, 255, 255), outline=INK, width=5); d.rectangle([745, 1000, 895, 1040], fill=RED)
            d.text((820, 1100), str(n), font=F(70), fill=INK, anchor='mm')
        pill(fr, 'Undisplaced = conservative', (W / 2, 260), ease((u - wt(5, 'undisplaced')) / 0.3), 50, fill=(255, 255, 255))
        if u < 1.0: slam(fr, 'TREATMENT', u - 0.05, (W / 2, 150), 100)
    else:   # isolated arch: Gillies temporal approach lifts it back out
        A = np.asarray(Image.open('film/skullF_mask_a_zptemp.png')) > 128
        global ARCHF
        if 'ARCHF' not in globals():
            am = Image.fromarray(((A & (_xx > 640)) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(15))
            ARCHF = (XFA.copy(), am); ARCHF[0].putalpha(am)
        piece, am = ARCHF
        tl_ = wt(5, 'bahar'); kin = 1 - ease((u - tl_) / 0.45)
        kin = kin if u > tg + 0.4 else ease((u - tg) / 0.4)
        src = Image.composite(Image.new('RGB', XF.size, tuple(int(c * 0.5) for c in NAVY)), XF, am.filter(ImageFilter.MinFilter(7))).convert('RGBA')
        src.alpha_composite(piece, (int(-16 * kin), 0))
        cx, cy, z = 900, 690, 2.2
        fr.alpha_composite(view(src.convert('RGB'), cx, cy, z, fill=NAVY).convert('RGBA'))
        S = lambda p: to_screen(p, cx, cy, z)
        kp = ease((u - wt(5, 'gillies')) / 1.0)
        path = [S(p) for p in [(1030, 520), (1015, 600), (985, 690), (955, 760), (950, 810)]]
        glow_line(fr, path, kp, GOLD, 10)
        if kp > 0: ring(fr, path[0], 26, kp, u, GOLD, 6)
        if u > tl_:
            k = ease((u - tl_) / 0.4); p = S((1000, 760)); glow_line(fr, [(p[0] - 30, p[1]), (p[0] + 120, p[1])], k, (120, 255, 170), 12)
        pill(fr, 'Isolated arch', (W / 2, 260), ease((u - tg) / 0.3), 54, fill=GOLD)
        pill(fr, 'Gillies temporal approach', (W / 2, 1130), ease((u - wt(5, 'gillies')) / 0.3), 46, fill=(255, 255, 255))
        pill(fr, 'temporal incision', (path[0][0] - 60, path[0][1] - 90), ease((u - wt(5, 'temporal')) / 0.3), 36, fill=(255, 236, 190))
    return fr

def sc6(fr, u, t, log, fi):
    tr, tm, tfz, tio, tb, tf, tx = wt(6, 'open'), wt(6, 'miniplates'), wt(6, 'frontozygomatic'), wt(6, 'infraorbital'), wt(6, 'buttress'), wt(6, 'orbital'), wt(6, 'fixation', 1)
    disp = 1 - ease((u - tr) / 1.0)
    plates = {'fz': (cl((u - tfz) / 0.5), cl((u - tfz - 0.5) / 0.8)), 'io': (cl((u - tio) / 0.5), cl((u - tio - 0.5) / 0.8)), 'zmb': (cl((u - tb) / 0.5), cl((u - tb - 0.5) / 0.8))}
    floor = cl((u - tf) / 0.8)
    cx, cy, z = 880 + 10 * math.sin(u * 0.4), 750, 2.35 + 0.1 * math.sin(u * 0.3)
    fr.alpha_composite(view(skull_src(disp, None, plates, floor, u), cx, cy, z, fill=NAVY).convert('RGBA'))
    S = lambda p: to_screen(p, cx, cy, z)
    if tr < u < tr + 1.2:
        p = S(ZC); glow_line(fr, [(p[0] - 70, p[1] + 80), (p[0] - 20, p[1] + 10), (p[0] + 40, p[1] - 20)], ease((u - tr) / 0.5), (120, 255, 170), 12)
    pill(fr, 'ORIF', (W / 2, 250), ease((u - tr) / 0.3), 64, fill=GOLD)
    cur = None
    for k_, w_, s_ in (('fz', tfz, 'FZ suture'), ('io', tio, 'Infraorbital rim'), ('zmb', tb, 'ZM buttress')):
        if u > w_: cur = (k_, w_, s_)
    if cur and u < tf:
        pill(fr, cur[2], (W / 2, 1130), ease((u - cur[1]) / 0.3), 52, fill=(255, 255, 255))
        pill(fr, '3-point fixation', (W / 2, 380), ease((u - tm) / 0.3), 44, fill=(220, 240, 255))
    ki = ease((u - wt(6, 'intraoral')) / 0.5)
    if ki > 0 and u < tf:   # intraoral approach: arrow comes up from the mouth (vestibule) to the buttress
        p = S(JOINTS['zmb']); glow_line(fr, [(p[0] - 40, p[1] + 260), (p[0] - 20, p[1] + 130), (p[0], p[1] + 40)], ki, (255, 170, 210), 10)
        pill(fr, 'intraoral', (p[0] - 200, p[1] + 170), ki, 40, fill=(255, 200, 225))
    if u > tf and u < tx: pill(fr, 'Orbital floor repair', (W / 2, 1130), ease((u - tf) / 0.3), 50, fill=(200, 230, 255))
    kx = ease((u - tx) / 0.4)
    if kx > 0:
        d = ImageDraw.Draw(fr); n = 1 + int(cl((u - tx - 0.6) / 2.4) * 13)
        L = Image.new('RGBA', (360, 330), (0, 0, 0, 0)); dl = ImageDraw.Draw(L)
        dl.rounded_rectangle([10, 10, 350, 320], 30, fill=(255, 255, 255, 255), outline=INK, width=6); dl.rectangle([10, 10, 350, 85], fill=RED)
        dl.text((180, 48), 'DIN', font=F(46), fill=(255, 255, 255), anchor='mm'); dl.text((180, 200), str(n), font=F(150), fill=INK, anchor='mm')
        s = back(kx); L = L.resize((max(1, int(360 * s)), max(1, int(330 * s))))
        fr.alpha_composite(L, (int(W / 2 - L.width / 2), int(560 - L.height / 2)))
        pill(fr, 'Sujan utre: ~1-2 hafte', (W / 2, 1130), kx, 50, fill=GOLD)
    return fr

def sc7(fr, u, t, log, fi):
    plates = {k: (1, 1) for k in ('fz', 'io', 'zmb')}
    cx, cy, z = 720, 760, 1.05 + 0.08 * u / SD[7]
    fr.alpha_composite(view(skull_src(0, None, plates, 0, u), cx, cy, z, fill=NAVY).convert('RGBA'))
    chips = [('chaar', '4 jodd'), ('signs', 'Signs'), ('ct', 'CT scan'), ('fix', 'Sahi waqt pe fix')]
    for j, (w_, s_) in enumerate(chips):
        pill(fr, s_, (300 if j % 2 == 0 else 780, 250 + 130 * (j // 2)), ease((u - wt(7, w_)) / 0.3), 56, fill=(GOLD, CYAN, (255, 255, 255), (120, 255, 170))[j])
    te = SD[7] - 2.8
    if u > te:
        k = ease((u - te) / 0.4)
        L = Image.new('RGBA', fr.size, (0, 0, 0, int(150 * k))); fr.alpha_composite(L)
        slam(fr, 'Made by', u - te, (W / 2, 560), 70)
        slam(fr, 'Dr. Swapnil Agrawal', u - te - 0.15, (W / 2, 680), 92)
        if u > te + 0.8: ImageDraw.Draw(fr).text((W / 2, 800), 'Educational only - confirm with current guidelines', font=F(34), fill=(220, 235, 255), anchor='mm')
    return fr

SC = [sc0, sc1, sc2, sc3, sc4, sc5, sc6, sc7]
STOP = StopMo(W, H, amp=1.4, flicker=0.02, grain=3.0, vignette=0.25)
HOSTPOS = {k: (660, 1335, 0.56) for k in (2, 3, 4, 5, 6, 7)}

def frame(t, log, fi):
    i = max(j for j in range(N) if ST[j] <= t); u = t - ST[i]
    fr = STUDIO.copy()
    tq, _ = on_twos(u)
    fr = SC[i](fr, tq, t, log, fi) or fr
    if i in HOSTPOS:
        x, y, s = HOSTPOS[i]
        draw_host(fr, t, log, fi, x, y, s, wave_end=(i == 7))
    if u < 0.2 and i:   # zoom-punch cut: white streak flash
        k = 1 - u / 0.2; fr.alpha_composite(Image.new('RGBA', fr.size, (255, 255, 255, int(160 * k))))
    out = STOP(fr.convert('RGB'), t)
    return out

if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'info': print(TOT, int(round(TOT * FPS))); sys.exit()
    if mode == 'stills':
        ts = [float(x) for x in sys.argv[2].split(',')]; log = MotionLog(FPS); out = sys.argv[3]
        ims = [frame(t, log, int(t * FPS)).resize((360, 640)) for t in ts]
        cols = min(6, len(ims)); rows = (len(ims) + cols - 1) // cols
        S = Image.new('RGB', (360 * cols, 640 * rows))
        for k, im in enumerate(ims): S.paste(im, ((k % cols) * 360, (k // cols) * 640))
        S.save(out, quality=85); sys.exit()
    if mode == 'png':
        t = float(sys.argv[2]); frame(t, MotionLog(FPS), int(t * FPS)).save(sys.argv[3]); sys.exit()
    a, b, out = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]; log = MotionLog(FPS)
    p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    for fi in range(a, b):
        p.stdin.write(frame(fi / FPS, log, fi).tobytes())
        if fi % 48 == 0: print('frame', fi, flush=True)
    p.stdin.close(); p.wait(); log.save(out + '.motion.json'); print('done', out)
