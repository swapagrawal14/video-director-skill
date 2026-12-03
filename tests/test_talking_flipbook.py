import json, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'motion2d'))
import flipbook as fb
from acting import Face


def test_mouth_follows_drawn_head(tmp_path):
    shot = str(tmp_path); os.makedirs(tmp_path / 'clean'); frames = []
    for i, dx in enumerate((0, 30, -25)):
        im = Image.new('RGBA', (400, 500), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.ellipse((120 + dx, 60, 280 + dx, 220), fill=(240, 190, 150, 255), outline=(0, 0, 0, 255), width=4)
        d.ellipse((165 + dx, 110, 180 + dx, 130), fill=(0, 0, 0, 255)); d.ellipse((220 + dx, 110, 235 + dx, 130), fill=(0, 0, 0, 255))
        d.arc((175 + dx, 150, 225 + dx, 190), 20, 160, fill=(0, 0, 0, 255), width=4)
        d.rectangle((170 + dx, 220, 230 + dx, 480), fill=(30, 40, 120, 255))
        im.save(tmp_path / 'clean' / f'{i:02d}_p{i}.png'); frames.append({'i': i, 'label': f'p{i}', 'hold': 6, 'file': f'raw/{i:02d}_p{i}.png'})
    json.dump({'frames': frames}, open(tmp_path / 'flipbook.json', 'w'))
    r = fb.face_anchors(shot, (200, 170), box=90, search=80)
    xs = [row['mouth'][0] for row in r['drawings']]
    assert abs(xs[1] - 230) <= 3 and abs(xs[2] - 175) <= 3, xs
    m = {v: Image.new('RGBA', (30, 16), (200, 0, 0, 255)) for v in ('rest', 'a', 'e', 'o', 'm', 'f')}
    t = fb.TalkingFlipbook(shot, Face(m))
    assert t.at(7 / 24).getpixel((230, 170))[:3] == (200, 0, 0)
