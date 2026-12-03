"""Flipbook / frame-by-frame animation: a NEW full drawing for every pose, like Doraemon, Shinchan, Ghibli.

How a studio does it (and how an agent with an image model must do it):
  1. MODEL SHEET   - one reference drawing of the character (front, neutral), green screen. Every frame is an
                     EDIT of this reference, never a fresh text-to-image, so face, hair, clothes stay the same.
  2. TIMING CHART  - per action: KEYS (story poses), BREAKDOWNS (the arc between keys), IN-BETWEENS.
                     Anime runs 8-12 drawings per second, each held 2 frames ("on twos") at 24 fps;
                     slow holds on threes, fast actions on ones. A 2 s wave = 10-12 drawings.
  3. GENERATE      - `plan` writes flipbook.json with one prompt per drawing (pose, arc position, spacing,
                     what changed vs the previous drawing). The agent generates each with its image tool,
                     passing the model sheet AND the previous drawing as references.
  4. CLEAN + REGISTER - `check` keys the green, scales every drawing to the model-sheet height, aligns feet
                     (or a chosen anchor), and FLAGS drifting drawings (palette, size, silhouette jump) to
                     regenerate. Never ship a flagged drawing.
  5. PLAY          - Flipbook(...).at(t) returns the drawing on screen at time t from the timing chart;
                     optional optical-flow in-betweens (inbetween.py) only for 1-2 missing breakdowns.

  python3 motion2d/flipbook.py plan  --char "boy, black spiky hair, white vest, navy shirt, navy shorts, red shoes" \
          --action wave --out shots/wave            # writes shots/wave/flipbook.json (prompts + timing)
  python3 motion2d/flipbook.py check shots/wave     # registers into shots/wave/clean/, prints PASS/REGEN list
  python3 motion2d/flipbook.py preview shots/wave out.mp4 --bg room.png

  from flipbook import Flipbook
  fb = Flipbook('shots/wave'); im = fb.at(t)       # PIL RGBA, registered, with fb.drawing_id(t) for MotionLog

Gate: a frame_by_frame shot needs >= 8 distinct drawings per action (anim_plan.py counts them) and
`check` must PASS. Cut-out rigs (cutout.py) are only for background characters / cheap holds.
"""
import argparse, json, os, subprocess, sys
import numpy as np, cv2
from PIL import Image

FPS = 24

# Timing templates: (label, kind, hold_frames_at_24fps, pose text). kind: key / breakdown / inbetween
ACTIONS = {
    'wave': [
        ('rest', 'key', 4, 'standing relaxed, both arms down, smiling'),
        ('antic', 'breakdown', 2, 'slight dip, right shoulder drops, right hand starts to lift, eyes brighten'),
        ('lift', 'inbetween', 2, 'right arm raised to chest height, elbow bent, palm turning out'),
        ('up', 'key', 3, 'right arm up beside head, palm open facing viewer, big smile, mouth open'),
        ('waveL', 'inbetween', 2, 'same pose, hand tilted to the left, fingers trailing (drag)'),
        ('waveR', 'key', 2, 'same pose, hand tilted to the right'),
        ('waveL2', 'inbetween', 2, 'hand tilted left again, slight head tilt right'),
        ('waveR2', 'key', 2, 'hand tilted right, head tilt left'),
        ('down1', 'breakdown', 2, 'arm coming down, elbow leads, hand trails'),
        ('down2', 'inbetween', 2, 'arm at waist height, relaxed'),
        ('settle', 'breakdown', 2, 'arm down, tiny overshoot, body rises slightly'),
        ('rest2', 'key', 6, 'standing relaxed, both arms down, smiling'),
    ],
    'jump': [
        ('rest', 'key', 4, 'standing relaxed'),
        ('crouch', 'key', 3, 'deep crouch, knees bent, arms swung back, body squashed'),
        ('push', 'breakdown', 2, 'legs extending, arms swinging forward, body stretched up'),
        ('air', 'key', 4, 'in the air, knees tucked, arms up, joyful face'),
        ('fall', 'inbetween', 2, 'legs reaching down, arms spreading'),
        ('land', 'key', 3, 'landing squash, knees bent, arms out for balance'),
        ('recover', 'breakdown', 2, 'rising, slight overshoot up'),
        ('rest2', 'key', 6, 'standing relaxed, proud grin'),
    ],
    'walk': [  # one stride cycle, loop it
        ('contactR', 'key', 2, 'right heel down in front, left toe behind, arms opposite'),
        ('downR', 'breakdown', 2, 'weight on right leg, body lowest, knee bent'),
        ('passR', 'inbetween', 2, 'left leg passing right, body rising'),
        ('upR', 'breakdown', 2, 'body highest, left leg swinging forward'),
        ('contactL', 'key', 2, 'left heel down in front, right toe behind, arms opposite'),
        ('downL', 'breakdown', 2, 'weight on left leg, body lowest'),
        ('passL', 'inbetween', 2, 'right leg passing left, body rising'),
        ('upL', 'breakdown', 2, 'body highest, right leg swinging forward'),
    ],
    'talk_gesture': [
        ('rest', 'key', 4, 'standing, arms down, mouth closed'),
        ('think', 'key', 4, 'finger on chin, eyes up-left'),
        ('idea', 'breakdown', 2, 'eyebrows up, finger lifting'),
        ('point', 'key', 4, 'index finger pointing up, mouth open "A"'),
        ('explainA', 'inbetween', 3, 'both palms open in front, mouth "O"'),
        ('explainB', 'key', 3, 'palms wider apart, mouth "E"'),
        ('shrug', 'key', 4, 'shoulders up, palms up, smile'),
        ('rest2', 'key', 4, 'standing, arms down, smile'),
    ],
}

