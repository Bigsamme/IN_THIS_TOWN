"""Hero centerpieces, the pure-Python half: where a piece is, its anchors and its solid box at time t.
The camera and the checker use this; centerpiece.py (Blender) builds the geometry so they agree exactly.

  {"id": "lurker", "kind": "lurker", "pos": [x, y, z], "yaw": deg, "scale": 1.8,
   "rise": {"at": 4.0, "dur": 1.6, "from": -6.2},     # surfaces from 6.2 m below over 1.6 s (seconds)
   "eye":  {"at": 7.0, "dur": 0.6}}                   # the eye opens
Local space: +y is the piece's front, +z up, origin at its base.

The angler is a RIGGED kind: its whole pose (root placement with spring overshoot, breathing, the lunge's surge
and pitch, the jaw angle and the lure stalk with its lagging tip) is an analytic function of t computed HERE,
so pieces.anchor(e, "lure", t) is exactly where the rendered bulb is and pieces.box(e, t) follows the lunge.
  {"id": "angler", "kind": "angler", "pos": [0, -47, -1.6], "yaw": 0, "scale": 1.6,
   "rise":  {"at": 1.0, "dur": 2.2, "from": -9.0},    # surfaces (spring overshoot, leans back, levels)
   "lure":  {"at": 3.4, "dur": 1.4},                  # the esca ignites, the stalk lifts and swings, tip lags
   "maw":   {"at": 5.6, "dur": 0.7},                  # the jaw drops open with overshoot
   "lunge": {"at": 7.4, "dur": 2.0}}                  # surges toward local +y, pitches forward, settles back
Absent beats: rise / lure / maw are fully on, lunge is off.
"""
from __future__ import annotations

import math

from .common import add, mul, rot_z, smooth, wave

KINDS = {
    # anchors are (x, y, z) at scale 1; box is (min, max) of the solid body
    "lurker": {"height": 3.4, "box": ((-1.45, -1.25, -1.2), (1.45, 1.2, 3.3)), "fill": 1.25,
               "anchors": {"eye": (0.0, 1.46, 2.28), "body": (0.0, 0.0, 1.5), "top": (0.0, 0.0, 3.3),
                           "mouth": (0.0, 1.05, 1.55)}},
    # Origin = the waterline centre once surfaced. "lure" / "mouth" here are the rest values: anchor() returns the
    # live bulb and the live gap between the jaws. The box holds every mesh of the creature at every pose the
    # rig can reach (springs included, checked numerically in Blender); "hull" chamfers its top-front edge,
    # which is air (the lure arcs back to its root there), so a pitched lunge does not inflate the world box.
    "angler": {"height": 5.6, "box": ((-3.3, -6.7, -2.85), (3.3, 3.45, 5.75)), "fill": 1.4, "rig": "angler",
               "hull_cut": (2.2, 4.3),          # top-front edge cut: (y, z) where the chamfer starts on each face
               "anchors": {"eye": (1.17, 1.06, 2.92), "body": (0.0, 0.15, 2.3), "top": (0.0, -0.8, 5.3),
                           "mouth": (0.0, 1.93, 2.0), "lure": (0.0, 2.82, 3.2)}},
}

# The angler rig, scale-1 local metres / degrees. Shared by pose() and the Blender builder.
ANGLER = {
    "pivot_z": 1.0,                   # lunge / sway pitch pivot: where the body bends, just above the water
    "surge": 0.55,                    # lunge travel along local +y at full lunge (before spring overshoot)
    "pitch": 14.0,                    # lunge forward pitch (deg)
    "hinge": (0.0, -0.5, 2.0),        # lower-jaw hinge
    "jaw_open": 27.0,                 # maw fully open (deg) before overshoot
    "lip": (0.0, 1.95, 2.25),         # upper lip front (the mouth anchor is between this and the chin)
    "chin": (0.0, 2.35, 1.75),        # lower lip front with the jaw shut
    "lure_base": (0.0, 0.95, 3.88),   # where the stalk leaves the forehead
    "lure_len": 3.9,                  # stalk length
    "lure_seg": 12,                   # stalk segments (the builder draws exactly these points)
    "bulb_r": 0.21,                   # esca radius: its centre sits this far past the stalk tip
}


def kind_of(e: dict) -> dict:
    return KINDS.get(e.get("kind", ""), KINDS["lurker"])


