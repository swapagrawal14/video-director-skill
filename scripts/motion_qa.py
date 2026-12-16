#!/usr/bin/env python3
"""Character motion QA. Two jobs:

1) STRIPS you MUST look at before delivering any character video:
   python3 scripts/motion_qa.py out.mp4 --at 0.6,4.6,11 --len 2.4 --fps 10 --crop W:H:X:Y -o qa/
   Look for, and fix before shipping:
  - expression changing on its own between frames (a new drawing with a different face)  -> use one shared head (headrig3d.js)
  - a key that shows for under 2 frames, or a gesture that is ONE drawing                -> 3-5 keys per gesture (acting.Gesture)
  - lips that flicker, or a mouth that does not match the art                              -> painted mouth sprites of THAT head, visemes held >= 3 frames
  - head jumping position/scale on a body cut, gaps or double necks                        -> fix neck anchors in rig.json
  - sliding feet                                                                           -> acting.StepCycle, never a still moving on x

2) HARD GATE (docs/ANIMATION_BAR.md), machine-checked, exit 1 on FAIL:
   python3 scripts/motion_qa.py out.mp4 --check [--motion motion.json] [--max-still 1.5] [--max-hold 1.5] [--max-talk-hold 5]
   FAIL when:
  - frozen picture: the frame barely changes for longer than --max-still seconds (slideshow)
  - motion.json: a character shows the same drawing for longer than --max-hold seconds (a talking rest with
    >= 3 changing mouth shapes may hold up to --max-talk-hold, Rigpop Talk style)
  - motion.json: a character travels while showing a non-cycle drawing (slide)
  - motion.json: a character marked talk=True never changes viseme (no lip-sync)
  - motion.json POP gates (talking hosts, docs/CHARACTERS.md "Talking characters"):
      * the character's bbox jumps hugely between consecutive frames with no logged pose swap (pop / shake)
      * a host swaps poses more often than every --min-swap s (1.0): mid keys, forced weight-shift swaps, flipping arms
      * the mouth patch offset against the body changes frame to frame (face patch pasted separately, slides)
    A host logged with life=True (hosts/talker.py: breathe, sway, loudness lift on the whole unit) is alive while it
    rests, so the drawing-hold limit does not apply to it. Never add mid keys or forced swaps to pass a hold gate.
  - motion.json missing while the video has characters (--chars): the render bypassed the acting kit
  - camera-only (scripts/camera_only.py): more than --max-camera-only of the runtime is ONE still moved by the
    camera (push/pan/zoom/shake) with glows and labels on top. freezedetect cannot see this; it is still a
    slideshow. Pass --allow-camera-only "<reason>" only for a screencast/UI scroll or a real live-action plate.
"""
import argparse, subprocess, os, sys, json
import numpy as np

ap = argparse.ArgumentParser(); ap.add_argument('video'); ap.add_argument('--at', default='0'); ap.add_argument('--len', type=float, default=2.4)
ap.add_argument('--fps', type=float, default=10); ap.add_argument('--crop', default=''); ap.add_argument('-o', default='qa')
ap.add_argument('--check', action='store_true'); ap.add_argument('--motion', default='')
ap.add_argument('--chars', action='store_true', help='video has on-screen characters: motion.json is required')
ap.add_argument('--max-camera-only', type=float, default=0.10)
ap.add_argument('--allow-camera-only', default='', help='reason (screencast scroll, live-action plate); skips the camera-only gate')
ap.add_argument('--max-still', type=float, default=1.5); ap.add_argument('--max-hold', type=float, default=1.5); ap.add_argument('--max-talk-hold', type=float, default=5.0)
ap.add_argument('--max-life-hold', type=float, default=0, help='hold limit for life=True hosts (0 = none: procedural life keeps them alive)')
ap.add_argument('--min-swap', type=float, default=1.0, help='talking hosts: minimum seconds between pose swaps')
ap.add_argument('--hosts', default='host', help='comma list of character names treated as talking hosts (rows logged host=True always are)')
ap.add_argument('--pop-px', type=float, default=10.0); ap.add_argument('--pop-frac', type=float, default=0.06)
ap.add_argument('--face-tol', type=float, default=0.5, help='px the mouth patch may move against the body between frames')
ap.add_argument('--no-pop', action='store_true', help='skip the pop / swap-rate / face-registration gates')
a = ap.parse_args() if __name__ == '__main__' else ap.parse_args(['-'])