STYLE = ('Same character as the reference image, identical face, hair, outfit, colours, line weight and size. '
         'Flat 2D TV-anime cel shading (Doraemon / Shinchan style), clean black outlines, full body, '
         'feet at the same spot, plain pure green #00FF00 background, no shadow on the background, no text.')

WALK_LEGS = (' Strict side profile. Both legs keep the SAME skin, sock and shoe colours as the reference; the far leg is'
             ' simply drawn behind and partly hidden by the near leg, never shaded darker, grey or black.')


def plan(char, action, out, custom=None):
    """Write <out>/flipbook.json: model-sheet prompt, one prompt per drawing, timing chart."""
    rows = custom or ACTIONS[action]
    os.makedirs(os.path.join(out, 'raw'), exist_ok=True)
    frames, prev = [], None
    for i, (lab, kind, hold, pose) in enumerate(rows):
        p = f"{STYLE} Character: {char}. Pose ({kind}): {pose}."
        if action == 'walk':
            p += WALK_LEGS
        if prev:
            p += f" Change only the pose from the previous drawing ({prev}); nothing else changes."
        frames.append({'i': i, 'label': lab, 'kind': kind, 'hold': int(hold), 'prompt': p,
                       'file': f'raw/{i:02d}_{lab}.png', 'refs': ['model.png'] + ([frames[-1]['file']] if frames else [])})
        prev = pose
    doc = {'action': action, 'fps': FPS, 'character': char, 'anchor': 'feet',
           'model_sheet': {'file': 'model.png', 'prompt': f"{STYLE} Character: {char}. Model sheet: " + ('strict SIDE PROFILE facing left, standing, feet together.' if action == 'walk' else 'front view, neutral standing pose, arms relaxed.')},
           'frames': frames, 'loop': action == 'walk'}
    json.dump(doc, open(os.path.join(out, 'flipbook.json'), 'w'), indent=1)
    return doc


# ---------- cleaning / registration ----------

def key_green(im, lo=40, soft=60):
    src = np.asarray(im.convert('RGBA')).astype(np.int32)   # int32: (d - lo) * 255 overflows int16
    a = src[..., :3]
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    d = g - np.maximum(r, b)                       # greenness
    alpha = (np.clip(255 - (d - lo) * 255 / soft, 0, 255) * src[..., 3] / 255).astype(np.uint8)  # keep existing alpha
    rgb = a.copy(); spill = d > 0
    rgb[..., 1][spill] = np.maximum(r, b)[spill]   # despill
    out = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), alpha])
    m = (alpha > 40).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n > 1:                                       # keep the character, drop specks
        keep = np.zeros(n, bool); big = st[1:, cv2.CC_STAT_AREA].max()
        keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 0.02 * big
        out[..., 3][~keep[lab]] = 0
    return Image.fromarray(out, 'RGBA')


