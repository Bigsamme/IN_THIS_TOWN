"""Hand-keyed motion polish (engine/animator.py pure part) and the camera grammar (engine/camera_rig.py)."""
import math

from engine import acting as A
from engine import animator as AN
from engine import camera_rig as C

FPS = 30


# ----------------------------------------------------------------------------- motion curves
def test_snap_envelope_winds_up_snaps_overshoots_and_settles():
    start, dur = 1.0, 0.1
    w = [AN.snap_envelope(f / FPS, start, dur, windup=0.2, windup_f=4) for f in range(0, 75)]
    pre = [x for f, x in enumerate(w) if start - 4 / FPS < f / FPS < start]
    assert pre and min(pre) < -0.15                      # 3-4 frame opposite wind-up
    assert w[int(start * FPS) - 5] == 0.0                 # nothing before it
    land = int((start + dur) * FPS)
    assert max(w[land:land + 4]) > 1.05                  # overshoots within ~2 frames of landing ...
    assert abs(w[land + 14] - 1.0) < 0.01                # ... and has settled half a second later
    first = w[int(start * FPS) + 1] - w[int(start * FPS)]
    last = w[land - 1] - w[land - 2]
    assert first > 2 * last                              # ease-OUT: fastest at the start (the pose pops)


def test_big_poses_never_tear_between_frames():
    for verb in ("jump", "throw", "fall_back", "point", "double_take", "recoil_step", "lift_overhead"):
        p = A.Performance(id="x", pos=(0, 0, 0), yaw=0.0, actions=[A.Action(verb, 1.0)])
        out = A.perform(p, FPS, 90)
        for bone, vals in out["bones"].items():
            for a, b in zip(vals, vals[1:]):
                assert max(abs(x - y) for x, y in zip(a, b)) < 35, (verb, bone)


def test_jump_crouches_first_then_leaves_the_ground_and_lands():
    p = A.Performance(id="x", pos=(0, 0, 0), yaw=0.0, actions=[A.Action("jump", 1.0)])
    z = [A.root_at(p, f / FPS)[2] - A.drop_at(p, f / FPS) for f in range(90)]
    assert min(z[20:30]) < -0.05                         # the crouch (anticipation) before take-off
    assert max(z[30:46]) > 0.4                           # airborne
    assert abs(z[-1]) < 0.01                             # back on the floor


def test_turn_winds_up_the_other_way_first():
    p = A.Performance(id="x", pos=(0, 0, 0), yaw=0.0, actions=[A.Action("turn_to", 1.0, target=(5.0, 0.0, 0.0))])
    yaws = [A.root_at(p, f / FPS)[3] for f in range(20, 60)]
    goal = A.root_at(p, 3.0)[3]
    assert min(yaws) < -0.5 if goal > 0 else max(yaws) > 0.5
    assert abs(A.root_at(p, 3.0)[3] - goal) < 1e-6


def test_expressions_carry_a_body_attitude():
    ex = ["neutral"] * 30 + ["shocked"] * 30 + ["smug"] * 30
    lay = AN.expression_layer(ex, FPS)
    assert lay["head"][29] == (0.0, 0.0, 0.0)
    assert lay["head"][33][0] < -12                       # shocked: the head snaps back within ~3 frames
    assert lay["head"][80][2] > 6 and lay["head"][80][0] < -4   # smug: chin up, tilted


def test_follow_through_when_the_body_stops():
    root = [(0.0, -min(f, 30) * 0.14, 0.0, 0.0) for f in range(90)]     # runs forward (-Y) then stops dead
    ft = AN.follow_through(root, FPS)
    after = [h[0] for h in ft["head"][30:50]]
    assert max(after) > 3.0                                # the head carries on forward after the stop ...
    assert abs(ft["head"][-1][0]) < 0.5                    # ... and settles
    assert max(abs(a[0]) for a in ft["arm.R"]) < 1e-6      # arms hold still (FOLLOW_ARMS off: the user's call)


def test_micro_beats_fill_every_long_hold_on_phrase_boundaries():
    words = [{"text": t, "start": 0.3 * i, "end": 0.3 * i + 0.25, "line": "l1"}
             for i, t in enumerate("I sat down. Then nothing happened, for a long, long time.".split())]
    p = A.Performance(id="red", pos=(0, 0, 0), yaw=0.0)
    added = AN.plan_micro_beats(p, words, [(0.0, 4.0)], threat=(3.0, 0.0, 1.6))
    ts = [0.0] + [t for t, _v in added] + [4.0]
    assert all(b - a <= AN.MICRO_MAX_HOLD_S + 1e-6 for a, b in zip(ts, ts[1:]))
    marks = AN.phrase_marks(words)
    assert any(abs(t - m) < 1e-6 for t, _v in added for m in marks)
    assert {v for _t, v in added} <= set(AN.MICRO_VERBS)


def test_micro_beats_leave_big_actions_alone():
    p = A.Performance(id="red", pos=(0, 0, 0), yaw=0.0, actions=[A.Action("fall_back", 1.0)])
    added = AN.plan_micro_beats(p, [], [(0.0, 6.0)])
    assert all(t < 1.0 for t, _v in added)                 # knocked down: no upright fidgets afterwards


def test_cycle_phase_follows_real_travel():
    root = [(0.0, -0.05 * f, 0.0, 0.0) for f in range(30)] + [(0.0, -1.45, 0.0, 0.0)] * 10
    ph = AN.cycle_phase(root, 0, 40, 20.0, AN.stride_per_cycle("walk"))
    step = (ph[5] - ph[4]) % 20.0
    assert abs(step - 0.05 / AN.stride_per_cycle("walk") * 20.0) < 1e-6
    assert ph[35] == ph[39]                               # stopped body: the cycle stops (no treadmill)


