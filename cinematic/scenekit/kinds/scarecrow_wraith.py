"""scarecrow_wraith rig (pure Python, no bpy): a lanky straw-stuffed scarecrow lashed to a wooden T post, a
burlap sack head with stitched glowing eyes, a patched coat, a floppy hat and a crow on its shoulder. The post
is part of the piece (it stays where it is); the body comes off it. Pose is an analytic function of t.

  {"id": "scarecrow", "kind": "scarecrow_wraith", "pos": [x, y, ground_z], "yaw": deg, "scale": 1.0,
   "twitch": {"at": 1.0, "dur": 0.8},     # wakes: the slumped head jerks up, the eyes ignite, the crow startles
   "unhook": {"at": 4.0, "dur": 0.9},     # drops off the pole: arms tear off the crossbar, lands, knees buckle
   "lurch":  {"at": 7.0, "dur": 1.1}}     # one heavy step toward +y, torso pitched, the right arm reaching
Absent beats: twitch is done (awake), unhook and lurch are off (it hangs on the post). Use lurch after unhook.
Local space: +y = its front, +z up, origin on the ground at the foot of the post's front.
Anchors: face (LIVE: between the stitched eyes), eye (LIVE), crow (LIVE: the crow's head), hand (LIVE: right
hand), body, top.
"""
from __future__ import annotations

import math

from .. import pieces
from ..common import add, wave

KIND = {"height": 3.2, "box": ((-1.45, -0.62, -0.25), (1.45, 3.45, 3.32)), "fill": 1.1, "rig": "scarecrow_wraith",
        "anchors": {"face": (0.0, 0.36, 2.72), "eye": (0.07, 0.34, 2.75), "body": (0.0, 0.3, 1.7),
                    "top": (0.0, 0.1, 3.1), "crow": (-0.3, 0.1, 2.75), "hand": (0.4, 0.8, 1.2)}}

G = {
    "post": (0.0, -0.22),          # post centre (x, y); radius 0.075
    "post_top": 3.05,
    "bar_z": 2.52,                 # crossbar centre height
    "bar_half": 1.3,
    "thigh": 0.52, "shin": 0.52,
    "ankle_h": 0.1,                # sole -> ankle
    "spine": 0.6, "neck": 0.9,     # pelvis -> chest, pelvis -> neck base
    "head_up": 0.22,               # neck base -> sack centre
    "sh_w": 0.27, "hip_w": 0.12,
    "arm_n": 10,
}
PEL_HUNG = (0.0, 0.14, 1.6)
PEL_STAND = (0.0, 0.78, 1.08)
WRIST_HUNG = (1.06, -0.08, 2.5)


