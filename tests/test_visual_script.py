"""Dual script, scene builder, creature verbs, audio side chain and voice tail: the visual-sync upgrade."""
import json
import math

import numpy as np
import pytest

from engine import acting as A
from engine import creature_verbs as CV
from engine import visual_script as VS

SR = 48000


def _script(lines, kinds=None):
    kinds = kinds or ["hook"] + ["escalation"] * (len(lines) - 2) + ["twist"]
    beats = [{"id": f"b{i + 1:02d}", "kind": k} for i, k in enumerate(kinds)]
    return {"title": "t", "format": "punchline", "cast": [{"id": "red", "role": "narrator"},
                                                          {"id": "mia", "role": "friend"}],
            "beats": beats, "lines": [{"id": f"l{i + 1:03d}", "beat": beats[i]["id"], "speaker": "narrator",
                                       "text": t, "twist": False} for i, t in enumerate(lines)]}


SUPER = _script(["In this town, the supermarket never closes.",
                 "At midnight I grabbed the cereal and something behind the counter breathed.",
                 "Then the lights had gone out.",
                 "I hid behind the cart in aisle two.",
                 "It leaned down to my eye level."])


# ----------------------------------------------------------------------------- proofreading
def test_proofread_it_was_age():
    t, fixes = VS.proofread("It was 15 the summer I worked there")
    assert t.startswith("I was 15") and fixes


def test_proofread_keeps_times_and_fixes_doubles():
    assert VS.proofread("It was 15 minutes past ten")[0].startswith("It was 15 minutes")
    assert VS.proofread("i saw the the ghost")[0] == "I saw the ghost."


def test_dedupe_repeated_ending():
    lines = [{"id": "l1", "text": "The lights had gone out."}, {"id": "l2", "text": "They had gone out, gone out."}]
    VS.dedupe_ending(lines)
    assert lines[-1]["text"].lower().count("gone out") == 1
    lines = [{"id": "l1", "text": "and the night shift never clocks out"}, {"id": "l2", "text": "never clocks out"}]
    VS.dedupe_ending(lines)
    assert len(lines) == 1


# ----------------------------------------------------------------------------- the visual script
def test_supermarket_story_stays_inside():
    _voice, vis = VS.build(SUPER)
    assert {b["location_id"] for b in vis["beats"]} == {"supermarket"}
    assert all(b["setting_type"] == "interior" for b in vis["beats"])
    assert vis["locations"][0]["set_id"] == "supermarket_interior"


def test_every_beat_has_the_contract_and_no_frozen_hero():
    _voice, vis = VS.build(SUPER)
    for b in vis["beats"]:
        for k in ("camera_shot", "hero_choreography", "other_cast_choreography", "background_extras_motion",
                  "props_and_set_dressing", "stage_actions"):
            assert k in b
        assert b["hero_choreography"]["action"] not in VS.FROZEN
        assert b["hero_choreography"]["motivation_why"]
        for e in b["background_extras_motion"]:
            assert e["why"] and len(e["path"]) == 2 and e["direction"]
    assert VS.validate(vis) == []


def test_story_verbs_and_trigger_words():
    _voice, vis = VS.build(SUPER)
    sa = {b["beat"]: b["stage_actions"] for b in vis["beats"]}
    assert sa["b03"]["creature_action"] == "turn_off_light" and sa["b03"]["trigger_word"] == "out"
    assert sa["b04"]["hero_action"] == "hiding_behind_cover"
    assert sa["b04"]["hero_position_anchor"] == "AISLE_02_MID"          # "aisle two" picks the anchor
    assert sa["b05"]["creature_action"] == "lean_down_to_eye_level"
    assert sa["b05"]["creature_anchor"].startswith("near:")              # it comes to the hero
    assert sa["b01"]["creature_action"] is None                          # not in the hook


def test_mention_of_another_place_is_not_a_cut():
    s = _script(["In this town, the supermarket never closes.",
                 "It reminded me of the graveyard behind my school.",
                 "I walked into the graveyard at midnight."])
    _v, vis = VS.build(s)
    locs = [b["location_id"] for b in vis["beats"]]
    assert locs == ["supermarket", "supermarket", "graveyard"]
    assert vis["beats"][1]["mentioned_location"] == "graveyard" and vis["beats"][2]["transition"]
    assert not [p for p in VS.validate(vis) if p["code"] == "UNMOTIVATED_CUT"]


