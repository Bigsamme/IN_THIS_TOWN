"""moth_titan: a giant moth (pure-Python rig; the Blender half is scenekit/monsters/moth_titan.py).

  {"id": "moth", "kind": "moth_titan", "pos": [x, y, perch_z], "yaw": deg, "scale": 1.0,
   "land":     {"at": 0.0, "dur": 2.4, "from": [dx, dy, dz]},  # flies in from pos + from (world metres) with
                                       # slow heavy wingbeats, reaches its legs down, touches down on the perch at
                                       # at + dur: the body dips and bounces on its legs (spring), the wings stop
                                       # beating and fold back over the abdomen like a roof, overshooting
   "spread":   {"at": 5.0, "dur": 1.2},  # the wings snap open sideways with overshoot and settle, revealing the
                                       # big glowing eye-spots on the hindwings; antennae perk and fan, the
                                       # abdomen curls up; tips and fringe lag behind the wing roots
   "take_off": {"at": 9.0, "dur": 2.5, "to": [dx, dy, dz]}}   # a crouch, then the downstroke launches it:
                                       # wingbeats resume, legs trail, it climbs away toward pos + to
Absent keys: no land -> already perched (wings folded); no spread -> stays folded until take-off; no take_off
-> stays. Local space: +y front, +z up, origin on the perch under the thorax. The +x side is _l.
Live anchors: eye, face, antenna, antenna_r, eyespot, eyespot_r, wingtip, body, thorax, top.
"""
from __future__ import annotations

import math

from ..common import smooth, wave
from ..pieces import spring_ramp
from ._rig_c import (I3, apply, bone, child, ik2, m_mul, m_vec, rx, ry, rz, to_world, v_add, v_len, v_lerp,
                     v_mul, v_norm, v_sub)

# ------------------------------------------------------------------------------------------- geometry
ZB = -0.75                                 # the whole body sits this much lower than first drafted


def Z(p):
    return (p[0], p[1], p[2] + ZB)


THX = Z((0.0, 0.3, 2.05))                  # thorax centre
J = {"thorax": Z((0.0, 0.3, 2.05)), "head": Z((0.0, 1.05, 2.05)), "abd1": Z((0.0, -0.35, 2.0)),
     "abd2": Z((0.0, -1.35, 1.85)), "abd3": Z((0.0, -2.2, 1.66))}
BONES = ["thorax", "head", "abd1", "abd2", "abd3"]
EYE = Z((0.33, 1.42, 2.1))
ANT_ROOT = Z((0.15, 1.6, 2.4))
ANT_LEN = 1.75
NU = 16                                    # span stations per wing


