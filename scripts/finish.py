#!/usr/bin/env python3
"""The ONLY way a video is called finished. Runs every gate in order and writes a passport next to the MP4.
Usage: python3 scripts/finish.py <project-dir> <final.mp4> [captions.ass] [--chars] [--allow-camera-only "reason"]

Gates (all must pass, exit 1 otherwise):
  1. scripts/lint.py <project>             look, action per VO line, no SVG, no kit bypass
  2. scripts/anim_plan.py <project>        method per shot, enough drawings, no camera-only shots
  3. scripts/motion_qa.py <mp4> --check    frozen picture, holds, slides, lip-sync, CAMERA-ONLY share
  4. scripts/qa.py <mp4> [ass]             loudness, black/frozen, A/V, captions
Writes <final>.passport.json {sha256, gates, time}. Deliver only a file whose passport matches
(`finish.py --verify final.mp4`). Muxing with plain ffmpeg and delivering without this step is a FAIL of the
skill, whatever the video looks like."""
import hashlib, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def verify(mp4):
    pp = mp4 + '.passport.json'
    if not os.path.exists(pp): print('NOT SHIPPABLE: no passport, run scripts/finish.py'); return 1
    P = json.load(open(pp))
    if P.get('sha256') != sha(mp4): print('NOT SHIPPABLE: file changed after finish.py'); return 1
    print('SHIPPABLE', mp4); return 0


def main(a):
    if a and a[0] == '--verify': return verify(a[1])
    flags = [x for x in a if x.startswith('--')]; pos = [x for x in a if not x.startswith('--')]
    allow = ''
    if '--allow-camera-only' in a: allow = a[a.index('--allow-camera-only') + 1]; pos.remove(allow)
    proj, mp4 = pos[0], pos[1]; ass = pos[2] if len(pos) > 2 else None
    py = sys.executable
    mq = [py, f'{HERE}/motion_qa.py', mp4, '--check'] + (['--chars'] if '--chars' in flags else []) + (['--allow-camera-only', allow] if allow else [])
    mjson = os.path.join(proj, 'motion.json')
    if os.path.exists(mjson): mq += ['--motion', mjson]
    gates = [('lint', [py, f'{HERE}/lint.py', proj]),
             ('anim_plan', [py, f'{HERE}/anim_plan.py', proj]),
             ('motion_qa', mq),
             ('qa', [py, f'{HERE}/qa.py', mp4] + ([ass] if ass else []))]
    res = {}
    for name, cmd in gates:
        r = subprocess.run(cmd, capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip().splitlines()
        res[name] = r.returncode == 0
        print(f'== {name}: {"PASS" if r.returncode == 0 else "FAIL"}')
        for line in out[-25:]: print('  ', line)
        if r.returncode: print(f'\nNOT SHIPPABLE: fix {name} and run finish.py again'); return 1
    json.dump({'sha256': sha(mp4), 'gates': res, 'allow_camera_only': allow, 'time': time.strftime('%Y-%m-%d %H:%M:%S')},
              open(mp4 + '.passport.json', 'w'), indent=1)
    print('\nSHIPPABLE', mp4); return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
