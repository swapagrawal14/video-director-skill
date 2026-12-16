"""Retro collage kit: the "retro documentary" reel look (docs/COLLAGE.md).

What makes the look (studied frame by frame from a 57 s reference reel, see docs/COLLAGE.md "Why it works"):
a new paper sheet every ~2 s (hard cut on the beat), one or two heavy grotesk words per beat that ARRIVE with motion
(drop + land squash, blur-in, zoom-down, letters rising from a mask), photo cut-outs with white torn paper borders that
drop in and float, labels typed into solid bars, UI props (a Win98 pop-up typing, bar charts, a digital counter,
generic social icons), a constant slow "breathing" push on the whole frame, and an analog finish (grain, VHS chroma,
vignette). Everything is raster (PIL / numpy / OpenCV); textures come from motion2d/textures.py.

    import sys; sys.path.insert(0, 'motion2d')
    from collage import (paper_cutout, photo_print, KType, Kinetic, label_bar, highlight_word, Win98Popup,
                         bar_chart, SevenSeg, counter_box, icon, breathe, stutter, AnalogFinish)
    fr = np.asarray(textures.paper(1080, 1920, '#C8643C'), np.float32)
    k = Kinetic('YOUR TOOTHBRUSH', preset='drop', size=170, unit='word', t0=0.2)
    k.draw(fr, t, 540, 700)                                    # words drop in one by one, land with a squash
    put(fr, paper_cutout(brush), 540, 1200, rot=-8, shadow=(12, 16, 14, .4))
    fr = breathe(fr, t - shot_t0, shot_dur)                    # slow push on the whole sheet (never a still frame)
    out = finish(fr, t)                                        # AnalogFinish: grain + VHS + vignette -> uint8

Kinetic presets (KINETIC): drop, blur-in, zoom-down, mask-up, stack, slide-mask, type. Each works per word or per letter
(unit='word'|'letter'), staggered, and settles to a static layout at Kinetic.settle.
Credit: Dr. Swapnil Agrawal.
"""
import math
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from comp import put, as_rgba
from motion import back, clamp, ease, ease_in, ease_out
import textures as tx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = {
    'grotesk': os.path.join(ROOT, 'fonts', 'archivo-black.ttf'),
    'condensed': os.path.join(ROOT, 'fonts', 'anton.ttf'),
    'pixel': os.path.join(ROOT, 'fonts', 'vt323.ttf'),
    'mono': os.path.join(ROOT, 'fonts', 'dejavu-sans-mono.ttf'),
    'serif': os.path.join(ROOT, 'fonts', 'dejavu-serif.ttf'),
}
KINETIC = ('drop', 'blur-in', 'zoom-down', 'mask-up', 'stack', 'slide-mask', 'type')
_FC = {}


def font(name='grotesk', size=120):
    p = FONTS.get(name, name)
    k = (p, int(size))
    if k not in _FC: _FC[k] = ImageFont.truetype(p, int(size))
    return _FC[k]


def _rgb(c): return tx.rgb(c)


# ---------------------------------------------------------------- paper cut-outs
def paper_cutout(im, border=16, color='#F3EEE2', rough=0.6, seed=0, texture=True, inner_shade=True):
    """Any RGBA cut-out -> the same cut-out with a white paper border and a ragged torn edge (the reference's money
    bag / phone / cassettes). Returns a padded RGBA image (centre unchanged)."""
    a = as_rgba(im); pad = int(border * 2.2)
    a = np.pad(a, ((pad, pad), (pad, pad), (0, 0)))
    h, w = a.shape[:2]
    m = tx.torn_mask(a[..., 3], border, rough, seed)
    pc = np.array(_rgb(color), np.float32)
    paper = np.ones((h, w, 3), np.float32) * pc
    if texture: paper *= tx.paper_grain(w, h, seed + 4, 0.8)[..., None]
    al = a[..., 3:4].astype(np.float32) / 255
    rgb = paper * (1 - al) + a[..., :3].astype(np.float32) * al
    if inner_shade:   # a hair of shadow where the photo meets its border (printed photo glued on paper)
        edge = cv2.GaussianBlur((a[..., 3] > 128).astype(np.float32), (0, 0), 1.6)
        ring = np.clip(edge * (1 - (a[..., 3] > 128)), 0, 1)[..., None]
        rgb = rgb * (1 - 0.18 * ring)
    alpha = np.maximum(m, al[..., 0]) * 255
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha]).astype(np.uint8))


