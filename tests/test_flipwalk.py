import json, os, sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'motion2d'))
import flipbook as fb


def _shot(tmp):
    """synthetic in-place walk facing left: torso fixed, planted shoe slides back 40 px per drawing."""
    labels = ['contactR', 'downR', 'passR', 'upR', 'contactL', 'downL', 'passL', 'upL']
    os.makedirs(tmp / 'clean')
    frames = []
    for i, lab in enumerate(labels):
        im = Image.new('RGBA', (400, 500), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rectangle((170, 60, 230, 380), fill=(30, 40, 120, 255))
        k = i % 4
        a = 120 + 40 * k                      # stance shoe drifts back (+x)
        d.rectangle((a - 25, 460, a + 25, 490), fill=(220, 30, 30, 255))
        if k == 0:
            d.rectangle((280 - 25, 460, 280 + 25, 490), fill=(220, 30, 30, 255))   # rear shoe at contact
        im.save(tmp / 'clean' / f'{i:02d}_{lab}.png')
        frames.append({'i': i, 'label': lab, 'hold': 2, 'file': f'raw/{i:02d}_{lab}.png'})
    json.dump({'frames': frames, 'loop': True}, open(tmp / 'flipbook.json', 'w'))
    return str(tmp)


def test_stride_cancels_planted_foot(tmp_path):
    shot = _shot(tmp_path)
    st = fb.stride_chart(shot, 'left')
    assert all(abs(v - 40) < 3 for v in st['travel_per_drawing'][:3]), st
    w = fb.FlipWalk(shot)
    # planted shoe world x across the first three drawings stays put
    xs = []
    for i in range(3):
        im, dx, dy = w.at(i * 2 / 24)
        shoes = fb._feet(np.asarray(im)[..., 3])
        xs.append(min(shoes)[0] + dx)
    assert max(xs) - min(xs) < 3, xs
