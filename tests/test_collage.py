import os, sys
import numpy as np
from PIL import Image, ImageDraw
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
import collage as C
import textures as tx
from comp import put


def _blob(w=200, h=120):
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); ImageDraw.Draw(im).ellipse([10, 10, w - 10, h - 10], fill=(200, 40, 40, 255)); return im


def test_paper_cutout_adds_a_torn_border_around_the_subject():
    src = _blob(); out = np.asarray(C.paper_cutout(src, border=16, seed=1))
    assert out.shape[0] > src.height and out.shape[1] > src.width, 'padded for the border'
    opaque = (out[..., 3] > 128).sum(); subject = (np.asarray(src)[..., 3] > 128).sum()
    assert opaque > subject * 1.15, 'paper border grows the silhouette'
    a, b = np.asarray(C.paper_cutout(src, seed=1)), np.asarray(C.paper_cutout(src, seed=2))
    assert (a[..., 3] != b[..., 3]).any(), 'torn edge depends on the seed (every cut-out tears differently)'


def test_kinetic_presets_settle_and_move_before_settling():
    fr0 = np.full((600, 600, 3), 200.0, np.float32)
    for p in C.KINETIC:
        k = C.Kinetic('AB CD', p, t0=0.0, size=80)
        a = fr0.copy(); k.draw(a, k.settle + 0.5, 300, 300)
        b = fr0.copy(); k.draw(b, k.settle + 1.0, 300, 300)
        assert np.abs(a - b).max() < 1e-3, f'{p}: static once settled'
        assert np.abs(a - fr0).max() > 10, f'{p}: draws something'
        if p != 'type':
            m = fr0.copy(); k.draw(m, k.dur * 0.3, 300, 300)
            assert np.abs(m - a).mean() > 0.05, f'{p}: entrance differs from the settled layout'
    try: C.Kinetic('X', 'nope'); assert False
    except ValueError: pass


def test_kinetic_max_w_keeps_wide_type_inside_the_frame():
    k = C.Kinetic('TOOTHBRUSH', 'drop', t0=0, size=260, max_w=600)
    assert max(L['w'] for L in k.lines) * k.fit <= 600 + 1
    fr = np.zeros((400, 800, 3), np.float32); k.draw(fr, k.settle + 1, 400, 200)
    cols = np.nonzero(fr.max((0, 2)) > 20)[0]
    assert cols.min() > 40 and cols.max() < 760, 'settled line clear of both edges'


def test_label_bar_wipes_then_types():
    early = np.asarray(C.label_bar('ADA says', 0.05))[..., 3]
    full = np.asarray(C.label_bar('ADA says', 3.0))[..., 3]
    assert early.shape == full.shape, 'fixed size, paste by centre'
    assert (early > 0).mean() < (full > 0).mean()


def test_win98_popup_types_body_and_presses_ok():
    pop = C.Win98Popup('ADA.exe', 'Replace every 3-4 months.', press_t=2.0)
    a, b = np.asarray(pop.at(0.2)), np.asarray(pop.at(1.5))
    assert a.shape == b.shape and np.abs(a.astype(int) - b.astype(int)).sum() > 0, 'more letters typed later'
    c = np.asarray(pop.at(2.05))
    assert np.abs(c.astype(int) - np.asarray(pop.at(1.9)).astype(int)).sum() > 0, 'OK button presses'
    assert C.Win98Popup.pop_scale(0) < 1 < C.Win98Popup.pop_scale(1.5 / 24) and C.Win98Popup.pop_scale(1) == 1


def test_counter_and_icons_are_raster():
    im = C.counter_box(' 42', 'DAYS', 120)
    assert im.mode == 'RGBA' and im.width > 120
    for k in ('heart', 'comment', 'share', 'play', 'bell', 'eye', 'bookmark'):
        assert C.icon(k, 64).size == (64, 64)


def test_stutter_burst_then_new_shot():
    seq = [C.stutter(1.0 + f / 24, 1.0) for f in range(10)]
    assert C.stutter(0.99, 1.0) == 'A' and 'flash' in seq and seq[-1] == 'B'


def test_breathe_pushes_in_and_finish_adds_grain():
    W, H = 320, 480
    fr = np.asarray(tx.grid_paper(W, H, seed=1), np.float32)
    a, b = C.breathe(fr, 0, 2), C.breathe(fr, 2, 2, zoom=0.1)
    assert a.shape == b.shape and np.abs(a - b).mean() > 1, 'push-in changes the framing over the shot'
    F = C.AnalogFinish(W, H)
    o1, o2 = F(fr.copy(), 0.0), F(fr.copy(), 1 / 24)
    assert o1.dtype == np.uint8 and o1.shape == (H, W, 3)
    assert np.abs(o1.astype(int) - o2.astype(int)).mean() > 0.5, 'grain / weave live per frame'


def test_textures_are_seeded_and_procedural():
    a, b = np.asarray(tx.paper(64, 64, '#C8643C', seed=3)), np.asarray(tx.paper(64, 64, '#C8643C', seed=3))
    assert (a == b).all()
    assert (np.asarray(tx.paper(64, 64, '#C8643C', seed=4)) != a).any()
    for f in (tx.grid_paper(64, 64), tx.ruled_paper(64, 64), tx.sky(64, 64)): assert np.asarray(f).shape[:2] == (64, 64)