def photo_print(im, border=26, bw=False, seed=0, tear='bottom', fade=0.12, halftone=0.0, color='#F4F0E6'):
    """A rectangular photo printed on paper: white border, slightly faded blacks, optional B&W, optional halftone dot
    screen, and one torn edge ('bottom' | 'right' | None). Returns RGBA."""
    src = im.convert('RGB') if isinstance(im, Image.Image) else Image.fromarray(im).convert('RGB')
    a = np.asarray(src).astype(np.float32)
    if bw: a = np.repeat((a @ np.array([0.3, 0.59, 0.11], np.float32))[..., None], 3, -1)
    a = fade * 255 * 0.35 + a * (1 - fade)                     # lifted blacks, faded print
    if halftone > 0:
        h, w = a.shape[:2]; yy, xx = np.mgrid[0:h, 0:w]
        cell = 6; dots = (np.sin(xx * 2 * np.pi / cell) * np.sin(yy * 2 * np.pi / cell) + 1) / 2
        a = a * (1 - halftone * 0.25 * dots[..., None])
    h, w = a.shape[:2]; b = border
    out = np.ones((h + 2 * b, w + 2 * b, 3), np.float32) * np.array(_rgb(color), np.float32)
    out *= tx.paper_grain(w + 2 * b, h + 2 * b, seed + 2, 0.6)[..., None]
    out[b:b + h, b:b + w] = a
    alpha = np.ones(out.shape[:2], np.float32)
    if tear:
        H2, W2 = alpha.shape
        rs = np.random.default_rng(seed)
        L = W2 if tear == 'bottom' else H2
        prof = np.cumsum(rs.normal(0, 1.4, L)); prof = prof - np.linspace(prof[0], prof[-1], L)
        prof = cv2.GaussianBlur(prof.astype(np.float32)[None], (0, 0), 1.2)[0] * 0.8 + rs.normal(0, 0.8, L)
        depth = b * 0.9 + prof
        if tear == 'bottom':
            yy = np.arange(H2)[:, None]; alpha = (yy < (H2 - depth[None, :])).astype(np.float32)
        else:
            xx = np.arange(W2)[None, :]; alpha = (xx < (W2 - depth[:, None])).astype(np.float32)
        alpha = cv2.GaussianBlur(alpha, (0, 0), 0.7)
    return Image.fromarray(np.dstack([np.clip(out, 0, 255), alpha * 255]).astype(np.uint8))


# ---------------------------------------------------------------- type
class KType:
    """Render one word/line as an RGBA layer: heavy grotesk, optional 3D block extrude (the reference's grey type with
    a darker side), optional outline. Cached by (text, style)."""
    _cache = {}

    def __init__(self, size=150, face='grotesk', color='#F4EFE4', extrude=0, extrude_color=None, outline=0,
                 outline_color='#111111', tracking=0.0, upper=True):
        self.size, self.face, self.color, self.extrude = size, face, color, extrude
        self.extrude_color = extrude_color; self.outline, self.outline_color = outline, outline_color
        self.tracking, self.upper = tracking, upper

    def key(self, text): return (text, self.size, self.face, self.color, self.extrude, self.extrude_color, self.outline, self.tracking, self.upper)

    def render(self, text):
        k = self.key(text)
        if k in KType._cache: return KType._cache[k]
        s = text.upper() if self.upper else text
        f = font(self.face, self.size)
        asc, desc = f.getmetrics()
        tr = self.tracking * self.size
        widths = [f.getlength(ch) for ch in s]
        tw = int(sum(widths) + tr * max(0, len(s) - 1)) + 2
        pad = self.outline + self.extrude + 6
        W, H = tw + 2 * pad, asc + desc + 2 * pad
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        fill = _rgb(self.color) + (255,)
        ex = self.extrude
        if ex:
            ec = _rgb(self.extrude_color) if self.extrude_color else tuple(int(c * 0.55) for c in _rgb(self.color))
            for i in range(ex, 0, -1):
                x = pad + i * 0.7
                for ch, wch in zip(s, widths):
                    d.text((x, pad + i), ch, font=f, fill=ec + (255,), stroke_width=self.outline, stroke_fill=_rgb(self.outline_color) + (255,))
                    x += wch + tr
        x = pad
        for ch, wch in zip(s, widths):
            d.text((x, pad), ch, font=f, fill=fill, stroke_width=self.outline, stroke_fill=_rgb(self.outline_color) + (255,))
            x += wch + tr
        KType._cache[k] = im
        if len(KType._cache) > 400: KType._cache.clear()
        return im

    def letters(self, text):
        """[(char_layer, x_offset_of_its_centre)] for per-letter animation (offsets from the word's left edge)"""
        s = text.upper() if self.upper else text
        f = font(self.face, self.size); tr = self.tracking * self.size
        out, x = [], 0.0
        for ch in s:
            wch = f.getlength(ch)
            if ch.strip(): out.append((self.render(ch), x + wch / 2))
            x += wch + tr
        return out, x - tr


