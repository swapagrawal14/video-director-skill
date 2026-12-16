"""Acting kit: real animation from drawings, not a slideshow of stills (docs/ANIMATION_BAR.md).

No image-to-video models. Every in-between is either a DRAWN key (an image edit of the master pose)
or a code in-between (motion2d/inbetween.py flow tween, warp.py pins). This module gives:

  Gesture      one action = 3-5 drawn keys (anticipation -> action -> overshoot -> settle), timed on twos.
  StepCycle    a walk/step flip-book (4-8 drawings) whose body travel is locked to the stride, so feet
               never slide. Moving a character without a cycle raises SlideError.
  Face         lip-sync (visemes from scripts/align.py word timings or an amplitude envelope) + blinks.
  on_twos      quantise time to 12 drawings/s (stop-motion feel), with per-step jitter.
  stopmo       stop-motion finish: per-step jitter, light flicker, grain, vignette (vid-shark look).
  MotionLog    every render writes motion.json (what each character showed, per frame). scripts/motion_qa.py
               --check reads it and FAILS holds > 1.5 s, slides and missing lip-sync.

    from acting import Gesture, StepCycle, Face, MotionLog, on_twos, stopmo
    point = Gesture(['host_point_a', 'host_point_b', 'host_point_c', 'host_point'], [0.12, 0.10, 0.08])
    name = point.at(t - t_start)          # drawing to show now (antic, action, overshoot, settle-hold)
"""
import json, math, os, sys
import numpy as np
from PIL import Image, ImageFilter

STEP = 1 / 12            # on twos at 24 fps out = 12 drawings per second


def on_twos(t, fps=12):
    """time snapped to the drawing grid, and the drawing index (for jitter seeds)"""
    k = int(t * fps); return k / fps, k


# ---------------------------------------------------------------- gestures
class Gesture:
    """NOT for talking hosts: hosts use hosts/talker.py (Rigpop Talk method: base -> pose -> base hard swaps held
    1.1-2.2 s, no mid keys, no twos). Gesture stays for drawn-action keys in clay / stop-motion looks.
    A gesture is several drawings, never one still. keys: drawing names in order
    [anticipation, action, overshoot, ..., settle]; times: seconds each non-final key is held
    (snapped to twos, minimum 2 frames at 24 fps). The final key is the hold pose, kept alive by
    Cast.draw (breath/sway) and a small settle wobble."""

    def __init__(self, keys, times=None, settle_wobble=1.2):
        assert len(keys) >= 3, 'a gesture needs >= 3 drawn keys (anticipation, action, settle); see docs/ANIMATION_BAR.md'
        self.keys = keys
        self.times = [max(STEP, round(x / STEP) * STEP) for x in (times or [0.12] * (len(keys) - 1))]
        self.dur = sum(self.times); self.wob = settle_wobble

    def at(self, tl):
        """drawing name at local time tl (seconds since the gesture started)"""
        if tl < 0: return self.keys[0]
        acc = 0.0
        for k, d in zip(self.keys, self.times):
            acc += d
            if tl < acc: return k
        return self.keys[-1]

    def wobble(self, tl):
        """small damped rotation after the settle key lands (follow-through)"""
        s = tl - self.dur
        return 0.0 if s < 0 else self.wob * math.exp(-s * 6) * math.sin(s * 22)


def acting_track(beats):
    """beats: [(t0, Gesture or pose-name), ...] -> fn(t) -> (drawing, local_t, gesture|None)"""
    beats = sorted(beats, key=lambda b: b[0])
    def f(t):
        cur = beats[0]
        for b in beats:
            if t >= b[0]: cur = b
        g = cur[1]; tl = t - cur[0]
        return (g.at(tl), tl, g) if isinstance(g, Gesture) else (g, tl, None)
    return f


# ---------------------------------------------------------------- walking
class SlideError(RuntimeError):
    pass


class StepCycle:
    """Walk / step flip-book. frames: drawing names (4-8). stride_px: how far the body travels per full
    cycle in screen px at the character's scale. Travel is derived from the drawing index, so the
    planted foot stays planted (no ice skating)."""

    def __init__(self, frames, stride_px, fps=12, bob_px=8):
        assert len(frames) >= 4, 'a step cycle needs >= 4 drawings (contact, down, pass, up)'
        self.frames, self.stride, self.fps, self.bob = frames, stride_px, fps, bob_px

    def at(self, tl, x0, x1):
        """walk from x0 to x1 starting at local time tl=0. Returns (drawing, x, y_bob, done)."""
        dist = abs(x1 - x0); sgn = 1 if x1 >= x0 else -1
        n = len(self.frames); k = int(max(tl, 0) * self.fps)
        travelled = min(dist, k * self.stride / n)
        done = travelled >= dist
        name = self.frames[0] if done else self.frames[k % n]
        y = 0 if done else -self.bob * abs(math.sin(math.pi * (k % n) / (n / 2)))
        return name, x0 + sgn * travelled, y, done

    def duration(self, x0, x1):
        return math.ceil(abs(x1 - x0) / (self.stride / len(self.frames))) / self.fps


