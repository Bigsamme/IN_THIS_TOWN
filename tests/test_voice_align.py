"""Fast tests use synthetic audio and fake whisper output. The real Kokoro + faster-whisper run is marked slow:
    RUN_SLOW=1 .venv/bin/pytest tests/test_voice_align.py"""
import json
import math
import os

import numpy as np
import pytest

from engine import script_gen as g
from engine import voice_align as va

SR = 24000


def tone(s, f=220.0, amp=0.3):
    t = np.arange(int(s * SR)) / SR
    return (amp * np.sin(2 * np.pi * f * t)).astype(np.float32)


def silence(s):
    return np.zeros(int(s * SR), np.float32)


def test_trim_silence_shortens_inner_gaps_and_strips_edges():
    x = np.concatenate([silence(0.5), tone(0.4), silence(1.2), tone(0.4), silence(0.6)])
    y = va.trim_silence(x, SR, 0.25)
    # 0.8 s of tone + one gap cut to 0.25 s + small edge pads
    assert 1.0 <= len(y) / SR <= 1.2
    assert va.trim_silence(silence(1.0), SR, 0.25).size == 0


def test_atempo_speeds_up_and_resamples():
    y = va.atempo(tone(2.0), SR, 1.25, 48000)
    assert abs(len(y) / 48000 - 1.6) < 0.03


def _windows():
    v = va.voice_settings()
    lines = [{"id": "l001", "beat": "b01", "speaker": "narrator", "text": "In this town, dogs run the bank.",
              "twist": False},
             {"id": "l002", "beat": "b02", "speaker": "narrator", "text": "Until one day it happened to me.",
              "twist": True}]
    clips = [tone(1.5, amp=0.5), tone(1.5, amp=0.5)]
    audio, windows, twist = va.build_track(lines, clips, SR, v)
    return v, audio, windows, twist


def test_build_track_inserts_exact_twist_pause():
    v, audio, windows, twist = _windows()
    assert twist and abs((twist["end"] - twist["start"]) - v["twist_pause_s"]) < 1e-3
    assert abs(windows[1]["start"] - twist["end"]) < 1e-3
    assert abs(np.abs(audio).max() - 0.89) < 1e-3


def _heard(windows, drop=(), swap=None):
    """Fake whisper words spread evenly over each line window."""
    heard = []
    for w in windows:
        toks = w["text"].split()
        step = (w["end"] - w["start"]) / len(toks)
        for i, tok in enumerate(toks):
            if (w["id"], i) in drop:
                continue
            word = swap.get((w["id"], i), tok) if swap else tok
            heard.append({"word": word, "start": w["start"] + i * step, "end": w["start"] + (i + 0.8) * step,
                          "prob": 0.9})
    return heard


def test_align_matches_and_interpolates():
    v, audio, windows, twist = _windows()
    heard = _heard(windows, drop={("l001", 3)}, swap={("l002", 1): "won"})
    words, ratio = va.align(windows, heard)
    assert len(words) == 14 and abs(ratio - 12 / 14) < 1e-6
    assert [w["id"] for w in words] == [f"w{i:04d}" for i in range(1, 15)]
    missed = [w for w in words if not w["matched"]]
    assert {w["text"] for w in missed} == {"dogs", "one"}
    for w in words:                                   # every word inside its own line
        win = next(x for x in windows if x["id"] == w["line"])
        assert win["start"] - 1e-6 <= w["start"] <= w["end"] <= win["end"] + va.MIN_WORD_S
    assert all(a["end"] <= b["start"] + 1e-9 for a, b in zip(words, words[1:]))


def _timings():
    v, audio, windows, twist = _windows()
    words, ratio = va.align(windows, _heard(windows))
    va.add_frames(words, 30)
    return v, {"duration": len(audio) / SR, "fps": 30, "words": words, "match_ratio": ratio, "twist": twist,
               "lines": windows, "format": None}


def test_verify_accepts_good_and_flags_bad():
    v, t = _timings()
    assert va.verify(t, v) == []
    assert all(w["start_frame"] == math.floor(w["start"] * 30) for w in t["words"])
    bad = json.loads(json.dumps(t))
    bad["twist"]["end"] = bad["twist"]["start"] + 0.4
    bad["match_ratio"] = 0.5
    bad["words"][3]["start"] = bad["words"][2]["start"] - 0.5
    probs = " ".join(va.verify(bad, v))
    assert "twist pause" in probs and "confirmed only" in probs and "starts before" in probs


def test_verify_flags_wrong_running_time():
    v, t = _timings()
    t["format"] = "punchline"                       # 4 s of audio is no 45-60 s Short
    assert any("running" in p or "runs" in p for p in va.verify(t, v))


@pytest.mark.skipif(not os.environ.get("RUN_SLOW"), reason="real Kokoro + whisper run; set RUN_SLOW=1")
def test_end_to_end_kokoro_whisper(tmp_path):
    s = g.template_script("In this town, secrets turn into mice", "punchline", 0)
    g.write_episode(s, tmp_path)
    t = va.run(tmp_path, "kokoro")
    assert t["verified"], t["problems"]
    assert len(t["words"]) == s["words"]
    assert (tmp_path / "voice.wav").exists() and (tmp_path / "timings.json").exists()