class Kinetic:
    """A line (or several lines with '\\n') of kinetic type. Words (or letters) enter staggered with a preset:
      drop        fall from above with vertical motion blur, land with a squash, settle (the reference's main move)
      blur-in     fade in from a heavy blur while scaling 1.25 -> 1 ("voluntarily", logos)
      zoom-down   start ~3x big and slam down to size with a short blur trail ("UNPAID")
      mask-up     each unit rises from behind its own baseline mask (clip), back-eased
      stack       lines push up from below one after another, each new line shoves the stack up
      slide-mask  each unit slides out sideways from behind a mask edge
      type        units appear one by one (hard, on the frame) for labels and lists
    draw(fr, t, cx, cy) draws it centred on (cx, cy); exit(t_out, dur) makes it leave (drop away + fade)."""

    def __init__(self, text, preset='drop', t0=0.0, size=150, unit='word', stagger=None, dur=None, face='grotesk',
                 color='#F4EFE4', extrude=0, extrude_color=None, outline=0, outline_color='#111111', leading=0.98,
                 align='center', sizes=None, colors=None, tracking=0.0, shadow=(6, 10, 10, 0.35), max_w=None):
        if preset not in KINETIC: raise ValueError(f'unknown kinetic preset {preset!r}; one of {KINETIC}')
        self.preset, self.t0, self.unit = preset, t0, unit
        self.stagger = stagger if stagger is not None else (0.16 if unit == 'word' else 0.045)
        self.dur = dur if dur is not None else {'drop': 0.42, 'blur-in': 0.38, 'zoom-down': 0.34, 'mask-up': 0.36,
                                                 'stack': 0.32, 'slide-mask': 0.34, 'type': 0.0}[preset]
        self.shadow = shadow; self.align = align; self.t_out = None; self.out_dur = 0.3
        lines = text.split('\n'); sizes = sizes or [size] * len(lines); colors = colors or [color] * len(lines)
        self.lines = []
        y = 0.0
        for li, (ln, sz, col) in enumerate(zip(lines, sizes, colors)):
            kt = KType(sz, face, col, extrude, extrude_color, outline, outline_color, tracking)
            f = font(face, sz); asc, desc = f.getmetrics()
            units = []
            if unit == 'letter':
                lets, tw = kt.letters(ln)
                for im, xc in lets: units.append([im, xc])
            else:
                words = ln.split(' '); sp = f.getlength(' ')
                x = 0.0
                for wd in words:
                    im = kt.render(wd); ww = f.getlength(wd.upper())
                    units.append([im, x + ww / 2]); x += ww + sp
                tw = x - sp
            self.lines.append(dict(units=units, w=tw, y=y + (asc + desc) / 2, h=asc + desc, size=sz))
            y += (asc + desc) * leading
        self.h = y
        n = sum(len(l['units']) for l in self.lines)
        self.settle = t0 + (n - 1) * self.stagger + self.dur + 0.25
        self.n = n
        # max_w: widest line is scaled down to fit (px), so extruded caps + squash + push-in never touch the frame edge
        self.fit = min(1.0, max_w / max(l['w'] for l in self.lines)) if max_w else 1.0

    def exit(self, t_out, dur=0.3):
        self.t_out, self.out_dur = t_out, dur; return self

    def draw(self, fr, t, cx, cy, scale=1.0, alpha=1.0):
        if t < self.t0: return
        scale = scale * self.fit
        k = 0
        out_u = 0.0 if self.t_out is None else clamp((t - self.t_out) / self.out_dur)
        if out_u >= 1: return
        for li, L in enumerate(self.lines):
            x0 = cx - L['w'] * scale / 2 if self.align == 'center' else (cx if self.align == 'left' else cx - L['w'] * scale)
            ly = cy - self.h * scale / 2 + L['y'] * scale
            for im, xc in L['units']:
                tl = t - self.t0 - k * self.stagger; k += 1
                if tl < 0: continue
                u = clamp(tl / self.dur) if self.dur else 1.0
                X, Y = x0 + xc * scale, ly
                kw = dict(scale=scale, shadow=self.shadow)
                if self.preset == 'drop':
                    if u < 0.62:
                        f = ease_in(u / 0.62); Y = ly - (1 - f) * 700 * scale
                        kw['mblur'] = (0, 26 * scale * (0.3 + f)); kw['sy'] = 1.10
                    else:
                        v = (u - 0.62) / 0.38; s = math.sin(v * math.pi) * (1 - v)
                        kw['sy'] = 1 - 0.20 * s; kw['sx'] = 1 + 0.12 * s; Y = ly + L['h'] * scale * 0.08 * s
                elif self.preset == 'blur-in':
                    kw['blur'] = 22 * (1 - ease_out(u)) * scale; kw['opacity'] = ease_out(u)
                    kw['scale'] = scale * (1.25 - 0.25 * ease_out(u))
                elif self.preset == 'zoom-down':
                    e = ease_out(u); kw['scale'] = scale * (3.2 - 2.2 * back(u, 1.2) if u < 1 else 1)
                    kw['scale'] = max(scale * 0.95, kw['scale']); kw['blur'] = 9 * (1 - e) * scale
                    kw['opacity'] = clamp(u * 3)
                elif self.preset == 'mask-up':
                    off = (1 - back(u, 1.4)) * L['h'] * scale * 1.05
                    self._masked(fr, im, X, Y + off, ly + L['h'] * scale * 0.5, scale, alpha)
                    continue
                elif self.preset == 'stack':
                    Y = ly + (1 - back(u, 1.3)) * L['h'] * scale * 1.2; kw['opacity'] = clamp(u * 2.5)
                elif self.preset == 'slide-mask':
                    off = (1 - back(u, 1.2)) * -L['w'] * scale * 0.6
                    self._masked(fr, im, X + off, Y, None, scale, alpha, xmin=x0)
                    continue
                elif self.preset == 'type':
                    pass
                if out_u > 0:
                    kw['opacity'] = kw.get('opacity', 1.0) * (1 - out_u)
                    Y += ease_in(out_u) * 260 * scale; kw['mblur'] = (0, 30 * out_u)
                kw['opacity'] = kw.get('opacity', 1.0) * alpha
                put(fr, im, X, Y, **kw)

    def _masked(self, fr, im, X, Y, ymax, scale, alpha, xmin=None):
        """draw im at (X, Y) but only above y=ymax (mask-up) or right of x=xmin (slide-mask)"""
        H, W = fr.shape[:2]
        tmp = fr.copy()
        put(tmp, im, X, Y, scale=scale, opacity=alpha, shadow=self.shadow)
        if ymax is not None:
            y = int(max(0, min(H, ymax))); fr[:y] = tmp[:y]
        elif xmin is not None:
            x = int(max(0, min(W, xmin))); fr[:, x:] = tmp[:, x:]


