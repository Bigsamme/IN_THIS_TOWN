"""giant_wolf: a huge, lean, starved wolf (pure-Python rig; the Blender half is scenekit/monsters/giant_wolf.py).

  {"id": "wolf", "kind": "giant_wolf", "pos": [x, y, ground_z], "yaw": deg, "scale": 1.0,
   "stalk": {"at": 0.5, "dur": 3.2, "dist": 2.6, "steps": 2},   # a few slow, deliberate steps toward local +y:
                                       # head slung low, shoulder blades rolling, each paw lifted and set down
                                       # in a lateral walk; the body surges with a spring settle at the end
   "snarl": {"at": 5.0, "dur": 2.0},   # the head drops and pushes forward, ears pin back, the upper lips peel
                                       # off the fangs and the nose wrinkles (overshoot, then a trembling hold)
   "howl":  {"at": 8.5, "dur": 2.6}}   # the neck and head tilt up to the sky, the jaw opens in an O, the chest
                                       # lifts; ears, tail and ruff follow late
Absent beats: standing still (idle breathing, ear flicks, tail sway). Local space: +y front, +z up, origin on
the ground under the body. Suffix _l is the +x side. Live anchors: eye, eye_r, face, snarl, mouth, nose, top,
body, tail, paw_fl.
"""
from __future__ import annotations

import math

from ..common import smooth, wave
from ..pieces import spring_ramp
from ._rig_c import (I3, apply, bone, child, env2, ik2, limb, m_mul, m_vec, rx, ry, rz, to_world, v_add,
                     v_len, v_lerp, v_sub)

def MZ(p, k=0.78):
    """The muzzle's proportions: everything ahead of y = 2.7 (the stop) is drawn in by k, so the head is
    blocky and wolfish rather than a long snout. Rig anchors and the builder's head parts all pass here."""
    return (p[0], 2.7 + (p[1] - 2.7) * k, p[2]) if p[1] > 2.7 else tuple(p)


J = {
    "pelvis": (0.0, -1.85, 2.62), "spine": (0.0, -0.55, 2.74), "chest": (0.0, 0.75, 2.72),
    "neck": (0.0, 1.35, 3.0), "head": (0.0, 2.15, 3.52), "jaw": (0.0, 2.42, 3.34),
    "sh": (0.4, 1.0, 2.45), "el": (0.46, 0.68, 1.42), "wr": (0.44, 0.95, 0.36), "fpaw": (0.44, 1.12, 0.06),
    "hip": (0.4, -2.0, 2.42), "kn": (0.46, -1.42, 1.52), "hock": (0.44, -2.22, 0.74), "hpaw": (0.44, -2.0, 0.06),
    "tail0": (0.0, -2.55, 2.66), "tail1": (0.0, -3.2, 2.3), "tail2": (0.0, -3.75, 1.85), "tail3": (0.0, -4.2, 1.45),
    "ear": (0.2, 2.28, 3.9), "lip": (0.13, 2.78, 3.36), "nose": MZ((0.0, 3.1, 3.5)),
}
BONES = ["pelvis", "spine", "chest", "neck", "head", "jaw", "lip_l", "lip_r", "nose", "ear_l", "ear_r",
         "tail1", "tail2", "tail3",
         "uarm_l", "farm_l", "fpaw_l", "uarm_r", "farm_r", "fpaw_r",
         "thigh_l", "shin_l", "meta_l", "hpaw_l", "thigh_r", "shin_r", "meta_r", "hpaw_r"]
EYE = (0.19, 2.86, 3.76)
SNOUT_TIP = MZ((0.0, 3.52, 3.4))
PHASE = {"hpaw_l": 0.0, "fpaw_l": 0.25, "hpaw_r": 0.5, "fpaw_r": 0.75}   # lateral-sequence walk

