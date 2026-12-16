import os, sys
import numpy as np
import pytest
from PIL import Image, ImageDraw
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
from handrig import HandRig, HandTrack, verbs, extend_arm, _edge_band


def _hand(w=300, h=200, arm=40, fist=90, col=(230, 150, 110, 255), arm_y=100):
    """forearm running off the right edge + a round 'hand' on the left"""
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([100, arm_y - arm // 2, w - 1, arm_y + arm // 2 - 1], fill=col)
    d.ellipse([100 - fist // 2, arm_y - fist // 2, 100 + fist // 2, arm_y + fist // 2], fill=col)
    return im


def test_edge_band_finds_the_forearm_and_rejects_a_floating_hand():
    lo, hi = _edge_band(np.asarray(_hand()), 'right')
    assert (lo, hi) == (80, 120)
    with pytest.raises(ValueError): _edge_band(np.asarray(_hand()), 'left')


def test_extend_arm_continues_the_forearm_off_the_edge():
    a = np.asarray(_hand()); b = extend_arm(a, 'right', 500)
    assert b.shape[1] == a.shape[1] + 500
    assert b[100, -1, 3] == 255 and b[10, -1, 3] == 0, 'only the arm band is extended'
    assert abs(int(b[100, -1, 0]) - 230) <= 2, 'arm colour, not darkened by transparent pixels'


def test_rig_registers_poses_to_one_arm_thickness_and_grip():
    rig = HandRig({'open': _hand(arm=40), 'fist': _hand(w=450, h=300, arm=60, fist=135, arm_y=150)}, edge='right',
                  grip={'open': (100, 100), 'fist': (100 * 1.5, 150)}, extend=300)
    assert abs(rig.k['fist'] - 40 / 60) < 1e-6, 'bigger drawing scaled so the arm is as thick as the master'
    assert rig.im['open'].size == rig.im['fist'].size and rig.grip['open'] == rig.grip['fist'], 'common canvas, same grip pixel'
    vx, vy = rig.reach_vec('open'); assert vx > 0 and abs(vy) < 2, 'arm runs right from the grip'


def test_track_eases_swaps_and_overshoots():
    rig = HandRig({'a': _hand(), 'b': _hand(col=(120, 160, 230, 255))}, edge='right')
    keys = verbs.enter('a', (900, 300), (400, 300), t0=0.0, dur=0.45) + verbs.press('b', (400, 300), t0=0.6)
    tr = HandTrack(rig, keys)
    xs = [tr.state(t)[1] for t in np.linspace(0, 0.6, 40)]
    assert xs[0] >= 899 and min(xs) < 400 - 1, 'overshoots the landing spot'
    names = {tr.drawing_at(t) for t in np.linspace(0, 1.5, 60)}
    assert {'a', 'b'} <= names, 'drawing swaps on its key'
    fr = np.zeros((600, 1000, 3), np.float32); tr.draw(fr, 1.0)
    assert fr[:, 990:].max() > 50, 'arm reaches the frame edge'


@pytest.mark.parametrize('verb', ['circles', 'saw', 'squeeze', 'tap', 'point', 'pour', 'crack'])
def test_verbs_give_several_keys(verb):
    if verb == 'circles': k = verbs.circles(['a', 'b'], (400, 300), 30, 0, 1.2)
    elif verb == 'saw': k = verbs.saw(['a', 'b'], (400, 300), 0, 40, 0)
    elif verb == 'squeeze': k = verbs.squeeze('a', 'b', (400, 300), 0)
    elif verb == 'tap': k = verbs.tap('a', (400, 300), 0)
    elif verb == 'point': k = verbs.point('a', (400, 300), 0)
    elif verb == 'pour': k = verbs.pour('a', (400, 300), 0)
    else: k = verbs.crack('a', (400, 300), 0)
    assert len(k) >= 3 and all({'t', 'd', 'x', 'y'} <= set(x) for x in k)
    ts = [x['t'] for x in k]; assert ts == sorted(ts)
