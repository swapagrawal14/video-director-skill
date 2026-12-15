"""scripts/ps2_skit.py: skit rules (check), plan -> project.json + prompts that pass lint, sync -> animation_plan.json +
ps2_words.json, captions (one event per shot, on the cuts). Offline: tone wavs stand in for the voices."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS = os.path.join(ROOT, "scripts", "ps2_skit.py")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import ps2_skit as K  # noqa: E402

CAST = {"cast": [
    {"id": "OM", "name": "Om", "role": "straight", "look": "grey suit", "voice_env": "TEST_V_OM", "speed": 0.9,
     "edge_voice": "en-IN-PrabhatNeural", "edge_rate": "-10%"},
    {"id": "RIA", "name": "Ria", "role": "loud", "look": "yellow raincoat"},
    {"id": "JAY", "name": "Jay", "role": "loud", "look": "green tracksuit"},
    {"id": "BUA", "name": "Bua", "role": "wildcard", "look": "pink sari"}]}

ROWS = [("JAY", "Why is the *trolley* moving by itself?!"), ("RIA", "Om, the self checkout is yelling at me!"),
        ("OM", "Mm. Unexpected item in the bagging area. That is the rule."),
        ("JAY", "The item is my hand! My HAND is the item!"), ("BUA", "Beta, they gave me a free cake again today."),
        ("RIA", "Why does she get *cake*?! We have been here an hour!"), ("OM", "Mm. Loyal customers get cake. It is policy."),
        ("JAY", "The machine just called security on my banana!"), ("RIA", "Om, there are three guards running at us!"),
        ("BUA", "Beta, the guards are carrying my cake for me."), ("JAY", "They are *escorting* the cake out to her car!"),
        ("OM", "Mm. Shouting customers are scanned twice. Also policy."),
        ("RIA", "Twice?! We will be here until closing time!"), ("JAY", "Please! Take my banana! Take the *trolley* too!"),
        ("RIA", "Om, how are you so calm right now?"), ("OM", "Mm. I ordered online. I only came for the cake.")]


def skit_md(rows=ROWS, title="The self checkout has rules...", callback="5 -> 16"):
    L = [f"# {title}", "", "setting: a bright 2000s supermarket with four self checkouts and a flickering sign"]
    if callback: L.append(f"callback: {callback}")
    L += ["", "| # | who | line | camera | expression | detail | action | on |", "|---|---|---|---|---|---|---|---|"]
    for i, (w, l) in enumerate(rows, 1):
        L.append(f"| {i} | {w} | {l} | close-up | wide-eyed | the checkout | points at the screen | |")
    return "\n".join(L) + "\n"


@pytest.fixture()
def skit(tmp_path):
    d = tmp_path / "skit"; d.mkdir()
    (d / "skit.md").write_text(skit_md(), encoding="utf-8"); (d / "cast.json").write_text(json.dumps(CAST))
    return d


def _check(md, cast=CAST):
    _, by = None, {c["id"]: c for c in cast["cast"]}
    return K.check(K.parse_skit_md(md), by)


def test_parse_and_check_passes(skit):
    S = K.parse_skit_md((skit / "skit.md").read_text())
    assert S["title"].endswith("...") and len(S["shots"]) == 16 and S["callback"] == [5, 16]
    assert S["shots"][0]["who"] == "JAY" and S["shots"][0]["action"] == "points at the screen"
    E, W, info = _check((skit / "skit.md").read_text())
    assert E == [], E
    assert 40 <= info["seconds"] <= 80
    r = subprocess.run([sys.executable, PS, "check", str(skit)], capture_output=True, text=True)
    assert r.returncode == 0 and "SKIT CHECK PASSED" in r.stdout


def test_words_ignore_shout_markers():
    assert K.words("The *slow* lane?!") == ["The", "slow", "lane?!"]
    assert K.words("Mm. [NO].") == ["Mm.", "NO."]


@pytest.mark.parametrize("mutate, needle", [
    (lambda r: r[:12] + r[-1:], "13 shots"),
    (lambda r: r + [("RIA", "One more line for the road!")] * 3, "19 shots"),
    (lambda r: [("JAY", "Why?!")] + r[1:], "1 words"),
    (lambda r: r[:-1] + [("RIA", "Mm. We are leaving with nothing at all.")], "the straight man ends the scene cold"),
    (lambda r: r[:-1] + [("OM", "Mm. I ordered online. Only came for the cake?")], "end cold"),
    (lambda r: [(w, l.replace("Mm.", "Fine.")) for w, l in r], 'never says "Mm."'),
    (lambda r: r[:2] + [("OM", "Mm. That is the *RULE* here.")] + r[3:], "shouts"),
])
def test_check_catches_rule_breaks(mutate, needle):
    E, _, _ = _check(skit_md(mutate(list(ROWS))))
    assert any(needle in e for e in E), E


def test_check_title_callback_and_cast():
    assert any("title" in e for e in _check(skit_md(title="Rules..."))[0])
    assert any("title" in e for e in _check(skit_md(title="The self checkout has rules"))[0])
    assert any("callback" in e for e in _check(skit_md(callback="3 -> 16"))[0])          # no shared word
    E, _, info = _check(skit_md(callback=None))                                           # auto-detected
    assert not any("callback" in e for e in E) and info["callback"]
    bad = {"cast": [dict(c, role="loud") if c["id"] == "BUA" else c for c in CAST["cast"]]}
    assert any("1 straight, 2 loud, 1 wildcard" in e for e in _check(skit_md(), bad)[0])
    short = [(w, " ".join(l.split()[:3])) for w, l in ROWS]
    assert any("about 60 s" in e for e in _check(skit_md(short, callback=None))[0])


def test_plan_writes_project_and_prompts_that_lint(skit, tmp_path):
    out = tmp_path / "proj"
    r = subprocess.run([sys.executable, PS, "plan", str(skit / "skit.md"), "-o", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    P = json.load(open(out / "project.json", encoding="utf-8"))
    assert P["width"] == 1080 and P["height"] == 1920 and P["outro_tail"] == 0.8 and P["burn_captions"] == "captions.ass"
    L = P["look"]
    assert L["title_motion"] == "none" and L["captions_preset"] == "ps2" and L["reuse_reason"]
    sc = P["scenes"]
    assert len(sc) == 16 and all("cap" in s and "sub" not in s and s["action"] for s in sc)
    assert sc[0]["lead"] == 0.05 and sc[0]["hold"] == 0.1 and sc[2]["lead"] == 0.45            # "Mm." gets a beat first
    assert sc[2]["voice_env"] == "TEST_V_OM" and sc[2]["speed"] == 0.9 and sc[2]["edge_voice"] == "en-IN-PrabhatNeural"
    assert sc[0]["vo"] == "Why is the trolley moving by itself?!" and "*trolley*" in sc[0]["cap"]
    assert sc[0]["stills"] == [f"stills/shot01_{k}.png" for k in "abc"]
    for k in "abc": assert (out / "prompts" / f"shot07_{k}.txt").exists()
    a = (out / "prompts" / "shot07_a.txt").read_text(); b = (out / "prompts" / "shot07_b.txt").read_text()
    assert "PlayStation 2" in a and "grey suit" in a and "Mouth closed" in a and "No text" in a
    assert "Same framing" in b and "stills/shot07_a.png" in b
    assert (out / "prompts" / "cast_om.txt").exists() and "ALL.md" in os.listdir(out / "prompts")
    assert not any("TEST_V_OM=" in open(out / "project.json").read() for _ in [0])           # env NAME only, no ids
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "lint.py"), str(out), "--pre-build"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    r = subprocess.run([sys.executable, PS, "check", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    r = subprocess.run([sys.executable, PS, "plan", str(skit / "skit.md"), "-o", str(out)], capture_output=True, text=True)
    assert r.returncode != 0 and "exists" in (r.stderr + r.stdout)                         # never overwrites silently


def test_plan_refuses_a_broken_skit(tmp_path):
    d = tmp_path / "s"; d.mkdir(); (d / "cast.json").write_text(json.dumps(CAST))
    (d / "skit.md").write_text(skit_md(ROWS[:10] + ROWS[-1:]))
    r = subprocess.run([sys.executable, PS, "plan", str(d), "-o", str(tmp_path / "p")], capture_output=True, text=True)
    assert r.returncode != 0 and "11 shots" in r.stdout


def _tone(path, d):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=200:d={d}", "-ar", "16000", "-ac", "1", str(path)], check=True)


def test_sync_and_captions_offline(skit, tmp_path):
    out = tmp_path / "proj"
    assert subprocess.run([sys.executable, PS, "plan", str(skit), "-o", str(out)], capture_output=True).returncode == 0
    P = json.load(open(out / "project.json", encoding="utf-8"))
    for i, s in enumerate(P["scenes"]):
        _tone(out / "vo" / f"s{i:02d}.wav", 0.25 * len(s["vo"].split()))
    (out / "vo" / "s00.words.json").write_text(json.dumps([{"word": w, "start": 0.25 * k, "end": 0.25 * k + 0.2}
                                                            for k, w in enumerate(P["scenes"][0]["vo"].split())]))
    assert K.link_shot_wavs(str(out), P) == 16 and (out / "vo" / "shot16.wav").exists()
    r = subprocess.run([sys.executable, PS, "sync", str(out)], capture_output=True, text=True)       # runs build_timing first
    assert r.returncode == 0, r.stderr + r.stdout
    T = json.load(open(out / "timing.json"))
    assert T["scenes"][2]["off"] == 0.45 and T["scenes"][0]["off"] == 0.05
    A = json.load(open(out / "animation_plan.json"))
    assert len(A["shots"]) == 16 and all(s["method"] == "posepack" and len(s["drawings"]) == 3 and s["acting"] for s in A["shots"])
    for x, y in zip(A["shots"], A["shots"][1:]): assert abs(x["t"][1] - y["t"][0]) < 1e-6                   # hard cuts, no gaps
    Wd = json.load(open(out / "ps2_words.json", encoding="utf-8"))
    assert {w["shot"] for w in Wd} == set(range(1, 17)) and Wd[1]["start"] == pytest.approx(0.05 + 0.25)
    r = subprocess.run([sys.executable, PS, "captions", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    ev = [l for l in open(out / "captions.ass", encoding="utf-8").read().splitlines() if l.startswith("Dialogue:")]
    assert len(ev) == 16 and "TROLLEY" in ev[0] and ev[-1].endswith("Mm. I ordered online. I only came for the cake.")
    assert ev[0].split(",")[1] == "0:00:00.00"


def test_music_filter_and_anchor_cover_math():
    f = K.slow_reverb_filter(61.5, 0.85)
    assert "asetrate=37485" in f and "aecho" in f and "atrim=0:61.500" in f
    s, ox, oy = K._cover_box(1080, 1080, 1080, 1920)                  # square still covered into 9:16
    assert s == pytest.approx(1920 / 1080) and oy == 0 and ox > 0
