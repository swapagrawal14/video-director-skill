"""hosts/talker.py: talking characters the Rigpop Talk way (one unit, one transform, smooth life, word-driven holds)
and the motion_qa.py POP gates that catch the old jittery / sliding-face / arm-flipping hosts."""
import importlib.util, json, math, os, subprocess, sys
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'hosts')); sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
from talker import Talker, Pack, GestureTrack, speech_spans  # noqa: E402
from acting import MotionLog  # noqa: E402

_spec = importlib.util.spec_from_file_location('motion_qa', os.path.join(ROOT, 'scripts', 'motion_qa.py'))
mqa = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(mqa)


def _pack(n_poses=3):
    """synthetic registered pack: body + a black 'eye' marker; mouth patch is pure green, blink pure blue"""
    poses = {}
    for i in range(n_poses):
        im = Image.new('RGBA', (200, 300), (0, 0, 0, 0)); a = np.array(im)
        a[40:290, 50:150] = (200, 120, 90, 255)
        a[70:76, 97:103] = (255, 0, 255, 255)                   # magenta face marker (fixed on every pose)
        a[150:170, 150 + i * 10:160 + i * 10] = (200, 120, 90, 255)   # the "arm" differs per pose
        poses['talk' if i == 0 else f'p{i}'] = Image.fromarray(a)
    m = np.zeros((6, 12, 4), np.uint8); m[...] = (0, 255, 0, 255)
    rest = np.zeros((6, 12, 4), np.uint8); rest[...] = (200, 120, 90, 255)
    b = np.zeros((6, 10, 4), np.uint8); b[...] = (0, 0, 255, 255)
    return Pack(poses=poses, mouths={'rest': (Image.fromarray(rest), 94, 100), 'A': (Image.fromarray(m), 94, 100)},
                blink=(Image.fromarray(b), 95, 70))


def _centroid(wt):
    """weighted centroid (weights stay linear under bilinear resampling, so this is sub-pixel accurate)"""
    ys, xs = np.mgrid[0:wt.shape[0], 0:wt.shape[1]]
    return np.array([(xs * wt).sum() / wt.sum(), (ys * wt).sum() / wt.sum()])


def _to_canvas(M, p, scale):
    A, T = M[:, :2], M[:, 2]
    return np.linalg.solve(A, p - T) / scale


def test_patch_registration_constant_with_fractional_motion():
    P = _pack(1)
    h = Talker(P, scale=1.37, visemes=lambda t: 'A', speech=[(0, 99)], gestures=False, bounce=3.0, end=10)
    h.blinks = np.array([100.0])                                                  # the blink patch would cover the marker
    offs = []
    for k in range(30):
        dst = np.full((520, 640, 3), 255, np.uint8)
        info = h.draw(dst, 0.5 + k / 24, 300.37 + k * 0.41, 470.6 - k * 0.29)      # fractional placement every frame
        d = dst.astype(float)
        g = np.clip(d[..., 1] - (d[..., 0] + d[..., 2]) / 2, 0, None)             # green mouth patch
        e = np.clip((d[..., 0] + d[..., 2]) / 2 - d[..., 1] - 60, 0, None)        # magenta face marker on skin
        offs.append(_to_canvas(info['M'], _centroid(g), 1.37) - _to_canvas(info['M'], _centroid(e), 1.37))
        assert info['face'] == [100.0, 103.0]
    offs = np.array(offs)
    assert np.abs(offs - offs.mean(0)).max() < 0.15                               # mouth never slides against the face


def test_old_separate_paste_slides_and_new_one_does_not():
    """the bug: pose and mouth pasted separately at independently rounded positions -> 1 px slide"""
    def legacy(y):
        return int(round(y + 240 * 0.64)) - int(round(y))                         # mouth row - body row on screen
    assert len({legacy(10 + k * 0.23) for k in range(20)}) == 2                   # 153 or 154: the face jitters
    h = Talker(_pack(1), scale=0.64, gestures=False, end=5)
    rows = []
    for k in range(20):
        M = h.render(k / 24, 100, 200 + k * 0.23)[3]['M']
        rows.append(float((M @ np.array([0, 153.6, 1]))[1] - (M @ np.array([0, 0.0, 1]))[1]))
    assert np.abs(np.diff(rows)).max() < 0.15                                     # one transform: offset only breathes, never jumps


