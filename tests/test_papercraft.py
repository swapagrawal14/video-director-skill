import os, sys
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'motion2d'))
import papercraft as PC
import textures as tx


def _piece(color='#E98A93', w=200, h=120):
    return PC.paper_shape(PC.rounded_mask(w, h), color)


def test_paper_shape_and_paperify_give_rgba_paper():
    p = _piece(); a = np.asarray(p)
    assert p.mode == 'RGBA' and (a[..., 3] > 128).mean() > 0.5
    rgb = a[..., :3][a[..., 3] > 200].astype(int)
    assert rgb.std() > 1.0, 'paper grain / bevel, not a flat fill'
    q = PC.paperify(Image.fromarray(np.dstack([np.full((80, 80, 3), 120, np.uint8), np.full((80, 80), 255, np.uint8)])))
    assert q.mode == 'RGBA'


def test_masks():
    for m in (PC.wavy_strip_mask(300, 80, seed=1), PC.ellipse_mask(100, 60), PC.star_mask(100), PC.cloud_mask(200, 100, seed=2),
              PC.porous_mask(100, 100, seed=1)):
        arr = np.asarray(m); assert arr.ndim == 2 and arr.max() > 0


def test_stopmo_snaps_time_and_jitters_per_drawing():
    S = PC.StopMo(12)
    assert S.q(0.05) == S.q(0.07) == 0.0 and S.step(1 / 12 + 1e-4) == 1
    assert S.jit('a', 0.01) == S.jit('a', 0.07), 'same drawing, same placement'
    assert S.jit('a', 0.01) != S.jit('a', 0.2), 're-placed on the next drawing'
    assert S.jit('a', 0.01) != S.jit('b', 0.01), 'each piece sits differently'
    assert S.jit(None, 0.5) == (0.0, 0.0, 0.0)


def test_popup_unfolds_with_overshoot_and_fold_down_flattens():
    assert PC.popup(0.0, 0.1)['opacity'] == 0
    sy = [PC.popup(0.1 + i * 0.02, 0.1, dur=0.5)['sy'] for i in range(40)]
    assert max(sy) > 1.0 and abs(sy[-1] - 1) < 1e-6
    assert PC.fold_down(1.0, 0.0, 0.4)['opacity'] == 0


def test_stage_casts_shadows_that_grow_with_depth():
    W, H = 400, 400
    st = PC.PaperStage(W, H, backdrop=tx.paper(W, H, '#E0D8C8', seed=1), vignette=0, grain=0)
    base = st.render([], 0)
    def dark(z):
        fr = st.render([dict(im=_piece('#FFFFFF', 120, 120), x=200, y=200, z=z, gap=z)], 0)
        return (base - fr).clip(0).sum()
    assert dark(4) > dark(1) * 1.2, 'higher piece throws a bigger (offset, softer) shadow'
    fr = st.render([dict(im=_piece('#FFFFFF', 120, 120), x=200, y=200, z=2, gap=2)], 0)
    d = (base - fr).clip(0).mean(-1)
    ys, xs = np.nonzero(d > 8)
    assert xs.mean() > 200 and ys.mean() > 200, 'key light top-left: shadow falls down-right'


def test_push_through_accelerates_and_near_layers_rush_first():
    c = [PC.push_through(t, 0, 1, 200, 200, zoom_to=6)['zoom'] for t in (0, 0.25, 0.5, 0.75, 1.0)]
    assert c[0] == 1 and abs(c[-1] - 6) < 1e-6 and (c[2] - c[1]) < (c[4] - c[3]), 'ease-in push'
    st = PC.PaperStage(400, 400, vignette=0, grain=0)
    cam = PC.push_through(0.6, 0, 1, 200, 200)
    _, _, k_far = st._cam(dict(x=300, y=300, z=0), cam); _, _, k_near = st._cam(dict(x=300, y=300, z=4), cam)
    assert k_near > k_far


def test_finish_is_uint8():
    st = PC.PaperStage(100, 100, stopmo=PC.StopMo(12))
    out = st.finish(st.render([], 0), 0)
    assert out.dtype == np.uint8 and out.shape == (100, 100, 3)
