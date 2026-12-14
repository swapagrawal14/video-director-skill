"""TTS scripts without network: Cartesia voice resolution, request body, SSE parsing, skip/dry-run; Edge per-scene params."""
import base64
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import tts_cartesia as tc  # noqa: E402
import tts_free as tf  # noqa: E402

TC = os.path.join(ROOT, "scripts", "tts_cartesia.py")


def test_resolve_voice_order():
    env = {"CARTESIA_VOICE_ID": "global", "V_STRAIGHT": "straight"}
    assert tc.resolve_voice({"voice_id": "x"}, {}, env)[0] == "x"
    assert tc.resolve_voice({"voice_env": "V_STRAIGHT"}, {}, env) == ("straight", "$V_STRAIGHT")
    assert tc.resolve_voice({"voice_env": "V_MISSING"}, {"voice_id": "proj"}, env)[0] == "proj"
    assert tc.resolve_voice({"voice_env": "V_MISSING"}, {}, env)[0] == "global"
    v, why = tc.resolve_voice({"voice_env": "V_MISSING"}, {}, {})
    assert v is None and "V_MISSING" in why


def test_build_body_speed_and_timestamps():
    b = tc.build_body("Mm.", "vid", {}, {"speed": 0.85}, "en", timestamps=True)
    assert b["voice"] == {"mode": "id", "id": "vid"} and b["generation_config"]["speed"] == 0.85
    assert b["add_timestamps"] and b["add_phoneme_timestamps"] and b["output_format"]["container"] == "raw"
    b = tc.build_body("Hi", "vid", {"tts_model": "sonic-3"}, {"speed": 1.0, "language": "hi"}, "en")
    assert "generation_config" not in b and "add_timestamps" not in b and b["language"] == "hi" and b["model_id"] == "sonic-3"
    assert tc.build_body("x", "v", {}, {"speed": 9}, "en")["generation_config"]["speed"] == 1.5


def test_parse_sse_audio_words_phonemes():
    pcm = b"\x01\x00\x02\x00" * 10
    lines = [b": ping", ("data: " + json.dumps({"type": "chunk", "data": base64.b64encode(pcm[:20]).decode()})).encode(),
             "data: " + json.dumps({"type": "chunk", "data": base64.b64encode(pcm[20:]).decode()}),
             "data: " + json.dumps({"type": "timestamps", "word_timestamps": {"words": ["Mm.", "Rules."], "start": [0.0, 0.6], "end": [0.4, 1.1]}}),
             "data: " + json.dumps({"type": "phoneme_timestamps", "phoneme_timestamps": {"phonemes": ["m", "r"], "start": [0.0, 0.6], "end": [0.4, 0.7]}}),
             "data: " + json.dumps({"type": "done", "done": True})]
    a, w, p = tc.parse_sse(lines)
    assert a == pcm and [x["word"] for x in w] == ["Mm.", "Rules."] and p[1] == {"p": "r", "start": 0.6, "end": 0.7}
    try:
        tc.parse_sse(['data: {"type": "error", "error": "bad voice"}']); assert False
    except RuntimeError as e:
        assert "bad voice" in str(e)


def _proj(tmp_path, scenes):
    (tmp_path / "project.json").write_text(json.dumps({"scenes": scenes})); return tmp_path


def test_cli_skip_existing_and_dry_run_need_no_key(tmp_path):
    d = _proj(tmp_path, [{"vo": "Mm.", "speaker": "DEV", "voice_env": "PS2_TEST_VOICE_DEV"}, {"vo": ""}])
    env = {k: v for k, v in os.environ.items() if not k.startswith("CARTESIA")}
    r = subprocess.run([sys.executable, TC, str(d), "--dry-run"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "missing $PS2_TEST_VOICE_DEV" in r.stdout and "s01" not in r.stdout
    (d / "vo").mkdir(exist_ok=True); tc.write_wav(str(d / "vo" / "s00.wav"), b"\x00\x00" * 100)
    r = subprocess.run([sys.executable, TC, str(d), "--skip-existing"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "skip" in r.stdout
    r = subprocess.run([sys.executable, TC, str(d)], capture_output=True, text=True, env=env)
    assert r.returncode != 0 and "PS2_TEST_VOICE_DEV" in (r.stderr + r.stdout)    # missing voice named, never guessed


def test_edge_params_scene_cast_default():
    m = {"DEV": {"voice": "en-IN-PrabhatNeural", "rate": "-10%", "pitch": "-8Hz"}, "DEFAULT": {"voice": "en-IN-NeerjaNeural"}}
    assert tf.edge_params({"speaker": "Dev"}, None, m) == ("en-IN-PrabhatNeural", "-10%", "-8Hz")
    assert tf.edge_params({"speaker": "Dev", "edge_rate": "+5%"}, None, m)[1] == "+5%"
    assert tf.edge_params({"speaker": "X", "edge_voice": "hi-IN-MadhurNeural", "edge_pitch": "+10Hz"}, None, m) == ("hi-IN-MadhurNeural", "+0%", "+10Hz")
    assert tf.edge_params({"speaker": "X"}, None, m)[0] == "en-IN-NeerjaNeural"
    class A: voice, rate, pitch = "en-US-AndrewMultilingualNeural", "+3%", "+0Hz"
    assert tf.edge_params({"speaker": "X"}, A, m)[:2] == ("en-US-AndrewMultilingualNeural", "+3%")


def test_voices_json_edge_section():
    V = json.load(open(os.path.join(ROOT, "voices.json"), encoding="utf-8"))
    assert "DEFAULT" in V["_edge"] and all("voice" in v for v in V["_edge"].values())
    assert tf.load_edge_map() == V["_edge"]
