"""The sewer eel rig (pure Python, no bpy): a long armoured eel rearing out of water (or out of a crack).

    {"id": "eel", "kind": "sewer_eel", "pos": [x, y, water_z], "yaw": 0, "scale": 1.0,
     "surface": {"at": 1.0, "dur": 2.0, "from": -9.0},  # shoots up head first, the neck then sags into its S
     "coil":    {"at": 3.5, "dur": 1.4},                # draws the neck back into a cobra S, the tail loops
     "strike":  {"at": 6.0, "dur": 1.2},                # whips forward and down, the jaw bursts open, recoils
     "jaw":     {"at": 8.5, "dur": 0.8}}                # the four-way jaw peels open and stays open
Absent beats: surface is fully on, coil / strike are off, the jaw idles a crack open.
Local space: +y = where the head faces, +z up, origin at the waterline where the body comes out.
The neck is integrated from a pitch / heading profile along its length (each point sampled at t - lag * s,
so every change travels base -> head and the head whips); the tail runs back from the base in travelling
humps that break the surface. pose() returns the whole spine head -> tail tip, a ventral vector per point,
and a head frame for the rigid head and its four jaw petals.
"""
from __future__ import annotations

import math

from .. import pieces
from . import _b_rig as R

EL = {
    "base": (0.0, -0.6, -0.5),
    "neck_len": 7.6, "n_neck": 40,
    "tail_len": 9.5, "n_tail": 44,
    "r_max": 0.62,
    "head_len": 1.7,          # head pos -> mouth ring along the head's forward axis
    "pivot_z": 0.0,
}

KIND = {"height": 6.0, "box": ((-4.6, -10.8, -3.4), (4.6, 8.6, 7.6)), "fill": 1.2, "rig": "sewer_eel",
        "anchors": {"body": (0.0, 0.0, 3.0), "top": (0.0, 1.2, 6.2), "jaw": (0.0, 4.6, 4.6),
                    "head": (0.0, 3.2, 5.0), "eye": (0.0, 4.6, 4.6), "mouth": (0.0, 4.6, 4.6)}}


def _neck_angles(e, tau, s):
    """(theta from up, heading az) in degrees at arc fraction s of the neck, at an already-lagged time."""
    sk = e.get("surface")
    rs = pieces.spring_ramp(sk, tau, 0.5, delay=0.35 * float((sk or {}).get("dur", 1.0)) * s) if sk else 1.0
    idle_th = (6.0 + 98.0 * s ** 2.1
               + 9.0 * s * math.sin(2 * math.pi * 0.31 * tau - 4.6 * s)
               + 3.0 * R.wv(tau, 0.11, 0.7))
    az = (18.0 * s * math.sin(2 * math.pi * 0.23 * tau - 3.4 * s + 0.6)
          + 6.0 * R.wv(tau, 0.07, 1.9))
    th = R.lerp1(2.0 + 6.0 * s, idle_th, rs)              # straight up while it shoots out, then the S sags in
    ck = e.get("coil")
    c = pieces.spring_ramp(ck, tau, 0.42) if ck else 0.0
    if c:
        coil_th = 8.0 + 98.0 * s ** 1.5 - 58.0 * math.sin(math.pi * min(1.0, s * 1.08))
        th = R.lerp1(th, coil_th, c)
        az += c * 34.0 * math.sin(2 * math.pi * s + 0.4) + c * 6.0 * math.sin(2 * math.pi * 0.9 * tau)
    w = strike_env(e, tau)
    if w:
        st_th = 22.0 + 92.0 * s ** 1.3
        th = R.lerp1(th, st_th, w)
        az = R.lerp1(az, 0.0, min(1.0, abs(w)))
    return th, az


def strike_env(e, t):
    return R.env_pulse(e.get("strike"), t, 0.22, 0.3, 0.55)


def _tail_angles(e, t, s):
    ph = 2 * math.pi * 0.33 * t - 8.5 * s
    th = 100.0 - 18.0 * (1 - s) ** 3 + 26.0 * math.sin(ph) * (0.35 + 0.65 * s)
    az = 180.0 + 22.0 * math.sin(ph * 0.5 + 1.0) * s
    ck = e.get("coil")
    c = pieces.spring_ramp(ck, t - 0.5 * s, 0.5) if ck else 0.0
    if c:                                                  # the tail sweeps round into a loop on the surface
        th = R.lerp1(th, 92.0 + 8.0 * math.sin(ph), c)
        az = az + c * 300.0 * s ** 1.2
    w = strike_env(e, t - 0.4 * s)
    if w:
        az += 25.0 * w * s
    return th, az


def spine(e, t):
    """Neck base -> head points, base -> tail tip points, and ventral vectors for each."""
    b = EL["base"]
    n, L = EL["n_neck"], EL["neck_len"]
    seg = L / (n - 1)
    dirs, nv = [], []
    for i in range(n):
        s = i / (n - 1)
        th, az = _neck_angles(e, t - 0.28 * s, s)
        dirs.append(R.dir_az(th, az))
        nv.append(R.dir_az(th + 90.0, az))
    neck = R.integrate(b, dirs[:-1], seg)
    head_dir = dirs[-1]
    n2, L2 = EL["n_tail"], EL["tail_len"]
    seg2 = L2 / (n2 - 1)
    d2, tv = [], []
    for i in range(n2):
        s = i / (n2 - 1)
        th, az = _tail_angles(e, t, s)
        d2.append(R.dir_az(th, az))
        tv.append(R.dir_az(th + 90.0, az))
    tail = R.integrate(b, d2[:-1], seg2)
    return neck, nv, tail, tv, head_dir


def pose(e: dict, t: float) -> dict:
    sk = e.get("surface")
    w = strike_env(e, t)
    ck = e.get("coil")
    c = pieces.spring_ramp(ck, t, 0.42) if ck else 0.0
    breathe = R.wv(t, 0.17, 0.4)
    P = R.root_pose(dict(e, rise=sk), t, rise_zeta=0.5, pitch=2.0 * R.wv(t, 0.08, 0.3), roll=2.5 * R.wv(t, 0.06, 1.7),
                    yaw_extra=3.0 * R.wv(t, 0.05, 0.9), dz=0.1 * R.wv(t, 0.13, 0.2) - 0.25 * w,
                    surge=(0.0, 1.4 * w - 0.5 * c, 0.0), pivot_z=EL["pivot_z"], breathe=breathe)
    neck, nv, tail, tv, hd = spine(e, t)
    up = R.norm3(R.mul3(nv[-1], -1.0))                     # head's dorsal axis = away from the belly
    fwd = R.norm3(hd)
    jk = e.get("jaw")
    jaw = max(0.12 + 0.05 * R.wv(t, 0.4, 0.2),
              0.35 * c,
              1.15 * max(0.0, w),
              pieces.spring_ramp(jk, t, 0.3) if jk else 0.0)
    head = neck[-1]
    mouth = tuple(head[q] + fwd[q] * EL["head_len"] for q in range(3))
    P.update({"neck": neck, "neck_v": nv, "tail": tail, "tail_v": tv, "head": head, "fwd": fwd, "up": up,
              "jaw": jaw, "strike": w, "coil": c, "breathe": breathe,
              "live": {"jaw": tuple(mouth[q] + fwd[q] * 0.5 for q in range(3)), "eye": mouth, "mouth": mouth,
                       "head": head}})
    return P
