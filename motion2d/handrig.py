"""Hand rigs for hands that enter from a frame edge and DO things (flat recipe-video hands, paper-craft hands).

A hand is a pose pack: several drawings of the same hand+forearm (image-model edits of one master, arm cut by an image
edge), registered here so they can be swapped and in-betweened without the arm jumping:

  register     finds where the arm leaves its image edge (band of opaque pixels on that edge), scales every pose so
               the arm is as thick as the master's, and extends the arm far past the edge (the arm always reaches the
               frame edge, however far the hand travels)
  HandTrack    keys [(t, drawing, x, y, rot), ...] -> the hand at any t: position on eased arcs with overshoot, the
               drawing swapped on its key (hard cut + a 2-frame squash) or flow-in-betweened (motion2d/inbetween.py)
               between registered poses, a smear frame on fast moves, a little follow-through wobble on landing
  verbs        reach, carry, press, circles (brush / whisk / stir), saw (cut / scrub), pour (tilt and hold), squeeze,
               tap, crack (tap + twist), point: each returns keys for HandTrack, so an action is several drawn keys
               with spacing, never one still sliding about
  MotionLog    HandTrack.log() writes the drawing per frame to acting.MotionLog (motion_qa.py --check then fails a
               drawing held > 1.5 s). A hand is logged at its off-screen shoulder: arm reach is acting, not travel.

Anchors are in each pose's ORIGINAL image pixels (measure them once, keep them in the example's rig.json):
  grip: the point that touches/holds things (fingertip pinch, brush head, palm centre). It is the pivot for x, y, rot.

    from handrig import HandRig, HandTrack, verbs
    rig = HandRig({'open': im0, 'pinch': im1}, edge='right', grip={'open': (220, 300), 'pinch': (180, 330)})
    keys = verbs.carry(rig, (1300, 900), (540, 980), t0=1.0, dur=0.8) + verbs.press(rig, (540, 980), t0=1.9)
    tr = HandTrack(rig, keys, tween=True)
    tr.draw(fr, t)                      # comp.put under the hood; fr is a float32 RGB frame
Credit: Dr. Swapnil Agrawal.
"""
import math

import numpy as np
from PIL import Image

from comp import put, as_rgba
from motion import back, clamp, ease, ease_in, ease_out

EDGES = ('right', 'left', 'bottom', 'top')


def _edge_band(a, edge, thr=128, depth=3):
    """(lo, hi) pixel range where the alpha touches the image edge (rows for left/right, columns for top/bottom)"""
    al = a[..., 3]
    strip = {'right': al[:, -depth:].max(1), 'left': al[:, :depth].max(1), 'bottom': al[-depth:, :].max(0), 'top': al[:depth, :].max(0)}[edge]
    idx = np.nonzero(strip > thr)[0]
    if not len(idx): raise ValueError(f'no arm touches the {edge} edge of this drawing; crop it so the forearm runs off that edge')
    # largest contiguous run (the forearm)
    runs, s = [], idx[0]
    for i in range(1, len(idx)):
        if idx[i] != idx[i - 1] + 1: runs.append((s, idx[i - 1])); s = idx[i]
    runs.append((s, idx[-1]))
    lo, hi = max(runs, key=lambda r: r[1] - r[0])
    return int(lo), int(hi) + 1


def extend_arm(a, edge, length, depth=3, inset=3):
    """stretch the arm's last opaque pixels outward by `length` px (forearm continues off-screen). Colour comes only
    from opaque edge pixels (transparent ones would darken it); alpha is hard so the arm has a clean silhouette."""
    if length <= 0: return a
    ax = 1 if edge in ('right', 'left') else 0
    i0, i1 = inset, inset + depth          # sample a few px inside the edge: keyed edges carry fringe colour
    strip = {'right': a[:, -i1:-i0], 'left': a[:, i0:i1], 'bottom': a[-i1:-i0], 'top': a[i0:i1]}[edge].astype(np.float32)
    w = strip[..., 3:4] / 255.0
    col = (strip[..., :3] * w).sum(ax, keepdims=True) / np.maximum(w.sum(ax, keepdims=True), 1e-3)
    al = (strip[..., 3].max(ax, keepdims=True) > 100) * 255.0
    line = np.concatenate([col, al[..., None]], -1).astype(np.uint8)
    rep = np.repeat(line, length, ax)
    if edge == 'right': return np.concatenate([a, rep], 1)
    if edge == 'left': return np.concatenate([rep, a], 1)
    if edge == 'bottom': return np.concatenate([a, rep], 0)
    return np.concatenate([rep, a], 0)


