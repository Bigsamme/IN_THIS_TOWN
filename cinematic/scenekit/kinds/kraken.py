"""The kraken rig (pure Python, no bpy): a huge cephalopod rising from water (or from a pit in the ground).

    {"id": "kraken", "kind": "kraken", "pos": [x, y, water_z], "yaw": 0, "scale": 1.5,
     "rise":           {"at": 1.0, "dur": 2.4, "from": -8.0},   # surfaces: arms trail below, then whip up
     "tentacles_lash": {"at": 4.0, "dur": 1.8},                 # the four front arms strike out (staggered)
     "grab":           {"at": 6.0, "dur": 1.6, "post": [x, y, z_top], "r": 0.16},   # one arm coils a post
     "eye_open":       {"at": 8.0, "dur": 0.7}}                 # the lids snap open, the pupil dilates
Absent beats: rise / eye_open are fully on, tentacles_lash / grab are off.
Local space: +y = the face (the eye), +z up, origin at the waterline centre once surfaced.
Every arm is integrated from a pitch / heading profile along its length, sampled at t - lag * s, so every
change travels root -> tip (the tip lags and whips). The grab arm blends its points onto a curve that climbs
to the post and wraps it in a descending helix, root first, tip last.
"""
from __future__ import annotations

import math

from .. import pieces
from . import _b_rig as R

# scale-1 local metres / degrees
KR = {
    "arm_az": (24.0, -24.0, 62.0, -62.0, 108.0, -108.0, 150.0, -150.0),
    "arm_len": (6.6, 6.6, 6.3, 6.3, 6.0, 6.0, 5.4, 5.4),
    "arm_r0": (0.44, 0.44, 0.42, 0.42, 0.4, 0.4, 0.36, 0.36),
    "root_r": 1.22,
    "root_z": -0.3,
    "n": 34,                      # points per arm (the builder draws exactly these)
    "strikers": (0, 1, 2, 3),
    "eye": (0.0, 1.5, 1.8),
    "eye_r": 0.6,
    "pivot_z": 0.6,
}

KIND = {"height": 6.2, "box": ((-6.0, -5.6, -7.0), (6.0, 6.9, 6.6)), "fill": 1.3, "rig": "kraken",
        "anchors": {"eye": KR["eye"], "body": (0.0, -0.2, 2.2), "top": (0.0, -1.4, 6.0),
                    "mouth": (0.0, 0.9, 0.2), "tip": (0.0, 5.0, 3.0), "grab": (3.0, 1.0, 2.0)}}


def arm_root(j):
    a = KR["arm_az"][j] * R.D2R
    r = KR["root_r"]
    return (r * math.sin(a), 0.1 + r * math.cos(a), KR["root_z"])


def _lash_key(e, j):
    k = e.get("tentacles_lash")
    if not k or j not in KR["strikers"]:
        return None
    order = (1, 0, 3, 2)[j]                       # inner pair first, then the outer pair
    return R.shifted(k, order * 0.11 * float(k.get("dur", 1.8)))


def grab_arm(e):
    """Which arm grabs: the non-striker whose root heading is closest to the post (decided at rest)."""
    g = e.get("grab")
    if not g or not g.get("post"):
        return None
    yaw = math.radians(float(e.get("yaw", 0.0)))
    p = e.get("pos") or [0, 0, 0]
    dx, dy = g["post"][0] - p[0], g["post"][1] - p[1]
    lx = dx * math.cos(-yaw) - dy * math.sin(-yaw)
    ly = dx * math.sin(-yaw) + dy * math.cos(-yaw)
    az = math.degrees(math.atan2(lx, ly))
    best, bd = None, 1e9
    for j in range(len(KR["arm_az"])):
        if j in KR["strikers"]:
            continue
        d = abs((KR["arm_az"][j] - az + 180.0) % 360.0 - 180.0)
        if d < bd:
            best, bd = j, d
    return best


def _angles(e, j, tau, s):
    """(theta from up, heading az) in degrees of arm j at arc fraction s, for a time already lagged."""
    rk = e.get("rise")
    ph = 1.7 * j
    az0 = KR["arm_az"][j]
    rs = pieces.spring_ramp(rk, tau, 0.62, delay=0.18 * float((rk or {}).get("dur", 1.0)) + 0.04 * j) if rk else 1.0
    th0 = 20.0 + 6.0 * (j % 3)
    curl = 190.0 + 40.0 * ((j * 7) % 3) / 2.0
    idle = (th0 + curl * s ** 2.8
            + 16.0 * s * math.sin(2 * math.pi * 0.21 * tau - 4.2 * s + ph)
            + 5.0 * R.wv(tau, 0.08, ph))
    th = R.lerp1(178.0 - 20.0 * s, idle, rs)          # hanging / trailing while it rises, then up with overshoot
    az = az0 + 14.0 * math.sin(2 * math.pi * 0.13 * tau + 2.3 * s + ph) * (0.3 + s)
    lk = _lash_key(e, j)
    if lk:
        w = R.env_pulse(lk, tau, 0.28, 0.32, 0.6)
        th_s = 26.0 + 64.0 * s * s
        az_s = az0 * 0.55
        th = R.lerp1(th, th_s, w)
        az = R.lerp1(az, az_s, w)
    return th, az


