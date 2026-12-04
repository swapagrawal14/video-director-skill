"""Shot transitions for raster clips: whip-pan, zoom-whip, blur-whip and match cuts.

All of them are pure functions of progress u in [0, 1] across the transition, given the outgoing
frame A and the incoming frame B at that moment (PIL images or HxWx3 uint8 arrays, same size).
Numpy + OpenCV only; blur is computed at half res, so a 720x1280 frame costs a few ms.

    from transitions import whip, Cut
    im = whip(a_im, b_im, u, kind='pan', direction='left')

    # between two shot functions (each: t -> PIL image), a pure function of t:
    film = Cut([(0.0, shot_a), (3.0, shot_b)], kind='pan', direction='left', frames=5, fps=24)
    im = film(t)

    # match cut: B's subject lands where A's subject was, then eases home
    off = match_offset(a_im, b_im)                 # or give the two subject points yourself
    im = match_cut(b_im, u_after_cut, off)

Rules of thumb: whips are 4-6 frames (0.17-0.25 s at 24 fps), the blur peaks
on the cut frame, put a whoosh on it (sfx 'whoosh' at the cut time), and the camera should
already be moving the same way in the last frames of A and the first frames of B.

CLI (join two clips, picture only; mix audio afterwards):
    python3 motion2d/transitions.py a.mp4 b.mp4 out.mp4 --kind pan --direction left --frames 5
"""
import json, math, subprocess
import numpy as np, cv2
from PIL import Image

KINDS = ('pan', 'zoom', 'blur', 'cut')
DIRS = {'left': (-1, 0), 'right': (1, 0), 'up': (0, -1), 'down': (0, 1)}


def _arr(im):
    return np.asarray(im.convert('RGB')) if isinstance(im, Image.Image) else np.asarray(im)[..., :3]


def _ease_in(x): return x ** 3
def _ease_out(x): return 1 - (1 - x) ** 3


