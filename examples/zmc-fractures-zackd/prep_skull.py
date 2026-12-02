import numpy as np, json
from PIL import Image, ImageFilter, ImageDraw
def L(f, size=None):
    im = Image.open(f).convert('RGB')
    if size and im.size != size: im = im.resize(size, Image.LANCZOS)
    return np.asarray(im).astype(np.float32)
def red(a): return (a[..., 0] - np.maximum(a[..., 1], a[..., 2]) > 45)
def build(files, out):
    A = [L(f, (1280, 1280)) for f in files]; R = [red(a) for a in A]
    base = A[0].copy(); taken = R[0].copy()
    for a, r in zip(A[1:], R[1:]):
        use = taken & ~r; base[use] = a[use]; taken = taken & r
    masks = [np.asarray(Image.fromarray((r * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) for r in R]
    Image.fromarray(base.astype(np.uint8)).save(out + '.png')
    for f, m in zip(files, masks): Image.fromarray(m).save(out + '_mask_' + f.split('raw_')[1].split('.')[0] + '.png')
    return base
build(['refs/raw_a_zpmax.png', 'refs/raw_a_zpfront.png', 'refs/raw_a_zptemp.png'], 'film/skullF')
build(['refs/raw_l_zptemp.png', 'refs/raw_l_coronoid.png', 'refs/raw_l_zpmax.png'], 'film/skullL')
