"""Talker: smooth talking characters, the Rigpop Talk method (github.com/swapagrawal14/rigpop-talk, drawChar + gestureStep).

Raster only (numpy / PIL / cv2, no SVG, no joints, no limb rig). A character is a pack of N full pose images (any
number) that share one painted face, plus mouth and blink patches (hosts/<name>/pack.json, hosts/README.md).

The rules that make it smooth (docs/CHARACTERS.md, "Talking characters"):
  1. ONE unit. Pose + mouth patch + blink patch are composited in the character's own canvas (precomposed and
     cached, every pose x mouth x blink combo), then the whole drawing gets ONE transform (translate / rotate /
     scale) through a single cv2.warpAffine with sub-pixel precision. Patches can never slide against the face.
  2. Continuous procedural life on the whole unit, every frame (not on twos, no random jitter): breathe (scale
     sine ~0.6 %), slow sway (~0.7 deg), plus a small rotation / scale / lift that follows the voice loudness.
  3. Gestures are hard swaps base -> pose -> base, picked by the spoken words (Hinglish + Hindi lexicon) with a
     seeded random fallback. Each pose is held 1.1-2.2 s, then a 1.2-3.6 s gap before the next one. No mid-key
     drawings, no forced weight-shift swaps to beat a hold gate. Optional 2-3 frame settle pop on the swap,
     applied to the whole unit.

    import sys; sys.path.insert(0, 'hosts')
    from talker import Talker
    host = Talker('hosts/dentist', scale=0.64, phonemes=PHON, words=WORDS, env=ENV)   # any viseme source
    info = host.draw(frame_rgb_uint8, t, x=1095, y=720)       # (x, y) = where the feet / bottom centre land
    host.mark(log, frame_index, 'host', info)                 # acting.MotionLog row for scripts/motion_qa.py

Credit: Dr. Swapnil Agrawal (method from her Rigpop Talk app).
"""
import json
import math
import os
import sys
import unicodedata

import numpy as np
import cv2
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
_M2D = os.path.join(os.path.dirname(_HERE), 'motion2d')
if _M2D not in sys.path: sys.path.append(_M2D)
from acting import Face, PhonemeFace  # noqa: E402  (viseme sources shared with the rest of the kit)

# ---------------------------------------------------------------- lexicon (Rigpop Talk GEST_WORDS + acting.GESTURE_WORDS)
LEXICON = {
    'wave':   ['hello', 'hi', 'hii', 'hey', 'namaste', 'namaskar', 'bye', 'welcome', 'doston', 'dosto',
               'नमस्ते', 'नमस्कार', 'हेलो', 'हाय', 'दोस्तों'],
    'point':  ['idea', 'tip', 'first', 'important', 'remember', 'listen', 'one', 'ek', 'secret', 'fact', 'note', 'step',
               'pehla', 'pehle', 'doosra', 'teesra', 'zaroori', 'dhyan', 'yaad', 'dekho', 'dekhiye', 'yahan', 'here', 'look',
               'सुनो', 'पहला', 'ज़रूरी', 'जरूरी', 'देखो', 'याद'],
    'thumbs': ['great', 'awesome', 'best', 'good', 'perfect', 'amazing', 'nice', 'yes', 'done', 'ready', 'easy', 'ideal',
               'accha', 'achha', 'badhiya', 'mast', 'sahi', 'बढ़िया', 'अच्छा', 'बेस्ट', 'सही'],
    'open':   ['so', 'why', 'what', 'how', 'but', 'because', 'kyun', 'kyu', 'kya', 'kaise', 'kaisa', 'toh', 'to', 'matlab',
               'लेकिन', 'क्यों', 'क्या', 'कैसे', 'तो'],
    'think':  ['socho', 'sochiye', 'think', 'imagine', 'hmm', 'सोचो', 'सोचिए'],
}
POSE_FOR = {'wave': 'wave', 'point': 'point', 'thumbs': 'thumbs', 'open': 'explain', 'think': 'thinking'}
FALLBACK = {'open': 0.45, 'point': 0.27, 'thumbs': 0.16, 'wave': 0.12}   # Rigpop Talk random fallback weights
OPEN = {'rest': 0.0, 'm': 0.0, 'f': 0.25, 'e': 0.55, 'o': 0.8, 'a': 1.0}   # viseme -> mouth opening (loudness proxy)


