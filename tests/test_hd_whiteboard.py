"""handdrawn/hd.py whiteboard upgrades: drawing hand pinned to the tip, outline-first colour-in, new packs."""
import os, sys, json, math
import numpy as np
import pytest
from PIL import Image, ImageDraw

HD = os.path.join(os.path.dirname(__file__), '..', 'handdrawn')
sys.path.insert(0, HD)
import hd  # noqa: E402


def _art(size=200):
    """Black outlines around two flat colour areas on transparent, like a pack illustration."""
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse((20, 20, 120, 120), fill=(60, 120, 200, 255), outline=(15, 15, 15, 255), width=6)
    d.rectangle((110, 110, 180, 180), fill=(230, 180, 60, 255), outline=(15, 15, 15, 255), width=6)
    return im


# ---------------------------------------------------------------- packs
@pytest.mark.parametrize('name,tool,board', [('whiteboard-pro', 'marker', 'whiteboard'), ('graph-paper', 'pen', 'image'), ('chalkboard', 'chalk', 'chalk')])
def test_new_packs_load_with_board_and_hand(name, tool, board):
    S = hd.load_style(name)
    assert S['name'] == name and S.get('board') == board and S.get('hand') == f'random:{tool}'
    h = hd.hand_for(S, scale=.3); assert isinstance(h, hd.Hand) and h.kind in hd.hand_ids(tool)
    b = hd.paper(320, 180, S); assert b.shape == (180, 320, 3) and b.dtype == np.uint8 and b.std() > .5
    for role in ('title', 'body', 'caption'): assert os.path.exists(S['fonts'][role]['ttf'])
    assert S['imageStylePrompt'].rstrip('.').endswith('no watermark') and 'no text' in S['imageStylePrompt']


def test_whiteboard_packs_have_no_fixed_image_palette():
    for name in ('whiteboard-pro', 'graph-paper'):
        S = json.load(open(f'{HD}/styles/{name}/style.json'))
        p = S['imageStylePrompt'].lower()
        assert 'natural colours' in p and 'sceneAccents' not in S
        for c in ('crimson', 'mustard', 'purple', 'teal', 'pink'): assert c not in p


def test_old_packs_unchanged_no_hand():
    for name in ('swap-edu', 'swap-ai', 'whiteboard-multi', 'minimal-mono'):
        S = hd.load_style(name); assert hd.hand_for(S) is None and S.get('board') is None


def test_hand_assets_have_tip_inside_opaque_tool():
    J = json.load(open(f'{HD}/hands/hands.json'))
    for k in hd.hand_ids():
        a = np.array(Image.open(f'{HD}/hands/{J[k]["file"]}'))[..., 3]
        x, y = map(int, map(round, J[k]['tip']))
        assert a[max(0, y - 6):y + 7, max(0, x - 6):x + 7].max() > 200        # tip sits on the tool
        assert a[:20, -20:].max() == 0 and a[-20:, :20].max() == 0              # cut out, not a full rectangle


# ---------------------------------------------------------------- hand anchor
@pytest.mark.parametrize('t', [0.0, 0.37, 1.9, 4.2])
def test_hand_tip_stays_pinned_under_wobble_lean_lift(t):
    h = hd.Hand('marker', scale=.5, seed=3)
    for lean, lift in ((0, 0), (3.5, 0), (-4, .05)):
        p = h.tip_in_frame((400.0, 250.0), t, lean, lift)
        assert abs(p[0] - 400) < 1e-6 and abs(p[1] - 250) < 1e-6


def test_hand_draws_at_the_tip_and_off_frame_rest_is_out():
    h = hd.Hand('marker', scale=.5)
    f = np.full((360, 640, 3), 236, np.uint8); h.draw(f, (200, 120), 1.0)
    assert np.abs(f[110:131, 190:211].astype(int) - 236).max() > 40            # tool painted at the tip
    assert np.abs(f[:60, :120].astype(int) - 236).max() < 3                     # nothing up-left of the tip
    o = h.offscreen((200, 120), 640, 360); assert o[0] > 640 or o[1] > 360


