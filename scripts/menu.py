#!/usr/bin/env python3
"""Options menu for video-director (by Dr. Swapnil Agrawal).

Prints a catalogue an AI agent can show the user before a video is made:
numbered video kinds -> the engine behind each -> one line of what it looks like
-> the style packs available for it -> an example path / GIF.

Everything is read from the repo's real files, nothing is hard-coded:
  engines.json, docs/ENGINES.md      engines and what each does, routing table
  handdrawn/styles/*/style.json      handdrawn style packs (+ styles/README.md table)
  handdrawn/hands/hands.json         drawing-hand library
  motion2d/cartoon.py (ARTSTYLES)    cartoon art style packs (docs/ARTSTYLES.md as fallback)
  docs/TEXT_STYLES.md, template SUB_FX   title motion, caption presets, step markers
  voices.json                        named voices
  examples/, handdrawn/examples/, docs/img, docs/showcase   worked examples + GIFs

Usage:
  python3 scripts/menu.py          # terminal
  python3 scripts/menu.py --md     # Markdown (docs/MENU.md is generated from this)
  python3 scripts/menu.py --json   # machine-readable
Stdlib only.
"""
import argparse
import ast
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CREDIT = "Dr. Swapnil Agrawal"
MEDIA_EXT = ('.gif', '.mp4', '.jpg', '.jpeg', '.png', '.webp')
TEXT_EXT = ('.md', '.py', '.json', '.html', '.sh', '.js')


def _ignored(p):
    import fnmatch
    pats = getattr(_ignored, 'pats', None)
    if pats is None:
        pats = []
        gi = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.gitignore')
        if os.path.isfile(gi):
            for line in open(gi, encoding='utf-8'):
                line = line.strip()
                if line and not line.startswith('#') and not line.endswith('/') and '/' not in line:
                    pats.append(line)
        _ignored.pats = pats
    return any(fnmatch.fnmatch(os.path.basename(p), pat) for pat in pats)


def rel(p):
    return os.path.relpath(p, ROOT).replace(os.sep, '/')


def read(path, default=''):
    try:
        with open(os.path.join(ROOT, path), encoding='utf-8') as f:
            return f.read()
    except OSError:
        return default


def load_json(path, default=None):
    txt = read(path)
    if not txt:
        return default
    try:
        return json.loads(txt)
    except ValueError:
        return default


def md_tables(text):
    """Return {section heading: [rows as list of cells]} for every markdown table."""
    out, head, cur = {}, '', None
    for line in text.splitlines():
        if line.startswith('#'):
            head, cur = line.lstrip('#').strip(), None
            continue
        if line.startswith('|'):
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if all(re.fullmatch(r':?-{2,}:?', c) for c in cells if c):
                continue
            if cur is None:
                cur = out.setdefault(head, [])
                cur.append(['__header__'] + cells)
            else:
                cur.append(cells)
        else:
            cur = None
    return {k: [r for r in v if r[0] != '__header__'] for k, v in out.items()}


def strip_md(s):
    return re.sub(r'\*\*|`', '', s).strip()


# ---------------------------------------------------------------- engines
def engine_key(cell):
    """`motion2d/cartoon.py` cartoon kit -> motion2d/cartoon ; `template/` -> template."""
    m = re.search(r'`([^`]+)`', cell)
    tok = (m.group(1) if m else cell).strip()
    tok = tok.rstrip('/')
    if tok.endswith('.py'):
        tok = tok[:-3]
    return tok


