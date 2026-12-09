"""Spatial solver, beat-locked cues and the beat audit (pure Python, no bpy)."""
import json
import math
from pathlib import Path

import pytest

from engine import spatial_solver as SS
from engine.director import env_entry

ROOT = Path(__file__).resolve().parent.parent
EP = ROOT / "episodes" / "night_shift_supermarket"
ENV = env_entry("supermarket_interior")
BOX = {"dimensions": [0.2, 0.07, 0.28], "origin": "bottom_center", "grip": "center"}


def test_behind_prop_puts_the_prop_between_body_and_threat():
    cart = tuple(ENV["markers"]["COVER_CART_02"]["pos"])
    threat = tuple(ENV["markers"]["INDOOR_BEHIND_COUNTER"]["pos"])
    log = SS.Log()
    sol = SS.behind_prop(cart, threat, ENV, log=log, subject="red", prop_id="COVER_CART_02")
    m = sol["metrics"]
    assert m["standoff"] >= SS.BODY_R + SS.CART_R
    assert m["cover_angle"] <= SS.COVER_MAX_ANGLE
    assert sol["crouch"] and log.records[0].status != "failed"


def test_eye_level_approach_meets_eye_height_and_clears_the_hat():
    e = {"id": "monster", "kind": "lantern_ghost", "pos": [-4.8, -5.6, 0.0], "yaw": 0.0, "scale": 0.86, "h": 3.8,
         "verbs": []}
    hero = (1.9, 4.2, 0.0)
    sol = SS.eye_level_approach(e, hero, char_h=2.0, dirs=[(0.0, 1.0), (1.0, 0.0), (-1.0, 0.0)], env=ENV)
    m = sol["metrics"]
    assert abs(m["dz"]) < 0.08
    assert 1.05 <= m["face_gap"] <= 1.45
    assert m["hood_clear"] >= SS.MIN_CLEAR and m["lantern_clear"] >= 0.0


def test_on_surface_snaps_bottom_to_the_top_and_stays_on_its_surface():
    snap = SS.on_surface(BOX, (-6.0, -5.4, 1.1), ENV)                      # floating 17 cm above the belt
    assert abs(snap["pos"][2] - 0.93) < SS.SURFACE_EPS
    slide = SS.on_surface(BOX, "SURF_CHECKOUT_2", ENV, at=(-5.95, -6.25, 0.93))   # beside the register
    assert slide["pos"][2] == pytest.approx(0.93)                           # stays on the belt, no hop up


def test_in_hand_grip_offset_and_hand_fallback():
    g = SS.in_hand(BOX, {"attachments": {"LeftGripAttachment": {}}}, "red", "R")
    assert g["hand"] == "LeftGripAttachment" and g["offset"][2] == pytest.approx(-0.14)


@pytest.fixture(scope="module")
def built():
    from engine import director as D
    from engine.director import world_from_plan
    plan, _ = D.build(EP, picks={}, n_variants=1)
    return plan, world_from_plan(plan)


def test_plan_records_every_constraint_and_none_failed(built):
    plan, _ = built
    kinds = {r["kind"] for r in plan["spatial"]}
    assert {"behind_prop", "eye_level_approach", "in_hand", "on_surface", "separation"} <= kinds
    assert not [r for r in plan["spatial"] if r["status"] == "failed"]
    assert not SS.audit_plan(plan, ENV)


def test_cues_are_bound_to_their_words_and_the_tail_is_tight(built):
    plan, _ = built
    words = {w["id"]: w for w in json.loads((EP / "timings.json").read_text())["words"]}
    off = plan["light_events"][0]
    assert words[off["word"]]["text"].lower().startswith("out")
    assert abs(off["t"] - words[off["word"]]["start"] - off["offset"]) < 1e-3
    assert any(e["kind"] == "breaker" and abs(e["t"] - off["t"]) < 1e-3 for e in plan["sfx"])
    assert plan["duration"] - max(w["end"] for w in words.values()) <= 0.3
    assert plan["shots"][-1]["style"] == "drift_in"                         # the loop shot moves to the end


def test_beat_audit_reports_each_beat_with_sheet_tiles(built, tmp_path):
    from engine import qa_validator as Q
    plan, world = built
    R = Q.Report()
    beats = Q.beat_audit(EP, plan, world, R)
    assert [b["beat"] for b in beats] == [v["beat"] for v in plan["visual_beats"]]
    assert all(b["sheet_tiles"] for b in beats)
    assert not [b["beat"] for b in beats if b["rerender"]]


def test_reviewer_flag_marks_a_beat_for_rerender(built):
    from engine import qa_validator as Q
    plan, world = built
    hook = Q.register_reviewer(lambda e, sheets: {"verdict": "flag", "note": "test"} if e["beat"] == "b04" else None)
    try:
        beats = Q.beat_audit(EP, plan, world, Q.Report())
    finally:
        Q._REVIEWERS.remove(hook)
    b04 = next(b for b in beats if b["beat"] == "b04")
    assert b04["rerender"] and "--preview" in b04["rerender_cmd"]
