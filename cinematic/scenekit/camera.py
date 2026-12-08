"""Shot solver, pure Python: (shot, t) -> camera position, aim target, lens (mm), f-stop.

Sensor: 9:16 frame, sensor_fit VERTICAL with a 36 mm vertical sensor (26 mm lens = 69 deg vertical FOV),
so the frame is 20.25 mm wide. Shot forms:
  {"from": 0, "to": 3, "waypoint": "crane_harbor", "to_waypoint": "quay_wide"}         authored crane glide
  {"from": 3, "to": 6, "size": "low_hero", "on": "piece:lurker", "az": 15, "push": 0.2}
  {"from": 6, "to": 8, "size": "drone_wide", "on": "spawn:pier_end", "az": 200, "orbit": 25}
  {"from": 8, "to": 11, "size": "macro_insert", "on": "piece:lurker:eye", "fill": 1.2}
"az" is degrees around the subject measured from its FRONT (+y turned by its yaw; spawns use their yaw).
Optional overrides on any sized shot: lens, fstop, elev, lift, dist, fill, lens_height, and for low_hero
"ground": the z the low lens sits above (default: the subject's base; set it for a subject in water).
"""
from __future__ import annotations

import math

from . import pieces
from .common import add, lerp, rot_z, smooth, wave

FRAME_W_MM = 36.0 * 9.0 / 16.0
SIZES = {
    "drone_wide":   {"lens": 26.0, "fstop": 8.0, "elev": 34.0, "dist_h": 7.0, "lift": 11.0, "drift": 0.08},
    "low_hero":     {"lens": 28.0, "fstop": 4.0, "lens_height": 0.16, "dist_h": 2.4, "drift": 0.03},
    "macro_insert": {"lens": 70.0, "fstop": 2.4, "fill": 1.0, "drift": 0.004},
}
CHAR_H = 2.0                    # a standing character's height in metres, for spawn-targeted shots


def shot_at(shots: list, t: float) -> dict:
    for s in shots:
        if s["from"] <= t < s["to"]:
            return s
    return shots[-1]


def subject(on, t, env: dict, entries: dict):
    """-> (aim point, base z, height, facing yaw deg) for "piece:<id>[:anchor]", "spawn:<name>" or [x, y, z]."""
    if isinstance(on, (list, tuple)):
        return tuple(on), on[2], CHAR_H, 0.0
    kind, _, rest = on.partition(":")
    if kind == "piece":
        pid, _, anc = rest.partition(":")
        e = entries[pid]
        st = pieces.state(e, t)
        aim = pieces.anchor(e, anc or "body", t)
        return aim, st["pos"][2], st["h"], st["yaw"]
    sp = env["spawns"][rest]
    p = sp["pos"]
    return (p[0], p[1], p[2] + CHAR_H * 0.6), p[2], CHAR_H, sp["yaw"]


def solve(shot: dict, t: float, env: dict, entries: dict):
    u = smooth((t - shot["from"]) / max(1e-3, shot["to"] - shot["from"]))
    if "waypoint" in shot:
        a = env["camera_waypoints"][shot["waypoint"]]
        b = env["camera_waypoints"][shot.get("to_waypoint", shot["waypoint"])]
        pos, tgt = lerp(a["pos"], b["pos"], u), lerp(a["target"], b["target"], u)
        lens, fstop, drift = lerp(a["lens"], b["lens"], u), shot.get("fstop", 5.6), 0.05
    else:
        p = dict(SIZES[shot.get("size", "low_hero")])
        p.update({k: v for k, v in shot.items() if k in ("lens", "fstop", "elev", "lift", "fill", "lens_height")})
        aim, base_z, h, facing = subject(shot["on"], t, env, entries)
        az = facing + float(shot.get("az", 0.0)) + float(shot.get("orbit", 0.0)) * u
        fwd = rot_z((0.0, 1.0, 0.0), az)                       # from the subject toward the camera
        push = 1.0 - float(shot.get("push", 0.0)) * u          # push-in shortens the distance over the shot
        size = shot.get("size", "low_hero")
        if size == "macro_insert":
            d = float(p["fill"]) * p["lens"] / FRAME_W_MM * push
            pos, tgt = add(aim, (fwd[0] * d, fwd[1] * d, 0.0)), aim
        elif size == "drone_wide":
            d = float(shot.get("dist", p["dist_h"] * h)) * push
            el = math.radians(p["elev"])
            pos = add(aim, (fwd[0] * d * math.cos(el), fwd[1] * d * math.cos(el), d * math.sin(el)))
            tgt = add(aim, (0.0, 0.0, d * math.tan(math.radians(p["lift"])) * 0.5))
        else:                                                  # low_hero: lens near the ground, looking up
            d = float(shot.get("dist", p["dist_h"] * h)) * push
            ground = float(shot.get("ground", base_z))               # e.g. the deck height for a monster in water
            pos = (aim[0] + fwd[0] * d, aim[1] + fwd[1] * d, ground + p["lens_height"] * h)
            tgt = aim
        lens, fstop, drift = p["lens"], p["fstop"], p["drift"]
    # handheld drift: organic, scaled per size (a drone sways most, a macro almost not at all)
    pos = add(pos, (drift * wave(t, 0.13, 1.0), drift * wave(t, 0.11, 2.0), 0.5 * drift * wave(t, 0.17, 3.0)))
    return tuple(pos), tuple(tgt), lens, fstop
