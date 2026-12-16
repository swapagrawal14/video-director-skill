"""PS2 cutscene kit: comedy skits that look like a 2003 PlayStation 2 pre-rendered cutscene (docs/PS2_SKIT.md).

Raster only (no SVG, no 3D engine, no image-to-video model). Each shot is a few image-model stills of the same
framing (key a = talking, b/c = the one small action), animated here as a pure function of t:

  jaw_flap      the PS2 lip flap: the chin is cut out under the mouth line and dropped by the mouth opening, a dark
                mouth (with a teeth strip when wide) shows in the gap. Exaggerated on purpose, like a jaw bone.
  blink         eyelids painted from the sampled skin tone + a lash line, for 2-3 frames.
  plate_life    DEFAULT acting (Rigpop Talk method, docs/CHARACTERS.md): jaw flap + blink are painted into the still
                first, then the WHOLE still gets one smooth sub-pixel transform per frame (breathe, slow sway,
                loudness lift, tiny settle pop on a swap). The face can never slide against the head.
  host overlay  scene "host": {"pack": "hosts/dentist", "x": .72, "y": 1.0, "h": .62} draws a host pack with
                hosts/talker.Talker on top of the still (the still is then a background: no jaw flap on it).
  stiff_head    LEGACY (acting="legacy"): head bobs on twos and tilts that SNAP every beat; head_move moves the
                head box only (feathered). It shakes and can double the neck edge, so it is off by default.
  ps2_finish    the look: compose at low internal res, soft bloom, muted/slightly desaturated grade, mild glossy
                highlights, light vignette, then nearest+bilinear upscale for slight edge aliasing.
  boxed_43      optional 4:3 picture inside 9:16 with a blurred fill.
  render_skit   the whole skit from project.json + timing.json (scripts/ps2_skit.py plan / sync): hard cut on every
                line, one acting.Gesture (keys a -> b -> c) per shot landed on its action word via acting.speech_beats,
                visemes from Cartesia phonemes (acting.PhonemeFace) or the VO envelope (acting.Face), blinks,
                acting.MotionLog -> motion.json for scripts/motion_qa.py --check. Writes video_only.mp4.

    import sys; sys.path.insert(0, 'motion2d')
    from ps2 import render_skit
    render_skit('projects/my-skit')                         # -> projects/my-skit/video_only.mp4 + motion.json
    render_skit('projects/my-skit', stills_at=[1.0, 7.5])   # storyboard PNGs in shots/ (no video)

Credit: Dr. Swapnil Agrawal.
"""
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import cv2
from acting import Face, Gesture, MotionLog, PhonemeFace, acting_track, speech_beats

_HOSTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'hosts')
if _HOSTS not in sys.path: sys.path.append(_HOSTS)
from talker import GestureTrack, Talker  # noqa: E402

ACTING = 'talker'          # default acting for every shot; 'legacy' = Gesture keys on twos + stiff head snaps

# whole-plate life (Rigpop Talk drawChar amounts, halved: the still is the whole frame)
PLATE_LIFE = dict(overscan=1.02, breathe=0.003, sway_deg=0.25, talk_rot_deg=0.4, talk_scale=0.008,
                  lift=0.002, talk_lift=0.004, settle=0.1, pop=0.012)

# ---------------------------------------------------------------- look
LOOK = dict(internal_scale=0.5,   # compose at half the output size (540x960 for 1080x1920), upscale x2
            alias=0.55,           # 0 = smooth bilinear upscale, 1 = hard nearest-neighbour stair steps
            bloom=0.35, bloom_threshold=0.70, bloom_radius=0.012,   # radius as a fraction of the frame height
            saturation=0.80, contrast=0.92, lift=0.035,             # muted, slightly desaturated, soft blacks
            warm_highlights=0.03, cool_shadows=0.02,
            gloss=0.16, vignette=0.18)

# viseme -> how far the jaw drops (0..1). Exaggerated on purpose: PS2 mouths flap open on every syllable.
OPEN = {'rest': 0.0, 'm': 0.0, 'f': 0.22, 'e': 0.55, 'o': 0.80, 'a': 1.0}