class HandRig:
    """registered pose pack of one hand. poses: {name: PIL RGBA}; grip: {name: (x, y)} in original pixels.
    scale: display scale of the master pose (first pose, or `master`)."""

    def __init__(self, poses, edge='right', grip=None, master=None, scale=1.0, extend=2400, thick_ref=None):
        if edge not in EDGES: raise ValueError(f'edge must be one of {EDGES}')
        self.edge = edge; self.names = list(poses)
        master = master or self.names[0]
        bands = {n: _edge_band(as_rgba(im), edge) for n, im in poses.items()}
        T0 = thick_ref or (bands[master][1] - bands[master][0])
        self.im, self.grip, self.root, self.k = {}, {}, {}, {}
        for n, im in poses.items():
            a = as_rgba(im)
            lo, hi = bands[n]; k = T0 / max(1, hi - lo)                # equal arm thickness = registered scale
            self.k[n] = k
            if abs(k - 1) > 0.01:
                a = np.asarray(Image.fromarray(a).resize((max(1, round(a.shape[1] * k)), max(1, round(a.shape[0] * k))), Image.LANCZOS))
                lo, hi = lo * k, hi * k
            h, w = a.shape[:2]
            g = grip.get(n) if grip else None
            g = (g[0] * k, g[1] * k) if g else (w * (0.25 if edge == 'right' else 0.75), h / 2) if edge in ('right', 'left') else (w / 2, h * (0.25 if edge == 'bottom' else 0.75))
            mid = (lo + hi) / 2
            root = {'right': (w, mid), 'left': (0, mid), 'bottom': (mid, h), 'top': (mid, 0)}[edge]
            a = extend_arm(a, edge, extend)
            if edge == 'left': g = (g[0] + extend, g[1]); root = (root[0] + extend, root[1])
            if edge == 'top': g = (g[0], g[1] + extend); root = (root[0], root[1] + extend)
            self.im[n] = Image.fromarray(a); self.grip[n] = g; self.root[n] = root
        self.scale = scale; self.thick = T0
        self._align()

    def _align(self):
        """pad every pose to one canvas with the grip on the same pixel, so any two poses can be flow in-betweened"""
        L = max(g[0] for g in self.grip.values()); T = max(g[1] for g in self.grip.values())
        R = max(self.im[n].width - self.grip[n][0] for n in self.names); B = max(self.im[n].height - self.grip[n][1] for n in self.names)
        W, H = int(math.ceil(L + R)), int(math.ceil(T + B))
        for n in self.names:
            ox, oy = int(round(L - self.grip[n][0])), int(round(T - self.grip[n][1]))
            c = Image.new('RGBA', (W, H), (0, 0, 0, 0)); c.paste(self.im[n], (ox, oy))
            self.im[n] = c; self.grip[n] = (self.grip[n][0] + ox, self.grip[n][1] + oy)
            self.root[n] = (self.root[n][0] + ox, self.root[n][1] + oy)

    def reach_vec(self, name):
        """grip -> arm root vector (image px, before display scale): where the arm goes from the hand"""
        g, r = self.grip[name], self.root[name]
        return r[0] - g[0], r[1] - g[1]

    def draw(self, fr, name, x, y, rot=0.0, sx=1.0, sy=1.0, scale=None, image=None, mblur=None, shadow=None, opacity=1.0):
        im = image if image is not None else self.im[name]
        return put(fr, im, x, y, scale=(scale or self.scale), rot=rot, sx=sx, sy=sy, pivot=self.grip[name],
                   mblur=mblur, shadow=shadow, opacity=opacity)


