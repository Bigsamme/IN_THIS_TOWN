"""Physical staging rules: paths go around shelves and people, no run cycle in place, crouch sinks the body,
the creature's lean stops a safe gap from the hero's face, scared faces never smile, checkout across the belt."""
import json
import math
import os

from engine import acting as A
from engine import creature_verbs as CV
from engine import pathing as PA

FPS = 30
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _samples(path, step=0.05):
    total = PA.path_length(path)
    return [PA.point_along(path, s * step) for s in range(int(total / step) + 1)]


def test_path_goes_around_a_shelf_never_through_it():
    env = {"blockers": [{"id": "shelf", "min": [-0.5, -2.0, 0.0], "max": [0.5, 2.0, 1.8]}],
           "room": {"min": [-6, -6], "max": [6, 6]}}
    obs = PA.Obstacles.from_env(env)
    path = PA.find_path((-3.0, 0.0, 0.0), (3.0, 0.0, 0.0), obs)
    assert math.dist(path[-1][:2], (3.0, 0.0)) < 0.05
    assert PA.path_length(path) > 6.5                                    # it had to go round
    for p in _samples(path):
        assert not (-0.5 - PA.BODY_R < p[0] < 0.5 + PA.BODY_R and -2.0 - PA.BODY_R < p[1] < 2.0 + PA.BODY_R)


def test_path_keeps_the_separation_radius_from_other_people():
    obs = PA.Obstacles([], [], (-6, -6, 6, 6))
    path = PA.find_path((-3.0, 0.0, 0.0), (3.0, 0.0, 0.0), obs, people=[(0.0, 0.0, 0.0)])
    assert min(math.dist(p[:2], (0.0, 0.0)) for p in _samples(path)) >= PA.SEPARATION - 0.1


def test_nearest_free_moves_a_goal_out_of_a_counter():
    env = {"blockers": [{"id": "counter", "min": [-1.0, -1.0, 0.0], "max": [1.0, 1.0, 1.2]}]}
    obs = PA.Obstacles.from_env(env)
    p = PA.nearest_free((0.2, 0.0, 0.0), obs)
    assert obs.free(p)


def test_no_run_cycle_in_place_the_body_moves_whenever_a_walk_or_sprint_plays():
    p = A.Performance(id="red", pos=(0.0, 0.0, 0.0), yaw=0.0, seed=3,
                      actions=[A.Action("run_to", 0.5, target=(5.0, 0.0, 0.0),
                                        path=[(2.0, 1.5, 0.0), (4.0, 1.5, 0.0)])])
    out = A.perform(p, FPS, 150)
    root = out["root"]
    for f in range(1, len(root) - 1):
        if out["clip"][f] in ("walk", "sprint"):
            v = math.dist(root[f + 1][:2], root[f - 1][:2]) * FPS / 2
            assert v > 0.2, f"{out['clip'][f]} at frame {f} with the body standing still"
    assert out["clip"][-1] == "idle" and math.dist(root[-1][:2], (5.0, 0.0)) < 0.05
    assert max(r[1] for r in root) > 1.2                                 # it followed the routed corners


def test_crouch_sinks_the_body_behind_cover_and_releases():
    p = A.Performance(id="red", pos=(0.0, 0.0, 0.0), yaw=0.0, seed=3,
                      actions=[A.Action("crouch", 0.5, release=2.0)])
    out = A.perform(p, FPS, 120)
    zs = [r[2] for r in out["root"]]
    assert min(zs[30:55]) < -0.2 and abs(zs[-1]) < 0.03


def test_lean_to_eye_level_stops_a_safe_gap_from_the_hero_face():
    ghost = {"id": "monster", "kind": "lantern_ghost", "scale": 0.865, "h": 3.806, "yaw": 180.0, "verbs": []}
    eye_h = 1.595
    fwd, drop = CV.lean_for(ghost, eye_h)
    gap = 1.25
    ghost["pos"] = [0.0, gap + fwd, 0.0]                                  # hero face at (0, 0, eye_h)
    ghost["verbs"] = [{"verb": "lean_down_to_eye_level", "at": 1.0, "dur": 0.6, "pitch": CV.LEAN_PITCH,
                       "drop": drop}]
    e = CV.eye_point(ghost, 3.0)
    assert 1.1 <= math.dist(e[:2], (0.0, 0.0)) <= 1.4
    assert abs(e[2] - eye_h) < 0.15


def test_scared_and_shocked_faces_never_use_the_smile_mouth():
    meta = json.load(open(os.path.join(ROOT, "assets", "faces", "faces.json")))
    em = meta["expression_mouth"]
    smile = em["happy"]
    for expr in ("scared", "shocked", "sad", "angry"):
        assert em[expr] != smile and em[expr] in meta["mouths"]
    assert em["scared"] == "fear" and em["shocked"] == "gasp"


def test_checkout_customer_stands_across_the_belt_from_the_cashier():
    from engine.stage_visual import CASHIER_BACK, CUSTOMER_ACROSS, VisualStager
    reg = (-5.75, -6.6, 1.28)
    red = VisualStager.checkout_spot(reg)
    cashier = (reg[0] + CASHIER_BACK, reg[1] + 0.1)
    assert red[0] < reg[0] < cashier[0]                                  # the till between them
    assert 2.0 < math.dist(red[:2], cashier) < 3.0
