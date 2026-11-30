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