def _lerp(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def _cl(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def _sm(x):
    x = _cl(x)
    return x * x * (3 - 2 * x)


def _impulse(key, t, decay, freq, ph=0.0):
    if not key:
        return 0.0
    tau = t - float(key.get("at", 0.0))
    if tau <= 0.0:
        return 0.0
    return math.exp(-tau / decay) * math.sin(2 * math.pi * freq * tau + ph) * min(1.0, tau / 0.04)


def _env(key, t, decay, rise=0.06):
    if not key:
        return 0.0
    tau = t - float(key.get("at", 0.0))
    if tau <= 0.0:
        return 0.0
    return math.exp(-tau / decay) * min(1.0, tau / rise)


def _sub(key, a, b):
    """The part of a beat from fraction a to b of its duration (for staged feet)."""
    if not key:
        return None
    at, dur = float(key.get("at", 0.0)), float(key.get("dur", 1.0))
    return {"at": at + a * dur, "dur": (b - a) * dur}


def beats(e: dict, t: float) -> dict:
    tw, un, lu = e.get("twitch"), e.get("unhook"), e.get("lurch")
    return {"awake": pieces.spring_ramp(tw, t, 0.32) if tw else 1.0,
            "awake01": pieces.ramp(tw, t) if tw else 1.0,
            "jolt": _impulse(tw, t, 0.38, 2.4), "jolt2": _impulse(tw, t, 0.5, 1.7, 1.1),
            "un": pieces.spring_ramp(un, t, 0.36) if un else 0.0,
            "un01": pieces.ramp(un, t) if un else 0.0,
            "un_arm": pieces.spring_ramp(un, t, 0.3, 0.15) if un else 0.0,
            "land": _env(_sub(un, 1.0, 1.0), t, 0.45) if un else 0.0,
            "lu": pieces.spring_ramp(lu, t, 0.55) if lu else 0.0,
            "lu01": pieces.ramp(lu, t) if lu else 0.0,
            "rf": pieces.ramp(_sub(lu, 0.0, 0.62), t) if lu else 0.0,
            "lf": pieces.ramp(_sub(lu, 0.4, 1.0), t) if lu else 0.0,
            "lu_arm": pieces.spring_ramp(lu, t, 0.3, 0.12) if lu else 0.0,
            "flap": max(_env(tw, t, 1.1), _env(un, t, 1.4), _env(_sub(lu, 0.3, 1.0), t, 0.9))}


def _lean(b, t):
    return (0.16 * (1 - b["un01"]) + 0.3 * math.sin(math.pi * _cl(b["un01"])) + 0.2 * b["land"]
            + 0.36 * b["lu"] + 0.025 * wave(t, 0.3, 0.4))


def _spine(e, t, b):
    un, lu = b["un"], b["lu"]
    p = list(_lerp(PEL_HUNG, PEL_STAND, un))
    p[2] = PEL_HUNG[2] + (PEL_STAND[2] - PEL_HUNG[2]) * un
    hung = 1.0 - _cl(b["un01"])
    p[0] += 0.03 * wave(t, 0.23, 0.2) * hung
    p[1] += 0.02 * wave(t, 0.19, 1.3) * hung + 1.1 * lu
    p[2] += -0.1 * math.sin(math.pi * _cl(b["lu01"])) + 0.008 * wave(t, 0.25, 0.7) * (1 - hung)
    lean = _lean(b, t)
    roll = (0.05 * wave(t, 0.17, 2.0) + 0.12 * math.sin(math.pi * _cl(b["lu01"])) - 0.08 * b["jolt"]
            + 0.06 * hung * wave(t, 0.11, 0.5))
    d = (math.sin(roll), math.sin(lean) * math.cos(roll), math.cos(lean) * math.cos(roll))
    side = (math.cos(roll), 0.0, -math.sin(roll))
    pel = tuple(p)
    chest = add(pel, tuple(c * G["spine"] for c in d))
    neck = add(add(pel, tuple(c * G["neck"] for c in d)), (0.0, 0.05 * lean, 0.0))
    return pel, chest, neck, d, side, lean, roll


def head_frame(e, t, b, neck):
    lag = _lean(b, t) - _lean(beats(e, t - 0.16), t - 0.16)
    aw = b["awake"]
    pitch = -0.6 + 0.5 * aw - 0.9 * lag + 0.05 * wave(t, 0.2, 0.3) - 0.18 * b["lu"] + 0.25 * b["land"]
    roll = 0.38 * (1 - min(1.0, aw)) + 0.45 * b["jolt"] + 0.1 * wave(t, 0.13, 1.7) - 0.15 * b["lu"]
    yaw = 0.3 * b["jolt2"] + 0.1 * wave(t, 0.09, 0.2) + 0.08 * b["lu"]
    R = pieces._euler_xyz(pitch, roll, yaw)
    up = pieces._mat(R, (0.0, 0.0, G["head_up"]))
    return add(neck, up), (pitch, roll, yaw), R


def _arm(S, W, sx, droop, out):
    E = add(_lerp(S, W, 0.5), (out * sx, 0.0, -droop))
    n = G["arm_n"]
    return [tuple((1 - q) ** 2 * a + 2 * (1 - q) * q * m + q * q * c for a, m, c in zip(S, E, W))
            for q in (i / (n - 1) for i in range(n))]


def _knee(H, A, fwd=(0.0, 1.0, 0.0)):
    L1, L2 = G["thigh"], G["shin"]
    d = [a - h for a, h in zip(A, H)]
    D = math.sqrt(sum(c * c for c in d)) or 1e-6
    if D >= L1 + L2 - 1e-4:
        return _lerp(H, A, L1 / (L1 + L2)), A
    a = (L1 * L1 - L2 * L2 + D * D) / (2 * D)
    h = math.sqrt(max(0.0, L1 * L1 - a * a))
    u = [c / D for c in d]
    k = sum(f * c for f, c in zip(fwd, u))
    n = [f - k * c for f, c in zip(fwd, u)]
    nl = math.sqrt(sum(c * c for c in n)) or 1e-6
    n = [c / nl for c in n]
    return tuple(hh + u_ * a + n_ * h for hh, u_, n_ in zip(H, u, n)), A


def pose(e: dict, t: float) -> dict:
    s = float(e.get("scale", 1.0))
    pos = tuple(e.get("pos") or (0, 0, 0))
    yaw = math.radians(float(e.get("yaw", 0.0)))
    R = pieces._euler_xyz(0.0, 0.0, yaw)
    b = beats(e, t)
    pel, chest, neck, d, side, lean, roll = _spine(e, t, b)
    hc, hrot, HR = head_frame(e, t, b, neck)
    sh_top = add(neck, tuple(-c * 0.09 for c in d))
    S = {sx: add(sh_top, tuple(sx * G["sh_w"] * c for c in side)) for sx in (1, -1)}
    # arms: tied to the crossbar -> torn off and hanging -> the right one reaching on the lurch
    arms = {}
    ua, la = b["un_arm"], b["lu_arm"]
    for sx in (1, -1):
        hung = (sx * WRIST_HUNG[0] + 0.01 * wave(t, 0.3, sx), WRIST_HUNG[1], WRIST_HUNG[2])
        hang = add(S[sx], (sx * 0.1, 0.14 + 0.03 * wave(t, 0.21, sx), -0.76))
        W = _lerp(hung, hang, min(1.0, ua))
        if ua > 1.0:                                          # the overshoot swings the hands forward and in
            W = add(W, (-sx * 0.25 * (ua - 1.0), 0.9 * (ua - 1.0), 0.35 * (ua - 1.0)))
        if sx > 0:
            reach = add(S[sx], (0.06, 0.7, -0.12 + 0.03 * wave(t, 0.5, 0.0)))
            W = _lerp(W, reach, la)
        else:
            back = add(S[sx], (-0.14, -0.32, -0.66))
            W = _lerp(W, back, 0.7 * la)
        W = add(W, (0.0, 0.0, 0.05 * b["jolt"] * (1.0 - min(1.0, ua))))
        tied = 1.0 - min(1.0, ua)
        droop = 0.07 * tied + 0.12 * (1 - tied) * (1 - 0.8 * (la if sx > 0 else 0.0))
        arms[sx] = _arm(S[sx], W, sx, droop, 0.05 + 0.06 * (1 - tied))
    # legs: dangling under the post -> planted -> a staggering step
    legs, feet = {}, {}
    uf = _sm(b["un01"] * 1.15) if b["un01"] < 1.0 else 1.0
    for sx in (1, -1):
        Hp = add(add(pel, tuple(sx * G["hip_w"] * c for c in side)), tuple(-0.05 * c for c in d))
        hang = add(Hp, (sx * 0.03 + 0.02 * wave(t, 0.27, sx), 0.08 + 0.05 * wave(t, 0.21, 2 * sx), -0.99))
        plant = (sx * 0.17, PEL_STAND[1] + (0.06 if sx > 0 else -0.1), G["ankle_h"])
        A = _lerp(hang, plant, uf)
        if sx > 0:
            A = add(A, (0.0, 1.25 * b["rf"], 0.26 * math.sin(math.pi * b["rf"])))
            pitch = -0.7 * (1 - uf) + 0.35 * math.sin(math.pi * b["rf"]) - 0.15 * math.sin(2 * math.pi * b["rf"])
        else:
            A = add(A, (0.0, 0.85 * b["lf"], 0.07 * math.sin(math.pi * b["lf"])))
            pitch = -0.7 * (1 - uf) - 0.25 * math.sin(math.pi * b["lf"])
        K, A = _knee(Hp, A, (0.0, 1.0, 0.15))
        legs[sx] = (Hp, K, A)
        feet[sx] = (A, pitch, sx * 0.12)
    # the crow on the left shoulder: lags, flaps off when startled, settles
    bl = beats(e, t - 0.1)
    _, _, neck_l, d_l, side_l, _, _ = _spine(e, t - 0.1, bl)
    perch = add(add(neck_l, tuple(-c * 0.06 for c in d_l)), tuple(-G["sh_w"] * 0.95 * c for c in side_l))
    F = b["flap"]
    hop = 0.22 * F * (0.6 + 0.4 * math.sin(2 * math.pi * 1.3 * t))
    crow = add(perch, (0.02 * F * math.sin(t * 5.0), -0.03, 0.075 + hop))
    hy = 0.7 * math.tanh(3.0 * math.sin(0.55 * t + 1.0)) + 0.25 * math.tanh(4 * math.sin(1.3 * t))
    wing = F * (0.55 + 0.75 * (0.5 + 0.5 * math.sin(2 * math.pi * 6.5 * t)))
    crow_pitch = -0.35 * F + 0.08 * wave(t, 0.4, 1.0)
    crow_head = add(crow, (0.0, 0.08, 0.075))
    face = add(hc, pieces._mat(HR, (0.0, 0.205, 0.02)))
    eye = add(hc, pieces._mat(HR, (0.07, 0.19, 0.045)))
    return {"loc": pos, "rot": (0.0, 0.0, yaw), "scale": (s, s, s), "R": R, "beats": b,
            "pelvis": pel, "chest": chest, "neck": neck, "spine_dir": d, "side": side, "lean": lean, "roll": roll,
            "head": hc, "head_rot": hrot, "head_R": HR, "shoulders": S, "arm_r": arms[1], "arm_l": arms[-1],
            "legs": legs, "feet": feet,
            "crow": {"pos": crow, "yaw": 0.35 + 0.15 * wave(t, 0.2, 0.0), "pitch": crow_pitch, "wing": wing,
                     "head_yaw": hy, "F": F},
            "live": {"face": face, "eye": eye, "crow": crow_head, "hand": arms[1][-1]}}
