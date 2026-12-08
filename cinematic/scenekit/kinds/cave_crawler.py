"""The cave crawler rig (pure Python, no bpy): a giant armoured many-legged crawler that bursts out of a hole.

    {"id": "crawler", "kind": "cave_crawler", "pos": [x, y, ground_z], "yaw": 0, "scale": 1.3,
     "emerge":  {"at": 1.0, "dur": 1.8, "from": -3.2},  # head-first out of the pit, legs unfold and grab the rim
     "scuttle": {"at": 4.0, "dur": 1.6, "dist": 4.0},   # runs forward dist metres (scale-1) in a wave gait
     "rear_up": {"at": 7.0, "dur": 2.4}}                # the front half rears, front legs flail, mandibles spread
Absent beats: emerge is fully on, scuttle / rear_up are off. Local space: +y = the head, +z up, origin on the
ground under the body centre (before scuttling). Every foot follows a gait phase driven by the distance
travelled (stance feet stay planted while the body runs), with an idle shuffle; knees come from a two-bone IK
with the knee raised; antennae are lagging whips; the front half rears with the bend travelling down the body.
"""
from __future__ import annotations

import math

from .. import pieces
from . import _b_rig as R

CR = {
    "body_len": 5.2,
    "n": 26,                         # spine points head -> tail
    "body_z": 0.95,
    "pairs": (0.12, 0.25, 0.38, 0.51, 0.64, 0.77),     # leg pairs at spine fractions
    "femur": 1.25, "tibia": 1.6, "tarsus": 0.45,
    "spread": (2.0, 2.25, 2.35, 2.35, 2.25, 2.05),
    "reach": (1.15, 0.6, 0.15, -0.25, -0.65, -1.05),    # foot rest y offset from the hip
    "stride": 1.5,
    "antenna_len": 2.4, "n_ant": 12,
}

KIND = {"height": 2.4, "box": ((-3.0, -3.6, -0.45), (3.0, 5.6, 6.3)), "fill": 1.0, "rig": "cave_crawler",
        "anchors": {"body": (0.0, 0.0, 1.0), "eyes": (0.0, 3.0, 1.15), "eye": (0.0, 3.0, 1.15),
                    "head": (0.0, 2.7, 1.1), "top": (0.0, 0.0, 1.8), "mouth": (0.0, 3.1, 0.85)}}


def half_width(s):
    return 0.18 + 0.48 * math.sin(math.pi * min(1.0, 0.12 + s * 0.95)) ** 0.7


def _scuttle(e, t):
    """(distance travelled, speed) in scale-1 metres along +y, with a little spring overshoot on the stop."""
    k = e.get("scuttle")
    if not k:
        return 0.0, 0.0
    dist = float(k.get("dist", 4.0))
    d = dist * pieces.spring_ramp(k, t, 0.62)
    d2 = dist * pieces.spring_ramp(k, t + 0.02, 0.62)
    return d, (d2 - d) / 0.02


def _rear(e, t):
    k = e.get("rear_up")
    if not k:
        return 0.0
    at, dur = float(k.get("at", 0.0)), max(1e-3, float(k.get("dur", 2.4)))
    return (pieces.spring_ramp({"at": at, "dur": 0.3 * dur}, t, 0.38)
            - pieces.spring_ramp({"at": at + 0.72 * dur, "dur": 0.28 * dur}, t, 0.55))


def spine(e, t, travel, speed):
    """Head -> tail points and a dorsal vector at each, local, after rear-up bend and gait ripple."""
    n, L = CR["n"], CR["body_len"]
    pts, ups = [], []
    amp = 0.06 + 0.1 * min(1.0, abs(speed) / 3.0)
    piv_s = 0.5
    piv = (0.0, L / 2 - piv_s * L, CR["body_z"])
    for i in range(n):
        s = i / (n - 1)
        y = L / 2 - s * L
        x = amp * math.sin(2 * math.pi * (1.3 * s - 0.55 * travel / CR["stride"]) - 0.6 * t) * (0.4 + s)
        z = CR["body_z"] + 0.12 * math.sin(math.pi * s) - 0.1 * s ** 3 + 0.03 * R.wv(t, 0.3, s * 4.0)
        up = (0.0, 0.0, 1.0)
        if s < piv_s:                                  # the front half rears (bend lags toward the head)
            ru = _rear(e, t - 0.25 * (piv_s - s))
            a = math.radians(46.0 * ru * (1.0 - s / piv_s) ** 0.35 + 6.0 * ru * R.wv(t, 0.9, s * 3.0))
            dy, dz = y - piv[1], z - piv[2]
            y, z = piv[1] + dy * math.cos(a) - dz * math.sin(a), piv[2] + dy * math.sin(a) + dz * math.cos(a)
            up = (0.0, -math.sin(a), math.cos(a))
        pts.append((x, y, z))
        ups.append(up)
    return pts, ups


def ik(H, A, a, b, up=(0.0, 0.0, 1.0)):
    d = R.sub3(A, H)
    L = math.sqrt(R.dot(d, d))
    L = R.clamp(L, 0.25, a + b - 1e-3)
    u = R.norm3(d)
    along = (a * a - b * b + L * L) / (2 * L)
    h = math.sqrt(max(0.0, a * a - along * along))
    n = R.sub3(up, R.mul3(u, R.dot(up, u)))
    n = R.norm3(n) if R.dot(n, n) > 1e-8 else (0.0, 0.0, 1.0)
    return tuple(H[q] + u[q] * along + n[q] * h for q in range(3)), tuple(H[q] + u[q] * L for q in range(3))


