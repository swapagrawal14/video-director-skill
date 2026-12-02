import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'motion2d'))
import flipbook as fbm


def _draw(path, arm_angle, h=600, shift=0, colour=(30, 40, 120)):
    im = Image.new('RGB', (800, 800), (0, 255, 0)); d = ImageDraw.Draw(im)
    x = 400 + shift
    d.rectangle([x - 60, 800 - h, x + 60, 760], fill=colour)          # body
    d.ellipse([x - 50, 800 - h - 90, x + 50, 800 - h + 10], fill=(240, 190, 150))
    ex = x + 60 + int(120 * np.cos(np.radians(arm_angle))); ey = 800 - h + 60 - int(120 * np.sin(np.radians(arm_angle)))
    d.line([x + 60, 800 - h + 60, ex, ey], fill=(240, 190, 150), width=22)
    im.save(path)


def test_plan_check_play(tmp_path):
    shot = str(tmp_path / 'wave')
    doc = fbm.plan('test boy', 'wave', shot)
    assert len(doc['frames']) >= 8 and all('Same character as the reference' in f['prompt'] for f in doc['frames'])
    _draw(os.path.join(shot, 'model.png'), -60)
    for k, f in enumerate(doc['frames']):
        _draw(os.path.join(shot, f['file']), -60 + k * 12, shift=(k % 3) * 25)   # drawn off-centre on purpose
    r = fbm.check(shot)
    assert r['pass'], r['regen']
    feet = []
    for f in doc['frames']:
        b = fbm.bbox(Image.open(os.path.join(shot, 'clean', os.path.basename(f['file']))))
        feet.append(b[3])
    assert max(feet) - min(feet) <= 2                                  # registered on one baseline
    fb = fbm.Flipbook(shot)
    ids = {fb.drawing_id(t / 24) for t in range(int(fb.duration * 24))}
    assert len(ids) == len(doc['frames'])


def test_check_flags_drift(tmp_path):
    shot = str(tmp_path / 'jump')
    doc = fbm.plan('test boy', 'wave', shot)
    _draw(os.path.join(shot, 'model.png'), -60)
    for k, f in enumerate(doc['frames']):
        col = (200, 30, 30) if k == 5 else (30, 40, 120)               # frame 5 changed outfit colour
        _draw(os.path.join(shot, f['file']), -60 + k * 10, colour=col)
    r = fbm.check(shot)
    assert not r['pass'] and any(x['i'] == 5 for x in r['regen'])


def test_anim_plan_reads_flipbook(tmp_path):
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
    import anim_plan
    shot = str(tmp_path / 'wave'); doc = fbm.plan('test boy', 'wave', shot)
    _draw(os.path.join(shot, 'model.png'), -60)
    for k, f in enumerate(doc['frames']):
        _draw(os.path.join(shot, f['file']), -60 + k * 12)
    plan = {'shots': [{'id': 'hi', 't': [0, 2], 'method': 'frame_by_frame', 'flipbook': 'wave', 'acting': ['waves']}]}
    json.dump(plan, open(tmp_path / 'animation_plan.json', 'w'))
    assert any('check not PASS' in e for e in anim_plan.check(str(tmp_path)))
    fbm.check(shot)
    assert anim_plan.check(str(tmp_path)) == []


def test_key_green_real_values():
    im = Image.new('RGBA', (40, 40), (13, 240, 6, 255)); im.paste((200, 30, 30, 255), (10, 10, 30, 30))
    k = np.asarray(fbm.key_green(im))
    assert k[2, 2, 3] == 0 and k[20, 20, 3] == 255
    t = Image.new('RGBA', (20, 20), (0, 0, 0, 0))                   # already-transparent input stays transparent
    assert np.asarray(fbm.key_green(t))[..., 3].max() == 0
