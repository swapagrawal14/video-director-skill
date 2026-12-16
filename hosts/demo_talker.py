#!/usr/bin/env python3
"""Preview a host pack talking (hosts/talker.Talker, Rigpop Talk method) over any VO, 16:9, and optionally the
old paste path side by side so the difference is visible.

  python3 hosts/demo_talker.py --pack hosts/dentist --vo vo/s01.wav --ts vo/s01.ts.json -o demo.mp4 \
      [--before-after ba.mp4] [--seconds 10]

--ts: Cartesia timestamps json ({"words": [{"w","start","end"}], "phonemes": [{"p","start","end"}]}) or a
words list ([{"w"|"word","start","end"}]). Writes <out>.motion.json beside each video for scripts/motion_qa.py.
The BEFORE panel reproduces the old project render path on purpose: pose and mouth resized separately (int sizes)
and pasted with rounded positions, gesture mid keys + forced weight-shift swaps every ~1.3 s, head bob on twos,
StopMo positional jitter over the whole frame.
"""
import argparse, json, math, os, subprocess, sys
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'hosts')); sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
from talker import Talker, speech_spans  # noqa: E402
from acting import Face, Gesture, HeadBob, MotionLog, PhonemeFace, StopMo, acting_track, speech_beats  # noqa: E402

W, H, FPS = 1280, 720, 24


def wav_env(path):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return Face.envelope(np.frombuffer(raw, np.float32), 16000, 100)


def backdrop():
    """light board-ish plate with a few marks so motion is easy to judge"""
    yy, xx = np.mgrid[0:H, 0:W]
    g = 238 - 10 * (((xx - W / 2) / W) ** 2 + ((yy - H / 2) / H) ** 2)
    a = np.stack([g, g - 2, g - 6], -1).astype(np.uint8)
    im = Image.fromarray(a); d = ImageDraw.Draw(im)
    d.rounded_rectangle((70, 80, 700, 560), 18, outline=(60, 60, 60), width=4)
    for k in range(6): d.line((110, 150 + k * 60, 520 + (k % 3) * 40, 150 + k * 60), fill=(150, 150, 150), width=3)
    return np.asarray(im).copy()


def legacy_over(dst, src, x, y):
    """the old hd.over: rounds each paste position on its own"""
    Hh, Ww = dst.shape[:2]; h, w = src.shape[:2]; x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(Ww, x + w), min(Hh, y + h)
    if x0 >= x1 or y0 >= y1: return
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]; a = s[..., 3:4] / 255
    d = dst[y0:y1, x0:x1].astype(np.float32); dst[y0:y1, x0:x1] = (d * (1 - a) + s[..., :3] * a).astype(np.uint8)


class Legacy:
    """the pre-Talker project path (rpd-retainers render.py draw_host), kept only for the comparison"""

    def __init__(self, pack, scale, words, phon, env, speech, dur):
        pk = json.load(open(os.path.join(pack, 'pack.json')))
        def rg(f):
            im = Image.open(os.path.join(pack, f)).convert('RGBA')
            return np.array(im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)).astype(np.float32)
        self.P = {k: rg(v) for k, v in pk['poses'].items()}
        self.M = {k: rg(v['file']) for k, v in pk['mouth'].items()}; self.MXY = (pk['mouth']['rest']['x'] * scale, pk['mouth']['rest']['y'] * scale)
        self.B = rg(pk['blink']['file']); self.BXY = (pk['blink']['x'] * scale, pk['blink']['y'] * scale)
        self.face = PhonemeFace({}, phon) if phon else Face({}, words=[{'w': w['w'], 's': w['start'], 'e': w['end']} for w in words])
        self.speech = speech; self.bob = HeadBob(env, amp_px=6.0)
        mid = 'explain' if 'explain' in self.P else next(iter(self.P))
        G = {k: Gesture([mid, p, p], [.17, .12]) for k, p in (('point', 'point'), ('open', 'explain'), ('thumbs', 'thumbs'), ('wave', 'wave')) if p in self.P}
        beats = speech_beats(words, G, 'talk', min_gap=2.3, lead=.22, hold=1.1, idle_every=3.6)
        shift = Gesture([mid, mid, 'talk'], [1 / 6, 1 / 6]); t = 1.3                      # fix_holds: forced swaps
        while t < dur: beats.append((t, shift)); t += 1.3
        self.track = acting_track(sorted(beats, key=lambda b: b[0]))
        self.vis = {'rest': 'rest', 'a': 'A', 'e': 'A', 'o': 'O', 'm': 'rest', 'f': 'rest'}

    def draw(self, f, t, x_bottom, y_bottom, log=None, fr=0):
        name, _, _ = self.track(t); im = self.P[name]
        sp = any(a <= t <= b for a, b in self.speech)
        mk = self.vis.get(self.face.viseme(t), 'rest') if sp else 'rest'
        dy, _ = self.bob.at(t); dy += 2.0 * math.sin(t * 2 * math.pi / 3.4)
        x, y = x_bottom - im.shape[1] / 2, y_bottom - im.shape[0] + dy
        legacy_over(f, im, x, y); legacy_over(f, self.M[mk], x + self.MXY[0], y + self.MXY[1])
        if mk == 'rest' and self.face.blinking(t): legacy_over(f, self.B, x + self.BXY[0], y + self.BXY[1])
        if log is not None:
            face = [round(int(round(x + self.MXY[0])) - int(round(x)), 2), round(int(round(y + self.MXY[1])) - int(round(y)), 2)]
            bb = [x, y, x + im.shape[1], y + im.shape[0]]
            log.mark(fr, 'host', name, x_bottom, y_bottom, viseme=mk if sp else None, talk=sp, host=True, bbox=bb, face=face)


