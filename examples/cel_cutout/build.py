"""Cel cut-out demo: one generated drawing -> cut-out rig -> pose-to-pose acting, lip-sync, blinks, jump."""
import json, math, os, subprocess, sys, wave
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter
VDS = '/workspace/work/vds'; sys.path.insert(0, VDS + '/motion2d')
from cutout import Rig, Act, split_parts
from acting import MotionLog

D = os.path.dirname(os.path.abspath(__file__)); os.chdir(D)
X0, CW = 470, 470                                   # crop of the character canvas
src = np.array(Image.open('boy.png').convert('RGBA'))[:, X0:X0 + CW].copy()
r, g, b = [src[..., i].astype(int) for i in range(3)]
green = (g > 110) & (g > r + 40) & (g > b + 40)
src[green, 3] = 0
src[700:, :, 3] = np.where((src[700:, :, 1].astype(int) > src[700:, :, 0].astype(int) + 25), 0, src[700:, :, 3])
Image.fromarray(src).save('boy_key.png')
def P(*pts): return [[x - X0, y] for x, y in pts]
masks = {   # back to front
    'body': P((470, 0), (940, 0), (940, 768), (470, 768)),
    'arm_l': P((588, 300), (634, 298), (640, 395), (614, 470), (614, 562), (556, 562), (563, 400)),
    'up_r': P((768, 298), (815, 303), (838, 398), (842, 442), (794, 446), (762, 395)),
    'fore_r': P((794, 432), (843, 430), (852, 562), (788, 562)),
    'head': P((570, 15), (840, 15), (840, 283), (570, 283)),
}
parts = split_parts('boy_key.png', masks, 'parts')
# remove the head/arms from the body plate under them is already inpainted; body keeps only non-head area
body = np.array(Image.open(parts['body']))
hm = np.zeros(body.shape[:2], np.uint8); cv2.fillPoly(hm, [np.array(masks['head'], np.int32)], 255)
body[:250, :, 3] = np.where(hm[:250] > 0, 0, body[:250, :, 3]); Image.fromarray(body).save(parts['body'])

# ---- swap drawings painted in the same cel style: mouths and eyelids (parent: head, full canvas registered)
skin = tuple(int(v) for v in src[255, 705 - X0, :3]); H = src.shape[0]
def layer(): return Image.new('RGBA', (CW, H), (0, 0, 0, 0))
MX, MY = 705 - X0, 240
def mouth(shape):
    im = layer(); d = ImageDraw.Draw(im)
    d.ellipse([MX - 34, MY - 16, MX + 34, MY + 20], fill=skin + (255,))           # cover the drawn smile
    k = (25, 15, 15, 255); red = (170, 40, 50, 255); tongue = (235, 110, 110, 255)
    if shape == 'rest': d.arc([MX - 24, MY - 22, MX + 24, MY + 6], 20, 160, fill=k, width=4)
    elif shape == 'M': d.line([MX - 16, MY, MX + 16, MY], fill=k, width=4)
    elif shape == 'E':
        d.chord([MX - 22, MY - 6, MX + 22, MY + 12], 0, 180, fill=red, outline=k, width=3)
    elif shape == 'A':
        d.ellipse([MX - 18, MY - 8, MX + 18, MY + 18], fill=red, outline=k, width=3); d.chord([MX - 11, MY + 4, MX + 11, MY + 16], 0, 180, fill=tongue)
    elif shape == 'O':
        d.ellipse([MX - 11, MY - 8, MX + 11, MY + 15], fill=red, outline=k, width=3)
    elif shape == 'smile':
        d.chord([MX - 26, MY - 10, MX + 26, MY + 16], 0, 180, fill=red, outline=k, width=3); d.chord([MX - 14, MY + 4, MX + 14, MY + 15], 0, 180, fill=tongue)
    return im
os.makedirs('swaps', exist_ok=True)
for s in ['rest', 'M', 'E', 'A', 'O', 'smile']: mouth(s).save(f'swaps/m_{s}.png')
EYES = [(667 - X0, 183), (740 - X0, 183)]
def eyes(state):
    im = layer(); d = ImageDraw.Draw(im)
    if state == 'open': return im
    for ex, ey in EYES:
        d.ellipse([ex - 19, ey - 23, ex + 19, ey + 22], fill=skin + (255,))
        if state == 'shut': d.arc([ex - 16, ey - 12, ex + 16, ey + 10], 20, 160, fill=(20, 15, 15, 255), width=4)
        else:
            d.chord([ex - 15, ey - 6, ex + 15, ey + 18], 0, 180, fill=(20, 15, 15, 255)); d.line([ex - 17, ey + 2, ex + 17, ey + 2], fill=(20, 15, 15, 255), width=4)
    return im
