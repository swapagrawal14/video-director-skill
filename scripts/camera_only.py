#!/usr/bin/env python3
"""Camera-only detector: finds shots that are ONE still picture moved by the camera (push, pan, zoom, shake)
with glows/labels on top. That is a slideshow, not animation, even though freezedetect sees motion.

How: frames sampled at --fps, captions band masked; each frame pair is aligned with a global similarity
transform (ORB features + RANSAC, i.e. the camera move is removed); what still differs after alignment is
real animation (a limb moved, a mouth changed, an object travelled). A window of --win seconds where fewer
than --min-live of the aligned pairs change more than --area of the picture by more than --level grey levels
is reported as camera-only.

Usage: python3 scripts/camera_only.py out.mp4 [--win 2.0] [--fps 6] [--json report.json]
Exit 1 when camera-only spans exist (used by motion_qa.py --check)."""
import argparse, json, subprocess, sys
import numpy as np, cv2

def probe(v):
    o = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                        '-of', 'csv=p=0', v], capture_output=True, text=True).stdout.strip().split(',')
    return int(o[0]), int(o[1])

def frames(v, fps, w):
    W, H = probe(v); h = int(round(H * w / W / 2) * 2)
    p = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-i', v, '-vf', f'fps={fps},scale={w}:{h},format=gray',
                          '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
    n = w * h
    while True:
        b = p.stdout.read(n)
        if len(b) < n: break
        yield np.frombuffer(b, np.uint8).reshape(h, w)

ORB = cv2.ORB_create(600)

def residual(a, b, mask, level):
    """fraction of masked pixels that still differ after removing the camera move a->b"""
    ka, da = ORB.detectAndCompute(a, mask); kb, db = ORB.detectAndCompute(b, mask)
    M = None
    if da is not None and db is not None and len(ka) > 12 and len(kb) > 12:
        m = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
        if len(m) > 12:
            pa = np.float32([ka[x.queryIdx].pt for x in m]); pb = np.float32([kb[x.trainIdx].pt for x in m])
            M, _ = cv2.estimateAffinePartial2D(pa, pb, method=cv2.RANSAC, ransacReprojThreshold=2.0)
    h, w = a.shape
    aw = cv2.warpAffine(a, M, (w, h), borderMode=cv2.BORDER_REPLICATE) if M is not None else a
    # small blur so resampling noise, grain and jitter don't count as animation
    d = cv2.absdiff(cv2.GaussianBlur(aw, (5, 5), 0), cv2.GaussianBlur(b, (5, 5), 0))
    valid = mask > 0
    if M is not None:   # ignore the border the warp had to invent
        valid &= cv2.warpAffine(np.full_like(a, 255), M, (w, h)) > 0
    return float((d[valid] > level).mean()) if valid.any() else 0.0

def spans(video, fps=6, win=2.5, area=0.003, level=28, min_live=0.2, width=320, cap_band=0.22):
    R = []; prev = None; mask = None
    for f in frames(video, fps, width):
        if mask is None:
            mask = np.full_like(f, 255); mask[int(f.shape[0] * (1 - cap_band)):] = 0
        if prev is not None: R.append(residual(prev, f, mask, level))
        prev = f
    live = np.array([r > area for r in R], float); n = max(2, int(round(win * fps)))
    bad = np.zeros(len(live), bool)
    for i in range(0, max(0, len(live) - n + 1)):
        if live[i:i + n].mean() < min_live: bad[i:i + n] = True
    out, s = [], None
    for i, b in enumerate(list(bad) + [False]):
        if b and s is None: s = i
        if not b and s is not None: out.append((round(s / fps, 1), round((i + 1) / fps, 1))); s = None
    total = len(R) / fps
    return out, total, R

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('--fps', type=float, default=6)
    ap.add_argument('--win', type=float, default=2.5); ap.add_argument('--area', type=float, default=0.003)
    ap.add_argument('--level', type=int, default=28); ap.add_argument('--min-live', type=float, default=0.2)
    ap.add_argument('--max-share', type=float, default=0.10, help='max share of the runtime allowed camera-only')
    ap.add_argument('--json', default='')
    a = ap.parse_args()
    S, total, R = spans(a.video, a.fps, a.win, a.area, a.level, a.min_live)
    cam = sum(e - s for s, e in S); share = cam / total if total else 0
    for s, e in S: print(f'camera-only {s:.1f}-{e:.1f}s: one still moved by the camera; animate it (pose keys, cut-out rig, object action)')
    print(f'camera-only share {share:.0%} of {total:.0f}s (limit {a.max_share:.0%})')
    if a.json: json.dump({'spans': S, 'share': share, 'residuals': R}, open(a.json, 'w'))
    sys.exit(1 if share > a.max_share else 0)