def norm_word(w):
    """lower-case letters/digits + combining marks (keeps Devanagari matras), punctuation dropped"""
    return ''.join(ch for ch in str(w).lower() if ch.isalnum() or unicodedata.category(ch).startswith('M'))


def _wtime(w, k):
    return float(w.get(k, w.get(k[0], 0.0)))


def speech_spans(words=None, phonemes=None, join=0.35, pad=0.05):
    """[(t0, t1)] talking intervals from word or phoneme timings (gaps under `join` s merged)."""
    ev = sorted([(_wtime(w, 'start'), _wtime(w, 'end')) for w in (words or [])] +
                [(float(p['start']), float(p['end'])) for p in (phonemes or [])])
    out = []
    for a, b in ev:
        if out and a - out[-1][1] <= join: out[-1][1] = max(out[-1][1], b)
        else: out.append([a, b])
    return [(a - pad, b + pad) for a, b in out]


def _in_spans(spans, t):
    return any(a <= t <= b for a, b in spans)


# ---------------------------------------------------------------- pack
def _premul(rgba_u8):
    a = rgba_u8.astype(np.float32); a[..., :3] *= a[..., 3:4] / 255.0
    return a


def _load(im):
    return (Image.open(im) if isinstance(im, str) else im).convert('RGBA')


