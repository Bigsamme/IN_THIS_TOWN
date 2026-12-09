"""Camera rules: framings keep faces in frame, motivated move styles, line-of-sight checks and fixes, the 180 rule,
captions below faces and inside the safe zone."""
import math

from engine import camera_rig as C

CFG = {"back_angle_max_deg": 75, "min_subject_height_frac": 0.18, "sweep_degrees": [30, -30, 45, -45, 90, -90]}


def world(subjects=None, blockers=None):
    subjects = subjects or {"red": {"pos": (0.0, 0.0, 0.0), "yaw": 0.0, "h": 2.0}}
    return {"subjects": {k: (lambda v: (lambda t: dict(v)))(v) for k, v in subjects.items()},
            "blockers": blockers or [], "waypoints": {"crane": {"pos": [0, -30, 12], "target": [0, 0, 1], "lens": 24}}}


def shot(**kw):
    s = {"t0": 0.0, "t1": 2.0, "framing": "medium", "subjects": ["red"], "style": "static"}
    s.update(kw)
    return s


def test_every_framing_keeps_the_face_in_frame_and_from_the_front():
    w = world()
    for fr in ("wide", "medium", "medium_close", "close", "extreme_close", "low_hero"):
        s = shot(framing=fr)
        assert C.check_shot(s, w, CFG) == [], fr
        cam = C.solve(s, 1.0, w)
        pr = C.project(cam, C.face_point(w["subjects"]["red"](0)))
        assert abs(pr[0]) < 0.6 and abs(pr[1]) < 0.9


def test_tighter_framings_are_tighter():
    w = world()
    spans = []
    for fr in ("wide", "medium", "medium_close", "close", "extreme_close"):
        cam = C.solve(shot(framing=fr), 1.0, w)
        d = math.dist(cam["pos"], (0, 0, 1.7))
        spans.append(2 * d * math.tan(C.vfov(cam["lens"]) / 2))    # metres of world the frame height covers
    assert spans == sorted(spans, reverse=True)


def test_static_is_locked_push_in_closes_in_and_shake_only_on_hits():
    w = world()
    a, b = C.solve(shot(style="static"), 0.1, w), C.solve(shot(style="static"), 1.9, w)
    assert a["pos"] == b["pos"]
    p0, p1 = C.solve(shot(style="push_in"), 0.0, w), C.solve(shot(style="push_in"), 2.0, w)
    assert math.dist(p1["pos"], p1["target"]) < 0.8 * math.dist(p0["pos"], p0["target"])
    hit = shot(hits=[1.0])
    assert C.solve(hit, 0.9, w)["pos"] == a["pos"]          # nothing before the hit
    assert C.solve(hit, 1.05, w)["pos"] != a["pos"]         # shake on it
    assert C.solve(hit, 1.6, w)["pos"] == a["pos"]          # and it's gone 0.45 s later


def test_drift_leaves_and_drift_in_arrives_on_the_authored_spot():
    w = world()
    out = shot(framing="establish", subjects=[], waypoint="crane", style="drift")
    inn = shot(framing="establish", subjects=[], waypoint="crane", style="drift_in")
    assert math.dist(C.solve(out, 0.0, w)["pos"], (0, -30, 12)) < 1e-6
    assert math.dist(C.solve(inn, 2.0, w)["pos"], (0, -30, 12)) < 1e-6


def test_blocked_view_is_found_and_fixed():
    s = shot()
    cam = C.solve(s, 1.0, world())
    mid = [(c + f) / 2 for c, f in zip(cam["pos"], (0, 0, 1.7))]
    wall = {"id": "wall", "min": [mid[0] - 0.3, mid[1] - 0.3, 0], "max": [mid[0] + 0.3, mid[1] + 0.3, 4]}
    w = world(blockers=[wall])
    assert any(code == "BLOCK" for code, _d, _t in C.check_shot(s, w, CFG))
    ok, before = C.fix_shot(s, w, CFG)
    assert ok and before and s["fix"]
    assert C.check_shot(s, w, CFG) == []


def test_back_of_head_and_lens_hogging_bystanders_are_rejected():
    w = world()
    assert any(c == "BACK" for c, _d, _t in C.check_shot(shot(az=160), w, CFG))
    assert C.check_shot(shot(az=160, allow_back=True), w, CFG) == []
    cam = C.solve(shot(), 1.0, w)
    near = (cam["pos"][0] * 0.85, cam["pos"][1] * 0.85, 0.0)        # someone right in front of the lens
    w2 = world({"red": {"pos": (0.0, 0.0, 0.0), "yaw": 0.0, "h": 2.0},
                "mia": {"pos": near, "yaw": 0.0, "h": 2.0}})
    assert any(c in ("NEAR", "BLOCK") for c, _d, _t in C.check_shot(shot(), w2, CFG))


def test_line_side_detects_crossing_the_line():
    w = world({"a": {"pos": (0.0, 0.0, 0.0), "yaw": -90.0, "h": 2.0},     # facing each other along x
               "b": {"pos": (4.0, 0.0, 0.0), "yaw": 90.0, "h": 2.0}})
    s1 = shot(t0=0, t1=1, subjects=["a"], az=0)
    same = shot(t0=1, t1=2, subjects=["b"], az=-2 * C.FRAMINGS["medium"][4])   # mirrored 3/4: same side
    cross = shot(t0=1, t1=2, subjects=["b"], az=0)                              # both on their own left: crosses
    assert C.line_side(s1, same, w, 0) > 0
    assert C.line_side(s1, cross, w, 0) < 0


def test_captions_sit_below_faces_and_inside_the_safe_zone():
    w = world()
    plan = {"shots": [shot(framing="medium_close", t1=3.0)],
            "captions": [{"t0": 0.2, "t1": 1.0, "words": []}, {"t0": 1.2, "t1": 2.0, "words": []}]}
    cfg = {"captions": {"safe_bottom_frac": 0.2, "safe_right_frac": 0.15}}
    ys = C.caption_layout(plan, w, cfg)
    faces = C.face_rects(plan, w, 0.5)
    assert faces
    for y in ys:
        box = (C.CAPTION_X0, y, C.CAPTION_X0 + C.CAPTION_W, y + C.CAPTION_H)
        assert box[3] <= 0.8 + 1e-9 and box[2] <= 0.85 + 1e-9
        assert not any(C.overlap(box, f["rect"]) for f in faces)
        assert y >= max(f["rect"][3] for f in faces)        # below the face
