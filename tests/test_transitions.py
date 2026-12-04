import os, sys
import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'motion2d'))
from transitions import KINDS, DIRS, whip, Cut, match_offset, match_cut, motion_blur, zoom_blur  # noqa: E402

W, H = 63, 95                                              # odd on purpose (half-res paths)
A = np.zeros((H, W, 3), np.uint8)
B = np.full((H, W, 3), 200, np.uint8)


@pytest.mark.parametrize('kind', KINDS)
def test_whip_endpoints_are_pure_shots(kind):
    assert np.asarray(whip(A, B, 0.0, kind=kind)).mean() == 0
    assert np.asarray(whip(A, B, 1.0, kind=kind)).mean() == 200


@pytest.mark.parametrize('kind', KINDS)
def test_whip_shape_and_switch_at_half(kind):
    for u in (0.2, 0.49, 0.51, 0.8):
        im = whip(A, B, u, kind=kind)
        assert im.size == (W, H) and im.mode == 'RGB'
    assert np.asarray(whip(A, B, 0.3, kind=kind)).mean() < 100
    assert np.asarray(whip(A, B, 0.7, kind=kind)).mean() > 100


@pytest.mark.parametrize('d', list(DIRS))
def test_pan_directions(d):
    assert whip(Image.fromarray(A), Image.fromarray(B), 0.4, 'pan', d).size == (W, H)


def test_unknown_kind():
    with pytest.raises(ValueError):
        whip(A, B, 0.3, kind='spin')


def test_blurs_keep_shape():
    g = np.random.default_rng(1).integers(0, 255, (H, W, 3), np.uint8)
    assert motion_blur(g, 20, 'up').shape == g.shape
    assert zoom_blur(g, 0.3).shape == g.shape


def test_cut_is_pure_function_of_t():
    film = Cut([(0.0, lambda t: A), (1.0, lambda t: B)], kind='pan', frames=4, fps=24)
    assert np.asarray(film(0.5)).mean() == 0
    assert np.asarray(film(2.0)).mean() == 200
    m = [np.asarray(film(t)).mean() for t in (0.95, 0.99, 1.01, 1.05)]
    assert m[0] < 100 and m[-1] > 100
    assert np.array_equal(np.asarray(film(0.97)), np.asarray(film(0.97)))
    assert film.whoosh_times() == [1.0]


def test_cut_per_join_override():
    film = Cut([(0, lambda t: A), (1, lambda t: B), (2, lambda t: A)], joins=[{'kind': 'cut'}])
    assert film.joins[0]['kind'] == 'cut' and film.joins[1]['kind'] == 'pan'
    assert film(1.5).size == (W, H)


def test_match_offset_points_and_phase():
    assert match_offset(A, B, (10, 10), (20, 5)) == (-10, 5)
    g = np.zeros((64, 64, 3), np.uint8); g[20:30, 20:30] = 255
    h = np.roll(g, (4, 6), axis=(0, 1))
    dx, dy = match_offset(g, h)
    assert abs(dx + 6) < 1 and abs(dy + 4) < 1


def test_match_cut_settles_home():
    g = np.random.default_rng(2).integers(0, 255, (H, W, 3), np.uint8)
    assert np.array_equal(np.asarray(match_cut(g, 1.0, (8, -5))), g)
    assert not np.array_equal(np.asarray(match_cut(g, 0.0, (8, -5))), g)
