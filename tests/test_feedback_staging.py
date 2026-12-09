"""Viewer feedback on the supermarket short: the cashier is seen as a person before the creature, a speaking
cast member is on screen while she speaks, extras leave before the outage, the creature smiles on 'smiled',
and the checkout opens on an insert of the scanner."""
import json
import os
from pathlib import Path

import pytest

from engine import camera_rig as C
from engine import director as D

ROOT = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EP = ROOT / "episodes" / "night_shift_supermarket"


@pytest.fixture(scope="module")
def plan():
    if not (EP / "visual_script.json").exists() and not (EP / "timings.json").exists():
        pytest.skip("episode not present")
    p, _ = D.build(EP, picks={}, n_variants=1)
    return p


def _words(text):
    ws = json.loads((EP / "timings.json").read_text())["words"]
    return [w for w in ws if w["text"].lower().strip(".,!?\"'") == text]


def _shot(plan, t):
    return C.shot_at(plan["shots"], t)[1]


def test_cashier_is_a_person_before_the_creature(plan):
    cash = next(c for c in plan["characters"] if c["role"] == "disguise")
    t_off = min(e["t"] for e in plan["light_events"] if e["state"] == "off")
    assert [list(v) for v in cash["perf"]["visible"]] == [[0.0, t_off]] and cash["perf"]["blinks"] is False
    assert plan["centerpieces"][0]["visible_from"] == t_off
    blinked = _words("blinked")[0]["start"]
    assert cash["id"] in _shot(plan, blinked + 0.3)["subjects"]
    assert all("monster" not in s["subjects"] for s in plan["shots"] if s["t1"] <= t_off)


def test_the_speaker_is_on_screen_while_she_speaks(plan):
    mia = next(c for c in plan["characters"] if c["id"] == "mia")
    for w in mia["perf"]["words"]:
        assert "mia" in _shot(plan, (w["start"] + w["end"]) / 2)["subjects"]


def test_extras_are_gone_before_the_lights_go_out(plan):
    t_off = min(e["t"] for e in plan["light_events"] if e["state"] == "off")
    for c in plan["characters"]:
        if c["role"] == "extra":
            assert c["perf"]["visible"] and max(b for _, b in c["perf"]["visible"]) <= t_off


def test_the_creature_smiles_on_smiled(plan):
    sm = plan["centerpieces"][0]["smile"]
    assert abs(sm["at"] - _words("smiled")[0]["start"]) < 0.1


def test_checkout_opens_on_the_scanner_insert(plan):
    sc = _words("scanned")[0]["start"]
    s = _shot(plan, sc)
    assert s["framing"] == "insert" and s["t1"] - s["t0"] >= 0.6
    slide = next(e for e in plan["props"][0]["events"] if e["do"] == "slide")
    assert s["t0"] <= slide["t"] and slide["t"] + slide["dur"] <= s["t1"] + 0.05