def test_validate_catches_flashback_frozen_and_aimless():
    _v, vis = VS.build(SUPER)
    vis["beats"][2]["location_id"] = "street"
    vis["beats"][3]["hero_choreography"]["action"] = "standing"
    vis["beats"][1]["background_extras_motion"] = [{"who": "guy", "path": ["A"], "direction": "", "why": ""}]
    codes = {p["code"] for p in VS.validate(vis)}
    assert {"UNMOTIVATED_CUT", "FROZEN_HERO", "AIMLESS_EXTRA"} <= codes


def test_setting_mismatch_against_a_street_set():
    _v, vis = VS.build(SUPER)
    street = {"setting_type": "exterior_street", "location_id": "street", "spawns": {}}
    assert any(p["code"] == "SETTING_MISMATCH" for p in VS.validate(vis, street, "suburban_cul_de_sac"))
    shop = {"setting_type": "interior", "location_id": "supermarket", "spawns": {}}
    assert not [p for p in VS.validate(vis, shop, "supermarket_interior") if p["code"] == "SETTING_MISMATCH"]


# ----------------------------------------------------------------------------- scene builder
def _built():
    from engine import scene_builder as SB
    return SB.manifest().get("supermarket_interior")


@pytest.mark.skipif(_built() is None, reason="supermarket_interior not built")
def test_supermarket_markers_inside_walls():
    from engine import scene_builder as SB
    e = SB.manifest()["supermarket_interior"]
    assert e["setting_type"] == "interior"
    assert SB.check_markers(e) == []
    for k in ("AISLE_02_MID", "CHECKOUT_COUNTER", "ENTRANCE_DOORS", "INDOOR_BEHIND_COUNTER"):
        assert e["marker_check"][k]["ok"]


@pytest.mark.skipif(_built() is None, reason="supermarket_interior not built")
def test_resolve_swaps_a_street_for_the_shop():
    from engine import scene_builder as SB
    _v, vis = VS.build(SUPER)
    sid, notes = SB.resolve(vis, "suburban_cul_de_sac", build_missing=False)
    assert sid == "supermarket_interior"
    assert any(n["code"] == "SETTING_MISMATCH" and n.get("fixed") for n in notes)


def test_check_markers_flags_outside_and_inside_blocker():
    from engine import scene_builder as SB
    e = {"setting_type": "interior", "room": {"min": [0, 0, 0], "max": [10, 10, 4]},
         "blockers": [{"id": "shelf", "min": [4, 4, 0], "max": [6, 6, 2]}],
         "markers": {"OUT": {"kind": "LOC", "pos": [12, 5, 0]}, "IN_SHELF": {"kind": "LOC", "pos": [5, 5, 0]},
                     "OK": {"kind": "LOC", "pos": [2, 2, 0]}},
         "marker_check": {"OK": {"ok": True}}}
    probs = " ".join(SB.check_markers(e))
    assert "OUT is outside" in probs and "IN_SHELF stands inside shelf" in probs and "OK " not in probs


# ----------------------------------------------------------------------------- creature verbs + lights
def test_creature_lean_move_and_stand_up():
    e = {"pos": [0, 0, 0], "yaw": 0.0, "h": 3.8, "verbs": [
        {"verb": "move_to", "at": 1.0, "dur": 1.0, "to": [0, 5, 0]},
        {"verb": "lean_down_to_eye_level", "at": 3.0, "dur": 0.8, "eye_h": 1.7},
        {"verb": "stand_up", "at": 6.0, "dur": 0.5}]}
    assert CV.pose(e, 0.5)["pos"] == (0, 0, 0)
    assert math.dist(CV.pose(e, 2.5)["pos"], (0, 5, 0)) < 1e-6
    q = CV.pose(e, 4.5)
    assert q["pitch"] > 20 and q["drop"] > 0.5
    q = CV.pose(e, 7.0)
    assert q["pitch"] < 0.5 and q["drop"] < 0.05


