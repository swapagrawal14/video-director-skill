"""2.5D depth camera for ONE painted raster set (no 3D models, no SVG).

Give it a painted background plate; it gets a depth map, then flies a virtual camera through
the painting: dolly in/out, crane up/down, orbit (small arc), truck, and a drone-like fly-through.
Near things slide faster than far things (real parallax, not a flat Ken Burns zoom), and the
holes that open up behind near objects are filled from the background (edge stretch, or OpenCV
inpaint). Every frame is a pure function of t.

    from depthcam import DepthCam
    cam = DepthCam('set.png', size=(720, 1280))            # depth='auto': model if present, else heuristic
    im = cam.frame(t, move='dolly_in', dur=3.0, amount=0.35)
    im = cam.frame(t, move=['crane_down', 'dolly_in'], dur=3.0, amount=0.3)
    im = cam.render(tz=0.2, ty=-0.1, yaw=4)                # raw pose, units of the nearest depth

Depth sources (cam.depth_source says which one was used):
  * 'onnx'       Depth-Anything-V2-small (ONNX, ~27 MB, CPU). Not shipped: run
                 `python3 motion2d/depthcam.py --download-model` once (cached in ~/.cache/vds-depth,
                 override with VDS_DEPTH_MODEL=/path/model.onnx). Needs onnxruntime.
  * 'heuristic'  vertical gradient (floor near, ceiling/sky far) + a little detail, zero deps.
  * a PNG path   your painted depth map (white = near, black = far). An RGBA PNG only overrides
                 where alpha > 0, so you can paint just the hero props over the heuristic/model.
  * a numpy array, same convention.

CLI (test clip):
    python3 motion2d/depthcam.py set.png out.mp4 --move flythrough --secs 4 [--depth auto|heuristic|d.png]
    python3 motion2d/depthcam.py set.png --save-depth set.depth.png      # inspect / hand-paint the map
"""
import math, os, sys, subprocess, urllib.request
import numpy as np, cv2
from PIL import Image

MODEL_URL = 'https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_int8.onnx'
MODEL_PATH = os.environ.get('VDS_DEPTH_MODEL') or os.path.join(os.path.expanduser('~'), '.cache', 'vds-depth', 'da2s_int8.onnx')


# ---------------------------------------------------------------- easing (pure, closed-form)
def _clamp(x): return 0.0 if x < 0 else 1.0 if x > 1 else x
EASES = {
    'linear': lambda u: _clamp(u),
    'smooth': lambda u: (lambda x: x * x * (3 - 2 * x))(_clamp(u)),
    'inout': lambda u: (lambda x: 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2)(_clamp(u)),
    'out': lambda u: 1 - (1 - _clamp(u)) ** 3,
    'in': lambda u: _clamp(u) ** 3,
    # drone feel: quick start, long glide, soft landing
    'drone': lambda u: (lambda x: 1 - (1 - x) ** 2.2 if x < 1 else 1.0)(_clamp(u)) * 0.985 + 0.015 * _clamp(u),
}


# ---------------------------------------------------------------- depth
def download_model(path=MODEL_PATH, url=MODEL_URL):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.part'
    urllib.request.urlretrieve(url, tmp)
    os.replace(tmp, path)
    return path