class HandTrack:
    """Evaluate hand keys over time. keys: list of dicts or tuples (t, drawing, x, y[, rot[, ease[, arc]]]).
    Between keys the grip moves on an eased path (ease: 'ease'|'out'|'in'|'back'|'step'|'linear'), bowed by `arc`
    px (perpendicular, positive = up for horizontal moves) for natural arcs. The drawing changes on its key: a hard
    cut with a 2-frame squash, or, with tween=True and both drawings in the same rig, a 3-frame flow in-between.
    A fast move (> smear_px per frame) gets a smear (directional motion blur) frame."""

    def __init__(self, rig, keys, tween=False, tween_dur=0.125, smear_px=38, shadow=None, fps=24, who='hand'):
        tween = tween if isinstance(tween, bool) else {tuple(p) for p in tween}
        self.rig, self.tween, self.tween_dur, self.smear_px, self.shadow, self.fps, self.who = rig, tween, tween_dur, smear_px, shadow, fps, who
        ks = []
        for k in keys:
            if isinstance(k, dict): ks.append(dict(k))
            else:
                t, d, x, y = k[:4]
                ks.append(dict(t=t, d=d, x=x, y=y, rot=k[4] if len(k) > 4 else 0.0, ease=k[5] if len(k) > 5 else 'ease', arc=k[6] if len(k) > 6 else 0.0))
        for k in ks:
            k.setdefault('rot', 0.0); k.setdefault('ease', 'ease'); k.setdefault('arc', 0.0)
        self.keys = sorted(ks, key=lambda k: k['t'])
        self._tw = {}

    @staticmethod
    def _ease(name, u):
        return {'ease': ease, 'out': ease_out, 'in': ease_in, 'back': lambda v: back(v, 1.5), 'linear': clamp,
                'step': lambda v: 0.0 if v < 1 else 1.0, 'bounce': lambda v: back(v, 2.4)}[name](u)

    def state(self, t):
        """-> (drawing, x, y, rot, info) at time t; info has 'land' (secs since last key) and 'vel' px/frame"""
        K = self.keys
        if t <= K[0]['t']: k = K[0]; return k['d'], k['x'], k['y'], k['rot'], dict(land=0.0, vel=0.0, key=0, prev=None)
        for i in range(len(K) - 1):
            a, b = K[i], K[i + 1]
            if a['t'] <= t < b['t']:
                u = (t - a['t']) / max(1e-6, b['t'] - a['t'])
                e = self._ease(b['ease'], u)
                x = a['x'] + (b['x'] - a['x']) * e; y = a['y'] + (b['y'] - a['y']) * e
                if b['arc']:
                    dx, dy = b['x'] - a['x'], b['y'] - a['y']; L = math.hypot(dx, dy) or 1
                    nx, ny = dy / L, -dx / L
                    if ny > 0: nx, ny = -nx, -ny
                    bow = math.sin(math.pi * clamp(u)) * b['arc']; x += nx * bow; y += ny * bow
                r = a['rot'] + (b['rot'] - a['rot']) * e
                du = 1.0 / self.fps / max(1e-6, b['t'] - a['t'])
                e2 = self._ease(b['ease'], min(1.0, u + du))
                vel = math.hypot((b['x'] - a['x']) * (e2 - e), (b['y'] - a['y']) * (e2 - e))
                return a['d'], x, y, r, dict(land=t - a['t'], vel=vel, key=i, prev=K[i - 1]['d'] if i else None, nxt=b)
        k = K[-1]; return k['d'], k['x'], k['y'], k['rot'], dict(land=t - k['t'], vel=0.0, key=len(K) - 1, prev=K[-2]['d'] if len(K) > 1 else None)

    def _tween_img(self, a, b, u):
        from inbetween import tween
        q = round(u * 4) / 4
        key = (a, b, q)
        if key not in self._tw:
            ia, ib = self.rig.im[a], self.rig.im[b]
            if ia.size != ib.size:      # pad to a common canvas, grip-aligned
                return None
            self._tw[key] = tween(ia, ib, q, use_rife=False)
        return self._tw[key]

    def can_tween(self, a, b):
        """tween=True: any two drawings; tween={(a, b), ...}: only those pairs (either order); False: hard cuts"""
        if not self.tween or not a or a == b: return False
        if self.tween is True: return self.rig.im[a].size == self.rig.im[b].size
        return (a, b) in self.tween or (b, a) in self.tween

    def drawing_at(self, t):
        """name of what is on screen (a key drawing or 'a>b@u' for an in-between), for MotionLog"""
        d, x, y, r, info = self.state(t)
        if info['land'] < self.tween_dur and self.can_tween(info['prev'], d):
            return f"{info['prev']}>{d}@{round(info['land'] / self.tween_dur * 4) / 4}"
        return d

    def draw(self, fr, t, opacity=1.0):
        d, x, y, r, info = self.state(t)
        sx = sy = 1.0; img = None
        land, prev = info['land'], info['prev']
        if prev and prev != d:
            if land < self.tween_dur and self.can_tween(prev, d):
                img = self._tween_img(prev, d, land / self.tween_dur)
            elif land < 2 / self.fps:            # hard cut: squash on the new drawing
                sx, sy = 1.025, 0.97
        if land < 0.3 and info['vel'] < 1:       # follow-through wobble on landing
            r += math.sin(land * 30) * math.exp(-land * 12) * 1.6
        mb = None
        if info['vel'] > self.smear_px and info.get('nxt'):
            nx = info['nxt']; L = math.hypot(nx['x'] - x, nx['y'] - y) or 1
            mb = ((nx['x'] - x) / L * info['vel'] * 0.8, (nx['y'] - y) / L * info['vel'] * 0.8)
        self.rig.draw(fr, d, x, y, rot=r, sx=sx, sy=sy, image=img, mblur=mb, shadow=self.shadow, opacity=opacity)
        return d, x, y, r

    def visible(self, t, W, H):
        _, x, y, _, _ = self.state(t)
        return -400 < x < W + 400 and -400 < y < H + 400

    def log(self, mlog, frame, t, shoulder=None):
        """MotionLog row: the drawing on screen, at the hand's off-screen shoulder (fixed anchor)"""
        sx, sy = shoulder or (0.0, 0.0)
        mlog.mark(frame, self.who, self.drawing_at(t), sx, sy)


