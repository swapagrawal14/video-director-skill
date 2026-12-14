#!/usr/bin/env python3
"""Generate one VO wav per scene with Cartesia (https://cartesia.ai, SSE endpoint). Never commit keys or voice ids.

Usage: python3 scripts/tts_cartesia.py <project-dir> [--skip-existing] [--timestamps] [--only 3,4] [--dry-run]

Voice per scene (first that is set wins), so one project can carry a whole cast (docs/PS2_SKIT.md):
  scene "voice_id"      a Cartesia voice id written in project.json (fine for a library voice you are allowed to share)
  scene "voice_env"     the NAME of an env var holding the id, e.g. "CARTESIA_VOICE_ID_STRAIGHT" (keeps the user's
                        own cloned voices out of the repo: ps2_skit.py plan writes these)
  project "voice_id" / env CARTESIA_VOICE_ID   one voice for every scene (the old behaviour)
Per scene "speed" (0.6-1.5, sonic-3 and newer: generation_config.speed; 1 = normal) and "language".
Env: CARTESIA_API_KEY (required unless --dry-run), CARTESIA_LANG (default project "language", else "en"),
     CARTESIA_VERSION (API version header, default 2024-11-13), project "tts_model" (default sonic-latest).

--skip-existing   keep any vo/sNN.wav already there (never re-bill a finished line)
--timestamps      also ask for word + phoneme timings and write vo/sNN.words.json ([{word,start,end}], VO-local s)
                  and vo/sNN.phon.json ([{p,start,end}]) -> motion2d/acting.PhonemeFace lip-sync, ps2 captions
--dry-run         print which voice / speed each scene would use, call nothing"""
import argparse
import base64
import concurrent.futures as cf
import json
import os
import sys
import urllib.error
import urllib.request
import wave

API = 'https://api.cartesia.ai/tts/sse'
SR = 44100


def resolve_voice(scene, P, env=None):
    """-> (voice_id or None, where it came from). Never prints the id itself."""
    env = os.environ if env is None else env
    if scene.get('voice_id'): return scene['voice_id'], 'scene voice_id'
    if scene.get('voice_env'):
        v = env.get(scene['voice_env'])
        if v: return v, '$' + scene['voice_env']
    if P.get('voice_id'): return P['voice_id'], 'project voice_id'
    if env.get('CARTESIA_VOICE_ID'): return env['CARTESIA_VOICE_ID'], '$CARTESIA_VOICE_ID'
    return None, 'missing ' + ('$' + scene['voice_env'] if scene.get('voice_env') else '$CARTESIA_VOICE_ID')


def build_body(text, voice, P, scene, lang, timestamps=False):
    body = {'model_id': P.get('tts_model', 'sonic-latest'), 'transcript': text, 'voice': {'mode': 'id', 'id': voice},
            'language': scene.get('language') or lang,
            'output_format': {'container': 'raw', 'encoding': 'pcm_s16le', 'sample_rate': SR}}
    sp = scene.get('speed')
    if sp is not None and abs(float(sp) - 1.0) > 1e-3:
        body['generation_config'] = {'speed': max(0.6, min(1.5, float(sp)))}
    if timestamps: body['add_timestamps'] = True; body['add_phoneme_timestamps'] = True
    return body


def parse_sse(lines):
    """SSE lines (bytes or str) -> (pcm bytes, words [{word,start,end}], phonemes [{p,start,end}]). Raises on an error event."""
    pcm, words, phon = b'', [], []
    for line in lines:
        line = (line.decode('utf-8', 'replace') if isinstance(line, bytes) else line).strip()
        if not line.startswith('data:'): continue
        ev = json.loads(line[5:])
        if ev.get('type') == 'error' or (ev.get('status_code') or 200) >= 400:
            raise RuntimeError(f"cartesia error: {ev.get('error') or ev.get('message') or ev}")
        if ev.get('type') == 'chunk' and ev.get('data'): pcm += base64.b64decode(ev['data'])
        wt = ev.get('word_timestamps')
        if wt:
            for w, s, e in zip(wt['words'], wt['start'], wt['end']): words.append({'word': w, 'start': round(s, 3), 'end': round(e, 3)})
        pt = ev.get('phoneme_timestamps')
        if pt:
            for p, s, e in zip(pt['phonemes'], pt['start'], pt['end']): phon.append({'p': p, 'start': round(s, 3), 'end': round(e, 3)})
    return pcm, words, phon


def write_wav(path, pcm, sr=SR):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)


def synth(body, key, version):
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={
        'Cartesia-Version': version, 'X-API-Key': key, 'Content-Type': 'application/json'})
    last = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as r: return parse_sse(r)
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code}: {e.read()[:200]!r}'
            if e.code in (400, 401, 402, 403): break
        except (urllib.error.URLError, TimeoutError) as e:
            last = str(e)
    raise RuntimeError(last)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dir'); ap.add_argument('--skip-existing', action='store_true'); ap.add_argument('--timestamps', action='store_true')
    ap.add_argument('--only', default='', help='comma-separated scene indexes (0-based)'); ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args(argv); d = a.dir
    P = json.load(open(os.path.join(d, 'project.json'), encoding='utf-8'))
    key = os.environ.get('CARTESIA_API_KEY')
    lang = os.environ.get('CARTESIA_LANG') or P.get('language', 'en')
    version = os.environ.get('CARTESIA_VERSION', '2024-11-13')
    only = {int(x) for x in a.only.split(',') if x.strip()}
    os.makedirs(os.path.join(d, 'vo'), exist_ok=True)
    todo, missing = [], []
    for i, s in enumerate(P['scenes']):
        if only and i not in only: continue
        text = (s.get('vo') or '').strip()
        if not text: continue
        out = os.path.join(d, 'vo', f's{i:02d}.wav')
        if a.skip_existing and os.path.exists(out) and (not a.timestamps or os.path.exists(out[:-4] + '.words.json')):
            print(f's{i:02d} skip (exists)'); continue
        v, src = resolve_voice(s, P)
        if a.dry_run:
            print(f"s{i:02d} {s.get('speaker', '-'):10s} voice from {src}, speed {s.get('speed', 1)}"); continue
        if not v: missing.append(f's{i:02d} ({src})'); continue
        todo.append((i, text, v, s, out))
    if a.dry_run: return 0
    if missing: sys.exit('no Cartesia voice for: ' + ', '.join(missing) + ' (set the env vars, or use scripts/tts_free.py)')
    if todo and not key: sys.exit('Set CARTESIA_API_KEY (or use scripts/tts_free.py for free Edge voices)')

    def go(job):
        i, text, v, s, out = job
        try:
            pcm, words, phon = synth(build_body(text, v, P, s, lang, a.timestamps), key, version)
        except RuntimeError as e:
            return i, f'FAILED {e}'
        if not pcm: return i, 'FAILED empty audio'
        write_wav(out, pcm)
        if a.timestamps:
            json.dump(words, open(out[:-4] + '.words.json', 'w', encoding='utf-8'), ensure_ascii=False)
            json.dump(phon, open(out[:-4] + '.phon.json', 'w', encoding='utf-8'), ensure_ascii=False)
        return i, f'{len(pcm) / (2 * SR):.2f}s {len(words)} words {len(phon)} phonemes'
    bad = 0
    with cf.ThreadPoolExecutor(max(1, a.workers)) as ex:
        for i, msg in ex.map(go, todo):
            print(f's{i:02d} {msg}'); bad += msg.startswith('FAILED')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
