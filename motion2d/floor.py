"""Floor lock: characters walk ON the floor of a background, never up a wall, and get smaller as they walk away.

  floor = Floor(poly=[(x, y), ...], near_y=1060, far_y=640, near_scale=1.0, far_scale=0.62)
  path  = floor.path([(1500, 1000), (700, 960), (520, 820)])     # waypoints on the floor, background px
  im, (x, y), s = walk_along(fwalk, path, t, base_scale)         # fwalk = flipbook.FlipWalk
  python3 motion2d/floor.py preview scene.json bg.png out.png     # draw floor + path to eyeball before rendering

The floor polygon is marked once per background (where feet may stand). Every waypoint and every rendered foot point
is tested against it: OffFloorError at plan time, not a wall-walk discovered in the final video.
"""
import json, math, sys
from PIL import Image, ImageDraw


class OffFloorError(RuntimeError):
    pass


def _inside(pt, poly):
    x, y = pt; n = len(poly); c = False
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-9) + x1:
            c = not c
    return c


class Floor:
    def __init__(self, poly, near_y, far_y, near_scale=1.0, far_scale=0.6, margin=6):
        self.poly, self.ny, self.fy, self.ns, self.fs, self.m = [tuple(p) for p in poly], near_y, far_y, near_scale, far_scale, margin

    def scale_at(self, y):
        """depth scale from the feet's y: far_y -> far_scale, near_y -> near_scale (linear, clamped)."""
        u = (y - self.fy) / max(1e-6, self.ny - self.fy)
        return self.fs + (self.ns - self.fs) * min(1.0, max(0.0, u))

    def on_floor(self, pt):
        x, y = pt
        return _inside((x, y), self.poly) and _inside((x, y - self.m), self.poly)

    def require(self, pt, what='point'):
        if not self.on_floor(pt):
            raise OffFloorError(f'{what} {tuple(round(v) for v in pt)} is off the floor (wall, furniture or outside the floor polygon)')

    def path(self, pts, step=8):
        for i, p in enumerate(pts):
            self.require(p, f'waypoint {i}')
        P = Path(self, pts)
        for d in range(0, int(P.length) + 1, step):           # every stretch between waypoints stays on the floor too
            self.require(P.point(d), f'path at {d}px')
        return P


class Path:
    def __init__(self, floor, pts):
        self.f, self.p = floor, [tuple(map(float, q)) for q in pts]
        self.seg = [math.dist(a, b) for a, b in zip(self.p, self.p[1:])]
        self.length = sum(self.seg)

    def point(self, d):
        d = max(0.0, min(d, self.length))
        for (a, b), L in zip(zip(self.p, self.p[1:]), self.seg):
            if d <= L or L == self.seg[-1]:
                u = d / max(L, 1e-6)
                return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
            d -= L
        return self.p[-1]

    def heading(self, d):
        a = self.point(max(0, d - 4)); b = self.point(min(self.length, d + 4))
        return 'left' if b[0] < a[0] else 'right'


def walk_along(fwalk, path, t, base_scale, foot_y_canvas=None):
    """Place a FlipWalk on a floor Path. The planted-shoe stride (canvas px) is turned into distance along the path at the
    current depth scale, so feet stay locked even as the character shrinks into the room. Returns (rgba, top_left, scale);
    the drawing is mirrored when the path heads the other way than the drawings face. Stops on the last waypoint."""
    im, dx, dy = fwalk.at(t)
    dist, s, k = 0.0, base_scale * path.f.scale_at(path.p[0][1]), int(t * 24 * fwalk.fb.speed)
    # integrate drawing by drawing: each drawing's travel uses the scale where it happens
    tr = fwalk.st['travel_per_drawing']; holds = [f['hold'] for f in fwalk.fb.frames]; n = len(tr)
    acc, i, kk = 0, 0, 0
    while kk + holds[i % n] <= k:
        y = path.point(dist)[1]; dist += tr[i % n] * base_scale * path.f.scale_at(y)
        kk += holds[i % n]; i += 1
        if dist >= path.length:
            break
    done = dist >= path.length
    x, y = path.point(dist)
    s = base_scale * path.f.scale_at(y)
    if done:
        im = fwalk.fb.ims[0]
    if path.heading(min(dist, path.length - 1)) != fwalk.st['facing']:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    fy = foot_y_canvas if foot_y_canvas is not None else im.height - 20
    ch_w = im.width * s
    left, right = (x - ch_w * 0.12, y), (x + ch_w * 0.12, y)
    for q in (left, right):
        path.f.require(q, 'foot')
    return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS), \
        (int(x - im.width * s / 2), int(y - fy * s + (0 if done else dy * s))), s


def preview(scene, bg, out):
    sc = json.load(open(scene)); fl = sc['floor']
    im = Image.open(bg).convert('RGBA'); ov = Image.new('RGBA', im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    d.polygon([tuple(p) for p in fl['poly']], fill=(0, 255, 0, 60), outline=(0, 200, 0, 255))
    for w in sc.get('paths', {}).values():
        d.line([tuple(p) for p in w], fill=(255, 0, 0, 255), width=6)
        for p in w:
            d.ellipse((p[0] - 9, p[1] - 9, p[0] + 9, p[1] + 9), fill=(255, 0, 0, 255))
    im.alpha_composite(ov); im.convert('RGB').save(out)
    F = Floor(fl['poly'], fl['near_y'], fl['far_y'], fl.get('near_scale', 1.0), fl.get('far_scale', 0.6))
    bad = []
    for name, w in sc.get('paths', {}).items():
        try:
            F.path(w)
        except OffFloorError as e:
            bad.append(f'{name}: {e}')
    return bad


if __name__ == '__main__':
    if len(sys.argv) != 5 or sys.argv[1] != 'preview':
        sys.exit(__doc__)
    bad = preview(*sys.argv[2:])
    print('\n'.join(bad) if bad else 'FLOOR OK: every path stays on the floor'); sys.exit(1 if bad else 0)