def test_turn_back_and_emerge():
    e = {"pos": [0, 0, 0], "yaw": 10.0, "h": 4.0, "verbs": [{"verb": "turn_back_and_ignore", "at": 1.0, "dur": 1.0},
                                                          {"verb": "emerge_from_water", "at": 0.5, "dur": 1.0,
                                                           "depth": 4.0}]}
    assert CV.pose(e, 0.2)["drop"] == 4.0                  # under water before the word
    assert CV.pose(e, 3.0)["drop"] < 0.1
    assert abs(CV.pose(e, 3.0)["yaw"] - 190.0) < 1e-6


def test_yaw_to_uses_piece_convention():
    # pieces turn their local +y front by yaw: facing +x needs yaw -90
    assert abs(CV.yaw_to((0, 0, 0), (1, 0, 0)) + 90.0) < 1e-6


def test_lights_go_out_on_the_word():
    ev = [{"t": 10.0, "state": "off", "fade": 0.35, "flicker": 0.9}]
    assert CV.light_level(ev, 8.0) == 1.0
    assert CV.light_level(ev, 10.5) < 0.05
    assert min(CV.light_level(ev, 9.1 + k * 0.05) for k in range(18)) < 0.5     # stutters before it dies


# ----------------------------------------------------------------------------- acting: walk / back / warp
def test_walk_back_and_warp():
    p = A.Performance(id="x", pos=(0, 0, 0), yaw=0.0)
    p.actions = [A.Action("walk_to", 0.0, target=(3, 0, 0)), A.Action("warp_to", 5.0, target=(10, 10, 0), hold=90.0),
                 A.Action("back_to", 6.0, target=(10, 7, 0))]
    assert A.locomotion_at(p, 1.0) == "walk"
    mid = A.root_at(p, 1.0)
    assert 0.3 < mid[0] < 2.7
    assert A.root_at(p, 5.01)[:2] == (10, 10)
    yaw_back = A.root_at(p, 8.0)[3] % 360                  # backing south: still facing north (+y), i.e. 180
    assert abs(yaw_back - 180.0) < 15


# ----------------------------------------------------------------------------- audio
def test_bed_side_chain_levels():
    from engine import audio_mix as M
    n = SR * 4
    words = [{"start": 0.5, "end": 1.0}, {"start": 1.1, "end": 1.6}, {"start": 2.6, "end": 3.0}]
    sp, pause = M.word_masks(words, n)
    assert sp[int(0.7 * SR)] and not sp[int(2.0 * SR)]
    assert pause[int(2.1 * SR)] and not pause[int(1.05 * SR)]        # a 0.1 s gap is not a pause
    g = 20 * np.log10(M.bed_gain(sp, pause))
    assert -7.5 < g[int(0.9 * SR)] < -6.0                             # ducked inside words
    assert 2.5 < g[int(2.3 * SR)] <= 4.01                             # swells in the pause
    lv = M.level_report(n, words, None)
    assert -28 <= lv["bed_between_words_db"] <= -24
    assert lv["bed_between_words_db"] - lv["bed_under_words_db"] >= 6


def test_sfx_are_brief():
    from engine import audio_mix as M
    long = np.ones(SR * 5)
    assert len(M.brief(long, "drop")) == int(M.SFX_MAX_S * SR)
    assert len(M.brief(long, "rise")) == len(long)


# ----------------------------------------------------------------------------- voice tail
def test_voice_tail_trim_and_duplicate_detection():
    from engine import voice_align as V
    audio = np.ones(SR * 6, np.float32)
    words = [{"start": 0.1, "end": 2.0}, {"start": 2.1, "end": 3.0}]
    heard = [{"word": "gone", "start": 2.1, "end": 2.5}, {"word": "out", "start": 2.5, "end": 3.0},
             {"word": "out", "start": 3.4, "end": 3.9}]
    out, rep = V.trim_tail(audio, SR, words, heard)
    assert abs(len(out) / SR - 3.5) < 0.01 and rep["extra"] == ["out"]