# ----------------------------------------------------------------------------- camera grammar
def world(**subs):
    S = {"red": {"pos": (0.0, 0.0, 0.0), "yaw": 0.0, "h": 2.0}, "jax": {"pos": (0.0, -3.0, 0.0), "yaw": 180.0, "h": 2.0}}
    S.update(subs)
    return {"subjects": {k: (lambda v: (lambda t: dict(v)))(v) for k, v in S.items()}, "waypoints": {},
            "blockers": []}


def test_legacy_styles_map_onto_the_grammar():
    assert C.grammar("static") == "locked_deadpan" and C.grammar("handheld") == "handheld_tension"
    assert C.grammar("push_in") == "crash_zoom" and C.grammar("whip_pan") == "whip_pan"


def test_locked_deadpan_never_moves_even_when_the_head_turns():
    turning = {"red": lambda t: {"pos": (0.0, 0.0, 0.0), "yaw": 40.0 * t, "h": 2.0}}
    w = world()
    w["subjects"].update(turning)
    s = {"t0": 0.0, "t1": 1.5, "framing": "medium", "subjects": ["red"], "style": "locked_deadpan"}
    a, b = C.solve(s, 0.0, w), C.solve(s, 1.4, w)
    assert a["pos"] == b["pos"] and a["target"] == b["target"] and a["roll"] == 0.0


def test_handheld_tension_sways_slowly():
    w = world()
    s = {"t0": 0.0, "t1": 2.0, "framing": "medium", "subjects": ["red"], "style": "handheld_tension"}
    ps = [C.solve(s, f / FPS, w)["pos"] for f in range(60)]
    moves = [math.dist(a, b) for a, b in zip(ps, ps[1:])]
    assert 0 < max(moves) < 0.01                          # moves every frame, never jitters
    assert max(math.dist(ps[0], p) for p in ps) > 0.02


def test_whip_pan_turns_in_about_five_frames_with_blur():
    w = world()
    s = {"t0": 1.0, "t1": 2.5, "framing": "medium", "subjects": ["red"], "style": "whip_pan",
         "whip_from": [6.0, 0.0, 1.6]}
    c0, c5, c9 = (C.solve(s, 1.0 + f / FPS, w) for f in (0, 5, 9))
    assert c0["blur"] and not c9["blur"]
    end = C.solve(s, 2.4, w)
    def ang(c):
        d = C.norm(C.sub(c["target"], c["pos"]))
        e = C.norm(C.sub(end["target"], end["pos"]))
        return math.degrees(math.acos(max(-1, min(1, C.dot(d, e)))))
    assert ang(c0) > 30 and ang(c5) < 3


def test_crash_zoom_punches_in_six_frames_only_on_its_beat():
    w = world()
    s = {"t0": 0.0, "t1": 2.0, "framing": "medium", "subjects": ["red"], "style": "crash_zoom",
         "motive": "shock", "zoom_at": 1.0}
    before, after = C.solve(s, 0.9, w), C.solve(s, 1.0 + 7 / FPS, w)
    assert before["lens"] == C.solve(s, 0.2, w)["lens"]   # nothing moves before the shock
    assert after["lens"] > 1.4 * before["lens"]
    assert C.validate_grammar([dict(s, motive=None)])      # unmotivated zooms are reported
    assert not C.validate_grammar([s])


def test_lenses_and_depth_of_field_follow_the_beat():
    w = world()
    close = C.solve({"t0": 0, "t1": 1, "framing": "close", "subjects": ["red"], "style": "locked_deadpan"}, 0.5, w)
    tower = C.solve({"t0": 0, "t1": 1, "framing": "wide", "subjects": ["red"], "style": "low_angle_tower"}, 0.5, w)
    assert 50 <= close["lens"] <= 85 and close["fstop"] == 2.8
    assert 24 <= tower["lens"] <= 28 and tower["pos"][2] < 0.35 * 2.0 + 0.01 and tower["target"][2] > tower["pos"][2]
    assert abs(close["focus"] - math.dist(close["pos"], C.face_point({"pos": (0, 0, 0), "h": 2.0}))) < 1e-6


def test_ots_dialogue_keeps_one_side_of_the_line_and_the_face_high():
    w = world()
    sides = []
    for listener, speaker in (("red", "jax"), ("jax", "red")):
        s = {"t0": 0, "t1": 1, "framing": "medium", "subjects": [listener, speaker], "style": "ots_dialogue",
             "shoulder": C.ots_shoulder(listener, speaker)}
        cam = C.solve(s, 0.5, w)
        fp = C.face_point(C.subject_pose(speaker, 0.5, w))
        x, y, _z = C.project(cam, fp)
        assert 0.15 < y < 0.5                              # the speaker's face in the upper-middle third
        a, b = (0.0, 0.0), (0.0, -3.0)                     # red -> jax line
        sides.append((b[0] - a[0]) * (cam["pos"][1] - a[1]) - (b[1] - a[1]) * (cam["pos"][0] - a[0]))
    assert sides[0] * sides[1] > 0                         # both reverse shots on the same side (180 rule)


def test_faces_are_checked_for_crops_and_mobile_ui_through_the_whole_shot():
    w = world()
    s = {"t0": 0, "t1": 2.0, "framing": "medium", "subjects": ["red"], "style": "locked_deadpan"}
    assert C.check_shot(s, w, {}) == []
    low = dict(s, fix={"az": 0.0, "dist": 1.0})
    cam = C.solve(low, 1.0, w)
    cam = dict(cam, target=(cam["target"][0], cam["target"][1], cam["target"][2] + 1.3))   # aim far too high
    assert any(c in ("UI", "CROP") for c, _d in C.head_clearance(cam, C.subject_pose("red", 1.0, w)))
