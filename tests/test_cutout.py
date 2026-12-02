import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
from cutout import Rig, Act, split_parts


def _box(p, w, h, col):
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0)); ImageDraw.Draw(im).rectangle([0, 0, w - 1, h - 1], fill=col); im.save(p)


def _rig(tmp):
    _box(tmp / 'torso.png', 80, 160, (40, 90, 200, 255)); _box(tmp / 'arm.png', 20, 90, (220, 60, 40, 255))
    _box(tmp / 'm_rest.png', 20, 6, (0, 0, 0, 255)); _box(tmp / 'm_A.png', 20, 16, (0, 0, 0, 255))
    spec = {'size': [300, 300], 'root': 'torso', 'at': [150, 280],
            'parts': {'torso': {'img': 'torso.png', 'pivot': [40, 160]},
                      'arm': {'img': 'arm.png', 'pivot': [10, 5], 'parent': 'torso', 'at': [75, 10], 'z': 2},
                      'mouth': {'swap': {'rest': 'm_rest.png', 'A': 'm_A.png'}, 'pivot': [10, 3], 'parent': 'torso', 'at': [40, 30], 'z': 3}},
            'poses': {'rest': {}, 'point': {'arm': {'rot': -90}}}}
    json.dump(spec, open(tmp / 'rig.json', 'w')); return Rig.load(str(tmp / 'rig.json'))


def test_pose_to_pose_moves_the_arm_with_antic_and_overshoot(tmp_path):
    rig = _rig(tmp_path); act = Act(rig, [(0, 'rest'), (1.0, 'point')], blink=False, lag=0)
    rots = [act.at(1.0 + k / 12)['arm']['rot'] for k in range(12)]
    assert max(rots) > 0, 'anticipation: arm first moves the other way'
    assert min(rots) < -90, 'overshoot past the key pose'
    assert abs(act.at(3.0)['arm']['rot'] + 90) < 1e-6, 'settles on the pose'
    a = np.asarray(rig.draw(act.at(0.5))); b = np.asarray(rig.draw(act.at(3.0)))
    assert (np.abs(a.astype(int) - b.astype(int)).sum(-1) > 30).mean() > 0.01, 'the picture changes, not just a camera move'


def test_swap_lipsync_and_log_name_changes(tmp_path):
    rig = _rig(tmp_path); act = Act(rig, [(0, 'rest')], visemes=lambda t: 'A' if int(t * 12) % 4 < 2 else 'rest', blink=False)
    n1, n2 = rig.log_name(act.at(0)), rig.log_name(act.at(2 / 12))
    assert act.at(0)['mouth']['swap'] == 'A' and n1 != n2


def test_split_parts_keeps_registration(tmp_path):
    im = Image.new('RGBA', (200, 200), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([60, 40, 140, 190], fill=(30, 30, 200, 255)); d.rectangle([140, 50, 180, 150], fill=(200, 30, 30, 255))
    im.save(tmp_path / 'full.png')
    P = split_parts(str(tmp_path / 'full.png'), {'body': [[55, 35], [145, 35], [145, 195], [55, 195]],
                                                 'arm': [[138, 45], [185, 45], [185, 155], [138, 155]]}, str(tmp_path / 'parts'))
    assert Image.open(P['arm']).size == (200, 200)
    assert np.asarray(Image.open(P['body']))[100, 141, 3] > 0, 'body filled under the arm, no hole when it rotates'
