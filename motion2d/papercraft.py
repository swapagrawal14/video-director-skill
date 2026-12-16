"""Paper-craft stop-motion kit (docs/PAPERCRAFT.md): layered paper cut-outs with real cast shadows and depth, a paper hand
that places and removes pieces, stop-motion cadence with per-piece jitter, pop-up-book builds and a camera push through
a frame into a new layered scene. Raster only: image-model cut-outs or code masks, paper texture from textures.py.

What makes the look (from a frame-by-frame study of a paper-craft reference, see docs/PAPERCRAFT.md "Why it works"):
  * every piece is a separate sheet with THICKNESS (a lit top edge, a darker cut edge) and a cast shadow whose offset and
    softness grow with the gap to what is underneath, from ONE key light (top-left), so depth reads instantly
  * light comes through cut-outs (warm glow behind windows), the backdrop is matte paper with a soft vignette
  * the world is built on camera: pieces pop up from behind a sill like a pop-up book, back to front, in a few
    stepped increments, then wobble once
  * stop-motion cadence: the picture changes on twos/threes (~12 fps) and every piece sits a hair differently on each
    drawing (hand-placed), with a tiny light flicker. Smooth 24 fps motion kills the look
  * a paper hand enters, places / presses / removes a piece, and leaves; the camera pushes through a frame (window,
    mouth, door) and the next layered scene rises in

    import sys; sys.path.insert(0, 'motion2d')
    from papercraft import paperify, paper_shape, PaperStage, StopMo, popup, wavy_strip_mask
    gum = paper_shape(wavy_strip_mask(1000, 260, amp=30, seed=2), '#E98A93')      # code mask -> paper piece
    implant = paperify(Image.open('implant.png'))                                 # image-model cut-out -> paper piece
    stage = PaperStage(1080, 1920, backdrop=textures.paper(1080, 1920, '#24414F'), stopmo=StopMo(12))
    layers = [dict(id='bone', im=bone, x=540, y=1300, z=1), dict(id='gum', im=gum, x=540, y=1180, z=2, **popup(t, 0.4))]
    fr = stage.render(layers, t, cam=dict(zoom=1.0))                              # float32 RGB frame
Credit: Dr. Swapnil Agrawal.
"""
import math
import zlib

import cv2
import numpy as np
from PIL import Image, ImageDraw

from comp import put, as_rgba, canvas
from motion import back, clamp, ease, ease_out
import textures as tx


# ---------------------------------------------------------------- paper pieces
def paperify(im, grain=0.9, bevel=1.0, edge=3, thickness=4, seed=0, light=(-0.7, -0.7), tint=None, saturate=1.0):
    """Turn an RGBA cut-out into a paper piece: paper tooth + fibres multiplied in, a lit bevel on the edges facing the
    light and a darker one away from it, and a visible card thickness (a darker rim offset away from the light).
    Returns a padded RGBA (centre unchanged)."""
    a = as_rgba(im).astype(np.float32)
    pad = thickness + edge + 4
    a = np.pad(a, ((pad, pad), (pad, pad), (0, 0)))
    h, w = a.shape[:2]
    rgb, al = a[..., :3], a[..., 3] / 255.0
    if tint is not None:
        rgb = rgb * (1 - tint[3]) + np.array(tint[:3], np.float32) * tint[3]
    if saturate != 1.0:
        Y = rgb @ np.array([0.3, 0.59, 0.11], np.float32); rgb = Y[..., None] + (rgb - Y[..., None]) * saturate
    rgb = rgb * tx.paper_grain(w, h, seed, grain)[..., None]
    if bevel:
        m = cv2.GaussianBlur(al, (0, 0), max(1.0, edge * 0.7))
        gx = cv2.Sobel(m, cv2.CV_32F, 1, 0, ksize=3); gy = cv2.Sobel(m, cv2.CV_32F, 0, 1, ksize=3)
        lx, ly = light; lam = (gx * -lx + gy * -ly)              # >0 on edges facing the light
        rim = np.clip(1 - np.abs(m - 0.5) * 2, 0, 1) * (al > 0.02)
        shade = np.clip(lam * 2.2, -1, 1) * rim * bevel
        rgb = rgb + np.where(shade > 0, shade * 70, shade * 55)[..., None]
    out_a = al.copy()
    if thickness:
        dx, dy = int(round(-light[0] * thickness)), int(round(-light[1] * thickness))
        M = np.float32([[1, 0, dx], [0, 1, dy]])
        side = cv2.warpAffine(al, M, (w, h))
        side_only = np.clip(side - al, 0, 1)
        side_col = rgb.mean((0, 1)) if al.sum() == 0 else (rgb * al[..., None]).sum((0, 1)) / max(1, al.sum())
        rgb = rgb * (1 - side_only[..., None]) + (side_col * 0.62)[None, None] * side_only[..., None]
        out_a = np.maximum(al, side)
    rgb = np.where(out_a[..., None] > 0, rgb, 0)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), np.clip(out_a, 0, 1) * 255]).astype(np.uint8))


