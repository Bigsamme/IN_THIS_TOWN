"""snow_beast: a hulking shaggy biped (pure-Python rig; the Blender half is scenekit/monsters/snow_beast.py).

  {"id": "beast", "kind": "snow_beast", "pos": [x, y, ground_z], "yaw": deg, "scale": 1.3,
   "rise":        {"at": 1.0, "dur": 2.0},   # stands up out of a hunch in the snow (spring overshoot: it rears
                                             # back past upright, then settles), snow sloughs off its back
   "roar":        {"at": 4.2, "dur": 1.8},   # chest arches, arms fling wide, the jaw drops with overshoot and a
                                             # burst of steaming breath leaves the mouth
   "charge_step": {"at": 7.0, "dur": 1.4}}   # one heavy step toward local +y: the body surges ~0.95 m with
                                             # overshoot, the right foot swings and slams down (snow / splash)
Absent beats: standing (no hunch), mouth shut, no step. Local space: +y front, +z up, origin on the ground.
Bones: pelvis, spine, chest, neck, head, jaw, arm (upper/fore/hand) and leg (thigh/shin/foot) per side;
suffix _l is the +x side, _r the -x side. Live anchors: eye (+x eye), eye_r, face, mouth, breath, top, body,
horn (the +x horn tip), foot_r.
"""
from __future__ import annotations

import math

from ..common import smooth, wave
from ..pieces import ramp, spring_ramp
from ._rig_c import (I3, apply, bone, child, env2, ik2, limb, m_mul, m_vec, rx, ry, rz, to_world, v_add,
                     v_len, v_lerp, v_mul, v_sub)

# rest skeleton, scale-1 metres; +x = the beast's left side
J = {
    "pelvis": (0.0, 0.0, 1.70), "spine": (0.0, 0.05, 2.25), "chest": (0.0, 0.12, 2.80),
    "neck": (0.0, 0.40, 3.36), "head": (0.0, 0.62, 3.56), "jaw": (0.0, 0.70, 3.47),
    "sh": (0.92, 0.22, 3.12), "el": (1.22, 0.02, 2.22), "wr": (1.30, 0.28, 1.36), "tip": (1.32, 0.44, 0.92),
    "hip": (0.42, 0.0, 1.55), "kn": (0.50, 0.24, 0.86), "an": (0.52, -0.02, 0.17), "toe": (0.55, 0.50, 0.05),
}
BONES = ["pelvis", "spine", "chest", "neck", "head", "jaw",
         "uarm_l", "farm_l", "hand_l", "uarm_r", "farm_r", "hand_r",
         "thigh_l", "shin_l", "foot_l", "thigh_r", "shin_r", "foot_r"]
EYE = (0.205, 1.075, 3.765)
LIP = (0.0, 1.28, 3.40)                 # upper lip front
CHIN = (0.0, 1.17, 3.27)                # lower lip front, jaw shut
STEP = 0.95                             # charge_step travel (m, scale 1)


def horn_curve(sg, n=26):
    """A ram's horn on side sg (+1 = +x): leaves the crown, curls up -> back -> down -> forward past the
    cheek. The builder draws exactly these points, so the "horn" anchor is the rendered tip."""
    pts = []
    for i in range(n):
        u = i / (n - 1)
        phi = 1.55 * math.pi * u
        r = 0.31 - 0.13 * u
        pts.append((sg * (0.29 + 0.56 * u ** 1.15), 0.5 - r * math.sin(phi), 3.66 + r * math.cos(phi)))
    return pts


HORN_TIP = horn_curve(1.0)[-1]

KIND = {"height": 4.3, "box": ((-2.9, -1.75, -0.1), (2.9, 2.55, 5.1)), "fill": 1.5, "rig": "snow_beast",
        "anchors": {"eye": EYE, "eye_r": (-EYE[0], EYE[1], EYE[2]), "face": (0.0, 1.16, 3.66),
                    "mouth": (0.0, 1.2, 3.35), "breath": (0.0, 1.42, 3.36), "top": (0.0, 0.62, 4.18),
                    "body": (0.0, 0.2, 2.7), "horn": HORN_TIP, "foot_r": (-0.52, 0.2, 0.1)}}


def _sd(v, sg):
    return (v[0] * sg, v[1], v[2])


