import json, os, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
from acting import Gesture, StepCycle, MotionLog


def test_gesture_needs_keys_and_plays_in_order():
    g = Gesture(['antic', 'act', 'over', 'settle'], [0.1, 0.1, 0.1])
    assert [g.at(x) for x in (0.0, 0.1, 0.2, 0.5)] == ['antic', 'act', 'over', 'settle']
    try: Gesture(['a', 'b']); assert False
    except AssertionError: pass


def test_step_cycle_travel_locked_to_stride():
    w = StepCycle(['c', 'd', 'p', 'u'], stride_px=80, fps=12)
    n, x, _, done = w.at(4 / 12, 0, 1000)
    assert x == 80 and not done
    assert w.at(99, 0, 100)[3]


def test_motion_qa_flags_hold_slide_and_no_lipsync(tmp_path):
    L = MotionLog(24)
    for f in range(72): L.mark(f, 'host', 'still', f * 3, 0, viseme='a', talk=True)
    p = tmp_path / 'motion.json'; L.save(str(p))
    vid = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=96x170:r=24:d=1', str(vid)], check=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'motion_qa.py'), str(vid), '--check', '--motion', str(p)],
                       capture_output=True, text=True)
    assert r.returncode == 1 and 'slides' in r.stdout and 'held' in r.stdout and 'mouth shapes' in r.stdout


def test_speech_beats_fire_only_on_meaningful_words():
    from acting import speech_beats, HeadBob
    G = {'point': Gesture(['pa', 'pm', 'pp']), 'thumbs': Gesture(['ta', 'tm', 'tp'])}
    words = [{'w': 'aaj', 'start': 0.2}, {'w': 'hum', 'start': 0.5}, {'w': 'Dekho,', 'start': 1.0},
             {'w': 'ye', 'start': 1.3}, {'w': 'badhiya', 'start': 1.6}, {'w': 'badhiya', 'start': 4.0}]
    b = speech_beats(words, G, 'rest')
    starts = [(round(t, 2), g.keys[0] if isinstance(g, Gesture) else g) for t, g in b]
    assert starts[0] == (0.0, 'rest')
    assert (0.78, 'pa') in starts                  # 'dekho' -> point, anticipation lands before the word
    assert not any(k == 'ta' and t < 2 for t, k in starts)   # min gap: no thumbs 0.6 s after the point
    assert any(k == 'ta' and t > 3 for t, k in starts)       # later 'badhiya' -> thumbs
    assert all(g.keys[-1] == 'rest' for t, g in b if isinstance(g, Gesture) and g.keys[0] in ('pp', 'tp'))
    hb = HeadBob([0.0] * 50 + [1.0] * 50)
    assert hb.at(0.1)[0] == 0 and hb.at(0.8)[0] < -3


def test_motion_qa_allows_talking_rest(tmp_path):
    L = MotionLog(24); vis = ['a', 'e', 'o', 'rest']
    for f in range(84): L.mark(f, 'host', 'rest', 100, 100, viseme=vis[(f // 3) % 4], talk=True)   # 3.5 s talking rest
    p = tmp_path / 'motion.json'; L.save(str(p))
    vid = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=96x170:r=24:d=1', str(vid)], check=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'motion_qa.py'), str(vid), '--check', '--motion', str(p)],
                       capture_output=True, text=True)
    assert 'held' not in r.stdout, r.stdout


def test_ref_restyle_and_check(tmp_path):
    from PIL import Image, ImageDraw
    src = tmp_path / 'ref.png'; im = Image.new('RGB', (800, 600), 'white'); d = ImageDraw.Draw(im)
    d.rounded_rectangle([120, 120, 680, 480], 50, fill=(150, 170, 200)); [d.ellipse([170 + 100 * i, 260, 230 + 100 * i, 320], fill=(40, 40, 40)) for i in range(5)]
    im.save(src)
    out = tmp_path / 'out.png'
    for st in ('kdoodle', 'film'):
        subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'ref_restyle.py'), str(src), str(out), '--style', st], check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'ref_restyle.py'), str(src), str(out), '--style', 'kdoodle'], check=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'ref_check.py'), str(src), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    other = tmp_path / 'other.png'; o = Image.new('RGB', (800, 600), 'white'); ImageDraw.Draw(o).ellipse([300, 50, 500, 550], fill=(200, 80, 80)); o.save(other)
    r2 = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'ref_check.py'), str(other), str(out)], capture_output=True, text=True)
    assert r2.returncode == 1, r2.stdout
