"""Small runner shared by the collage / paper-craft / flat-hands examples: VO word timing on the final timeline,
chunked parallel frame rendering, SFX + music + VO mix to the QA loudness, and the mux.

    from reel import Project
    P = Project('examples/flathands-brushing')
    t = P.word('paintalis')                     # global time the word starts (s); P.scene(i) -> (t0, t_vo, t1)
    P.sfx(t, 'squish')                          # logged SFX hit (sfx.FX name)
    P.render(draw, chunk=args.chunk)            # draw(t) -> uint8 RGB frame; writes video_only.mp4 (or a chunk)
    P.audio(mood='upbeat'); P.mux('Brushing.mp4')

Picture is a pure function of t (draw must not keep state between frames), so chunks can render in any order.
Credit: Dr. Swapnil Agrawal.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def _norm(w): return re.sub(r'[^a-z0-9]', '', w.lower())


class Project:
    def __init__(self, d):
        self.d = os.path.abspath(d)
        self.P = json.load(open(os.path.join(self.d, 'project.json')))
        self.T = json.load(open(os.path.join(self.d, 'timing.json')))
        self.fps = self.T['fps']; self.dur = self.T['duration']; self.frames = self.T['frames']
        self.W, self.H = self.P.get('width', 1080), self.P.get('height', 1920)
        self.words = []
        for i, sc in enumerate(self.T['scenes']):
            wp = os.path.join(self.d, 'vo', f's{i:02d}.words.json')
            if os.path.exists(wp):
                for w in json.load(open(wp)):
                    self.words.append(dict(word=w['word'], start=sc['t'] + sc['off'] + w['start'], end=sc['t'] + sc['off'] + w['end'], scene=i))
        self.events = []
        self._ev_path = os.path.join(self.d, 'sfx_events.json')

    def scene(self, i):
        s = self.T['scenes'][i]; return s['t'], s['t'] + s['off'], s['t'] + s['d']

    def word(self, text, nth=0, scene=None, end=False):
        """global start (or end) time of the nth occurrence of a word (case/punctuation-insensitive prefix match)"""
        k = _norm(text); hits = [w for w in self.words if _norm(w['word']).startswith(k) and (scene is None or w['scene'] == scene)]
        if not hits: raise KeyError(f'word {text!r} not in VO word timings')
        w = hits[min(nth, len(hits) - 1)]; return w['end'] if end else w['start']

    def sfx(self, t, kind, lufs=-27.0, gain=1.0):
        self.events.append((round(float(t), 3), kind, lufs, gain)); return t

    # ------------------------------------------------------------ picture
    def render(self, draw, chunk=None, out=None, step_fps=None, crf=18):
        """draw(t) -> uint8 RGB (H, W, 3). chunk='k/N' renders only that slice to video_k.mp4 (run each, then
        P.concat(N)). step_fps=12 renders each drawing once and holds it (stop-motion on twos)."""
        n = self.frames; lo, hi, tag = 0, n, None
        if chunk:
            k, N = map(int, chunk.split('/')); lo, hi = n * k // N, n * (k + 1) // N; tag = k
        path = out or os.path.join(self.d, 'video_only.mp4' if tag is None else f'video_{tag:02d}.mp4')
        ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{self.W}x{self.H}',
                               '-r', str(self.fps), '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf),
                               '-pix_fmt', 'yuv420p', '-g', str(self.fps), path], stdin=subprocess.PIPE)
        last_key, last = None, None
        for f in range(lo, hi):
            t = f / self.fps
            key = int(t * step_fps + 1e-6) if step_fps else f
            if key != last_key:
                last = draw(key / step_fps if step_fps else t); last_key = key
            ff.stdin.write(np.ascontiguousarray(last).tobytes())
        ff.stdin.close(); ff.wait()
        return path

    def concat(self, N):
        lst = os.path.join(self.d, 'chunks.txt')
        with open(lst, 'w') as fh:
            for k in range(N): fh.write(f"file '{os.path.join(self.d, f'video_{k:02d}.mp4')}'\n")
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy',
                        os.path.join(self.d, 'video_only.mp4')], check=True)
        for k in range(N): os.remove(os.path.join(self.d, f'video_{k:02d}.mp4'))
        os.remove(lst)

    def save_events(self):
        json.dump(self.events, open(self._ev_path, 'w'))

    # ------------------------------------------------------------ sound
    def audio(self, mood='upbeat', music_lufs=-29.0, lufs=-14.0, tp=-1.5, extra_fx=None):
        """VO per scene (from timing.json) + logged SFX (motion2d/sfx.py names) + procedural music bed (scripts/music.py)
        -> mix.Mix (VO-led, ducked) -> two-pass linear loudnorm to `lufs` -> final_audio.wav (48 kHz)."""
        sys.path.insert(0, HERE)
        import mix as MX
        import sfx as SFX
        fx = dict(SFX.FX); fx.update(extra_fx or {})
        tmp = tempfile.mkdtemp()
        vo = np.zeros(int(self.dur * MX.SR) + MX.SR, np.float32)
        for i, sc in enumerate(self.T['scenes']):
            p = os.path.join(self.d, 'vo', f's{i:02d}.wav')
            if os.path.exists(p) and sc['vo']:
                a = MX.read(p); s = int((sc['t'] + sc['off']) * MX.SR); vo[s:s + len(a)] += a[:len(vo) - s]
        m = MX.Mix(self.dur); m.vo(vo)
        mus = os.path.join(self.d, 'music.wav')
        if not os.path.exists(mus):
            subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'music.py'), self.d, mood], check=True, capture_output=True)
        m.bed(mus, lufs=music_lufs, duck_db=9)
        evs = self.events or (json.load(open(self._ev_path)) if os.path.exists(self._ev_path) else [])
        for t, kind, lf, g in evs:
            p = os.path.join(tmp, f'{kind}.wav')
            if not os.path.exists(p): MX.write(p, fx[kind]())
            m.sfx(t, p, lufs=lf, gain=g, duck_db=5)
        raw = os.path.join(self.d, 'mix_raw.wav')
        m.render(raw, stems_dir=os.path.join(self.d, 'stems'))
        out = os.path.join(self.d, 'final_audio.wav')
        ln, _ = MX.loudnorm_filter(raw, I=lufs, TP=tp)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', raw, '-af', ln, '-ar', '48000', '-ac', '1', out], check=True)
        shutil.rmtree(tmp, ignore_errors=True)
        return out

    def mux(self, name):
        subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'mux.py'), self.d, name], check=True)
        return os.path.join(self.d, name)


def args(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--still', default='', help='comma-separated times: write still_<t>.png and exit')
    ap.add_argument('--chunk', default='', help='k/N: render one slice of the frames')
    ap.add_argument('--concat', type=int, default=0, help='N: join video_00..N-1 into video_only.mp4')
    ap.add_argument('--audio', action='store_true'); ap.add_argument('--mux', default='')
    return ap.parse_args(argv)
