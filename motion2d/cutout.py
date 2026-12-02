"""Cut-out rig: Moho / Toon Boom style puppet animation from layered drawings (docs/ANIMATION_METHODS.md).

This is how TV cut-out cartoons are made: the character is drawn ONCE as separate parts (torso, head, jaw,
upper arm, forearm, hand, eyes, mouth shapes...), each part has a pivot (shoulder, elbow, neck), parts are
parented into a tree, and the animator keys POSES. Between poses the rig interpolates with easing,
anticipation and overshoot, on twos. Mouths, eyes and hands are SWAP sets (different drawings of the same
part), exactly like replacement animation.

  from cutout import Rig, Act, split_parts
  rig = Rig.load('char/rig.json')                    # parts, pivots, parents, swaps, poses
  act = Act(rig, [(0.0, 'rest'), (1.2, 'point'), (3.0, 'rest')])   # pose-to-pose, antic + overshoot auto
  im = rig.draw(act.at(t), t)                        # RGBA canvas (rig.size)

rig.json:
  {"size": [900, 1200], "root": "torso", "at": [450, 1150],
   "parts": {"torso": {"img": "torso.png", "pivot": [200, 520]},
             "head":  {"img": "head.png",  "pivot": [150, 290], "parent": "torso", "at": [205, 40], "z": 5},
             "mouth": {"swap": {"rest": "m_rest.png", "A": "m_A.png", "O": "m_O.png", "E": "m_E.png", "M": "m_M.png"},
                       "pivot": [40, 20], "parent": "head", "at": [150, 220], "z": 6},
             "eyes":  {"swap": {"open": "e_open.png", "half": "e_half.png", "shut": "e_shut.png"}, ...},
             "arm_r": {"img": "uparm.png", "pivot": [30, 20], "parent": "torso", "at": [330, 60], "z": 2},
             "fore_r": {"img": "forearm.png", "pivot": [25, 15], "parent": "arm_r", "at": [30, 230], "z": 3}},
   "poses": {"rest": {}, "point": {"arm_r": {"rot": -70}, "fore_r": {"rot": -20}, "head": {"rot": 4}},
             "shrug": {"arm_r": {"rot": 25}, "head": {"rot": -6, "y": -6}}}}
  A pose sets channels per part: rot (deg, about its pivot), x, y (offset px), sx, sy (scale), swap (drawing).

Every frame should also go through acting.MotionLog: rig.log_name(state) gives a drawing id that changes when
the pose changes, so motion_qa.py --check can verify holds."""
import json, math, os
import numpy as np, cv2
from PIL import Image

STEP = 1 / 12


def _ease(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)


def _load_rgba(p):
    return np.asarray(Image.open(p).convert('RGBA')).astype(np.float32)


def _premul(a):
    a = a.copy(); a[..., :3] *= a[..., 3:4] / 255.0; return a


def _M(tx, ty, rot=0.0, sx=1.0, sy=1.0):
    """3x3 matrix: scale, rotate (deg, screen clockwise = positive), then translate"""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return np.array([[c * sx, -s * sy, tx], [s * sx, c * sy, ty], [0, 0, 1]], np.float64)