def bbox(im, thr=40):
    a = np.asarray(im)[..., 3] > thr
    ys, xs = np.nonzero(a)
    if not len(xs):
        return None
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def _palette(im):
    a = np.asarray(im.convert('RGBA'))
    m = a[..., 3] > 128
    hsv = cv2.cvtColor(a[..., :3], cv2.COLOR_RGB2HSV)
    h = cv2.calcHist([hsv], [0, 1], m.astype(np.uint8), [18, 8], [0, 180, 0, 256])
    return (h / max(1e-6, h.sum())).astype(np.float32).flatten()


def register(im, ref_h, size, anchor='feet', foot_x=None):
    """Scale so the character's standing height matches ref_h, place feet bottom-centre on `size` canvas."""
    b = bbox(im)
    W, H = size
    cv = Image.new('RGBA', size, (0, 0, 0, 0))
    if b is None:
        return cv, 1.0
    x0, y0, x1, y1 = b
    s = ref_h / max(1, (y1 - y0))
    crop = im.crop(b)
    crop = crop.resize((max(1, int(crop.width * s)), max(1, int(crop.height * s))), Image.LANCZOS)
    cx = (foot_x if foot_x is not None else W // 2)
    cv.alpha_composite(crop, (int(cx - crop.width / 2), int(H - 20 - crop.height)))
    return cv, s


def _gray(im):
    a = np.asarray(im.convert('RGBA')).astype(np.float32)
    al = a[..., 3:4] / 255
    return (a[..., :3] * al + 255 * (1 - al)).mean(2).astype(np.uint8), (a[..., 3] > 40).astype(np.uint8)


def match_to_model(im, model, min_inliers=25):
    """Similarity transform (2x3) mapping drawing pixels onto the model sheet, from ORB features + RANSAC.
    The parts that did not move (legs, torso, face) vote; the waving arm is rejected as outliers. This is what
    stops the body 'sliding' between drawings: bbox alignment shifts the whole figure whenever an arm goes up."""
    g1, m1 = _gray(im); g2, m2 = _gray(model)
    orb = cv2.ORB_create(4000)
    k1, d1 = orb.detectAndCompute(g1, m1 * 255); k2, d2 = orb.detectAndCompute(g2, m2 * 255)
    if d1 is None or d2 is None or len(k1) < 20 or len(k2) < 20:
        return None, 0
    mt = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(d1, d2)
    if len(mt) < min_inliers:
        return None, 0
    a = np.float32([k1[m.queryIdx].pt for m in mt]); b = np.float32([k2[m.trainIdx].pt for m in mt])
    M, inl = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=3.0, maxIters=5000)
    n = int(inl.sum()) if inl is not None else 0
    if M is None or n < min_inliers:
        return None, n
    sc = float(np.hypot(M[0, 0], M[1, 0]))
    if not 0.75 < sc < 1.33:
        return None, n
    return M, n


