"""Director + QA on a synthetic episode (template script, evenly spaced word times; no TTS, no Blender):
staging rules (rule of three, deadpan, twist hold, prop drop, loop), plus QA catching injected continuity,
camera and caption faults."""
import copy
import json
import math

import pytest

from engine import camera_rig as C
from engine import director as D
from engine import qa_validator as Q
from engine import script_gen


def fake_timings(script, fps=30, word_s=0.27, gap=0.12, twist_pause=0.85):
    t, lines, words, twist = 0.05, [], [], None
    n = 0
    for i, l in enumerate(script["lines"]):
        if i:
            g = twist_pause if l["twist"] else gap
            if l["twist"]:
                twist = {"line": l["id"], "start": round(t, 3), "end": round(t + g, 3)}
            t += g
        t0 = t
        for w in l["text"].split():
            n += 1
            words.append({"id": f"w{n:04d}", "text": w, "line": l["id"], "beat": l["beat"], "start": round(t, 3),
                          "end": round(t + word_s * 0.9, 3), "conf": 1.0, "matched": True})
            t += word_s
        lines.append({"id": l["id"], "beat": l["beat"], "speaker": l["speaker"], "text": l["text"],
                      "twist": l["twist"], "start": round(t0, 3), "end": round(t, 3)})
    t += 0.35
    return {"duration": round(t, 3), "fps": fps, "frames": int(t * fps) + 1, "twist": twist, "lines": lines,
            "words": words}


@pytest.fixture(scope="module")
def episode(tmp_path_factory):
    ep = tmp_path_factory.mktemp("ep")
    script = script_gen.template_script("In this town, secrets turn into mice", "punchline", seed=0)
    (ep / "script.json").write_text(json.dumps(script))
    (ep / "timings.json").write_text(json.dumps(fake_timings(script)))
    plan, report = D.build(ep, picks={}, n_variants=4)
    (ep / "plan.json").write_text(json.dumps(plan))
    return ep, plan, report, script


def test_plan_covers_every_frame_with_one_shot(episode):
    _ep, plan, report, _s = episode
    shots = plan["shots"]
    assert shots[0]["t0"] == 0.0 and abs(shots[-1]["t1"] - plan["duration"]) < 1e-6
    assert all(abs(a["t1"] - b["t0"]) < 1e-9 for a, b in zip(shots, shots[1:]))
    assert all(r["ok"] for r in report if r["shot"] >= 0)


def test_cuts_land_on_words(episode):
    _ep, plan, _r, _s = episode
    starts = [w["start"] for w in json.loads((_ep / "timings.json").read_text())["words"]]
    cuts = [s["t0"] for s in plan["shots"][1:]]
    on_word = [c for c in cuts if min(abs(c + D.CUT_LEAD_S - w) for w in starts) < 0.12]
    assert len(on_word) >= 0.8 * len(cuts)


def test_rule_of_three_escalates(episode):
    _ep, plan, _r, _s = episode
    gags = [e for e in plan["rule_events"]][1:4]                  # after the hook's event
    assert [e["count"] for e in gags] == [1, 2, 5]
    assert gags[0]["scale"] < gags[1]["scale"] < gags[2]["scale"]
    order = ["wide", "medium", "medium_close", "close", "extreme_close"]
    react = []
    for i in (1, 2, 3):
        rs = [s for s in plan["shots"] if s.get("beat") == f"gag{i}" and s["subjects"] == ["red"]]
        react.append(max(order.index(s.get("fix", {}).get("framing_from", s["framing"])) for s in rs))
    assert react == sorted(react) and react[0] < react[-1]
    mean = []
    for i in (1, 2, 3):
        d = [s["t1"] - s["t0"] for s in plan["shots"] if s.get("beat") == f"gag{i}"]
        mean.append(sum(d) / len(d))
    assert mean[0] > mean[1] > mean[2]                             # snappier cutting each time


def test_deadpan_townsfolk_and_a_locked_off_contrast_shot(episode):
    _ep, plan, _r, _s = episode
    folk = [c for c in plan["characters"] if c["role"] not in ("narrator", "extra")]
    assert all(c["perf"]["energy"] < 0.5 for c in folk)
    names = {c["id"] for c in folk}
    calm = [s for s in plan["shots"] if s.get("beat") == "exception" and s["subjects"]
            and set(s["subjects"]) <= names]
    assert calm and all(C.grammar(s["style"]) == "locked_deadpan" for s in calm)      # the townsfolk shot is locked off


