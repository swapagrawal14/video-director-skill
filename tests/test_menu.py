"""scripts/menu.py: the options menu (credit: Dr. Swapnil Agrawal)."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MENU = os.path.join(ROOT, 'scripts', 'menu.py')


def run(*args):
    r = subprocess.run([sys.executable, MENU, *args], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip()
    return r.stdout


def engine_names():
    reg = json.load(open(os.path.join(ROOT, 'engines.json'), encoding='utf-8'))
    return list(reg.get('builtin', {})) + list(reg.get('fetch', {}))


def style_packs():
    base = os.path.join(ROOT, 'handdrawn', 'styles')
    return sorted(n for n in os.listdir(base)
                  if not n.startswith(('_', '.')) and os.path.isfile(os.path.join(base, n, 'style.json')))


def test_terminal_mode_runs_and_lists_everything():
    out = run()
    assert 'Dr. Swapnil Agrawal' in out
    for e in engine_names():
        assert e in out, e
    for p in style_packs():
        assert p in out, p


def test_md_mode_lists_every_engine_and_style_pack():
    out = run('--md')
    for e in engine_names():
        assert f'`{e}`' in out, e
    for p in style_packs():
        assert f'`{p}`' in out, p
    assert 'python3 scripts/menu.py --md > docs/MENU.md' in out
    assert 'Dr. Swapnil Agrawal' in out


def test_json_mode_is_valid_and_complete():
    d = json.loads(run('--json'))
    assert {e['name'] for e in d['engines']} == set(engine_names())
    assert [s['name'] for s in d['handdrawn_styles']] == style_packs()
    assert d['kinds'] and [k['n'] for k in d['kinds']] == list(range(1, len(d['kinds']) + 1))
    names = set(engine_names()) | {v['key'] for v in d['engine_variants']}
    for k in d['kinds']:
        assert k['engine'] in names, k  # no invented engines
        for p in k['examples'] + k['showcase']:
            assert os.path.exists(os.path.join(ROOT, p)), p
    for x in d['examples']:
        assert os.path.isdir(os.path.join(ROOT, x['path']))
        for s in x['showcase']:
            assert os.path.exists(os.path.join(ROOT, s)), s
    assert d['art_styles'] and d['hands'] and d['text_styles']['captions']


def test_menu_md_in_sync():
    path = os.path.join(ROOT, 'docs', 'MENU.md')
    assert os.path.isfile(path), 'run: python3 scripts/menu.py --md > docs/MENU.md'
    assert open(path, encoding='utf-8').read() == run('--md'), \
        'docs/MENU.md is stale: python3 scripts/menu.py --md > docs/MENU.md'
