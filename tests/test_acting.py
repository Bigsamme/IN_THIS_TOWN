"""Acting rules: anticipation and overshoot, locomotion without teleports, capped gaze, smooth layered poses,
deterministic eye darts, spring follow-through that rings down."""
import math

from engine import acting as A

FPS = 30


def perf(**kw):
    d = dict(id="red", pos=(0.0, 0.0, 0.0), yaw=0.0, seed=3)
    d.update(kw)
    return A.Performance(**d)


def test_anticipation_goes_the_other_way_first_then_overshoots_and_settles():
    start, dur = 1.0, 0.2
    windup = [A.anticipate_move(start + dt, start, dur) for dt in (-0.12, -0.08, -0.04)]
    assert min(windup) < -0.05                          # wind-up opposite to the move, before the start
    after = [A.anticipate_move(start + dur + k / FPS, start, dur) for k in range(0, 30)]
    assert max(after) > 1.02                            # overshoot past the pose
    assert abs(A.anticipate_move(start + dur + 2.0, start, dur) - 1.0) < 0.01   # and settles on it


def test_react_shock_pose_winds_up_before_it_hits():
    p = perf(actions=[A.Action("react_shock", 1.0)])
    out = A.perform(p, FPS, 60)
    spine = [b[0] for b in out["bones"]["spine"]]
    hit = min(spine[30:45])                             # shock leans back (negative x)
    pre = max(spine[24:31])                             # the wind-up leans forward a little first
    assert hit < -8 and pre > spine[0] + 0.5
    assert "shocked" in out["expression"][31:50]


def test_run_to_arrives_without_teleporting_and_uses_the_sprint_clip():
    p = perf(actions=[A.Action("run_to", 0.5, target=(6.0, 0.0, 0.0))])
    out = A.perform(p, FPS, 120)
    xs = [r[0] for r in out["root"]]
    assert abs(xs[-1] - 6.0) < 0.05
    speeds = [abs(b - a) * FPS for a, b in zip(xs, xs[1:])]
    assert max(speeds) <= A.RUN_SPEED * 1.6
    assert "sprint" in out["clip"] and out["clip"][-1] == "idle"


def test_gaze_turns_head_within_limits_and_face_yaw_follows():
    p = perf(gaze=[(0.5, (10.0, 0.0, A.EYE_H))])            # far to the character's side
    out = A.perform(p, FPS, 60)
    head_turn = out["bones"]["head"][45][1]
    assert 30 < abs(head_turn) <= 70 * 0.75 + 3
    fy = A.face_yaw(p, 1.5)
    assert abs(fy) > 40                                 # cameras frame the face, not the hips


def test_eye_darts_are_deterministic_and_present():
    a = A.perform(perf(seed=11), FPS, 300)["eyes"]
    b = A.perform(perf(seed=11), FPS, 300)["eyes"]
    assert a == b
    assert sum(1 for e in a if abs(e[0]) > 0.3) > 3


def test_layered_motion_never_snaps():
    acts = [A.Action("point", 0.4, target=(2, -3, 0)), A.Action("react_shock", 1.3), A.Action("nod", 2.4),
            A.Action("fumble", 2.9), A.Action("cower", 3.8), A.Action("turn_to", 4.5, target=(-3, 0, 0))]
    p = perf(actions=acts, postures=[(0, "neutral"), (1.0, "arms_crossed"), (2.0, "cautious_alert")],
             listen_words=[{"text": "never", "start": 1.0, "end": 1.4, "line": "l1"}], confusing=[(0.2, 1.5)])
    out = A.perform(p, FPS, 180)
    for bone, vals in out["bones"].items():
        for a, b in zip(vals, vals[1:]):
            assert max(abs(x - y) for x, y in zip(a, b)) < 35, bone


def test_postures_differ_and_blend_in():
    p = perf(postures=[(0.0, "neutral"), (1.0, "hands_on_hips")])
    out = A.perform(p, FPS, 90)
    arm0, arm_mid, arm_end = (out["bones"]["arm.R"][i][2] for i in (20, 33, 85))
    assert abs(arm_end - arm0) > 15                      # a real pose change
    assert min(arm0, arm_end) <= arm_mid <= max(arm0, arm_end) + 1   # reached through the blend, not a jump


def test_spring_follow_through_lags_and_rings_down():
    drive = [0.0] * 10 + [min(1.0, k / 6) for k in range(30)] + [1.0] * 80
    s = A.spring_follow(drive, FPS, gain=1.0)
    assert max(abs(v) for v in s[10:40]) > 1e-3         # swings when the motion starts/stops
    assert abs(s[-1]) < 0.2 * max(abs(v) for v in s)    # and settles


def test_euler_to_quat_identity_and_unit_length():
    assert A.euler_to_quat((0, 0, 0)) == (1.0, 0.0, 0.0, 0.0)
    q = A.euler_to_quat((30, -20, 70))
    assert abs(math.sqrt(sum(c * c for c in q)) - 1) < 1e-9