def test_twist_holds_still_through_the_pause_then_hits(episode):
    _ep, plan, _r, _s = episode
    tw = json.loads((_ep / "timings.json").read_text())["twist"]
    k, s = C.shot_at(plan["shots"], (tw["start"] + tw["end"]) / 2)
    assert C.grammar(s["style"]) == "locked_deadpan" and s["subjects"] == ["red"]
    booms = [e["t"] for e in plan["sfx"] if e["kind"] == "boom"]
    assert booms and booms[0] > tw["end"]
    drops = [e for p in plan["props"] for e in p["events"] if e["do"] == "drop"]
    assert drops and abs(drops[0]["t"] - booms[0]) < 0.5


def test_loop_ends_on_the_opening_frame(episode):
    _ep, plan, _r, _s = episode
    first, last = plan["shots"][0], plan["shots"][-1]
    assert first["framing"] == last["framing"] == "establish" and first["waypoint"] == last["waypoint"]
    w = D.world_from_plan(plan)
    a, b = C.solve(first, 0.0, w), C.solve(last, plan["duration"] - 1e-3, w)
    assert math.dist(a["pos"], b["pos"]) < 0.05 and math.dist(a["target"], b["target"]) < 0.05


def test_variants_and_picks(episode):
    _ep, plan, _r, _s = episode
    assert set(plan["variants"]) >= {"hook", "twist"}
    assert all(len(v) == 4 for v in plan["variants"].values())
    picked = D.apply_picks(plan["shots"], plan["variants"], {"twist": 2})
    orig = [s for s in plan["shots"] if s.get("beat") == "twist"]
    new = [s for s in picked if s.get("beat") == "twist"]
    assert [s["t0"] for s in new] == [s["t0"] for s in orig[:len(new)]]   # same cut points
    assert new != orig[:len(new)]
    assert abs(picked[-1]["t1"] - plan["duration"]) < 1e-6


def test_qa_passes_the_plan(episode):
    ep, _plan, _r, _s = episode
    rep = Q.validate(ep)
    assert rep["errors"] == 0, [i for i in rep["items"] if i["level"] == "error"]


def _qa_codes(plan):
    R = Q.Report()
    Q.check_continuity(plan, R, plan["fps"])
    Q.check_camera(plan, D.world_from_plan(plan), R, Q._cfg())
    return {i["code"] for i in R.errors}


def test_qa_catches_continuity_faults(episode):
    _ep, plan, _r, _s = episode
    bad = copy.deepcopy(plan)
    nar = next(c for c in bad["characters"] if c["role"] == "narrator")
    drop_t = next(e["t"] for p in bad["props"] for e in p["events"] if e["do"] == "drop")
    nar["perf"]["actions"].append({"verb": "fumble", "start": drop_t + 3.0, "target": None,
                                   "prop": bad["props"][0]["id"], "release": None, "hold": None})
    nar["perf"]["actions"].append({"verb": "fall_back", "start": 1.0, "target": None, "prop": None,
                                   "release": None, "hold": None})
    bad["props"][0]["events"].append({"t": 2.0, "do": "attach", "who": "mia"})
    bad["continuity"]["lighting"].append({"t": 5.0, "mode": "golden_hour"})
    codes = _qa_codes(bad)
    assert {"CONT_PROP_STATE", "CONT_STATE", "CONT_PROP_OWNER", "CONT_LIGHT"} <= codes


def test_qa_catches_unmotivated_shakes_gaps_and_teleports(episode, monkeypatch):
    _ep, plan, _r, _s = episode
    bad = copy.deepcopy(plan)
    bad["shots"][3]["hits"] = [bad["shots"][3]["t0"] + 0.3]
    bad["shots"][5]["t0"] += 0.2
    assert {"CAM_STYLE", "CUT_GAP"} <= _qa_codes(bad)
    real = Q.A.root_at                                     # a character that jumps 5 m between two frames
    monkeypatch.setattr(Q.A, "root_at", lambda p, t: (real(p, t)[0] + (5.0 if t > 2.0 and p.id == "mia" else 0.0),
                                                      *real(p, t)[1:]))
    R = Q.Report()
    Q.check_continuity(plan, R, plan["fps"])
    assert any(i["code"] == "CONT_TELEPORT" for i in R.errors)


def test_qa_catches_captions_over_faces_and_out_of_the_safe_zone(episode):
    _ep, plan, _r, _s = episode
    w = D.world_from_plan(plan)
    R = Q.Report()
    n = len(plan["captions"])
    Q.check_captions(plan, w, R, Q._cfg(), [0.9] * n)               # in the bottom 20%
    assert any(i["code"] == "CAP_SAFE" for i in R.errors)
    R2 = Q.Report()
    face_y = []
    for ch in plan["captions"]:
        f = C.face_rects(plan, w, ch["t0"])
        face_y.append(f[0]["rect"][1] if f else 0.6)
    Q.check_captions(plan, w, R2, Q._cfg(), face_y)                  # right on top of the faces
    assert any(i["code"] == "CAP_FACE" for i in R2.errors)