def strips():
    os.makedirs(a.o, exist_ok=True)
    n = int(a.len * a.fps); cols = min(12, n); rows = (n + cols - 1) // cols
    for s in a.at.split(','):
        vf = f"fps={a.fps}," + (f"crop={a.crop}," if a.crop else '') + f"scale=120:-1,tile={cols}x{rows}"
        out = f"{a.o}/strip_{float(s):06.2f}.jpg"
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', s, '-t', str(a.len), '-i', a.video, '-vf', vf, '-frames:v', '1', out], check=True)
        print(out)


def _probe_wh():
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', a.video], capture_output=True, text=True).stdout.strip().split(',')
    return int(r[0]), int(r[1])


def frozen_spans(fps=12, w=None, h=None, thr=0.6):
    """mean abs pixel diff between consecutive low-res frames; spans under thr longer than max-still"""
    if w is None:   # keep the video's own aspect (a 16:9 video squashed into a 9:16 thumbnail hides lip-sync and small acting)
        vw, vh = _probe_wh(); w, h = (96, 170) if vh >= vw else (170, 96)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', a.video, '-vf', f'fps={fps},scale={w}:{h},format=gray',
                          '-f', 'rawvideo', '-'], capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    # ignore the bottom 6 % (progress bar) and captions band, which move even on a frozen slide
    body = f[:, : int(h * 0.80)]
    d = np.abs(np.diff(body, axis=0)).mean((1, 2))
    out, s = [], None
    for i, v in enumerate(d):
        if v < thr and s is None: s = i
        if (v >= thr or i == len(d) - 1) and s is not None:
            if (i - s) / fps > a.max_still: out.append((s / fps, i / fps))
            s = None
    return out


def _ex(r):
    return r[7] if len(r) > 7 and isinstance(r[7], dict) else {}


def _base(dr):
    """drawing name without per-frame decorations ('talk~blink' -> 'talk')"""
    return str(dr).split('~')[0]


def check_pop(M, args=None):
    """POP gates. M: parsed motion.json. Returns a list of error strings."""
    A = args or a; E = []; fps = M['fps']; hosts = {h.strip() for h in (A.hosts or '').split(',') if h.strip()}
    for who, rows in M['chars'].items():
        rows = sorted(rows, key=lambda r: r[0])
        host = who in hosts or any(_ex(r).get('host') for r in rows)
        pops, slides, swaps = [], [], []
        for prev, r in zip(rows, rows[1:]):
            if r[0] - prev[0] != 1: continue
            if max(abs(r[2] - prev[2]), abs(r[3] - prev[3])) > 40: continue          # scene cut / re-placement
            pe, re_ = _ex(prev), _ex(r)
            same = _base(r[1]) == _base(prev[1])
            cut = str(r[1]).split(':')[0] != str(prev[1]).split(':')[0] if ':' in str(r[1]) else False
            if cut: continue
            if not same and not cyc_row(r): swaps.append(r[0])
            if same and not re_.get('swap') and 'bbox' in pe and 'bbox' in re_:
                b0, b1 = pe['bbox'], re_['bbox']; d = max(abs(u - v) for u, v in zip(b0, b1))
                if d > max(A.pop_px, A.pop_frac * max(1.0, b1[3] - b1[1])): pops.append((r[0], d))
            if same and 'face' in pe and 'face' in re_:
                d = max(abs(pe['face'][0] - re_['face'][0]), abs(pe['face'][1] - re_['face'][1]))
                if d > A.face_tol: slides.append((r[0], d))
        if pops:
            E.append(f'{who}: pops {len(pops)}x (bbox jumps up to {max(d for _, d in pops):.0f}px between frames with no pose swap, '
                     f'first at {pops[0][0]/fps:.2f}s): whole-unit transform only, no per-frame jitter (hosts/talker.py)')
        if slides:
            E.append(f'{who}: mouth/face patch slides against the body {len(slides)}x (up to {max(d for _, d in slides):.1f}px, first at '
                     f'{slides[0][0]/fps:.2f}s): composite face patches in the character canvas, one transform (hosts/talker.py)')
        if host and len(swaps) > 1:
            fast = [(s0, s1) for s0, s1 in zip(swaps, swaps[1:]) if (s1 - s0) / fps < A.min_swap]
            if fast:
                E.append(f'{who}: pose swaps {len(fast)}x closer than {A.min_swap}s (first at {fast[0][0]/fps:.2f}s, '
                         f'{(fast[0][1]-fast[0][0])/fps:.2f}s apart): no mid keys / forced swaps; hold each pose 1.1-2.2 s (hosts/talker.py)')
    return E


