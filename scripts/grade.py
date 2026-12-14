"""Finishing pass: colour-grade LUT + optional film grain, vignette, chromatic aberration, letterbox.
Looks: horror | teal_orange | warm | bleach | ps2 (LUT generated procedurally by make_lut.py, no licence issues) or a path to any .cube.
Usage: python3 scripts/grade.py in.mp4 out.mp4 --look horror [--grain 12] [--vignette 0.5] [--ca 2] [--bars 2.39] [--mix 0.85]
       [--lowres 0.5] [--bloom 0.35]
--lowres F: re-render at F x the size (bilinear down) and scale back up nearest-neighbour: slight stair-step aliasing on edges.
--bloom S: soft glow from the highlights (blurred bright pass, screen-blended at strength S).
Recipe defaults: horror = --grain 14 --vignette 0.6 --ca 2 ; Product Hero = teal_orange --vignette 0.3 ; Storybook = warm --grain 6 ;
PS2 cutscene (docs/PS2_SKIT.md) = ps2 --lowres 0.5 --bloom 0.35 --vignette 0.2 (only for footage that did not come out of
motion2d/ps2.py, which already bakes the low-res + bloom look)"""
import argparse, os, subprocess, sys, tempfile, json
ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('dst'); ap.add_argument('--look', default='teal_orange')
ap.add_argument('--grain', type=int, default=0); ap.add_argument('--vignette', type=float, default=0); ap.add_argument('--ca', type=int, default=0)
ap.add_argument('--bars', type=float, default=0); ap.add_argument('--mix', type=float, default=1.0)
ap.add_argument('--lowres', type=float, default=0); ap.add_argument('--bloom', type=float, default=0)
A = ap.parse_args(); here = os.path.dirname(os.path.abspath(__file__))
cube = A.look if A.look.endswith('.cube') else os.path.join(tempfile.gettempdir(), f'{A.look}.cube')
if not os.path.exists(cube): subprocess.run([sys.executable, os.path.join(here, 'make_lut.py'), cube, A.look], check=True)
v = []
if 0 < A.lowres < 1: v.append(f"split[lo0][lo1];[lo0]scale=iw*{A.lowres}:-2:flags=bilinear[lo2];[lo2][lo1]scale2ref=flags=neighbor[lo3][lo4];[lo4]nullsink;[lo3]null")
if A.bloom: v.append(f"split[bl0][bl1];[bl1]lutyuv=y='if(gt(val,180),val,16)':u=128:v=128,gblur=sigma=12[bl2];[bl0][bl2]blend=all_mode=screen:all_opacity={A.bloom}")
v.append(f"split[a][b];[b]lut3d='{cube}'[g];[a][g]blend=all_mode=normal:all_opacity={A.mix}" if A.mix < 1 else f"lut3d='{cube}'")
if A.ca: v.append(f"rgbashift=rh=-{A.ca}:bh={A.ca}")
if A.vignette: v.append(f"vignette=angle={0.3 + 0.5 * A.vignette:.2f}")
if A.grain: v.append(f"noise=c0s={A.grain}:c0f=t+u")
if A.bars:
    v.append(f"drawbox=x=0:y=0:w=iw:h=(ih-iw/{A.bars})/2:color=black:t=fill,drawbox=x=0:y=ih-(ih-iw/{A.bars})/2:w=iw:h=(ih-iw/{A.bars})/2:color=black:t=fill")
vf = 'scale=out_range=tv,' + ','.join(v) + ',format=yuv420p'
import shutil, tempfile
TMP = os.path.join(tempfile.gettempdir(), 'grade_' + os.path.basename(A.dst))
fps = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=r_frame_rate', '-of', 'csv=p=0', A.src], capture_output=True, text=True).stdout.strip().strip(',')
g = max(1, round(eval(fps) / 2)) if fps else 12
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', A.src, '-filter_complex', vf, '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-g', str(g),
                '-pix_fmt', 'yuv420p', '-color_range', 'tv', '-c:a', 'copy', '-movflags', '+faststart', TMP], check=True)
shutil.move(TMP, A.dst)  # write in /tmp first: faststart fails on some network filesystems
print('graded ->', A.dst)
