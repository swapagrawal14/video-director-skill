"""handdrawn: raster hand-drawn / whiteboard animation kit. Absolutely no SVG or vector shapes.
Every element is a PNG (AI-painted line art, the user's own art, or text rendered from real fonts) and is
animated by masks: pen draw-on along the ink, line boil, write-on text, rough marker swipes, paper grain.
Look comes from swap-studio style packs (styles/<name>/style.json): colours + fonts + decorations.
All functions are pure functions of time -> deterministic, frame-exact renders."""
import os, json, math, subprocess
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))


def hexc(h, a=255):
    h = h.lstrip('#'); a = int(h[6:8], 16) if len(h) == 8 else a
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def load_style(name):
    S = json.load(open(f'{HERE}/styles/{name}/style.json'))
    if 'extends' in S:
        base = load_style(S['extends']); base['colors'].update(S.get('colors', {})); S = {**base, **{k: v for k, v in S.items() if k != 'colors'}}
    for role, f in S.get('fonts', {}).items():
        f['ttf'] = f"{HERE}/fonts/{os.path.basename(f['src']).replace('.woff2', '.ttf')}"
    return S


def font(S, role, size):
    f = S['fonts'].get(role) or S['fonts']['title']
    return ImageFont.truetype(f['ttf'], size)