def load_engines():
    reg = load_json('engines.json', {}) or {}
    tables = md_tables(read('docs/ENGINES.md'))
    desc, variants = {}, []
    for section, rows in tables.items():
        for r in rows:
            if section.startswith('Built in') and len(r) >= 2:
                key = engine_key(r[0])
                d = strip_md(r[1])
                builtin = reg.get('builtin', {})
                if key in builtin and key not in desc:
                    desc[key] = d
                else:
                    rest = re.sub(r'`[^`]*`', '', r[0]).strip()
                    vkey = key + '/' + first_tok(rest) if key in builtin and rest else key
                    variants.append({'name': strip_md(r[0]), 'key': vkey, 'base': key.split('/')[0],
                                     'does': d, 'start': strip_md(r[2]) if len(r) > 2 else ''})
            elif len(r) >= 2:
                names = [n.strip() for n in strip_md(r[0]).split('/')]
                for n in names:
                    if n in reg.get('fetch', {}) and n not in desc:
                        desc[n] = strip_md(r[2] if section.startswith('Fetched') and len(r) > 2 else r[1])
    engines = []
    for k, v in reg.get('builtin', {}).items():
        engines.append({'name': k, 'where': 'built-in', 'does': desc.get(k) or v, 'summary': v})
    for k, v in reg.get('fetch', {}).items():
        engines.append({'name': k, 'where': 'fetch' + (' (paid AI video)' if v.get('paid') else ''),
                        'kind': v.get('kind', ''), 'repo': v.get('repo', ''),
                        'treatments': v.get('treatments', []), 'start': v.get('start', ''),
                        'does': desc.get(k) or ', '.join(v.get('treatments', []))})
    return engines, variants, tables


# ---------------------------------------------------------------- style packs
def handdrawn_styles():
    base = os.path.join(ROOT, 'handdrawn', 'styles')
    looks = {}
    for rows in md_tables(read('handdrawn/styles/README.md')).values():
        for r in rows:
            if len(r) >= 3 and r[0].startswith('`'):
                looks[strip_md(r[0])] = (strip_md(r[1]), strip_md(r[2]))
    packs = []
    if os.path.isdir(base):
        for name in sorted(os.listdir(base)):
            if name.startswith(('_', '.')):
                continue
            sj = os.path.join(base, name, 'style.json')
            if not os.path.isfile(sj):
                continue
            try:
                s = json.load(open(sj, encoding='utf-8'))
            except ValueError:
                s = {}
            look, use = looks.get(name, ('', ''))
            packs.append({'name': name, 'label': s.get('label', name), 'look': look, 'for': use,
                          'accent': (s.get('colors') or {}).get('accent', ''), 'path': rel(sj)})
    return packs


def hands():
    data = load_json('handdrawn/hands/hands.json', {}) or {}
    out = []
    for k, v in data.items():
        if k.startswith('_') or not isinstance(v, dict):
            continue
        out.append({'name': k, 'kind': v.get('kind', ''), 'tool': v.get('tool', ''),
                    'skin': v.get('skin', ''), 'sleeve': bool(v.get('sleeve')),
                    'file': 'handdrawn/hands/' + v.get('file', '')})
    return out


def art_styles():
    src = read('motion2d/cartoon.py')
    packs = []
    try:
        tree = ast.parse(src)
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, 'id', '') == 'ARTSTYLES' for t in node.targets) \
                    and isinstance(node.value, ast.Dict):
                for kn, vn in zip(node.value.keys, node.value.values):
                    name = ast.literal_eval(kn)
                    kw = {}
                    if isinstance(vn, ast.Call):
                        for k in vn.keywords:
                            try:
                                kw[k.arg] = ast.literal_eval(k.value)
                            except ValueError:
                                pass
                    elif isinstance(vn, ast.Dict):
                        kw = ast.literal_eval(vn)
                    packs.append({'name': name, 'label': kw.get('label', ''), 'hold': kw.get('hold', ''),
                                  'outline_px': kw.get('outline_px'), 'palette': kw.get('palette', [])})
    except (SyntaxError, ValueError):
        packs = []
    if not packs:  # fallback: the gallery doc
        doc = read('docs/ARTSTYLES.md')
        for m in re.finditer(r'^### `([^`]+)`\n(.+)$', doc, re.M):
            packs.append({'name': m.group(1), 'label': m.group(2).strip(), 'hold': '', 'outline_px': None, 'palette': []})
    return packs


def text_styles():
    tables = md_tables(read('docs/TEXT_STYLES.md'))
    html = read('template/index.html')
    m = re.search(r'const SUB_FX = \{(.*?)\n\};', html, re.S)
    sub_fx = sorted(set(re.findall(r"^\s*'([a-z-]+)':", m.group(1), re.M))) if m else []

    def grab(prefix):
        for h, rows in tables.items():
            if h.startswith(prefix):
                return [{'name': strip_md(r[0]), 'look': strip_md(r[1]), 'use': strip_md(r[2]) if len(r) > 2 else ''}
                        for r in rows if r and r[0].startswith('`')]
        return []
    caps = grab('Caption presets')
    for c in caps:
        c['in_template'] = c['name'] in sub_fx or c['name'] == 'pill'
    return {'title_motion': grab('Title / label motion'), 'captions': caps,
            'step_markers': grab('Step marker'), 'template_sub_fx': sub_fx}


