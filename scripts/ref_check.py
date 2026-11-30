#!/usr/bin/env python3
"""ref_check.py - shape-fidelity gate: is the styled graphic still the real thing?

Correlates the edge structure of the real reference and the art-styled version (or an AI-edited redraw)
after resizing to the same box. Prints r (edge-map correlation) and writes a
side-by-side + overlay sheet to LOOK at. Exit 1 below --min (default 0.5).
A redraw that changed the instrument's shape, the number of plate holes, or the radiograph's anatomy scores
low; a faithful restyle scores high (outline-from-edges restyles usually > 0.7).

Usage: python3 scripts/ref_check.py ref.jpg styled.png [--min 0.5] [--sheet check.jpg]
"""
import argparse, json, os, sys
import numpy as np
from PIL import Image, ImageFilter, ImageChops


def edgemap(im, S=384):
    im = im.convert('RGBA'); bg = Image.new('RGBA', im.size, (255, 255, 255, 255)); bg.alpha_composite(im)
    g = np.asarray(bg.convert('L').resize((S, S), Image.LANCZOS).filter(ImageFilter.GaussianBlur(2.5))).astype(float)
    e = np.hypot(np.gradient(g, axis=1), np.gradient(g, axis=0))
    e = np.asarray(Image.fromarray((e / (e.max() + 1e-9) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3))).astype(float)
    return e


def corr(A, B):
    A = A - A.mean(); B = B - B.mean()
    return float((A * B).sum() / np.sqrt((A * A).sum() * (B * B).sum() + 1e-9))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('ref'); ap.add_argument('styled')
    ap.add_argument('--min', type=float, default=0.5)
    ap.add_argument('--sheet', default=None); a = ap.parse_args()
    A = Image.open(a.ref); B = Image.open(a.styled)
    box = a.styled + '.box.json'          # ref_restyle --style film pads a frame; compare only the film area
    if os.path.exists(box): B = B.crop(tuple(json.load(open(box))['box']))
    ea, eb = edgemap(A), edgemap(B)
    f = corr(ea, eb)
    sh = a.sheet or a.styled.rsplit('.', 1)[0] + '_check.jpg'
    H = 512; ra = A.convert('RGB'); ra = ra.resize((int(H * ra.width / ra.height), H))
    rb = Image.new('RGB', B.size, 'white'); rb.paste(B.convert('RGBA'), mask=B.convert('RGBA').getchannel('A')); rb = rb.resize(ra.size)
    ma, mb = ea > np.percentile(ea, 88), eb > np.percentile(eb, 88)
    ov = np.zeros((ma.shape[0], ma.shape[1], 3), np.uint8) + 255; ov[ma] = (40, 120, 255); ov[mb] = (255, 60, 60); ov[ma & mb] = (20, 20, 20)
    ov = Image.fromarray(ov).resize(ra.size)
    S = Image.new('RGB', (ra.width * 3 + 20, H), 'white'); S.paste(ra, (0, 0)); S.paste(rb, (ra.width + 10, 0)); S.paste(ov, (2 * ra.width + 20, 0)); S.save(sh, quality=88)
    print(f'edge fidelity r={f:.2f} (edge-map correlation; same thing restyled ~0.6-0.9, a different image ~0); sheet {sh}')
    if f < a.min:
        print(f'FAIL: styled graphic drifted from the real reference (< {a.min}). Restyle from the ref (ref_restyle.py) or redo the edit with the ref as first image.')
        sys.exit(1)
    print('REF CHECK PASSED')


if __name__ == '__main__':
    main()
