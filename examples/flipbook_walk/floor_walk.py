"""Floor-locked walk: FlipWalk on a floor Path (depth scale, wall guard). python3 floor_walk.py shot scene.json bg.png out.mp4"""
import json, os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'motion2d'))
import flipbook as fb
from floor import Floor
from PIL import Image
shot, scene, bgp, out = sys.argv[1:5]
sc = json.load(open(scene)); fl = sc['floor']
F = Floor(fl['poly'], fl['near_y'], fl['far_y'], fl.get('near_scale', 1), fl.get('far_scale', 0.6))
path = F.path(sc['paths']['walk_in'])
w = fb.FlipWalk(shot, speed=2 / 3)
W, H = 1920, 1080; back = Image.open(bgp).convert('RGBA').resize((W, H)); base = H * 0.62 / w.fb.ims[0].height
from floor import walk_along
p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', '24', '-i', '-',
                      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', out], stdin=subprocess.PIPE)
for k in range(int(24 * float(sys.argv[5]) if len(sys.argv) > 5 else 24 * 3)):
    im, xy, s = walk_along(w, path, k / 24, base)
    fr = back.copy(); fr.alpha_composite(im, xy); p.stdin.write(fr.convert('RGB').tobytes())
p.stdin.close(); p.wait(); print(out)