def check(shot, size=(900, 1100), pal_min=0.55, pal_drop=0.08, scale_tol=0.18, keep_height=('crouch', 'land', 'air', 'push', 'jump')):
    """Key, register and gate every drawing. Writes <shot>/clean/*.png and <shot>/check.json.
    Poses whose label hints a height change (crouch, air...) keep their raw scale relative to the model sheet."""
    doc = json.load(open(os.path.join(shot, 'flipbook.json')))
    os.makedirs(os.path.join(shot, 'clean'), exist_ok=True)
    model = key_green(Image.open(os.path.join(shot, doc['model_sheet']['file'])))
    mb = bbox(model); mh = mb[3] - mb[1]
    ref_h = int(size[1] * 0.86)
    unit = ref_h / mh                                # model-sheet px -> canvas px
    mpal = _palette(model)
    rep, regen, prev_sil = [], [], None
    items = list(doc['frames']) + [dict(f, file=f['mh_file'], label=f['label'] + '_mh') for f in doc['frames'] if f.get('mh_file')]
    for f in items:
        if f['label'].endswith('_mh'):
            prev_sil = None                          # a moving hold is compared to nothing but the model
        p = os.path.join(shot, f['file'])
        if not os.path.exists(p):
            regen.append({'i': f['i'], 'why': 'missing'}); continue
        im = key_green(Image.open(p))
        b = bbox(im)
        if b is None:
            regen.append({'i': f['i'], 'why': 'empty after key'}); continue
        h = b[3] - b[1]
        free = any(k in f['label'] for k in keep_height)
        M, nin = (None, 0) if free else match_to_model(im, model)
        if M is not None:                            # feature registration: still body parts stay pixel-locked
            A = np.float32([[unit, 0, size[0] / 2 - unit * (mb[0] + mb[2]) / 2], [0, unit, size[1] - 20 - unit * mb[3]]])
            T = (np.vstack([A, [0, 0, 1]]) @ np.vstack([M, [0, 0, 1]]))[:2]
            cl = Image.fromarray(cv2.warpAffine(np.asarray(im), T, size, flags=cv2.INTER_LANCZOS4,
                                                borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0)), 'RGBA')
            s = float(np.hypot(T[0, 0], T[1, 0])); h = mh   # registered to the model's scale
        else:
            target = h * unit if free else ref_h
            cl, s = register(im, target, size)
        sim = 1.0 - float(cv2.compareHist(mpal, _palette(cl), cv2.HISTCMP_BHATTACHARYYA))
        why = []
        if sim < pal_min:
            why.append(f'colours drift ({sim:.2f} < {pal_min})')
        if not free and abs(h * unit / ref_h - 1) > scale_tol:
            why.append(f'size drift {h * unit / ref_h:.2f}x')
        sil = (np.asarray(cl)[..., 3] > 128)
        if prev_sil is not None:
            iou = (sil & prev_sil).sum() / max(1, (sil | prev_sil).sum())
            if iou < 0.35:
                why.append(f'silhouette jump (IoU {iou:.2f}); add a breakdown or regenerate')
        prev_sil = sil
        out = os.path.join(shot, 'clean', os.path.basename(f['file']))
        cl.save(out)
        rep.append({'i': f['i'], 'label': f['label'], 'palette': round(sim, 3), 'scale': round(s, 3), 'reg': 'features' if M is not None else 'bbox', 'inliers': nin, 'ok': not why, 'why': why})
        if why:
            regen.append({'i': f['i'], 'why': '; '.join(why)})
    if rep:                                          # outfit drift: a frame far below the shot's typical match
        med = float(np.median([r['palette'] for r in rep]))
        for r in rep:
            if r['palette'] < med - pal_drop:
                w = f"colours drift vs other frames ({r['palette']:.2f} < median {med:.2f} - {pal_drop})"
                r['why'].append(w); r['ok'] = False
                regen.append({'i': r['i'], 'why': w})
    n_ok = sum(r['ok'] for r in rep)
    res = {'drawings': len(doc['frames']), 'ok': n_ok, 'regen': regen,
           'pass': not regen and len(doc['frames']) >= 8 or (not regen and doc.get('loop') and len(doc['frames']) >= 6),
           'frames': rep}
    json.dump(res, open(os.path.join(shot, 'check.json'), 'w'), indent=1)
    return res


# ---------- playback ----------