def test_handpath_pins_tip_in_segment_and_enters_from_off_frame():
    h = hd.Hand('marker', scale=.4)
    fn = lambda t: (100 + 50 * t, 80.0)
    P = hd.HandPath(h, [(1.0, 2.0, fn)], enter=.5, exit=.5)
    for t in (1.0, 1.3, 1.77, 2.0):
        tip, lean, lift = P.state(t, 640, 360); assert tip == fn(t) and lift == 0
    assert P.state(0.2, 640, 360) is None and P.state(3.0, 640, 360) is None
    a = P.state(0.51, 640, 360)[0]; assert a[0] > 640 or a[1] > 360            # starts out of frame
    b = P.state(0.99, 640, 360)[0]; assert math.hypot(b[0] - 150, b[1] - 80) < 15
    x = P.state(2.25, 640, 360)[0]; assert x[0] > 200                            # exiting along the arm


def test_handpath_glides_between_close_draws():
    h = hd.Hand('pen', scale=.4)
    P = hd.HandPath(h, [(0, 1, lambda t: (100.0, 100.0)), (1.4, 2, lambda t: (300.0, 100.0))], glide=.6)
    mid = P.state(1.2, 640, 360); assert mid is not None and 100 < mid[0][0] < 300 and mid[2] > 0


# ---------------------------------------------------------------- outline first, then colour-in
def test_pro_outline_first_then_colour_in():
    im = _art(); D = hd.DrawOn(im); src = np.array(im).astype(np.float32)
    f0, t0 = D.pro(0.0); assert f0[..., 3].max() == 0 and t0 is None
    f1, t1 = D.pro(1.0); assert np.array_equal(f1, src) and t1 is None
    fill = (src[..., 3] > 0) & ~D.line
    fl, tl = D.pro(0.59)                                                         # end of outline phase
    import cv2
    inner = cv2.erode(fill.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    assert fl[..., 3][D.line].mean() > 200 and fl[..., 3][inner].max() == 0     # outline done, no colour yet
    cov = [(D.pro(p)[0][..., 3] > 0).sum() for p in (0.1, 0.3, 0.5, 0.65, 0.8, 0.95)]
    assert cov == sorted(cov)
    mid, _ = D.pro(0.8); revealed = (mid[..., 3] > 0) & fill
    assert 0.1 < revealed.sum() / fill.sum() < 0.95                              # colouring in, not a fade
    assert np.unique(mid[..., 3][revealed]).size > 2 or revealed.any()


def test_pro_tip_is_always_on_the_art():
    im = _art(); D = hd.DrawOn(im); a = np.array(im)[..., 3]
    for p in np.linspace(.02, .98, 40):
        _, tip = D.pro(p)
        if tip is None: continue
        x, y = int(round(tip[0])), int(round(tip[1]))
        assert a[max(0, y - 4):y + 5, max(0, x - 4):x + 5].max() > 0


def test_text_write_with_alpha_ink_moves_left_to_right():
    S = hd.load_style('whiteboard-pro'); t = hd.text_img('HELLO', hd.font(S, 'title', 60), hd.hexc('#1A1A1A'))
    D = hd.DrawOn(Image.fromarray(t.astype(np.uint8)), ink='alpha', order='ltr')
    xs = [D.pro(p, 1.0)[1][0] for p in (.15, .5, .9)]; assert xs[0] < xs[1] < xs[2]
    tip = hd.write_on_tip(t, .5); assert tip is not None and 0 <= tip[0] < t.shape[1]
    assert hd.write_on_tip(t, 0) is None


def test_old_drawon_frame_behaviour_kept():
    im = _art(); D = hd.DrawOn(im)
    a0 = (D.frame(0.0)[..., 3] > 0).sum(); a5 = (D.frame(0.5)[..., 3] > 0).sum(); a1 = (D.frame(1.0)[..., 3] > 0).sum()
    assert a0 < 30 < a5 < a1 and D.rank.shape == D.ink.shape                    # classic wash-in path untouched


def test_light_chalk_ink_on_opaque_board():
    im = Image.new('RGB', (160, 100), (40, 75, 55)); ImageDraw.Draw(im).line((10, 50, 150, 50), fill=(240, 240, 230), width=6)
    D = hd.DrawOn(im, ink='light'); assert D.ink.sum() > 300 and D.rgba[5, 5, 3] == 0
    assert D.pro(.3)[1][0] < D.pro(.5)[1][0]


def test_accent_from_takes_content_colour():
    c = hd.accent_from(_art()); assert c[2] > c[0] or c[0] > c[2]               # a real hue from the art
    assert hd.accent_from(Image.new('RGBA', (20, 20), (0, 0, 0, 0)), '#123456') == hd.hexc('#123456')