def motion_blur(a, length, direction='left'):
    """Directional box blur of `length` px along direction (horizontal or vertical), half res."""
    length = int(round(abs(length)))
    if length < 2: return a
    H, W = a.shape[:2]
    h = cv2.resize(a, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
    k = max(2, length // 2)
    dx, dy = DIRS[direction]
    h = cv2.blur(h, (k, 1) if dx else (1, k), borderType=cv2.BORDER_REPLICATE)
    return cv2.resize(h, (W, H), interpolation=cv2.INTER_LINEAR)


def _shift(a, sx, sy):
    M = np.float32([[1, 0, sx], [0, 1, sy]])     # replicate: edge streaks read as motion, no mirrored seam
    return cv2.warpAffine(a, M, (a.shape[1], a.shape[0]), borderMode=cv2.BORDER_REPLICATE)


def zoom_blur(a, amount, cx=None, cy=None, n=8):
    """Radial (zoom) blur: average of n copies scaled 1..1+amount about (cx, cy), at half res."""
    if amount < 0.01: return a
    H, W = a.shape[:2]
    h = cv2.resize(a, (W // 2, H // 2), interpolation=cv2.INTER_AREA).astype(np.float32)
    cx = (W / 2 if cx is None else cx) / 2; cy = (H / 2 if cy is None else cy) / 2
    acc = np.zeros_like(h)
    for i in range(n):
        s = 1 + amount * i / (n - 1)
        M = np.float32([[s, 0, cx * (1 - s)], [0, s, cy * (1 - s)]])
        acc += cv2.warpAffine(h, M, (h.shape[1], h.shape[0]), borderMode=cv2.BORDER_REFLECT)
    return cv2.resize((acc / n).astype(np.uint8), (W, H), interpolation=cv2.INTER_LINEAR)


def _scale(a, s, cx, cy):
    M = np.float32([[s, 0, cx * (1 - s)], [0, s, cy * (1 - s)]])
    return cv2.warpAffine(a, M, (a.shape[1], a.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def whip(a, b, u, kind='pan', direction='left', strength=1.0, center=None):
    """Transition frame at progress u (0 = pure A, 1 = pure B). The cut happens at u = 0.5,
    where the blur peaks. kind: 'pan' (whip-pan), 'zoom' (zoom-whip), 'blur' (blur-whip), 'cut'.
    direction (pan): which way the picture travels: left / right / up / down. Returns PIL RGB."""
    A, B = _arr(a), _arr(b)
    H, W = A.shape[:2]
    u = min(max(float(u), 0.0), 1.0)
    out_side = u < 0.5
    k = _ease_in(u / 0.5) if out_side else 1 - _ease_out((u - 0.5) / 0.5)   # 0 -> 1 -> 0, peak at cut
    src = A if out_side else B
    if kind == 'cut':
        return Image.fromarray(np.ascontiguousarray(src))
    if kind == 'pan':
        dx, dy = DIRS[direction]
        span = (W if dx else H) * 0.45 * strength
        # A leaves along the direction, B arrives from the opposite side, both moving the same way
        off = span * k if out_side else -span * k
        im = _shift(src, dx * off, dy * off)
        im = motion_blur(im, (W if dx else H) * 0.55 * strength * k, direction)
    elif kind == 'zoom':
        cx, cy = center or (W / 2, H / 2)
        s = 1 + (0.9 if out_side else 0.6) * strength * k      # A punches in, B lands from closer
        im = _scale(src, s, cx, cy)
        im = zoom_blur(im, 0.35 * strength * k, cx, cy)
    elif kind == 'blur':
        r = 1 + 40 * strength * k
        h = cv2.resize(src, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        h = cv2.GaussianBlur(h, (0, 0), r / 4)
        im = cv2.resize(h, (W, H), interpolation=cv2.INTER_LINEAR)
        im = _shift(im, 0, -H * 0.04 * k * (1 if out_side else -1))
    else:
        raise ValueError(f'unknown kind {kind!r}; use one of {KINDS}')
    # a touch of exposure lift at the peak hides the seam
    if k > 0.6:
        im = cv2.addWeighted(im, 1.0, np.full_like(im, 255), 0.10 * (k - 0.6) / 0.4, 0)
    return Image.fromarray(np.ascontiguousarray(im))


class Cut:
    """An edit as a pure function of t: shots = [(t_start, fn), ...] with fn(t_local) -> image.
    Each boundary gets a whip of `frames` frames centred on the cut (kind/direction per boundary
    can be overridden with joins=[{'kind':..,'direction':..,'frames':..}, ...])."""

    def __init__(self, shots, kind='pan', direction='left', frames=5, fps=24, joins=None):
        self.shots = sorted(shots, key=lambda s: s[0])
        self.fps = fps
        n = len(self.shots) - 1
        base = dict(kind=kind, direction=direction, frames=frames)
        self.joins = [dict(base, **((joins or [])[i] if joins and i < len(joins) else {})) for i in range(n)]

    def _shot(self, t, i):
        t0, fn = self.shots[i]
        return fn(max(0.0, t - t0))

    def __call__(self, t):
        i = max(j for j, (t0, _) in enumerate(self.shots) if t >= t0 or j == 0)
        for j in range(len(self.shots) - 1):
            tc = self.shots[j + 1][0]; J = self.joins[j]
            half = J['frames'] / self.fps / 2
            if tc - half <= t < tc + half:
                u = (t - (tc - half)) / (2 * half)
                return whip(self._shot(t, j), self._shot(t, j + 1), u, J['kind'], J['direction'])
        return Image.fromarray(np.ascontiguousarray(_arr(self._shot(t, i))))

    def whoosh_times(self):
        """cut times, for sfx.json ('whoosh' on each)."""
        return [s[0] for s in self.shots[1:]]


# ---------------------------------------------------------------- match cut
def match_offset(a, b, pa=None, pb=None):
    """(dx, dy) that moves B so its subject sits where A's was. Give subject points pa/pb (e.g. a
    face centre from your layout), or let phase correlation find the dominant shift."""
    if pa is not None and pb is not None:
        return (pa[0] - pb[0], pa[1] - pb[1])
    ga = cv2.cvtColor(_arr(a), cv2.COLOR_RGB2GRAY).astype(np.float32)
    gb = cv2.cvtColor(_arr(b), cv2.COLOR_RGB2GRAY).astype(np.float32)
    win = cv2.createHanningWindow(ga.shape[::-1], cv2.CV_32F)
    (sx, sy), _ = cv2.phaseCorrelate(gb, ga, win)
    return (sx, sy)


def match_cut(b, u, offset, scale=1.0, settle=1.0):
    """Frame of B, u seconds-normalised after the cut (0 = cut frame): starts displaced by `offset`
    (and scaled by `scale`) to line up with A, then eases home over `settle` of u."""
    B = _arr(b)
    k = 1 - (lambda x: x * x * (3 - 2 * x))(min(max(u / max(settle, 1e-6), 0), 1))
    s = 1 + (scale - 1) * k
    H, W = B.shape[:2]
    M = np.float32([[s, 0, W / 2 * (1 - s) + offset[0] * k], [0, s, H / 2 * (1 - s) + offset[1] * k]])
    return Image.fromarray(cv2.warpAffine(B, M, (W, H), borderMode=cv2.BORDER_REFLECT))


# ---------------------------------------------------------------- CLI: join two clips
def _probe(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height,r_frame_rate', '-of', 'json', p], capture_output=True, text=True, check=True)
    s = json.loads(r.stdout)['streams'][0]
    num, den = s['r_frame_rate'].split('/')
    return int(s['width']), int(s['height']), float(num) / float(den)


def _frames(p, W, H):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-vf', f'scale={W}:{H}', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W, 3)


def join(a_path, b_path, out, kind='pan', direction='left', frames=5):
    """A then B, with the whip spanning A's last frames//2 and B's first frames - frames//2 frames.
    Output length = len(A) + len(B). Picture only."""
    W, H, fps = _probe(a_path)
    A, B = _frames(a_path, W, H), _frames(b_path, W, H)
    na = frames // 2; nb = frames - na
    p = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                          '-r', f'{fps}', '-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', out],
                         stdin=subprocess.PIPE)
    for f in A[:len(A) - na]: p.stdin.write(f.tobytes())
    for i in range(frames):
        u = (i + 0.5) / frames
        a = A[max(0, min(len(A) - 1, len(A) - na + i))]
        b = B[max(0, min(len(B) - 1, i - na))]
        p.stdin.write(np.asarray(whip(a, b, u, kind, direction)).tobytes())
    for f in B[nb:]: p.stdin.write(f.tobytes())
    p.stdin.close(); p.wait()
    if p.returncode: raise RuntimeError('ffmpeg failed')
    return out


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description='join two clips with a whip transition')
    ap.add_argument('a'); ap.add_argument('b'); ap.add_argument('out')
    ap.add_argument('--kind', default='pan', choices=KINDS)
    ap.add_argument('--direction', default='left', choices=sorted(DIRS))
    ap.add_argument('--frames', type=int, default=5)
    x = ap.parse_args()
    print(join(x.a, x.b, x.out, x.kind, x.direction, x.frames))