def assert_no_slide(prev_x, x, drawing, is_cycle, tol=6):
    if abs(x - prev_x) > tol and not is_cycle:
        raise SlideError(f'character moved {abs(x - prev_x):.0f}px while showing still drawing "{drawing}"; use a StepCycle')


# ---------------------------------------------------------------- face: lip-sync + blink
VISEMES = ('rest', 'a', 'e', 'o', 'm', 'f')


class Face:
    """mouth + eyes on top of any body drawing. mouths: {viseme: RGBA patch}, eyes_closed: RGBA patch.
    Mouth shape comes from word timings (scripts/align.py) or a VO amplitude envelope, held >= 3 frames."""

    def __init__(self, mouths, eyes_closed=None, words=None, env=None, env_fps=100, seed=3):
        self.m, self.eyes, self.words, self.env, self.efps = mouths, eyes_closed, words or [], env, env_fps
        r = np.random.default_rng(seed); t = 0.8; self.blinks = []
        while t < 3600: self.blinks.append(t); t += r.uniform(2.2, 4.8)

    @staticmethod
    def envelope(wav_mono, sr, fps=100):
        hop = sr // fps; n = len(wav_mono) // hop
        e = np.sqrt(np.mean(wav_mono[:n * hop].reshape(n, hop) ** 2, 1))
        return e / (e.max() + 1e-9)

    def viseme(self, t):
        tq = int(t * 8) / 8            # hold each mouth >= 3 frames at 24 fps
        if self.env is not None:
            i = int(tq * self.efps)
            if i >= len(self.env): return 'rest'
            v = self.env[i]
            if v < 0.08: return 'rest' if i % 7 else 'm'
            return ('e', 'a', 'o')[int(v * 2.99)] if v < 0.95 else 'a'
        for w in self.words:           # {"w": "jabda", "s": 0.4, "e": 0.8}
            if w['s'] <= tq < w['e']:
                ch = w['w'][int((tq - w['s']) / max(0.05, w['e'] - w['s']) * len(w['w']))] if w['w'] else 'a'
                return {'m': 'm', 'b': 'm', 'p': 'm', 'f': 'f', 'v': 'f', 'o': 'o', 'u': 'o', 'e': 'e', 'i': 'e'}.get(ch.lower(), 'a')
        return 'rest'

    def blinking(self, t):
        return any(0 <= t - b < 0.12 for b in self.blinks)

    def draw(self, fr, t, mouth_xy, eyes_xy=None, scale=1.0):
        v = self.viseme(t); im = self.m.get(v) or self.m['rest']
        if scale != 1: im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
        fr.alpha_composite(im, (int(mouth_xy[0] - im.width / 2), int(mouth_xy[1] - im.height / 2)))
        if self.eyes is not None and eyes_xy and self.blinking(t):
            e = self.eyes if scale == 1 else self.eyes.resize((int(self.eyes.width * scale), int(self.eyes.height * scale)), Image.LANCZOS)
            fr.alpha_composite(e, (int(eyes_xy[0] - e.width / 2), int(eyes_xy[1] - e.height / 2)))
        return v



# Cartesia phoneme -> viseme (IPA). Consonants not listed borrow the next vowel's shape (coarticulation).
PHONEME_VIS = {'a': 'a', 'ɑː': 'a', 'ʌ': 'a', 'ɐ': 'a', 'aɪ': 'a', 'aɪə': 'a', 'ɒ': 'o', 'ɔː': 'o', 'əʊ': 'o', 'uː': 'o', 'ɔɪ': 'o', 'w': 'o',
               'ɪ': 'e', 'iː': 'e', 'i': 'e', 'eɪ': 'e', 'ɛ': 'e', 'eə': 'e', 'ə': 'e', 'əl': 'e', 'ɜː': 'e', 'j': 'e', 's': 'e', 'z': 'e',
               'tʃ': 'e', 'dʒ': 'e', 'ʃ': 'e', 'ʒ': 'e', 'm': 'm', 'b': 'm', 'p': 'm', 'f': 'f', 'v': 'f'}