class Rig:
    CH = ('rot', 'x', 'y', 'sx', 'sy')

    def __init__(self, spec, base='.'):
        self.spec, self.base = spec, base
        self.W, self.H = spec['size']; self.parts = spec['parts']; self.poses = spec.get('poses', {'rest': {}})
        self.root = spec.get('root') or next(n for n, p in self.parts.items() if not p.get('parent'))
        self.img = {}
        for n, p in self.parts.items():
            if 'swap' in p:
                self.img[n] = {k: _premul(_load_rgba(os.path.join(base, v))) for k, v in p['swap'].items()}
            else:
                self.img[n] = {'_': _premul(_load_rgba(os.path.join(base, p['img'])))}
        self.order = sorted(self.parts, key=lambda n: self.parts[n].get('z', 0))
        kids = {}
        for n, p in self.parts.items(): kids.setdefault(p.get('parent'), []).append(n)
        self.kids = kids
        self._check()

    def _check(self):
        for n, p in self.parts.items():
            assert 'pivot' in p, f'part {n}: needs a pivot (the joint it rotates around)'
            if p.get('parent'): assert p['parent'] in self.parts, f'part {n}: unknown parent {p["parent"]}'
        for pn, pose in self.poses.items():
            for n in pose: assert n in self.parts, f'pose {pn}: unknown part {n}'

    @classmethod
    def load(cls, path):
        return cls(json.load(open(path)), os.path.dirname(os.path.abspath(path)))

    # ---------------------------------------------------------------- state
    def pose(self, name):
        st = {}
        for n, p in self.parts.items():
            d = self.poses.get(name, {}).get(n, {})
            st[n] = {'rot': d.get('rot', 0.0), 'x': d.get('x', 0.0), 'y': d.get('y', 0.0),
                     'sx': d.get('sx', 1.0), 'sy': d.get('sy', 1.0),
                     'swap': d.get('swap', p.get('default', next(iter(p['swap'])) if 'swap' in p else '_'))}
        return st

    @staticmethod
    def mix(a, b, u):
        """interpolate two states; u may overshoot past 1 (follow-through) or dip below 0 (anticipation)"""
        out = {}
        for n in a:
            out[n] = {k: a[n][k] + (b[n][k] - a[n][k]) * u for k in Rig.CH}
            out[n]['swap'] = b[n]['swap'] if u >= 0.5 else a[n]['swap']
        return out

    def log_name(self, st, q=6.0):
        """drawing id for MotionLog: changes whenever the pose visibly changes"""
        return '|'.join(f"{n}:{round(s['rot'] / q)}:{round(s['x'] / q)}:{round(s['y'] / q)}:{s['swap']}" for n, s in sorted(st.items()))

    # ---------------------------------------------------------------- draw
    def world(self, st):
        """world matrix per part (part image px -> canvas px)"""
        Wm = {}
        root_at = self.spec.get('at', [self.W / 2, self.H])

        def walk(n, parent_M):
            p, s = self.parts[n], st[n]
            at = p.get('at', root_at if n == self.root else [0, 0])
            local = _M(at[0] + s['x'], at[1] + s['y'], s['rot'], s['sx'], s['sy']) @ _M(-p['pivot'][0], -p['pivot'][1])
            Wm[n] = parent_M @ local
            for k in self.kids.get(n, []): walk(k, Wm[n])
        walk(self.root, np.eye(3))
        return Wm

    def draw(self, st, canvas=None):
        """RGBA PIL image of the rig in state st"""
        acc = np.zeros((self.H, self.W, 4), np.float32) if canvas is None else _premul(np.asarray(canvas.convert('RGBA')).astype(np.float32))
        Wm = self.world(st)
        for n in self.order:
            src = self.img[n].get(st[n]['swap']) if 'swap' in self.parts[n] else self.img[n]['_']
            if src is None: raise KeyError(f'part {n}: no swap drawing "{st[n]["swap"]}"')
            lay = cv2.warpAffine(src, Wm[n][:2].astype(np.float32), (self.W, self.H), flags=cv2.INTER_LINEAR,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
            a = lay[..., 3:4] / 255.0
            acc = lay + acc * (1 - a)
        out = acc.copy(); al = np.clip(out[..., 3:4], 1e-3, 255) / 255.0
        out[..., :3] = np.where(out[..., 3:4] > 0, out[..., :3] / al, 0)
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGBA')


class Act:
    """Pose-to-pose timeline, the way a key animator works: keys = [(t, pose_name), ...] or
    [(t, pose_name, {'dur': 0.4, 'antic': 0.12, 'over': 0.1})]. Each change gets an anticipation dip
    (a small move the other way), the main move with easing, an overshoot past the pose and a settle.
    Everything is snapped to twos (12 drawings/s). Secondary motion: breath on the root, follow-through lag
    on child parts, auto blinks on a swap part named 'eyes' and lip-sync on 'mouth' via visemes(t)->name."""

    def __init__(self, rig, keys, breath=0.012, blink=True, visemes=None, lag=0.05, seed=3):
        self.rig = rig; self.keys = sorted([(k[0], k[1], (k[2] if len(k) > 2 else {})) for k in keys])
        self.breath, self.visemes, self.lag = breath, visemes, lag
        rs = np.random.RandomState(seed); self.blinks = []; t = rs.uniform(1.0, 2.5)
        while blink and t < 3600: self.blinks.append(t); t += rs.uniform(2.0, 5.0)
        self.cache = {}
        depth = {}
        def d(n):
            if n not in depth: p = rig.parts[n].get('parent'); depth[n] = 0 if not p else d(p) + 1
            return depth[n]
        self.depth = {n: d(n) for n in rig.parts}

    def _state(self, n_t):
        if n_t in self.cache: return self.cache[n_t]
        st = self.cache[n_t] = self.rig.pose(n_t); return st

    def _curve(self, u, antic, over):
        """0..1 time -> pose blend with anticipation (<0) and overshoot (>1), settling to 1"""
        if u <= 0: return 0.0
        if u < 0.25: return -antic * math.sin(u / 0.25 * math.pi / 2)
        if u < 0.7: v = _ease((u - 0.25) / 0.45); return -antic + (1 + over + antic) * v
        v = (u - 0.7) / 0.3; return 1 + over * (1 - _ease(v)) if v < 1 else 1.0

    def at(self, t):
        t = int(t / STEP) * STEP                       # on twos
        prev_name, cur = self.keys[0][1], self.keys[0]
        for k in self.keys:
            if k[0] <= t: cur = k
        i = self.keys.index(cur); prev_name = self.keys[i - 1][1] if i > 0 else cur[1]
        o = cur[2]; dur = o.get('dur', 0.45); antic = o.get('antic', 0.12); over = o.get('over', 0.10)
        A, B = self._state(prev_name), self._state(cur[1])
        st = {}
        for n in A:                                    # follow-through: deeper parts start later
            u = (t - cur[0] - self.lag * self.depth[n]) / dur
            w = self._curve(u, antic, over) if u < 1 else 1.0
            st[n] = Rig.mix({n: A[n]}, {n: B[n]}, w)[n]
        r = self.rig.root
        st[r]['sy'] *= 1 + self.breath * math.sin(t * 2 * math.pi / 3.2)
        st[r]['sx'] *= 1 - self.breath * 0.5 * math.sin(t * 2 * math.pi / 3.2)
        if 'eyes' in st and 'swap' in self.rig.parts['eyes']:
            sw = self.rig.parts['eyes']['swap']
            for b in self.blinks:
                dt = t - b
                if 0 <= dt < 0.25:
                    st['eyes']['swap'] = 'shut' if 0.08 <= dt < 0.17 and 'shut' in sw else ('half' if 'half' in sw else 'shut'); break
        if self.visemes and 'mouth' in st:
            v = self.visemes(t)
            if v and v in self.rig.parts['mouth'].get('swap', {}): st['mouth']['swap'] = v
        return st


# ---------------------------------------------------------------- one picture -> parts
def split_parts(image, masks, out_dir, inpaint_px=18):
    """Cut a single character drawing into rig parts.
    image: path to an RGBA (or keyed) full character. masks: {part: [[x,y], ...] polygon in image px}, listed
    back to front. Each part is cut out with a small overlap; the area a part covered on the parts BEHIND it is
    filled (inpaint) so rotating a limb never shows a hole. Writes <part>.png (full canvas size, keeps
    registration) and returns {part: path}. Then set pivots in rig.json (shoulder, elbow, neck...).
    For the best result generate the parts directly (each limb on #00FF00, same scale) and key them with
    posepack.chroma_key; split_parts is the fallback when only one picture exists."""
    os.makedirs(out_dir, exist_ok=True)
    src = np.asarray(Image.open(image).convert('RGBA')).copy(); H, W = src.shape[:2]
    names = list(masks); paths = {}; cover = np.zeros((H, W), np.uint8)
    polys = {n: np.array(masks[n], np.int32) for n in names}
    for i, n in enumerate(names):
        m = np.zeros((H, W), np.uint8); cv2.fillPoly(m, [polys[n]], 255)
        m = cv2.dilate(m, np.ones((5, 5), np.uint8))
        part = src.copy(); part[..., 3] = (part[..., 3].astype(np.float32) * (m / 255.0)).astype(np.uint8)
        front = np.zeros((H, W), np.uint8)
        for f in names[i + 1:]: cv2.fillPoly(front, [polys[f]], 255)
        own = ((src[..., 3] > 40) & (m > 0) & (front == 0)).astype(np.uint8) * 255
        # what this part really covers behind the front parts: its own silhouette, closed over small gaps
        # (shoulder, neck), NOT the whole front-part area (that would leave a blob where an arm hung)
        k = max(9, inpaint_px | 1)
        closed = cv2.morphologyEx(own, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k * 2 + 1, k * 2 + 1)))
        reach = closed | cv2.dilate(own, np.ones((9, 9), np.uint8))          # + a 4 px overlap under every joint
        hole = cv2.bitwise_and(cv2.bitwise_and(front, m), reach) & ((src[..., 3] > 40).astype(np.uint8) * 255)
        part[..., 3] = np.where(front > 0, 0, part[..., 3])
        if hole.any():                                 # fill what front parts hide, from this part's own colours
            base = np.ascontiguousarray(part[..., :3]); dark = (base.max(-1) < 70) & (own > 0)
            fill_mask = cv2.dilate(hole, np.ones((5, 5), np.uint8)) | (dark & (cv2.dilate(hole, np.ones((15, 15), np.uint8)) > 0)).astype(np.uint8) * 255
            rgb = cv2.inpaint(base, fill_mask, inpaint_px, cv2.INPAINT_NS)
            part[..., :3] = np.where(hole[..., None] > 0, rgb, part[..., :3])
            part[..., 3] = np.where(hole > 0, 255, part[..., 3])
        p = os.path.join(out_dir, f'{n}.png'); Image.fromarray(part, 'RGBA').save(p); paths[n] = p
        cover |= m
    return paths
