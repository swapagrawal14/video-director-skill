"""PS2 skit pack (docs/PS2_SKIT.md): the ps2 caption preset (scripts/captions.py) and the motion2d/ps2.py kit."""
import json
import os
import re
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = os.path.join(ROOT, "scripts", "captions.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "motion2d"))
from captions import shout_caps  # noqa: E402
import ps2  # noqa: E402


# ---------------------------------------------------------------- captions
def _ts(s):
    h, m, x = s.split(":"); return int(h) * 3600 + int(m) * 60 + float(x)


def _events(txt):
    ev = []
    for l in txt.splitlines():
        if l.startswith("Dialogue: "):
            f = l.split(":", 1)[1].split(",", 9); ev.append((_ts(f[1]), _ts(f[2]), f[9]))
    return ev


def _shot_words(lines, gap=0.3):
    """[(shot, "line")] -> words.json rows with a 'shot' key, cap_start/cap_end on the cut like ps2_skit.py captions."""
    ws, t = [], 0.0
    for n, line in lines:
        toks = line.split(); t0 = t
        for i, w in enumerate(toks):
            ws.append({"word": w, "start": round(t, 2), "end": round(t + 0.25, 2), "shot": n}); t += 0.3
        t += gap
        for w in ws:
            if w["shot"] == n: w["cap_start"], w["cap_end"] = round(t0, 2), round(t, 2)
    return ws


def test_shout_caps_markers():
    assert shout_caps("The *slow* lane?!", scale=100) == "The SLOW lane?!"
    assert shout_caps("The [slow] lane?!", scale=100) == "The SLOW lane?!"
    assert shout_caps("*the slow lane*", scale=100) == "THE SLOW LANE"
    out = shout_caps("The *slow* lane?!")
    assert "SLOW" in out and "\\fscx110" in out and out.count("{") == out.count("}")
    assert shout_caps("Mm. No markers here.") == "Mm. No markers here."


def test_ps2_preset_one_event_per_shot_no_overlap_caps(tmp_path):
    lines = [(1, "The *slow* lane?!"), (2, "Mm. Right lane is for overtaking."), (3, "Why is he [SMILING]?!"),
             (4, "Mm.")]
    p = tmp_path / "w.json"; p.write_text(json.dumps(_shot_words(lines)))
    out = tmp_path / "o.ass"
    r = subprocess.run([sys.executable, CAP, str(p), str(out), "--w", "1080", "--h", "1920", "--preset", "ps2"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    txt = out.read_text(encoding="utf-8")
    ev = _events(txt)
    assert len(ev) == len(lines)                                     # whole line per shot, one event each
    for (a0, a1, _), (b0, b1, _) in zip(ev, ev[1:]):
        assert a1 <= b0 + 1e-6 and a0 < a1                          # never two lines on screen
    assert "SLOW" in ev[0][2] and "*" not in ev[0][2] and "slow" not in ev[0][2]
    assert "SMILING" in ev[2][2] and "[" not in ev[2][2]
    assert ev[3][2] == "Mm."
    assert "\\fad" not in txt and "\\k" not in txt                   # hard on/off, no karaoke
    style = [l for l in txt.splitlines() if l.startswith("Style: ")][0]
    assert "&H0000D4FF" in style                                     # PS2 yellow #FFD400 in ASS BGR


def test_ps2_preset_without_shot_keys_still_valid(tmp_path):
    ws = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate("Mm. The *slow* lane. Yes.".split())]
    p = tmp_path / "w.json"; p.write_text(json.dumps(ws)); out = tmp_path / "o.ass"
    r = subprocess.run([sys.executable, CAP, str(p), str(out), "--w", "1080", "--h", "1920", "--preset", "ps2"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    ev = _events(out.read_text(encoding="utf-8"))
    assert ev and any("SLOW" in e[2] for e in ev)


# ---------------------------------------------------------------- kit
def _face(size=(180, 320)):
    return ps2.placeholder_still(size, "test", "a")


def test_finish_size_and_upscale_aliasing():
    im = _face((90, 160)).convert("RGB")
    out = ps2.ps2_finish(im, (180, 320))
    assert out.size == (180, 320) and out.mode == "RGB"
    # hard edge: nearest keeps stair steps (few distinct values across an edge), bilinear smooths them
    edge = Image.new("RGB", (16, 16), (0, 0, 0)); ImageDraw.Draw(edge).polygon([(0, 0), (16, 0), (0, 16)], fill=(255, 255, 255))
    near = np.asarray(ps2.ps2_upscale(edge, (128, 128), alias=1.0)).astype(int)
    soft = np.asarray(ps2.ps2_upscale(edge, (128, 128), alias=0.0)).astype(int)
    mid = np.asarray(ps2.ps2_upscale(edge, (128, 128), alias=0.55)).astype(int)
    assert len(np.unique(near[..., 0])) <= 2 < len(np.unique(soft[..., 0]))
    assert np.abs(mid - soft).sum() > 0 and np.abs(mid - near).sum() > 0


def test_grade_is_muted_and_boxed_43_fits():
    im = Image.new("RGB", (64, 64), (230, 30, 30))
    g = np.asarray(ps2.ps2_grade(im, {"bloom": 0, "vignette": 0, "gloss": 0})).astype(int)[32, 32]
    assert g[0] - g[1] < 200                                       # desaturated
    b = ps2.boxed_43(Image.new("RGB", (120, 90), (200, 200, 200)), (180, 320))
    assert b.size == (180, 320)


def test_jaw_flap_and_blink_change_pixels():
    im = _face(); A = ps2._px({}, im.size)
    a0 = np.asarray(im).astype(int)
    shut = np.asarray(ps2.jaw_flap(im, A["mouth"], A["mouth_w"], 0.0)).astype(int)
    assert np.array_equal(a0, shut)
    wide = np.asarray(ps2.jaw_flap(im, A["mouth"], A["mouth_w"], 1.0)).astype(int)
    half = np.asarray(ps2.jaw_flap(im, A["mouth"], A["mouth_w"], 0.5)).astype(int)
    dw, dh = np.abs(wide - a0).sum(), np.abs(half - a0).sum()
    assert dw > dh > 0
    # the change sits around the mouth, not elsewhere
    ys, xs = np.nonzero(np.abs(wide - a0).sum(-1))
    assert abs(ys.mean() - A["mouth"][1]) < im.height * 0.1
    bl = np.asarray(ps2.blink(im, A["eyes"], A["eye_dx"], A["eye_w"])).astype(int)
    ys, xs = np.nonzero(np.abs(bl - a0).sum(-1))
    assert len(ys) and abs(ys.mean() - A["eyes"][1]) < im.height * 0.06


def test_stiff_head_snaps_and_holds():
    a = ps2.stiff_head(0.30, seed=-3); b = ps2.stiff_head(0.70, seed=-3)
    assert a[1] == b[1]                                             # held between snaps (negative seed is fine)
    rots = {round(ps2.stiff_head(k * 0.75 + 0.5, seed=2)[1], 4) for k in range(6)}
    assert len(rots) > 2 and all(abs(r) <= 2.2 + 1e-6 for r in rots)
    assert ps2.stiff_head(1.0, level=0.0)[0] == 0
    moved = ps2.head_move(_face(), ps2._px({}, (180, 320))["head"], 3, 2.0)
    assert moved.size == (180, 320)
    flat = ps2.head_move(Image.new("RGBA", (180, 320), (150, 150, 150, 255)), (60, 60, 120, 150), 4, 2.2)
    assert np.asarray(flat.convert("RGB")).min() > 140            

def _tone(path, d):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=200:d={d}",
                    "-af", "volume='abs(sin(2*PI*3*t))':eval=frame", "-ar", "16000", "-ac", "1", str(path)], check=True)


def test_render_skit_smoke_writes_motion_json(tmp_path):
    (tmp_path / "vo").mkdir()
    _tone(tmp_path / "vo" / "s00.wav", 0.8); _tone(tmp_path / "vo" / "s01.wav", 0.6)
    P = {"width": 180, "height": 320, "fps": 12, "scenes": [
        {"shot": 1, "speaker": "A", "cap": "The *slow* lane?!", "vo": "The slow lane?!", "on": "slow"},
        {"shot": 2, "speaker": "B", "cap": "Mm. Rules.", "vo": "Mm. Rules."}]}
    T = {"fps": 12, "duration": 2.4, "frames": 29, "scenes": [
        {"t": 0.0, "d": 1.0, "off": 0.05, "vo": 0.8}, {"t": 1.0, "d": 1.4, "off": 0.45, "vo": 0.6}]}
    (tmp_path / "project.json").write_text(json.dumps(P)); (tmp_path / "timing.json").write_text(json.dumps(T))
    with pytest.raises(FileNotFoundError):
        ps2.render_skit(str(tmp_path))                              # no stills and no placeholder flag -> refuse
    out = ps2.render_skit(str(tmp_path), placeholder=True)
    assert os.path.getsize(out) > 1000
    M = json.load(open(tmp_path / "motion.json"))
    assert set(M["chars"]) == {"A", "B"} and sum(len(v) for v in M["chars"].values()) == 29
    talk = [r for r in M["chars"]["A"] if r[6]]
    assert len({r[4] for r in talk}) >= 2                          # lips move
    pngs = ps2.render_skit(str(tmp_path), placeholder=True, stills_at=[0.5, 1.5])
    assert all(Image.open(p).size == (180, 320) for p in pngs)


def test_long_line_keeps_jabbing_between_last_keys(tmp_path):
    """LEGACY acting (acting='legacy'): a -> b -> c then c <-> b emphasis jabs."""
    (tmp_path / "project.json").write_text("{}")
    sc = {"shot": 1, "speaker": "A", "cap": "Mm. That is the rule here, every single day.", "vo": "x"}
    ts = {"t": 0.0, "d": 5.0, "off": 0.45, "vo": 4.2}
    s = ps2.Shot(str(tmp_path), 0, sc, ts, (90, 160), placeholder=True, acting="legacy")
    seq = [s.track(t)[0] for t in [x / 12 for x in range(60)]]
    after = seq[seq.index(sc.get("stills", s.keys)[2]):]
    assert seq[0].endswith("_a.png") and {k[-5] for k in after} == {"b", "c"}       # c <-> b emphasis after landing
    runs, cur = [], 1
    for x, y in zip(after, after[1:]):
        if x == y: cur += 1
        else: runs.append(cur); cur = 1
    assert max(runs + [cur]) / 12 <= 1.6                                              # after landing: no hold past ~1.5 s


def test_default_acting_is_hard_swap_hold_no_mid_key(tmp_path):
    """Rigpop Talk default: a -> c (no mid key b) held 1.1-2.2 s, back to a; swaps never under 1 s apart."""
    (tmp_path / "project.json").write_text("{}")
    sc = {"shot": 1, "speaker": "A", "cap": "Mm. That is the rule here, every single day.", "vo": "x"}
    ts = {"t": 0.0, "d": 8.0, "off": 0.45, "vo": 7.2}
    s = ps2.Shot(str(tmp_path), 0, sc, ts, (90, 160), placeholder=True)
    seq = [s.track(t)[0] for t in [x / 24 for x in range(8 * 24)]]
    assert seq[0].endswith("_a.png") and not any(k.endswith("_b.png") for k in seq)
    assert any(k.endswith("_c.png") for k in seq)
    sw = [i for i in range(1, len(seq)) if seq[i] != seq[i - 1]]
    assert all((b - a) / 24 >= 1.1 - 1e-6 for a, b in zip(sw, sw[1:]))
    holds = [(b - a) / 24 for a, b in zip(sw, sw[1:]) if seq[a].endswith("_c.png")]
    assert holds and all(1.1 - 0.05 <= h <= 2.2 + 0.05 for h in holds)


def test_plate_life_is_smooth_and_registered():
    """whole-still life: jaw flap painted first, then one transform; consecutive frames move sub-pixel, no border."""
    im = _face().convert("RGBA")
    a = np.asarray(ps2.plate_life(im, 1.00, 0.4)).astype(float)
    b = np.asarray(ps2.plate_life(im, 1.0 + 1 / 24, 0.4)).astype(float)
    assert a.shape == b.shape and a[..., 3].min() == 255                  # overscan + replicate: no transparent edge
    assert np.abs(a - b).mean() < 3.0                                       # smooth: tiny change frame to frame


def test_scene_host_pack_drawn_by_talker(tmp_path):
    (tmp_path / "vo").mkdir(); _tone(tmp_path / "vo" / "s00.wav", 1.6)
    (tmp_path / "vo" / "s00.words.json").write_text(json.dumps([{"w": "Namaste", "start": 0.0, "end": 0.5}, {"w": "doston", "start": 0.55, "end": 1.4}]))
    P = {"width": 180, "height": 320, "fps": 12, "scenes": [{"shot": 1, "speaker": "Doc", "cap": "Namaste doston", "vo": "Namaste doston",
         "host": {"pack": "hosts/dentist", "x": 0.5, "y": 1.0, "h": 0.7}}]}
    T = {"fps": 12, "duration": 2.0, "frames": 24, "scenes": [{"t": 0.0, "d": 2.0, "off": 0.1, "vo": 1.6}]}
    (tmp_path / "project.json").write_text(json.dumps(P)); (tmp_path / "timing.json").write_text(json.dumps(T))
    ps2.render_skit(str(tmp_path), placeholder=True)
    rows = json.load(open(tmp_path / "motion.json"))["chars"]["Doc"]
    assert {r[1] for r in rows} >= {"shot01:wave"} and all(r[7]["host"] and r[7]["life"] and "bbox" in r[7] for r in rows)
