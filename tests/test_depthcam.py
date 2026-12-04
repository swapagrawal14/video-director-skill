import os, sys
import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'motion2d'))
from depthcam import DepthCam, MOVES, depth_heuristic, load_depth, move_pose  # noqa: E402

W, H = 64, 96


def _set():
    rng = np.random.default_rng(0)
    a = rng.integers(0, 255, (120, 90, 3), np.uint8)
    a[70:110, 30:60] = (200, 40, 40)                       # a near-ish prop
    return Image.fromarray(a)


@pytest.fixture(scope='module')
def cam():
    return DepthCam(_set(), depth='heuristic', size=(W, H))


def test_heuristic_depth_range_and_gradient():
    d = depth_heuristic(np.zeros((50, 40, 3), np.uint8))
    assert d.shape == (50, 40) and d.dtype == np.float32
    assert 0.0 <= d.min() and d.max() <= 1.0
    assert d[-1].mean() > d[0].mean()                     # floor (bottom) is nearer than the top


def test_auto_without_model_falls_back(tmp_path):
    rgb = np.zeros((20, 16, 3), np.uint8)
    d, src = load_depth('auto', rgb, model_path=str(tmp_path / 'missing.onnx'))
    assert src == 'heuristic' and d.shape == (20, 16)
    with pytest.raises(RuntimeError):
        load_depth('onnx', rgb, model_path=str(tmp_path / 'missing.onnx'))


def test_array_depth_resized():
    d, src = load_depth(np.full((5, 5), 255, np.uint8), np.zeros((20, 16, 3), np.uint8))
    assert src == 'array' and d.shape == (20, 16) and abs(d.max() - 1.0) < 1e-6


def test_uses_heuristic(cam):
    assert cam.depth_source == 'heuristic'


@pytest.mark.parametrize('move', MOVES)
def test_each_move_shape_and_deterministic(cam, move):
    a = cam.frame(1.0, move=move, dur=2.0)
    b = cam.frame(1.0, move=move, dur=2.0)
    assert a.size == (W, H) and a.mode == 'RGB'
    assert np.array_equal(np.asarray(a), np.asarray(b))


def test_combined_moves_and_per_move_params(cam):
    im = cam.frame(1.5, move=['crane_down', 'dolly_in'], dur=2.0, dolly_in={'amount': 0.4})
    assert im.size == (W, H)


def test_dolly_changes_picture(cam):
    a = np.asarray(cam.frame(0.0, move='dolly_in', dur=2.0)).astype(int)
    b = np.asarray(cam.frame(2.0, move='dolly_in', dur=2.0)).astype(int)
    assert np.abs(a - b).mean() > 1.0


def test_render_mask(cam):
    im, mask = cam.render(tz=0.3, return_mask=True)
    assert im.size == (W, H) and mask.shape == (H, W)


def test_unknown_move_raises():
    with pytest.raises(ValueError):
        move_pose('barrel_roll', 0.5)