def test_life_is_smooth_every_frame():
    h = Talker(_pack(1), scale=1.0, visemes=lambda t: 'A', speech=[(0, 20)], gestures=False, end=20)
    st = [h.state(k / 24) for k in range(240)]
    rot = np.array([s['rot'] for s in st]); sc = np.array([s['sc'] for s in st])
    assert np.abs(np.diff(rot)).max() < 0.01 and np.abs(np.diff(sc)).max() < 0.005   # no jumps, no twos
    assert np.all(np.diff(rot) != 0) and np.all(np.diff(sc) != 0)                       # changes every frame
    assert math.degrees(np.abs(rot).max()) < 3


def test_gesture_holds_and_gaps_within_ranges():
    words = [{'w': 'blah', 'start': 0.3 + k * 0.4, 'end': 0.6 + k * 0.4} for k in range(150)]
    for seed in (1, 2, 3):
        g = GestureTrack(words, ['explain', 'point', 'thumbs', 'wave', 'extra1', 'extra2'], 'talk', seed=seed, intro_wave=False)
        assert len(g.segs) >= 8
        for a, b, p in g.segs: assert 1.1 - 1e-9 <= b - a <= 2.2 + 1e-9 and p != 'talk'
        gaps = [s1[0] - s0[1] for s0, s1 in zip(g.segs, g.segs[1:])]
        assert all(1.2 - 0.03 <= x <= 3.6 + 0.03 for x in gaps)
        seen = {g.at(k / 24)[0] for k in range(int(60 * 24))}
        assert 'talk' in seen and seen <= {'talk', 'explain', 'point', 'thumbs', 'wave', 'extra1', 'extra2'}
    assert GestureTrack(words, ['explain', 'point'], 'talk', seed=5).segs == GestureTrack(words, ['explain', 'point'], 'talk', seed=5).segs


def test_gesture_words_hinglish_and_hindi():
    w = [{'w': 'Namaste', 'start': 0.05, 'end': 0.5}, {'w': 'doston!', 'start': 0.5, 'end': 1.0},
         {'w': 'filler', 'start': 1.0, 'end': 4.2}, {'w': 'क्यों?', 'start': 4.3, 'end': 4.8}, {'w': 'x', 'start': 4.8, 'end': 6}]
    g = GestureTrack(w, ['explain', 'wave', 'point'], 'talk', seed=9, random_fallback=False)
    assert g.segs[0][2] == 'wave' and g.segs[0][0] < 0.12
    assert any(p == 'explain' and 4.3 <= a < 4.8 for a, _, p in g.segs)
    assert speech_spans(w)[0][0] < 0.05


def test_talker_on_dentist_pack_precomposes_and_logs(tmp_path):
    h = Talker(os.path.join(ROOT, 'hosts', 'dentist'), scale=0.3, words=[{'w': 'namaste', 'start': 0.1, 'end': 0.6},
               {'w': 'accha', 'start': 0.7, 'end': 1.4}], end=4)
    assert h.precompose() == len(h.pack.poses) * len(h.pack.mouths) * 2
    L = MotionLog(24); f = np.full((400, 640, 3), 240, np.uint8)
    for k in range(48): h.mark(L, k, 'host', h.draw(f, k / 24, 320, 400))
    p = tmp_path / 'motion.json'; L.save(str(p))
    rows = json.load(open(p))['chars']['host']
    assert rows[5][7]['host'] and rows[5][7]['life'] and len(rows[5][7]['bbox']) == 4
    assert mqa.check_pop(json.load(open(p))) == []