def ramp(key: dict | None, t: float) -> float:
    """0 -> 1 over {"at", "dur"} (smoothstep); 1 when the key is absent."""
    if not key:
        return 1.0
    return smooth((t - float(key.get("at", 0.0))) / max(1e-3, float(key.get("dur", 0.6))))


def spring_ramp(key: dict | None, t: float, zeta: float = 0.5, delay: float = 0.0) -> float:
    """Like ramp(), but shaped like a damped spring let go at key.at: starts with zero velocity, crosses 1 at
    at + dur (+ delay), overshoots by exp(-zeta*pi/sqrt(1-zeta^2)) (zeta 0.3 -> 37 %, 0.5 -> 16 %, 0.7 -> 5 %)
    and rings down. It is the closed-form step response, so it is a pure function of t: an anchor that rides on
    it stays exact on any frame, with no simulation state to warm up. 1 when the key is absent."""
    if not key:
        return 1.0
    dur = max(1e-3, float(key.get("dur", 0.6)))
    tau = t - float(key.get("at", 0.0)) - delay
    if tau <= 0.0:
        return 0.0
    z = min(0.95, max(0.05, zeta))
    q = math.sqrt(1.0 - z * z)
    w = (math.pi - math.acos(z)) / (dur * q)
    return 1.0 - math.exp(-z * w * tau) * (math.cos(w * q * tau) + z / q * math.sin(w * q * tau))


def lunge_env(key: dict | None, t: float) -> float:
    """The lunge as a clean 0..1..0 envelope: out over the first 30 % of dur, held, back over the last half."""
    if not key:
        return 0.0
    at, dur = float(key.get("at", 0.0)), max(1e-3, float(key.get("dur", 1.6)))
    return smooth((t - at) / (0.3 * dur)) - smooth((t - at - 0.5 * dur) / (0.5 * dur))


def lunge_spring(key: dict | None, t: float) -> float:
    """The lunge with spring overshoot: surges ~20 % past full, and on the way back sways past rest, settles."""
    if not key:
        return 0.0
    at, dur = float(key.get("at", 0.0)), max(1e-3, float(key.get("dur", 1.6)))
    return (spring_ramp({"at": at, "dur": 0.3 * dur}, t, 0.45)
            - spring_ramp({"at": at + 0.5 * dur, "dur": 0.5 * dur}, t, 0.62))


def state(e: dict, t: float) -> dict:
    s = float(e.get("scale", 1.0))
    pos = list(e.get("pos") or [0, 0, 0])
    u = ramp(e.get("rise"), t)
    dz = float((e.get("rise") or {}).get("from", 0.0)) * (1.0 - u)
    return {"pos": (pos[0], pos[1], pos[2] + dz), "yaw": float(e.get("yaw", 0.0)), "scale": s, "rise": u,
            "open": ramp(e.get("eye"), t) if e.get("eye") else 1.0, "h": kind_of(e)["height"] * s,
            # extra beat keys (0..1) for kinds that act them; existing keys above are untouched
            "lure": ramp(e.get("lure"), t), "maw": ramp(e.get("maw"), t), "lunge": lunge_env(e.get("lunge"), t)}


# ---------------------------------------------------------------------------------------------- angler rig
def _rx(v, a):
    c, s = math.cos(a), math.sin(a)
    return (v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c)


