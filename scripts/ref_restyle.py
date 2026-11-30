#!/usr/bin/env python3
"""ref_restyle.py - turn a REAL reference (photo, radiograph, instrument) into the video's art style
WITHOUT redrawing its shape, so the graphic stays correct. Deterministic: every outline comes from the
real image's own edges, every colour region from its own tones. docs/REFERENCES.md.

Styles
  kdoodle    soft Korean doodle: flat pastel fills (k-means on the photo, snapped to the look's palette),
             thick wobbly near-black outline, cream paper. For instruments, devices, models, anatomy photos.
  riso       two-ink risograph: grain + offset, palette ink1/ink2 on paper.
  film       radiographs: KEEP the real grey levels (that is the diagnostic content), add a lightbox film
             look (rounded film, soft edge glow, thick doodle frame) so it sits in the cartoon world.
  ink        line-only tracing (outline of the real thing) for a colour-it-in / reveal animation.

Usage
  python3 scripts/ref_restyle.py refs/ref_02.jpg out.png --style kdoodle [--palette "#F2E6DA,#F59A8C,..."]
         [--colors 6] [--line 7] [--cutout] [--max 1400]
  --cutout   remove a plain background (alpha) so the object can act on its own layer.
Then: python3 scripts/ref_check.py refs/ref_02.jpg out.png   (shape fidelity gate)
"""
import argparse, json, math, os
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageOps

KDOODLE = ['#F2E6DA', '#F59A8C', '#F7C9B6', '#A87A5A', '#5E8C61', '#EDE3D5', '#FFFFFF', '#C9B8A6', '#8FB3C9', '#E8B04A']
INK = (34, 28, 30)


def hex2rgb(h):
    h = h.strip().lstrip('#'); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def kmeans(px, k, it=12, seed=0):
    r = np.random.default_rng(seed); c = px[r.choice(len(px), k, replace=False)].astype(float)
    for _ in range(it):
        lab = ((px[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        for j in range(k):
            m = px[lab == j]
            if len(m): c[j] = m.mean(0)
    return c


def sobel(g):
    g = np.pad(g, 1, mode='edge')
    gx = (g[:-2, 2:] + 2 * g[1:-1, 2:] + g[2:, 2:]) - (g[:-2, :-2] + 2 * g[1:-1, :-2] + g[2:, :-2])
    gy = (g[2:, :-2] + 2 * g[2:, 1:-1] + g[2:, 2:]) - (g[:-2, :-2] + 2 * g[:-2, 1:-1] + g[:-2, 2:])
    return np.hypot(gx, gy)


def bg_mask(im, tol=28):
    """alpha for a plain background, flood-filled from the borders"""
    a = np.asarray(im.convert('RGB')).astype(int); H, W, _ = a.shape
    edge = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]); bg = np.median(edge, 0)
    close = (np.abs(a - bg).sum(-1) < tol * 3)
    seed = Image.fromarray((close * 255).astype(np.uint8)); fill = seed.copy()
    for x, y in [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)]:
        if close[y, x]: ImageDraw.floodfill(fill, (x, y), 128)
    m = np.asarray(fill) != 128
    return Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.2))