def encode(frames, out, w, h):
    p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    for fr in frames: p.stdin.write(np.ascontiguousarray(fr).tobytes())
    p.stdin.close(); p.wait()


def mux(video, wav, out, dur):
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', video, '-i', wav, '-c:v', 'copy', '-af', 'apad', '-c:a', 'aac', '-b:a', '160k',
                    '-t', f'{dur:.3f}', out], check=True)


def label(img, text):
    im = Image.fromarray(img); d = ImageDraw.Draw(im)
    try: fnt = ImageFont.truetype(os.path.join(ROOT, 'fonts', 'baloo2.ttf'), 26)
    except OSError: fnt = ImageFont.load_default()
    d.rectangle((0, 0, im.width, 40), fill=(20, 20, 20)); d.text((14, 4), text, fill=(255, 255, 255), font=fnt)
    return np.asarray(im)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', default=os.path.join(ROOT, 'hosts', 'dentist')); ap.add_argument('--vo', required=True)
    ap.add_argument('--ts', required=True); ap.add_argument('-o', default='talker_demo.mp4'); ap.add_argument('--before-after', default='')
    ap.add_argument('--seconds', type=float, default=0); ap.add_argument('--scale', type=float, default=0.64)
    ap.add_argument('--x', type=float, default=1000); ap.add_argument('--y', type=float, default=H + 12)
    a = ap.parse_args()
    ts = json.load(open(a.ts)); words = ts['words'] if isinstance(ts, dict) else ts
    words = [dict(w=w.get('w', w.get('word', '')), start=float(w['start']), end=float(w['end'])) for w in words]
    phon = ts.get('phonemes') if isinstance(ts, dict) else None
    env = wav_env(a.vo); vo_d = len(env) / 100
    dur = a.seconds or (vo_d + 0.8); n = int(round(dur * FPS))
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', a.vo, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    host = Talker(a.pack, scale=a.scale, words=words, audio=np.frombuffer(raw, np.float32), audio_sr=16000, fps=FPS, end=dur + 1); host.precompose()
    bg = backdrop(); stop = StopMo(W, H, amp=.8, flicker=.012, grain=2.2, vignette=.16)
    log = MotionLog(FPS); tmp = a.o + '.v.mp4'

    def after(k):
        t = k / FPS; f = np.asarray(stop.plate(Image.fromarray(bg), t)).copy()     # jitter (if any) on the plate only
        host.mark(log, k, 'host', host.draw(f, t, a.x, a.y))
        return np.asarray(stop.finish(Image.fromarray(f), t))                     # grain/flicker over all: no shake
    encode((after(k) for k in range(n)), tmp, W, H); mux(tmp, a.vo, a.o, n / FPS); os.remove(tmp)
    log.save(a.o.replace('.mp4', '.motion.json')); print('wrote', a.o)
    if a.before_after:
        old = Legacy(a.pack, a.scale, words, phon, env, host.speech, dur); llog = MotionLog(FPS)

        def before(k):
            t = k / FPS; f = bg.copy(); old.draw(f, t, a.x, a.y, llog, k)
            return np.asarray(stop(Image.fromarray(f), t))
        def pair(k):
            b = cv2.resize(before(k), (960, 540), interpolation=cv2.INTER_AREA)
            c = cv2.resize(after(k), (960, 540), interpolation=cv2.INTER_AREA)
            return np.hstack([label(b, 'BEFORE: separate pastes, mid keys, forced swaps, twos, jitter'),
                              label(c, 'AFTER: Talker - one unit, one transform, word-driven holds')])
        log.d = {}
        encode((pair(k) for k in range(n)), tmp, 1920, 540); mux(tmp, a.vo, a.before_after, n / FPS); os.remove(tmp)
        llog.save(a.before_after.replace('.mp4', '.before.motion.json')); print('wrote', a.before_after)


if __name__ == '__main__':
    main()