def _euler_xyz(rx, ry, rz):
    """3x3 rows of Blender's XYZ Euler (Rz @ Ry @ Rx), so the Blender root and this module agree exactly."""
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    return ((cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
            (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
            (-sy, cy * sx, cy * cx))


def _mat(m, v):
    return tuple(m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] for i in range(3))


def _lure_swing(k, t):
    """Sideways swing of the stalk (deg): a slow hypnotic idle, plus a big decaying swing once it ignites."""
    b = 7.0 * wave(t, 0.085, 0.7)
    if k:
        tau = t - (float(k.get("at", 0.0)) + 0.35 * max(1e-3, float(k.get("dur", 1.4))))
        if tau > 0.0:
            b += 24.0 * math.exp(-tau / 1.8) * math.sin(2 * math.pi * 0.38 * tau) * (1.0 - math.exp(-tau / 0.2))
    return b


def _lure_angles(e: dict, t: float):
    """(base lean, total bend, bend profile) of the stalk at time t, degrees from vertical toward the front."""
    k = e.get("lure")
    if k:
        dur = max(1e-3, float(k.get("dur", 1.4)))
        lift_b = spring_ramp(k, t, 0.42)
        lift_t = spring_ramp(k, t, 0.28, delay=0.12 * dur)          # the curl over the top comes late, whips
    else:
        lift_b = lift_t = 1.0
    lk = e.get("lunge")
    lag = lunge_spring(lk, t) - lunge_spring(lk, t - 0.16)          # > 0 while the body surges forward
    # limp: leaning forward, hanging in front of the lip; lifted: straight up, hooked over, esca at eye level
    th0 = 18.0 + (-2.0 - 18.0) * lift_b - 30.0 * lag + 2.5 * wave(t, 0.16, 1.3) + 6.0 * ramp(e.get("maw"), t)
    return th0, 200.0 + 14.0 * lift_t - 30.0 * lag, 0.9 + 0.1 * lift_t


def lure_points(e: dict, t: float):
    """-> (stalk points from the forehead to the tip, bulb centre), scale-1 local. Each segment reads the
    stalk's pose a little EARLIER the further out it is, so every change (the lift on ignition, the swing, the
    lunge leaving it behind and whipping it forward) travels root -> tip: the tip lags, analytically."""
    A = ANGLER
    k = e.get("lure")
    n, seg = A["lure_seg"], A["lure_len"] / A["lure_seg"]
    p = A["lure_base"]
    pts, d = [p], (0.0, 0.0, 1.0)
    for i in range(n):
        q = (i + 0.5) / n
        tq = t - 0.3 * q
        th0, bend, pw = _lure_angles(e, tq)
        th = math.radians(th0 + bend * q ** pw)
        b = math.radians(_lure_swing(k, tq - 0.25 * q))
        d = (math.sin(th) * math.sin(b), math.sin(th) * math.cos(b), math.cos(th))
        p = add(p, mul(d, seg))
        pts.append(p)
    return pts, add(p, mul(d, A["bulb_r"] * 0.85))


def pose(e: dict, t: float) -> dict:
    """Full analytic pose of a rigged piece: the root's Blender transform (loc, XYZ euler, scale) plus the
    sub-poses the anchors need. world(v) = loc + R @ (scale * v) for any scale-1 local point v."""
    A = ANGLER
    s = float(e.get("scale", 1.0))
    pos = list(e.get("pos") or [0, 0, 0])
    yaw_deg = float(e.get("yaw", 0.0))
    rk = e.get("rise")
    u = ramp(rk, t)
    rs = spring_ramp(rk, t, 0.68)                                    # ~5 % overshoot: it bobs up past rest
    L = lunge_spring(e.get("lunge"), t)
    mk = e.get("maw")
    mo = spring_ramp(mk, t, 0.3) if mk else 1.0                      # big overshoot: the jaw drops and bounces
    m01 = ramp(mk, t)
    breathe = wave(t, 0.16, 1.3)
    z = pos[2] + float((rk or {}).get("from", 0.0)) * (1.0 - rs) + 0.05 * wave(t, 0.12, 0.9) - 0.12 * L
    # leans back as it breaches, levels out; idles with a slow pitch / roll; lunges nose-first
    pitch = math.radians(9.0 * 4.0 * u * (1.0 - u) - A["pitch"] * L + 1.2 * wave(t, 0.09, 0.4))
    roll = math.radians(1.4 * wave(t, 0.07, 2.2))
    yaw = math.radians(yaw_deg + 1.2 * wave(t, 0.045, 1.1))
    sc = (s * (1 + 0.012 * breathe), s * (1 + 0.012 * breathe), s * (1 - 0.008 * breathe))
    R = _euler_xyz(pitch, roll, yaw)
    Rz = _euler_xyz(0.0, 0.0, yaw)
    sp = (0.0, 0.0, A["pivot_z"] * sc[2])                            # pitch / roll about the waterline bend
    surge = _mat(Rz, (0.0, A["surge"] * L * s, 0.0))
    loc = add(add((pos[0], pos[1], z), surge), add(_mat(Rz, sp), mul(_mat(R, sp), -1.0)))
    jaw = (A["jaw_open"] * mo + 10.0 * max(0.0, L) + 2.0 + 1.5 * wave(t, 0.16, 4.4)
           + 1.2 * m01 * wave(t, 1.9, 0.3))                         # ajar + breathing, a tremor when open
    h = A["hinge"]
    c = A["chin"]
    rc = _rx((0.0, c[1] - h[1], c[2] - h[2]), -math.radians(jaw))
    chin = (0.0, h[1] + rc[1], h[2] + rc[2])
    mouth = (0.0, 0.5 * (A["lip"][1] + chin[1]) - 0.22, 0.5 * (A["lip"][2] + chin[2]))
    pts, bulb = lure_points(e, t)
    return {"loc": loc, "rot": (pitch, roll, yaw), "scale": sc, "R": R, "lunge": L, "maw": mo, "jaw": jaw,
            "breathe": breathe, "rise": u, "rise_spring": rs, "lure_pts": pts, "bulb": bulb, "mouth": mouth}


def to_world(P: dict, v):
    return add(P["loc"], _mat(P["R"], (v[0] * P["scale"][0], v[1] * P["scale"][1], v[2] * P["scale"][2])))


def hull(k: dict):
    """Local hull points of a kind's solid: the 8 box corners, with the top-front edge chamfered if asked."""
    (x0, y0, z0), (x1, y1, z1) = k["box"]
    pts = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1) if not (y == y1 and z == z1)]
    if "hull_cut" in k:
        cy, cz = k["hull_cut"]
        pts += [(x, y1, cz) for x in (x0, x1)] + [(x, cy, z1) for x in (x0, x1)]
    else:
        pts += [(x, y1, z1) for x in (x0, x1)]
    return pts