def _log(smooth=True, n=96):
    L = MotionLog(24); rng = np.random.default_rng(0)
    h = Talker(_pack(3), scale=1.0, words=[{'w': 'blah', 'start': 0.05 + k * 0.4, 'end': 0.35 + k * 0.4} for k in range(12)], end=6, seed=3)
    for k in range(n):
        info = h.draw(np.zeros((400, 400, 3), np.uint8), k / 24, 200, 380)
        if not smooth:
            j = rng.uniform(-25, 25)
            info['bbox'] = [v + j for v in info['bbox']]                          # whole-character shake
            info['face'] = [info['face'][0], info['face'][1] + (k % 2)]           # mouth slides 1 px
            info['pose'] = 'talk' if (k // 12) % 2 == 0 else 'p1'                 # arms flip every 0.5 s
            info['swap'] = False
        h.mark(L, k, 'host', info)
    return {'fps': 24, 'chars': L.d}


def test_qa_pop_check_catches_jitter_and_passes_smooth():
    assert mqa.check_pop(_log(True)) == []
    E = mqa.check_pop(_log(False))
    txt = ' '.join(E)
    assert 'pops' in txt and 'slides against the body' in txt and 'pose swaps' in txt


def test_qa_life_host_may_rest_but_legacy_still_may_not(tmp_path):
    vid = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=96x170:r=24:d=1', str(vid)], check=True)
    for life, expect in ((True, 0), (False, 1)):
        L = MotionLog(24)
        for f in range(24 * 4): L.mark(f, 'host', 'talk', 10, 10, viseme='rest', talk=False, life=life or None)
        p = tmp_path / f'm{int(life)}.json'; L.save(str(p))
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'motion_qa.py'), str(vid), '--check', '--motion', str(p),
                            '--allow-camera-only', 'test'], capture_output=True, text=True)
        assert ('held' in r.stdout) == bool(expect), r.stdout


def test_qa_cli_reports_pop(tmp_path):
    p = tmp_path / 'motion.json'; json.dump(_log(False), open(p, 'w'))
    vid = tmp_path / 'v.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=96x170:r=24:d=1', str(vid)], check=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'motion_qa.py'), str(vid), '--check', '--motion', str(p),
                        '--allow-camera-only', 'test'], capture_output=True, text=True)
    assert r.returncode == 1 and 'pops' in r.stdout


def test_lint_accepts_a_talker_host_renderer(tmp_path):
    import shutil
    d = tmp_path / 'p'; shutil.copytree(os.path.join(ROOT, 'examples', 'painted-duet'), d)
    for f in d.rglob('*.py'):
        if 'render' in f.name or 'scene' in f.name: f.unlink()
    (d / 'render.py').write_text("import sys; sys.path.insert(0, 'hosts')\nfrom talker import Talker\nfrom acting import MotionLog\n"
                                 "host = Talker('hosts/dentist', words=W)\nlog = MotionLog(24)\n")
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'lint.py'), str(d), '--json'], capture_output=True, text=True)
    out = json.loads(r.stdout)
    assert not [e for e in out['errors'] + out['warnings'] if 'render.py' in e], out


def test_audio_lipsync_follows_voice():
    """Rigpop Talk lip-sync: mouth opens on voiced audio, shuts in silence, body level follows loudness."""
    from talker import audio_lips
    sr = 16000; t = np.arange(int(sr * 3)) / sr
    x = np.where((t > 0.5) & (t < 1.5), 0.4 * np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t)), 0.0)
    lv, sh = audio_lips(x.astype(np.float32), sr, fps=24)
    assert all(s == 'rest' for s in sh[:10]) and all(s == 'rest' for s in sh[45:])
    assert sum(s != 'rest' for s in sh[14:36]) > 18
    assert lv[24:34].mean() > 0.5 > lv[50:].max() + 0.3
    h = Talker(_pack(1), scale=1.0, audio=x.astype(np.float32), audio_sr=sr, gestures=False, end=3)
    assert h.state(1.0)['mouth'] != 'rest' and h.state(2.5)['mouth'] == 'rest'