KIND = {"height": 4.4, "box": ((-0.98, -5.0, -0.1), (0.98, 3.72, 5.35)), "fill": 1.2, "rig": "giant_wolf",
        "anchors": {"eye": EYE, "eye_r": (-EYE[0], EYE[1], EYE[2]), "face": MZ((0.0, 2.95, 3.62)),
                    "snarl": MZ((0.0, 3.3, 3.34)), "mouth": MZ((0.0, 3.2, 3.28)), "nose": MZ((0.0, 3.55, 3.44)),
                    "top": (0.0, 2.3, 4.35), "body": (0.0, 0.0, 2.6), "tail": J["tail3"],
                    "paw_fl": (0.44, 1.12, 0.06)}}


def _sd(v, sg):
    return (v[0] * sg, v[1], v[2])


def _stalk(e, t):
    """-> (body progress 0..~1 with overshoot, {paw: (progress 0..1, lift 0..1)}, walking 0..1)."""
    k = e.get("stalk")
    if not k:
        return 0.0, {p: (0.0, 0.0) for p in PHASE}, 0.0
    at, dur = float(k.get("at", 0.0)), max(0.2, float(k.get("dur", 3.0)))
    n = max(1, int(k.get("steps", 2)))
    body = spring_ramp({"at": at + 0.04 * dur, "dur": 0.74 * dur}, t, 0.6)
    u = (t - at) / dur
    paws = {}
    for p, o in PHASE.items():
        prog, lift = 0.0, 0.0
        for c in range(n):
            v = (u * n - c - 0.62 * o) / 0.36                     # each paw swings in 36 % of a cycle
            prog += smooth(max(0.0, min(1.0, v)))
            if 0.0 < v < 1.0:
                lift = max(lift, math.sin(math.pi * v))
        paws[p] = (prog / n, lift)
    walking = smooth(min(1.0, max(0.0, u * 6.0))) * smooth(min(1.0, max(0.0, (1.0 - u) * 5.0)))
    return body, paws, walking


def beats(e: dict, t: float) -> dict:
    sn = env2(e.get("snarl"), t, rise=0.16, hold=0.6, fall=0.24, z_in=0.3, z_out=0.55)
    hw = env2(e.get("howl"), t, rise=0.24, hold=0.5, fall=0.26, z_in=0.4, z_out=0.6)
    body, paws, walking = _stalk(e, t)
    trem = 0.0
    if e.get("snarl"):
        trem = sn * wave(t, 7.5, 0.0) * 0.5 + sn * wave(t, 11.0, 1.3) * 0.5         # a quivering lip
    return {"snarl": sn, "howl": hw, "body": body, "paws": paws, "walk": walking, "trem": trem,
            "breathe": wave(t, 0.32, 0.4)}


def _visible(e, t):
    """0 -> 1 as the wolf comes into the light (the rim light follows it): the stalk's start, else always."""
    k = e.get("stalk")
    if not k:
        return 1.0
    return smooth((t - float(k.get("at", 0.0)) + 0.4) / 0.9)


