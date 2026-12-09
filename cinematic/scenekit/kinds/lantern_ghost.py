"""lantern_ghost rig (pure Python, no bpy): a tall hooded shroud that drifts a little above the ground (or the
water), carrying a swinging lantern. Its whole pose is an analytic function of t, so the anchors are exact.

  {"id": "ghost", "kind": "lantern_ghost", "pos": [x, y, ground_z], "yaw": deg, "scale": 1.0,
   "appear": {"at": 1.0, "dur": 2.0, "from": -4.6},   # rises out of the ground mist (spring overshoot)
   "raise_lantern": {"at": 4.0, "dur": 1.0},          # lifts the lantern up in front of the hood; it swings
   "reach": {"at": 7.0, "dur": 0.9, "amount": 1.0},   # the free arm shoots out toward +y, the sleeve lags
   "smile": {"at": 9.0, "dur": 0.6}}                  # a thin glowing grin lights up under the eyes
                                                       # (amount < 1: a shorter reach, e.g. to a till's scanner)
Absent beats: appear is fully on, raise_lantern and reach are off (lantern held low at its side).
Local space: +y = its front, +z up, origin on the ground under it (it hovers ~0.3 m above that).
Anchors: eye (inside the hood), body, top, lantern (LIVE: the lantern's centre), hand (LIVE: reaching hand),
flame (LIVE: the candle flame).
"""
from __future__ import annotations

import math

from .. import pieces
from ..common import add, wave

KIND = {"height": 4.4, "box": ((-1.25, -2.1, -0.6), (1.2, 3.2, 4.45)), "fill": 1.3, "rig": "lantern_ghost",
        "anchors": {"eye": (0.0, 0.37, 3.55), "body": (0.0, 0.0, 2.3), "top": (0.0, -0.1, 4.3),
                    "lantern": (0.66, 0.32, 1.4), "hand": (-0.6, 0.28, 2.0), "flame": (0.66, 0.32, 1.4)}}

G = {
    "head": (0.0, 0.03, 3.55),          # centre of the hood's hollow
    "eyes": ((0.105, 0.37, 3.55), (-0.105, 0.37, 3.55)),
    "sh_r": (0.43, 0.02, 3.06),         # shoulders
    "sh_l": (-0.43, 0.02, 3.06),
    "hand_r_rest": (0.7, 0.3, 2.0),     # lantern hand, held low at the side
    "hand_r_up": (0.48, 1.05, 3.42),    # raised in front of the hood
    "hand_l_rest": (-0.62, 0.26, 2.02),
    "hand_l_reach": (-0.2, 2.3, 2.85),  # reaching at the lens
    "bail": 0.26,                       # hand -> lantern top (the bail ring and a short chain)
    "lantern_h": 0.52,                  # lantern height (cap tip to feet)
    "flame_dz": 0.27,                   # lantern top -> flame centre
    "hover": 0.32,
    "arm_n": 12,                        # skeleton points per arm (the builder draws exactly these)
}


def _rx(v, a):
    c, s = math.cos(a), math.sin(a)
    return (v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c)


def _ry(v, a):
    c, s = math.cos(a), math.sin(a)
    return (v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c)


def beats(e: dict, t: float) -> dict:
    ak = e.get("appear")
    return {"appear": pieces.spring_ramp(ak, t, 0.7) if ak else 1.0,
            "appear01": pieces.ramp(ak, t),
            "raise": pieces.spring_ramp(e.get("raise_lantern"), t, 0.42) if e.get("raise_lantern") else 0.0,
            "reach": (pieces.spring_ramp(e.get("reach"), t, 0.38) * float(e["reach"].get("amount", 1.0))
                      if e.get("reach") else 0.0)}