class PhonemeFace(Face):
    """Face whose mouth follows real phoneme timings (Cartesia `add_phoneme_timestamps`), not word guesses.
    phon: [{"p": "ə", "start": 0.41, "end": 0.47}, ...] on the video timeline. Mouth held >= 3 frames at 24 fps.
    Used in the ZMC fractures video (Dec 2026)."""

    def __init__(self, mouths, phon, eyes_closed=None, vis_map=None, **kw):
        super().__init__(mouths, eyes_closed=eyes_closed, **kw)
        self.ph = sorted(phon, key=lambda p: p['start']); self.st = np.array([p['start'] for p in self.ph])
        self.vis = vis_map or PHONEME_VIS

    def viseme(self, t):
        tq = int(t * 8) / 8
        i = int(np.searchsorted(self.st, tq + 0.0625, 'right')) - 1
        if i < 0: return 'rest'
        p = self.ph[i]
        if tq + 0.0625 > p['end'] + 0.08: return 'rest'
        v = self.vis.get(p['p'])
        if v is None:
            for q in self.ph[i + 1:i + 3]:
                if q['start'] - p['end'] < 0.05 and self.vis.get(q['p']) in ('a', 'e', 'o'): v = self.vis[q['p']]; break
            v = v or 'e'
        return v

# ---------------------------------------------------------------- stop-motion finish
def jitter(step, amp=1.2, seed=11):
    r = np.random.default_rng(seed * 100003 + step)
    return r.uniform(-amp, amp), r.uniform(-amp, amp), r.uniform(-0.25, 0.25)


class StopMo:
    """vid-shark stop-motion finish for clay / toy-3D / Zack D looks: on twos, per-step jitter of the
    whole plate, light flicker, film grain, soft vignette. Flat illustrated looks: use amp=0, flicker=0.
    Talking hosts: never jitter the host. Use stop.plate(bg, t) before drawing the host and stop.finish(fr, t)
    after (grain/flicker over everything is fine), or amp=0."""

    def __init__(self, W, H, amp=1.2, flicker=0.018, grain=3.0, vignette=0.22, seed=7):
        self.W, self.H, self.amp, self.fl = W, H, amp, flicker
        yy, xx = np.mgrid[0:H, 0:W]; r = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H / 2) / H) ** 2)
        self.vig = (1 - vignette * np.clip(r * 1.6, 0, 1) ** 2)[..., None].astype(np.float32)
        g = np.random.default_rng(seed); self.grain = [g.normal(0, grain, (H, W, 1)).astype(np.float32) for _ in range(6)]

    def plate(self, fr_rgb, t):
        """positional jitter only (on twos). Apply it to the PLATE before a talking host is drawn, never after:
        the host must not shake (hosts/talker.py gives it smooth life instead)."""
        if not self.amp: return fr_rgb
        _, k = on_twos(t); dx, dy, rot = jitter(k, self.amp)
        return fr_rgb.rotate(rot, resample=Image.BICUBIC, translate=(dx, dy), fillcolor=fr_rgb.getpixel((2, 2)))

    def finish(self, fr_rgb, t):
        """flicker + grain + vignette over the whole frame, no positional jitter (safe on top of a host)"""
        _, k = on_twos(t)
        a = np.asarray(fr_rgb.convert('RGB')).astype(np.float32)
        a = a * self.vig * (1 + self.fl * math.sin(k * 2.7) * math.sin(k * 1.3)) + self.grain[k % 6]
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

    def __call__(self, fr_rgb, t):
        """legacy: jitter + finish on the whole frame. With a talking host in frame use plate() then finish()."""
        return self.finish(self.plate(fr_rgb, t), t)


# ---------------------------------------------------------------- motion log (read by motion_qa.py --check)
class MotionLog:
    """Call log.mark(frame, 'host', drawing, x, y, viseme=None, cycle=False) once per character per frame,
    then log.save('motion.json'). motion_qa.py --check fails: same drawing held > 1.5 s, x/y travel while a
    non-cycle drawing is shown, and a talking character (talk=True) with no viseme changes.

    Extra keyword fields (stored as an 8th row element, a dict) feed the POP gates for talking hosts:
      host=True   this is a talking host: pose swaps must be >= ~1 s apart (no mid keys, no forced swaps)
      life=True   procedural life (breathe / sway / loudness lift) keeps it alive: no hold limit
      bbox=[x0,y0,x1,y1]  where the character is on screen: a huge jump outside a pose swap is a pop
      face=[fx,fy]        mouth patch centre in the BODY's own coordinates: must not change frame to frame
      swap=True   this frame is a logged pose swap
    hosts/talker.py Talker.mark() fills all of them."""

    def __init__(self, fps):
        self.fps, self.d = fps, {}

    def mark(self, frame, who, drawing, x=0.0, y=0.0, viseme=None, cycle=False, talk=False, **extra):
        row = [frame, drawing, round(float(x), 1), round(float(y), 1), viseme, bool(cycle), bool(talk)]
        ex = {k: v for k, v in extra.items() if v is not None}
        if ex: row.append(ex)
        self.d.setdefault(who, []).append(row)

    def save(self, path='motion.json'):
        json.dump({'fps': self.fps, 'chars': self.d}, open(path, 'w'))