def cyc_row(r):
    return bool(r[5])


def check_motion(path):
    E = []
    M = json.load(open(path)); fps = M['fps']
    for who, rows in M['chars'].items():
        rows.sort(key=lambda r: r[0]); run0 = rows[0]; talk_vis, talking, slid = set(), False, False
        run_vis, run_chg = set(), 0          # a talking hold: body rests, face lip-syncs (Rigpop Talk) -> allowed longer
        life = any(_ex(r).get('life') for r in rows)
        def lim():
            if life: return a.max_life_hold or float('inf')
            return a.max_talk_hold if len(run_vis - {None}) >= 3 and run_chg >= 4 else a.max_hold
        for prev, r in zip(rows, rows[1:]):
            fr, dr, x, y, vis, cyc, talk = r[:7]
            if talk: talking = True; talk_vis.add(vis)
            if talk: run_vis.add(vis); run_chg += vis != prev[4]
            cut = fr - prev[0] == 1 and max(abs(x - prev[2]), abs(y - prev[3])) > 40   # one-frame jump = scene cut, not a slide
            if dr != run0[1] or fr - prev[0] > 1 or cut:
                if (prev[0] - run0[0]) / fps > lim():
                    E.append(f'{who}: drawing "{run0[1]}" held {(prev[0]-run0[0])/fps:.1f}s at {run0[0]/fps:.1f}s (> {lim()}s); add a gesture or acting beat')
                run0 = r; run_vis, run_chg = set(), 0
            if not cyc and dr == run0[1] and max(abs(x - run0[2]), abs(y - run0[3])) > 12 and not slid:
                E.append(f'{who}: slides {max(abs(x-run0[2]),abs(y-run0[3])):.0f}px by {fr/fps:.2f}s on still drawing "{dr}"; use acting.StepCycle'); slid = True
        if (rows[-1][0] - run0[0]) / fps > lim():
            E.append(f'{who}: drawing "{run0[1]}" held {(rows[-1][0]-run0[0])/fps:.1f}s at the end')
        if talking and len(talk_vis - {None}) < 3:
            E.append(f'{who}: talks but shows {len(talk_vis - {None})} mouth shapes; add lip-sync (acting.Face / scripts/align.py)')
    if not a.no_pop: E += check_pop(M)
    return E


def main():
    if not a.check:
        strips(); sys.exit(0)
    E = [f'frozen picture {s:.1f}-{e:.1f}s ({e-s:.1f}s, > {a.max_still}s): something must move (object acts, character gestures)' for s, e in frozen_spans()]
    mp = a.motion or os.path.join(os.path.dirname(os.path.abspath(a.video)), 'motion.json')
    if os.path.exists(mp): E += check_motion(mp)
    elif a.chars: E.append('motion.json missing: character renders must log through motion2d/acting.MotionLog (kit bypass)')
    if not a.allow_camera_only:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from camera_only import spans as _cam_spans
        _S, _tot, _ = _cam_spans(a.video)
        _share = sum(e - s for s, e in _S) / _tot if _tot else 0
        if _share > a.max_camera_only:
            E += [f'camera-only {s:.1f}-{e:.1f}s: one still moved by the camera; animate it (pose keys, cut-out rig, object action; docs/ANIMATION_METHODS.md)' for s, e in _S[:12]]
            E.append(f'camera-only share {_share:.0%} of the runtime (> {a.max_camera_only:.0%}): this is a slideshow with camera moves, not animation')
    else:
        print('camera-only gate skipped:', a.allow_camera_only)
    for e in E: print('FAIL', e)
    print('MOTION QA PASSED' if not E else f'MOTION QA FAILED ({len(E)})')
    sys.exit(1 if E else 0)


if __name__ == '__main__':
    main()