def label_bar(text, t, size=64, bar='#151515', ink='#F4EFE4', face='grotesk', pad=(26, 14), cps=20.0, wipe=0.2,
              cursor=True, upper=True):
    """A solid bar wipes in left -> right, then the label types into it letter by letter with a block cursor
    (the reference's black label boxes). Returns RGBA of a fixed size for the full text (paste by centre)."""
    s = text.upper() if upper else text
    f = font(face, size); asc, desc = f.getmetrics()
    tw = int(f.getlength(s)) + 4
    W, H = tw + 2 * pad[0] + int(size * 0.6), asc + desc + 2 * pad[1]
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    if t < 0: return im
    d = ImageDraw.Draw(im)
    u = clamp(t / wipe); bw = int(W * ease_out(u))
    if bw > 0: d.rectangle([0, 0, bw, H], fill=_rgb(bar) + (255,))
    tt = t - wipe
    if tt > 0:
        n = min(len(s), int(tt * cps) + 1)
        d.text((pad[0], pad[1]), s[:n], font=f, fill=_rgb(ink) + (255,))
        if cursor and (n < len(s) or int(tt * 2.5) % 2 == 0):
            cx = pad[0] + f.getlength(s[:n]) + 4
            d.rectangle([cx, pad[1] + asc * 0.15, cx + size * 0.42, pad[1] + asc + desc * 0.3], fill=_rgb(ink) + (255,))
    return im


def highlight_word(text, t, size=120, bar='#C8452B', ink='#F4EFE4', ink_before='#1B1B1B', face='grotesk', pad=(22, 6), wipe=0.24):
    """A colour bar sweeps behind a word; the letters flip from dark to light where the bar has passed."""
    s = text.upper(); f = font(face, size); asc, desc = f.getmetrics()
    W, H = int(f.getlength(s)) + 2 * pad[0], asc + desc + 2 * pad[1]
    a = Image.new('RGBA', (W, H), (0, 0, 0, 0)); ImageDraw.Draw(a).text((pad[0], pad[1]), s, font=f, fill=_rgb(ink_before) + (255,))
    b = Image.new('RGBA', (W, H), _rgb(bar) + (255,)); ImageDraw.Draw(b).text((pad[0], pad[1]), s, font=f, fill=_rgb(ink) + (255,))
    x = int(W * ease_out(clamp(t / wipe))) if t > 0 else 0
    out = a.copy()
    if x > 0: out.paste(b.crop((0, 0, x, H)), (0, 0))
    return out


