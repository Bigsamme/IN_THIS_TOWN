"""R15 joints and the look pass: bent knees decide how low a crouch goes, carrying / drinking bend the elbow,
blinks are seeded and skip closed or staring eyes, rim lights sit behind the head as seen from the camera."""
import json
import math
import os

from engine import acting as A
from engine import camera_rig as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30


def test_joint_bones_are_performed():
    for b in ("forearm.L", "forearm.R", "hand.R", "shin.L", "shin.R", "foot.L"):
        assert b in A.BONES


def test_knee_drop_matches_the_leg_geometry():
    assert A.knee_drop(0, 0) == 0.0
    straight_down = A.knee_drop(-90, 90)                     # thigh level, shin vertical: hips at knee height
    assert abs(straight_down - 1.0 * A.STUD_M) < 1e-6
    assert 0.25 < A.knee_drop(-61, 101) < 0.33               # the cover crouch


def test_crouch_sinks_by_its_bent_knees_and_bends_them():
    p = A.Performance(id="red", pos=(0.0, 0.0, 0.0), yaw=0.0, seed=3, actions=[A.Action("crouch", 0.5, release=2.0)])
    out = A.perform(p, FPS, 120)
    i = 40
    assert out["bones"]["shin.L"][i][0] > 80 and out["bones"]["leg.L"][i][0] < -50
    assert -0.36 < out["root"][i][2] < -0.22


def test_carry_and_drink_bend_the_elbow_forward():
    for verb, lo in (("hold_item", -70), ("drink", -140)):
        p = A.Performance(id="red", pos=(0.0, 0.0, 0.0), yaw=0.0, seed=3, actions=[A.Action(verb, 0.2)])
        out = A.perform(p, FPS, 60)
        fx = out["bones"]["forearm.R"][45][0]
        assert lo < fx < -45, (verb, fx)


def test_blinks_are_seeded_short_and_skip_closed_or_staring_eyes():
    ex = ["neutral"] * 300 + ["happy"] * 300 + ["shocked"] * 300
    a, b = A.blink_frames(7, ex, FPS), A.blink_frames(7, ex, FPS)
    assert a == b and any(a[:300])
    assert not any(a[300:])
    runs, k = [], 0
    for v in a + [False]:
        if v:
            k += 1
        elif k:
            runs.append(k)
            k = 0
    assert runs and max(runs) <= 4


def test_faces_have_a_blink_cell_that_keeps_the_mouth():
    meta = json.load(open(os.path.join(ROOT, "assets", "faces", "faces.json")))
    assert "blink" in meta["expressions"] and meta["expressions"]["blink"] < 9
    assert meta["expression_mouth"]["blink"] == "closed"


def test_rim_light_sits_behind_the_head_from_the_camera():
    head, cam = (0.0, 0.0, 1.6), (0.0, -4.0, 1.6)
    p = C.rim_light_pos(head, cam)
    assert p[1] > head[1] + 0.8 and p[2] > head[2]           # beyond the subject, above it
    assert abs(math.dist(p[:2], head[:2]) - 1.5) < 1e-6


def test_carrying_owns_the_arm_instead_of_stacking_on_the_posture():
    p = A.Performance(id="red", pos=(0.0, 0.0, 0.0), yaw=0.0, seed=3, postures=[(0.0, "cautious_alert")],
                      actions=[A.Action("hold_item", 0.2)])
    out = A.perform(p, FPS, 60)
    fx = out["bones"]["forearm.R"][50][0]
    assert abs(fx - A.ACTIONS["hold_item"]["pose"]["forearm.R"][0]) < 3.0     # not -60 + -38
    assert out["bones"]["forearm.L"][50][0] < -30                             # the free arm keeps the posture


def test_shelf_grab_keeps_the_face_up():
    pose = A.ACTIONS["reach_shelf"]["pose"]
    assert pose["spine"][0] <= 0 and pose["head"][0] <= 0 and pose["arm.R"][0] < -80