def bones_at(e: dict, t: float):
    b = beats(e, t)
    sn, hw, br, wk = b["snarl"], b["howl"], b["breathe"], b["walk"]
    d = math.radians
    stalk = e.get("stalk") or {}
    D = float(stalk.get("dist", 2.6)) if stalk else 0.0
    surge = D * b["body"]
    paws = b["paws"]
    roll = 0.0
    if stalk:                                         # shoulder roll follows the front paw in swing
        roll = paws["fpaw_l"][1] - paws["fpaw_r"][1]
    # --- spine: low predatory carriage on the stalk, a crouch in the snarl, chest lifting into the howl
    pelvis = bone(m_mul(rx(d(-3.0 * hw + 2.0 * sn + 1.0 * br)), ry(d(2.5 * roll))), J["pelvis"],
                  v_add(J["pelvis"], (0.0, 0.0, -0.12 * sn - 0.06 * wk + 0.02 * br)))
    spine = child(pelvis, J["spine"], m_mul(rx(d(1.5 * br + 4.0 * hw - 3.0 * sn)), rz(d(-2.0 * roll))))
    chest = child(spine, J["chest"], m_mul(rx(d(5.0 * hw - 5.0 * sn - 3.0 * wk + 1.5 * br)), ry(d(-4.0 * roll))))
    look = d(4.0 * wave(t, 0.09, 1.7)) * (1.0 - sn) * (1.0 - hw)
    neck = child(chest, J["neck"], m_mul(rz(look), rx(d(-16.0 * wk - 22.0 * sn + 34.0 * hw + 2.0 * br))))
    head = child(neck, J["head"], rx(d(8.0 * wk + 12.0 * sn + 20.0 * hw + 1.5 * wave(t, 0.4, 0.2) * wk)))
    jaw_deg = 2.0 + 1.0 * (0.5 + 0.5 * br) + 13.0 * sn + 36.0 * hw
    jaw = child(head, J["jaw"], rx(-d(jaw_deg)))
    out = {"pelvis": pelvis, "spine": spine, "chest": chest, "neck": neck, "head": head, "jaw": jaw}
    for sg, sx in ((1.0, "_l"), (-1.0, "_r")):
        lp = _sd(J["lip"], sg)
        q = sn * (1.0 + 0.12 * b["trem"])
        Rl = m_mul(head[0], m_mul(rx(d(-26.0 * q)), ry(d(-sg * 10.0 * q))))
        out["lip" + sx] = (Rl, lp, v_add(apply(head, lp), m_vec(head[0], (sg * 0.012 * q, -0.05 * q, 0.07 * q))))
        # ears pin back in the snarl and lift in the howl, later than the head (lag 0.08 s), flicking at idle
        sl, hl = beats(e, t - 0.08)["snarl"], beats(e, t - 0.08)["howl"]
        flick = max(0.0, wave(t, 0.37, 1.1 + sg)) ** 8 * 18.0
        out["ear" + sx] = (m_mul(head[0], m_mul(rx(d(-62.0 * sl + 10.0 * hl - flick)), ry(d(sg * (12.0 * sl - 6.0 * hl))))),
                           _sd(J["ear"], sg), apply(head, _sd(J["ear"], sg)))
    out["nose"] = (m_mul(head[0], rx(d(-8.0 * sn))), J["nose"], v_add(apply(head, J["nose"]),
                                                                      m_vec(head[0], (0.0, -0.02 * sn, 0.035 * sn))))
    # --- tail: three links reading the beats ever later (lag), stiff and level in the snarl, low in the howl
    par = pelvis
    for k, (a, nm) in enumerate((("tail0", "tail1"), ("tail1", "tail2"), ("tail2", "tail3"))):
        bk = beats(e, t - 0.12 * (k + 1))
        pitch = -8.0 * bk["snarl"] * (1 if k == 0 else 0.3) + 10.0 * bk["howl"] - 3.0 * bk["walk"]
        sway = 9.0 * wave(t - 0.15 * k, 0.33, 0.5) * (1.0 - 0.7 * bk["snarl"]) + 6.0 * roll * (k + 1) * 0.5
        Rk = m_mul(par[0], m_mul(rx(d(pitch)), rz(d(sway))))
        Jp = apply(par, J[a])
        bnm = "tail%d" % (k + 1)
        out[bnm] = (Rk, J[a], Jp)
        par = out[bnm]
    # --- legs: planted paws (world-fixed while the body surges), 2-bone IK, stepping in a lateral walk
    for sg, sx in ((1.0, "_l"), (-1.0, "_r")):
        prog, lift = paws["fpaw" + sx]
        P = _sd(J["fpaw"], sg)
        P = (P[0], P[1] + D * prog - surge, P[2] + 0.32 * lift)
        S = apply(chest, _sd(J["sh"], sg))
        W = v_add(P, (0.0, -0.17 + 0.25 * lift, 0.3 + 0.08 * lift))
        l1, l2 = v_len(v_sub(J["el"], J["sh"])), v_len(v_sub(J["wr"], J["el"]))
        E, W2 = ik2(S, W, l1, l2, (sg * 0.1, -1.0, 0.0))
        ua = limb(chest[0], _sd(J["sh"], sg), _sd(J["el"], sg), S, E)
        fa = limb(ua[0], _sd(J["el"], sg), _sd(J["wr"], sg), E, W2)
        out["uarm" + sx], out["farm" + sx] = ua, fa
        out["fpaw" + sx] = (rx(d(-55.0 * lift)), _sd(J["wr"], sg), W2)
        prog, lift = paws["hpaw" + sx]
        P = _sd(J["hpaw"], sg)
        P = (P[0], P[1] + D * prog - surge, P[2] + 0.28 * lift)
        Hk = v_add(P, (0.0, -0.2 - 0.18 * lift, 0.68 + 0.04 * lift))
        H = apply(pelvis, _sd(J["hip"], sg))
        l1, l2 = v_len(v_sub(J["kn"], J["hip"])), v_len(v_sub(J["hock"], J["kn"]))
        K, Hk2 = ik2(H, Hk, l1, l2, (sg * 0.1, 1.0, 0.0))
        th = limb(pelvis[0], _sd(J["hip"], sg), _sd(J["kn"], sg), H, K)
        shn = limb(th[0], _sd(J["kn"], sg), _sd(J["hock"], sg), K, Hk2)
        mt = limb(shn[0], _sd(J["hock"], sg), _sd(J["hpaw"], sg), Hk2, v_add(P, (0.0, 0.0, 0.02)))
        out["thigh" + sx], out["shin" + sx], out["meta" + sx] = th, shn, mt
        out["hpaw" + sx] = (rx(d(-40.0 * lift)), _sd(J["hpaw"], sg), v_add(P, (0.0, 0.0, 0.02)))
    b["surge"] = surge
    b["visible"] = _visible(e, t)
    return out, b