# ---------------------------------------------------------------- Win98 pop-up
class Win98Popup:
    """A grey bevelled Windows-98-style dialog (drawn here, no OS assets): navy gradient title bar, close button,
    warning icon, body text that types letter by letter with a blinking caret, and an OK button that presses down at
    press_t. at(t) -> RGBA of a fixed size; t is seconds since it appeared (pop-in over 3 frames)."""

    def __init__(self, title, body, w=760, press_t=None, cps=24.0, icon_kind='warn', scale=1.0, button='OK'):
        self.title, self.body, self.w, self.press_t, self.cps, self.icon_kind, self.button = title, body, w, press_t, cps, icon_kind, button
        self.s = scale
        self.f_title = font('pixel', int(44 * scale)); self.f_body = font('pixel', int(46 * scale))
        self.lines = self._wrap(body, w - int(200 * scale))
        lh = int(46 * scale)
        self.h = int(70 * scale) + max(int(130 * scale), len(self.lines) * lh + int(40 * scale)) + int(110 * scale)

    def _wrap(self, text, maxw):
        out, cur = [], ''
        for wd in text.split(' '):
            tst = (cur + ' ' + wd).strip()
            if self.f_body.getlength(tst) > maxw and cur: out.append(cur); cur = wd
            else: cur = tst
        return out + ([cur] if cur else [])

    @staticmethod
    def bevel(d, box, raised=True, s=1.0):
        x0, y0, x1, y1 = box
        lt, dk, dk2, hi = (255, 255, 255), (128, 128, 128), (10, 10, 10), (223, 223, 223)
        if not raised: lt, dk2 = dk2, lt
        w = max(1, int(2 * s))
        d.rectangle(box, fill=(192, 192, 192))
        d.line([(x0, y1), (x0, y0), (x1, y0)], fill=lt, width=w)
        d.line([(x0, y1), (x1, y1), (x1, y0)], fill=dk2, width=w)
        d.line([(x0 + w, y1 - w), (x1 - w, y1 - w), (x1 - w, y0 + w)], fill=dk, width=w)

    def at(self, t):
        s = self.s; W, H = self.w, self.h
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        if t < 0: return im
        d = ImageDraw.Draw(im)
        self.bevel(d, (0, 0, W - 1, H - 1), True, s)
        tb = (int(6 * s), int(6 * s), W - int(7 * s), int(60 * s))
        grad = np.linspace(0, 1, tb[2] - tb[0])[None, :, None]
        g = (np.array([0, 0, 128])[None, None] * (1 - grad) + np.array([16, 132, 208])[None, None] * grad)
        g = np.repeat(g, tb[3] - tb[1], 0).astype(np.uint8)
        im.paste(Image.fromarray(g, 'RGB'), (tb[0], tb[1]))
        d.text((tb[0] + int(14 * s), tb[1] + int(6 * s)), self.title, font=self.f_title, fill=(255, 255, 255))
        bx = (tb[2] - int(50 * s), tb[1] + int(8 * s), tb[2] - int(8 * s), tb[3] - int(8 * s))
        self.bevel(d, bx, True, s)
        cx, cy, r = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2, (bx[3] - bx[1]) * 0.28
        d.line([(cx - r, cy - r), (cx + r, cy + r)], fill=(0, 0, 0), width=max(2, int(4 * s)))
        d.line([(cx - r, cy + r), (cx + r, cy - r)], fill=(0, 0, 0), width=max(2, int(4 * s)))
        # icon
        ix, iy, iz = int(40 * s), int(100 * s), int(96 * s)
        if self.icon_kind == 'warn':
            d.polygon([(ix + iz / 2, iy), (ix + iz, iy + iz * 0.9), (ix, iy + iz * 0.9)], fill=(255, 220, 0), outline=(0, 0, 0))
            d.rectangle([ix + iz / 2 - 5 * s, iy + iz * 0.3, ix + iz / 2 + 5 * s, iy + iz * 0.62], fill=(0, 0, 0))
            d.rectangle([ix + iz / 2 - 5 * s, iy + iz * 0.7, ix + iz / 2 + 5 * s, iy + iz * 0.8], fill=(0, 0, 0))
        else:
            d.ellipse([ix, iy, ix + iz, iy + iz], fill=(20, 60, 230), outline=(0, 0, 0))
            d.text((ix + iz * 0.4, iy + iz * 0.1), 'i', font=font('serif', int(iz * 0.7)), fill=(255, 255, 255))
        # typed body
        n = int(max(0, t - 0.15) * self.cps); k = 0; lh = int(46 * s)
        ty = int(96 * s)
        for i, ln in enumerate(self.lines):
            show = ln[:max(0, n - k)]; k += len(ln) + 1
            d.text((int(170 * s), ty + i * lh), show, font=self.f_body, fill=(0, 0, 0))
            if 0 < n - (k - len(ln) - 1) <= len(ln) or (n >= k - 1 and i == len(self.lines) - 1 and int(t * 2.4) % 2 == 0):
                cxp = int(170 * s) + self.f_body.getlength(show) + 3
                d.rectangle([cxp, ty + i * lh + 6 * s, cxp + 3 * s, ty + i * lh + lh - 4 * s], fill=(0, 0, 0))
        # button
        bw, bh = int(190 * s), int(64 * s)
        bxy = ((W - bw) // 2, H - bh - int(28 * s), (W + bw) // 2, H - int(28 * s))
        pressed = self.press_t is not None and self.press_t <= t < self.press_t + 0.25
        self.bevel(d, bxy, not pressed, s)
        off = int(2 * s) if pressed else 0
        tw = self.f_body.getlength(self.button)
        d.text(((bxy[0] + bxy[2]) / 2 - tw / 2 + off, bxy[1] + int(8 * s) + off), self.button, font=self.f_body, fill=(0, 0, 0))
        d.rectangle([bxy[0] + 8 * s, bxy[1] + 8 * s, bxy[2] - 8 * s, bxy[3] - 8 * s], outline=(0, 0, 0), width=1)
        return im

    @staticmethod
    def pop_scale(t):
        """3-frame CRT pop: 0.86 -> 1.03 -> 1.0"""
        return 0.86 if t < 1 / 24 else (1.03 if t < 2 / 24 else 1.0)


# ---------------------------------------------------------------- charts and counters
def bar_chart(values, t, w=820, h=640, colors=('#C8452B', '#E9C46A', '#2A9D8F', '#264653'), labels=None, vmax=None,
              stagger=0.14, dur=0.55, face='grotesk', ink='#1B1B1B', fmt='{:.0f}', paper_bars=True, seed=0):
    """Paper bar chart: bars grow from the baseline one after another with a back overshoot and a little wobble,
    their value counts up on top. Returns RGBA (w, h). Only plot real, cited numbers (docs/COLLAGE.md)."""
    im = np.zeros((h, w, 4), np.float32)
    n = len(values); vmax = vmax or max(values) * 1.12
    base = h - 90; top = 110; gap = w / n
    f = font(face, 46); fl = font(face, 34)
    pil = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(pil)
    d.rectangle([20, base, w - 20, base + 6], fill=_rgb(ink) + (255,))
    for i, v in enumerate(values):
        u = clamp((t - i * stagger) / dur)
        if u <= 0: continue
        g = back(u, 1.6)
        wob = math.sin((t - i * stagger) * 18) * math.exp(-(t - i * stagger) * 5) * 0.03 if u >= 1 else 0
        bh = (base - top) * (v / vmax) * (g + wob)
        x0, x1 = int(i * gap + gap * 0.18), int((i + 1) * gap - gap * 0.18)
        y0 = int(base - bh)
        col = _rgb(colors[i % len(colors)])
        if x1 > x0 and base > y0:
            bar = np.ones((base - y0, x1 - x0, 3), np.float32) * np.array(col, np.float32)
            if paper_bars: bar *= tx.paper_grain(x1 - x0, base - y0, seed + i, 0.9)[..., None]
            pil.paste(Image.fromarray(np.clip(bar, 0, 255).astype(np.uint8)), (x0, y0))
        val = fmt.format(v * min(1, u * 1.3))
        tw = f.getlength(val); d.text(((x0 + x1) / 2 - tw / 2, y0 - 58), val, font=f, fill=_rgb(ink) + (255,))
        if labels:
            tw = fl.getlength(labels[i]); d.text(((x0 + x1) / 2 - tw / 2, base + 18), labels[i], font=fl, fill=_rgb(ink) + (255,))
    return pil


_SEG = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc',
        '8': 'abcdefg', '9': 'abcdfg', '-': 'g', ' ': '', 'A': 'abcefg', 'D': 'bcdeg', 'Y': 'bcdfg', 'S': 'afgcd',
        'E': 'adefg', 'H': 'bcefg', 'L': 'def', 'P': 'abefg', 'O': 'abcdef', 'N': 'ceg', 'R': 'eg', 'U': 'bcdef',
        'T': 'defg', 'M': 'aceg', 'I': 'bc'}