class verbs:
    """Action generators. Each returns HandTrack keys (dicts). Times in seconds, positions = grip in frame px.
    Chain them with + and give the result to HandTrack. Every verb uses several keys with spacing and, where the rig
    has them, several drawings, so the action reads as acting, not a sliding still."""

    @staticmethod
    def k(t, d, x, y, rot=0.0, ease='ease', arc=0.0):
        return dict(t=t, d=d, x=x, y=y, rot=rot, ease=ease, arc=arc)

    @staticmethod
    def enter(d, start, end, t0, dur=0.45, rot=(0, 0), arc=60):
        """slide in from off-screen with an overshoot settle (anticipation is the off-screen start)"""
        k = verbs.k
        return [k(t0, d, *start, rot=rot[0]), k(t0 + dur, d, *end, rot=rot[1], ease='back', arc=arc)]

    @staticmethod
    def exit(d, start, end, t0, dur=0.35, rot=0, arc=40):
        k = verbs.k
        return [k(t0, d, *start, rot=rot), k(t0 + 0.08, d, start[0] + (start[0] - end[0]) * 0.04, start[1] + (start[1] - end[1]) * 0.04, rot=rot),
                k(t0 + 0.08 + dur, d, *end, rot=rot, ease='in', arc=arc)]

    @staticmethod
    def reach(open_d, grab_d, start, target, t0, dur=0.55, rot=0):
        """open hand travels on an arc, slows in, the grab drawing lands on the target with a small push"""
        k = verbs.k; x, y = target
        return [k(t0, open_d, *start, rot=rot), k(t0 + dur * 0.8, open_d, x + 16, y - 10, rot=rot, ease='out', arc=70),
                k(t0 + dur, grab_d, x, y + 4, rot=rot, ease='ease'), k(t0 + dur + 0.1, grab_d, x, y, rot=rot)]

    @staticmethod
    def carry(d, start, end, t0, dur=0.7, rot=(0, 0), arc=90, lift=24):
        """lift (anticipation), arc across, ease in to the target"""
        k = verbs.k; sx, sy = start
        return [k(t0, d, sx, sy, rot=rot[0]), k(t0 + 0.12, d, sx, sy - lift, rot=rot[0] - 3, ease='out'),
                k(t0 + dur, d, *end, rot=rot[1], ease='ease', arc=arc)]

    @staticmethod
    def press(d, at, t0, depth=26, n=1, d_press=None, rot=0, period=0.42):
        """push down and release n times (knead, press a piece into place, tap a button)"""
        k = verbs.k; x, y = at; out = []
        for i in range(n):
            t = t0 + i * period
            out += [k(t, d, x, y, rot=rot), k(t + period * 0.18, d, x, y - depth * 0.35, rot=rot - 2, ease='out'),
                    k(t + period * 0.5, d_press or d, x, y + depth, rot=rot + 1.5, ease='in'),
                    k(t + period, d, x, y, rot=rot, ease='out')]
        return out

    @staticmethod
    def circles(ds, center, r, t0, dur, period=0.42, rot=0, squash=0.55, wobble=3.0):
        """small orbits (brush in gentle circles, whisk, stir). ds: drawings swapped every half orbit (frame-by-frame
        wrist change); r: radius px; squash: vertical/horizontal ratio of the orbit"""
        k = verbs.k; out = []; n = max(2, int(dur / period * 8))
        cx, cy = center
        for i in range(n + 1):
            a = i / 8 * 2 * math.pi; t = t0 + i * period / 8
            d = ds[(i // 4) % len(ds)]
            out.append(k(t, d, cx + r * math.cos(a), cy + r * squash * math.sin(a), rot=rot + wobble * math.sin(a), ease='linear'))
        return out

    @staticmethod
    def saw(ds, center, direction, amp, t0, strokes=4, period=0.32, rot=0):
        """back-and-forth strokes along `direction` (deg): cutting, scrubbing, short brushing strokes"""
        k = verbs.k; out = []; cx, cy = center; a = math.radians(direction)
        ux, uy = math.cos(a), -math.sin(a)
        for i in range(strokes * 2 + 1):
            s = (1 if i % 2 else -1) * amp / 2 if i else 0
            out.append(k(t0 + i * period / 2, ds[i % len(ds)], cx + ux * s, cy + uy * s, rot=rot + (1.5 if i % 2 else -1.5), ease='ease'))
        return out

    @staticmethod
    def pour(d, at, t0, angle=-55, tilt=0.35, hold=0.8, back_t=0.3):
        """tilt about the grip, hold while it pours, tilt back"""
        k = verbs.k; x, y = at
        return [k(t0, d, x, y, 0), k(t0 + 0.1, d, x + 6, y + 4, 6, 'out'), k(t0 + 0.1 + tilt, d, x, y, angle, 'back'),
                k(t0 + 0.1 + tilt + hold, d, x, y, angle * 1.04, 'linear'), k(t0 + 0.1 + tilt + hold + back_t, d, x, y, 0, 'ease')]

    @staticmethod
    def squeeze(hold_d, squeeze_d, at, t0, n=2, period=0.5, rot=0):
        """drawings swap hold -> squeeze -> hold n times with a small push on each squeeze (tube, sponge, lemon)"""
        k = verbs.k; x, y = at; out = []
        for i in range(n):
            t = t0 + i * period
            out += [k(t, hold_d, x, y, rot), k(t + period * 0.35, squeeze_d, x - 4, y + 6, rot - 2, 'out'),
                    k(t + period * 0.8, squeeze_d, x - 6, y + 8, rot - 2.5, 'linear'), k(t + period, hold_d, x, y, rot, 'ease')]
        return out

    @staticmethod
    def tap(d, at, t0, n=2, period=0.22, depth=14, rot=0):
        return verbs.press(d, at, t0, depth=depth, n=n, period=period, rot=rot)

    @staticmethod
    def crack(d, at, t0, rot=0):
        """egg crack: a sharp tap down, a beat, then a twist open"""
        k = verbs.k; x, y = at
        return [k(t0, d, x, y - 40, rot), k(t0 + 0.12, d, x, y + 6, rot, 'in'), k(t0 + 0.2, d, x, y - 4, rot, 'out'),
                k(t0 + 0.42, d, x, y, rot + 25, 'back'), k(t0 + 0.7, d, x, y, rot + 22, 'linear')]

    @staticmethod
    def point(d, at, t0, n=2, period=0.5, amp=18, rot=0):
        """emphatic point / thumbs: little up-down beats with overshoot"""
        k = verbs.k; x, y = at; out = []
        for i in range(n):
            t = t0 + i * period
            out += [k(t, d, x, y, rot), k(t + period * 0.3, d, x, y - amp, rot - 3, 'out'), k(t + period, d, x, y, rot, 'back')]
        return out
