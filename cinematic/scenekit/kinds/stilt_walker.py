"""stilt_walker rig (pure Python, no bpy): a small hunched body carried high on four long jointed stilt legs
(knees above the body, like a harvestman), a long trailing coat, thin praying arms, and a pale porcelain mask
with glowing eye slits under a tall cowl. Analytic in t.

  {"id": "walker", "kind": "stilt_walker", "pos": [x, y, ground_z], "yaw": deg, "scale": 1.0,
   "unfold": {"at": 0.8, "dur": 2.2},      # from a folded crouch the legs straighten and lift the body (overshoot)
   "step": {"at": 5.0, "dur": 1.0},        # the front-right leg lifts high and plants ahead; the body follows late
   "lean_down": {"at": 8.0, "dur": 1.3}}   # the body swoops down and forward at the lens, the mask tilting up
Absent beats: unfold is done (standing), step and lean_down are off.
Local space: +y = its front, +z up, origin on the ground under the body.
Anchors: mask (LIVE: between the eye slits), eye (LIVE), body (LIVE), feet (LIVE: the stepping foot), top.
"""
from __future__ import annotations

import math

from .. import pieces
from ..common import add, wave

KIND = {"height": 6.5, "box": ((-3.7, -3.6, -0.2), (3.7, 4.9, 7.6)), "fill": 1.8, "rig": "stilt_walker",
        "anchors": {"mask": (0.0, 0.62, 5.95), "eye": (0.06, 0.62, 6.0), "body": (0.0, 0.0, 5.0),
                    "top": (0.0, 0.2, 6.5), "foot": (2.0, 1.9, 0.0)}}

G = {
    "L1": 3.2, "L2": 3.0,              # hip -> knee, knee -> ankle
    "stilt": 1.3,                      # ankle -> tip (nearly vertical)
    "body_up": (0.0, 0.0, 5.3), "body_fold": (0.0, -0.3, 1.5),
    "feet_up": {(1, 1): (2.0, 1.9), (-1, 1): (-2.0, 1.9), (1, -1): (2.0, -1.9), (-1, -1): (-2.0, -1.9)},
    "feet_fold": {(1, 1): (1.35, 1.2), (-1, 1): (-1.35, 1.2), (1, -1): (1.35, -1.2), (-1, -1): (-1.35, -1.2)},
    "hip": (0.28, 0.24, -0.12),
    "arm_n": 9,
}
LEGS = ((1, 1), (-1, 1), (1, -1), (-1, -1))   # (side x, front/back y)


