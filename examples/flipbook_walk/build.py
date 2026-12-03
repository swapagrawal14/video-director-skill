"""Flipbook walk demo: an in-place 8-drawing walk cycle (image-model drawings) walking across a room,
body moved by the measured stride so the planted shoe never slides.
python3 build.py <shot_dir> <background.png> out.mp4 [seconds] [smooth]"""
import os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'motion2d'))
import flipbook as fb
from PIL import Image

shot, bgp, out = sys.argv[1:4]
dur = float(sys.argv[4]) if len(sys.argv) > 4 else 5.0
smooth = float(sys.argv[5]) if len(sys.argv) > 5 else 0.35
W, H = 1920, 1080
fb.stride_chart(shot, 'left', smooth=smooth)
w = fb.FlipWalk(shot, speed=2 / 3)          # drawings on threes: a calm walk
back = Image.open(bgp).convert('RGBA').resize((W, H))
s = H * 0.62 / w.fb.ims[0].height; x0 = W * 0.80
p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', '24', '-i', '-',
                      '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', out], stdin=subprocess.PIPE)
for k in range(int(dur * 24)):
    im, dx, dy = w.at(k / 24)
    ch = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS)
    fr = back.copy(); fr.alpha_composite(ch, (int(x0 + dx * s - ch.width / 2), int(H - 30 - ch.height + dy * s)))
    p.stdin.write(fr.convert('RGB').tobytes())
p.stdin.close(); p.wait(); print(out)