def beats(e: dict, t: float) -> dict:
    rk, ok, ck = e.get("rise"), e.get("roar"), e.get("charge_step")
    stand = (spring_ramp({"at": rk["at"], "dur": 0.62 * float(rk.get("dur", 2.0))}, t, 0.45)
             if rk else 1.0)                                    # ~20 % overshoot: rears back past upright
    h = 1.0 - stand
    roar = env2(ok, t, rise=0.26, hold=0.42, fall=0.32, z_in=0.42, z_out=0.6)
    jaw = env2(ok, t, rise=0.2, hold=0.5, fall=0.3, z_in=0.26, z_out=0.5)   # the jaw snaps wider, bounces
    if ck:
        at, dur = float(ck.get("at", 0.0)), max(1e-3, float(ck.get("dur", 1.4)))
        surge = STEP * spring_ramp({"at": at + 0.08 * dur, "dur": 0.5 * dur}, t, 0.5)
        fu = smooth((t - at - 0.05 * dur) / (0.45 * dur))       # the swing foot lands at at + 0.5 dur
        stance = ramp({"at": at, "dur": 0.4 * dur}, t)
        lean = env2(ck, t, rise=0.3, hold=0.15, fall=0.55, z_in=0.4, z_out=0.55)
        swing = math.sin(math.pi * fu)
    else:
        surge = fu = stance = lean = swing = 0.0
    return {"h": h, "roar": roar, "jaw": jaw, "surge": surge, "fu": fu, "stance": stance, "lean": lean,
            "swing": swing, "breathe": wave(t, 0.21, 0.6)}


def events(e: dict) -> dict:
    """World times of the beats' physical events: snow sloughing off as it rises, the roar's breath burst,
    the swing foot slamming down."""
    out = {}
    rk, ok, ck = e.get("rise"), e.get("roar"), e.get("charge_step")
    if rk:
        out["rise"] = float(rk["at"]) + 0.22 * float(rk.get("dur", 2.0))
    if ok:
        out["roar"] = float(ok["at"]) + 0.2 * float(ok.get("dur", 1.8))
    if ck:
        out["step"] = float(ck["at"]) + 0.5 * float(ck.get("dur", 1.4))
    return out