class Pack:
    """A host pack in memory: poses {name: PIL RGBA, all one canvas}, mouths {shape: (PIL, x, y)}, blink (PIL, x, y).
    Pack('hosts/dentist') reads pack.json; Pack.from_edits(...) builds one from full-size image edits (diff patches)."""

    def __init__(self, root=None, poses=None, mouths=None, blink=None, name=None):
        self.root = root
        if root is not None:
            pk = json.load(open(os.path.join(root, 'pack.json'), encoding='utf-8'))
            poses = {k: _load(os.path.join(root, v)) for k, v in pk['poses'].items()}
            mouths = {k: (_load(os.path.join(root, v['file'])), int(v['x']), int(v['y'])) for k, v in pk.get('mouth', {}).items()}
            b = pk.get('blink')
            blink = (_load(os.path.join(root, b['file'])), int(b['x']), int(b['y'])) if b else None
        assert poses, 'a pack needs at least one pose image'
        self.poses = dict(poses); self.mouths = dict(mouths or {}); self.blink = blink
        sizes = {im.size for im in self.poses.values()}
        assert len(sizes) == 1, f'every pose must share one canvas (registered), got sizes {sizes}'
        self.W, self.H = sizes.pop()
        self.name = name or (os.path.basename(os.path.normpath(root)) if root else 'char')
        self.bbox = {}
        for k, im in self.poses.items():
            ys, xs = np.nonzero(np.asarray(im)[..., 3] > 24)
            self.bbox[k] = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1) if len(xs) else (0, 0, self.W, self.H)
        m = self.mouths.get('rest') or (next(iter(self.mouths.values())) if self.mouths else None)
        self.mouth_c = (m[1] + m[0].width / 2, m[2] + m[0].height / 2) if m else (self.W / 2, self.H * 0.25)

    @classmethod
    def from_edits(cls, base, mouths=None, blink=None, poses=None, thr=60, pad=8, base_name='talk', region=None):
        """base: closed-mouth full image; mouths {'A': img, 'O': img, ...}, blink img: full-size image edits of the base.
        Each edit becomes a patch = the base-sized crop where it differs from the base (the talking-explainer rig).
        region (x0, y0, x1, y1): only look for differences inside this box (the head), ignoring stray edit noise."""
        b = _load(base); B = np.asarray(b).astype(np.int16)

        def rect(v):
            d = np.abs(np.asarray(v).astype(np.int16)[..., :3] - B[..., :3]).sum(-1)
            if region is not None:
                keep = np.zeros_like(d); x0, y0, x1, y1 = region; keep[y0:y1, x0:x1] = 1; d = d * keep
            m = cv2.morphologyEx((d > thr).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
            ys, xs = np.nonzero(m)
            if not len(xs): return None
            return (max(0, xs.min() - pad), max(0, ys.min() - pad), min(b.width, xs.max() + 1 + pad), min(b.height, ys.max() + 1 + pad))
        ms, boxes = {}, []
        for k, v in (mouths or {}).items():
            v = _load(v); r = rect(v)
            if r: boxes.append(r); ms[k] = v
        out_m = {}
        if boxes:
            x0, y0 = min(r[0] for r in boxes), min(r[1] for r in boxes)
            x1, y1 = max(r[2] for r in boxes), max(r[3] for r in boxes)
            out_m['rest'] = (b.crop((x0, y0, x1, y1)), x0, y0)
            for k, v in ms.items(): out_m[k] = (v.crop((x0, y0, x1, y1)), x0, y0)
        bl = None
        if blink is not None:
            v = _load(blink); r = rect(v)
            if r: bl = (v.crop(r), r[0], r[1])
        P = {base_name: b}
        for k, v in (poses or {}).items(): P[k] = _load(v)
        return cls(poses=P, mouths=out_m, blink=bl, name='edits')

    def compose(self, pose, mouth='rest', blink=False):
        """straight-alpha PIL RGBA at native res: pose -> mouth patch -> blink patch, in the pose's own canvas"""
        im = self.poses[pose].copy()
        m = self.mouths.get(mouth) or self.mouths.get('rest')
        if m is not None: im.alpha_composite(m[0], (m[1], m[2]))
        if blink and self.blink is not None: im.alpha_composite(self.blink[0], (self.blink[1], self.blink[2]))
        return im


# ---------------------------------------------------------------- word-driven gestures (gestureStep)
class GestureTrack:
    """Rigpop Talk gestureStep, made deterministic (seeded) and precomputed so any frame renders on its own.

    words: [{"w"|"word", "start"|"s", "end"|"e"}] on the video timeline. poses: the gesture pose names this
    character has (any number). While talking and resting, a word in the lexicon starts its pose (once the gap
    has passed); otherwise a weighted random pose fires when the random gap runs out; the first line opens with
    a wave if the character has one. Each pose holds uniform(*hold) s, then base again for uniform(*gap) s.
    force: [(t, pose)] extra beats (an outro wave) placed at the first free moment at or after t."""

    def __init__(self, words=None, poses=('explain', 'point', 'thumbs', 'wave'), base='talk', lexicon=None, pose_for=None,
                 fallback=None, hold=(1.1, 2.2), gap=(1.2, 3.6), first=0.6, intro_wave=True, speech=None, seed=12345,
                 fps=48, end=None, force=None, random_fallback=True):
        self.base, self.hold, self.gap = base, tuple(hold), tuple(gap)
        self.poses = [p for p in poses if p != base]
        pose_for = dict(POSE_FOR, **(pose_for or {}))
        lex = LEXICON if lexicon is None else lexicon
        self.rev = {}
        for kind, ws in lex.items():
            p = pose_for.get(kind, kind)
            if p in self.poses:
                for x in ws: self.rev.setdefault(norm_word(x), p)
        fb = {}
        for kind, wt in (FALLBACK if fallback is None else fallback).items():
            p = pose_for.get(kind, kind)
            if p in self.poses: fb[p] = fb.get(p, 0) + wt
        for p in self.poses:                      # extra poses (any count) still get a small share of the fallback
            if p not in fb and fallback is None: fb[p] = 0.08
        self.fb = fb if random_fallback else {}
        self.words = sorted([(_wtime(w, 'start'), _wtime(w, 'end'), w.get('w', w.get('word', ''))) for w in (words or [])])
        self.speech = speech if speech is not None else speech_spans(words)
        end = end if end is not None else (max([b for _, b in self.speech] + [0]) + 4.0)
        self.segs = self._simulate(np.random.default_rng(seed), fps, end, first, intro_wave, sorted(force or []))
        self.swaps = sorted({x for a, b, _ in self.segs for x in (a, b)})

    def word_at(self, t):
        for a, b, w in self.words:
            if a <= t < b: return w
            if a > t: break
        return None

    def talking(self, t):
        return self.speech(t) if callable(self.speech) else _in_spans(self.speech, t)

    def _simulate(self, rng, fps, end, first, intro_wave, force):
        segs, pose, t0, until, ready, nxt, waved = [], None, 0.0, 0.0, 0.0, first, False
        s0 = min([a for a, _ in self.speech], default=0.0) if not callable(self.speech) else 0.0
        fb_k = list(self.fb); fb_w = np.array([self.fb[k] for k in fb_k], float)
        dt = 1.0 / fps
        for k in range(int(math.ceil(end * fps)) + 1):
            t = k * dt
            if pose is not None and t >= until:
                segs.append((t0, until, pose)); pose = None
            if pose is not None: continue
            pick = None
            if force and t >= force[0][0] and t >= ready - (self.gap[0] - 0.4):
                pick = force.pop(0)[1]
                if pick not in self.poses: pick = None
            elif self.talking(t) and t >= ready:
                w = self.word_at(t)
                if w: pick = self.rev.get(norm_word(w))
                if pick is None and intro_wave and not waved and 'wave' in self.poses and t - s0 < 1.5: pick = 'wave'
                if pick is None and t >= nxt and len(fb_k): pick = fb_k[int(rng.choice(len(fb_k), p=fb_w / fb_w.sum()))]
            if pick:
                pose, t0 = pick, t; until = t + rng.uniform(*self.hold)
                ready = until + self.gap[0]; nxt = until + rng.uniform(*self.gap); waved = waved or pick == 'wave'
        if pose is not None: segs.append((t0, until, pose))
        return segs

    def at(self, t):
        """(pose name, seconds since the last swap)"""
        cur = self.base
        for a, b, p in self.segs:
            if a <= t < b: cur = p; break
            if a > t: break
        i = int(np.searchsorted(self.swaps, t, 'right')) - 1
        return cur, (t - self.swaps[i]) if i >= 0 else t + 10.0


def audio_lips(samples, sr, fps=24, sens=1.0, hold=0.07):
    """Rigpop Talk analyseBuffer, ported 1:1: per video frame, a 1024-sample window ending at that frame, RMS level
    normalised by a slowly decaying peak (0.995 per tick, floor 0.02), smoothed lvl = 0.4*old + 0.6*new, mouth shape
    from 80-450 / 450-1800 / 1800-6000 Hz bands (pickShape), shapes held >= 0.07 s so they never flicker.
    Returns (lvl[frames] 0..1, shape[frames] in rest/A/E/O). The mouth follows the ACTUAL audio, not text timings."""
    x = np.asarray(samples, np.float32).ravel(); N = 1024; hz = sr / N
    frames = int(math.ceil(len(x) / sr * fps)); n_i = np.arange(N)
    win = 0.42 - 0.5 * np.cos(2 * np.pi * n_i / N) + 0.08 * np.cos(4 * np.pi * n_i / N)
    prev = np.zeros(N // 2); peak = 0.05; lv_s = 0.0; lv_out = np.zeros(frames); sh_out = []
    def band(byte, a, b):
        k0, k1 = int(math.floor(a / hz)), int(min(N // 2, math.ceil(b / hz)))
        return float(byte[k0:k1].mean()) if k1 > k0 else 0.0
    cur, cur_t = 'rest', -1.0
    for f in range(frames):
        st = max(0, int(f / fps * sr) - N); seg = x[st:st + N]
        if len(seg) < N: seg = np.pad(seg, (0, N - len(seg)))
        rms = float(np.sqrt(np.mean(seg * seg)))
        mag = np.abs(np.fft.rfft(seg * win))[:N // 2] / N
        prev = prev * 0.35 + mag * 0.65
        byte = np.clip((20 * np.log10(prev + 1e-12) + 100) / 70 * 255, 0, 255)
        for _ in range(2): peak = max(rms, peak * 0.995, 0.02)
        l = min(1.0, rms / peak * 0.9 * sens); lv_s = lv_s * 0.4 + l * 0.6
        lo, mid, hi = band(byte, 80, 450), band(byte, 450, 1800), band(byte, 1800, 6000)
        if lv_s < 0.16: sh = 'rest'
        elif hi > mid and lv_s < 0.6: sh = 'E'
        elif lo > mid * 1.7 and 0.25 < lv_s < 0.6: sh = 'O'
        else: sh = 'A' if lv_s > 0.38 else 'E'
        t = f / fps
        if sh != cur and t - cur_t > hold: cur, cur_t = sh, t
        lv_out[f] = lv_s; sh_out.append(cur)
    return lv_out, sh_out


# ---------------------------------------------------------------- the talker
class Talker:
    """One talking character drawn as one unit (see module doc).

    pack: Pack or a pack dir. scale: on-screen size vs the pack canvas (the composite is resized as a WHOLE once).
    Viseme source (first one given wins): visemes=callable(t)->viseme | audio (mono samples at audio_sr, starting at
    audio_t0: Rigpop Talk lip-sync, mouth + body follow the real voice every frame; DEFAULT whenever a wav exists) | phonemes (Cartesia timestamps) | words | env.
    env: loudness envelope at env_fps (acting.Face.envelope) drives the procedural life; without it the loudness is
    taken from the mouth opening. gestures: True (word-driven GestureTrack from `words`), False (face only) or a
    GestureTrack. Life amounts follow Rigpop Talk drawChar: breathe 0.006, sway 0.012 rad, bounce 1."""

    VIS_MAP = {'rest': 'rest', 'm': 'rest', 'a': 'A', 'o': 'O', 'e': 'E', 'f': 'E'}

    def __init__(self, pack, scale=1.0, base=None, words=None, phonemes=None, env=None, env_fps=100, visemes=None,
                 speech=None, gestures=True, gesture_poses=None, lexicon=None, pose_for=None, hold=(1.1, 2.2),
                 gap=(1.2, 3.6), force=None, seed=7, breathe=0.006, sway=0.012, bounce=1.0, lift=0.0045,
                 talk_lift=0.0155, settle=0.1, pop=0.02, phase=0.0, blink_every=(2.0, 5.5), blink_len=0.12,
                 anchor=(0.5, 1.0), fps=24, end=None, vis_map=None,
                 audio=None, audio_sr=16000, audio_t0=0.0, sens=1.0):
        self.pack = pack if isinstance(pack, Pack) else Pack(pack)
        P = self.pack
        self.scale = float(scale); self.base = base or ('talk' if 'talk' in P.poses else next(iter(P.poses)))
        self.breathe, self.sway, self.bounce, self.lift, self.talk_lift = breathe, sway, bounce, lift, talk_lift
        self.settle, self.pop, self.phase, self.anchor, self.fps = settle, pop, phase, anchor, fps
        vm = dict(self.VIS_MAP, **(vis_map or {}))
        for k, v in list(vm.items()):                      # map onto the mouths this pack really has
            if v not in P.mouths: vm[k] = 'A' if ('A' in P.mouths and k in ('a', 'e', 'o')) else 'rest'   # an open voice never shows a shut mouth
        self.vm = vm
        self._vis = None; self.a_lvl = None
        if audio is not None and visemes is None:
            self.a_lvl, self.a_shape = audio_lips(audio, audio_sr, fps=fps, sens=sens); self.a_t0 = float(audio_t0)
            sp, st0 = [], None                               # talking spans straight from the audio (for gestures)
            for i, v in enumerate(list(self.a_lvl > 0.16) + [False]):
                if v and st0 is None: st0 = i
                if not v and st0 is not None: sp.append((self.a_t0 + st0 / fps, self.a_t0 + i / fps)); st0 = None
            if speech is None: speech = [(a, b) for a, b in speech_spans(phonemes=[{'start': a, 'end': b} for a, b in sp])]
            amap = {'A': 'a', 'O': 'o', 'E': 'e', 'rest': 'rest'}
            self._vis = lambda t: amap[self.a_shape[min(len(self.a_shape) - 1, max(0, int((t - self.a_t0) * fps)))]] \
                if 0 <= t - self.a_t0 < len(self.a_shape) / fps else 'rest'
        elif visemes is not None: self._vis = visemes
        elif phonemes: self._vis = PhonemeFace({}, phonemes).viseme
        elif words: self._vis = Face({}, words=[{'w': w.get('w', w.get('word', '')), 's': _wtime(w, 'start'), 'e': _wtime(w, 'end')} for w in words]).viseme
        elif env is not None: self._vis = Face({}, env=np.asarray(env), env_fps=env_fps).viseme
        self.speech = speech if speech is not None else (speech_spans(words, phonemes) if (words or phonemes) else None)
        if self.speech is None and env is not None:
            e = np.asarray(env, float); on = e > 0.08; sp, s = [], None
            for i, v in enumerate(list(on) + [False]):
                if v and s is None: s = i
                if not v and s is not None: sp.append((s / env_fps, i / env_fps)); s = None
            self.speech = [(a, b) for a, b in speech_spans(phonemes=[{'start': a, 'end': b} for a, b in sp])]
        self.speech = self.speech or []
        last = max([b for _, b in self.speech] + [0.0])
        self.end = end if end is not None else last + 6.0
        # loudness 0..1 on a 100 fps grid, smoothed (~0.12 s) so the life never jitters
        n = int(self.end * 100) + 2
        if env is not None:
            e = np.asarray(env, float); idx = np.clip((np.arange(n) / 100 * env_fps).astype(int), 0, len(e) - 1)
            lv = e[idx] if len(e) else np.zeros(n)
        else:
            lv = np.array([OPEN.get(self.viseme(i / 100), 0.0) * 0.8 for i in range(n)])
        k = np.ones(13) / 13; self.lvl = np.convolve(np.convolve(lv, k, 'same'), k, 'same')
        # blinks (Rigpop Talk: every 2-5.5 s, 0.12 s)
        r = np.random.default_rng(seed); t = 1.5 + r.random() * 2; self.blinks = []
        while t < self.end + 120: self.blinks.append(t); t += r.uniform(*blink_every)
        self.blinks = np.array(self.blinks); self.blink_len = blink_len
        # gestures
        if isinstance(gestures, GestureTrack): self.gest = gestures
        elif gestures and len(P.poses) > 1:
            gp = gesture_poses or [p for p in P.poses if p != self.base]
            self.gest = GestureTrack(words, gp, self.base, lexicon=lexicon, pose_for=pose_for, hold=hold, gap=gap,
                                     speech=self.speech, seed=seed + 101, end=self.end, force=force)
        else: self.gest = None
        self._cache = {}

    # ---- state
    def viseme(self, t):
        if self.a_lvl is not None: return self._vis(t)       # audio drives the mouth directly, like Rigpop Talk
        if self._vis is None or not self.talking(t): return 'rest'
        return self._vis(t)

    def talking(self, t):
        return _in_spans(self.speech, t)

    def level(self, t):
        if self.a_lvl is not None:                           # raw per-frame voice level, no extra smoothing
            i = int((t - self.a_t0) * self.fps)
            return float(self.a_lvl[i]) if 0 <= i < len(self.a_lvl) else 0.0
        i = int(t * 100)
        return float(self.lvl[i]) if 0 <= i < len(self.lvl) else 0.0

    def blinking(self, t):
        i = int(np.searchsorted(self.blinks, t, 'right')) - 1
        return i >= 0 and t - self.blinks[i] < self.blink_len

    def pose_at(self, t):
        return self.gest.at(t) if self.gest else (self.base, t + 10.0)

    def state(self, t):
        """everything the frame at t shows: pose, mouth, blink and the whole-unit transform"""
        pose, since = self.pose_at(t)
        lv = self.level(t); b = self.bounce; tp = t + self.phase
        sc = 1 + math.sin(tp * 2.1) * self.breathe + lv * 0.025 * b
        rot = (math.sin(tp * 1.3) * self.sway + math.sin(tp * 7.3) * lv * 0.025 * b)        # radians
        lift = math.sin(tp * 1.7) * self.lift + lv * self.talk_lift * b                    # fraction of height
        sx = sy = 1.0
        if self.settle > 0 and 0 <= since < self.settle:
            e = (1 - since / self.settle) ** 2; sy = 1 + self.pop * e; sx = 1 - self.pop * 0.5 * e
        v = self.viseme(t)
        return dict(pose=pose, mouth=self.vm.get(v, v if v in self.pack.mouths else 'rest'), viseme=v, blink=self.blinking(t),
                    sc=sc, sx=sx, sy=sy, rot=rot, lift=lift, level=lv, since=since, talk=self.talking(t),
                    swap=0 <= since < 0.5 / self.fps)

    # ---- pixels
    def comp(self, pose, mouth, blink):
        """precomposed premultiplied uint8 RGBA at the talker's scale (cached): the whole drawing as one image"""
        key = (pose, mouth, bool(blink))
        if key not in self._cache:
            a = _premul(np.asarray(self.pack.compose(pose, mouth, blink)))
            if self.scale != 1:
                w = max(1, int(round(self.pack.W * self.scale))); h = max(1, int(round(self.pack.H * self.scale)))
                a = cv2.resize(a, (w, h), interpolation=cv2.INTER_AREA if self.scale < 1 else cv2.INTER_CUBIC)
            self._cache[key] = np.clip(a + 0.5, 0, 255).astype(np.uint8)
        return self._cache[key]

    def precompose(self):
        """build every pose x mouth x blink combo now (renders then never stall)"""
        ms = list(self.pack.mouths) or ['rest']
        for p in self.pack.poses:
            for m in ms:
                for bl in ((False, True) if self.pack.blink else (False,)): self.comp(p, m, bl)
        return len(self._cache)

    def matrix(self, st, x, y, zoom=1.0):
        """2x3 affine: scaled-canvas px -> destination px. Pivot = anchor (bottom centre) of the canvas.
        zoom: extra whole-unit scale for a staged move (grow to centre stage), still one transform."""
        w = self.pack.W * self.scale; h = self.pack.H * self.scale
        c, s = math.cos(st['rot']), math.sin(st['rot'])
        kx, ky = st['sc'] * st['sx'] * zoom, st['sc'] * st['sy'] * zoom
        ax, ay = self.anchor[0] * w, self.anchor[1] * h
        ty = y - st['lift'] * h
        A = np.array([[c * kx, -s * ky], [s * kx, c * ky]])
        T = np.array([x, ty]) - A @ np.array([ax, ay])
        return np.hstack([A, T[:, None]])

    def render(self, t, x, y, size=None, zoom=1.0):
        """-> (premultiplied uint8 RGBA layer, x0, y0, info). size=(W, H) clips the layer to the destination."""
        st = self.state(t); src = self.comp(st['pose'], st['mouth'], st['blink'])
        M = self.matrix(st, x, y, zoom); h, w = src.shape[:2]
        cn = M @ np.array([[0, w, 0, w], [0, 0, h, h], [1, 1, 1, 1]], float)
        x0, y0 = int(math.floor(cn[0].min())) - 1, int(math.floor(cn[1].min())) - 1
        x1, y1 = int(math.ceil(cn[0].max())) + 1, int(math.ceil(cn[1].max())) + 1
        if size is not None: x0, y0, x1, y1 = max(0, x0), max(0, y0), min(size[0], x1), min(size[1], y1)
        info = dict(st, M=M, x=x, y=y)
        bx = self.pack.bbox[st['pose']]
        k = self.scale
        bc = M @ np.array([[bx[0] * k, bx[2] * k, bx[0] * k, bx[2] * k], [bx[1] * k, bx[1] * k, bx[3] * k, bx[3] * k], [1, 1, 1, 1]], float)
        info['bbox'] = [round(float(bc[0].min()), 1), round(float(bc[1].min()), 1), round(float(bc[0].max()), 1), round(float(bc[1].max()), 1)]
        mc = self.pack.mouth_c
        info['face'] = [round(mc[0], 2), round(mc[1], 2)]           # mouth centre in the body's own canvas: constant by construction
        info['mouth_xy'] = [float(v) for v in M @ np.array([mc[0] * self.scale, mc[1] * self.scale, 1.0])]
        if x1 <= x0 or y1 <= y0: return None, x0, y0, info
        M2 = M.copy(); M2[0, 2] -= x0; M2[1, 2] -= y0
        lay = cv2.warpAffine(src, M2, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
        return lay, x0, y0, info

    def draw(self, dst, t, x, y, alpha=1.0, zoom=1.0):
        """Composite onto dst in place: numpy HxWx3 / HxWx4 (uint8 or float 0..255) or a PIL RGB/RGBA image
        (returned as a new image in info['image']). Returns info (pose, mouth, blink, transform, bbox, face)."""
        pil = isinstance(dst, Image.Image)
        arr = np.asarray(dst.convert('RGBA') if pil and dst.mode != 'RGB' else dst).copy() if pil else dst
        H, W = arr.shape[:2]
        lay, x0, y0, info = self.render(t, x, y, size=(W, H), zoom=zoom)
        if lay is not None:
            h, w = lay.shape[:2]
            src = lay.astype(np.float32) * alpha; a = src[..., 3:4] / 255.0
            reg = arr[y0:y0 + h, x0:x0 + w]
            out = reg[..., :3].astype(np.float32) * (1 - a) + src[..., :3]
            if arr.dtype == np.uint8: out = np.clip(out + 0.5, 0, 255).astype(np.uint8)
            reg[..., :3] = out
            if arr.shape[2] == 4:
                reg[..., 3] = np.clip(reg[..., 3].astype(np.float32) * (1 - a[..., 0]) + src[..., 3], 0, 255).astype(arr.dtype)
        if pil: info['image'] = Image.fromarray(arr, 'RGBA' if arr.shape[2] == 4 else 'RGB')
        return info

    def mark(self, log, frame, who, info, x=None, y=None):
        """acting.MotionLog row with the extra fields motion_qa --check uses for the pop / registration gates"""
        log.mark(frame, who, info['pose'], info['x'] if x is None else x, info['y'] if y is None else y,
                 viseme=info['mouth'] if info['talk'] else None, talk=info['talk'],
                 host=True, life=True, bbox=info['bbox'], face=info['face'], swap=bool(info['swap']))


def load(pack_dir, **kw):
    return Talker(pack_dir, **kw)