for s in ['open', 'half', 'shut']: eyes(s).save(f'swaps/e_{s}.png')

rel = lambda p: os.path.relpath(p, D)
pv = {'body': (705 - X0, 735), 'head': (705 - X0, 282), 'arm_l': (612 - X0, 318), 'up_r': (792 - X0, 318), 'fore_r': (817 - X0, 440)}
PADX, PADY = 150, 220
spec = {'size': [CW + 2 * PADX, H + PADY], 'root': 'body', 'at': [pv['body'][0] + PADX, pv['body'][1] + PADY],
        'parts': {'body': {'img': rel(parts['body']), 'pivot': list(pv['body']), 'z': 1},
                  'arm_l': {'img': rel(parts['arm_l']), 'pivot': list(pv['arm_l']), 'parent': 'body', 'at': list(pv['arm_l']), 'z': 0},
                  'up_r': {'img': rel(parts['up_r']), 'pivot': list(pv['up_r']), 'parent': 'body', 'at': list(pv['up_r']), 'z': 2},
                  'fore_r': {'img': rel(parts['fore_r']), 'pivot': list(pv['fore_r']), 'parent': 'up_r', 'at': list(pv['fore_r']), 'z': 3},
                  'head': {'img': rel(parts['head']), 'pivot': list(pv['head']), 'parent': 'body', 'at': list(pv['head']), 'z': 4},
                  'mouth': {'swap': {s: f'swaps/m_{s}.png' for s in ['rest', 'M', 'E', 'A', 'O', 'smile']}, 'default': 'rest',
                            'pivot': list(pv['head']), 'parent': 'head', 'at': list(pv['head']), 'z': 5},
                  'eyes': {'swap': {s: f'swaps/e_{s}.png' for s in ['open', 'half', 'shut']}, 'default': 'open',
                           'pivot': list(pv['head']), 'parent': 'head', 'at': list(pv['head']), 'z': 6}},
        'poses': {'rest': {},
                  'wave_a': {'up_r': {'rot': -125}, 'fore_r': {'rot': -25}, 'head': {'rot': 5}, 'mouth': {'swap': 'smile'}, 'arm_l': {'rot': 4}},
                  'wave_b': {'up_r': {'rot': -120}, 'fore_r': {'rot': -60}, 'head': {'rot': 6}, 'mouth': {'swap': 'smile'}, 'arm_l': {'rot': 4}},
                  'point': {'up_r': {'rot': -80}, 'fore_r': {'rot': -12}, 'head': {'rot': -5, 'x': 4}, 'body': {'rot': -2}},
                  'explain': {'up_r': {'rot': -35}, 'fore_r': {'rot': -70}, 'arm_l': {'rot': 30}, 'head': {'rot': -3}},
                  'proud': {'up_r': {'rot': 18}, 'fore_r': {'rot': -110}, 'arm_l': {'rot': -18}, 'head': {'rot': 7}, 'mouth': {'swap': 'smile'}},
                  'crouch': {'body': {'sy': 0.9, 'sx': 1.06}, 'up_r': {'rot': 25}, 'arm_l': {'rot': -25}, 'head': {'rot': 0, 'y': 6}},
                  'air': {'body': {'y': -120, 'sy': 1.07, 'sx': 0.95}, 'up_r': {'rot': -150}, 'fore_r': {'rot': -10}, 'arm_l': {'rot': 150},
                          'mouth': {'swap': 'A'}},
                  'land': {'body': {'sy': 0.92, 'sx': 1.05}, 'up_r': {'rot': -60}, 'arm_l': {'rot': 60}, 'mouth': {'swap': 'smile'}},
                  'hooray': {'up_r': {'rot': -150}, 'fore_r': {'rot': -15}, 'arm_l': {'rot': 150}, 'mouth': {'swap': 'smile'}, 'head': {'rot': -4}}}}
