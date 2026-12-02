#!/usr/bin/env python3
"""Animation plan gate (docs/ANIMATION_METHODS.md). Run BEFORE generating the render, and again in finish.py.
Usage: python3 scripts/anim_plan.py <project-dir | animation_plan.json>   exit 1 on FAIL

FAILS when:
  - animation_plan.json is missing (every video plans how each shot moves before any render)
  - a shot has no method, or an unknown one
  - a shot's drawings / rig files do not exist
  - too few drawings for the method (frame_by_frame >= 4, posepack >= 3, state_edits >= 2, object_cutouts >= 1
    cut-out + a path; cutout rig >= 4 parts with pivots and >= 1 pose besides rest, or a mouth swap set)
  - a shot is one picture with only a camera move (method 'still' / 'kenburns', or 1 drawing and no rig/objects)
  - shots leave gaps or overlap on the timeline, or title cards are more than 6 % of the runtime
  - a frame_by_frame shot with "flipbook": <dir> whose flipbook.py check did not PASS
  - character shots ('cutout', 'posepack', 'frame_by_frame') list no acting beats
"""
import json, os, sys

METHODS = {'frame_by_frame': 4, 'posepack': 3, 'cutout': 0, 'state_edits': 2, 'object_cutouts': 1,
           'handdrawn': 1, 'screencast': 0, 'logo': 1, 'title': 0, 'live_action': 0}
CHAR = {'cutout', 'posepack', 'frame_by_frame'}


def check(path):
    p = path if path.endswith('.json') else os.path.join(path, 'animation_plan.json')
    if not os.path.exists(p):
        return [f'{p} missing: write the animation plan (method per shot, drawings, acting) before rendering; docs/ANIMATION_METHODS.md §4']
    base = os.path.dirname(os.path.abspath(p)); P = json.load(open(p)); E = []
    shots = P.get('shots', [])
    if not shots: return ['animation_plan.json has no shots']
    shots = sorted(shots, key=lambda s: s.get('t', [0, 0])[0]); total = shots[-1]['t'][1] - shots[0]['t'][0]
    title_t = 0.0
    for i, s in enumerate(shots):
        sid = s.get('id', f'#{i}'); m = s.get('method'); t0, t1 = s.get('t', [0, 0])
        if i and abs(t0 - shots[i - 1]['t'][1]) > 0.05:
            E.append(f'{sid}: starts at {t0}s but previous shot ends at {shots[i - 1]["t"][1]}s (gap/overlap)')
        if m in ('still', 'kenburns', 'camera'):
            E.append(f'{sid}: method "{m}" is one picture moved by the camera; pick a real method (cutout, posepack, frame_by_frame, state_edits, object_cutouts)'); continue
        if m not in METHODS:
            E.append(f'{sid}: unknown method "{m}" (one of {", ".join(METHODS)})'); continue
        dr = s.get('drawings', [])
        if m == 'frame_by_frame' and s.get('flipbook'):          # motion2d/flipbook.py shot dir
            fd = os.path.join(base, s['flipbook']); fj = os.path.join(fd, 'flipbook.json'); cj = os.path.join(fd, 'check.json')
            if not os.path.exists(fj): E.append(f'{sid}: flipbook {s["flipbook"]} has no flipbook.json (flipbook.py plan)'); continue
            F = json.load(open(fj)); dr = [os.path.join(s['flipbook'], 'clean', os.path.basename(f['file'])) for f in F['frames']]
            if not os.path.exists(cj) or not json.load(open(cj)).get('pass'):
                E.append(f'{sid}: flipbook check not PASS (run flipbook.py check {s["flipbook"]}, regenerate flagged drawings)')
        miss = [d for d in dr if not os.path.exists(os.path.join(base, d))]
        if miss: E.append(f'{sid}: missing drawings {miss[:4]}')
        if len(dr) < METHODS[m]: E.append(f'{sid}: {m} needs >= {METHODS[m]} drawings, has {len(dr)}')
        if m == 'cutout':
            rp = os.path.join(base, s.get('rig', ''))
            if not s.get('rig') or not os.path.exists(rp): E.append(f'{sid}: cutout shot needs "rig": path to rig.json (motion2d/cutout.py)')
            else:
                R = json.load(open(rp)); parts = R.get('parts', {})
                if len(parts) < 4: E.append(f'{sid}: rig has {len(parts)} parts (< 4): split head, jaw/mouth, arms, torso')
                if any('pivot' not in v for v in parts.values()): E.append(f'{sid}: every rig part needs a pivot')
                poses = [k for k in R.get('poses', {}) if k != 'rest']
                if not poses and not any('swap' in v for v in parts.values()): E.append(f'{sid}: rig has no poses and no swap sets: nothing to animate')
        if m == 'object_cutouts' and not s.get('objects'): E.append(f'{sid}: object_cutouts shot lists no objects (what moves, on what path)')
        if m in CHAR and not s.get('acting'): E.append(f'{sid}: character shot lists no acting beats (what the body/face does on which words)')
        if m in ('frame_by_frame', 'posepack', 'state_edits', 'handdrawn') and len(dr) == 1 and not s.get('objects') and not s.get('rig'):
            E.append(f'{sid}: one picture and nothing that acts on it = camera-only slideshow')
        if m == 'title': title_t += t1 - t0
    if total and title_t / total > 0.06: E.append(f'title cards are {title_t / total:.0%} of the runtime (> 6 %)')
    return E


if __name__ == '__main__':
    E = check(sys.argv[1] if len(sys.argv) > 1 else '.')
    for e in E: print('FAIL', e)
    print('ANIM PLAN PASSED' if not E else f'ANIM PLAN FAILED ({len(E)})'); sys.exit(1 if E else 0)