def depth_onnx(rgb, model_path=MODEL_PATH, size=518):
    """Depth-Anything-V2 relative depth -> float32 HxW in [0,1], 1 = near."""
    import onnxruntime as ort
    H, W = rgb.shape[:2]
    s = size / min(H, W)
    h, w = max(14, int(round(H * s / 14)) * 14), max(14, int(round(W * s / 14)) * 14)
    x = cv2.resize(rgb, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    x = (x - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    so = ort.SessionOptions(); so.log_severity_level = 3
    sess = ort.InferenceSession(model_path, so, providers=['CPUExecutionProvider'])
    d = sess.run(None, {sess.get_inputs()[0].name: x})[0][0]      # disparity-like: big = near
    d = cv2.resize(d.astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    return _normalize(d)


def depth_heuristic(rgb, horizon=0.45, detail=0.0):
    """No-model fallback: floor gets nearer toward the bottom, everything above the horizon is a
    back wall/sky at constant far depth, plus a touch of local contrast so props pop a little."""
    H, W = rgb.shape[:2]
    y = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    base = np.clip((y - horizon) / max(1e-3, 1 - horizon), 0, 1) ** 1.2 * 0.85 + 0.15 * y
    d = np.repeat(base, W, 1)
    if detail:
        g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
        sat = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)[..., 1].astype(np.float32) / 255.0
        loc = cv2.GaussianBlur(np.abs(g - cv2.GaussianBlur(g, (0, 0), 25)) + 0.5 * sat, (0, 0), 6)
        d = d + detail * (loc - loc.mean()) / (loc.std() + 1e-6) * 0.5
    return _normalize(d)


def _normalize(d, lo=1, hi=99):
    a, b = np.percentile(d, lo), np.percentile(d, hi)
    return np.clip((d - a) / max(b - a, 1e-6), 0, 1).astype(np.float32)


def load_depth(depth, rgb, model_path=MODEL_PATH):
    """-> (depth float32 HxW in [0,1] at rgb's size, source name)"""
    H, W = rgb.shape[:2]
    if isinstance(depth, np.ndarray):
        d = depth.astype(np.float32)
        if d.max() > 1.5: d = d / 255.0
        return cv2.resize(d, (W, H), interpolation=cv2.INTER_LINEAR), 'array'
    if isinstance(depth, str) and depth not in ('auto', 'onnx', 'heuristic'):
        im = Image.open(depth)
        if im.mode in ('RGBA', 'LA'):                       # painted override on top of auto
            a = np.array(im.convert('LA').resize((W, H), Image.BILINEAR)).astype(np.float32) / 255.0
            base, src = load_depth('auto', rgb, model_path)
            return base * (1 - a[..., 1]) + a[..., 0] * a[..., 1], src + '+painted'
        return np.array(im.convert('L').resize((W, H), Image.BILINEAR)).astype(np.float32) / 255.0, 'painted'
    if depth in ('auto', 'onnx', None):
        ok = os.path.exists(model_path)
        if ok:
            try:
                import onnxruntime  # noqa: F401
            except ImportError:
                ok = False
        if ok:
            return depth_onnx(rgb, model_path), 'onnx'
        if depth == 'onnx':
            raise RuntimeError(f'depth model not found at {model_path}; run depthcam.py --download-model')
    return depth_heuristic(rgb), 'heuristic'


# ---------------------------------------------------------------- moves
def _rot(yaw, pitch, roll):
    """camera-to-world rotation (degrees). yaw + = look right, pitch + = look up, roll + = clockwise."""
    y, p, r = (math.radians(v) for v in (yaw, pitch, roll))
    Ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
    Rz = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
    return Ry @ Rx @ Rz


def move_pose(move, u, amount=None, focus=1.6, direction=1):
    """Camera pose for a named move at eased progress u in [0,1].
    Units: depth 1.0 = the nearest thing in the set. Returns dict(tx,ty,tz,yaw,pitch,roll,zoom)."""
    P = dict(tx=0.0, ty=0.0, tz=0.0, yaw=0.0, pitch=0.0, roll=0.0, zoom=1.0)
    d = direction
    if move in ('dolly_in', 'push_in'):
        P['tz'] = (amount or 0.35) * u
    elif move in ('dolly_out', 'pull_out'):
        a = amount or 0.35; P['tz'] = a * (1 - u)
    elif move in ('crane_up', 'pedestal_up'):
        a = amount or 0.25; P['ty'] = -a * u + a * 0.5; P['pitch'] = math.degrees(math.atan2(P['ty'], focus))
    elif move in ('crane_down', 'pedestal_down'):
        a = amount or 0.25; P['ty'] = -a * (1 - u) + a * 0.5; P['pitch'] = math.degrees(math.atan2(P['ty'], focus))
    elif move in ('truck', 'truck_right', 'truck_left'):
        a = (amount or 0.22) * (-1 if move == 'truck_left' else 1) * d; P['tx'] = a * (u - 0.5)
    elif move in ('orbit', 'arc'):
        a = math.radians((amount or 8.0) * d * (u - 0.5) * 2)     # amount = max yaw in degrees
        P['tx'] = -focus * math.sin(a); P['tz'] = focus * (1 - math.cos(a)); P['yaw'] = math.degrees(a)
    elif move in ('flythrough', 'fly', 'drone'):
        a = amount or 0.55
        P['tz'] = a * u                                            # glide forward
        P['ty'] = -0.18 * a * (1 - u) + 0.09 * a                   # descend while pushing in
        P['pitch'] = math.degrees(math.atan2(P['ty'], focus))
        P['yaw'] = 3.0 * d * math.sin(math.pi * u)                  # slight drift and back
        P['roll'] = -1.5 * d * math.sin(math.pi * u)               # bank into the drift
    elif move in ('hold', 'none', None):
        pass
    else:
        raise ValueError(f'unknown move {move!r}')
    return P


MOVES = ('dolly_in', 'dolly_out', 'crane_up', 'crane_down', 'orbit', 'truck', 'truck_left', 'flythrough', 'hold')


# ---------------------------------------------------------------- the camera
class DepthCam:
    """One painted set -> a 2.5D camera. size = output (W, H). overscan > 1 keeps the frame inside
    the painting during moves. depth_range = how far the far wall is, in units of the nearest depth
    (bigger = stronger parallax). work = internal splat scale (0.5 = half res, fast)."""

    def __init__(self, set_png, depth='auto', size=(720, 1280), overscan=1.12, depth_range=4.0,
                 fov=52.0, work=0.5, inpaint='stretch', model_path=MODEL_PATH, smooth=2):
        im = set_png if isinstance(set_png, Image.Image) else Image.open(set_png)
        self.W, self.H = size
        self.overscan, self.fov, self.work, self.inpaint = overscan, fov, work, inpaint
        rgb = np.array(im.convert('RGB'))
        # cover-fit the set to the overscanned output (no letterbox)
        SW, SH = int(round(self.W * overscan)), int(round(self.H * overscan))
        k = max(SW / rgb.shape[1], SH / rgb.shape[0])
        rs = cv2.resize(rgb, (max(SW, int(round(rgb.shape[1] * k))), max(SH, int(round(rgb.shape[0] * k)))),
                        interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        y0, x0 = (rs.shape[0] - SH) // 2, (rs.shape[1] - SW) // 2
        self.src = np.ascontiguousarray(rs[y0:y0 + SH, x0:x0 + SW])
        d, self.depth_source = load_depth(depth, self.src, model_path)
        if smooth: d = cv2.bilateralFilter(d, 7, 0.08, smooth * 3)
        self.depth = np.clip(d, 0, 1).astype(np.float32)
        self.depth_range = depth_range
        self.bg = _background_plate(self.src, self.depth, band=int(0.06 * self.W))
        self.f = (self.H / 2) / math.tan(math.radians(fov) / 2)
        # half-res point cloud (built once)
        self.sw, self.sh = max(8, int(SW * work)), max(8, int(SH * work))
        ds = _snap_edges(cv2.resize(self.depth, (self.sw, self.sh), interpolation=cv2.INTER_AREA))
        zn, zf = 1.0, float(depth_range)
        z = 1.0 / (ds * (1 / zn - 1 / zf) + 1 / zf)                 # metric depth, 1 = nearest
        gx, gy = np.meshgrid((np.arange(self.sw) + 0.5) / work, (np.arange(self.sh) + 0.5) / work)
        u = gx - SW / 2; v = gy - SH / 2                              # output-pixel units, centred
        self._z = z.ravel().astype(np.float32)
        self._P = np.stack([u.ravel() * self._z / self.f, v.ravel() * self._z / self.f, self._z], 1).astype(np.float32)
        self._srcxy = np.stack([gx.ravel(), gy.ravel()], 1).astype(np.float32)   # full-res source px
        self._disp = ds.ravel()

    # -- low level: any pose --------------------------------------------------------------
    def render(self, tx=0.0, ty=0.0, tz=0.0, yaw=0.0, pitch=0.0, roll=0.0, zoom=1.0, return_mask=False):
        R = _rot(yaw, pitch, roll).astype(np.float32)
        Pc = (self._P - np.array([tx, ty, tz], np.float32)) @ R          # world -> camera (R orthonormal)
        Z = Pc[:, 2]
        ok = Z > 0.08
        f = self.f * zoom
        ww, wh = int(round(self.W * self.work)), int(round(self.H * self.work))
        x = (Pc[:, 0] / np.maximum(Z, 1e-4) * f + self.W / 2) * self.work
        y = (Pc[:, 1] / np.maximum(Z, 1e-4) * f + self.H / 2) * self.work
        mag = np.where(ok, f / np.maximum(Z, 1e-4) * (self._z / self.f), 1.0)    # local scale change
        # footprint: magnified points cover 2x2 / 3x3 work pixels so near objects stay solid
        fp = np.clip(np.ceil(mag - 0.15), 1, 3).astype(np.int32)
        xi0, yi0 = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
        idx_all, key_all, pid_all = [], [], []
        base = np.nonzero(ok)[0]
        for oy in range(3):
            for ox in range(3):
                sel = base if (ox == 0 and oy == 0) else base[fp[base] > max(ox, oy)]
                if not len(sel): continue
                xi, yi = xi0[sel] + ox, yi0[sel] + oy
                inb = (xi >= 0) & (xi < ww) & (yi >= 0) & (yi < wh)
                sel, xi, yi = sel[inb], xi[inb], yi[inb]
                idx_all.append(yi * ww + xi); key_all.append(Z[sel]); pid_all.append(sel)
        tid = np.concatenate(idx_all); zz = np.concatenate(key_all); pid = np.concatenate(pid_all)
        order = np.lexsort((zz, tid))                                   # per target pixel: nearest first
        tid, pid = tid[order], pid[order]
        first = np.ones(len(tid), bool); first[1:] = tid[1:] != tid[:-1]
        tid, pid = tid[first], pid[first]
        # inverse map at work res: source coordinate (full-res px) with sub-pixel correction
        mx = np.full(ww * wh, np.nan, np.float32); my = np.full(ww * wh, np.nan, np.float32)
        dz = np.full(ww * wh, -1.0, np.float32)
        cx = (tid % ww + 0.5) - x[pid]; cy = (tid // ww + 0.5) - y[pid]
        m = np.maximum(mag[pid], 0.25)
        mx[tid] = self._srcxy[pid, 0] + cx / self.work / m
        my[tid] = self._srcxy[pid, 1] + cy / self.work / m
        dz[tid] = self._disp[pid]
        mx, my, dz = mx.reshape(wh, ww), my.reshape(wh, ww), dz.reshape(wh, ww)
        hole = dz < 0
        mx, my, dzf = _fill_from_background(mx, my, dz, hole)
        if hole.any():
            # re-aim each hole pixel at the background surface behind it (depth of the farthest
            # neighbour): the reveal shows the set continuing behind the object, not smeared streaks
            dzs = cv2.blur(dzf, (5, 5))
            zn, zf = 1.0, float(self.depth_range)
            zt = 1.0 / (dzs * (1 / zn - 1 / zf) + 1 / zf)
            py, px = np.nonzero(hole)
            xn = ((px + 0.5) / self.work - self.W / 2) / f; yn = ((py + 0.5) / self.work - self.H / 2) / f
            dw = np.stack([xn, yn, np.ones_like(xn)], 1).astype(np.float32) @ R.T      # world ray dirs
            zc = (zt[py, px] - tz) / np.maximum(dw[:, 2], 1e-3)
            Pw = dw * zc[:, None] + np.array([tx, ty, tz], np.float32)
            SW, SH = self.src.shape[1], self.src.shape[0]
            mx[py, px] = Pw[:, 0] * self.f / np.maximum(Pw[:, 2], 1e-3) + SW / 2
            my[py, px] = Pw[:, 1] * self.f / np.maximum(Pw[:, 2], 1e-3) + SH / 2
        # upsample the map to output res and sample the crisp full-res painting
        MX = cv2.resize(mx, (self.W, self.H), interpolation=cv2.INTER_LINEAR) - 0.5
        MY = cv2.resize(my, (self.W, self.H), interpolation=cv2.INTER_LINEAR) - 0.5
        # at map discontinuities (object edges) bilinear would blend two far-apart source spots
        # into speckle; use the nearest map there so edges stay clean
        jump = 2.5 / self.work
        gxm = np.abs(np.diff(mx, axis=1, append=mx[:, -1:])) + np.abs(np.diff(my, axis=1, append=my[:, -1:]))
        gym = np.abs(np.diff(mx, axis=0, append=mx[-1:])) + np.abs(np.diff(my, axis=0, append=my[-1:]))
        disc = ((gxm > jump) | (gym > jump)).astype(np.uint8)
        if disc.any():
            disc = cv2.dilate(disc, np.ones((3, 3), np.uint8))
            D = cv2.resize(disc, (self.W, self.H), interpolation=cv2.INTER_NEAREST).astype(bool)
            MX[D] = cv2.resize(mx, (self.W, self.H), interpolation=cv2.INTER_NEAREST)[D] - 0.5
            MY[D] = cv2.resize(my, (self.W, self.H), interpolation=cv2.INTER_NEAREST)[D] - 0.5
        out = cv2.remap(self.src, MX, MY, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        holes = cv2.resize(hole.astype(np.uint8) * 255, (self.W, self.H), interpolation=cv2.INTER_NEAREST)
        big = cv2.morphologyEx(hole.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        if big.any():                                      # real disocclusions read the cleaned plate
            big = cv2.dilate(big, np.ones((3, 3), np.uint8))
            a = cv2.GaussianBlur(cv2.resize(big * 255, (self.W, self.H), interpolation=cv2.INTER_LINEAR),
                                 (0, 0), 1.5).astype(np.float32)[..., None] / 255.0
            ob = cv2.remap(self.bg, MX, MY, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            out = (out * (1 - a) + ob * a + 0.5).astype(np.uint8)
        if self.inpaint == 'telea' and holes.any():
            # inpaint only real disocclusions (not 1px cracks), at half res for speed
            big = cv2.morphologyEx(holes, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
            if big.any():
                hs = cv2.resize(out, (self.W // 2, self.H // 2), interpolation=cv2.INTER_AREA)
                hm = cv2.resize(big, (self.W // 2, self.H // 2), interpolation=cv2.INTER_NEAREST)
                fill = cv2.resize(cv2.inpaint(hs, hm, 4, cv2.INPAINT_TELEA), (self.W, self.H))
                a = cv2.GaussianBlur(big, (0, 0), 2).astype(np.float32)[..., None] / 255.0
                out = (out * (1 - a) + fill * a).astype(np.uint8)
        img = Image.fromarray(out)
        return (img, holes) if return_mask else img

    # -- high level: named, eased moves; pure function of t -------------------------------------
    def pose(self, t, move='dolly_in', dur=3.0, t0=0.0, ease='smooth', **params):
        u = (ease if callable(ease) else EASES[ease])((t - t0) / max(dur, 1e-6))
        moves = move if isinstance(move, (list, tuple)) else [move]
        P = dict(tx=0.0, ty=0.0, tz=0.0, yaw=0.0, pitch=0.0, roll=0.0, zoom=1.0)
        for mv in moves:
            mp = params.get(mv, params) if isinstance(params.get(mv), dict) else params
            q = move_pose(mv, u, **{k: v for k, v in mp.items() if k in ('amount', 'focus', 'direction')})
            for k in P:
                P[k] = P[k] * q[k] if k == 'zoom' else P[k] + q[k]
        return P

    def frame(self, t, move='dolly_in', dur=3.0, t0=0.0, ease='smooth', **params):
        """PIL RGB frame at time t (seconds). move: a name from MOVES or a list to combine
        (e.g. ['crane_down', 'dolly_in']). params: amount=, focus=, direction=, or per-move dicts
        like dolly_in={'amount': .4}."""
        return self.render(**self.pose(t, move, dur, t0, ease, **params))


def _background_plate(src, depth, band=40, thr=0.08):
    """The set with a band of every near object's rim painted out (OpenCV Telea, half res), so a
    camera move that looks behind an object shows plausible background. Built once per set."""
    k = 2 * max(3, band) + 1
    lo = cv2.erode(depth, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    m = ((depth - lo) > thr).astype(np.uint8) * 255
    if not m.any(): return src.copy()
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))   # take the ink outline too
    h, w = src.shape[:2]
    hs = cv2.resize(src, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    hm = cv2.resize(m, (w // 2, h // 2), interpolation=cv2.INTER_NEAREST)
    fill = cv2.resize(cv2.inpaint(hs, hm, 6, cv2.INPAINT_TELEA), (w, h), interpolation=cv2.INTER_LINEAR)
    a = cv2.GaussianBlur(m, (0, 0), 2).astype(np.float32)[..., None] / 255.0
    return (src * (1 - a) + fill * a + 0.5).astype(np.uint8)


def _snap_edges(d, k=5, thr=0.06):
    """Remove in-between depths along object edges (anti-aliasing in the depth map): each edge pixel
    snaps to the nearer of its local min/max, so objects move as clean layers instead of
    shedding floating fragments."""
    ker = np.ones((k, k), np.uint8)
    lo, hi = cv2.erode(d, ker), cv2.dilate(d, ker)
    edge = (hi - lo) > thr
    snap = np.where(np.abs(d - lo) < np.abs(hi - d), lo, hi)
    return np.where(edge, snap, d).astype(np.float32)


def _fill_from_background(mx, my, dz, hole, max_iter=96):
    """Fill holes in the inverse map from the FARTHEST valid neighbour (smallest disparity):
    disocclusions show stretched background, never smeared foreground."""
    if not hole.any(): return mx, my, dz
    mx, my, dz, hole = mx.copy(), my.copy(), dz.copy(), hole.copy()
    big = np.float32(9.0)
    shifts = ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1))
    for _ in range(max_iter):
        if not hole.any(): break
        key = np.where(hole, big, dz)
        best = np.full(key.shape, big, np.float32); bx = mx.copy(); by = my.copy()
        for sy, sx in shifts:
            k2 = np.roll(np.roll(key, sy, 0), sx, 1)
            better = hole & (k2 < best)
            if better.any():
                best = np.where(better, k2, best)
                bx = np.where(better, np.roll(np.roll(mx, sy, 0), sx, 1), bx)
                by = np.where(better, np.roll(np.roll(my, sy, 0), sx, 1), by)
        got = hole & (best < big)
        mx = np.where(got, bx, mx); my = np.where(got, by, my); dz = np.where(got, best, dz)
        hole = hole & ~got
    if hole.any():                                           # nothing reachable: centre of the set
        mx[hole] = np.nanmean(mx); my[hole] = np.nanmean(my); dz[hole] = 0.0
    return mx, my, dz


# ---------------------------------------------------------------- CLI
def _write(frames_fn, n, out, W, H, fps):
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                          '-r', str(fps), '-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20',
                          '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(np.asarray(frames_fn(i / fps).convert('RGB')).tobytes())
    p.stdin.close(); p.wait()
    if p.returncode: raise RuntimeError('ffmpeg failed')


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='2.5D depth camera over one painted set')
    ap.add_argument('set', nargs='?'); ap.add_argument('out', nargs='?')
    ap.add_argument('--move', default='flythrough', help='name or comma list: ' + ', '.join(MOVES))
    ap.add_argument('--secs', type=float, default=4.0); ap.add_argument('--fps', type=int, default=24)
    ap.add_argument('--size', default='720x1280'); ap.add_argument('--amount', type=float)
    ap.add_argument('--ease', default='smooth', choices=sorted(EASES))
    ap.add_argument('--depth', default='auto'); ap.add_argument('--depth-range', type=float, default=4.0)
    ap.add_argument('--inpaint', default='stretch', choices=['stretch', 'telea'])
    ap.add_argument('--save-depth'); ap.add_argument('--download-model', action='store_true')
    a = ap.parse_args(argv)
    if a.download_model:
        print('model ->', download_model())
        if not a.set: return
    W, H = (int(v) for v in a.size.lower().split('x'))
    cam = DepthCam(a.set, depth=a.depth, size=(W, H), depth_range=a.depth_range, inpaint=a.inpaint)
    print('depth source:', cam.depth_source)
    if a.save_depth:
        Image.fromarray((cam.depth * 255).astype(np.uint8)).save(a.save_depth); print('depth ->', a.save_depth)
    if a.out:
        mv = a.move.split(',') if ',' in a.move else a.move
        kw = {'amount': a.amount} if a.amount else {}
        _write(lambda t: cam.frame(t, mv, dur=a.secs, ease=a.ease, **kw), int(round(a.secs * a.fps)), a.out, W, H, a.fps)
        print('clip ->', a.out)


if __name__ == '__main__':
    main()