class SevenSeg:
    """Seven-segment LED digits drawn as raster polygons: lit segments in the LED colour with a soft glow, unlit
    segments faintly visible (real LED panels show them). render('120') -> RGBA."""

    def __init__(self, height=200, on='#FF4436', off_alpha=0.10, glow=0.8, slant=0.12, gap=None):
        self.h, self.on, self.off_alpha, self.glow, self.slant = height, _rgb(on), off_alpha, glow, slant
        self.w = int(height * 0.56); self.t = max(4, int(height * 0.11)); self.gap = gap or int(height * 0.16)

    def _polys(self):
        w, h, t = self.w, self.h, self.t; m = h / 2; e = t * 0.55
        hseg = lambda y: [(t * 0.6 + e, y), (w - t * 0.6 - e, y), (w - t * 0.6, y + t / 2), (w - t * 0.6 - e, y + t), (t * 0.6 + e, y + t), (t * 0.6, y + t / 2)]
        vseg = lambda x, y0, y1: [(x + t / 2, y0), (x + t, y0 + e), (x + t, y1 - e), (x + t / 2, y1), (x, y1 - e), (x, y0 + e)]
        return {'a': hseg(0), 'g': hseg(m - t / 2), 'd': hseg(h - t),
                'f': vseg(0, t * 0.6, m - t * 0.1), 'b': vseg(w - t, t * 0.6, m - t * 0.1),
                'e': vseg(0, m + t * 0.1, h - t * 0.6), 'c': vseg(w - t, m + t * 0.1, h - t * 0.6)}

    def render(self, text):
        text = str(text).upper(); n = len(text)
        W = int(n * self.w + (n - 1) * self.gap + self.h * self.slant + 40); H = self.h + 40
        lit = Image.new('L', (W, H), 0); dim = Image.new('L', (W, H), 0)
        dl, dd = ImageDraw.Draw(lit), ImageDraw.Draw(dim); P = self._polys()
        for i, ch in enumerate(text):
            ox = 20 + i * (self.w + self.gap)
            for sname, poly in P.items():
                pts = [(ox + x + (self.h - y) * self.slant, 20 + y) for x, y in poly]
                (dl if sname in _SEG.get(ch, '') else dd).polygon(pts, fill=255)
        L = np.asarray(lit, np.float32) / 255; D = np.asarray(dim, np.float32) / 255
        glow = cv2.GaussianBlur(L, (0, 0), self.h * 0.06) * self.glow
        col = np.array(self.on, np.float32)
        core = np.clip(col * 0.35 + 255 * 0.65, 0, 255)          # hot white-ish core like a real LED
        rgb = col[None, None] * np.clip(glow + D * self.off_alpha, 0, 1)[..., None]
        a = np.clip(glow + D * self.off_alpha, 0, 1)
        rgb = rgb * (1 - L[..., None]) + (col * 0.55 + core * 0.45)[None, None] * L[..., None]
        a = np.maximum(a, L)
        return Image.fromarray(np.dstack([np.clip(rgb / np.maximum(a[..., None], 1e-3), 0, 255), a * 255]).astype(np.uint8))


