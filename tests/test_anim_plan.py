import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
from anim_plan import check


def test_missing_plan_fails(tmp_path):
    assert 'missing' in check(str(tmp_path))[0]


def test_camera_only_shot_fails_and_real_shot_passes(tmp_path):
    for n in ['a.png', 'b.png', 'c.png']: (tmp_path / n).write_bytes(b'x')
    bad = {'shots': [{'id': 's1', 't': [0, 5], 'method': 'kenburns', 'drawings': ['a.png']},
                     {'id': 's2', 't': [5, 9], 'method': 'state_edits', 'drawings': ['a.png']}]}
    (tmp_path / 'animation_plan.json').write_text(json.dumps(bad)); E = check(str(tmp_path))
    assert any('camera' in e for e in E) and any('needs >= 2' in e for e in E)
    good = {'shots': [{'id': 's1', 't': [0, 5], 'method': 'posepack', 'drawings': ['a.png', 'b.png', 'c.png'], 'acting': ['point on dekho']},
                      {'id': 's2', 't': [5, 9], 'method': 'state_edits', 'drawings': ['a.png', 'b.png']}]}
    (tmp_path / 'animation_plan.json').write_text(json.dumps(good)); assert check(str(tmp_path)) == []


def test_camera_only_detector_flags_a_kenburns_still(tmp_path):
    v = tmp_path / 'kb.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'mandelbrot=s=640x360:end_pts=0.01', '-frames:v', '1', str(tmp_path / 'f.png')], check=True)
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-i', str(tmp_path / 'f.png'), '-vf',
                    "zoompan=z='1+0.002*on':d=1:s=640x360:fps=24", '-t', '6', '-pix_fmt', 'yuv420p', str(v)], check=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'camera_only.py'), str(v)], capture_output=True, text=True)
    assert r.returncode == 1, r.stdout