json.dump(spec, open('rig.json', 'w'), indent=1)
rig = Rig.load('rig.json')

# ---- voice -> visemes (envelope + band ratio), held >= 2 drawings
w = wave.open('vo.wav'); sr = w.getframerate(); A = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
VO0 = 0.6; VDUR = len(A) / sr
def vis_at(t):
    t -= VO0
    if t < 0 or t > VDUR: return None
    k = int(t * 12); a = A[int(k / 12 * sr): int((k + 1) / 12 * sr)]
    if len(a) < 10: return 'rest'
    e = float(np.sqrt((a ** 2).mean()))
    if e < 0.02: return 'M' if e > 0.008 else 'rest'
    zc = float((np.abs(np.diff(np.sign(a))) > 0).mean())
    if e > 0.09: return 'A'
    return 'E' if zc > 0.12 else ('O' if k % 3 == 0 else 'A')
# speech envelope by 1/12 s, to find word onsets for the acting beats
keys = [(0.0, 'rest'), (0.55, 'wave_a', {'dur': 0.4}), (0.9, 'wave_b', {'dur': 0.25, 'antic': 0, 'over': 0.05}),
        (1.17, 'wave_a', {'dur': 0.25, 'antic': 0, 'over': 0.05}), (1.45, 'wave_b', {'dur': 0.25, 'antic': 0, 'over': 0.05}),
        (1.75, 'rest', {'dur': 0.5}), (2.15, 'point', {'dur': 0.45}), (3.7, 'explain', {'dur': 0.5}),
        (5.2, 'proud', {'dur': 0.5}), (7.1, 'explain', {'dur': 0.5}), (8.6, 'rest', {'dur': 0.5}),
        (10.9, 'crouch', {'dur': 0.3, 'antic': 0, 'over': 0.05}), (11.25, 'air', {'dur': 0.35, 'antic': 0, 'over': 0.06}),
        (11.75, 'land', {'dur': 0.22, 'antic': 0, 'over': 0.1}), (12.05, 'hooray', {'dur': 0.4})]
act = Act(rig, keys, visemes=vis_at, breath=0.012, lag=0.05)
DUR = float(os.environ.get("DUR", 13.2)); FPS = 24; W, Hh = 1920, 1080
room = Image.open('room.png').convert('RGB').resize((int(1920 * 1.08), int(1080 * 1.08)), Image.LANCZOS)
SC = 860 / 768                                  # character height on screen
log = MotionLog(FPS)
os.makedirs('out', exist_ok=True)
ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{Hh}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', 'out/video.mp4'], stdin=subprocess.PIPE)
cache = {}
for f in range(int(DUR * FPS)):
    t = f / FPS; k = int(t * 12)
    if k not in cache:
        cache.clear(); st = act.at(t)
        ch = rig.draw(st); ch = ch.resize((int(rig.W * SC), int(rig.H * SC)), Image.LANCZOS)
        u = min(1, t / DUR); ox = int(70 * u); oy = int(40 * u)               # slow camera drift, the 5 %
        fr = room.crop((ox, oy, ox + W, oy + Hh)).copy()
        # contact shadow, shrinks when he is in the air
        lift = -st['body']['y'] * SC; sh = Image.new('RGBA', (W, Hh), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)
        sw = 190 * (1 - min(0.5, lift / 300)); cx, cy = W // 2 - 20, 1005
        sd.ellipse([cx - sw, cy - 22, cx + sw, cy + 22], fill=(40, 30, 40, 90)); sh = sh.filter(ImageFilter.GaussianBlur(8))
        fr = fr.convert('RGBA'); fr.alpha_composite(sh)
        jx, jy = (k * 7919) % 3 - 1, (k * 104729) % 3 - 1                        # 1 px boil on twos
        fr.alpha_composite(ch, (W // 2 - 20 - int(spec['at'][0] * SC) + jx, 1012 - int(spec['at'][1] * SC) + jy))
        cache[k] = (np.asarray(fr.convert('RGB')), rig.log_name(st), st)
    img, name, st = cache[k]
    log.mark(f, 'boy', name, 0, st['body']['y'], viseme=st['mouth']['swap'], talk=vis_at(t) is not None)
    ff.stdin.write(img.tobytes())
ff.stdin.close(); ff.wait(); log.save('out/motion.json'); print('frames done')