def counter_box(text, label=None, height=190, on='#FF4436', box='#0E0E0E', pad=46, radius=36, label_face='pixel'):
    """digital counter in a rounded black box (the reference's 7-seg number panel) + optional pixel label under it"""
    seg = SevenSeg(height, on).render(text)
    f = font(label_face, int(height * 0.32)) if label else None
    lh = int(height * 0.42) if label else 0
    W, H = seg.width + 2 * pad, seg.height + 2 * pad + lh
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=radius, fill=_rgb(box) + (255,))
    d.rounded_rectangle([6, 6, W - 7, H - 7], radius=radius - 6, outline=(60, 60, 60, 255), width=3)
    im.alpha_composite(seg, (pad, pad))
    if label:
        tw = f.getlength(label); d.text(((W - tw) / 2, pad + seg.height - 6), label, font=f, fill=_rgb(on) + (255,))
    return im


def icon(kind, size=160, bg='#FFFFFF', fg='#E0245E', radius=0.26):
    """Generic social-style icon tokens drawn as raster shapes (no brand logos): heart, comment, share, play, bell,
    eye, bookmark. Rounded-square tile in bg with the glyph in fg. Supersampled for clean edges."""
    S = size * 4; im = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * radius), fill=_rgb(bg) + (255,))
    c = _rgb(fg) + (255,); m = S / 2
    if kind == 'heart':
        r = S * 0.17
        d.ellipse([m - 2 * r, S * 0.30, m, S * 0.30 + 2 * r], fill=c); d.ellipse([m, S * 0.30, m + 2 * r, S * 0.30 + 2 * r], fill=c)
        d.polygon([(m - 2 * r + S * 0.005, S * 0.30 + r * 1.25), (m + 2 * r - S * 0.005, S * 0.30 + r * 1.25), (m, S * 0.78)], fill=c)
    elif kind == 'comment':
        d.rounded_rectangle([S * 0.2, S * 0.24, S * 0.8, S * 0.66], radius=int(S * 0.12), fill=c)
        d.polygon([(S * 0.32, S * 0.62), (S * 0.30, S * 0.80), (S * 0.48, S * 0.64)], fill=c)
    elif kind == 'share':
        d.polygon([(S * 0.2, S * 0.5), (S * 0.8, S * 0.22), (S * 0.62, S * 0.8), (S * 0.5, S * 0.58)], fill=c)
    elif kind == 'play':
        d.polygon([(S * 0.36, S * 0.24), (S * 0.36, S * 0.76), (S * 0.78, S * 0.5)], fill=c)
    elif kind == 'bell':
        d.pieslice([S * 0.26, S * 0.2, S * 0.74, S * 0.75], 180, 360, fill=c); d.rectangle([S * 0.26, S * 0.47, S * 0.74, S * 0.66], fill=c)
        d.rectangle([S * 0.2, S * 0.64, S * 0.8, S * 0.7], fill=c); d.ellipse([S * 0.44, S * 0.7, S * 0.56, S * 0.8], fill=c)
    elif kind == 'eye':
        d.ellipse([S * 0.14, S * 0.32, S * 0.86, S * 0.68], fill=c)
        d.ellipse([S * 0.38, S * 0.38, S * 0.62, S * 0.62], fill=_rgb(bg) + (255,)); d.ellipse([S * 0.45, S * 0.45, S * 0.55, S * 0.55], fill=c)
    elif kind == 'bookmark':
        d.polygon([(S * 0.3, S * 0.2), (S * 0.7, S * 0.2), (S * 0.7, S * 0.8), (S * 0.5, S * 0.64), (S * 0.3, S * 0.8)], fill=c)
    else:
        raise ValueError(f'unknown icon {kind!r}')
    return im.resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------- camera, cuts, finish
