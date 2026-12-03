"""Drawing-hand library: natural arm length, variants per video, random-by-seed, custom PNG tip detection."""
import os, sys, json, math
import numpy as np
import pytest
from PIL import Image, ImageDraw

HD = os.path.join(os.path.dirname(__file__), '..', 'handdrawn')
sys.path.insert(0, HD)
import hd  # noqa: E402

J = {k: v for k, v in json.load(open(f'{HD}/hands/hands.json')).items() if not k.startswith('_')}


def test_library_has_skin_tones_sleeves_and_tools():
    assert {'light', 'wheatish', 'dark'} <= {v['skin'] for v in J.values()}
    assert {True, False} == {v['sleeve'] for v in J.values()}
    assert {'marker', 'pen', 'pencil', 'chalk'} <= {v['kind'] for v in J.values()}
    assert any('black' in v['tool'] for v in J.values() if v['kind'] == 'marker')
    assert any('black' not in v['tool'] for v in J.values() if v['kind'] == 'marker')     # coloured marker


@pytest.mark.parametrize('k', sorted(J))
def test_every_variant_loads_with_tip_on_tool_and_wrist_on_hand(k):
    v = J[k]; a = np.array(Image.open(f'{HD}/hands/{v["file"]}'))[..., 3]
    for key in ('tip', 'wrist'):
        x, y = map(int, map(round, v[key])); assert a[max(0, y - 6):y + 7, max(0, x - 6):x + 7].max() > 200
    assert v['arm_angle_deg'] > 0                                                   # arm leaves towards lower right
    h = hd.Hand(k); assert h.kind == k


@pytest.mark.parametrize('k', sorted(J))
@pytest.mark.parametrize('W,H', [(1280, 720), (1080, 1920), (640, 360)])
def test_natural_size_and_arm_never_longer_than_limit(k, W, H):
    h = hd.Hand(k, frame_h=H)
    assert .25 * H < h.hand_len * h.scale < .45 * H                                 # tip-to-wrist ~ a third of the frame
    assert h.reach() <= 1.76 * h.hand_len * h.scale + 1                             # forearm <= .75 hand past the wrist
    f = np.zeros((H, W, 3), np.uint8); tip = (W * .3, H * .3)
    M = h.matrix(tip, 0.0); a = __import__('cv2').warpAffine(h.img[..., 3], M, (W, H))
    ys, xs = np.nonzero(a > 8); d = np.hypot(xs - tip[0], ys - tip[1])
    ang = h.arm + math.radians(1.4 * math.sin(h.seed) + .7 * math.sin(2 * h.seed))
    s = (xs - tip[0]) * math.cos(ang) + (ys - tip[1]) * math.sin(ang)
    assert s.max() <= h.reach() + 2                                                 # nothing visible beyond the reach
    assert d.max() < .62 * max(W, H)                                                # never an arm across the board
    hh = (a[:, :] > 128).any(1).sum(); assert .15 * H < hh < .42 * H               # hand + short forearm height


def test_random_by_seed_is_deterministic_and_varies():
    picks = [hd.Hand('random', seed=s).kind for s in range(12)]
    assert picks == [hd.Hand('random', seed=s).kind for s in range(12)]
    assert len(set(picks)) >= 4
    assert all(hd.Hand('random:pen', seed=s).kind in hd.hand_ids('pen') for s in range(6))
    S = hd.load_style('whiteboard-pro')
    assert hd.hand_for(S, seed=3).kind == hd.hand_for(S, seed=3).kind
    assert len({hd.hand_for(S, seed=s).kind for s in range(10)}) > 1
    assert hd.hand_for(S, hand='pen-wheatish').kind == 'pen-wheatish'               # per-video override


def _custom_hand(tmp_path):
    """Synthetic cut-out: grey arm from the lower-right edge, a fist, a dark pen pointing up-left to (40, 50)."""
    im = Image.new('RGBA', (400, 300), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.line((400, 300, 230, 180), fill=(200, 160, 130, 255), width=70)              # forearm to the edge
    d.ellipse((150, 110, 260, 210), fill=(210, 170, 140, 255))                     # fist
    d.line((40, 50, 200, 150), fill=(20, 20, 20, 255), width=10)                   # pen
    p = tmp_path / 'my_hand.png'; im.save(p); return str(p)


def test_custom_png_tip_detection_and_override(tmp_path):
    p = _custom_hand(tmp_path)
    A = hd.hand_anchors(np.array(Image.open(p)))
    assert math.hypot(A['tip'][0] - 40, A['tip'][1] - 50) < 12
    assert 20 < A['arm_angle_deg'] < 60
    h = hd.Hand(p, frame_h=720); assert h.kind == 'my_hand.png'
    assert np.allclose(h.tip0, A['tip'], atol=1e-3)
    h2 = hd.Hand(p, tip=(45, 53)); assert tuple(h2.tip0) == (45, 53)
    S = hd.load_style('whiteboard-pro'); assert hd.hand_for(S, hand=p).kind == 'my_hand.png'
    f = np.full((360, 640, 3), 236, np.uint8); h.draw(f, (300, 100), 0.0)
    assert f[95:106, 295:306].min() < 120                                            # pen tip lands on the point


def test_unknown_hand_name_is_none_and_old_packs_have_none():
    S = hd.load_style('whiteboard-pro'); assert hd.hand_for(S, hand='no-such-hand') is None
    assert hd.hand_for(hd.load_style('swap-edu')) is None