def _lerp(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def _cl(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def _sm(x):
    x = _cl(x)
    return x * x * (3 - 2 * x)


def _sub(key, a, b):
    if not key:
        return None
    at, dur = float(key.get("at", 0.0)), float(key.get("dur", 1.0))
    return {"at": at + a * dur, "dur": (b - a) * dur}


def _after(key, frac, t):
    if not key:
        return -1.0
    return t - (float(key.get("at", 0.0)) + frac * float(key.get("dur", 1.0)))


def beats(e: dict, t: float) -> dict:
    uf, st, ld = e.get("unfold"), e.get("step"), e.get("lean_down")
    return {"unfold": pieces.spring_ramp(uf, t, 0.5) if uf else 1.0,
            "unfold01": pieces.ramp(uf, t) if uf else 1.0,
            "feet": pieces.ramp(_sub(uf, 0.0, 0.7), t) if uf else 1.0,
            "lift": pieces.ramp(_sub(st, 0.0, 0.75), t) if st else 0.0,
            "shift": pieces.spring_ramp(st, t, 0.4, 0.2) if st else 0.0,
            "plant": _after(st, 0.75, t),
            "lean": pieces.spring_ramp(ld, t, 0.42) if ld else 0.0,
            "lean01": pieces.ramp(ld, t) if ld else 0.0}


def _body(e, t, b):
    B = _lerp(G["body_fold"], G["body_up"], b["unfold"])
    B = add(B, (0.05 * wave(t, 0.21, 0.3), 0.7 * b["shift"] + 2.3 * b["lean"], -2.7 * b["lean"]
                + 0.06 * wave(t, 0.3, 1.1)))
    pitch = math.radians(-14.0 - 34.0 * b["lean"] + 12.0 * (1 - b["unfold01"]) + 3.0 * wave(t, 0.17, 0.8)
                         - 6.0 * (b["shift"] - _cl(b["shift"])))
    roll = math.radians(3.0 * wave(t, 0.13, 2.0) + 6.0 * math.sin(math.pi * b["lift"]))
    return B, pieces._euler_xyz(pitch, roll, 0.0), pitch, roll


def _knee(H, A, pole, L1, L2):
    d = [a - h for a, h in zip(A, H)]
    D = math.sqrt(sum(c * c for c in d)) or 1e-6
    if D >= L1 + L2 - 1e-4:
        return _lerp(H, A, L1 / (L1 + L2))
    a = (L1 * L1 - L2 * L2 + D * D) / (2 * D)
    h = math.sqrt(max(0.0, L1 * L1 - a * a))
    u = [c / D for c in d]
    k = sum(p * c for p, c in zip(pole, u))
    n = [p - k * c for p, c in zip(pole, u)]
    nl = math.sqrt(sum(c * c for c in n)) or 1e-6
    return tuple(hh + uu * a + nn / nl * h for hh, uu, nn in zip(H, u, n))


def pose(e: dict, t: float) -> dict:
    s = float(e.get("scale", 1.0))
    pos = tuple(e.get("pos") or (0, 0, 0))
    R = pieces._euler_xyz(0.0, 0.0, math.radians(float(e.get("yaw", 0.0))))
    b = beats(e, t)
    B, BR, pitch, roll = _body(e, t, b)
    legs = {}
    for (sx, sy) in LEGS:
        hip = add(B, pieces._mat(BR, (sx * G["hip"][0], sy * G["hip"][1], G["hip"][2])))
        fu, ff = G["feet_up"][(sx, sy)], G["feet_fold"][(sx, sy)]
        fx, fy = _lerp(ff, fu, b["feet"])
        fz = 0.0
        wob = 0.0
        if (sx, sy) == (1, 1) and b["lift"] > 0.0:
            q = b["lift"]
            fx, fy = fx - 0.35 * _sm(q), fy + 1.9 * _sm(q)
            fz = 1.25 * math.sin(math.pi * q) ** 0.8
            if b["plant"] > 0.0:
                tau = b["plant"]
                wob = 0.5 * math.exp(-tau / 0.35) * math.sin(2 * math.pi * 3.2 * tau)
                fy += 0.08 * math.exp(-tau / 0.25) * math.sin(2 * math.pi * 2.5 * tau)
        fx += 0.02 * wave(t, 0.4, sx + 2 * sy)
        foot = (fx, fy, fz)
        ankle = (fx - sx * 0.12, fy - sy * 0.1, fz + G["stilt"])
        out = (sx * 0.9, sy * 0.35, 0.0)
        pole = (out[0], out[1], 1.7 + wob)
        knee = _knee(hip, ankle, pole, G["L1"], G["L2"])
        legs[(sx, sy)] = (hip, knee, ankle, foot)
    # neck, head and mask (the head lags the body and keeps the mask turned toward the front / up)
    bl = beats(e, t - 0.12)
    Bl, BRl, pitch_l, _ = _body(e, t - 0.12, bl)
    neck0 = add(B, pieces._mat(BR, (0.0, 0.26, 0.4)))
    tilt = math.radians(14.0 * math.tanh(3.0 * math.sin(0.45 * t + 0.5)) + 10.0 * b["lean"])
    hp = -0.75 * pitch_l + math.radians(-8.0 + 22.0 * b["lean"] + 4.0 * wave(t, 0.23, 0.1))
    HR = pieces._euler_xyz(pitch + hp, roll * 0.5 + tilt, math.radians(5.0 * wave(t, 0.11, 0.4)))
    head = add(neck0, pieces._mat(HR, (0.0, 0.2, 0.18)))
    neck = [_lerp(add(B, pieces._mat(BR, (0.0, 0.05, 0.25))), neck0, 0.5), neck0, add(neck0, pieces._mat(HR, (0.0, 0.1, 0.1))), head]
    mask = add(head, pieces._mat(HR, (0.0, 0.2, 0.0)))
    eye = add(head, pieces._mat(HR, (0.055, 0.19, 0.04)))
    # arms: hands held together in front like praying -> reaching at the lens on the lean
    arms = {}
    for sx in (1, -1):
        S = add(B, pieces._mat(BR, (sx * 0.24, 0.16, 0.3)))
        rest = add(B, pieces._mat(BR, (sx * 0.06, 0.62, -0.5 + 0.03 * wave(t, 0.5, sx))))
        reach = add(B, pieces._mat(BR, (sx * 0.4, 1.4, 0.15)))
        W = _lerp(rest, reach, b["lean"])
        E = add(_lerp(S, W, 0.5), pieces._mat(BR, (sx * 0.3 * (1 - 0.5 * b["lean"]), -0.12, -0.18)))
        n = G["arm_n"]
        arms[sx] = [tuple((1 - q) ** 2 * a + 2 * (1 - q) * q * m + q * q * c for a, m, c in zip(S, E, W))
                    for q in (i / (n - 1) for i in range(n))]
    return {"loc": pos, "rot": (0.0, 0.0, math.radians(float(e.get("yaw", 0.0)))), "scale": (s, s, s), "R": R,
            "beats": b, "body": B, "body_R": BR, "pitch": pitch, "legs": legs, "head": head, "head_R": HR,
            "neck": neck, "arms": arms,
            "live": {"mask": mask, "eye": eye, "body": B, "foot": legs[(1, 1)][3]}}
