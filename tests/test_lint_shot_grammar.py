"""Shot grammar warnings in scripts/lint.py (docs/CAMERA.md): angle / size / reaction are optional and only WARN."""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINT = os.path.join(ROOT, "scripts", "lint.py")
SRC = os.path.join(ROOT, "examples", "painted-duet")


def lint(d):
    r = subprocess.run([sys.executable, LINT, str(d), "--json"], capture_output=True, text=True)
    out = json.loads(r.stdout)
    return r.returncode, out["errors"], out["warnings"]


def project(tmp_path, scenes):
    d = tmp_path / "duet"
    shutil.copytree(SRC, d)
    P = json.load(open(d / "project.json", encoding="utf-8"))
    P["scenes"] = scenes
    P["look"]["reuse_reason"] = "test copy of the example"   # anti-clone is not what this tests
    (d / "project.json").write_text(json.dumps(P, ensure_ascii=False), encoding="utf-8")
    return d


def scene(**kw):
    return dict({"secs": 4, "action": "Sharmaji sips the chai"}, **kw)


def test_no_keys_no_grammar_warnings(tmp_path):
    rc, E, W = lint(project(tmp_path, [scene() for _ in range(5)]))
    assert rc == 0, E
    assert not any("CAMERA.md" in w for w in W), W


def test_grammar_warnings_but_lint_passes(tmp_path):
    scenes = [scene(angle="eye", size="WS"),
              scene(angle="eye", size="WS"),             # same angle + size as the shot before
              scene(angle="low", size="MCU"),
              scene(angle="sideways", size="XL"),        # unknown values
              scene(angle="high", size="CU")]            # 0 reaction shots in 5 scenes
    rc, E, W = lint(project(tmp_path, scenes))
    assert rc == 0, E
    g = [w for w in W if "CAMERA.md" in w]
    assert any(w.startswith("s01: same angle + size") for w in g), g
    assert any('unknown angle "sideways"' in w for w in g), g
    assert any('unknown size "XL"' in w for w in g), g
    assert any("reaction shot" in w for w in g), g
    assert not any(w.startswith("s02: same angle") for w in g)


def test_good_coverage_is_quiet(tmp_path):
    scenes = [scene(angle="eye", size="WS"), scene(angle="ots", size="MS"),
              scene(angle="eye", size="CU", reaction=True), scene(angle="low", size="MCU"),
              scene(angle="high", size="ECU", reaction=True)]
    rc, E, W = lint(project(tmp_path, scenes))
    assert rc == 0, E
    assert not any("CAMERA.md" in w for w in W), W