def outline(im, line, thresh=0.22):
    g = np.asarray(im.convert('L').filter(ImageFilter.GaussianBlur(1.6))).astype(float) / 255
    e = sobel(g); e = e / (np.percentile(e, 99.5) + 1e-6)
    m = Image.fromarray(((e > thresh) * 255).astype(np.uint8))
    m = m.filter(ImageFilter.MaxFilter(max(3, line // 2 * 2 + 1))).filter(ImageFilter.GaussianBlur(line / 5))
    return m.point(lambda v: 255 if v > 110 else 0).filter(ImageFilter.GaussianBlur(0.8))


def wobble(m, amp=1.6, seed=4):
    """hand-drawn wobble: tiny smooth displacement of the line layer"""
    a = np.asarray(m); H, W = a.shape; r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W]
    ph = r.uniform(0, 6.3, 4)
    dx = amp * (np.sin(yy / 37 + ph[0]) + 0.5 * np.sin(yy / 13 + ph[1]))
    dy = amp * (np.sin(xx / 41 + ph[2]) + 0.5 * np.sin(xx / 17 + ph[3]))
    xs = np.clip((xx + dx).astype(int), 0, W - 1); ys = np.clip((yy + dy).astype(int), 0, H - 1)
    return Image.fromarray(a[ys, xs])


def flat(im, k, palette, paper_rgb=(242, 230, 218)):
    sm = im.convert('RGB').filter(ImageFilter.MedianFilter(7)).filter(ImageFilter.MedianFilter(5))
    a = np.asarray(sm).astype(float); px = a.reshape(-1, 3)
    c = kmeans(px[:: max(1, len(px) // 20000)], k)
    lab = ((px[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
    if palette:   # explicit look palette: snap each cluster to its nearest palette ink, lightly blended
        P = np.array([hex2rgb(h) for h in palette], float)
        c = 0.7 * P[((c[:, None, :] - P[None]) ** 2).sum(-1).argmin(1)] + 0.3 * c
    else:         # default: pastelise the real colours (keeps what the thing looks like, softens it)
        c = 0.62 * c + 0.38 * np.array(paper_rgb, float)
    out = c[lab].reshape(a.shape).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out).filter(ImageFilter.ModeFilter(5))


def paper(W, H, rgb, seed=2):
    g = np.random.default_rng(seed).normal(0, 3.2, (H, W, 1))
    return Image.fromarray(np.clip(np.array(rgb, float)[None, None] + g, 0, 255).astype(np.uint8))


def style_film(im, line, bg):
    g = ImageOps.autocontrast(im.convert('L'), cutoff=0.5)
    W, H = g.size; pad = int(0.07 * max(W, H))
    C = Image.new('RGBA', (W + 2 * pad, H + 2 * pad), (255, 255, 255, 0))   # transparent margin: sits on any stage colour
    glow = Image.new('L', C.size, 0); ImageDraw.Draw(glow).rounded_rectangle([pad - 18, pad - 18, pad + W + 18, pad + H + 18], 46, fill=200)
    C.alpha_composite(Image.merge('RGBA', [Image.new('L', C.size, 255)] * 3 + [glow.filter(ImageFilter.GaussianBlur(22))]))
    film = Image.merge('RGBA', [g, g, g.point(lambda v: min(255, v + 6)), Image.new('L', g.size, 255)])
    m = Image.new('L', g.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, W - 1, H - 1], 36, fill=255); film.putalpha(m)
    C.alpha_composite(film, (pad, pad))
    ImageDraw.Draw(C).rounded_rectangle([pad - 4, pad - 4, pad + W + 4, pad + H + 4], 40, outline=INK + (255,), width=line)
    return C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('out')
    ap.add_argument('--style', default='kdoodle', choices=['kdoodle', 'riso', 'film', 'ink'])
    ap.add_argument('--palette', default=None); ap.add_argument('--colors', type=int, default=6)
    ap.add_argument('--line', type=int, default=7); ap.add_argument('--paper', default='#F2E6DA')
    ap.add_argument('--cutout', action='store_true'); ap.add_argument('--max', type=int, default=1400)
    ap.add_argument('--edge', type=float, default=0.22, help='edge threshold (lower = more inner detail lines)')
    a = ap.parse_args()
    im = Image.open(a.src).convert('RGB'); im.thumbnail((a.max, a.max), Image.LANCZOS)
    bg = hex2rgb(a.paper)
    if a.style == 'film':
        C = style_film(im, a.line, bg); C.save(a.out); pad = (C.width - im.width) // 2
        json.dump({'box': [pad, pad, pad + im.width, pad + im.height]}, open(a.out + '.box.json', 'w')); print(a.out); return
    alpha = bg_mask(im) if a.cutout else Image.new('L', im.size, 255)
    pal = [x for x in a.palette.split(',')] if a.palette else None
    lines = wobble(outline(im, a.line, a.edge))
    if a.cutout:   # silhouette always gets the thick outer line
        sil = alpha.point(lambda v: 255 if v > 128 else 0)
        ring = Image.fromarray(np.asarray(sil.filter(ImageFilter.MaxFilter(a.line | 1))) - np.asarray(sil.filter(ImageFilter.MinFilter(a.line | 1))))
        lines = Image.fromarray(np.maximum(np.asarray(lines), np.asarray(ring)))
    if a.style == 'ink':
        fill = paper(*im.size, bg)
    elif a.style == 'riso':
        P = [hex2rgb(x) for x in (pal or ['#2B4C9B', '#F2637E'])][:2]
        g = np.asarray(ImageOps.autocontrast(im.convert('L'))).astype(float) / 255
        r = np.random.default_rng(1).random(g.shape)
        t1 = (r > g).astype(float)[..., None]; t2 = (r * 1.15 > np.roll(g, 3, 1)).astype(float)[..., None] * 0.45
        base = np.array(bg, float)[None, None]
        out = base * (1 - t1 * 0.85) + np.array(P[0])[None, None] * t1 * 0.85
        out = out * (1 - t2) + np.array(P[1])[None, None] * t2
        fill = Image.fromarray(out.clip(0, 255).astype(np.uint8))
    else:
        fill = flat(im, a.colors, pal, bg)
    fr = fill.convert('RGBA')
    fr.alpha_composite(Image.merge('RGBA', [Image.new('L', im.size, c) for c in INK] + [lines]))
    if a.cutout:
        fr.putalpha(Image.fromarray(np.maximum(np.asarray(alpha), np.asarray(lines))))
    else:
        bgp = paper(*im.size, bg).convert('RGBA'); bgp.alpha_composite(fr); fr = bgp
    if os.path.exists(a.out + '.box.json'): os.remove(a.out + '.box.json')   # stale film box from an earlier run
    fr.save(a.out); print(a.out)


if __name__ == '__main__':
    main()
