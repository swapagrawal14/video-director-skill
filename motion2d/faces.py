"""Fast, expressive faces for pose-pack characters (raster only, no SVG, no rigs).

Old inked cartoon Shorts feel alive because the face never sits still while someone talks: the
head/face key swaps every 0.3-0.8 s, each swap SNAPS (overshoots a few degrees / a few % of
scale and settles), and big beats get a jaw drop where jaw, chin and beard move as one piece.

1) Schedule swaps (build time, seeded) and read them as a pure function of t:
    from faces import expression_schedule, FaceTimeline
    sched = expression_schedule([(0.4, 3.2), (4.0, 6.5)], ['talk', 'smirk', 'explain', 'eyebrow'],
                                words=[0.4, 0.62, 0.95, ...], rest='listen', seed=3)
    FT = FaceTimeline(sched, tilts={'smirk': -4, 'eyebrow': 3}, pops={'eyebrow': 0.06})
    s = FT.at(t)       # {'pose': 'smirk', 'rot': -4.3, 'sx': 1.02, 'sy': 0.98, 'dy': -1.5}
    cast.draw(fr, t, s['pose'], rot=s['rot'], dy=s['dy'], sq=(s['sx'], s['sy']))

2) Jaw drop on one head drawing (MLS puppet warp from warp.py):
    from faces import JawRig
    J = JawRig(head_png, skull=[(120, 90), (300, 90), (90, 200), (330, 200)],     # stays put
               jaw=[(130, 300), (290, 300), (210, 360)], chin=(210, 360),          # moves down
               beard=[(210, 430), (170, 410), (250, 410)], hinge=(210, 230), drop_px=45)
    im = J.at(t, hits=[1.2, 4.1])       # anticipation -> snap open -> hold -> ease shut

Rules: swap on word onsets when you have word timings; never the same key twice in a row; keep
the overshoot small (2-5 deg, 3-6 % scale) or it reads as a glitch; jaw drops are for big
reactions (shock, laugh, 'WHAT?'), at most one every few seconds.
"""
import bisect, math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from warp import warp_rgba, rotate_about  # noqa: E402


# ---------------------------------------------------------------- snap / overshoot / settle
def snap_curve(dt, settle=0.22, overshoot=0.12):
    """0 -> 1 step response of a damped spring: reaches 1 fast, overshoots by `overshoot`
    (fraction), settles within `settle` seconds. dt < 0 -> 0."""
    if dt <= 0: return 0.0
    os_ = min(max(overshoot, 1e-4), 0.9)
    lz = math.log(os_)
    zeta = -lz / math.sqrt(math.pi ** 2 + lz ** 2)
    wn = 4.0 / (zeta * max(settle, 1e-3))
    wd = wn * math.sqrt(1 - zeta ** 2)
    return 1 - math.exp(-zeta * wn * dt) * (math.cos(wd * dt) + zeta * wn / wd * math.sin(wd * dt))


# ---------------------------------------------------------------- schedule
def expression_schedule(spans, poses, words=None, rest=None, gap=(0.3, 0.8), seed=0, snap_win=0.12):
    """Face/head key swaps while a character speaks.
    spans: [(t0, t1), ...] speaking windows (seconds). poses: keys to cycle through while talking.
    words: optional word-onset times; swaps snap to the nearest onset within snap_win s (but the
    gap stays inside `gap`). rest: key to return to after each span (None = hold the last).
    Returns [(t, pose), ...] sorted, no two consecutive equal poses. Seeded: same input, same out."""
    rng = np.random.default_rng(seed)
    lo, hi = gap
    W = np.array(sorted(words)) if words is not None and len(words) else None
    out = []
    for t0, t1 in sorted(spans):
        t = float(t0)
        while t < t1 - lo * 0.5:
            choices = [p for p in poses if not out or p != out[-1][1]] or list(poses)
            out.append((round(t, 4), choices[int(rng.integers(len(choices)))]))
            nxt = t + float(rng.uniform(lo, hi))
            if W is not None:
                j = int(np.argmin(np.abs(W - nxt)))
                if abs(W[j] - nxt) <= snap_win and lo - 1e-9 <= W[j] - t <= hi + 1e-9: nxt = float(W[j])
            t = nxt
        if rest is not None and (not out or out[-1][1] != rest):
            out.append((round(float(t1), 4), rest))
    out.sort(key=lambda e: e[0])
    clean = []
    for e in out:                                        # drop accidental repeats after merging spans
        if not clean or e[1] != clean[-1][1]: clean.append(e)
    return clean