def paper_shape(mask, color, grain=0.9, bevel=1.0, thickness=4, seed=0, holes=None, **kw):
    """A code mask (PIL 'L' or float array 0..1) + a colour -> a paper piece (paperify). holes: optional mask cut out."""
    m = np.asarray(mask, np.float32)
    if m.max() > 1.5: m = m / 255.0
    if holes is not None:
        hm = np.asarray(holes, np.float32); hm = hm / 255.0 if hm.max() > 1.5 else hm; m = m * (1 - hm)
    h, w = m.shape
    rgba = np.zeros((h, w, 4), np.uint8); rgba[..., :3] = tx.rgb(color); rgba[..., 3] = (m * 255).astype(np.uint8)
    return paperify(Image.fromarray(rgba), grain=grain, bevel=bevel, thickness=thickness, seed=seed, **kw)


def _ss(w, h, k=3):
    im = Image.new('L', (w * k, h * k), 0); return im, ImageDraw.Draw(im), k


def _down(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def wavy_strip_mask(w, h, amp=24, waves=3.0, seed=0, notch=None, top_only=True):
    """horizontal paper strip with a wavy top edge (gums, hills, waves). notch=(x_center, width, depth) cuts a U."""
    im, d, k = _ss(w, h); rs = np.random.default_rng(seed); ph = rs.uniform(0, 6.28)
    pts = []
    for i in range(0, w * k + 1, 6):
        x = i / k; y = amp * (1 + math.sin(x / w * waves * 2 * math.pi + ph)) / 2 + amp * 0.15
        if notch:
            nx, nw, nd = notch; u = (x - nx) / (nw / 2)
            if abs(u) < 1: y += nd * math.sqrt(1 - u * u)
        pts.append((i, y * k))
    pts += [(w * k, h * k), (0, h * k)]
    d.polygon(pts, fill=255)
    return _down(im, w, h)


def rounded_mask(w, h, r=0.12):
    im, d, k = _ss(w, h); d.rounded_rectangle([0, 0, w * k - 1, h * k - 1], radius=int(min(w, h) * k * r), fill=255); return _down(im, w, h)


def ellipse_mask(w, h):
    im, d, k = _ss(w, h); d.ellipse([0, 0, w * k - 1, h * k - 1], fill=255); return _down(im, w, h)


def star_mask(size, points=5, inner=0.45):
    im, d, k = _ss(size, size); c = size * k / 2; R = c * 0.96
    pts = [(c + (R if i % 2 == 0 else R * inner) * math.sin(i * math.pi / points), c - (R if i % 2 == 0 else R * inner) * math.cos(i * math.pi / points)) for i in range(points * 2)]
    d.polygon(pts, fill=255); return _down(im, size, size)


def cloud_mask(w, h, puffs=5, seed=0):
    im, d, k = _ss(w, h); rs = np.random.default_rng(seed)
    d.rounded_rectangle([w * k * 0.08, h * k * 0.55, w * k * 0.92, h * k * 0.98], radius=int(h * k * 0.22), fill=255)
    for i in range(puffs):
        cx = w * k * (0.18 + 0.64 * i / max(1, puffs - 1)); r = h * k * rs.uniform(0.28, 0.45)
        d.ellipse([cx - r, h * k * 0.62 - r * 1.3, cx + r, h * k * 0.62 + r * 0.7], fill=255)
    return _down(im, w, h)


def porous_mask(w, h, density=0.0018, rmin=4, rmax=14, seed=0):
    """random round pores (cancellous bone, sponge, cheese) as a holes mask"""
    im, d, k = _ss(w, h); rs = np.random.default_rng(seed)
    for _ in range(int(w * h * density / 10)):
        x, y, r = rs.uniform(0, w) * k, rs.uniform(0, h) * k, rs.uniform(rmin, rmax) * k
        d.ellipse([x - r, y - r * 0.8, x + r, y + r * 0.8], fill=255)
    return _down(im, w, h)


# ---------------------------------------------------------------- cadence
class StopMo:
    """Stop-motion clock: time snaps to `fps` drawings per second (12 = on twos at 24 fps out); every piece gets its own
    tiny jitter per drawing (it was re-placed by hand), the light flickers a hair.
      q(t)          snapped time      step(t) drawing index
      jit(id, t)    (dx, dy, drot) for that piece on that drawing (0 for id=None)
      flicker(t)    brightness multiplier"""

    def __init__(self, fps=12, amp=1.3, rot=0.35, flicker=0.018, seed=7, hold_every=0):
        self.fps, self.amp, self.rot, self.fl, self.seed, self.hold_every = fps, amp, rot, flicker, seed, hold_every

    def step(self, t): return int(math.floor(t * self.fps + 1e-6))

    def q(self, t): return self.step(t) / self.fps

    def jit(self, pid, t):
        if pid is None or not self.amp: return 0.0, 0.0, 0.0
        h = (zlib.crc32(str(pid).encode()) & 0xffff) * 7919 + self.step(t) * 104729 + self.seed
        r = np.random.default_rng(h)
        return r.uniform(-self.amp, self.amp), r.uniform(-self.amp, self.amp), r.uniform(-self.rot, self.rot)

    def flicker(self, t):
        k = self.step(t); return 1 + self.fl * math.sin(k * 2.71) * math.sin(k * 1.37 + 0.4)


def popup(t, t0, dur=0.5, rise=None, overshoot=1.08, hinge='bottom', h=None):
    """Pop-up-book rise for a layer dict: returns {'sy': .., 'dy': .., 'opacity': ..} to ** into the layer.
    The piece unfolds from its bottom edge (sy 0 -> 1 with overshoot) and lifts `rise` px. Combine with StopMo for
    the stepped look."""
    u = clamp((t - t0) / dur)
    if u <= 0: return dict(sy=0.001, dy=0.0, opacity=0.0)
    g = back(u, 1.7) if overshoot else ease_out(u)
    sy = max(0.001, g)
    out = dict(sy=sy, opacity=1.0, dy=0.0)
    if h: out['dy'] = (1 - sy) * h / 2 if hinge == 'bottom' else -(1 - sy) * h / 2
    if rise: out['dy'] += (1 - ease_out(u)) * rise
    return out


def fold_down(t, t0, dur=0.4, h=None):
    """the reverse: a piece folds flat to its base (end of the reference), stepped by StopMo"""
    u = clamp((t - t0) / dur)
    sy = max(0.001, 1 - ease(u) * 1.0)
    return dict(sy=sy, dy=((1 - sy) * h / 2) if h else 0.0, opacity=1.0 if u < 1 else 0.0)


# ---------------------------------------------------------------- stage
class PaperStage:
    """Composites paper layers back to front with depth-driven cast shadows, stop-motion jitter, backlight glow and a
    parallax camera that can push THROUGH a frame.

    layer dict keys: im (PIL RGBA), x, y (centre, stage px), z (height above the backdrop; bigger = nearer),
      optional id (for jitter), scale, rot, sx, sy, dx, dy, opacity, pivot, shadow (False to skip), glow
      (glow=(color, radius, strength) draws a warm light behind the piece's holes/edges, e.g. lit windows).
    cam: dict(cx, cy, zoom, par): zoom about (cx, cy); a layer at depth z scales by 1 + (zoom - 1) * (1 + par * z),
      so near layers rush past first (push-through), and x/y follow the same law (parallax).
    light: unit vector the shadows are thrown along (screen px), from a key light at top-left by default."""

    def __init__(self, W, H, backdrop=None, light=(0.55, 0.83), shadow_px=12.0, shadow_blur=5.0, shadow_op=0.42,
                 shadow_color=(28, 18, 12), stopmo=None, vignette=0.28, grain=4.0):
        self.W, self.H = W, H
        self.bg = np.asarray(backdrop, np.float32) if backdrop is not None else canvas(W, H, '#2C4A5A')
        self.light, self.spx, self.sbl, self.sop, self.scol = light, shadow_px, shadow_blur, shadow_op, shadow_color
        self.stopmo = stopmo
        self.V = tx.vignette_mask(W, H, vignette) if vignette else None
        self.G = tx.GrainBank(W, H, grain, n=6, seed=11, chroma=0.15) if grain else None

    def _cam(self, L, cam):
        if not cam: return L['x'], L['y'], 1.0
        z = L.get('z', 0); zoom = cam.get('zoom', 1.0); par = cam.get('par', 0.0)
        cx, cy = cam.get('cx', self.W / 2), cam.get('cy', self.H / 2)
        k = 1 + (zoom - 1) * (1 + par * z)
        ox, oy = cam.get('ox', 0.0), cam.get('oy', 0.0)
        return cx + (L['x'] - cx) * k + ox * (1 + par * z * 0.5), cy + (L['y'] - cy) * k + oy * (1 + par * z * 0.5), k

    def render(self, layers, t, cam=None, backdrop=True, base=None):
        """base: draw onto this frame instead of the backdrop (layer passes: jaw under a camera, tags on top)"""
        fr = base.copy() if base is not None else (self.bg.copy() if backdrop else np.zeros((self.H, self.W, 3), np.float32))
        if cam and backdrop and base is None and cam.get('zoom', 1.0) != 1.0:
            z = 1 + (cam['zoom'] - 1) * 0.35
            M = cv2.getRotationMatrix2D((cam.get('cx', self.W / 2), cam.get('cy', self.H / 2)), 0, z)
            fr = cv2.warpAffine(fr, M, (self.W, self.H), borderMode=cv2.BORDER_REFLECT)
        prev_z = 0.0
        for L in sorted(layers, key=lambda l: l.get('z', 0)):
            if L.get('opacity', 1.0) <= 0.002: prev_z = L.get('z', prev_z); continue
            x, y, k = self._cam(L, cam)
            jx = jy = jr = 0.0
            if self.stopmo and L.get('jitter', True): jx, jy, jr = self.stopmo.jit(L.get('id'), t)
            gap = max(0.5, L.get('z', 0) - L.get('z_under', prev_z if L.get('z', 0) > prev_z else L.get('z', 0) - 1))
            gap = L.get('gap', gap)
            sh = None
            if L.get('shadow', True):
                off = self.spx * gap * k
                sh = (self.light[0] * off, self.light[1] * off, self.sbl * (0.6 + gap * 0.5) * k, self.sop)
            sc = L.get('scale', 1.0) * k
            if L.get('glow'):
                col, rad, stg = L['glow']; tmp = np.zeros_like(fr)
                put(tmp, L['im'], x + L.get('dx', 0) * k + jx, y + L.get('dy', 0) * k + jy, scale=sc * 1.01, rot=L.get('rot', 0) + jr,
                    sx=L.get('sx'), sy=L.get('sy'), pivot=L.get('pivot'), tint=(*tx.rgb(col), 1.0))
                g = cv2.GaussianBlur(tmp, (0, 0), rad * k) * stg
                fr = 255 - (255 - fr) * (1 - np.clip(g / 255, 0, 1))       # screen
            put(fr, L['im'], x + L.get('dx', 0) * k + jx, y + L.get('dy', 0) * k + jy, scale=sc, rot=L.get('rot', 0) + jr,
                sx=L.get('sx'), sy=L.get('sy'), opacity=L.get('opacity', 1.0), pivot=L.get('pivot'), shadow=sh,
                shadow_color=self.scol, blur=L.get('blur', 0.0))
            prev_z = L.get('z', 0)
        return fr

    def finish(self, fr, t):
        """flicker + vignette + grain, uint8 RGB"""
        f = self.stopmo.flicker(t) if self.stopmo else 1.0
        step = self.stopmo.step(t) if self.stopmo else int(t * 24)
        fr = fr * f
        if self.V is not None: fr = fr * self.V
        if self.G is not None: fr = self.G.apply(fr, step)
        return np.clip(fr, 0, 255).astype(np.uint8)


def push_through(t, t0, dur, cx, cy, zoom_to=6.0, par=0.25):
    """camera dict for a push through a frame centred at (cx, cy): zoom 1 -> zoom_to, ease-in then hard (the
    reference's push through the window). After it, cut to the next scene rising in."""
    u = clamp((t - t0) / dur)
    z = 1 + (zoom_to - 1) * (u ** 2.2)
    return dict(cx=cx, cy=cy, zoom=z, par=par)