def _lerp(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def hand_r(e, t):
    return _lerp(G["hand_r_rest"], G["hand_r_up"], beats(e, t)["raise"])


def hand_l(e, t):
    b = beats(e, t)
    h = _lerp(G["hand_l_rest"], G["hand_l_reach"], b["reach"])
    return add(h, (0.03 * wave(t, 0.4, 1.0), 0.02 * wave(t, 0.3, 2.0), 0.04 * wave(t, 0.35, 0.5)))


def arm_points(e: dict, t: float, side: str):
    """Shoulder -> hand skeleton (quadratic through a drooping elbow), scale-1 local. Each point reads the
    beats a little EARLIER the further it is from the hand, so the forearm leads and the upper arm follows."""
    n = G["arm_n"]
    S = G["sh_r"] if side == "r" else G["sh_l"]
    sx = 1.0 if side == "r" else -1.0
    H = hand_r(e, t) if side == "r" else hand_l(e, t)
    ext = beats(e, t)["raise" if side == "r" else "reach"]
    mid = _lerp(S, H, 0.5)
    E = add(mid, (0.16 * sx * (1.0 - 0.6 * ext), -0.1 + 0.05 * ext, -0.2 * (1.0 - 0.7 * ext)))
    pts = []
    for i in range(n):
        q = i / (n - 1)
        pts.append(tuple((1 - q) ** 2 * a + 2 * (1 - q) * q * b + q * q * c for a, b, c in zip(S, E, H)))
    return pts


def _swing(e: dict, t: float):
    """Lantern pendulum angles (rad) about local x (fore/aft) and y (sideways): a slow idle, a big decaying
    swing after the raise, a kick back when the other arm lunges, and a trail as the body rises."""
    sx = 0.09 * wave(t, 0.33, 0.3)
    sy = 0.07 * wave(t, 0.29, 1.9)
    rk = e.get("raise_lantern")
    if rk:
        tau = t - float(rk.get("at", 0.0)) - 0.55 * float(rk.get("dur", 1.0))
        if tau > 0.0:
            env = math.exp(-tau / 1.5) * (1.0 - math.exp(-tau / 0.15))
            sx += 0.55 * env * math.sin(2 * math.pi * 0.85 * tau)
            sy += 0.22 * env * math.sin(2 * math.pi * 0.85 * tau + 1.2)
    kk = e.get("reach")
    if kk:
        tau = t - float(kk.get("at", 0.0))
        if tau > 0.0:
            sx -= 0.35 * math.exp(-tau / 1.1) * math.sin(2 * math.pi * 0.9 * tau)
    ak = e.get("appear")
    if ak:
        tau = t - float(ak.get("at", 0.0))
        dur = float(ak.get("dur", 2.0))
        if 0.0 < tau:
            sy += 0.25 * math.exp(-tau / (0.8 * dur)) * math.sin(2 * math.pi * 0.7 * tau)
    return sx, sy


def lantern_frame(e: dict, t: float):
    """-> (pivot = the hand, (rx, ry) swing, lantern centre, flame centre), scale-1 local."""
    P = hand_r(e, t)
    rx, ry = _swing(e, t)

    def rot(v):
        return _rx(_ry(v, ry), rx)
    c = add(P, rot((0.0, 0.0, -(G["bail"] + 0.5 * G["lantern_h"]))))
    f = add(P, rot((0.0, 0.0, -(G["bail"] + G["flame_dz"]))))
    return P, (rx, ry), c, f


def pose(e: dict, t: float) -> dict:
    s = float(e.get("scale", 1.0))
    pos = list(e.get("pos") or [0, 0, 0])
    b = beats(e, t)
    ak = e.get("appear") or {}
    frm = float(ak.get("from", -4.6))
    z = pos[2] + frm * (1.0 - b["appear"]) + (G["hover"] + 0.07 * wave(t, 0.21, 0.4)) * s
    x = pos[0] + 0.1 * s * wave(t, 0.05, 2.0)
    y = pos[1] + 0.08 * s * wave(t, 0.04, 0.7)
    reach = b["reach"]
    pitch = math.radians(-7.0 * reach - 3.0 * b["raise"] + 1.5 * wave(t, 0.13, 0.2) + 6.0 * (1.0 - b["appear01"]))
    roll = math.radians(2.2 * wave(t, 0.09, 1.4))
    yaw = math.radians(float(e.get("yaw", 0.0)) + 3.0 * wave(t, 0.05, 0.9) - 5.0 * reach)
    R = pieces._euler_xyz(pitch, roll, yaw)
    breathe = wave(t, 0.18, 1.0)
    sc = (s * (1 + 0.01 * breathe), s * (1 + 0.01 * breathe), s * (1 - 0.006 * breathe))
    piv, sw, lc, fl = lantern_frame(e, t)
    return {"loc": (x, y, z), "rot": (pitch, roll, yaw), "scale": sc, "R": R, "beats": b,
            "arm_r": arm_points(e, t, "r"), "arm_l": arm_points(e, t, "l"), "lantern_pivot": piv,
            "lantern_swing": sw, "lantern": lc, "flame": fl,
            "live": {"lantern": lc, "flame": fl, "hand": hand_l(e, t)}}
