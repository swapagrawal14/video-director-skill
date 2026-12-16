import os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
import flathand as FH


def _ink(im): return (np.asarray(im)[..., 3] > 0).sum()


def test_type_label_types_on_then_deletes():
    a, b = FH.type_label('Fluoride toothpaste', 0.1, t_out=3), FH.type_label('Fluoride toothpaste', 2.0, t_out=3)
    assert a.size == b.size, 'fixed size'
    assert _ink(a) < _ink(b), 'more letters later'
    c = FH.type_label('Fluoride toothpaste', 3.3, t_out=3)
    assert _ink(c) < _ink(b), 'deletes letter by letter after t_out'
    assert _ink(FH.type_label('Hi', 10, t_out=3)) == 0 and _ink(FH.type_label('Hi', -1)) == 0


def test_badge_pops_with_overshoot_and_ring_sweeps():
    sizes = [_ink(FH.badge('2 MIN', t)) for t in (0.05, 0.2, 0.5)]
    assert sizes[0] < sizes[2] and sizes[1] > sizes[2], 'grows, overshoots, settles'
    assert _ink(FH.badge('2', 1, ring=0.9)) > _ink(FH.badge('2', 1, ring=0.1))
    assert FH.badge('2', 1, kind='pill').mode == 'RGBA'


def test_slide_in_overshoots_then_settles():
    ys = [FH.slide_in(t, 0, 0.5, dist=900)[1] for t in np.linspace(0, 0.6, 30)]
    assert ys[0] == 900 and min(ys) < 0 and ys[-1] == 0
    assert FH.slide_in(0.0, 0, frm='left')[0] < 0


def test_ribbon_grows_along_its_path():
    def painted(g):
        fr = np.zeros((200, 400, 3), np.float32); FH.ribbon(fr, [(20, 100), (380, 100)], width=20, color='#FFFFFF', grow=g)
        return (fr.max(-1) > 128).sum()
    assert painted(0) == 0 and 0 < painted(0.3) < painted(1.0)


def test_scroll_moves_page_with_overshoot():
    S = FH.Scroll([(0, 0), (1.0, -500)], dur=0.5)
    assert S.at(0.5) == 0 and S.at(2) == -500
    assert min(S.at(1 + i / 50) for i in range(26)) < -500, 'overshoot past the stop'


def test_squash_pop_and_pastel_bg():
    assert FH.squash_pop(0.0, 1.0) == (1.0, 1.0)
    sx, sy = FH.squash_pop(1.05, 1.0); assert sx != 1 and abs((sx - 1) + (sy - 1)) < 1e-9
    bg = FH.pastel_bg(100, 200, '#CFE9DF', '#BFE0D4', blob=(50, 100, 30), blob_color='#FFFFFF')
    assert bg.shape == (200, 100, 3) and bg[100, 50].mean() > bg[5, 5].mean()