def _smooth01(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _fore_le(u):
    return (4.4 * u, 0.3 + 0.28 * u - 0.42 * u ** 4)


def _fore_te(u):
    """Inner margin (root -> tornus) then the bowed outer margin (tornus -> apex)."""
    root, torn, apex = (0.1, -0.75), (2.75, -2.45), (4.3, -0.02)
    if u < 0.6:
        k = u / 0.6
        p = (root[0] + (torn[0] - root[0]) * k, root[1] + (torn[1] - root[1]) * k ** 0.85)
        return (p[0], p[1] - 0.12 * math.sin(math.pi * k))
    k = (u - 0.6) / 0.4
    p = (torn[0] + (apex[0] - torn[0]) * k, torn[1] + (apex[1] - torn[1]) * k)
    b = 0.32 * math.sin(math.pi * k)                       # the outer margin bows outward
    return (p[0] + b * 0.84, p[1] - b * 0.54)


def _hind_le(u):
    return (3.3 * u, 0.25 * (1.0 - u) + 0.12 * math.sin(math.pi * u))


def _hind_te(u):
    """A rounded fan: polar sweep from straight back at the root round to the apex."""
    psi = math.radians(-100.0 + 97.0 * u)
    R = 1.15 + 2.2 * _smooth01(u / 0.55) - 0.1 * _smooth01((u - 0.85) / 0.15)
    return (R * math.cos(psi), R * math.sin(psi))


WINGS = {
    "fore": {"L": 4.4, "hinge": Z((0.36, 0.62, 2.38)), "le": _fore_le, "te": _fore_te,
             "fold": -60.0, "open": 6.0, "dih_fold": -11.0, "dih_open": 26.0},
    "hind": {"L": 3.4, "hinge": Z((0.34, 0.12, 2.27)), "le": _hind_le, "te": _hind_te,
             "fold": -64.0, "open": -28.0, "dih_fold": -25.0, "dih_open": 34.0},
}
# eye-spots in wing-plane metres (x out along the span, y forward) and their radius
SPOT = {"fore": (2.35, -0.75, 0.2), "hind": (1.75, -1.25, 0.52)}

# feet on the perch (local), per leg: (hip on the thorax, foot)
LEGS = {"l1": (Z((0.3, 0.75, 1.75)), (0.95, 1.45, 0.0)), "l2": (Z((0.34, 0.35, 1.68)), (1.2, 0.25, 0.0)),
        "l3": (Z((0.3, -0.05, 1.7)), (1.0, -0.95, 0.0))}
for _k in list(LEGS):
    h, f = LEGS[_k]
    LEGS["r" + _k[1]] = ((-h[0], h[1], h[2]), (-f[0], f[1], f[2]))

FLAP_HZ = 1.25
FLAP_A = 46.0
LAG = 0.085                                # s: the wing tip reads the beat this much later than the root

KIND = {"height": 2.7, "box": ((-5.05, -3.8, -0.75), (5.05, 3.5, 6.0)), "fill": 1.3, "rig": "moth_titan",
        "anchors": {"eye": EYE, "face": Z((0.0, 1.55, 2.05)), "antenna": (0.7, 2.6, 2.85),
                    "antenna_r": (-0.7, 2.6, 2.85), "eyespot": (2.3, -1.0, 0.6), "eyespot_r": (-2.3, -1.0, 0.6),
                    "wingtip": (2.5, -3.0, 0.2), "body": Z((0.0, -0.2, 1.95)), "thorax": THX,
                    "top": Z((0.0, 0.4, 2.7))}}


# ------------------------------------------------------------------------------------------- timing
def _keys(e):
    return e.get("land"), e.get("spread"), e.get("take_off")


def fly_env(e, t):
    """1 while the wings are beating (arriving, leaving), 0 perched."""
    land, _, tk = _keys(e)
    f = 0.0
    if land:
        T1 = float(land["at"]) + float(land.get("dur", 2.4))
        f = 1.0 - smooth((t - T1 + 0.1) / 0.45)
    if tk:
        at, dur = float(tk["at"]), float(tk.get("dur", 2.5))
        f = max(f, smooth((t - at - 0.2 * dur) / 0.15))
    return f


def open_env(e, t):
    """0 folded (roof over the abdomen) -> 1 spread, with spring overshoot on every change."""
    land, sp, tk = _keys(e)
    o = 0.0
    if land:
        T1 = float(land["at"]) + float(land.get("dur", 2.4))
        o += 1.0 - spring_ramp({"at": T1 - 0.05, "dur": 0.6}, t, 0.45)
    os_ = spring_ramp(sp, t, 0.36) if sp else 0.0
    o += os_
    if tk:
        at, dur = float(tk["at"]), float(tk.get("dur", 2.5))
        o += spring_ramp({"at": at, "dur": 0.2 * dur}, t, 0.5) * (1.0 - min(1.0, os_))
    return o


def flap_angle(e, t):
    """The wing's beat angle at its root (deg), weighted by fly_env (a slow 'breathing' fan when perched)."""
    f = fly_env(e, t)
    beat = FLAP_A * math.sin(2 * math.pi * FLAP_HZ * t) + 12.0
    rest = 3.0 * math.sin(2 * math.pi * 0.31 * t) * min(1.0, max(0.0, open_env(e, t)))
    return f * beat + (1.0 - f) * rest


def _body_path(e, t):
    """-> (world offset from pos, body pitch deg, body dip m, crouch 0..1, perch weight 0..1)."""
    land, _, tk = _keys(e)
    off = (0.0, 0.0, 0.0)
    pitch, dip, crouch, perch = 0.0, 0.0, 0.0, 1.0
    f = fly_env(e, t)
    if land:
        at, dur = float(land["at"]), float(land.get("dur", 2.4))
        T1 = at + dur
        fr = land.get("from") or [0.0, -14.0, 9.0]
        if t < T1:
            u = max(0.0, (t - at) / dur)
            k = 1.0 - smooth(u) if u < 1 else 0.0
            k = (1.0 - u) ** 1.6 if u <= 1 else 0.0
            k = max(0.0, min(1.0, k))
            sway = 0.25 * math.sin(2 * math.pi * 0.4 * t) * k
            off = (fr[0] * k + sway, fr[1] * k, fr[2] * k + 0.6 * math.sin(math.pi * min(1.0, u)) * k)
            perch = smooth((u - 0.82) / 0.18)
        else:
            tau = t - T1                                        # touchdown: the legs take the weight, rebound
            dip += 0.34 * math.exp(-tau * 3.2) * math.sin(min(tau * 7.5, 6.0 * math.pi)) if tau < 3.0 else 0.0
        pitch += 16.0 * (1.0 - perch)
    if tk:
        at, dur = float(tk["at"]), float(tk.get("dur", 2.5))
        to = tk.get("to") or [0.0, 18.0, 14.0]
        crouch = smooth((t - at) / (0.18 * dur)) * (1.0 - smooth((t - at - 0.18 * dur) / (0.06 * dur)))
        u = max(0.0, (t - at - 0.2 * dur) / (0.8 * dur))
        if u > 0.0:
            k = min(1.0, u) ** 1.7 + max(0.0, u - 1.0) * 1.7     # accelerating climb (keeps going after dur)
            off = v_add(off, (to[0] * k, to[1] * k, to[2] * k + 0.5 * math.sin(math.pi * min(1.0, u))))
            perch = min(perch, 1.0 - smooth(u / 0.25))
            pitch += 22.0 * smooth(u / 0.3)
    if f > 0.0:                                                # bob with each wing stroke
        off = v_add(off, (0.0, 0.0, 0.22 * f * math.sin(2 * math.pi * FLAP_HZ * t - 1.2)))
    dip += 0.32 * crouch
    return off, pitch, dip, crouch, perch


def beats(e, t):
    o, f = open_env(e, t), fly_env(e, t)
    _, sp, _ = _keys(e)
    show = spring_ramp(sp, t, 0.4) if sp else 0.0
    return {"open": o, "fly": f, "show": show, "breathe": wave(t, 0.28, 0.6)}


def visible(e, t):
    land = e.get("land")
    if not land:
        return 1.0
    return smooth((t - float(land["at"]) + 0.2) / 1.0)


# ------------------------------------------------------------------------------------------- wings
def _dih(e, t, W, o):
    """Dihedral (deg): a roof when folded, a raised display V when spread perched, near flat in flight."""
    do = W["dih_open"] + (4.0 - W["dih_open"]) * fly_env(e, t)
    return W["dih_fold"] + (do - W["dih_fold"]) * max(-0.2, min(1.3, o))


def wing_state(e, t, which, b=None):
    """-> (hinge, sweep rad, station points S[NU] in wing-local (x span, 0, z up), angles). Stations read the
    beat progressively later toward the tip (LAG), so the tip trails the root on every stroke and settle."""
    W = WINGS[which]
    o = open_env(e, t)
    sweep = math.radians(W["fold"] + (W["open"] - W["fold"]) * o)
    dih = _dih(e, t, W, o)
    L = W["L"]
    S, th = [(0.0, 0.0, 0.0)], []
    lagged = {}
    for i in range(NU):
        u = i / (NU - 1)
        tt = round(t - LAG * u, 5)
        if tt not in lagged:
            oo = open_env(e, tt)
            dd = _dih(e, tt, W, oo)
            lagged[tt] = flap_angle(e, tt) + (dd - dih)
        droop = -7.0 * u * u * min(1.0, max(0.0, o)) * (1.0 - fly_env(e, t))
        th.append(math.radians(dih + lagged[tt] + droop))
    for i in range(1, NU):
        a = 0.5 * (th[i - 1] + th[i])
        ds = L / (NU - 1)
        p = S[-1]
        S.append((p[0] + ds * math.cos(a), 0.0, p[2] + ds * math.sin(a)))
    return W["hinge"], sweep, S, th


def plane_pt(which, u, v):
    """Wing-plane point (x out along the span, y forward): v = 0 on the leading edge, 1 on the trailing edge."""
    W = WINGS[which]
    le, te = W["le"](u), W["te"](u)
    return (le[0] + (te[0] - le[0]) * v, le[1] + (te[1] - le[1]) * v), math.hypot(te[0] - le[0], te[1] - le[1])


def bend(ws, which, x, y, chord=1.0, v=0.5, side=1.0, bones=None):
    """A wing-plane point carried by the bent, swept, hinged wing (body-local, scale 1)."""
    hinge, sweep, S, th = ws
    L = WINGS[which]["L"]
    q = max(0.0, min(1.0, x / L)) * (NU - 1)
    i = min(NU - 2, int(q))
    f = q - i
    p = v_lerp(S[i], S[i + 1], f)
    a = th[i] + (th[i + 1] - th[i]) * f
    ex = x - max(0.0, min(L, x))                                               # past the tip: continue straight
    cam = 0.07 * chord * math.sin(math.pi * max(0.0, min(1.0, v)))             # a slight camber
    loc = (p[0] + ex * math.cos(a) - math.sin(a) * cam, y, p[2] + ex * math.sin(a) + math.cos(a) * cam)
    qq = v_add(hinge, m_vec(rz(sweep), loc))
    qq = (qq[0] * side, qq[1], qq[2])
    if bones is not None:                                                       # rides the thorax
        qq = apply(bones["thorax"], qq)
    return qq


def wing_point(ws, which, u, v, side=1.0, bones=None):
    (x, y), c = plane_pt(which, u, v)
    return bend(ws, which, x, y, c, v, side, bones)


def spot_point(ws, which, side=1.0, bones=None):
    x, y, _ = SPOT[which]
    return bend(ws, which, x, y, 1.0, 0.5, side, bones)


# ------------------------------------------------------------------------------------------- antennae
def antenna_pts(e, t, side=1.0, n=10, bones=None):
    """The feathery antenna's shaft: an arc up, forward and out from the head; it perks and fans on the spread,
    sweeps back in flight, and trails the head's motion (reads it 0.12 s late) with a slow searching sway."""
    b = beats(e, t - 0.12)
    sh, f = max(0.0, b["show"]), b["fly"]
    up = math.radians(38.0 + 12.0 * sh - 22.0 * f + 4.0 * wave(t, 0.21, 0.3 + side))
    out = math.radians(24.0 + 14.0 * sh + 3.0 * wave(t, 0.17, 1.1 + side))
    d = (math.sin(out) * math.cos(up), math.cos(out) * math.cos(up), math.sin(up))
    curl = math.radians(-34.0 + 10.0 * sh)
    pts = []
    p = ANT_ROOT
    dd = d
    for k in range(n):
        pts.append(p)
        a = curl / (n - 1)
        # bend the direction down (about its horizontal side axis) a little each step: an arching shaft
        side_ax = v_norm((dd[1], -dd[0], 0.0))
        c, s_ = math.cos(a), math.sin(a)
        dd = v_add(v_mul(dd, c), v_mul(_cross(side_ax, dd), s_))
        p = v_add(p, v_mul(dd, ANT_LEN / (n - 1)))
    out_pts = []
    for q in pts:
        q = (q[0] * side, q[1], q[2])
        out_pts.append(apply(bones["head"], q) if bones is not None else q)
    return out_pts


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


# ------------------------------------------------------------------------------------------- bones
def bones_at(e, t):
    b = beats(e, t)
    off, pitch, dip, crouch, perch = _body_path(e, t)
    d = math.radians
    br, sh, f = b["breathe"], max(0.0, b["show"]), b["fly"]
    thorax = bone(rx(d(0.0)), J["thorax"], v_add(J["thorax"], (0.0, 0.0, -dip + 0.02 * br)))
    look = d(6.0 * wave(t, 0.11, 0.8)) * (1.0 - f)
    head = child(thorax, J["head"], m_mul(rz(look), rx(d(-6.0 * crouch + 4.0 * sh + 3.0 * wave(t, 0.23, 2.0)))))
    out = {"thorax": thorax, "head": head}
    par = thorax
    for k, nm in enumerate(("abd1", "abd2", "abd3")):
        bk = beats(e, t - 0.1 * (k + 1))
        curl = 7.0 * max(0.0, bk["show"]) - 6.0 * bk["fly"] + 1.5 * wave(t - 0.2 * k, 0.25, 0.4)
        sway = 2.5 * wave(t - 0.15 * k, 0.19, 1.0) + 4.0 * bk["fly"] * math.sin(2 * math.pi * FLAP_HZ * (t - 0.1 * k))
        out[nm] = child(par, J[nm], m_mul(rx(d(curl)), rz(d(sway))))
        par = out[nm]
    return out, b, off, pitch, perch


def legs_at(e, t, bones, perch, P_world=None):
    """Each leg -> [hip, knee, ankle, foot] (local). Planted on the perch, dangling and trailing in flight."""
    out = {}
    th = bones["thorax"]
    for nm, (hip, foot) in LEGS.items():
        H = apply(th, hip)
        sg = 1.0 if hip[0] > 0 else -1.0
        hang = v_add(H, (sg * 0.3, -0.45 - 0.25 * (1.0 - perch), -1.05))
        F = v_lerp(hang, foot, perch)
        ankle = v_add(F, (sg * -0.14, 0.0, 0.22 + 0.08 * (1.0 - perch)))
        l1, l2 = 0.82, 0.9
        K, A2 = ik2(H, ankle, l1, l2, (sg * 0.6, 0.0, 1.0))
        out[nm] = [H, K, A2, F]
    return out


def pose(e: dict, t: float) -> dict:
    s = float(e.get("scale", 1.0))
    pos = list(e.get("pos") or [0, 0, 0])
    yaw = math.radians(float(e.get("yaw", 0.0)))
    bones, b, off, pitch, perch = bones_at(e, t)
    R = m_mul(rz(yaw), rx(math.radians(pitch)))
    loc = (pos[0] + off[0], pos[1] + off[1], pos[2] + off[2])
    wings = {w: wing_state(e, t, w) for w in WINGS}
    live = {"eye": apply(bones["head"], EYE), "face": apply(bones["head"], Z((0.0, 1.55, 2.05))),
            "eyespot": spot_point(wings["hind"], "hind", 1.0, bones),
            "eyespot_r": spot_point(wings["hind"], "hind", -1.0, bones),
            "wingtip": wing_point(wings["fore"], "fore", 1.0, 0.0, 1.0, bones),
            "body": apply(bones["abd1"], Z((0.0, -0.2, 1.95))), "thorax": apply(bones["thorax"], THX),
            "top": apply(bones["thorax"], Z((0.0, 0.4, 2.7)))}
    a_l = antenna_pts(e, t, 1.0, 10, bones)
    a_r = antenna_pts(e, t, -1.0, 10, bones)
    live["antenna"], live["antenna_r"] = a_l[6], a_r[6]
    b["visible"] = visible(e, t)
    b["perch"] = perch
    return {"loc": loc, "rot": (math.radians(pitch), 0.0, yaw), "scale": (s, s, s), "R": R, "live": live,
            "bones": bones, "beats": b, "wings": wings, "legs": legs_at(e, t, bones, perch),
            "antennae": (a_l, a_r)}


def touchdown(e):
    land = e.get("land")
    return float(land["at"]) + float(land.get("dur", 2.4)) if land else None


def launch(e):
    tk = e.get("take_off")
    return float(tk["at"]) + 0.2 * float(tk.get("dur", 2.5)) if tk else None


def world(P, v):
    return to_world(P, v)