def bones_at(e: dict, t: float):
    b = beats(e, t)
    h, roar, br = b["h"], b["roar"], b["breathe"]
    hp = max(0.0, h)
    st, ln = b["stance"], b["lean"]
    d = math.radians
    hb = h if h > 0.0 else 0.5 * h                  # rearing back past upright uses half the hunch range
    # --- spine chain: hunched forward over the snow, rearing past upright as it stands, arching on the roar
    p_pitch = d(30.0 * hb + 9.0 * st + 5.0 * ln + 1.0 * wave(t, 0.12, 1.0))
    pelvis = bone(m_mul(rx(-p_pitch), ry(d(1.6 * wave(t, 0.1, 2.0)))), J["pelvis"],
                  v_add(J["pelvis"], (0.0, -0.18 * hp, -0.6 * hp - 0.2 * st + 0.03 * min(0.0, h) * -1.0)))
    spine = child(pelvis, J["spine"], rx(-d(18.0 * hb + 3.0 * st + 2.0 * br - 4.0 * roar)))
    chest = child(spine, J["chest"], m_mul(rx(-d(24.0 * hb + 5.0 * st + 6.0 * ln + 2.5 * br - 6.0 * roar)),
                                           rz(d(2.5 * wave(t, 0.07, 0.3)))))
    look = d(5.0 * wave(t, 0.06, 2.4))
    neck = child(chest, J["neck"], rx(d(40.0 * hp - 2.0 * roar + 2.0 * ln)))
    head = child(neck, J["head"], m_mul(rz(look * (1.0 - min(1.0, roar))),
                                         rx(d(28.0 * hp + 11.0 * roar + 4.0 * ln + 1.5 * br))))
    jaw_deg = 3.0 + 1.6 * (0.5 + 0.5 * br) + 46.0 * b["jaw"] + 9.0 * max(0.0, ln)
    jaw = child(head, J["jaw"], rx(-d(jaw_deg)))
    out = {"pelvis": pelvis, "spine": spine, "chest": chest, "neck": neck, "head": head, "jaw": jaw}
    # --- arms: knuckles in the snow while hunched, hanging heavy, flung wide on the roar, swinging on the step
    l_up, l_fo = v_len(v_sub(J["el"], J["sh"])), v_len(v_sub(J["wr"], J["el"]))
    for sg, sfx in ((1.0, "_l"), (-1.0, "_r")):
        S = apply(chest, _sd(J["sh"], sg))
        T = v_add(S, (sg * 0.14, 0.16 + 0.05 * br, -1.74 + 0.03 * br))
        T = v_lerp(T, (sg * 1.12, 1.2, 0.46), min(1.0, hp))
        T = v_lerp(T, v_add(S, (sg * 1.05, 0.62, 0.86)), roar)
        sw = (1.0 if sg > 0 else -0.6) * b["swing"]
        T = v_add(T, (0.0, 0.8 * sw + 0.45 * ln, 0.35 * abs(sw) + 0.25 * ln))
        E, W = ik2(S, T, l_up, l_fo, (sg * 0.85, -0.55, -0.1))
        ua = limb(chest[0], _sd(J["sh"], sg), _sd(J["el"], sg), S, E)
        fa = limb(ua[0], _sd(J["el"], sg), _sd(J["wr"], sg), E, W)
        curl = d(70.0 * min(1.0, hp) - 18.0 * roar + 6.0 * wave(t, 0.3, sg))
        out["uarm" + sfx], out["farm" + sfx] = ua, fa
        out["hand" + sfx] = (m_mul(fa[0], rx(curl)), _sd(J["wr"], sg), W)
    # --- legs: feet planted (2-bone IK); on the step the -x foot swings forward and stamps
    l_th, l_sh = v_len(v_sub(J["kn"], J["hip"])), v_len(v_sub(J["an"], J["kn"]))
    for sg, sfx in ((1.0, "_l"), (-1.0, "_r")):
        H = apply(pelvis, _sd(J["hip"], sg))
        A = _sd(J["an"], sg)
        A = (A[0] + sg * 0.12 * hp, A[1] - b["surge"], A[2])
        if sg < 0:
            A = (A[0], A[1] + STEP * b["fu"], A[2] + 0.5 * b["swing"])
        K, A2 = ik2(H, A, l_th, l_sh, (sg * 0.18, 1.0, 0.0))
        th = limb(pelvis[0], _sd(J["hip"], sg), _sd(J["kn"], sg), H, K)
        sh = limb(th[0], _sd(J["kn"], sg), _sd(J["an"], sg), K, A2)
        lift = b["swing"] if sg < 0 else 0.0
        out["thigh" + sfx], out["shin" + sfx] = th, sh
        out["foot" + sfx] = (rx(d(-22.0 * lift)), _sd(J["an"], sg), A2)
    return out, b


def pose(e: dict, t: float) -> dict:
    s = float(e.get("scale", 1.0))
    pos = list(e.get("pos") or [0, 0, 0])
    yaw = math.radians(float(e.get("yaw", 0.0)) + 1.0 * wave(t, 0.05, 0.9))
    bones, b = bones_at(e, t)
    R = rz(yaw)
    fwd = m_vec(R, (0.0, b["surge"] * s, 0.0))
    loc = (pos[0] + fwd[0], pos[1] + fwd[1], pos[2])
    head, jaw = bones["head"], bones["jaw"]
    lip, chin = apply(head, LIP), apply(jaw, CHIN)
    mouth = v_add(v_lerp(lip, chin, 0.5), m_vec(head[0], (0.0, -0.12, 0.0)))
    live = {"eye": apply(head, EYE), "eye_r": apply(head, (-EYE[0], EYE[1], EYE[2])),
            "face": apply(head, KIND["anchors"]["face"]), "mouth": mouth,
            "breath": v_add(v_lerp(lip, chin, 0.5), m_vec(head[0], (0.0, 0.16, 0.0))),
            "top": apply(head, KIND["anchors"]["top"]), "body": apply(bones["chest"], KIND["anchors"]["body"]),
            "horn": apply(head, HORN_TIP), "foot_r": apply(bones["foot_r"], KIND["anchors"]["foot_r"])}
    return {"loc": loc, "rot": (0.0, 0.0, yaw), "scale": (s, s, s), "R": R, "live": live, "bones": bones,
            "beats": b}


def world(P, v):
    return to_world(P, v)