def talker(pack, **kw):
    """hosts/talker.Talker (Rigpop Talk method): the default for talking hosts. Lazy import (talker imports acting)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'hosts'))
    from talker import Talker
    return Talker(pack, **kw)


# ---------------------------------------------------------------- speech-driven acting (Rigpop Talk approach)
# A gesture fires only when a word MEANS it. Between gestures the body rests in its base drawing while the
# face acts (lip-sync, blinks) and the head bobs with the voice loudness. Never cycle gestures on a timer:
# a point / thumbs-up every second with no reason reads as random twitching (creator feedback, Nov 2026).
GESTURE_WORDS = {
    'wave':   ['hello', 'hi', 'hey', 'namaste', 'namaskar', 'bye', 'welcome', 'doston', 'dosto'],
    'point':  ['idea', 'tip', 'first', 'pehla', 'pehle', 'second', 'doosra', 'third', 'teesra', 'important',
               'zaroori', 'dhyan', 'listen', 'yaad', 'note', 'dekho', 'dekhiye', 'yahan', 'here', 'look', 'step'],
    'thumbs': ['great', 'best', 'yes', 'badhiya', 'accha', 'achha', 'perfect', 'sahi', 'ideal', 'easy', 'done', 'ready'],
    'open':   ['why', 'what', 'how', 'kyun', 'kyu', 'kya', 'kaise', 'kaisa', 'kaun', 'kaunsa', 'kab', 'kahan', 'kitna'],
    'warn':   ['never', 'mat', 'galti', 'mistake', 'avoid', 'careful', 'danger', 'warning', 'khatra', 'bachna', 'nahi'],
}


def _norm(w):
    return ''.join(ch for ch in w.lower() if ch.isalnum())


def speech_beats(words, gestures, rest, lexicon=None, min_gap=2.2, lead=0.22, hold=1.1, idle_every=None):
    """words: [{"w","start","end"}] (scripts/align.py or words_whisper.py, absolute seconds).
    gestures: {kind: Gesture} for any of wave/point/thumbs/open/warn (missing kinds are skipped).
    rest: the base body drawing name. Returns acting_track beats: each triggered gesture starts `lead` s
    before its word (anticipation lands on the word), holds `hold` s, then plays back to `rest`.
    idle_every: optional seconds; only if a stretch is longer than this with no trigger, one soft 'open'
    (explaining) gesture is placed on the start of the next word. Default None = face-only acting."""
    lex = lexicon or GESTURE_WORDS
    rev = {_norm(x): k for k, xs in lex.items() for x in xs}
    beats, last = [(0.0, rest)], -1e9
    for w in words:
        k = rev.get(_norm(w.get('w', w.get('word', ''))))
        t = float(w.get('start', w.get('s', 0)))
        if k is None and idle_every and t - last > idle_every and 'open' in gestures: k = 'open'
        if k is None or k not in gestures or t - last < min_gap: continue
        g = gestures[k]; t0 = max(0.0, t - lead)
        beats.append((t0, g))
        back = Gesture(list(reversed(g.keys)) + [rest], [STEP * 2] * len(g.keys))
        beats.append((t0 + g.dur + hold, back)); last = t
    return beats


class HeadBob:
    """Legacy (snaps to twos). Talking hosts: hosts/talker.py gives smooth loudness life to the whole unit.
    Head/torso bob that follows how loud the voice is (Rigpop Talk). env: Face.envelope output (100 fps).
    at(t) -> (dy_px, rot_deg). Quantised to twos so it stays in the stop-motion rhythm."""

    def __init__(self, env, fps=100, amp_px=7.0, amp_rot=1.6, smooth=0.12):
        self.fps, self.amp, self.rot = fps, amp_px, amp_rot
        n = max(1, int(smooth * fps)); k = np.ones(n) / n
        self.e = np.convolve(np.asarray(env, float), k, mode='same') if len(env) else np.zeros(1)

    def at(self, t):
        tq, step = on_twos(t)
        i = min(int(tq * self.fps), len(self.e) - 1)
        v = float(self.e[i]) if i >= 0 else 0.0
        return -self.amp * v, self.rot * v * math.sin(step * 0.9)