class FaceTimeline:
    """Reads a schedule as a pure function of t, adding snap-overshoot-settle on every swap.
    tilts: per-pose head tilt in degrees (default 0); pops: per-pose squash amount on the cut."""

    def __init__(self, schedule, tilts=None, pops=None, settle=0.22, overshoot=0.18, pop=0.045, lift=3.0):
        self.s = sorted(schedule, key=lambda e: e[0])
        self._t = [float(e[0]) for e in self.s]
        self.tilts, self.pops = tilts or {}, pops or {}
        self.settle, self.overshoot, self.pop, self.lift = settle, overshoot, pop, lift

    def index(self, t):
        return bisect.bisect_right(self._t, t) - 1

    def at(self, t):
        i = self.index(t)
        if i < 0:
            p = self.s[0][1] if self.s else None
            return dict(pose=p, rot=self.tilts.get(p, 0.0), sx=1.0, sy=1.0, dy=0.0)
        t0, p = self.s[i]
        prev = self.s[i - 1][1] if i > 0 else p
        dt = t - t0
        k = snap_curve(dt, self.settle, self.overshoot)
        r0, r1 = self.tilts.get(prev, 0.0), self.tilts.get(p, 0.0)
        rot = r0 + (r1 - r0) * k
        if r0 == r1 and i > 0:                           # same tilt: still give the head a small kick
            rot = r1 + 1.5 * (1 - k) * (1 if i % 2 else -1)
        a = self.pops.get(p, self.pop)
        q = math.exp(-dt * 14) * math.cos(dt * 30) if dt < 0.5 else 0.0     # squash pop, damped
        sx, sy = 1 + a * q, 1 - a * q
        dy = -self.lift * math.exp(-dt * 12) * math.sin(min(dt * 25, math.pi)) if dt < 0.4 else 0.0
        return dict(pose=p, rot=rot, sx=sx, sy=sy, dy=dy)


# ---------------------------------------------------------------- jaw drop
def jaw_curve(t, hit, anticip=0.08, settle=0.18, hold=0.45, close=0.35, overshoot=0.2):
    """Open amount (0 closed, ~1 open) for a jaw drop hitting at `hit`: a small upward anticipation,
    a snap open with overshoot, a hold, then an eased close."""
    dt = t - hit
    if dt < -anticip or dt > settle + hold + close: return 0.0
    if dt < 0:                                           # anticipation: jaw tucks up a little
        x = (dt + anticip) / anticip
        return -0.12 * math.sin(math.pi * x)
    if dt < settle + hold:
        return float(snap_curve(dt, settle, overshoot))
    x = (dt - settle - hold) / close
    return float(1 - x * x * (3 - 2 * x))


class JawRig:
    """Moves jaw, chin and beard of ONE painted head together with an MLS puppet warp.
    skull: pins that must not move (brow, eyes, ears, cheekbones). jaw: pins on the jaw line and
    mouth corners. chin: the chin point (gets the full drop). beard: pins on the beard/goatee,
    they ride with the chin and stretch a bit more, lagging by `lag` s (follow-through).
    hinge: the jaw hinge (between the ears); hinge_deg rotates the jaw about it (profile views).
    drop_px: chin travel at open = 1, in source pixels."""

    def __init__(self, im, skull, jaw, chin, hinge, beard=None, drop_px=40.0, hinge_deg=0.0,
                 beard_stretch=0.35, lag=0.05, pad=None, grid=10, cache_step=0.02):
        self.im = im if isinstance(im, Image.Image) else Image.open(im).convert('RGBA')
        self.im = self.im.convert('RGBA')
        self.skull = [tuple(map(float, p)) for p in skull]
        self.jaw = [tuple(map(float, p)) for p in jaw]
        self.chin = tuple(map(float, chin)); self.hinge = tuple(map(float, hinge))
        self.beard = [tuple(map(float, p)) for p in (beard or [])]
        self.drop_px, self.hinge_deg, self.beard_stretch, self.lag = drop_px, hinge_deg, beard_stretch, lag
        self.pad = int(drop_px * 1.6) if pad is None else pad
        self.grid, self.step, self._cache = grid, cache_step, {}

    def _weight(self, p):
        span = max(self.chin[1] - self.hinge[1], 1.0)
        return min(max((p[1] - self.hinge[1]) / span, 0.0), 1.2)

    def _move(self, p, o, extra=0.0):
        w = self._weight(p)
        q = rotate_about(p, self.hinge, self.hinge_deg * o * w) if self.hinge_deg else p
        return (q[0], q[1] + self.drop_px * o * w * (1 + extra))

    def pose(self, open_amt, beard_open=None):
        """RGBA head with the jaw open by open_amt (negative = tucked up). Canvas grows by `pad`
        on each side; the skull pins stay at (x + pad, y + pad)."""
        bo = open_amt if beard_open is None else beard_open
        key = (round(open_amt / self.step), round(bo / self.step))
        if key in self._cache: return self._cache[key]
        o, b = key[0] * self.step, key[1] * self.step
        src = self.skull + self.jaw + [self.chin] + self.beard
        dst = list(self.skull) + [self._move(p, o) for p in self.jaw] + [self._move(self.chin, o)] + \
              [self._move(p, b, self.beard_stretch) for p in self.beard]
        out = warp_rgba(self.im, src, dst, grid=self.grid, rigid=False, pad=self.pad)
        if len(self._cache) > 256: self._cache.clear()
        self._cache[key] = out
        return out

    def open_at(self, t, hits, **kw):
        return max([jaw_curve(t, h, **kw) for h in hits] + [0.0], key=abs) if hits else 0.0

    def at(self, t, hits, **kw):
        """Head image at time t for jaw drops hitting at `hits` (pure function of t)."""
        return self.pose(self.open_at(t, hits, **kw), self.open_at(t - self.lag, hits, **kw))
