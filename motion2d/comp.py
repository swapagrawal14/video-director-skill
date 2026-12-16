"""Fast sub-pixel layer compositing for the collage / paper-craft / flat-hands kits (raster only).

Frames are float32 RGB numpy arrays (H, W, 3) in 0..255. Layers are PIL RGBA images (or (h, w, 4) uint8 arrays).
put() places a layer by its centre (or by a pivot pixel) with scale, rotation, opacity, gaussian blur, a directional
motion blur and an optional soft drop shadow, using one cv2.warpAffine on premultiplied RGBA (no dark fringes).

    from comp import put, canvas, to_pil, Layer
    fr = canvas(1080, 1920, '#C8643C')                     # or np.asarray(textures.paper(...), np.float32)
    put(fr, im, 540, 900, scale=1.1, rot=-4, shadow=(10, 14, 12, 0.35), mblur=(0, 40))
    put(fr, hand, 900, 1100, pivot=(1180, 260))            # pivot pixel of the layer lands on (900, 1100)
    out = to_pil(fr)

Credit: Dr. Swapnil Agrawal.
"""
import math

import cv2
import numpy as np
from PIL import Image


def _hex(c):
    if isinstance(c, str):
        c = c.lstrip('#'); return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(c[:3])


def canvas(w, h, color='#000000'):
    return np.ones((h, w, 3), np.float32) * np.array(_hex(color), np.float32)


def to_pil(fr):
    return Image.fromarray(np.clip(fr + 0.5, 0, 255).astype(np.uint8))


def as_rgba(im):
    if isinstance(im, Image.Image): return np.asarray(im.convert('RGBA'))
    return im


_PM = {}


def premul(im):
    """RGBA uint8 -> premultiplied float32 (h, w, 4), cached by object id while the layer is alive"""
    key = id(im)
    hit = _PM.get(key)
    if hit is not None and hit[0] is im: return hit[1]
    a = as_rgba(im).astype(np.float32)
    al = a[..., 3:4] / 255.0
    pm = np.concatenate([a[..., :3] * al, al], -1)
    if len(_PM) > 256: _PM.clear()
    _PM[key] = (im, pm)
    return pm


def _motion_kernel(dx, dy):
    L = int(max(abs(dx), abs(dy)))
    if L < 2: return None
    k = np.zeros((2 * L + 1, 2 * L + 1), np.float32)
    cv2.line(k, (L - int(dx / 2), L - int(dy / 2)), (L + int(dx / 2), L + int(dy / 2)), 1.0, 1)
    return k / max(1e-6, k.sum())


def put(fr, im, x, y, scale=1.0, rot=0.0, opacity=1.0, pivot=None, sx=None, sy=None, blur=0.0, mblur=None,
        shadow=None, shadow_color=(20, 14, 10), tint=None):
    """Composite layer `im` onto frame `fr` in place.
    x, y      where the layer's centre (or `pivot` pixel) lands, in frame pixels (floats ok)
    scale     uniform scale; sx/sy multiply it per axis (squash & stretch)
    rot       degrees, counter-clockwise, about the centre/pivot
    blur      gaussian blur sigma in frame px (blur-in type, depth of field)
    mblur     (dx, dy) directional motion blur length in frame px
    shadow    (dx, dy, blur, opacity) soft drop shadow drawn first
    tint      (r, g, b, amount) colour wash (flash frames, silhouettes)
    Returns the bounding box touched (x0, y0, x1, y1) or None."""
    if opacity <= 0.002: return None
    pm = premul(im)
    h, w = pm.shape[:2]
    if h == 0 or w == 0: return None
    px, py = (w / 2.0, h / 2.0) if pivot is None else pivot
    ssx, ssy = scale * (sx if sx is not None else 1.0), scale * (sy if sy is not None else 1.0)
    if ssx <= 0.001 or ssy <= 0.001: return None
    a = math.radians(rot); c, s = math.cos(a), math.sin(a)
    # forward map: p' = R * S * (p - pivot) + (x, y)   (y down, rot ccw on screen)
    M = np.array([[c * ssx, s * ssy, 0.0], [-s * ssx, c * ssy, 0.0]], np.float32)
    M[:, 2] = np.array([x, y], np.float32) - M[:, :2] @ np.array([px, py], np.float32)
    corners = np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], np.float32) @ M.T
    pad = int(3 * blur + (max(abs(mblur[0]), abs(mblur[1])) if mblur else 0) + 4)
    sh_pad = 0
    if shadow: sh_pad = int(abs(shadow[0]) + abs(shadow[1]) + 3 * shadow[2] + 4)
    H, W = fr.shape[:2]
    x0 = max(0, int(math.floor(corners[:, 0].min())) - pad - sh_pad); x1 = min(W, int(math.ceil(corners[:, 0].max())) + pad + sh_pad)
    y0 = max(0, int(math.floor(corners[:, 1].min())) - pad - sh_pad); y1 = min(H, int(math.ceil(corners[:, 1].max())) + pad + sh_pad)
    if x1 <= x0 or y1 <= y0: return None
    M2 = M.copy(); M2[0, 2] -= x0; M2[1, 2] -= y0
    flags = cv2.INTER_LINEAR if max(ssx, ssy) >= 0.6 else cv2.INTER_AREA
    out = cv2.warpAffine(pm, M2, (x1 - x0, y1 - y0), flags=flags, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    if blur > 0.3: out = cv2.GaussianBlur(out, (0, 0), blur)
    if mblur:
        k = _motion_kernel(*mblur)
        if k is not None: out = cv2.filter2D(out, -1, k)
    if tint:
        r, g, b, amt = tint
        out[..., :3] = out[..., :3] * (1 - amt) + np.array([r, g, b], np.float32) * out[..., 3:4] * amt
    region = fr[y0:y1, x0:x1]
    if shadow:
        dx, dy, sb, so = shadow
        sa = out[..., 3]
        Ms = np.float32([[1, 0, dx], [0, 1, dy]])
        sa = cv2.warpAffine(sa, Ms, (x1 - x0, y1 - y0), borderValue=0)
        if sb > 0.3: sa = cv2.GaussianBlur(sa, (0, 0), sb)
        sa = (sa * so * opacity)[..., None]
        region[:] = region * (1 - sa) + np.array(shadow_color, np.float32) * sa
    al = out[..., 3:4] * opacity
    region[:] = region * (1 - al) + out[..., :3] * opacity
    return (x0, y0, x1, y1)


class Layer:
    """small convenience holder: an RGBA image + a pivot, so props and hands can be placed by an anchor"""

    def __init__(self, im, pivot=None, name=''):
        self.im = im if isinstance(im, Image.Image) else Image.fromarray(im)
        self.w, self.h = self.im.size
        self.pivot = pivot or (self.w / 2, self.h / 2); self.name = name

    def put(self, fr, x, y, **kw):
        kw.setdefault('pivot', self.pivot)
        return put(fr, self.im, x, y, **kw)


def load_rgba(path, max_side=None):
    im = Image.open(path).convert('RGBA')
    if max_side and max(im.size) > max_side:
        r = max_side / max(im.size); im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    return im


def alpha_bbox(im, thr=40):
    a = as_rgba(im)[..., 3]; ys, xs = np.nonzero(a > thr)
    if not len(xs): return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