class Flipbook:
    """Plays a checked shot from its timing chart. at(t) -> PIL RGBA (registered canvas)."""

    def __init__(self, shot, loop=None, speed=1.0, tween_missing=False):
        self.shot = shot
        self.doc = json.load(open(os.path.join(shot, 'flipbook.json')))
        self.loop = self.doc.get('loop') if loop is None else loop
        self.speed = speed
        self.frames = [f for f in self.doc['frames']]
        self.ims = [Image.open(os.path.join(shot, 'clean', os.path.basename(f['file']))).convert('RGBA') for f in self.frames]
        self.starts, acc = [], 0
        for f in self.frames:
            self.starts.append(acc); acc += f['hold']
        self.total = acc  # in 24 fps frames
        self.tween_missing = tween_missing
        # moving holds: a second drawing of the same pose (weight shift / head tilt) swapped in on long holds
        self.mh = {}
        for i, f in enumerate(self.frames):
            q = os.path.join(shot, 'clean', os.path.basename(f.get('mh_file', '')))
            if f.get('mh_file') and os.path.exists(q):
                self.mh[i] = Image.open(q).convert('RGBA')

    @property
    def duration(self):
        return self.total / FPS / self.speed

    def index(self, t):
        k = int(t * FPS * self.speed)
        k = k % self.total if self.loop else min(k, self.total - 1)
        i = max(j for j, s in enumerate(self.starts) if s <= k)
        return i

    def _mh_on(self, t, i):
        if i not in self.mh:
            return False
        k = int(t * FPS * self.speed); k = k % self.total if self.loop else min(k, self.total - 1)
        return ((k - self.starts[i]) // MH_SWAP) % 2 == 1

    def at(self, t):
        i = self.index(t)
        return self.mh[i] if self._mh_on(t, i) else self.ims[i]

    def drawing_id(self, t):
        i = self.index(t)
        return f"fb:{os.path.basename(self.shot)}:{self.frames[i]['label']}" + (':mh' if self._mh_on(t, i) else '')


# ---------- talking flipbook: lip-sync mouths on drawn poses ----------

def face_anchors(shot, mouth_xy, eyes_xy=None, ref=0, box=140, search=220, min_score=0.55):
    """Find the mouth (and eyes) in every clean drawing by template-matching a patch from drawing `ref`.
    mouth_xy/eyes_xy are CANVAS px in that drawing. Writes <shot>/face.json; drawings below min_score
    (head turned away, face hidden) keep their own drawn mouth and are listed under 'skip'."""
    d = json.load(open(os.path.join(shot, 'flipbook.json')))
    ld = lambda f: np.asarray(Image.open(os.path.join(shot, 'clean', os.path.basename(f['file']))).convert('RGBA'))
    def gray(a):
        g = cv2.cvtColor(a[..., :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
        return np.where(a[..., 3] > 128, g, 255.0).astype(np.float32)
    r = gray(ld(d['frames'][ref])); hb = box // 2
    pts = {'mouth': mouth_xy, 'eyes': eyes_xy}
    out = {'ref': ref, 'drawings': [], 'skip': []}
    for f in d['frames']:
        g = gray(ld(f)); row = {'label': f['label']}
        for k, xy in pts.items():
            if xy is None:
                continue
            x, y = int(xy[0]), int(xy[1])
            tpl = r[max(0, y - hb):y + hb, max(0, x - hb):x + hb]
            x0, y0 = max(0, x - hb - search), max(0, y - hb - search)
            win = g[y0:y + hb + search, x0:x + hb + search]
            if win.shape[0] < tpl.shape[0] or win.shape[1] < tpl.shape[1]:
                row[k] = None; continue
            res = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED); _, sc, _, loc = cv2.minMaxLoc(res)
            row[k] = [x0 + loc[0] + (x - max(0, x - hb)), y0 + loc[1] + (y - max(0, y - hb))] if sc >= min_score else None
            row[k + '_score'] = round(float(sc), 3)
        if row.get('mouth') is None:
            out['skip'].append(f['label'])
        out['drawings'].append(row)
    json.dump(out, open(os.path.join(shot, 'face.json'), 'w'), indent=1)
    return out


class TalkingFlipbook(Flipbook):
    """Flipbook + acting.Face/PhonemeFace: the body acts with drawn poses, the mouth follows the VO.
    face: an acting.Face (mouth patches drawn at the model's scale; mouth_scale rescales them)."""

    def __init__(self, shot, face, mouth_scale=1.0, **kw):
        super().__init__(shot, **kw)
        p = os.path.join(shot, 'face.json')
        if not os.path.exists(p):
            raise FileNotFoundError('run face_anchors(shot, mouth_xy) first')
        self.anc = json.load(open(p))['drawings']; self.face = face; self.ms = mouth_scale

    def at(self, t):
        i = self.index(t); im = super().at(t).copy(); a = self.anc[i]
        if a.get('mouth'):
            self.face.draw(im, t, a['mouth'], a.get('eyes'), scale=self.ms)
        return im

    def viseme(self, t):
        return self.face.viseme(t) if self.anc[self.index(t)].get('mouth') else None


# ---------- long holds -> moving holds ----------
MH_SWAP = 18      # 24 fps frames: swap to the moving-hold drawing every 0.75 s, so no drawing shows > 1.5 s

def moving_holds(shot, max_hold=1.5):
    """For every drawing held longer than max_hold s, add an 'mh' drawing prompt (same pose, one tiny acting change)
    to flipbook.json. Generate raw/<i>_<label>_mh.png as an EDIT of that drawing, run check, and Flipbook swaps it in."""
    pth = os.path.join(shot, 'flipbook.json'); d = json.load(open(pth)); added = []
    for f in d['frames']:
        if f['hold'] / FPS > max_hold and not f.get('mh_file'):
            f['mh_file'] = f['file'].replace('.png', '_mh.png')
            f['mh_prompt'] = (f"{STYLE} Character: {d.get('character', '')}. EXACTLY the same drawing as the reference, same size and "
                              "feet position; change ONE small thing only: weight shifts to one leg, head tilts a little, eyebrows lift.")
            f['mh_refs'] = [f['file']]; added.append(f['label'])
    json.dump(d, open(pth, 'w'), indent=1)
    return added


# ---------- walk: stride lock (no ice skating) ----------

def _feet(alpha, foot_frac=0.13):
    """Shoe blobs in the bottom foot_frac of the figure -> [(x_contact, y_low)]. Thin ground lines are opened away."""
    m = (alpha > 128).astype(np.uint8)
    ys = np.nonzero(m.any(1))[0]
    if len(ys) == 0:
        return []
    top, bot = ys.min(), ys.max(); y0 = int(bot - (bot - top) * foot_frac)
    reg = cv2.morphologyEx(m[y0:bot + 1].copy(), cv2.MORPH_OPEN, np.ones((7, 1), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(reg)
    out = []
    for k in range(1, n):
        if st[k, 4] < 150:
            continue
        yy, xx = np.nonzero(lab == k); low = yy.max()
        out.append((float(xx[yy >= low - 6].mean()), int(y0 + low)))
    return sorted(out)


def stride_chart(shot, facing='left', smooth=0.0):
    """Measure how far the PLANTED shoe slides back between drawings of an in-place walk and return the body
    travel per drawing that cancels it, so the planted foot stays put on screen. Writes <shot>/stride.json.
    Rule: the stance foot only ever moves backward; at a contact drawing the old stance foot is the rear shoe
    and the new stance foot is the front shoe. smooth blends with an even stride (0 = raw measurement)."""
    d = json.load(open(os.path.join(shot, 'flipbook.json')))
    fr = d['frames']
    F = [_feet(np.asarray(Image.open(os.path.join(shot, 'clean', os.path.basename(f['file']))).convert('RGBA'))[..., 3]) for f in fr]
    back = 1 if facing == 'left' else -1              # in-place, the planted foot drifts +x when facing left
    front = min if facing == 'left' else max
    rear = max if facing == 'left' else min
    n = len(F); inc, dy, notes = [], [], []
    xs0 = [x for x, _ in F[0]] or [0.0]
    stance = front(xs0) if 'contact' in fr[0]['label'] else xs0[0]
    for i in range(n):
        j = (i + 1) % n
        fi = F[i] or [(stance, 0)]; fj = F[j] or fi
        si = min(fi, key=lambda p: abs(p[0] - stance))
        if 'contact' in fr[j]['label'] and len(fj) > 1:
            sj = rear(fj, key=lambda p: p[0])
        else:
            moved = [p for p in fj if back * (p[0] - si[0]) >= -4]
            sj = min(moved or fj, key=lambda p: abs(p[0] - si[0]))
        inc.append(back * (sj[0] - si[0])); dy.append(sj[1] - si[1])
        if not F[j] or len(F[j]) == 0:
            notes.append(f'{fr[j]["label"]}: no shoe found, used previous')
        stance = front(fj, key=lambda p: p[0])[0] if 'contact' in fr[j]['label'] else sj[0]
    inc = [max(0.0, v) for v in inc]
    even = sum(inc) / n
    inc = [round((1 - smooth) * v + smooth * even, 2) for v in inc]
    ground = max(y for f in F for _, y in f) if any(F) else 0
    lift = [round(ground - (max(y for _, y in f) if f else ground), 2) for f in F]   # push drawing down onto the ground
    out = {'facing': facing, 'travel_per_drawing': inc, 'stride_px': round(sum(inc), 1), 'ground_drop': lift,
           'canvas': list(Image.open(os.path.join(shot, 'clean', os.path.basename(fr[0]['file']))).size), 'notes': notes}
    json.dump(out, open(os.path.join(shot, 'stride.json'), 'w'), indent=1)
    return out


class FlipWalk:
    """Plays a checked walk flipbook and moves the body by the measured stride, drawing by drawing, so the
    planted shoe never slides. at(t) -> (rgba, dx, dy) in CANVAS px from the start position (scale dx/dy by the
    same factor you scale the drawing). Distance is whole drawings, so stop on the drawing where you want."""

    def __init__(self, shot, speed=1.0):
        self.fb = Flipbook(shot, loop=True, speed=speed)
        p = os.path.join(shot, 'stride.json')
        self.st = json.load(open(p)) if os.path.exists(p) else stride_chart(shot)
        self.sgn = -1 if self.st['facing'] == 'left' else 1

    def at(self, t):
        fb = self.fb; k = int(t * FPS * fb.speed); n = len(fb.frames)
        cyc, kk = divmod(k, fb.total)
        i = fb.index(t)
        x = cyc * sum(self.st['travel_per_drawing']) + sum(self.st['travel_per_drawing'][:i])
        return fb.ims[i], self.sgn * x, self.st['ground_drop'][i]

    def drawing_id(self, t):
        return self.fb.drawing_id(t)

    def time_to_cover(self, px_canvas):
        per_s = self.st['stride_px'] / (self.fb.total / FPS / self.fb.speed)
        return px_canvas / per_s


def preview(shot, out, bg=None, size=(1920, 1080), seconds=None):
    fb = Flipbook(shot)
    W, H = size
    back = Image.open(bg).convert('RGBA').resize(size) if bg else Image.new('RGBA', size, (235, 240, 245, 255))
    dur = seconds or fb.duration
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                          '-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', out], stdin=subprocess.PIPE)
    for k in range(int(dur * FPS)):
        fr = back.copy(); ch = fb.at(k / FPS)
        s = H * 0.82 / ch.height
        ch = ch.resize((int(ch.width * s), int(ch.height * s)), Image.LANCZOS)
        fr.alpha_composite(ch, ((W - ch.width) // 2, H - ch.height - 40))
        p.stdin.write(fr.convert('RGB').tobytes())
    p.stdin.close(); p.wait()
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('plan'); a.add_argument('--char', required=True); a.add_argument('--action', choices=sorted(ACTIONS), required=True); a.add_argument('--out', required=True)
    c = sp.add_parser('check'); c.add_argument('shot')
    h = sp.add_parser('holds'); h.add_argument('shot'); h.add_argument('--max-hold', type=float, default=1.5)
    w = sp.add_parser('stride'); w.add_argument('shot'); w.add_argument('--facing', default='left', choices=['left', 'right'])
    v = sp.add_parser('preview'); v.add_argument('shot'); v.add_argument('out'); v.add_argument('--bg')
    g = ap.parse_args()
    if g.cmd == 'plan':
        d = plan(g.char, g.action, g.out)
        print(f"{len(d['frames'])} drawings planned -> {g.out}/flipbook.json; generate model.png first, then each raw/ frame as an EDIT of model.png + previous frame")
    elif g.cmd == 'check':
        r = check(g.shot)
        for x in r['regen']:
            print(f"REGEN frame {x['i']}: {x['why']}")
        print('FLIPBOOK CHECK ' + ('PASS' if r['pass'] else 'FAIL') + f" ({r['ok']}/{r['drawings']} drawings ok)")
        sys.exit(0 if r['pass'] else 1)
    elif g.cmd == 'holds':
        a = moving_holds(g.shot, g.max_hold)
        print(('moving-hold drawings to generate for: ' + ', '.join(a)) if a else 'no hold longer than %.1f s' % g.max_hold)
    elif g.cmd == 'stride':
        r = stride_chart(g.shot, g.facing)
        print(f"stride {r['stride_px']} px per cycle, per drawing {r['travel_per_drawing']}" + (f"; notes: {r['notes']}" if r['notes'] else ''))
    else:
        print(preview(g.shot, g.out, g.bg))