# ---------- paper ----------
def paper(W, H, S, seed=1):
    """Paper/board background: base colour + fibre grain + soft vignette (raster noise, no shapes)."""
    c = np.array(hexc(S['colors'].get('paper', S['colors']['bg']))[:3], np.float32)
    rng = np.random.default_rng(seed)
    g = rng.normal(0, 1, (H // 4, W // 4)).astype(np.float32)
    g = cv2.resize(cv2.GaussianBlur(g, (0, 0), 1.2), (W, H), interpolation=cv2.INTER_CUBIC)
    fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]; v = 1 - .18 * (((xx - W / 2) / W) ** 2 + ((yy - H / 2) / H) ** 2) * 2
    board = S.get('board')
    if board == 'image' and S.get('boardImage'):        # a photographed/generated board texture (graph paper)
        p = S['boardImage']; p = p if os.path.isabs(p) else f"{HERE}/styles/{S['name']}/{p.lstrip('./')}"
        im = Image.open(p).convert('RGB'); s_ = max(W / im.width, H / im.height)
        im = im.resize((int(im.width * s_ + 1), int(im.height * s_ + 1)), Image.LANCZOS)
        x0, y0 = (im.width - W) // 2, (im.height - H) // 2
        b = np.array(im.crop((x0, y0, x0 + W, y0 + H)), np.float32)
        return np.clip(b * (1 - (1 - v[..., None]) * .6) + fine[..., None] * 1.5, 0, 255).astype(np.uint8)
    if board == 'whiteboard':                            # light grey board, soft studio vignette, faint ghosting
        v2 = 1 - .17 * (((xx - W * .45) / W) ** 2 + ((yy - H * .4) / H) ** 2) * 2
        ghost = cv2.resize(rng.normal(0, 1, (6, 10)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
        img = c[None, None] * v2[..., None] + (ghost * 2.2 + fine * 1.2)[..., None]
        return np.clip(img, 0, 255).astype(np.uint8)
    if board == 'chalk':                                 # slate board: cloudy chalk dust + old eraser swipes
        dust = cv2.resize(rng.random((8, 14)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
        swipe = cv2.GaussianBlur(rng.normal(0, 1, (H, W)).astype(np.float32), (0, 0), sigmaX=60, sigmaY=6)
        swipe = swipe / (np.abs(swipe).max() + 1e-6)
        speck = (rng.random((H, W)) > .9985).astype(np.float32); speck = cv2.GaussianBlur(speck, (0, 0), .8) * 60
        img = c[None, None] * v[..., None] + (dust * 14 + np.clip(swipe, 0, 1) * 11 + g * 3 + fine * 3 + speck)[..., None]
        return np.clip(img, 0, 255).astype(np.uint8)
    img = c[None, None] * v[..., None] + (g * 5 + fine * 3)[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)


# ---------- draw-on ----------
class DrawOn:
    """Pen draw-on for a PNG: ink lines appear in a traced order, then the colour fill washes in.
    Order = per connected stroke group (top-left first), geodesic distance inside the group from its first point,
    so the line grows along itself like a pen, not as a wipe."""
    def __init__(self, path_or_img, scale=1.0, ink_thr=90, ink='dark', order='rows'):
        """ink: 'dark' (default: black line art, lum < ink_thr), 'pen' (dark line art of any hue, e.g. blue pen), 'light' (chalk: bright lines on a dark board;
        an opaque board picture gets its alpha from brightness), 'alpha' (every opaque pixel is ink: text images).
        order: 'rows' (default, top-left first) or 'ltr' (left to right, for a line of text written by the hand)."""
        im = path_or_img if isinstance(path_or_img, Image.Image) else Image.open(path_or_img)
        im = im.convert('RGBA')
        if scale != 1: im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
        self.rgba = np.array(im).astype(np.float32)
        a = self.rgba[..., 3]; lum = self.rgba[..., :3].mean(-1)
        mode = ink
        if ink == 'light':
            if a.min() > 250:   # chalk drawing on an opaque board: alpha from how much brighter than the board
                bgl = np.percentile(lum, 50); self.rgba[..., 3] = a = np.clip((lum - bgl - 12) * 4, 0, 255)
            ink = ((lum > (ink_thr if ink_thr != 90 else 150)) & (a > 120)).astype(np.uint8)
        elif ink == 'alpha':
            ink = (a > 120).astype(np.uint8)
        elif ink == 'pen':   # coloured pen line art (blue ballpoint): dark pixels of any hue are the outline
            ink = ((lum < (ink_thr if ink_thr != 90 else 110)) & (a > 120)).astype(np.uint8)
        else:
            ink = ((lum < ink_thr) & (a > 120)).astype(np.uint8)
        ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        self.ink = ink.astype(bool); self.order = order
        # pro() outline = the black ink only (dark but colourful fills such as a purple sweater are coloured in later)
        sat = self.rgba[..., :3].max(-1) - self.rgba[..., :3].min(-1)
        self.line = self.ink & (sat < 55) if mode == 'dark' else self.ink.copy()
        self.rank = self._order(ink, order)
        self._fill = None

    @staticmethod
    def _order(ink, order='rows'):
        h, w = ink.shape; small = cv2.resize(ink, (max(1, w // 3), max(1, h // 3)), interpolation=cv2.INTER_AREA) > 0
        n, lab, st, _ = cv2.connectedComponentsWithStats(small.astype(np.uint8), 8)
        key = (lambda i: (st[i, 0], st[i, 1])) if order == 'ltr' else (lambda i: (st[i, 1] // 40, st[i, 0]))
        comps = sorted(range(1, n), key=key)
        sizes = np.array([st[i, 4] for i in comps], np.float64); total = sizes.sum() or 1
        R = np.full(small.shape, 2.0, np.float32); done = 0.
        for i, s in zip(comps, sizes):
            m = (lab == i).astype(np.uint8); ys, xs = np.nonzero(m); k = np.argmin(xs + ys * .5)
            seed = np.zeros_like(m); seed[ys[k], xs[k]] = 1
            # geodesic distance via repeated dilation inside the mask (BFS rings)
            dist = np.full(m.shape, -1, np.int32); cur = seed.copy(); d = 0; dist[cur > 0] = 0
            ker = np.ones((3, 3), np.uint8)
            while True:
                nxt = cv2.dilate(cur, ker) & m & (dist < 0)
                if not nxt.any(): break
                d += 1; dist[nxt > 0] = d; cur = nxt
            dd = dist[m > 0].astype(np.float32) / max(1, d)
            R[m > 0] = (done + dd * s) / total; done += s
        return cv2.resize(R, (w, h), interpolation=cv2.INTER_NEAREST)

    def frame(self, p, fill_lag=.25):
        """p: 0..1 lines draw; fill washes in over the last `fill_lag` and after. Returns RGBA float image."""
        lp = min(1, p / (1 - fill_lag)); fp = np.clip((p - (1 - fill_lag)) / fill_lag, 0, 1)
        out = self.rgba.copy(); a = out[..., 3]
        line = self.ink & (self.rank <= lp)
        fill_a = a * (fp ** 1.5) * (~self.ink)
        out[..., 3] = np.where(line, a, fill_a)
        return out

    # ----- pro whiteboard order: ink outline first, then the colour is coloured in by marker strokes -----
    @staticmethod
    def _thin(m):
        """Zhang-Suen thinning (numpy): a thick ink blob -> its 1-px centre line, so the pen walks a stroke once."""
        m = np.pad(m.astype(np.uint8), 1)
        while True:
            changed = False
            for step in (0, 1):
                P = [np.roll(np.roll(m, -dy, 0), -dx, 1) for dy, dx in ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))]
                B = sum(P); A = sum(((P[k] == 0) & (P[(k + 1) % 8] == 1)) for k in range(8))
                if step == 0: c = (P[0] * P[2] * P[4] == 0) & (P[2] * P[4] * P[6] == 0)
                else: c = (P[0] * P[2] * P[6] == 0) & (P[0] * P[4] * P[6] == 0)
                rm = (m == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
                if rm.any(): m[rm] = 0; changed = True
            if not changed: return m[1:-1, 1:-1].astype(bool)

    def _pro_order(self):
        """Pen path for pro(): one continuous depth-first walk along each stroke group (top-left first, keeps going
        straight at forks), so there is ONE moving tip, never several growing fronts. Returns per-pixel rank,
        sorted tip points and runs (pieces of the walk without a jump; the pen lifts between runs)."""
        if hasattr(self, '_po'): return self._po
        line = self.line.astype(np.uint8); h, w = line.shape; f = 3
        small = cv2.resize(line, (max(1, w // f), max(1, h // f)), interpolation=cv2.INTER_AREA) > 0
        n, lab, st, _ = cv2.connectedComponentsWithStats(small.astype(np.uint8), 8)
        key = (lambda i: (st[i, 0], st[i, 1])) if self.order == 'ltr' else (lambda i: (st[i, 1] // 40, st[i, 0]))
        skel = self._thin(small)
        for i in range(1, n):            # keep at least one pixel of every group
            g = lab == i
            if not (skel & g).any(): ys_, xs_ = np.nonzero(g); skel[ys_[len(ys_) // 2], xs_[len(xs_) // 2]] = True
        lab = np.where(skel, lab, 0)
        seen = np.zeros(small.shape, bool); seq = []
        nb = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
        for i in sorted(range(1, n), key=key):
            ys, xs = np.nonzero(lab == i)
            if not len(ys): continue
            nbc = sum(np.roll(np.roll(lab == i, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1))[ys, xs] - 1
            ends = np.nonzero(nbc <= 1)[0]                    # start at a line end when there is one
            k = ends[np.argmin((xs + ys * .5)[ends])] if len(ends) else np.argmin(xs + ys * .5)
            stack = [((int(ys[k]), int(xs[k])), (0, 1))]
            while stack:
                (y, x), d = stack.pop()
                if seen[y, x]: continue
                seen[y, x] = True; seq.append((y, x))
                cand = []
                for dy, dx in nb:
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < small.shape[0] and 0 <= xx < small.shape[1] and lab[yy, xx] == i and not seen[yy, xx]:
                        cand.append((dy * d[0] + dx * d[1], (yy, xx), (dy, dx)))
                cand.sort(key=lambda c: c[0])          # straightest neighbour pushed last = walked next
                for _, p, dd in cand: stack.append((p, dd))
        N = max(1, len(seq)); Rs = np.full(small.shape, 2.0, np.float32)
        for j, (y, x) in enumerate(seq): Rs[y, x] = j / N
        runs = []; r0 = 0
        for j in range(1, len(seq) + 1):
            if j == len(seq) or max(abs(seq[j][0] - seq[j - 1][0]), abs(seq[j][1] - seq[j - 1][1])) > 1:
                runs.append((r0 / N, j / N)); r0 = j
        Rr = Rs.copy()
        for _ in range(12):              # the thick line around the centre line appears as the walk passes it
            miss = small & (Rr >= 2)
            if not miss.any(): break
            Rr = np.where(miss, cv2.erode(Rr, np.ones((3, 3), np.uint8)), Rr)
        Rr = np.where(small, Rr, 2.0)
        R = cv2.resize(Rr.astype(np.float32), (w, h), interpolation=cv2.INTER_NEAREST)
        R = np.where(self.line, R, 2.0).astype(np.float32)
        for _ in range(8):   # line pixels the 1/3-scale walk missed take their neighbour's rank (no gaps)
            miss = self.line & (R >= 2)
            if not miss.any(): break
            R = np.where(miss, cv2.erode(R, np.ones((3, 3), np.uint8)), R)
        R = np.where(self.line & (R >= 2), 1.0, R)
        pts = np.array([((x + .5) * w / small.shape[1], (y + .5) * h / small.shape[0]) for y, x in seq], np.float32).reshape(-1, 2)
        self._po = (R, np.arange(len(seq), dtype=np.float32) / N, pts, runs); return self._po

    def tip(self, lp):
        """Pen tip (x, y) in this image's pixels when the pro outline is drawn to lp (0..1); None before it starts."""
        _, r, P, _ = self._pro_order()
        if lp <= 0 or not len(r): return None
        i = int(np.searchsorted(r, min(lp, 1.0), 'right')) - 1
        if i < 0: return None
        return tuple(P[max(0, i - 2):i + 1].mean(0))

    def _warp(self, q):
        """Outline progress q (0..1, pen-up moves included) -> (ink progress, tip). Between runs the pen lifts and
        travels to the next start instead of teleporting; travel time grows with the distance."""
        if not hasattr(self, '_wp'):
            runs = self._pro_order()[3]; diag = math.hypot(*self.ink.shape); plan = []; prev_end = None
            for s0, s1 in runs:
                a = self.tip(s0 + 1e-7); b = self.tip(s1 - 1e-7)
                if a is not None and prev_end is not None:
                    d = math.hypot(a[0] - prev_end[0], a[1] - prev_end[1])
                    if d > 9: plan.append(('move', s0, s0, prev_end, a, min(.05, .08 * d / diag)))
                plan.append(('ink', s0, s1, None, None, s1 - s0)); prev_end = b
            tot = sum(x[5] for x in plan) or 1
            self._wp = (plan, np.cumsum([0] + [x[5] / tot for x in plan]))
        plan, cum = self._wp
        if q >= 1 or not plan: return min(1., q), self.tip(min(1., q))
        k = int(np.clip(np.searchsorted(cum, q, 'right') - 1, 0, len(plan) - 1)); u = (q - cum[k]) / max(1e-9, cum[k + 1] - cum[k])
        kind, s0, s1, A, B, _ = plan[k]
        if kind == 'move':
            e = ease(u); return s0 - 1e-7, (A[0] + (B[0] - A[0]) * e, A[1] + (B[1] - A[1]) * e)
        lp = s0 + (s1 - s0) * u; return lp, self.tip(lp)

    def _fill_plan(self):
        """Colour-in order: each enclosed colour area (top-left first) is filled by back-and-forth marker rows."""
        if self._fill is not None: return self._fill
        a = self.rgba[..., 3]; fill = ((a > 30) & ~self.line).astype(np.uint8)
        n, lab, st, cen = cv2.connectedComponentsWithStats(fill, 4)
        left = [i for i in range(1, n)]; comps = []
        cur = np.array([0., 0.])
        while left:   # nearest next colour area: the hand travels little between areas
            j = min(left, key=lambda i: (cen[i][0] - cur[0]) ** 2 + (cen[i][1] - cur[1]) ** 2)
            comps.append(j); left.remove(j); cur = np.array(cen[j], float)
        tiny = max(40, .004 * fill.sum())
        order = np.full(a.shape, 2.0, np.float32); ys_all, xs_all = [], []
        keys = []; bigs = []
        for ci, i in enumerate(comps):
            ys, xs = np.nonzero(lab == i)
            sh = int(np.clip(st[i, 3] / 3, 8, 24)); row = (ys - st[i, 1]) // sh
            u = np.where(row % 2 == 0, xs, -xs) + (ys - st[i, 1]) * .35   # slanted, alternating marker rows
            keys.append(np.stack([np.full(len(ys), ci), row, u], 1)); ys_all.append(ys); xs_all.append(xs)
            bigs.append(np.full(len(ys), st[i, 4] >= tiny))
        if not keys:
            self._fill = (order, np.zeros((0, 2), np.float32), np.zeros(0, int)); return self._fill
        K = np.concatenate(keys); ys = np.concatenate(ys_all); xs = np.concatenate(xs_all)
        o = np.lexsort((K[:, 2], K[:, 1], K[:, 0])); N = len(o)
        order[ys[o], xs[o]] = np.arange(N, dtype=np.float32) / max(1, N - 1)
        P = np.stack([xs[o], ys[o]], 1).astype(np.float32); big = np.concatenate(bigs)[o]
        self._fill = (order, P, np.nonzero(big)[0]); return self._fill

    def fill_tip(self, fp):
        order, P, big = self._fill_plan()
        if fp <= 0 or fp >= 1 or not len(big): return None
        i = int(fp * (len(P) - 1)); j = int(np.searchsorted(big, i, 'right')) - 1   # tiny specks fill without the hand
        j = max(j, 0); win = max(40, int(.012 * len(big)))
        return tuple(P[big[max(0, j - win):j + 1]].mean(0))

    def pro(self, p, line_frac=.6, seed=0):
        """Pro whiteboard draw: lines draw on over [0, line_frac], then the flat colour is coloured in with
        streaky marker rows that settle to the clean fill. Returns (rgba float, tip (x, y) or None).
        p >= 1 gives the original image exactly."""
        if p >= 1: return self.rgba.copy(), None
        if p <= 0: out = self.rgba.copy(); out[..., 3] = 0; return out, None
        a = self.rgba[..., 3]; lp = self._warp(min(1., p / line_frac))[0]; fp = max(0., (p - line_frac) / (1 - line_frac)) if line_frac < 1 else 0.
        if not hasattr(self, '_line_rank'):
            r = self._pro_order()[0]
            near = cv2.erode(r, np.ones((5, 5), np.uint8))               # anti-aliased edge pixels take the nearest ink rank
            lum = self.rgba[..., :3].mean(-1)
            self._line_rank = np.where(self.line, r, near)
            self._line_str = np.where(self.line, 1., np.clip((200 - lum) / 110, 0, 1) * (near < 2))
            rng = np.random.default_rng(seed + 11); h, w = a.shape
            self._streak = cv2.GaussianBlur(rng.random((h, w)).astype(np.float32), (0, 0), sigmaX=6, sigmaY=.7)
            self._streak = (self._streak - self._streak.min()) / (np.ptp(self._streak) + 1e-6)
        line_a = a * self._line_str * (self._line_rank <= lp)
        out = self.rgba.copy(); fa = np.zeros_like(a)
        if fp > 0:
            order = self._fill_plan()[0]
            reveal = np.clip((fp - order) / .004, 0, 1)
            settle = np.clip((fp - order) / .12, 0, 1)                    # wet marker streaks settle to flat colour
            fa = a * reveal * (1 - .28 * self._streak * (1 - settle))
        if not hasattr(self, '_inkc'):
            self._inkc = self.rgba[self.line][:, :3].mean(0) if self.line.any() else np.zeros(3, np.float32)
        # anti-aliased edge pixels show as ink until the colour reaches them (no coloured fringe on the bare outline)
        w = (fa / np.maximum(np.maximum(line_a, fa), 1e-3))[..., None]
        edge = ((self._line_str > 0) & ~self.line)[..., None]
        out[..., :3] = np.where(edge, self.rgba[..., :3] * w + self._inkc * (1 - w), self.rgba[..., :3])
        out[..., 3] = np.maximum(line_a, fa)
        tip = self._warp(min(1., p / line_frac))[1] if fp <= 0 else self.fill_tip(fp)
        return out, tip


# ---------- boil ----------
def boil(rgba, t, amp=1.6, fps_boil=8, seed=0):
    """Hand-drawn line boil: a new smooth displacement every 1/fps_boil s (held, like redrawn frames)."""
    k = int(t * fps_boil) + seed * 97; rng = np.random.default_rng(k)
    h, w = rgba.shape[:2]
    dx = cv2.resize(rng.normal(0, amp, (6, 6)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    dy = cv2.resize(rng.normal(0, amp, (6, 6)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    xx, yy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(rgba, xx + dx, yy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)


# ---------- text ----------
def text_img(txt, fnt, color, stroke=0, stroke_color=None):
    box = fnt.getbbox(txt, stroke_width=stroke); w, h = box[2] - box[0] + 8, box[3] - box[1] + 8
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.text((4 - box[0], 4 - box[1]), txt, font=fnt, fill=color, stroke_width=stroke, stroke_fill=stroke_color)
    return np.array(im).astype(np.float32)


def write_on(rgba, p, soft=18, seed=3):
    """Text writes itself left to right with a ragged, ink-like leading edge."""
    h, w = rgba.shape[:2]; rng = np.random.default_rng(seed)
    jag = cv2.resize(rng.normal(0, 1, (1, 8)).astype(np.float32), (1, h), interpolation=cv2.INTER_CUBIC)[:, 0] * 6
    edge = p * (w + soft) - soft / 2
    xx = np.arange(w, dtype=np.float32)[None, :]
    m = np.clip((edge + jag[:, None] - xx) / soft + .5, 0, 1)
    out = rgba.copy(); out[..., 3] *= m; return out


def write_on_tip(rgba, p, soft=18):
    """Where the pen is for write_on(rgba, p): the leading edge, at the ink's middle in that column. None if off."""
    h, w = rgba.shape[:2]
    if p <= 0 or p >= 1: return None
    x = int(np.clip(p * (w + soft) - soft / 2, 0, w - 1)); col = np.nonzero(rgba[:, max(0, x - 3):x + 1, 3].max(1) > 60)[0]
    y = float(col.mean()) if len(col) else h / 2
    return (float(x), y)


def marker_swipe(w, h, color, p, seed=5):
    """Highlighter swipe: rough-edged raster stroke growing left to right (noise mask, not a shape)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    top = cv2.resize(rng.normal(0, 1, (1, 10)).astype(np.float32), (w, 1), interpolation=cv2.INTER_CUBIC)[0] * h * .06 + h * .12
    bot = cv2.resize(rng.normal(0, 1, (1, 10)).astype(np.float32), (w, 1), interpolation=cv2.INTER_CUBIC)[0] * h * .06 + h * .9
    body = np.clip(np.minimum(yy - top[None], bot[None] - yy) / 3, 0, 1)
    streak = .82 + .18 * cv2.GaussianBlur(rng.random((h, w)).astype(np.float32), (0, 0), sigmaX=12, sigmaY=.8)
    grow = np.clip((p * w * 1.05 - xx) / 14, 0, 1)
    out = np.zeros((h, w, 4), np.float32); out[..., :3] = color[:3]; out[..., 3] = 255 * body * streak * grow * (color[3] / 255)
    return out


# ---------- compositing ----------
def over(dst, src, x, y, alpha=1.0):
    """Alpha-composite float RGBA src onto uint8 RGB dst at (x, y) (top-left). Clips to frame."""
    H, W = dst.shape[:2]; h, w = src.shape[:2]; x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1: return dst
    s = src[y0 - y:y1 - y, x0 - x:x1 - x]; a = s[..., 3:4] / 255 * alpha
    d = dst[y0:y1, x0:x1].astype(np.float32); dst[y0:y1, x0:x1] = (d * (1 - a) + s[..., :3] * a).astype(np.uint8)
    return dst


def accent_from(img, fallback='#2B2B2B'):
    """An accent colour taken from a picture's own fills (its most common clearly-coloured hue), so the title or
    highlighter matches the content instead of a fixed palette. img: path, PIL image or RGBA array."""
    a = np.array(Image.open(img).convert('RGBA') if isinstance(img, str) else (img.convert('RGBA') if isinstance(img, Image.Image) else img)).astype(np.float32)
    px = a[a[..., 3] > 200][:, :3]
    if not len(px): return hexc(fallback)
    hsv = cv2.cvtColor(px[None].astype(np.uint8), cv2.COLOR_RGB2HSV)[0]
    ok = (hsv[:, 1] > 70) & (hsv[:, 2] > 60) & (hsv[:, 2] < 235)
    if ok.sum() < 50: return hexc(fallback)
    hist = np.bincount(hsv[ok, 0] // 6, minlength=31); b = int(np.argmax(hist))
    sel = px[ok][(hsv[ok, 0] // 6) == b]; c = np.median(sel, 0)
    return (int(c[0]), int(c[1]), int(c[2]), 255)


def ease(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)


def karaoke(dst, words, t, S, y, size=64, max_words=3):
    """Pack-styled karaoke captions: the spoken word pops in the pack's accent; raster text with ink outline."""
    act = [i for i, w in enumerate(words) if w['start'] <= t < w['end'] + .25]
    if not act: return dst
    i = act[-1]; g0 = (i // max_words) * max_words; grp = words[g0:g0 + max_words]
    f = font(S, 'caption', size); ink = hexc(S['colors']['ink']); hi = hexc(S['colors']['accent']); base = hexc(S['colors'].get('accent2', '#FFFFFF'))
    imgs = []
    for j, w in enumerate(grp):
        on = g0 + j == i; pop = 1 + .12 * math.exp(-max(0, t - w['start']) * 12) if on else 1
        im = text_img(w['word'], font(S, 'caption', int(size * pop)), hi if on else base, stroke=6, stroke_color=ink); imgs.append(im)
    tw = sum(im.shape[1] for im in imgs) + 14 * (len(imgs) - 1); x = (dst.shape[1] - tw) / 2
    for im in imgs: over(dst, im, x, y - im.shape[0] / 2); x += im.shape[1] + 14
    return dst


def end_card(dst, S, p, name, handle=''):
    """Raster end card: avatar photo (if the pack has one) cropped round by a soft mask, name writes on, handle fades."""
    H, W = dst.shape[:2]; c = S['colors']
    ec = S.get('endCard', {}); av = ec.get('avatar')
    cy = H * .42
    if av and os.path.exists(f'{HERE}/{av}'):
        r = int(W * .16); im = Image.open(f'{HERE}/{av}').convert('RGB').resize((2 * r, 2 * r), Image.LANCZOS)
        m = np.zeros((2 * r, 2 * r), np.float32); cv2.circle(m, (r, r), r - 2, 1, -1, cv2.LINE_AA)  # mask only, never drawn
        a = np.dstack([np.array(im, np.float32), m * 255 * ease(p * 2)])
        over(dst, a, W / 2 - r, cy - r * 1.5)
    t = text_img(name, font(S, 'title', int(W * .085)), hexc(c['ink'])); t = write_on(t, ease(p * 1.6 - .2))
    over(dst, t, (W - t.shape[1]) / 2, cy + W * .1)
    if handle:
        h = text_img(handle, font(S, 'body', int(W * .05)), hexc(c.get('mark', c['ink']))); over(dst, h, (W - h.shape[1]) / 2, cy + W * .22, ease(p * 2 - 1))
    return dst


def encode(frames_iter, out, W, H, fps=30, audio=None):
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-']
    if audio: cmd += ['-i', audio, '-c:a', 'aac', '-b:a', '192k', '-shortest']
    cmd += ['-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for fr in frames_iter: pr.stdin.write(fr.tobytes())
    pr.stdin.close(); pr.wait(); return out


# ---------- drawing hand (photographic PNG that holds the pen; opt-in, on by default only in packs with "hand") ----------
HANDS = {k: v for k, v in json.load(open(f'{HERE}/hands/hands.json')).items() if not k.startswith('_')}


def hand_anchors(rgba, tip=None, wrist=None):
    """Tool tip, wrist and arm direction of a cut-out hand PNG (RGBA array). The arm is the widest run of the
    cut-out touching the picture edge; the tip is the cut-out point farthest from it (the end of the tool); the
    wrist is the narrowest cross-section between the knuckles and the arm. Pass tip / wrist to override."""
    a = np.asarray(rgba); m = a[..., 3] > 128; h, w = m.shape
    band = np.zeros_like(m); band[:3] = band[-3:] = True; band[:, :3] = band[:, -3:] = True
    e = (m & band).astype(np.uint8)
    n, lab, st, cen = cv2.connectedComponentsWithStats(e, 8)
    ys, xs = np.nonzero(m)
    if n > 1:
        base = cen[1 + np.argmax(st[1:, 4])]
    else:                                   # floating cut-out: the arm end is the far end of the main axis
        c = np.array([xs.mean(), ys.mean()]); d2 = (xs - c[0]) ** 2 + (ys - c[1]) ** 2; k = np.argmax(d2)
        base = np.array([xs[k], ys[k]], float)
    if tip is None:
        d2 = (xs - base[0]) ** 2 + (ys - base[1]) ** 2; k = np.argsort(d2)[-30:]
        tip = (float(xs[k].mean()), float(ys[k].mean()))
    tip = np.array(tip, float); u = base - tip; L = float(np.hypot(*u)); u = u / L
    if wrist is None:
        s = (xs - tip[0]) * u[0] + (ys - tip[1]) * u[1]; q = -(xs - tip[0]) * u[1] + (ys - tip[1]) * u[0]
        nb = 120; bi = np.clip((s / L * nb).astype(int), 0, nb - 1)
        lo = np.full(nb, np.inf); hi = np.full(nb, -np.inf); np.minimum.at(lo, bi, q); np.maximum.at(hi, bi, q)
        wd = np.where(np.isfinite(lo), hi - lo, 0); wd = np.convolve(wd, np.ones(5) / 5, 'same')
        i0 = int(nb * .12) + int(np.argmax(wd[int(nb * .12):int(nb * .55)]))
        i1 = i0 + int(np.argmin(wd[i0:int(nb * .88)])); sw = (i1 + .5) / nb * L
        wrist = tip + u * sw + np.array([-u[1], u[0]]) * (lo[i1] + hi[i1]) / 2
    wrist = np.array(wrist, float)
    return {'tip': tuple(tip), 'wrist': tuple(wrist), 'arm_angle_deg': math.degrees(math.atan2(u[1], u[0]))}


def hand_ids(tool=None):
    """Library hand ids, optionally only those whose tool kind matches (marker, pen, pencil, chalk, fountain)."""
    return sorted(k for k, v in HANDS.items() if tool is None or v.get('kind') == tool)


def pick_hand(kind='random', seed=0):
    """Resolve 'random' / 'random:<tool kind>' to a library id, deterministically by seed."""
    if not str(kind).startswith('random'): return kind
    tool = kind.split(':', 1)[1] if ':' in kind else None
    ids = hand_ids(tool) or hand_ids(); return ids[np.random.default_rng(seed).integers(len(ids))]


class Hand:
    """A real photographed hand holding a marker / chalk / pen. Its tool tip is pinned to the drawing tip every
    frame (the tip never leaves the line); only the hand around it moves: a slow natural wobble and a small lean
    that lags behind the stroke direction, both rotations ABOUT the tip. Soft drop shadow on the board.
    kind = a library id (hand_ids(): 'marker-wheatish', 'pen-dark', ...), 'random' / 'random:pen' (picked by
    seed, so every video can get a different hand), or the path of your own cut-out PNG (tip found by
    hand_anchors(); tip=(x, y) overrides). Size is natural: tip-to-wrist = `size` x frame_h (about a 20%-tall
    hand); the forearm shows for `arm` x the hand length past the wrist and then fades out, so it never runs
    across the board. scale= sets the image scale directly instead of size.
    Use HandPath to enter from off-frame before a draw, glide between draws and exit after."""
    def __init__(self, kind='marker', scale=None, shadow=.30, seed=0, size=.34, frame_h=720, arm=.75, fade=.55, tip=None):
        if isinstance(kind, str) and kind.lower().endswith('.png') and os.path.exists(kind):
            img = np.array(Image.open(kind).convert('RGBA')); A = hand_anchors(img, tip=tip); self.kind = os.path.basename(kind)
            J = {'tip': A['tip'], 'wrist': A['wrist'], 'arm_angle_deg': A['arm_angle_deg']}
        else:
            kind = pick_hand(kind, seed); J = HANDS[kind]; self.kind = kind
            img = np.array(Image.open(f'{HERE}/hands/{J["file"]}').convert('RGBA'))
            if tip is not None: J = dict(J, tip=tip)
            if 'wrist' not in J: J = dict(J, **{k: v for k, v in hand_anchors(img, tip=J['tip']).items() if k == 'wrist'})
        self.img = img.astype(np.float32); self.meta = J
        self.tip0 = np.array(J['tip'], np.float32); self.wrist0 = np.array(J['wrist'], np.float32)
        self.hand_len = float(np.hypot(*(self.wrist0 - self.tip0)))
        u = (self.wrist0 - self.tip0) / max(self.hand_len, 1e-6); self.arm = math.atan2(u[1], u[0])
        # natural forearm: keep `arm` x hand length past the wrist, fading out over the last `fade` of it
        Hh, Ww = self.img.shape[:2]; yy, xx = np.mgrid[0:Hh, 0:Ww].astype(np.float32)
        s = (xx - self.tip0[0]) * u[0] + (yy - self.tip0[1]) * u[1]
        bd = np.zeros((Hh, Ww), bool); bd[:3] = bd[-3:] = True; bd[:, :3] = bd[:, -3:] = True
        cut = s[bd & (self.img[..., 3] > 128) & (s > self.hand_len)]           # where the photo's own arm is cut off
        self.arm_end = min(self.hand_len * (1 + arm), float(cut.min()) - 2 if cut.size else 1e9)
        f = max(fade * (self.arm_end - self.hand_len), 1.0)
        self.img[..., 3] *= np.clip((self.arm_end - s) / f, 0, 1)
        self.scale = scale if scale is not None else size * frame_h / self.hand_len
        self.shadow = shadow; self.seed = seed

    def reach(self):
        """Longest visible distance from the tool tip along the arm, in frame px (hand + forearm)."""
        return self.arm_end * self.scale

    def matrix(self, tip, t, lean=0.0, lift=0.0):
        """2x3 affine: hand image -> frame, with the tool tip landing exactly on `tip`."""
        ang = 1.4 * math.sin(t * 1.9 + self.seed) + .7 * math.sin(t * 4.7 + 2 * self.seed) + lean
        s = self.scale * (1 + lift)
        M = cv2.getRotationMatrix2D((float(self.tip0[0]), float(self.tip0[1])), ang, s)
        M[:, 2] += np.array(tip, np.float64) - self.tip0
        return M

    def tip_in_frame(self, tip, t, lean=0.0, lift=0.0):
        M = self.matrix(tip, t, lean, lift); return M @ np.array([self.tip0[0], self.tip0[1], 1.0])

    def draw(self, dst, tip, t, lean=0.0, lift=0.0, alpha=1.0):
        H, W = dst.shape[:2]; M = self.matrix(tip, t, lean, lift)
        hand = cv2.warpAffine(self.img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        a = hand[..., 3:4] / 255 * alpha
        if self.shadow > 0:   # soft shadow offset down-right, grows when the hand lifts
            off = (14 + 40 * lift) * self.scale / .62
            Ms = M.copy(); Ms[:, 2] += (off, off * 1.2)                  # shifted copy, no wrap-around
            sh = cv2.warpAffine(self.img[..., 3], Ms, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
            sh = cv2.GaussianBlur(sh, (0, 0), 9 + 20 * lift)[..., None] / 255 * self.shadow * alpha
            d = dst.astype(np.float32) * (1 - sh * .85)
        else:
            d = dst.astype(np.float32)
        dst[:] = np.clip(d * (1 - a) + hand[..., :3] * a, 0, 255).astype(np.uint8)
        return dst

    def offscreen(self, tip, W, H):
        """Where the hand rests out of frame: back along its own forearm."""
        d = max(W, H) * 1.1 + self.reach(); return (tip[0] + math.cos(self.arm) * d, tip[1] + math.sin(self.arm) * d)


class HandPath:
    """Moves one Hand across a list of draws: segments = [(t0, t1, tip_fn)], tip_fn(t) -> frame (x, y) or None.
    In a segment the tip is pinned to tip_fn. Gaps shorter than `glide` are a lifted glide to the next start;
    longer gaps (and before the first / after the last) the hand exits and re-enters from off-frame."""
    def __init__(self, hand, segments, enter=.6, exit=.5, glide=1.2):
        self.h = hand; self.seg = sorted(segments, key=lambda s: s[0]); self.enter = enter; self.exit = exit; self.glide = glide
        self._ends = {}

    def _at(self, i, t):
        t0, t1, fn = self.seg[i]
        for k in range(40):   # tip may be None for a moment (between strokes): hold the nearest known point
            for tt in (t - k / 60, t + k / 60):
                if t0 <= tt <= t1:
                    p = fn(tt)
                    if p is not None: return p
        return None

    def _start(self, i): return self._at(i, self.seg[i][0] + 1e-4)
    def _end(self, i): return self._at(i, self.seg[i][1] - 1e-4)

    def state(self, t, W, H):
        """(tip, lean, lift) or None when the hand is out of frame."""
        for i, (t0, t1, fn) in enumerate(self.seg):
            if t0 <= t <= t1:
                p = self._at(i, t)
                if p is None: return None
                q = self._at(i, max(t0, t - .08)) or p
                vx = p[0] - q[0]; lean = float(np.clip(-vx * .06, -4, 4))   # body lags the stroke
                return p, lean, 0.0
        for i in range(len(self.seg)):
            t0 = self.seg[i][0]; prev = self.seg[i - 1][1] if i else -1e9
            if prev < t < t0:
                a = self._start(i)
                if a is None: return None
                if i and t0 - prev <= self.glide:              # lifted glide between two draws
                    b = self._end(i - 1) or a; u = ease((t - prev) / (t0 - prev))
                    return (b[0] + (a[0] - b[0]) * u, b[1] + (a[1] - b[1]) * u), 0.0, .05 * math.sin(math.pi * u)
                if i and t < prev + self.exit:
                    pass
                elif t >= t0 - self.enter:                     # enter from off-frame
                    o = self.h.offscreen(a, W, H); u = ease((t - (t0 - self.enter)) / self.enter)
                    return (o[0] + (a[0] - o[0]) * u, o[1] + (a[1] - o[1]) * u), 0.0, .06 * (1 - u)
        for i, (t0, t1, fn) in enumerate(self.seg):            # exit after a draw
            nxt = self.seg[i + 1][0] if i + 1 < len(self.seg) else 1e9
            if t1 < t <= t1 + self.exit and not (nxt - t1 <= self.glide):
                b = self._end(i)
                if b is None: return None
                o = self.h.offscreen(b, W, H); u = ease((t - t1) / self.exit)
                return (b[0] + (o[0] - b[0]) * u, b[1] + (o[1] - b[1]) * u), 0.0, .06 * u
        return None

    def draw(self, dst, t):
        st = self.state(t, dst.shape[1], dst.shape[0])
        if st is not None: self.h.draw(dst, st[0], t, lean=st[1], lift=st[2])
        return dst


def hand_for(S, hand=None, seed=None, **kw):
    """The video's drawing hand: `hand` (per-video override, e.g. props hand) else the pack's style.json "hand",
    as a library id, 'random' / 'random:<tool>' (seed, else the pack's "handSeed") or a PNG path. None when
    neither names one (old packs)."""
    k = hand or S.get('hand')
    if not k: return None
    if seed is None: seed = S.get('handSeed', 0)
    ok = k in HANDS or str(k).startswith('random') or (str(k).lower().endswith('.png') and os.path.exists(k))
    return Hand(k, seed=seed, **kw) if ok else None


# ---------- talking host (Rigpop Talk method; docs/CHARACTERS.md "Talking characters") ----------
def host(pack='dentist', **kw):
    """A talking host for any handdrawn video: hosts/talker.Talker. pack = a hosts/ name, a pack dir or a talker.Pack.
    Draw with h.draw(frame_uint8, t, x, y_bottom) and log with h.mark(log, frame, 'host', info). Pose, mouth and blink
    are one image with one sub-pixel transform: never paste face patches separately with over()."""
    import sys as _s
    _hd = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'hosts')
    if _hd not in _s.path: _s.path.insert(0, _hd)
    from talker import Talker
    if isinstance(pack, str) and not os.path.isdir(pack): pack = os.path.join(_hd, pack)
    return Talker(pack, **kw)