def rig_pose(e: dict, t: float) -> dict:
    """Pose of a rigged kind: the angler's here, others from their scenekit/kinds/<kind>.py module."""
    r = kind_of(e)["rig"]
    return pose(e, t) if r == "angler" else RIGS[r](e, t)


def anchor(e: dict, name: str | None, t: float):
    k = kind_of(e)
    if k.get("rig"):
        P = rig_pose(e, t)
        if k["rig"] == "angler":
            if name == "lure":
                return to_world(P, P["bulb"])
            if name == "mouth":
                return to_world(P, P["mouth"])
        live = P.get("live", {})                           # moving anchors a plugin rig reports per frame
        if name in live:
            return to_world(P, live[name])
        return to_world(P, k["anchors"].get(name or "body", k["anchors"]["body"]))
    st = state(e, t)
    local = k["anchors"].get(name or "body", k["anchors"]["body"])
    return add(rot_z(mul(local, st["scale"]), st["yaw"]), st["pos"])


def box(e: dict, t: float):
    """World AABB of the body (yaw-rotated corners), so cameras and walk paths can avoid it. A rigged kind
    transforms its hull by the full pose, so the box surges and pitches with the lunge."""
    k = kind_of(e)
    if k.get("rig"):
        P = rig_pose(e, t)
        pts = [to_world(P, c) for c in hull(k)]
        return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]
    st = state(e, t)
    (x0, y0, z0), (x1, y1, z1) = k["box"]
    pts = [add(rot_z(mul(c, st["scale"]), st["yaw"]), st["pos"])
           for c in ((x0, y0, z0), (x1, y0, z0), (x0, y1, z0), (x1, y1, z0),
                     (x0, y0, z1), (x1, y0, z1), (x0, y1, z1), (x1, y1, z1))]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


# ---------------------------------------------------------------------------------------------- plugin kinds
# Each scenekit/kinds/<kind>.py (pure Python, no bpy: the checker imports it) defines
#   KIND = {"height", "box", "fill", "rig": "<kind>", "anchors": {...}}   (same schema as KINDS above)
#   def pose(e, t) -> {"loc", "rot", "scale", "R", "live": {anchor: local point}, ...anything the builder needs}
# and is registered here, so adding a monster never edits this file.
RIGS = {}


def _load_kinds():
    import importlib
    import os
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kinds")
    if not os.path.isdir(d):
        return
    for f in sorted(os.listdir(d)):
        if f.endswith(".py") and not f.startswith("_"):
            m = importlib.import_module("%s.kinds.%s" % (__package__, f[:-3]))
            name = f[:-3]
            KINDS[name] = m.KIND
            RIGS[name] = m.pose


_load_kinds()