def breathe(fr, tl, dur, zoom=0.05, rot=0.0, drift=(0.0, -0.012), center=None):
    """the reference's constant slow push: scale 1 -> 1+zoom over the shot (ease-out), optional tiny rotation and a
    drift as a fraction of the frame. Returns a new frame (same size)."""
    H, W = fr.shape[:2]; u = ease_out(clamp(tl / max(1e-3, dur)))
    z = 1 + zoom * u; a = math.radians(rot * u)
    cx, cy = center or (W / 2, H / 2)
    M = cv2.getRotationMatrix2D((cx, cy), math.degrees(a), z)
    M[0, 2] += drift[0] * W * u; M[1, 2] += drift[1] * H * u
    return cv2.warpAffine(fr, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def stutter(t, t_cut, frames=(1, 1, 1, 1, 2), fps=24):
    """flash-cut burst before a hard cut (the reference's 0.4 s stutters): returns 'A' (old shot), 'B' (new shot) or
    'flash' (white frame) for time t near t_cut. Alternates B/A/flash on the given frame counts, then 'B'."""
    if t < t_cut: return 'A'
    k = int((t - t_cut) * fps + 1e-6); seq = []   # epsilon: f/24 - t_cut can land a hair under the frame
    for i, n in enumerate(frames): seq += [('B', 'A', 'flash', 'B')[i % 4]] * n
    return seq[k] if k < len(seq) else 'B'


class AnalogFinish:
    """grain + VHS (chroma offset, bleed, scanlines, rolling tracking band) + vignette + slight softness + a 1 px gate
    weave per drawing step. __call__(fr_float, t) -> uint8 RGB numpy."""

    def __init__(self, W, H, grain=7.0, vhs=0.45, vignette=0.32, soft=0.6, weave=0.8, fps=24, seed=4):
        self.G = tx.GrainBank(W, H, grain, n=8, seed=seed); self.vhs, self.soft, self.weave, self.fps = vhs, soft, weave, fps
        self.V = tx.vignette_mask(W, H, vignette)

    def __call__(self, fr, t):
        k = int(t * self.fps)
        if self.weave:
            rs = np.random.default_rng(1000 + k)
            M = np.float32([[1, 0, rs.uniform(-self.weave, self.weave)], [0, 1, rs.uniform(-self.weave, self.weave)]])
            fr = cv2.warpAffine(fr, M, (fr.shape[1], fr.shape[0]), borderMode=cv2.BORDER_REFLECT)
        if self.soft > 0.2: fr = cv2.GaussianBlur(fr, (0, 0), self.soft)
        fr = tx.vhs(fr, t, self.vhs)
        fr = self.G.apply(fr * self.V, k)
        return np.clip(fr, 0, 255).astype(np.uint8)