# anchors are fractions of the still (resolution independent); the image prompt asks for the face in the upper
# middle third, so these defaults land near it. Measure each still with `ps2_skit.py anchors` and store the real ones.
DEFAULT_ANCHORS = dict(mouth=[0.50, 0.405], mouth_w=0.075, eyes=[0.50, 0.335], eye_dx=0.045, eye_w=0.042,
                       head=[0.33, 0.18, 0.67, 0.47])


def _np(im):
    return np.asarray(im.convert('RGB')).astype(np.float32) / 255.0


def _img(a):
    return Image.fromarray(np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8), 'RGB')


def ps2_grade(im, look=None):
    """Colour part of the look at the current size: bloom, muted grade, gloss, vignette. RGB in, RGB out."""
    L = dict(LOOK, **(look or {}))
    a = _np(im); h, w = a.shape[:2]
    lum = a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    if L['bloom'] > 0:
        bright = np.clip((lum - L['bloom_threshold']) / max(1e-3, 1 - L['bloom_threshold']), 0, 1)[..., None] * a
        r = max(1.0, L['bloom_radius'] * h)
        glow = _np(_img(bright).filter(ImageFilter.GaussianBlur(r))) + _np(_img(bright).filter(ImageFilter.GaussianBlur(r * 2.5))) * 0.6
        a = 1 - (1 - a) * (1 - np.clip(glow * L['bloom'], 0, 1))          # screen blend
        lum = a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    a = lum[..., None] + (a - lum[..., None]) * L['saturation']
    sh = ((1 - lum) ** 2)[..., None]; hi = (lum ** 2)[..., None]
    a = a + hi * np.array([L['warm_highlights'], L['warm_highlights'] * 0.5, -L['warm_highlights'] * 0.6], np.float32) \
          + sh * np.array([-L['cool_shadows'] * 0.5, L['cool_shadows'] * 0.6, L['cool_shadows']], np.float32)
    a = 0.5 + (a - 0.5) * L['contrast']
    a = L['lift'] + a * (1 - L['lift'])
    if L['gloss'] > 0:                                                      # mild glossy (specular) highlights
        g = np.clip((lum - 0.68) / 0.32, 0, 1) ** 1.5
        a = a + (L['gloss'] * g)[..., None] * (1 - a)
    if L['vignette'] > 0:
        yy, xx = np.mgrid[0:h, 0:w]
        rr = np.sqrt(((xx - w / 2) / w) ** 2 + ((yy - h / 2) / h) ** 2)
        a = a * (1 - L['vignette'] * np.clip(rr * 1.5, 0, 1) ** 2)[..., None]
    return _img(np.clip(a, 0, 1))


def ps2_upscale(im, size, alias=None):
    """Low-res composition -> output size: a blend of nearest (stair-step edges) and bilinear (soft FMV)."""
    alias = LOOK['alias'] if alias is None else alias
    near = im.resize(size, Image.NEAREST)
    if alias >= 1: return near
    smooth = im.resize(size, Image.BILINEAR)
    return Image.blend(smooth, near, alias) if alias > 0 else smooth


def ps2_finish(im, size, look=None):
    """The whole PS2 look on one composed frame: grade at its (low) internal size, then upscale with slight
    aliasing. im is the frame composed at internal res; size is the output (w, h). RGB out."""
    L = dict(LOOK, **(look or {}))
    return ps2_upscale(ps2_grade(im.convert('RGB'), L), size, L['alias'])