def arm_idle(e, j, t):
    """Points (n) of arm j from its root and the ventral (sucker-side) unit vector at each point."""
    n, L = KR["n"], KR["arm_len"][j]
    seg = L / (n - 1)
    dirs, vents = [], []
    for i in range(n):
        s = i / (n - 1)
        th, az = _angles(e, j, t - 0.32 * s, s)
        dirs.append(R.dir_az(th, az))
        vents.append(R.dir_az(th + 90.0, az))           # d/dtheta: the inside of the curl
    pts = R.integrate(arm_root(j), dirs[:-1], seg)
    return pts, vents


def _grab_curve(P, e, j, L, n):
    """The grab target curve: a climbing arc from the root to the post's near face, then a descending helix
    (3 turns) around the post axis. Returns points, ventral vectors (toward the post axis) and the contact."""
    g = e["grab"]
    root = arm_root(j)
    s = P["scale"][0]
    top = R.to_local(P, tuple(g["post"]))
    rp = float(g.get("r", 0.16)) / s + 0.13               # helix radius: post + arm thickness
    c = (top[0], top[1], top[2] - 0.7 / s)                # first contact a little under the post top
    d = (c[0] - root[0], c[1] - root[1], c[2] - root[2])
    reach = math.sqrt(R.dot(d, d))
    if reach > 0.62 * L:                                  # out of reach: it coils the air on the way there
        k = 0.62 * L / reach
        c = (root[0] + d[0] * k, root[1] + d[1] * k, root[2] + d[2] * k)
    (x0, y0, z0), (x1, y1, z1) = KIND["box"]                # the coil must stay inside the kind's box
    c = (R.clamp(c[0], x0 + 0.9, x1 - 0.9), R.clamp(c[1], y0 + 0.9, y1 - 0.9), R.clamp(c[2], -1.0, z1 - 2.6))
    hz = (d[0], d[1], 0.0)
    hn = R.norm3(hz) if abs(hz[0]) + abs(hz[1]) > 1e-6 else (0.0, 1.0, 0.0)
    cx, cy = c[0], c[1]                                   # post axis
    a0 = math.atan2(-hn[1], -hn[0])                       # start on the side facing the root
    near = (cx - hn[0] * rp, cy - hn[1] * rp, c[2] + 0.25)
    mid = ((root[0] + near[0]) / 2, (root[1] + near[1]) / 2, max(root[2], near[2]) + 1.3)
    poly = [tuple((1 - u) ** 2 * root[q] + 2 * u * (1 - u) * mid[q] + u * u * near[q] for q in range(3))
            for u in (i / 24.0 for i in range(24))]
    hel = [(cx + rp * math.cos(a0 + u * 6 * math.pi), cy + rp * math.sin(a0 + u * 6 * math.pi), c[2] + 0.25 - 1.0 * u)
           for u in (i / 119.0 for i in range(120))]
    pts = R.resample_polyline(poly + hel, L, n)
    vents = []
    for p in pts:
        v = (cx - p[0], cy - p[1], 0.0)
        vents.append(R.norm3(v) if abs(v[0]) + abs(v[1]) > 1e-6 else (0.0, 0.0, -1.0))
    return pts, vents, (cx, cy, c[2])


def arms(e, t, P):
    out = []
    gj = grab_arm(e)
    g = e.get("grab")
    for j in range(len(KR["arm_az"])):
        pts, vents = arm_idle(e, j, t)
        if j == gj:
            n, L = KR["n"], KR["arm_len"][j]
            gp, gv, _ = _grab_curve(P, e, j, L, n)
            dur = float(g.get("dur", 1.6))
            np_, nv = [], []
            for i in range(n):
                s = i / (n - 1)
                w = pieces.spring_ramp(g, t, 0.5, delay=0.3 * dur * s)
                w = min(1.08, w)
                np_.append(R.lerp3(pts[i], gp[i], w))
                nv.append(R.norm3(R.lerp3(vents[i], gv[i], max(0.0, min(1.0, w)))))
            pts, vents = np_, nv
        out.append((pts, vents))
    return out


def pose(e: dict, t: float) -> dict:
    rk = e.get("rise")
    u = pieces.ramp(rk, t)
    lash = 0.0
    for j in KR["strikers"]:
        lash += R.env_pulse(_lash_key(e, j), t, 0.28, 0.32, 0.6) / 4.0
    gk = e.get("grab")
    gr = pieces.spring_ramp(gk, t, 0.5) if gk and gk.get("post") else 0.0
    breathe = R.wv(t, 0.14, 1.3)
    pitch = 11.0 * 4.0 * u * (1.0 - u) - 9.0 * lash + 1.6 * R.wv(t, 0.09, 0.4)
    roll = 1.8 * R.wv(t, 0.07, 2.2)
    P = R.root_pose(e, t, rise_zeta=0.55, pitch=pitch, roll=roll, yaw_extra=2.0 * R.wv(t, 0.05, 1.1),
                    dz=0.08 * R.wv(t, 0.12, 0.9) - 0.15 * lash, surge=(0.0, 0.45 * lash, 0.0),
                    pivot_z=KR["pivot_z"], breathe=breathe)
    ek = e.get("eye_open")
    eo = pieces.spring_ramp(ek, t, 0.32) if ek else 1.0
    P["eye_open"] = eo
    P["lash"], P["grab"], P["breathe"] = lash, gr, breathe
    P["arms"] = arms(e, t, P)
    P["grab_arm"] = grab_arm(e)
    live = {"tip": P["arms"][0][0][-1]}
    if P["grab_arm"] is not None:
        live["grab"] = P["arms"][P["grab_arm"]][0][-1]
    P["live"] = live
    return P