def pose(e: dict, t: float) -> dict:
    s = float(e.get("scale", 1.0))
    pos = list(e.get("pos") or [0, 0, 0])
    yaw = math.radians(float(e.get("yaw", 0.0)))
    bones, b = bones_at(e, t)
    R = rz(yaw)
    fwd = m_vec(R, (0.0, b["surge"] * s, 0.0))
    loc = (pos[0] + fwd[0], pos[1] + fwd[1], pos[2])
    head, jaw = bones["head"], bones["jaw"]
    live = {"eye": apply(head, EYE), "eye_r": apply(head, (-EYE[0], EYE[1], EYE[2])),
            "face": apply(head, KIND["anchors"]["face"]),
            "snarl": v_lerp(apply(bones["lip_l"], MZ((0.0, 3.3, 3.34))), apply(bones["lip_r"], MZ((0.0, 3.3, 3.34))), 0.5),
            "mouth": v_lerp(apply(head, MZ((0.0, 3.2, 3.32))), apply(jaw, MZ((0.0, 3.15, 3.2))), 0.5),
            "nose": apply(head, KIND["anchors"]["nose"]), "top": apply(head, KIND["anchors"]["top"]),
            "body": apply(bones["chest"], KIND["anchors"]["body"]), "tail": apply(bones["tail3"], J["tail3"]),
            "paw_fl": apply(bones["fpaw_l"], J["wr"])}
    live["tail"] = apply(bones["tail3"], (0.0, -4.55, 1.2))
    return {"loc": loc, "rot": (0.0, 0.0, yaw), "scale": (s, s, s), "R": R, "live": live, "bones": bones,
            "beats": b}


def events(e: dict) -> list:
    """Paw strikes during the stalk: [(time, paw bone)] (for prints, dust and ripples)."""
    k = e.get("stalk")
    out = []
    if not k:
        return out
    at, dur = float(k.get("at", 0.0)), max(0.2, float(k.get("dur", 3.0)))
    n = max(1, int(k.get("steps", 2)))
    for p, o in PHASE.items():
        for c in range(n):
            out.append((at + dur * (c + 0.62 * o + 0.36) / n, p))
    return sorted(out)


def world(P, v):
    return to_world(P, v)