def legs(e, t, sp, travel, speed=0.0):
    """12 legs, each [hip, knee, ankle, foot] local."""
    ek = e.get("emerge")
    n = CR["n"]
    out = []
    ru = _rear(e, t)
    for p, sf in enumerate(CR["pairs"]):
        i0 = sf * (n - 1)
        i = int(i0)
        f = i0 - i
        c = R.lerp3(sp[i], sp[min(n - 1, i + 1)], f)
        hw = half_width(sf)
        for side in (-1, 1):
            hip = (c[0] + side * hw * 0.9, c[1], c[2] - 0.12)
            # gait: wave gait, legs on one side half a cycle from the other, pairs offset down the body
            ph = (travel / CR["stride"] + 0.17 * p + (0.5 if side > 0 else 0.0) + 0.04 * R.wv(t, 0.2, p)) % 1.0
            S = 0.6 * CR["stride"]
            if ph < 0.6:
                fy, lift = S / 2 - S * ph / 0.6, 0.0
            else:
                u = (ph - 0.6) / 0.4
                fy, lift = -S / 2 + S * u, 0.55 * math.sin(math.pi * u) * R.clamp(abs(speed) / 0.8, 0.0, 1.0)
            tap = 0.0
            if p == 0:                                      # front legs feel the ground even standing still
                tap = 0.18 * max(0.0, math.sin(2 * math.pi * 0.7 * t + (0.0 if side > 0 else 1.7))) ** 3
            foot = (side * (CR["spread"][p] + 0.1 * R.wv(t, 0.15, p + side)),
                    c[1] + CR["reach"][p] + fy, lift + tap)
            if p < 2 and ru > 0.01:                         # reared: the front legs lift and claw the air
                fl = math.sin(2 * math.pi * 1.6 * t + p * 1.9 + (0.0 if side > 0 else 1.0))
                air = (side * (1.5 + 0.3 * fl), c[1] + 1.0 + 0.4 * p, c[2] + 0.2 + 0.6 * fl)
                foot = R.lerp3(foot, air, min(1.0, ru * 1.1))
            if ek:                                           # still in the pit: folded tight, then unfold front first
                ue = pieces.spring_ramp(ek, t, 0.45, delay=0.25 * float(ek.get("dur", 1.8)) * (p / 5.0))
                tuck = (side * (hw + 0.5), c[1] + 0.3, c[2] - 0.9)
                foot = R.lerp3(tuck, foot, R.clamp(ue, -0.2, 1.2))
            ankle = (foot[0] * 0.97, foot[1], foot[2] + CR["tarsus"])
            knee, ank = ik(hip, ankle, CR["femur"], CR["tibia"])
            ank_foot = R.add3(ank, R.sub3(foot, ankle))
            out.append([hip, knee, ank, ank_foot])
    return out


def antennae(e, t, head, fwd, up):
    side_v = R.norm3(R.cross(fwd, up))
    out = []
    for sd in (-1, 1):
        n = CR["n_ant"]
        seg = CR["antenna_len"] / (n - 1)
        p = R.add3(head, R.add3(R.mul3(fwd, 0.35), R.add3(R.mul3(side_v, 0.2 * sd), R.mul3(up, 0.18))))
        pts = [p]
        for i in range(1, n):
            s = i / (n - 1)
            tau = t - 0.35 * s
            sw = 0.55 * math.sin(2 * math.pi * 0.55 * tau + sd * 1.3) * s + 0.35 * sd
            lift = 0.35 - 0.55 * s + 0.2 * math.sin(2 * math.pi * 0.4 * tau + sd)
            d = R.norm3(R.add3(R.mul3(fwd, 0.8), R.add3(R.mul3(side_v, sw), R.mul3(up, lift))))
            p = R.add3(p, R.mul3(d, seg))
            pts.append(p)
        out.append(pts)
    return out


def pose(e: dict, t: float) -> dict:
    ek = e.get("emerge")
    travel, speed = _scuttle(e, t)
    ru = _rear(e, t)
    rs = pieces.spring_ramp(ek, t, 0.5) if ek else 1.0
    pitch = 34.0 * (1.0 - min(1.0, rs)) + 4.0 * R.wv(t, 0.11, 0.3) - 4.0 * min(1.0, speed / 3.0)
    P = R.root_pose(dict(e, rise=ek), t, rise_zeta=0.5, pitch=pitch, roll=1.5 * R.wv(t, 0.17, 1.1),
                    yaw_extra=2.0 * R.wv(t, 0.07, 2.0), dz=0.04 * R.wv(t, 0.6, 0.0) * min(1.0, speed),
                    surge=(0.0, travel, 0.0), pivot_z=0.9, breathe=R.wv(t, 0.25, 0.8))
    sp, ups = spine(e, t, travel, speed)
    lg = legs(e, t, sp, travel, speed)
    head = sp[0]
    fwd = R.norm3(R.sub3(sp[0], sp[2]))
    up = R.norm3(ups[0])
    ant = antennae(e, t, head, fwd, up)
    mand = R.clamp(0.15 + 0.08 * max(0.0, math.sin(2 * math.pi * 1.3 * t)) + 0.95 * ru, 0.0, 1.2)
    eyes = R.add3(head, R.add3(R.mul3(fwd, 0.42), R.mul3(up, 0.18)))
    P.update({"spine": sp, "ups": ups, "legs": lg, "ant": ant, "head": head, "fwd": fwd, "up": up, "mand": mand,
              "rear": ru, "speed": speed, "travel": travel,
              "live": {"eyes": eyes, "eye": eyes, "head": head, "mouth": R.add3(head, R.mul3(fwd, 0.55))}})
    return P
