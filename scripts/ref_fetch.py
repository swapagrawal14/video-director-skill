#!/usr/bin/env python3
"""ref_fetch.py - find REAL reference images (instruments, radiographs, anatomy, devices) before drawing them.

AI image models get specific things wrong in one shot: a Panoramic vs a PA ceph, an Adams plier vs a
Weingart, the hole pattern of a reconstruction plate. So any accuracy-critical graphic starts from a real
photo/radiograph, then gets turned into the video's art style (scripts/ref_restyle.py or an image edit with
the real image as FIRST reference), then checked against it (scripts/ref_check.py). docs/REFERENCES.md.

Source: Wikimedia Commons (free licences, author + licence recorded for CREDITS.md). Add --url to pull a
specific page/image you found yourself (still record its licence by hand).

Usage:
  python3 scripts/ref_fetch.py "lateral cephalogram" -o proj/refs/ceph -n 6
  python3 scripts/ref_fetch.py --url https://upload.wikimedia.org/...jpg -o proj/refs/ceph
Writes <out>/ref_01.jpg ... and <out>/refs.json [{file, title, page, author, license, w, h}] and prints
CREDITS lines. Then LOOK at them (contact sheet <out>/sheet.jpg) and keep the one that is truly the thing.
"""
import argparse, io, json, os, re, sys, urllib.parse, urllib.request
from PIL import Image, ImageDraw

UA = {'User-Agent': 'video-director-skill/1.0 (reference fetch; github.com/swapagrawal14/video-director-skill)'}
API = 'https://commons.wikimedia.org/w/api.php'


def get(url, binary=False, tries=5):
    import time, urllib.error
    for k in range(tries):          # Commons rate-limits bursts (HTTP 429): back off and retry
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                b = r.read()
            return b if binary else json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or k == tries - 1: raise
            time.sleep(float(e.headers.get('Retry-After') or 0) or 3 * (k + 1))


def strip(h):
    return re.sub(r'<[^>]+>', '', h or '').strip()


def search(q, n):
    p = {'action': 'query', 'format': 'json', 'generator': 'search', 'gsrsearch': f'filetype:bitmap {q}',
         'gsrnamespace': 6, 'gsrlimit': max(n * 3, 10), 'prop': 'imageinfo',
         'iiprop': 'url|size|mime|extmetadata', 'iiurlwidth': 1600}
    d = get(API + '?' + urllib.parse.urlencode(p))
    pages = sorted(d.get('query', {}).get('pages', {}).values(), key=lambda x: x.get('index', 0))
    out = []
    for pg in pages:
        ii = (pg.get('imageinfo') or [{}])[0]
        if ii.get('mime') not in ('image/jpeg', 'image/png', 'image/webp', 'image/tiff'): continue   # never SVG
        if min(ii.get('width', 0), ii.get('height', 0)) < 300: continue
        md = ii.get('extmetadata', {})
        out.append({'title': pg['title'], 'page': ii.get('descriptionurl'), 'url': ii.get('thumburl') or ii['url'],
                    'author': strip(md.get('Artist', {}).get('value')), 'license': strip(md.get('LicenseShortName', {}).get('value')),
                    'w': ii.get('width'), 'h': ii.get('height')})
        if len(out) >= n: break
    return out


def sheet(files, path):
    th = [Image.open(f).convert('RGB') for f in files]
    for im in th: im.thumbnail((360, 360))
    cols = 3; rows = (len(th) + cols - 1) // cols
    S = Image.new('RGB', (cols * 380, rows * 400), 'white'); d = ImageDraw.Draw(S)
    for i, im in enumerate(th):
        x, y = (i % cols) * 380 + 10, (i // cols) * 400 + 10
        S.paste(im, (x, y)); d.text((x, y + 368), os.path.basename(files[i]), fill='black')
    S.save(path, quality=88)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('query', nargs='?'); ap.add_argument('-o', '--out', required=True)
    ap.add_argument('-n', type=int, default=6); ap.add_argument('--url', action='append', default=[]); ap.add_argument('--loose', action='store_true')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    items = search(a.query, a.n) if a.query else []
    if a.loose and a.query and len(items) < a.n:   # loosen (opt-in: dropped words pull unrelated hits, e.g. 'Waters' -> Roger Waters): drop words from the end until enough real images show up
        words = a.query.split(); seen = {i['title'] for i in items}
        while len(words) > 1 and len(items) < a.n:
            words = words[:-1]
            for it in search(' '.join(words), a.n):
                if it['title'] not in seen: items.append(it); seen.add(it['title'])
        items = items[:a.n]
    items += [{'title': u.rsplit('/', 1)[-1], 'page': u, 'url': u, 'author': '?', 'license': '? (check by hand)'} for u in a.url]
    meta, files = [], []
    for i, it in enumerate(items, 1):
        try:
            im = Image.open(io.BytesIO(get(it['url'], True)))
        except Exception as e:
            print('skip', it['title'], e, file=sys.stderr); continue
        import time; time.sleep(1.0)
        f = os.path.join(a.out, f'ref_{i:02d}.jpg'); im.convert('RGB').save(f, quality=92)
        it.update(file=f, w=im.width, h=im.height); meta.append(it); files.append(f)
        print(f'{f}: {it["title"]} | {it["author"][:60]} | {it["license"]}')
    json.dump(meta, open(os.path.join(a.out, 'refs.json'), 'w'), indent=1, ensure_ascii=False)
    if files: sheet(files, os.path.join(a.out, 'sheet.jpg')); print('contact sheet:', os.path.join(a.out, 'sheet.jpg'))
    print('\nCREDITS.md:'); [print(f'- {m["title"]} by {m["author"] or "unknown"}, {m["license"]}, {m["page"]}') for m in meta]


if __name__ == '__main__':
    main()
