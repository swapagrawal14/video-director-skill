import os as _os
REPO = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '..', '..'))
"""Host pose pack -> clean RGBA cut-outs, registered head offsets, and lip-sync / blink patches of THIS face."""
import sys, json, numpy as np
sys.path.insert(0, REPO + '/scripts')
from PIL import Image, ImageFilter, ImageDraw
from ref_restyle import bg_mask
P = ['host_master', 'host_point_mid', 'host_point', 'host_open_mid', 'host_open', 'host_thumbs_mid', 'host_thumbs', 'host_warn_mid', 'host_warn']
F = ['host_mouth_a', 'host_mouth_e', 'host_mouth_o', 'host_blink']
def clean(n):
    im = Image.open(f'img/zmc_{n}.png').convert('RGBA'); a = np.asarray(im).astype(np.float32)
    if (a[..., 3] < 10).mean() < 0.05:          # came back on white: key it
        m = bg_mask(im.convert('RGB'), tol=18); a[..., 3] = np.asarray(m)
    al = Image.fromarray(a[..., 3].astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
    a[..., 3] = np.asarray(al)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]; lim = np.maximum(r, b) + 6
    a[..., 1] = np.where(g > lim, lim, g)          # despill green fringe (no green in the costume)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
C = {n: clean(n) for n in P + F}
for n, im in C.items(): im.save(f'cut/{n}.png')
def gray(im, box):
    bg = Image.new('RGBA', im.size, (128, 128, 128, 255)); bg.alpha_composite(im)
    return np.asarray(bg.convert('L').crop(box)).astype(np.float32)
BOX = (280, 200, 500, 440)
ref = gray(C['host_master'], BOX)
def shift_of(im, R=24):
    best = (1e18, 0, 0)
    for dy in range(-R, R + 1, 2):
        for dx in range(-R, R + 1, 2):
            g = gray(im, (BOX[0] + dx, BOX[1] + dy, BOX[2] + dx, BOX[3] + dy)); e = ((g - ref) ** 2).mean()
            if e < best[0]: best = (e, dx, dy)
    e, dx0, dy0 = best
    for dy in range(dy0 - 1, dy0 + 2):
        for dx in range(dx0 - 1, dx0 + 2):
            g = gray(im, (BOX[0] + dx, BOX[1] + dy, BOX[2] + dx, BOX[3] + dy)); e2 = ((g - ref) ** 2).mean()
            if e2 < best[0]: best = (e2, dx, dy)
    return best
OFF = {}
for n in P + F:
    e, dx, dy = shift_of(C[n]); OFF[n] = [dx, dy, round(float(e), 1)]; print(n, dx, dy, round(e, 1))
# patches (in master coordinates): mouth region and eye region, feathered
def patch(n, box, ell):
    dx, dy, _ = OFF[n]; im = C[n].crop((box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy))
    w, h = im.size; m = Image.new('L', (w, h), 0); ImageDraw.Draw(m).ellipse(ell, fill=255); m = m.filter(ImageFilter.GaussianBlur(7))
    a = np.minimum(np.asarray(im.getchannel('A')), np.asarray(m)); im.putalpha(Image.fromarray(a)); return im
MB = (322, 418, 452, 530); EB = (296, 318, 488, 388)
for v, n in (('a', 'host_mouth_a'), ('e', 'host_mouth_e'), ('o', 'host_mouth_o')):
    patch(n, MB, (8, 10, 122, 106)).save(f'cut/mouth_{v}.png')
patch('host_master', MB, (8, 10, 122, 106)).save('cut/mouth_m.png')
patch('host_blink', EB, (6, 6, 186, 64)).save('cut/eyes_closed.png')
json.dump({'off': OFF, 'mouth_box': MB, 'eye_box': EB}, open('cut/host_reg.json', 'w'), indent=1)
