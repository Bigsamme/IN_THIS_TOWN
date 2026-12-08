"""Builder B's shared rig maths (pure Python, no bpy): root poses, world <-> local, curve integration.

Used by kinds/kraken.py, kinds/sewer_eel.py and kinds/cave_crawler.py. A leading underscore keeps
pieces._load_kinds from registering it as a kind.
"""
from __future__ import annotations

import math

from .. import pieces
from ..common import add, mul, sub, wave

D2R = math.pi / 180.0


def euler_xyz(rx, ry, rz):
    return pieces._euler_xyz(rx, ry, rz)


def mat(m, v):
    return pieces._mat(m, v)


def mat_t(m, v):
    """Transpose (inverse rotation) times v."""
    return tuple(m[0][i] * v[0] + m[1][i] * v[1] + m[2][i] * v[2] for i in range(3))


def to_local(P, w):
    """World point -> scale-1 local point of a pose (the inverse of pieces.to_world)."""
    q = mat_t(P["R"], sub(w, P["loc"]))
    s = P["scale"]
    return (q[0] / s[0], q[1] / s[1], q[2] / s[2])


def clamp(x, a, b):
    return a if x < a else b if x > b else x


def lerp1(a, b, u):
    return a + (b - a) * u


def lerp3(a, b, u):
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


def norm3(v):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (v[0] / n, v[1] / n, v[2] / n) if n > 1e-9 else (0.0, 0.0, 1.0)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def dir_az(theta, az):
    """Unit direction: theta from +z (0 = up, 90 = horizontal), az degrees from +y toward +x."""
    th, a = theta * D2R, az * D2R
    return (math.sin(th) * math.sin(a), math.sin(th) * math.cos(a), math.cos(th))


def root_pose(e, t, *, rise_zeta=0.55, pitch=0.0, roll=0.0, yaw_extra=0.0, dz=0.0, surge=(0.0, 0.0, 0.0),
              pivot_z=0.0, breathe=0.0):
    """A root transform like the angler's: pos + rise (spring) + extra pitch/roll (deg) about a pivot height,
    local surge (scale-1 metres, turned by yaw), breathing scale. Returns the dict pieces.to_world needs."""
    s = float(e.get("scale", 1.0))
    pos = list(e.get("pos") or [0, 0, 0])
    rk = e.get("rise")
    rs = pieces.spring_ramp(rk, t, rise_zeta)
    z = pos[2] + float((rk or {}).get("from", 0.0)) * (1.0 - rs) + dz * s
    yaw = math.radians(float(e.get("yaw", 0.0)) + yaw_extra)
    pr, rr = math.radians(pitch), math.radians(roll)
    sc = (s * (1 + 0.012 * breathe), s * (1 + 0.012 * breathe), s * (1 - 0.008 * breathe))
    R = euler_xyz(pr, rr, yaw)
    Rz = euler_xyz(0.0, 0.0, yaw)
    sp = (0.0, 0.0, pivot_z * sc[2])
    sv = mat(Rz, (surge[0] * s, surge[1] * s, surge[2] * s))
    loc = add(add((pos[0], pos[1], z), sv), add(mat(Rz, sp), mul(mat(R, sp), -1.0)))
    return {"loc": loc, "rot": (pr, rr, yaw), "scale": sc, "R": R, "rise": pieces.ramp(rk, t), "rise_spring": rs}


def integrate(root, dirs, seg):
    pts = [root]
    p = root
    for d in dirs:
        p = add(p, mul(d, seg))
        pts.append(p)
    return pts


def resample_polyline(P, L, n):
    """n points at equal arc length along polyline P, stopping after length L (extends the last segment)."""
    cum = [0.0]
    for a, b in zip(P[:-1], P[1:]):
        d = sub(b, a)
        cum.append(cum[-1] + math.sqrt(dot(d, d)))
    out = []
    j = 0
    for i in range(n):
        s = L * i / (n - 1)
        while j < len(P) - 2 and cum[j + 1] < s:
            j += 1
        a, b = P[j], P[j + 1]
        seg = max(1e-9, cum[j + 1] - cum[j])
        out.append(lerp3(a, b, (s - cum[j]) / seg))
    return out


def wv(t, f, ph=0.0):
    return wave(t, f, ph)


def env_pulse(key, t, rise_frac=0.3, zeta_out=0.4, zeta_back=0.62):
    """0 -> 1 (spring overshoot) -> 0 (sway past rest) envelope over a {"at", "dur"} beat; 0 if absent."""
    if not key:
        return 0.0
    at, dur = float(key.get("at", 0.0)), max(1e-3, float(key.get("dur", 1.6)))
    return (pieces.spring_ramp({"at": at, "dur": rise_frac * dur}, t, zeta_out)
            - pieces.spring_ramp({"at": at + 0.5 * dur, "dur": 0.5 * dur}, t, zeta_back))


def shifted(key, dt):
    if not key:
        return key
    k = dict(key)
    k["at"] = float(k.get("at", 0.0)) + dt
    return k


def mul3(v, k):
    return (v[0] * k, v[1] * k, v[2] * k)


def add3(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub3(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
