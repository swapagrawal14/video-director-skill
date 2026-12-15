#!/usr/bin/env python3
"""PS2 skit pack: 60-second comedy skits that look like a 2003 PlayStation 2 cutscene (docs/PS2_SKIT.md).

A recurring ORIGINAL 4-person cast (cast.json: one deadpan straight man, two loud panicking friends, one unbothered
wildcard), one setting per skit, 14-18 shots, one 3-12 word line per shot, hard cut on every line, yellow ps2
subtitles, a slowed + reverbed music bed very low, 1080x1920. Raster only: each shot is three image-model stills of
one framing (a = talking, b/c = the one small action), animated by motion2d/ps2.py (jaw flap, blinks, stiff head).

Subcommands (DIR = the project dir; SKIT = a skit.md or a dir holding skit.md + cast.json):
  check SKIT|DIR                       skit rules (shot count, words per line, "Mm.", cold last line, title, callback,
                                       ~60 s). Exit 1 on any ERROR. Run it on every draft before anything else.
  plan SKIT -o DIR [--cast cast.json]  project.json (scenes, cast voices, look, ps2 timing) + prompts/ for every still
  prompts DIR                          (re)write prompts/: cast sheets + shotNN_{a,b,c}.txt + prompts/ALL.md
  voices DIR [--engine cartesia|edge]  Cartesia (per-character voice ids from env) else free Edge voices; hardlinks
                                       vo/shotNN.wav -> vo/sNN.wav; then timing.json (scripts/build_timing.py)
  anchors DIR [--set "03:mouth=0.5,0.41;mouth_w=0.08"] [--sheet] [--yunet model.onnx]
                                       face anchors (fractions) per shot from stills/shotNN_a.png -> anchors.json;
                                       --sheet draws them on each still (shots/anchors_NN.png) to check by eye
  sync DIR                             animation_plan.json (posepack per shot, acting beats) + ps2_words.json
  music DIR [--src track.wav]          slowed + reverbed bed (your licensed track, or the procedural lofi bed) -> music.wav
  captions DIR                         ps2_words.json -> captions.ass (preset ps2, whole line per shot, CAPS on *shouts*)
  render DIR [--placeholder] [--stills-at 1,8.5] [--video-only] [--name Skit.mp4]
                                       motion2d/ps2.render_skit -> video_only.mp4 (+ mix.py + mux.py). Then
                                       scripts/finish.py DIR DIR/<name> DIR/captions.ass --chars must print SHIPPABLE.

skit.md format (see examples/ps2-skit-dentist/skit.md):
  # The dentist has rules...
  setting: one place, described once, reused in every still
  callback: 3 -> 15            (optional: the late shot that calls back an early line; auto-detected otherwise)
  | # | who | line | camera | expression | detail | action | on | with | vo |   (on/with/vo optional)
  Mark a shouted word with *WORD* or [WORD]: it is shown in CAPS in the subtitle (the voice reads it plainly).

Credit: Dr. Swapnil Agrawal."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ROLES = ('straight', 'loud', 'wildcard')
LEAD, HOLD, MM_LEAD, OUTRO_TAIL = 0.05, 0.10, 0.45, 0.8
WPS = {'straight': 2.0, 'loud': 3.0, 'wildcard': 2.6}          # words/second estimate per role (before real VO)
SHOUT = re.compile(r'\*([^*]+)\*|\[([^\]]+)\]')
STOP = set('''the a an and or but is are was were be been to of in on at for with it its this that these those you your
he she they we i me my our his her them him not no yes do does did so too very just what why how who where when there
here then than have has had will would can could should mm okay ok oh hey sir bhai yaar hai hain tha thi the nahi nahin
kya kyun kyon kaise kaun kab kahan yeh ye woh wo aur mein main mai hum tum aap toh to bhi ka ki ke ko se par pe ek do
kar karo karna raha rahi rahe ho hoga hogi sab abhi bas haan accha acha arre are ji na'''.split())

PS2_STYLE = ('PlayStation 2 era video game cutscene, 2003 pre-rendered FMV look, low-poly 3D characters with smooth '
             'shading, slightly glossy skin, soft bloom, muted colors, slight aliasing on edges.')
SHEET_STYLE = ('PlayStation 2 era video game character, 2003 cutscene render, low-poly 3D model with smooth shading, '
               'slightly glossy skin, pre-rendered FMV look, soft bloom, muted colors.')
CAMERAS = {'close-up': 'Close-up', 'closeup': 'Close-up', 'cu': 'Close-up', 'medium': 'Medium shot', 'ms': 'Medium shot',
           'two-shot': 'Two-shot', 'twoshot': 'Two-shot', 'wide': 'Wide shot', 'ws': 'Wide shot',
           'over-the-shoulder': 'Over-the-shoulder shot', 'ots': 'Over-the-shoulder shot'}


# ---------------------------------------------------------------- parsing
def strip_marks(line):
    return SHOUT.sub(lambda m: m.group(1) or m.group(2), line)


def words(line):
    return [w for w in re.split(r'\s+', strip_marks(line).strip()) if re.search(r'\w', w)]


def _row(line):
    cells = [c.strip() for c in line.strip().strip('|').split('|')]
    return cells


def parse_skit_md(text):
    """skit.md -> {title, setting, callback, shots: [{n, who, line, camera, expression, detail, action, on, with, vo}]}"""
    S = {'title': '', 'setting': '', 'callback': None, 'shots': [], 'meta': {}}
    head = None
    for raw in text.splitlines():
        l = raw.strip()
        if not l: continue
        if l.startswith('#') and not S['title'] and not l.startswith('|'):
            S['title'] = l.lstrip('#').strip(); continue
        if l.startswith('|'):
            cells = _row(l)
            if head is None:
                head = [re.sub(r'[^a-z#]', '', c.lower()) for c in cells]; continue
            if all(re.fullmatch(r':?-{2,}:?', c) for c in cells if c): continue
            r = dict(zip(head, cells + [''] * (len(head) - len(cells))))
            n = r.get('#') or r.get('shot') or r.get('n') or str(len(S['shots']) + 1)
            S['shots'].append({'n': int(re.sub(r'\D', '', n) or len(S['shots']) + 1), 'who': (r.get('who') or r.get('speaker') or '').strip().upper(),
                               'line': r.get('line', '').strip(), 'camera': r.get('camera', ''), 'expression': r.get('expression', ''),
                               'detail': r.get('detail') or r.get('setting', ''), 'action': r.get('action', ''), 'on': r.get('on', ''),
                               'with': [x.strip().upper() for x in re.split(r'[,+&]', r.get('with', '')) if x.strip()], 'vo': r.get('vo', '')})
            continue
        m = re.match(r'([A-Za-z_ ]+):\s*(.+)$', l)
        if m and not S['shots']:
            k, v = m.group(1).strip().lower(), m.group(2).strip()
            if k == 'title': S['title'] = v
            elif k == 'setting': S['setting'] = v
            elif k == 'callback':
                nums = [int(x) for x in re.findall(r'\d+', v)]
                S['callback'] = nums[:2] if len(nums) >= 2 else None
            else: S['meta'][k] = v
    return S


def load_cast(path):
    C = json.load(open(path, encoding='utf-8'))
    cast = C.get('cast', C if isinstance(C, list) else [])
    return C if isinstance(C, dict) else {'cast': cast}, {c['id'].upper(): c for c in cast}


def find_skit(path):
    """-> (skit dict, cast dict-by-id or {}, base dir, project.json dict or None)"""
    if os.path.isdir(path):
        pj = os.path.join(path, 'project.json'); sk = os.path.join(path, 'skit.md'); cj = os.path.join(path, 'cast.json')
        cast = load_cast(cj)[1] if os.path.exists(cj) else {}
        if os.path.exists(sk): return parse_skit_md(open(sk, encoding='utf-8').read()), cast, path, \
            (json.load(open(pj, encoding='utf-8')) if os.path.exists(pj) else None)
        if os.path.exists(pj):
            P = json.load(open(pj, encoding='utf-8'))
            S = {'title': P.get('title', ''), 'setting': P.get('setting', ''), 'callback': P.get('callback'), 'meta': {},
                 'shots': [{'n': s.get('shot', i + 1), 'who': s.get('speaker', '').upper(), 'line': s.get('cap', ''),
                            'role': s.get('role'), 'action': s.get('action', ''), 'camera': s.get('camera', '')}
                           for i, s in enumerate(P.get('scenes', []))]}
            if not cast and P.get('cast'): cast = {c['id'].upper(): c for c in P['cast']}
            return S, cast, path, P
        raise SystemExit(f'{path}: no skit.md or project.json')
    base = os.path.dirname(os.path.abspath(path)); cj = os.path.join(base, 'cast.json')
    return parse_skit_md(open(path, encoding='utf-8').read()), (load_cast(cj)[1] if os.path.exists(cj) else {}), base, None


# ---------------------------------------------------------------- check
def _content(line):
    return {re.sub(r'\W', '', w.lower()) for w in words(line)} - STOP - {''}


def _role(shot, cast):
    return shot.get('role') or (cast.get(shot['who']) or {}).get('role')


def find_callback(shots):
    """(early_n, late_n, shared words) or None: a content word (>= 4 letters) of an early line (first 40 %) that comes
    back in a late line (last 40 %)."""
    n = len(shots)
    early = shots[:max(1, int(n * 0.4))]; late = shots[int(n * 0.6):]
    for b in reversed(late):
        cb = {w for w in _content(b['line']) if len(w) >= 4}
        for a in early:
            sh = cb & _content(a['line'])
            if sh: return a['n'], b['n'], sorted(sh)
    return None


def estimate_seconds(shots, cast):
    t = OUTRO_TAIL
    for s in shots:
        r = _role(s, cast) or 'loud'; sp = float((cast.get(s['who']) or {}).get('speed', 1.0) or 1.0)
        lead = MM_LEAD if r == 'straight' and strip_marks(s['line']).strip().lower().startswith('mm') else LEAD
        t += lead + len(words(s['line'])) / (WPS.get(r, 2.6) * sp) + HOLD
    return t


def check(S, cast, timing=None):
    """-> (errors, warnings, info). The skit rules from the prompt pack, machine-checked."""
    E, W = [], []
    shots = S['shots']; n = len(shots)
    if not 14 <= n <= 18: E.append(f'{n} shots; a skit has 14 to 18 (one line each)')
    tw = words(S.get('title', ''))
    if not (3 <= len(tw) <= 6 and S.get('title', '').rstrip().endswith('...')):
        E.append(f'title "{S.get("title", "")}" must be 3 to 6 words ending in "..." (like "The autobahn has rules...")')
    if not S.get('setting'): W.append('no "setting:" line; one setting per skit, described once and reused in every still')
    if cast:
        roles = sorted((c.get('role') or '?') for c in cast.values())
        if roles != ['loud', 'loud', 'straight', 'wildcard']:
            E.append(f'cast roles {roles}: the format is 4 people = 1 straight, 2 loud, 1 wildcard (cast.json "role")')
    straight = [s for s in shots if _role(s, cast) == 'straight']
    for s in shots:
        k = len(words(s['line']))
        if not 3 <= k <= 12: E.append(f'shot {s["n"]}: {k} words ("{s["line"]}"); every line is 3 to 12 words')
        if not s.get('who'): E.append(f'shot {s["n"]}: no speaker')
        elif cast and s['who'] not in cast: E.append(f'shot {s["n"]}: speaker {s["who"]} is not in cast.json')
        if not (s.get('action') or '').strip(): W.append(f'shot {s["n"]}: no "action" (the one small thing the body does on this line)')
    if not straight: E.append('the straight man never speaks')
    else:
        if not any(strip_marks(s['line']).strip().lower().startswith('mm') for s in straight):
            E.append('the straight man never says "Mm." (he answers with "Mm." plus a dry rule or fact)')
        for s in straight:
            if SHOUT.search(s['line']): E.append(f'shot {s["n"]}: the straight man shouts (*WORD*); he never raises his voice')
            elif '!' in s['line']: W.append(f'shot {s["n"]}: "!" in a straight-man line; he never raises his voice')
    if shots:
        last = shots[-1]
        if _role(last, cast) != 'straight': E.append(f'last line is {last["who"]}\'s; the straight man ends the scene cold')
        elif re.search(r'[!?]', last['line']) or SHOUT.search(last['line']): E.append('last line must end cold: no "!", "?" or shouted word')
    wide = [s['n'] for s in shots if 'wide' in (s.get('camera') or '').lower()]
    if len(wide) > 2:
        W.append(f'{len(wide)} wide shots ({wide}): faces are small there, the jaw flap barely moves the picture and '
                 'motion_qa (camera-only) can fail; keep most shots close-up / two-shot / medium')
    loud = sum(1 for s in shots if _role(s, cast) == 'loud')
    if shots and loud / n < 0.4: W.append(f'only {loud}/{n} lines are the loud friends; most lines are them reacting')
    cb = None
    if S.get('callback'):
        a, b = S['callback']; A = next((s for s in shots if s['n'] == a), None); B = next((s for s in shots if s['n'] == b), None)
        if not A or not B: E.append(f'callback {a} -> {b}: no such shot')
        elif not b > a: E.append(f'callback {a} -> {b}: the callback comes after the line it calls back')
        elif not (_content(A['line']) & _content(B['line'])):
            E.append(f'callback {a} -> {b}: the two lines share no word; repeat the early line\'s key word')
        else: cb = (a, b, sorted(_content(A['line']) & _content(B['line'])))
        if B and n and shots.index(B) < n * 0.6: W.append(f'callback lands at shot {b}; put it near the end')
    else:
        cb = find_callback(shots)
        if not cb: E.append('no callback: a late line (last 40 %) must repeat a key word of an early line (first 40 %); or declare "callback: a -> b"')
    if timing:
        secs, how = float(timing.get('duration', 0)), 'timing.json'
    else:
        secs, how = estimate_seconds(shots, cast), 'estimated'
    if not 40 <= secs <= 80: E.append(f'{secs:.0f} s ({how}); the format is about 60 s')
    elif not 50 <= secs <= 70: W.append(f'{secs:.0f} s ({how}); aim for about 60 s')
    return E, W, {'shots': n, 'seconds': round(secs, 1), 'seconds_from': how, 'callback': cb}


def cmd_check(a):
    S, cast, base, P = find_skit(a.skit)
    tj = os.path.join(base, 'timing.json')
    T = json.load(open(tj)) if os.path.exists(tj) else None
    E, W, info = check(S, cast, T)
    for x in E: print('ERROR', x)
    for x in W: print('WARN ', x)
    cb = info['callback']
    print(f"{info['shots']} shots, ~{info['seconds']} s ({info['seconds_from']})" + (f", callback {cb[0]} -> {cb[1]} ({', '.join(cb[2])})" if cb else ''))
    print('SKIT CHECK', 'FAILED' if E else 'PASSED', f'({len(E)} errors, {len(W)} warnings)')
    return 1 if E else 0


# ---------------------------------------------------------------- plan + prompts
def _cam(c):
    return CAMERAS.get(re.sub(r'\s+', '-', (c or '').strip().lower()), (c or 'Medium shot').strip().capitalize())


def shot_prompts(sc, setting, cast, frame='9:16'):
    """-> {'a': text, 'b': text, 'c': text} for one shot (3-drawing pose pack, same framing)."""
    who = cast.get(sc['speaker'], {})
    others = [cast[w] for w in sc.get('with', []) if w in cast and w != sc['speaker']]
    char = f"{who.get('name', sc['speaker'])} ({who.get('look', 'see the cast sheet')})"
    if others: char += ' with ' + ' and '.join(f"{o.get('name', o['id'])} ({o.get('look', '')}) in view" for o in others)
    where = setting + (f", {sc['detail']}" if sc.get('detail') else '')
    fr = ("Horizontal 4:3 PS2 frame, the speaking character's face in the upper middle, " if frame == '4:3' else
          "Vertical 9:16, the speaking character's face in the upper middle third, ")
    base = (f"{PS2_STYLE}\n{_cam(sc.get('camera'))} of {char}, {sc.get('expression') or 'neutral'}, {where}.\n"
            + fr + "centred, facing the camera three-quarter. "
            "Mouth closed, lips together (the mouth is animated later). No text, no subtitles, no logos.")
    same = (f"\nSame framing, camera, lighting, background and head position as stills/shot{sc['shot']:02d}_a.png; "
            "only the arms and body change. Mouth closed.")
    act = sc.get('action') or 'a small stiff shift of the shoulders'
    return {'a': base + ' Resting pose before the action.',
            'b': base + same + f' Starting to {act} (anticipation, halfway).',
            'c': base + same + f' {act[0].upper() + act[1:]}, the action fully landed and held.'}


def sheet_prompt(c):
    return (f"{SHEET_STYLE} {c.get('name', c['id'])}, {c.get('age', '')} {c.get('look', '')}. Full body, front view, "
            f"neutral pose, plain grey background. No text.").replace('  ', ' ')


def write_prompts(d, P):
    cast = {c['id'].upper(): c for c in P.get('cast', [])}
    pd = os.path.join(d, 'prompts'); os.makedirs(pd, exist_ok=True)
    md = [f"# Stills for \"{P.get('title', '')}\"", '',
          'Generate with an image model that keeps characters consistent (attach the cast sheets as references in every '
          'image). One setting for the whole skit. Save each image at the path shown. Keys b and c keep the exact framing '
          'of key a; only the body does the one small action. Mouths stay closed: motion2d/ps2.py flaps the jaw.', '',
          '## Cast sheets (once per series; reuse them in every skit)', '']
    for c in cast.values():
        p = sheet_prompt(c); open(os.path.join(pd, f"cast_{c['id'].lower()}.txt"), 'w', encoding='utf-8').write(p + '\n')
        md += [f"### cast/{c['id'].lower()}.png ({c.get('role')})", '', p, '']
    md += ['## Shots (attach the sheet of everyone in frame)', '']
    for sc in P['scenes']:
        pr = shot_prompts(sc, P.get('setting', ''), cast, (P.get('ps2') or {}).get('frame', '9:16'))
        for k in 'abc':
            open(os.path.join(pd, f"shot{sc['shot']:02d}_{k}.txt"), 'w', encoding='utf-8').write(pr[k] + '\n')
        md += [f"### shot {sc['shot']:02d} {sc['speaker']}: \"{sc['cap']}\"", '',
               f"refs: {', '.join('cast/' + w.lower() + '.png' for w in [sc['speaker']] + sc.get('with', []))}", '']
        for k in 'abc': md += [f"**stills/shot{sc['shot']:02d}_{k}.png**", '', pr[k], '']
    open(os.path.join(pd, 'ALL.md'), 'w', encoding='utf-8').write('\n'.join(md))
    return pd


DEFAULT_PALETTE = ['#23262b', '#6f7468', '#b9ab86', '#e9e2cf', '#FFD400']


def make_project(S, CJ, cast):
    E, _, _ = check(S, cast)
    title = S['title']
    roles = {}
    for c in cast.values(): roles.setdefault(c.get('role'), []).append(c.get('name', c['id']))
    scenes = []
    for s in S['shots']:
        c = cast.get(s['who'], {}); r = c.get('role', 'loud')
        line = s['line'].strip(); vo = (s.get('vo') or strip_marks(line)).strip()
        mm = r == 'straight' and strip_marks(line).strip().lower().startswith('mm')
        sc = {'shot': s['n'], 'speaker': s['who'], 'role': r, 'cap': line, 'vo': vo,
              'action': s.get('action') or (s.get('expression') or 'small stiff shift of the shoulders'),
              'on': s.get('on', ''), 'camera': s.get('camera', ''), 'expression': s.get('expression', ''),
              'detail': s.get('detail', ''), 'with': s.get('with', []),
              'stills': [f"stills/shot{s['n']:02d}_{k}.png" for k in 'abc'],
              'lead': MM_LEAD if mm else LEAD, 'hold': HOLD}
        for k in ('voice_env', 'speed', 'edge_voice', 'edge_rate', 'edge_pitch'):
            if c.get(k) not in (None, ''): sc[k] = c[k]
        scenes.append(sc)
    if scenes: scenes[-1]['ending'] = 'cold: the straight man\'s line, hard cut, no CTA on screen (credit + title go in the post caption)'
    emoji = CJ.get('emoji', '🎮')
    P = {'title': title, 'format': 'ps2-skit', 'recipe': 'ps2-skit', 'engine': 'motion2d/ps2.py',
         'series': CJ.get('series', ''), 'language': CJ.get('language', 'en'),
         'width': 1080, 'height': 1920, 'fps': 24, 'intro_lead': LEAD, 'outro_tail': OUTRO_TAIL,
         'setting': S.get('setting', ''), 'callback': S.get('callback'),
         'burn_captions': 'captions.ass', 'music_gain': 0.16, 'lufs': -14,
         'post_caption': f'{title} {emoji}', 'credit': CJ.get('credit', ''),
         'ps2': {'frame': CJ.get('frame', '9:16'), 'internal_scale': 0.5},
         'look': {'set': S.get('setting', ''), 'palette': CJ.get('palette', DEFAULT_PALETTE),
                  'character': '; '.join(f"{c.get('name', c['id'])} ({c.get('role')}): {c.get('look', '')}" for c in cast.values()),
                  'type': 'Baloo 2 bold, PS2 yellow #FFD400 with a thick black outline, bottom centre',
                  'captions': 'ps2: whole line per shot, hard on/off on the cut, shouted word in CAPS',
                  'camera': 'locked-off cutscene camera per shot (close-up / two-shot / wide / over-the-shoulder), hard cut on every line, no camera moves',
                  'signature': 'deadpan "Mm." + a dry rule from the straight man, cold ending; stiff PS2 jaw flap and head snaps',
                  'title_motion': 'none', 'captions_preset': 'ps2', 'captions_position': 'bottom',
                  'reuse_reason': 'recurring PS2 skit series: the PS2 cutscene subtitle + no titles is the format and stays '
                                  'the same every episode; the cast is original to this series and the set is new per skit'},
         'cast': list(cast.values()), 'scenes': scenes}
    return P, E


def cmd_plan(a):
    S, cast, base, _ = find_skit(a.skit)
    cj = a.cast or os.path.join(base if os.path.isdir(a.skit) else os.path.dirname(os.path.abspath(a.skit)), 'cast.json')
    if not os.path.exists(cj): sys.exit(f'{cj} missing: write the cast once (docs/PS2_SKIT.md, examples/ps2-skit-dentist/cast.json)')
    CJ, cast = load_cast(cj)
    P, E = make_project(S, CJ, cast)
    if E and not a.force:
        for x in E: print('ERROR', x)
        sys.exit('skit check failed: fix the skit (or --force for a draft animatic)')
    os.makedirs(a.out, exist_ok=True)
    pj = os.path.join(a.out, 'project.json')
    if os.path.exists(pj) and not a.force: sys.exit(f'{pj} exists (use --force to overwrite)')
    json.dump(P, open(pj, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if os.path.abspath(cj) != os.path.abspath(os.path.join(a.out, 'cast.json')): shutil.copy(cj, os.path.join(a.out, 'cast.json'))
    for sub in ('stills', 'vo', 'cast'): os.makedirs(os.path.join(a.out, sub), exist_ok=True)
    write_prompts(a.out, P)
    print(f"{pj}: {len(P['scenes'])} shots; prompts in {os.path.join(a.out, 'prompts')} (ALL.md lists every still)")
    return 0


def cmd_prompts(a):
    P = json.load(open(os.path.join(a.dir, 'project.json'), encoding='utf-8'))
    print(write_prompts(a.dir, P)); return 0


# ---------------------------------------------------------------- voices
def _run(cmd, **kw):
    print('$', ' '.join(cmd), flush=True); return subprocess.run(cmd, **kw).returncode


def link_shot_wavs(d, P):
    n = 0
    for i, sc in enumerate(P['scenes']):
        src = os.path.join(d, 'vo', f's{i:02d}.wav'); dst = os.path.join(d, 'vo', f"shot{sc['shot']:02d}.wav")
        if not os.path.exists(src): continue
        if os.path.exists(dst): os.remove(dst)
        try: os.link(src, dst)
        except OSError: shutil.copy(src, dst)
        n += 1
    return n


def cmd_voices(a):
    d = a.dir; P = json.load(open(os.path.join(d, 'project.json'), encoding='utf-8'))
    sys.path.insert(0, HERE); from tts_cartesia import resolve_voice
    have = bool(os.environ.get('CARTESIA_API_KEY')) and all(resolve_voice(s, P)[0] for s in P['scenes'] if s.get('vo'))
    eng = a.engine or ('cartesia' if have else 'edge')
    if eng == 'cartesia':
        rc = _run([sys.executable, os.path.join(HERE, 'tts_cartesia.py'), d, '--skip-existing', '--timestamps'])
        if rc and not a.engine:
            print('Cartesia failed; falling back to free Edge voices for the missing lines'); eng = 'edge'
        elif rc: return rc
    if eng == 'edge':
        rc = _run([sys.executable, os.path.join(HERE, 'tts_free.py'), d, '--engine', 'edge'])
        if rc: return rc
    print(f'linked {link_shot_wavs(d, P)} vo/shotNN.wav')
    return _run([sys.executable, os.path.join(HERE, 'build_timing.py'), d])


# ---------------------------------------------------------------- anchors
def _cover_box(iw, ih, W, H):
    s = max(W / iw, H / ih); rw, rh = iw * s, ih * s
    return s, (rw - W) / 2, (rh - H) / 2


def _faces(rgb, yunet=None):
    """-> list of (x, y, w, h, landmarks or None). OpenCV 4 Haar cascade when present; YuNet (cv2.FaceDetectorYN, OpenCV
    4.5.4+ and 5.x) when a model file is given (--yunet or $PS2_YUNET_MODEL: face_detection_yunet_2023mar.onnx from
    the opencv_zoo repo, Apache-2.0); [] otherwise (then set anchors by hand, check them with --sheet)."""
    import cv2
    import numpy as np
    yunet = yunet or os.environ.get('PS2_YUNET_MODEL')
    h, w = rgb.shape[:2]
    if yunet and os.path.exists(yunet) and hasattr(cv2, 'FaceDetectorYN'):
        det = cv2.FaceDetectorYN.create(yunet, '', (w, h), 0.6)
        _, F = det.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        if F is not None and len(F):
            return [(f[0], f[1], f[2], f[3], np.array(f[4:14]).reshape(5, 2)) for f in F]
    if hasattr(cv2, 'CascadeClassifier') and os.path.isdir(getattr(cv2.data, 'haarcascades', '') or ''):
        g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        for name, sf, mn in (('haarcascade_frontalface_default.xml', 1.1, 4), ('haarcascade_frontalface_alt2.xml', 1.05, 3)):
            xml = os.path.join(cv2.data.haarcascades, name)
            if not os.path.exists(xml): continue
            F = cv2.CascadeClassifier(xml).detectMultiScale(g, sf, mn, minSize=(max(24, w // 22),) * 2)
            if len(F): return [(x, y, fw, fh, None) for x, y, fw, fh in F]
    return []


def detect_anchors(path, W=1080, H=1920, yunet=None):
    """Face anchors as fractions of the covered frame (what motion2d/ps2.cover shows), or None if no face found."""
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert('RGB'); s, ox, oy = _cover_box(im.width, im.height, W, H)
    faces = _faces(np.asarray(im), yunet)
    if not faces: return None
    x, y, w, h, lm = max(faces, key=lambda f: f[2] * f[3] - abs(f[1] / im.height - 0.3) * im.width)  # big + upper third
    fx = lambda px: round(float((px * s - ox) / W), 4); fy = lambda py: round(float((py * s - oy) / H), 4); fw = lambda px: round(float(px * s / W), 4)
    if lm is not None:                                   # YuNet: right eye, left eye, nose, right mouth, left mouth
        (rex, rey), (lex, ley), _, (rmx, rmy), (lmx, lmy) = lm
        ex, ey = (rex + lex) / 2, (rey + ley) / 2; mx, my = (rmx + lmx) / 2, (rmy + lmy) / 2
        mouth_w, eye_dx = abs(lmx - rmx), abs(lex - rex) / 2
    else:
        ex, ey, mx, my, mouth_w, eye_dx = x + w / 2, y + 0.40 * h, x + w / 2, y + 0.78 * h, 0.36 * w, 0.19 * w
    return {'mouth': [fx(mx), fy(my)], 'mouth_w': fw(mouth_w), 'eyes': [fx(ex), fy(ey)], 'eye_dx': fw(eye_dx),
            'eye_w': fw(0.16 * w), 'head': [fx(x - 0.15 * w), fy(y - 0.35 * h), fx(x + 1.15 * w), fy(y + 1.15 * h)],
            'from': 'yunet' if lm is not None else 'haar'}


def anchor_sheet(still, anc, out, W=1080, H=1920):
    """Draw the anchors on the covered still (mouth line, eyes, head box) so you can check them by eye."""
    sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
    from PIL import Image, ImageDraw
    import ps2
    im = ps2.cover(Image.open(still).convert('RGB'), (W // 2, H // 2)); A = ps2._px(anc, im.size); d = ImageDraw.Draw(im)
    mx, my = A['mouth']; mw = A['mouth_w']; ex, ey = A['eyes']
    d.line((mx - mw / 2, my, mx + mw / 2, my), fill=(255, 40, 40), width=3)
    for cx in (ex - A['eye_dx'], ex + A['eye_dx']):
        d.ellipse((cx - A['eye_w'] / 2, ey - A['eye_w'] / 4, cx + A['eye_w'] / 2, ey + A['eye_w'] / 4), outline=(40, 255, 80), width=2)
    d.rectangle(A['head'], outline=(255, 212, 0), width=2)
    im.save(out); return out


def cmd_anchors(a):
    d = a.dir; P = json.load(open(os.path.join(d, 'project.json'), encoding='utf-8'))
    ap = os.path.join(d, 'anchors.json'); A = json.load(open(ap)) if os.path.exists(ap) else {}
    for sc in P['scenes']:
        k = f"{sc['shot']:02d}"
        if A.get(k, {}).get('from') == 'manual' and not a.redetect: continue
        p = os.path.join(d, sc['stills'][0])
        if not os.path.exists(p): print(f'shot {k}: {p} missing'); continue
        r = detect_anchors(p, P.get('width', 1080), P.get('height', 1920), a.yunet)
        if r: A[k] = r; print(f"shot {k}: {r['from']} mouth {r['mouth']} w {r['mouth_w']}")
        else:
            A.setdefault(k, {'from': 'default'})
            print(f'shot {k}: no face found (defaults); set it by hand: --set "{k}:mouth=0.50,0.41;mouth_w=0.075" and check with --sheet')
    for item in a.set or []:
        k, rest = item.split(':', 1); k = f'{int(k):02d}'; A.setdefault(k, {})
        for kv in rest.split(';'):
            key, val = kv.split('='); v = [float(x) for x in val.split(',')]
            A[k][key.strip()] = v if len(v) > 1 else v[0]
        A[k]['from'] = 'manual'
    json.dump(A, open(ap, 'w'), indent=1); print(ap, len(A), 'shots')
    if a.sheet:
        od = os.path.join(d, 'shots'); os.makedirs(od, exist_ok=True)
        for sc in P['scenes']:
            k = f"{sc['shot']:02d}"; p = os.path.join(d, sc['stills'][0])
            if os.path.exists(p): print(anchor_sheet(p, {x: v for x, v in A.get(k, {}).items() if x != 'from'},
                                                    os.path.join(od, f'anchors_{k}.png'), P.get('width', 1080), P.get('height', 1920)))
    return 0


# ---------------------------------------------------------------- sync
def _scene_words(d, i, sc, ts):
    """caption tokens of the shot (cap text, markers kept) with absolute times on the VO, carrying the shot number."""
    toks = sc['cap'].split(); t0 = ts['t'] + ts['off']; vo = max(0.3, ts['vo'] or 0.0)
    W = []
    wp = os.path.join(d, 'vo', f's{i:02d}.words.json')
    tw = json.load(open(wp, encoding='utf-8')) if os.path.exists(wp) else []
    if isinstance(tw, dict): tw = tw.get('words', [])
    if tw and len(tw) == len(toks):
        for tok, w in zip(toks, tw):
            W.append({'word': tok, 'start': round(t0 + float(w.get('start', 0)), 3), 'end': round(t0 + float(w.get('end', 0)), 3)})
    else:                                                  # spread by length over the VO (subtitle shows the whole line anyway)
        L = sum(len(x) + 1 for x in toks); acc = 0
        for tok in toks:
            s = t0 + vo * acc / L; acc += len(tok) + 1; W.append({'word': tok, 'start': round(s, 3), 'end': round(t0 + vo * acc / L, 3)})
    for w in W: w.update(shot=sc['shot'], cap_start=round(ts['t'], 3), cap_end=round(ts['t'] + ts['d'], 3))
    return W


def build_sync(d):
    P = json.load(open(os.path.join(d, 'project.json'), encoding='utf-8'))
    T = json.load(open(os.path.join(d, 'timing.json'), encoding='utf-8'))
    words, shots = [], []
    for i, (sc, ts) in enumerate(zip(P['scenes'], T['scenes'])):
        W = _scene_words(d, i, sc, ts); words += W
        on = (sc.get('on') or '').strip().lower()
        hit = next((w for w in W if on and on in strip_marks(w['word']).lower()), None)
        t_on = hit['start'] if hit else round(ts['t'] + ts['off'] + 0.35 * max(0.4, ts['vo']), 3)
        shots.append({'id': f"shot{sc['shot']:02d}", 't': [ts['t'], round(ts['t'] + ts['d'], 3)], 'method': 'posepack',
                      'who': sc['speaker'], 'drawings': sc['stills'],
                      'acting': [{'t': round(ts['t'], 3), 'do': 'rest (key a), PS2 jaw flap on the VO, blinks, stiff head snaps'},
                                 {'t': round(max(ts['t'], t_on - 0.12), 3), 'do': sc.get('action', ''), 'on': on or None,
                                  'keys': sc['stills']}],
                      'cut': 'hard cut at the end of the line'})
    json.dump({'engine': 'motion2d/ps2.py', 'shots': shots}, open(os.path.join(d, 'animation_plan.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump(words, open(os.path.join(d, 'ps2_words.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    return shots, words


def cmd_sync(a):
    if not os.path.exists(os.path.join(a.dir, 'timing.json')):
        rc = _run([sys.executable, os.path.join(HERE, 'build_timing.py'), a.dir])
        if rc: return rc
    shots, words = build_sync(a.dir)
    print(f'animation_plan.json {len(shots)} shots, ps2_words.json {len(words)} words'); return 0


# ---------------------------------------------------------------- music
def slow_reverb_filter(dur, slow=0.85, sr=44100):
    """ffmpeg -af chain: slowed (pitch drops with tempo, the 'slowed' sound), a roomy reverb tail, soft top end."""
    return (f'aresample={sr},asetrate={int(sr * slow)},aresample={sr},'
            'aecho=0.8:0.85:73|131|211|307:0.42|0.33|0.25|0.18,lowpass=f=6500,'
            f'aloop=loop=-1:size=2e9,atrim=0:{dur:.3f},afade=t=in:d=1.5,afade=t=out:st={max(0, dur - 2.5):.3f}:d=2.5')


def cmd_music(a):
    d = a.dir; T = json.load(open(os.path.join(d, 'timing.json'))); dur = T['duration'] + 0.2
    src = a.src
    if not src:
        rc = _run([sys.executable, os.path.join(HERE, 'music.py'), d, a.mood])
        if rc: return rc
        src = os.path.join(d, 'music_raw.wav'); os.replace(os.path.join(d, 'music.wav'), src)
    out = os.path.join(d, 'music.wav')
    rc = _run(['ffmpeg', '-y', '-loglevel', 'error', '-i', src, '-af', slow_reverb_filter(dur, a.slow), '-ac', '2', out])
    if rc == 0: print(f'{out}: slowed x{a.slow} + reverb, {dur:.1f}s; project music_gain keeps it very low under the voices')
    return rc


# ---------------------------------------------------------------- captions + render
def cmd_captions(a):
    d = a.dir; P = json.load(open(os.path.join(d, 'project.json'), encoding='utf-8'))
    if not os.path.exists(os.path.join(d, 'ps2_words.json')): build_sync(d)
    return _run([sys.executable, os.path.join(HERE, 'captions.py'), os.path.join(d, 'ps2_words.json'), os.path.join(d, P.get('burn_captions', 'captions.ass')),
                 '--w', str(P.get('width', 1080)), '--h', str(P.get('height', 1920)), '--preset', 'ps2'])


def cmd_render(a):
    d = a.dir; sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
    from ps2 import render_skit
    if a.stills_at:
        for p in render_skit(d, stills_at=[float(x) for x in a.stills_at.split(',')], placeholder=a.placeholder): print(p)
        return 0
    print(render_skit(d, placeholder=a.placeholder))
    if a.placeholder: print('ANIMATIC ONLY (placeholder plates): never deliver this')
    if a.video_only: return 0
    for f in ('music.wav',):
        if not os.path.exists(os.path.join(d, f)): print(f'{f} missing: run ps2_skit.py music {d}'); return 1
    if not os.path.exists(os.path.join(d, 'captions.ass')): cmd_captions(a)
    rc = _run([sys.executable, os.path.join(HERE, 'mix.py'), d]) or _run([sys.executable, os.path.join(HERE, 'mux.py'), d, a.name])
    if rc == 0: print(f'next: python3 scripts/finish.py {d} {os.path.join(d, a.name)} {os.path.join(d, "captions.ass")} --chars')
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('check'); p.add_argument('skit'); p.set_defaults(f=cmd_check)
    p = sp.add_parser('plan'); p.add_argument('skit'); p.add_argument('-o', '--out', required=True); p.add_argument('--cast')
    p.add_argument('--force', action='store_true'); p.set_defaults(f=cmd_plan)
    p = sp.add_parser('prompts'); p.add_argument('dir'); p.set_defaults(f=cmd_prompts)
    p = sp.add_parser('voices'); p.add_argument('dir'); p.add_argument('--engine', choices=['cartesia', 'edge']); p.set_defaults(f=cmd_voices)
    p = sp.add_parser('anchors'); p.add_argument('dir'); p.add_argument('--set', action='append'); p.add_argument('--redetect', action='store_true')
    p.add_argument('--yunet', help='YuNet face model .onnx (or $PS2_YUNET_MODEL)'); p.add_argument('--sheet', action='store_true')
    p.set_defaults(f=cmd_anchors)
    p = sp.add_parser('sync'); p.add_argument('dir'); p.set_defaults(f=cmd_sync)
    p = sp.add_parser('music'); p.add_argument('dir'); p.add_argument('--src'); p.add_argument('--slow', type=float, default=0.85)
    p.add_argument('--mood', default='lofi'); p.set_defaults(f=cmd_music)
    p = sp.add_parser('captions'); p.add_argument('dir'); p.set_defaults(f=cmd_captions)
    p = sp.add_parser('render'); p.add_argument('dir'); p.add_argument('--placeholder', action='store_true')
    p.add_argument('--stills-at'); p.add_argument('--video-only', action='store_true'); p.add_argument('--name', default='skit.mp4')
    p.set_defaults(f=cmd_render)
    a = ap.parse_args(argv)
    return a.f(a)


if __name__ == '__main__':
    sys.exit(main())
