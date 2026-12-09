"""Sound and assembly: seamless ambience loop, music ducking and the pre-twist drop-out, karaoke captions,
per-beat voice cadence."""
import numpy as np

from engine import audio_mix as M
from engine import composer
from engine import voice_align as V


def test_ambience_loops_seamlessly():
    for kind in ("suburb_evening", "night_wind", "town_hum"):
        a = M.ambience(kind, 4.0, seed=1)
        assert len(a) == 4 * M.SR
        seam = np.abs(np.concatenate([a[-480:], a[:480]]))
        assert seam.max() < 4 * np.abs(a).mean() + 1e-3       # no click where the end meets the start
        assert np.abs(a).max() > 0                             # never dead air


def test_music_ducks_under_voice_and_drops_out_for_the_twist(monkeypatch):
    n = 6 * M.SR
    monkeypatch.setattr(M, "decode", lambda path, sr=M.SR: np.full(8 * M.SR, 0.5, np.float32))
    voice = np.zeros(n, np.float32)
    voice[M.SR:2 * M.SR] = 0.5 * np.sin(np.arange(M.SR) * 0.05)           # speech 1-2 s
    import pathlib
    monkeypatch.setattr(pathlib.Path, "glob", lambda self, pat: iter([self / "x.wav"]))
    m = M.music_bed("x", 6.0, voice, {"start": 3.0, "end": 3.85}, [])
    gap, speech, pause = (np.abs(m[int(a * M.SR):int(b * M.SR)]).mean() for a, b in ((0.2, 0.8), (1.3, 1.7),
                                                                                       (3.3, 3.7)))
    assert speech < gap * 0.7                                  # ducked under the voice
    assert pause < speech * 0.2                                # silence before the twist


def test_place_pans_and_clips_safely():
    bus = np.zeros((M.SR, 2))
    M.place(bus, np.ones(100), 0.5, 0.0, pan=-1.0)
    assert bus[:, 0].sum() > 0 and abs(bus[:, 1].sum()) < 1e-9
    M.place(bus, np.ones(M.SR), 0.99, 0.0)                    # runs past the end: truncated, no error
    M.place(bus, np.ones(100), -0.001, 0.0)


def test_karaoke_captions_highlight_each_word_at_the_layout_position():
    plan = {"captions": [{"t0": 1.0, "t1": 2.0, "words": [
        {"id": "w1", "text": "secrets", "t0": 1.0, "t1": 1.3}, {"id": "w2", "text": "turn", "t0": 1.3, "t1": 1.6},
        {"id": "w3", "text": "into", "t0": 1.6, "t1": 1.8}]}]}
    s = composer.ass(plan, [0.55])
    events = [l for l in s.splitlines() if l.startswith("Dialogue:")]
    assert len(events) == 3
    assert all(f"\\pos(" in e and f",{int(0.55 * composer.H)})" in e for e in events)
    assert all(e.count(composer.YELLOW) == 1 for e in events)
    assert "SECRETS" in events[0] and "\\t(0,90" in events[0]  # pop-in on the first word


def test_cadence_escalates_and_the_last_line_is_punchy():
    lines = [{"id": f"l{i}", "beat": b} for i, b in enumerate(["b1", "b2", "b3", "b4", "b5", "b6", "b7", "b7"])]
    kinds = {"b1": "hook", "b2": "exception", "b3": "escalation", "b4": "escalation", "b5": "escalation",
             "b6": "twist", "b7": "punchline"}
    cad = V.cadence(lines, kinds)
    esc = [cad[i][0] for i in (2, 3, 4)]
    assert esc == sorted(esc) and esc[0] < esc[-1]
    assert cad[5][0] < 1.0                                     # the twist is delivered slower
    assert cad[-1] == V.FINAL_LINE and cad[-1][1] > cad[-2][1]
