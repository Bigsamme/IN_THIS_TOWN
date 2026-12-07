"""Validate the bootstrapped asset library (skips when the library has not been built)."""
import json
from pathlib import Path

import pytest

from tools.fetch_assets import expand_layout

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "assets"


def manifests(sub):
    return [json.loads(p.read_text()) for p in sorted((A / sub).glob("*.json"))]


def test_expand_layout_repeat_and_grid():
    e = {"palette": {"road": {"type": "url", "url": "x"}},
         "layout": [{"src": "road", "at": [0, 0, 0], "repeat": 3, "step": [2, 0, 0]},
                    {"src": "road", "at": [0, 5, 0], "grid": [2, 2], "step": [1, 1]},
                    {"src": "road", "at": [9, 9, 0], "rot": 90}]}
    out = expand_layout(e)
    assert len(out) == 3 + 4 + 1
    assert out[2]["at"] == [4, 0, 0]
    assert out[0]["src"] == {"type": "url", "url": "x"}


def test_face_atlases():
    meta = json.loads((A / "faces" / "faces.json").read_text())
    assert set(meta["expressions"]) >= {"neutral", "happy", "angry", "shocked", "smug", "scared"}
    assert set(meta["mouths"]) >= {"closed", "open_small", "open_wide", "o_shape"}
    from PIL import Image
    im = Image.open(A / "faces" / meta["face_atlas"])
    assert im.mode == "RGBA" and im.getextrema()[3][0] == 0  # transparent background


library = pytest.mark.skipif(not list((A / "sets").glob("*.json")), reason="asset library not bootstrapped")


@library
def test_starter_pack_counts():
    assert len(manifests("sets")) >= 3
    assert len(manifests("characters")) >= 4
    assert len(manifests("props")) >= 15


@library
@pytest.mark.parametrize("sub", ["sets", "characters", "props"])
def test_manifests_valid(sub):
    for m in manifests(sub):
        assert (A / sub / m["blend"]).exists(), m["name"]
        assert m["textures"]["missing"] == [], (m["name"], m["textures"]["missing"])
        assert m["meta"].get("license"), m["name"]
        assert m["dimensions"][2] > 0


@library
def test_character_contract():
    for m in manifests("characters"):
        bm = m["bone_map"]
        for k in ("hips", "head", "arm_L", "arm_R", "leg_L", "leg_R"):
            assert k in bm, (m["name"], k, bm)
        assert 1.4 <= m["height"] <= 2.0, (m["name"], m["height"])
        assert m["face"] and "eyes" in m["face"] and "mouth" in m["face"], m["name"]


@library
def test_r6_contract():
    """Authentic R6: exact stud proportions, decal head, accessories on the Head bone, Roblox attachments."""
    for m in manifests("characters"):
        if m.get("rig_type") != "r6":
            continue
        r6 = m["r6"]
        assert r6["proportions_studs"]["torso"] == [2, 1, 2], m["name"]
        assert r6["proportions_studs"]["arm"] == [1, 1, 2] and r6["proportions_studs"]["leg"] == [1, 1, 2]
        assert abs(m["height"] - 5.1 * r6["stud"]) < 1e-3, (m["name"], m["height"])
        f = m["face"]
        assert f["type"] == "head_decal" and f["interpolation"] == "CONSTANT"
        assert f["eyes"]["node"] == "EyesMapping" and f["mouth"]["node"] == "MouthMapping"
        assert all(a["bone"] == "head" for a in m["accessories"]), m["name"]
        for k in ("HatAttachment", "HairAttachment", "FaceFrontAttachment", "RightGripAttachment", "LeftFootAttachment"):
            assert k in m["attachments"], (m["name"], k)
        assert m["textures"]["missing"] == []
        assert m["eye_clearance"]["ok"] and not m["eye_clearance"]["still_blocked"], m["name"]
        assert any(a["name"] == "walk" for a in m["actions"]) and any(a["name"] == "idle" for a in m["actions"])


@library
def test_set_markers():
    for m in manifests("sets"):
        mk = m["markers"]
        assert len(mk["LOC"]) >= 3, m["name"]
        assert len(mk["CAM"]) >= 4, m["name"]
        if m["interior"]:
            assert any(m["cutaway"].values()), m["name"]
        else:
            assert mk["LANE"], m["name"]