def boxed_43(im, size, dim=0.30, blur=0.03):
    """A 4:3 (or any) picture fitted to the output width and centred over a blurred, darkened cover-fill of itself:
    the 'PS2 frame inside a 9:16 Short' option."""
    W, H = size
    fg = im.resize((W, round(W * im.height / im.width)), Image.BILINEAR)
    s = max(W / im.width, H / im.height)
    bg = im.resize((math.ceil(im.width * s), math.ceil(im.height * s)), Image.BILINEAR)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    bg = bg.filter(ImageFilter.GaussianBlur(max(2, blur * H)))
    bg = Image.blend(bg.convert('RGB'), Image.new('RGB', size, (0, 0, 0)), dim)
    bg.paste(fg.convert('RGB'), (0, (H - fg.height) // 2))
    return bg


def cover(im, size):
    """Scale + centre-crop a still to exactly size (no letterbox)."""
    W, H = size; s = max(W / im.width, H / im.height)
    r = im.resize((max(W, round(im.width * s)), max(H, round(im.height * s))), Image.BILINEAR)
    x, y = (r.width - W) // 2, (r.height - H) // 2
    return r.crop((x, y, x + W, y + H))


# ---------------------------------------------------------------- face + head
def _px(anc, size):
    """fractional anchors -> pixel anchors for a frame of size (w, h)."""
    w, h = size; A = dict(DEFAULT_ANCHORS, **(anc or {}))
    return dict(mouth=(A['mouth'][0] * w, A['mouth'][1] * h), mouth_w=A['mouth_w'] * w,
                eyes=(A['eyes'][0] * w, A['eyes'][1] * h), eye_dx=A['eye_dx'] * w, eye_w=A['eye_w'] * w,
                head=(A['head'][0] * w, A['head'][1] * h, A['head'][2] * w, A['head'][3] * h))


def _soft_ellipse(size, box, feather):
    m = Image.new('L', size, 0); ImageDraw.Draw(m).ellipse(box, fill=255)
    return m.filter(ImageFilter.GaussianBlur(feather)) if feather > 0 else m


def jaw_flap(im, mouth_xy, mouth_w, amount, inner=(46, 16, 18), teeth=(232, 226, 210)):
    """PS2 lip flap on a raster face. amount 0..1 (OPEN[viseme]). The chin under the mouth line drops by up to
    0.42 * mouth_w and a dark mouth opens in the gap. Returns a new RGBA image; amount <= 0 returns a copy."""
    im = im.convert('RGBA'); out = im.copy()
    if amount <= 0 or mouth_w < 4: return out
    mx, my = mouth_xy; mw = mouth_w
    drop = max(1, int(round(amount * 0.42 * mw)))
    x0, y0 = int(mx - 0.95 * mw), int(my - 0.02 * mw)
    x1, y1 = int(mx + 0.95 * mw), int(my + 1.35 * mw)
    x0, y0 = max(0, x0), max(0, y0); x1, y1 = min(im.width, x1), min(im.height, y1)
    if x1 - x0 < 4 or y1 - y0 < 4: return out
    jaw = im.crop((x0, y0, x1, y1)); bw, bh = jaw.size
    # chin mask: lower half of an ellipse whose top edge is the mouth line, feathered
    mask = Image.new('L', (bw, bh), 0)
    ImageDraw.Draw(mask).ellipse((int(bw * 0.06), -bh, int(bw * 0.94), int(bh * 0.92)), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(max(1, mw * 0.06)))
    out.paste(jaw, (x0, y0 + drop), mask)
    # mouth interior in the gap (+ upper teeth strip when wide open)
    lay = Image.new('RGBA', im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    hw = mw * (0.34 + 0.12 * amount)
    d.ellipse((mx - hw, my - drop * 0.15, mx + hw, my + drop * 1.05), fill=inner + (255,))
    if amount > 0.45:
        d.rectangle((mx - hw * 0.62, my - drop * 0.05, mx + hw * 0.62, my + drop * 0.22), fill=teeth + (235,))
    lay = lay.filter(ImageFilter.GaussianBlur(max(0.6, mw * 0.025)))
    out.alpha_composite(lay)
    return out


def blink(im, eyes_xy, eye_dx, eye_w, amount=1.0):
    """Close both eyes: lids filled with the skin tone sampled just above each eye, plus a dark lash line."""
    im = im.convert('RGBA'); out = im.copy()
    if amount <= 0 or eye_w < 3: return out
    a = np.asarray(im.convert('RGB'))
    lay = Image.new('RGBA', im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    ex, ey = eyes_xy
    for cx in (ex - eye_dx, ex + eye_dx):
        sx0, sx1 = int(max(0, cx - eye_w * 0.4)), int(min(im.width, cx + eye_w * 0.4))
        sy0, sy1 = int(max(0, ey - eye_w * 1.05)), int(max(1, ey - eye_w * 0.65))
        patch = a[sy0:sy1, sx0:sx1].reshape(-1, 3)
        skin = tuple(int(v) for v in (np.median(patch, 0) if len(patch) else (200, 160, 130)))
        hh = eye_w * 0.36 * amount
        d.ellipse((cx - eye_w * 0.62, ey - hh * 1.4, cx + eye_w * 0.62, ey + hh), fill=skin + (255,))
        d.line((cx - eye_w * 0.55, ey + hh * 0.55, cx + eye_w * 0.55, ey + hh * 0.55),
               fill=(40, 26, 22, 230), width=max(1, int(eye_w * 0.09)))
    out.alpha_composite(lay.filter(ImageFilter.GaussianBlur(max(0.5, eye_w * 0.05))))
    return out


def stiff_head(t, level=0.0, seed=0, beat=0.75, tilt=2.2, bob=0.010):
    """(dy_frac, rot_deg): a tiny bob with the voice loudness (level 0..1) on twos, and a tilt that SNAPS to a new
    small angle every `beat` s (2-frame ease) and holds: the stiff PS2 head. dy is a fraction of the frame height."""
    k = int(t / beat); u = t / beat - k
    def ang(i):
        r = np.random.default_rng(abs(seed * 7919 + i + 1000)).uniform(-1, 1)
        return tilt * (0.35 + 0.65 * abs(r)) * (1 if r >= 0 else -1)
    snap = min(1.0, u * beat / (2 / 24))                       # reach the new angle in 2 frames
    rot = ang(k - 1) + (ang(k) - ang(k - 1)) * snap
    tq = int(t * 12) / 12
    dy = -bob * level * (0.6 + 0.4 * abs(math.sin(tq * 9.0)))
    return dy, rot


def plate_life(im, t, level=0.0, since=10.0, phase=0.0, life=None):
    """One smooth sub-pixel transform of the WHOLE still (already carrying its jaw flap + blink): breathe, slow sway
    and a loudness lift about the bottom centre, a tiny squash pop for `settle` s after a pose swap. Continuous in t
    (no twos, no random jitter). Overscan + edge replicate so no border ever shows."""
    L = dict(PLATE_LIFE, **(life or {}))
    a = np.asarray(im.convert('RGBA')); h, w = a.shape[:2]; tp = t + phase
    sc = L['overscan'] * (1 + math.sin(tp * 2.1) * L['breathe'] + level * L['talk_scale'])
    rot = math.radians(math.sin(tp * 1.3) * L['sway_deg'] + math.sin(tp * 7.3) * level * L['talk_rot_deg'])
    lift = (math.sin(tp * 1.7) * L['lift'] + level * L['talk_lift']) * h
    sx = sy = 1.0
    if L['settle'] > 0 and 0 <= since < L['settle']:
        e = (1 - since / L['settle']) ** 2; sy += L['pop'] * e; sx -= L['pop'] * 0.5 * e
    c, s_ = math.cos(rot), math.sin(rot)
    A = np.array([[c * sc * sx, -s_ * sc * sy], [s_ * sc * sx, c * sc * sy]])
    piv = np.array([w / 2, h]); T = piv - np.array([0, lift]) - A @ piv
    M = np.hstack([A, T[:, None]])
    out = cv2.warpAffine(a, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return Image.fromarray(out, 'RGBA')


def head_move(im, head_box, dy_px, rot_deg):
    """Move only the head box: rotate about its bottom centre (the neck) and shift by dy_px, feathered edges."""
    if abs(dy_px) < 0.25 and abs(rot_deg) < 0.05: return im.copy()
    im = im.convert('RGBA'); x0, y0, x1, y1 = [int(v) for v in head_box]
    x0, y0 = max(0, x0), max(0, y0); x1, y1 = min(im.width, x1), min(im.height, y1)
    if x1 - x0 < 6 or y1 - y0 < 6: return im.copy()
    pad = int(0.08 * (x1 - x0))
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(im.width, x1 + pad), min(im.height, y1 + pad)
    crop = im.crop((X0, Y0, X1, Y1))
    piv = ((x0 + x1) / 2 - X0, y1 - Y0)
    moved = crop.rotate(rot_deg, resample=Image.BICUBIC, center=piv, translate=(0, dy_px))
    base = crop.copy(); base.alpha_composite(moved); moved = base     # rotated corners are transparent: never paste them as black
    bw, bh = crop.size
    mask = _soft_ellipse((bw, bh), (pad * 0.5, pad * 0.5, bw - pad * 0.5, bh + pad), max(1, pad * 0.5))
    out = im.copy(); out.paste(moved, (X0, Y0), mask)
    return out


# ---------------------------------------------------------------- audio helpers
def wav_mono(path, sr=16000):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def _load_json(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------- placeholder plate (animatic only)
def placeholder_still(size, label, key='a', tint=(120, 128, 140)):
    """Grey plate with a simple face where DEFAULT_ANCHORS expect one: for an animatic / timing check before the
    image-model stills exist. Never ship it (the doc and render_skit say so)."""
    W, H = size; im = Image.new('RGBA', size, tint + (255,)); d = ImageDraw.Draw(im)
    A = _px({}, size); mx, my = A['mouth']; ex, ey = A['eyes']
    hx0, hy0, hx1, hy1 = A['head']
    d.rectangle((0, int(H * 0.62), W, H), fill=(92, 98, 108, 255))
    d.ellipse((hx0 + 0.08 * (hx1 - hx0), hy0, hx1 - 0.08 * (hx1 - hx0), hy1), fill=(214, 168, 136, 255))
    for cx in (ex - A['eye_dx'], ex + A['eye_dx']):
        d.ellipse((cx - A['eye_w'] * 0.3, ey - A['eye_w'] * 0.3, cx + A['eye_w'] * 0.3, ey + A['eye_w'] * 0.3), fill=(30, 26, 24, 255))
    d.line((mx - A['mouth_w'] * 0.4, my, mx + A['mouth_w'] * 0.4, my), fill=(90, 40, 40, 255), width=max(2, W // 160))
    shift = {'a': 0, 'b': -0.04, 'c': -0.08}.get(key, 0) * W                 # the 'action' arm rises a little per key
    d.rectangle((W * 0.70 + shift, H * 0.50 + shift * 2, W * 0.80 + shift, H * 0.66), fill=(214, 168, 136, 255))
    d.text((W * 0.05, H * 0.05), f'{label} [{key}] PLACEHOLDER', fill=(255, 255, 255, 255))
    return im


# ---------------------------------------------------------------- the skit
class Shot:
    """One line of the skit: stills (keys), anchors, voice timing, gesture track, face."""

    def __init__(self, proj, i, scene, ts, frame_size, placeholder=False, acting=None, fps=24):
        self.i, self.sc, self.ts = i, scene, ts
        self.mode = scene.get('acting') or acting or ACTING
        self.info = {}
        self.n = scene.get('shot', i + 1); self.who = scene.get('speaker') or scene.get('character') or f'char{i}'
        self.size = frame_size
        keys = scene.get('stills') or [f'stills/shot{self.n:02d}_{k}.png' for k in 'abc']
        self.keys = keys
        self.ims = {}
        for k, rel in zip('abcdefgh', keys):
            p = os.path.join(proj, rel)
            if os.path.exists(p): self.ims[rel] = cover(Image.open(p).convert('RGBA'), frame_size)
            elif placeholder: self.ims[rel] = placeholder_still(frame_size, f'shot {self.n} {self.who}', k)
            else: raise FileNotFoundError(f'{p} missing: generate the shot stills (prompts/{os.path.basename(rel)[:-4]}.txt) '
                                          'or render an animatic with placeholder=True')
        anc = (_load_json(os.path.join(proj, 'anchors.json'), {}) or {}).get(f'{self.n:02d}') or scene.get('anchors') or {}
        self.A = _px(anc, frame_size)
        # voice: phonemes (Cartesia --timestamps) > loudness envelope (any wav) > words
        base = os.path.join(proj, 'vo', f's{i:02d}')
        self.vo_t0 = ts['t'] + ts['off']; self.vo_d = ts['vo']
        phon = _load_json(base + '.phon.json')
        words = _load_json(base + '.words.json', []) or []
        self.words = [dict(w, start=float(w.get('start', w.get('s', 0))) + self.vo_t0, end=float(w.get('end', w.get('e', 0))) + self.vo_t0,
                           w=w.get('word', w.get('w', ''))) for w in words]
        env = None; self.vo_pcm = None
        if os.path.exists(base + '.wav') and ts['vo']:
            try: self.vo_pcm = wav_mono(base + '.wav'); env = Face.envelope(self.vo_pcm, 16000, fps=100)
            except (subprocess.CalledProcessError, ValueError): env = None
        self.env = env
        if phon: self.face = PhonemeFace({}, [dict(p, start=p['start'] + self.vo_t0, end=p['end'] + self.vo_t0) for p in phon], seed=i)
        elif env is not None: self.face = Face({}, env=env, seed=i)
        else: self.face = Face({}, words=[{'w': w['w'], 's': w['start'], 'e': w['end']} for w in self.words], seed=i)
        self.face_local = phon is None and env is not None                    # envelope is indexed by VO-local time
        rest = keys[0]
        self.gt = None; self.host = None
        hs = scene.get('host')
        if hs and self.mode != 'legacy':                       # a host pack acts on top of the still (background)
            pk = hs['pack'] if os.path.isabs(hs['pack']) else next((p for p in (os.path.join(proj, hs['pack']),
                 os.path.join(os.path.dirname(_HOSTS), hs['pack'])) if os.path.isdir(p)), hs['pack'])
            spk = [(self.vo_t0, self.vo_t0 + self.vo_d)] if self.vo_d else []
            pw = json.load(open(os.path.join(pk, 'pack.json')))
            ph0 = Image.open(os.path.join(pk, next(iter(pw['poses'].values())))).height
            ph_abs = [dict(p, start=p['start'] + self.vo_t0, end=p['end'] + self.vo_t0) for p in phon] if phon else None
            self.host = Talker(pk, scale=float(hs.get('h', 0.62)) * frame_size[1] / ph0, words=self.words or None, phonemes=ph_abs,
                               audio=self.vo_pcm, audio_sr=16000, audio_t0=self.vo_t0, fps=fps,
                               env=None, speech=spk, seed=11 + i, end=ts['t'] + ts['d'] + 1, force=None)
            self.host_xy = (float(hs.get('x', 0.72)) * frame_size[0], float(hs.get('y', 1.0)) * frame_size[1])
            self.track = lambda t: (self.host.pose_at(t)[0], 0.0, None)
        elif self.mode != 'legacy':
            # Rigpop Talk: base -> pose -> base hard swap, landed on the action word, held 1.1-2.2 s, no mid key
            pose = keys[-1] if len(keys) >= 2 else None
            if pose and pose != rest:
                on = (scene.get('on') or '').strip()
                hit = [w['start'] for w in self.words if on and on.lower() in w['w'].lower()]
                t_on = hit[0] if hit else self.vo_t0 + (self._word_time(on) if on else 0.35 * max(0.4, self.vo_d))
                self.gt = GestureTrack(self.words, [pose], rest, lexicon={pose: [on]} if on else {}, fallback={pose: 1.0},
                                       first=max(ts['t'], t_on - 0.12), intro_wave=False, seed=101 + i,
                                       speech=[(self.vo_t0, self.vo_t0 + max(self.vo_d, 0.4))], end=ts['t'] + ts['d'] + 0.5)
            self.track = (lambda t: (self.gt.at(t)[0], 0.0, None)) if self.gt else acting_track([(0.0, rest)])
        # LEGACY one small action per shot: keys a -> b -> c, landed on the action word (speech_beats) or at 35 % of the line
        elif len(keys) >= 3:
            g = Gesture(keys[:5], scene.get('action_times') or [2 / 12] * (len(keys[:5]) - 1))
            on = (scene.get('on') or '').strip()
            beats = speech_beats(self.words, {'act': g}, rest, lexicon={'act': [on]}, min_gap=1e9, lead=0.12, hold=1e6) if on and self.words else [(0.0, rest)]
            if len(beats) == 1:
                t_on = self.vo_t0 + (self._word_time(on) if on else 0.35 * max(0.4, self.vo_d))
                beats = [(0.0, rest), (max(ts['t'], t_on - 0.12), g)]
            beats = [b for b in beats if b[0] < 1e5]
            beats += self._emphasis(beats[1][0] + g.dur if len(beats) > 1 else None, keys, ts)
            self.track = acting_track(beats)
        else:
            self.track = acting_track([(0.0, rest)])

    def _emphasis(self, t_land, keys, ts, every=1.1, tail=0.35):
        """After the action lands, the held pose keeps jabbing on the stressed words: it snaps between the last two keys
        (c <-> b) on the next word start at least `every` s later, until `tail` s before the cut. PS2 cutscene acting
        (and the freeze / camera-only gates: a long line never sits on one drawing with only the jaw moving)."""
        if t_land is None: return []
        out, t, hold, te = [], t_land, len(keys[:5]) - 1, ts['t'] + ts['d'] - tail
        starts = sorted(w['start'] for w in self.words)
        while True:
            nxt = next((x for x in starts if x >= t + every), t + every)
            if nxt > te: break
            hold = hold - 1 if hold == len(keys[:5]) - 1 else hold + 1
            out.append((nxt, keys[hold])); t = nxt
        return out

    def _word_time(self, word):
        text = self.sc.get('vo') or self.sc.get('cap') or ''
        k = text.lower().find(word.lower())
        return self.vo_d * k / max(1, len(text)) if k >= 0 else 0.35 * self.vo_d

    def level(self, t):
        if self.env is None: return 0.0
        i = int((t - self.vo_t0) * 100)
        return float(self.env[i]) if 0 <= i < len(self.env) else 0.0

    def level(self, t, smooth=0.06):
        """voice loudness 0..1, averaged over +-smooth s so the life never jitters"""
        if self.env is None: return 0.0
        vals = []
        for k in range(-6, 7):
            i = int((t + k * smooth / 6 - self.vo_t0) * 100)
            vals.append(float(self.env[i]) if 0 <= i < len(self.env) else 0.0)
        return sum(vals) / len(vals)

    def frame(self, t):
        """RGBA at internal size for absolute time t; also returns (drawing, viseme, talking). self.info holds the
        MotionLog extras (host / life / bbox / face / swap)."""
        talking = self.vo_d > 0 and self.vo_t0 <= t <= self.vo_t0 + self.vo_d + 0.05
        if self.host is not None:
            bg = self.ims[self.keys[0]]
            info = self.host.draw(bg, t, *self.host_xy); im = info.pop('image')
            self.info = dict(host=True, life=True, bbox=info['bbox'], face=info['face'], swap=bool(info['swap']))
            return im, info['pose'], (info['viseme'] if info['talk'] else 'rest'), info['talk']
        drawing, _, _ = self.track(t)
        vis = (self.face.viseme(t - self.vo_t0) if self.face_local else self.face.viseme(t)) if talking else 'rest'
        im = self.ims[drawing]
        im = jaw_flap(im, self.A['mouth'], self.A['mouth_w'], OPEN.get(vis, 0.5))
        if self.face.blinking(t - self.ts['t'] + 0.3 * self.i):
            im = blink(im, self.A['eyes'], self.A['eye_dx'], self.A['eye_w'])
        if self.mode == 'legacy':
            dy, rot = stiff_head(t - self.ts['t'], self.level(t, 0), seed=self.i)
            im = head_move(im, self.A['head'], dy * self.size[1], rot)
            self.info = {}
        else:
            since = self.gt.at(t)[1] if self.gt else 10.0
            im = plate_life(im, t - self.ts['t'], self.level(t), since, phase=1.7 * self.i,
                            life=(self.sc.get('life') or None))
            self.info = dict(host=True, life=True, face=[round(self.A['mouth'][0], 2), round(self.A['mouth'][1], 2)],
                             swap=0 <= since < 0.5 / 24)
        return im, drawing, vis, talking


def _sizes(P):
    W, H = int(P.get('width', 1080)), int(P.get('height', 1920))
    ps = P.get('ps2', {}) or {}; s = float(ps.get('internal_scale', LOOK['internal_scale']))
    frame = ps.get('frame', '9:16')
    if frame == '4:3':
        iw = int(W * s); return (W, H), (iw, int(round(iw * 3 / 4))), frame
    return (W, H), (int(W * s), int(H * s)), frame


def render_skit(proj, out=None, fps=None, start=0, end=None, stills_at=None, placeholder=False, look=None, log=True, acting=None):
    """Render the skit. proj: dir with project.json (+ timing.json from build_timing.py, stills/, vo/, anchors.json).
    out: mp4 (default <proj>/video_only.mp4). stills_at: list of seconds -> PNGs in <proj>/shots/ instead of video.
    placeholder: grey plates for missing stills (animatic only, never deliver). Writes <proj>/motion.json."""
    P = json.load(open(os.path.join(proj, 'project.json'), encoding='utf-8'))
    T = json.load(open(os.path.join(proj, 'timing.json'), encoding='utf-8'))
    fps = fps or int(T.get('fps', P.get('fps', 24)))
    (W, H), isz, frame = _sizes(P)
    L = dict(LOOK, **(P.get('ps2', {}).get('look') or {}), **(look or {}))
    acting = acting or (P.get('ps2', {}) or {}).get('acting') or ACTING
    shots = [Shot(proj, i, s, ts, isz, placeholder, acting=acting, fps=fps) for i, (s, ts) in enumerate(zip(P['scenes'], T['scenes']))]
    starts = [ts['t'] for ts in T['scenes']]

    def at(t):
        i = max(0, int(np.searchsorted(starts, t + 1e-6, 'right')) - 1)        # hard cut: no transition, no gap
        im, dr, vis, talking = shots[i].frame(t)
        fr = ps2_finish(im, (W, int(W * 3 / 4)) if frame == '4:3' else (W, H), L)
        if frame == '4:3': fr = boxed_43(fr, (W, H))
        return i, fr, dr, vis, talking

    if stills_at:
        od = os.path.join(proj, 'shots'); os.makedirs(od, exist_ok=True); paths = []
        for t in stills_at:
            _, fr, *_ = at(float(t)); p = os.path.join(od, f'ps2_{float(t):07.2f}.png'); fr.save(p); paths.append(p)
        return paths
    out = out or os.path.join(proj, 'video_only.mp4')
    n_all = int(T.get('frames') or math.ceil(T['duration'] * fps))
    f0, f1 = int(start), int(end if end is not None else n_all)
    ml = MotionLog(fps)
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                           '-r', str(fps), '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
                           '-g', str(max(1, fps // 2)), out], stdin=subprocess.PIPE)
    try:
        for f in range(f0, f1):
            i, fr, dr, vis, talking = at(f / fps)
            ml.mark(f, shots[i].who, f'shot{shots[i].n:02d}:{os.path.basename(dr)}', 0, 0, vis if talking else None, talk=talking,
                    **shots[i].info)
            ff.stdin.write(fr.convert('RGB').tobytes())
    finally:
        ff.stdin.close(); ff.wait()
    if log: ml.save(os.path.join(proj, 'motion.json'))
    return out
