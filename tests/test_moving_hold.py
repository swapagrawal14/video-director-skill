import json, os, sys
from PIL import Image
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'motion2d'))
import flipbook as fb


def test_long_hold_gets_moving_hold(tmp_path):
    shot = str(tmp_path); os.makedirs(tmp_path / 'clean')
    frames = [{'i': 0, 'label': 'rest', 'hold': 60, 'file': 'raw/00_rest.png'}, {'i': 1, 'label': 'wave', 'hold': 6, 'file': 'raw/01_wave.png'}]
    json.dump({'frames': frames, 'character': 'boy'}, open(tmp_path / 'flipbook.json', 'w'))
    assert fb.moving_holds(shot) == ['rest']
    for n, c in (('00_rest', 50), ('01_wave', 120), ('00_rest_mh', 90)):
        Image.new('RGBA', (40, 60), (c, c, c, 255)).save(tmp_path / 'clean' / f'{n}.png')
    f = fb.Flipbook(shot)
    ids = [f.drawing_id(k / 24) for k in range(60)]
    run, longest = 1, 1
    for a, b in zip(ids, ids[1:]):
        run = run + 1 if a == b else 1; longest = max(longest, run)
    assert longest / 24 <= 1.5 and any(i.endswith(':mh') for i in ids)