def voices():
    data = load_json('voices.json', {}) or {}
    return sorted(k for k in data if not k.startswith('_'))


# ---------------------------------------------------------------- examples
def media_files():
    out = []
    for d in ('docs/img', 'docs/showcase'):
        p = os.path.join(ROOT, d)
        if os.path.isdir(p):
            out += [d + '/' + f for f in sorted(os.listdir(p)) if f.lower().endswith(MEDIA_EXT)]
    return out


def norm(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


def first_tok(s):
    return norm(s).split('-')[0]


def media_matches(stem, name):
    a, b = norm(stem).split('-'), norm(name).split('-')
    return a == b or (len(a) == 1 and a[0] == b[0]) or (len(a) >= 2 and a[:2] == b[:2])


def fallback_title(d):
    for f in ('script.json', 'project.json', 'room_scene.json'):
        try:
            t = json.load(open(os.path.join(d, f), encoding='utf-8')).get('title')
        except (OSError, ValueError, AttributeError):
            t = None
        if t:
            return str(t)
    for f in sorted(os.listdir(d)):
        fp = os.path.join(d, f)
        if f.endswith('.md'):
            for line in open(fp, encoding='utf-8', errors='ignore'):
                if line.startswith('#'):
                    return line.lstrip('#').strip()
        if f.endswith('.py'):
            try:
                doc = ast.get_docstring(ast.parse(open(fp, encoding='utf-8').read()))
            except (SyntaxError, ValueError):
                doc = None
            if doc:
                para = ' '.join(doc.strip().split('\n\n')[0].split())
                return para if len(para) <= 160 else para[:157].rsplit(' ', 1)[0] + '...'
    return ''


def detect_engine(path, name, blob):
    if rel(path).startswith('handdrawn/'):
        return 'handdrawn'
    if name.startswith('screencast'):
        return 'screencast'
    if re.search(r'^\s*(import cartoon|from cartoon import)', blob, re.M):
        return 'motion2d/cartoon'
    if re.search(r'logo_intro', blob):
        return 'motion2d/logo_intro'
    if re.search(r'"engine":\s*"motion2d/ps2\.py"', blob):
        return 'motion2d/ps2'
    for kit in ('collage', 'papercraft', 'flathand'):
        if re.search(r'^\s*from %s import' % kit, blob, re.M):
            return 'motion2d/' + kit
    if re.search(r'^\s*from doodle import', blob, re.M):
        return 'motion2d/doodle'
    if re.search(r'^## Scene:', blob, re.M) and re.search(r'^[A-Z]+ \[[a-z]+\]:', blob, re.M):
        return 'vidliboom'
    if re.search(r'SUB_FX|THREE\.|headrig3d', blob):
        return 'template'
    if re.search(r'^\s*from hd import', blob, re.M):
        return 'handdrawn'
    if 'motion2d' in blob:
        return 'motion2d'
    return ''


def examples(media):
    out = []
    roots = [('examples', os.path.join(ROOT, 'examples')), ('handdrawn/examples', os.path.join(ROOT, 'handdrawn', 'examples'))]
    for label, base in roots:
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            d = os.path.join(base, name)
            if not os.path.isdir(d) or name.startswith(('_', '.')):
                continue
            blob, files = '', []
            for dp, dns, fns in os.walk(d):
                dns[:] = [x for x in dns if not x.startswith(('_', '.')) and x != 'node_modules']
                for f in fns:
                    if _ignored(os.path.join(dp, f)):
                        continue  # git-ignored renders (e.g. *.mp4) differ per machine
                    files.append(os.path.join(dp, f))
                    if f.endswith(TEXT_EXT) and os.path.getsize(os.path.join(dp, f)) < 400_000:
                        try:
                            blob += open(os.path.join(dp, f), encoding='utf-8', errors='ignore').read() + '\n'
                        except OSError:
                            pass
            readme = read(rel(os.path.join(d, 'README.md')))
            title = fallback_title(d) if not readme else ''
            for line in readme.splitlines():
                if line.startswith('#'):
                    title = line.lstrip('#').strip()
                    break
            shows = []
            for ref in re.findall(r'(?:src="|\]\()([^")\s]+)', readme):
                p = os.path.normpath(os.path.join(d, ref))
                if ref.lower().endswith(MEDIA_EXT) and os.path.isfile(p):
                    shows.append(rel(p))
            for m in media:
                if media_matches(os.path.splitext(os.path.basename(m))[0], name):
                    shows.append(m)
            shows += [rel(f) for f in files if f.lower().endswith(('.mp4', '.gif')) and os.path.dirname(f) == d]
            shows = sorted(set(shows), key=lambda s: (not s.endswith('.gif'), s))
            out.append({'name': name, 'path': rel(d), 'title': title or '(no README: see its build/render script)',
                        'engine': detect_engine(d, name, blob), 'readme': bool(readme), 'showcase': shows})
    return out


# ---------------------------------------------------------------- kinds
KIT_PACKS = {  # kits with their own look: list their presets, not the cartoon art packs
    'motion2d/collage': 'kinetic: drop, blur-in, zoom-down, mask-up, stack, slide-mask, type; sheets: grid, paper, ruled, sky',
    'motion2d/papercraft': 'pieces: paperify (image cut-outs), wavy strip, rounded, ellipse, star, cloud, porous masks',
    'motion2d/flathand': 'hand verbs: reach, carry, press, circles, saw, pour, squeeze, tap, crack, point',
}


def packs_for(main, by, art, hd_styles, caps):
    base = main.split('/')[0]
    if main in KIT_PACKS:
        return [KIT_PACKS[main]]
    if base == 'motion2d':
        return ['art: ' + ', '.join(a['name'] for a in art)]
    if main == 'handdrawn':
        return ['styles: ' + ', '.join(s['name'] for s in hd_styles)]
    if main == 'template':
        return ['captions: ' + ', '.join(c['name'] for c in caps if c.get('in_template'))]
    e = by.get(main, {})
    if e.get('where', 'built-in') != 'built-in':
        return ["engine's own (see " + (e.get('start') or 'README') + ' in ' + (e.get('repo') or main) + ')']
    return []


def examples_for(main, exs, media, limit=3):
    ranked = sorted(exs, key=lambda x: (not x['readme'], not x['showcase']))
    exs = ranked
    exact = [x for x in exs if x['engine'] == main]
    base = main.split('/')[0]
    if len(exact) < limit and main not in KIT_PACKS:
        exact += [x for x in exs if x['engine'] != main and x['engine'].split('/')[0] == base][:limit - len(exact)]
    ex = exact[:limit]
    show = [s for x in ex for s in x['showcase'] if s.endswith('.gif')]
    show += [m for m in media if norm(os.path.splitext(os.path.basename(m))[0]) == norm(main)]
    if not show:
        show = [s for x in ex for s in x['showcase']]
    show = sorted(dict.fromkeys(show), key=lambda s: not s.endswith('.gif'))  # stable: first example first
    return [x['path'] for x in ex], show[:2]


def kinds(engines, variants, tables, art, hd_styles, caps, exs, media):
    names = sorted((e['name'] for e in engines), key=len, reverse=True)
    by = {e['name']: e for e in engines}
    routing = []
    for h, rows in tables.items():
        if h.lower().startswith('routing'):
            routing = rows

    def find(cell):
        found, txt = [], strip_md(cell)
        for n in names:
            if re.search(r'(?<![\w/-])' + re.escape(n) + r'(?![\w-])', txt) and n not in found:
                found.append(n)
        found.sort(key=lambda n: txt.find(n))
        return found

    out = []
    for r in routing:
        if len(r) < 2:
            continue
        eng = find(r[1])
        if not eng:
            continue
        main = eng[0]
        also = [e for e in eng[1:] + find(r[2] if len(r) > 2 else '') if e != main]
        also = list(dict.fromkeys(also))
        ex, show = examples_for(main, exs, media)
        out.append({'kind': strip_md(r[0]), 'engine': main, 'also': also, 'looks_like': by[main]['does'],
                    'packs': packs_for(main, by, art, hd_styles, caps), 'examples': ex, 'showcase': show})
    # built-in engines and presets the routing table does not lead with still get a kind
    covered = {k['engine'] for k in out}
    extra = [(e['name'], e['does']) for e in engines if e['where'] == 'built-in' and e['name'] not in covered]
    extra += [(v['key'], v['does']) for v in variants if v['key'] not in covered]
    for key, does in extra:
        kind = re.split(r'[:(]', does)[0].strip().rstrip(',;')
        ex, show = examples_for(key, exs, media)
        out.append({'kind': kind, 'engine': key, 'also': [], 'looks_like': does,
                    'packs': packs_for(key, by, art, hd_styles, caps), 'examples': ex, 'showcase': show})
    for i, k in enumerate(out, 1):
        k['n'] = i
    return out


def build():
    engines, variants, tables = load_engines()
    media = media_files()
    hd, art, ts = handdrawn_styles(), art_styles(), text_styles()
    exs = examples(media)
    return {'credit': CREDIT, 'kinds': kinds(engines, variants, tables, art, hd, ts['captions'], exs, media),
            'engines': engines, 'engine_variants': variants,
            'handdrawn_styles': hd, 'hands': hands(), 'art_styles': art, 'text_styles': ts,
            'voices': voices(), 'examples': exs}


# ---------------------------------------------------------------- output
def esc(s):
    return str(s).replace('|', '\\|')


def to_md(d):
    L = ['<!-- GENERATED by scripts/menu.py: do not edit by hand. -->',
         '> Generated file. Regenerate with `python3 scripts/menu.py --md > docs/MENU.md` (also `--json`, or no flag for the terminal).',
         '',
         '# Video Director menu: what can I make?',
         '',
         f'By {d["credit"]}. Show this to the user, let them pick a number (and a style), then follow `SKILL.md`.',
         'Every row is read from the repo files (`engines.json`, `docs/ENGINES.md`, style packs, `examples/`).',
         '',
         '## 1. Video kinds',
         '',
         '| # | Video kind | Engine | What it looks like | Styles / packs | Example |',
         '|---|---|---|---|---|---|']
    for k in d['kinds']:
        eng = f'`{k["engine"]}`' + (' (also: ' + ', '.join(f'`{a}`' for a in k['also']) + ')' if k['also'] else '')
        ex = '<br>'.join(f'`{p}`' for p in k['examples'] + k['showcase']) or '-'
        L.append(f'| {k["n"]} | {esc(k["kind"])} | {eng} | {esc(k["looks_like"])} | {esc("; ".join(k["packs"]) or "-")} | {ex} |')
    L += ['', '## 2. Engines', '', '| Engine | Where | What it does | Treatments / start |', '|---|---|---|---|']
    for e in d['engines']:
        extra = ', '.join(e.get('treatments', [])) + (f' · start `{e["start"]}`' if e.get('start') else '')
        L.append(f'| `{e["name"]}` | {e["where"]} | {esc(e["does"])} | {esc(extra) or "-"} |')
    if d['engine_variants']:
        L += ['', 'Presets inside built-in engines:', '']
        for v in d['engine_variants']:
            L.append(f'- `{v["key"]}` ({v["name"]}): {v["does"]}')
    L += ['', '## 3. Handdrawn style packs (`handdrawn/styles/`)', '', '| Pack | Label | Look | Best for |', '|---|---|---|---|']
    for s in d['handdrawn_styles']:
        L.append(f'| `{s["name"]}` | {esc(s["label"])} | {esc(s["look"]) or "-"} | {esc(s["for"]) or "-"} |')
    L += ['', '## 4. Drawing hands (`handdrawn/hands/`)', '', '| Hand | Tool | Skin | Sleeve |', '|---|---|---|---|']
    for h in d['hands']:
        L.append(f'| `{h["name"]}` | {esc(h["tool"])} | {h["skin"]} | {"yes" if h["sleeve"] else "no"} |')
    L += ['', '## 5. Cartoon art style packs (`motion2d/cartoon.py`, gallery: `docs/ARTSTYLES.md`)', '',
          '| Pack | Look | Hold | Outline |', '|---|---|---|---|']
    for a in d['art_styles']:
        ol = '-' if a['outline_px'] is None else ('none' if a['outline_px'] == 0 else f'{a["outline_px"]} px')
        L.append(f'| `{a["name"]}` | {esc(a["label"])} | {a["hold"] or "-"} | {ol} |')
    ts = d['text_styles']
    L += ['', '## 6. Text and caption styles (`docs/TEXT_STYLES.md`)', '']
    L.append('**Title motion:** ' + ', '.join(f'`{t["name"]}`' for t in ts['title_motion']))
    L.append('')
    L.append('**Step markers:** ' + ', '.join(f'`{t["name"]}`' for t in ts['step_markers']))
    L += ['', '| Caption preset | Look | Use it for | In template |', '|---|---|---|---|']
    for c in ts['captions']:
        L.append(f'| `{c["name"]}` | {esc(c["look"])} | {esc(c["use"])} | {"yes" if c["in_template"] else "burned ASS only"} |')
    L += ['', '## 7. Voices (`voices.json`)', '', ', '.join(f'`{v}`' for v in d['voices']) or '-']
    L += ['', '## 8. Worked examples', '', '| Example | Engine | What it is | Showcase |', '|---|---|---|---|']
    for x in d['examples']:
        L.append(f'| `{x["path"]}` | {("`" + x["engine"] + "`") if x["engine"] else "-"} | {esc(x["title"])} | '
                 f'{"<br>".join("`" + s + "`" for s in x["showcase"]) or "-"} |')
    L.append('')
    return '\n'.join(L)


def to_text(d):
    L = [f'VIDEO DIRECTOR MENU  (by {d["credit"]})', '=' * 60, '', 'VIDEO KINDS  (pick a number)']
    for k in d['kinds']:
        L.append(f'{k["n"]:>2}. {k["kind"]}')
        L.append(f'    engine : {k["engine"]}' + (f'  (also: {", ".join(k["also"])})' if k['also'] else ''))
        L.append(f'    looks  : {k["looks_like"]}')
        for p in k['packs']:
            L.append(f'    packs  : {p}')
        for p in k['examples'] + k['showcase']:
            L.append(f'    example: {p}')
    L += ['', 'ENGINES']
    for e in d['engines']:
        L.append(f'  - {e["name"]} [{e["where"]}]: {e["does"]}')
    L += ['', 'HANDDRAWN STYLE PACKS']
    L += [f'  - {s["name"]}: {s["label"]}' + (f' | {s["look"]}' if s['look'] else '') for s in d['handdrawn_styles']]
    L += ['', 'DRAWING HANDS'] + [f'  - {h["name"]}: {h["tool"]} ({h["skin"]})' for h in d['hands']]
    L += ['', 'CARTOON ART STYLES'] + [f'  - {a["name"]}: {a["label"]}' for a in d['art_styles']]
    ts = d['text_styles']
    L += ['', 'TEXT STYLES',
          '  title motion : ' + ', '.join(t['name'] for t in ts['title_motion']),
          '  captions     : ' + ', '.join(c['name'] for c in ts['captions']),
          '  step markers : ' + ', '.join(t['name'] for t in ts['step_markers'])]
    L += ['', 'VOICES: ' + ', '.join(d['voices'])]
    L += ['', 'EXAMPLES'] + [f'  - {x["path"]} [{x["engine"] or "?"}]: {x["title"]}' +
                             (f'  -> {x["showcase"][0]}' if x['showcase'] else '') for x in d['examples']]
    return '\n'.join(L) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--md', action='store_true', help='Markdown (for docs/MENU.md)')
    g.add_argument('--json', action='store_true', help='JSON')
    a = ap.parse_args(argv)
    d = build()
    if a.json:
        sys.stdout.write(json.dumps(d, indent=1, ensure_ascii=False) + '\n')
    elif a.md:
        sys.stdout.write(to_md(d))
    else:
        sys.stdout.write(to_text(d))


if __name__ == '__main__':
    main()
