import os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'motion2d'))
from faces import snap_curve, expression_schedule, FaceTimeline, jaw_curve, JawRig  # noqa: E402

SPANS = [(0.4, 3.2), (4.0, 6.5)]
POSES = ['talk', 'smirk', 'explain']


def test_snap_curve_overshoots_and_settles():
    assert snap_curve(0) == 0 and snap_curve(-1) == 0
    xs = [snap_curve(t) for t in np.linspace(0, 0.3, 61)]
    assert max(xs) > 1.05 and abs(snap_curve(1.0) - 1) < 1e-3


def test_schedule_seeded_gaps_and_no_repeats():
    s = expression_schedule(SPANS, POSES, rest='listen', seed=3)
    assert s == expression_schedule(SPANS, POSES, rest='listen', seed=3)
    assert all(a[1] != b[1] for a, b in zip(s, s[1:]))
    assert [e[0] for e in s] == sorted(e[0] for e in s)
    assert s[0][0] == 0.4 and s[-1] == (6.5, 'listen')
    talk = [e[0] for e in s if 0.4 <= e[0] < 3.2]
    assert all(0.3 - 1e-6 <= b - a <= 0.8 + 1e-6 for a, b in zip(talk, talk[1:]))


def test_schedule_snaps_to_word_onsets():
    words = list(np.round(np.arange(0.4, 3.2, 0.11), 3))
    s = expression_schedule([(0.4, 3.2)], POSES, words=words, seed=1)
    assert all(min(abs(w - e[0]) for w in words) < 1e-6 for e in s)


def test_timeline_pose_and_settle():
    s = [(0.0, 'talk'), (1.0, 'smirk'), (2.0, 'talk')]
    ft = FaceTimeline(s, tilts={'smirk': -4})
    assert ft.at(-1)['pose'] == 'talk' and ft.at(0.99)['pose'] == 'talk'
    assert ft.at(1.0)['pose'] == 'smirk'
    late = ft.at(1.9)
    assert abs(late['rot'] + 4) < 0.1 and abs(late['sx'] - 1) < 1e-6 and late['dy'] == 0
    peak = min(ft.at(1 + t)['rot'] for t in np.linspace(0, 0.3, 31))
    assert peak < -4.2                                     # overshoots past the target tilt
    assert ft.at(1.05) == ft.at(1.05)
    assert FaceTimeline([]).at(1.0)['pose'] is None


def test_jaw_curve_shape():
    assert jaw_curve(0.0, 1.0) == 0.0 and jaw_curve(3.0, 1.0) == 0.0
    assert jaw_curve(0.96, 1.0) < 0                        # anticipation tucks up
    assert jaw_curve(1.3, 1.0) > 0.95                      # held open
    assert isinstance(jaw_curve(1.9, 1.0), float)


def _head():
    im = Image.new('RGBA', (200, 260), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((30, 20, 170, 240), fill=(230, 190, 150, 255))
    return im


def _rig():
    return JawRig(_head(), skull=[(60, 60), (140, 60), (40, 120), (160, 120)],
                  jaw=[(70, 190), (130, 190)], chin=(100, 230), hinge=(100, 130),
                  beard=[(100, 235)], drop_px=20)


def _bottom(im):
    a = np.asarray(im)[..., 3]
    return np.nonzero(a.max(1) > 0)[0].max()


def test_jawrig_opens_and_closes():
    J = _rig()
    closed, opened, after = J.at(0.0, [1.0]), J.at(1.4, [1.0]), J.at(3.0, [1.0])
    assert closed.size == opened.size == (200 + 2 * J.pad, 260 + 2 * J.pad)
    assert _bottom(opened) >= _bottom(closed) + 15         # chin dropped ~drop_px
    assert abs(int(_bottom(after)) - int(_bottom(closed))) <= 1
    # skull pin area stays put
    p = J.pad
    assert np.abs(np.asarray(closed)[60 + p, 60 + p].astype(int) - np.asarray(opened)[60 + p, 60 + p].astype(int)).max() < 8
    assert J.at(1.4, [1.0]) is opened                      # cached


def test_jawrig_no_hits():
    J = _rig()
    assert J.open_at(1.0, []) == 0.0
    assert J.at(1.0, []).size == J.pose(0.0).size
