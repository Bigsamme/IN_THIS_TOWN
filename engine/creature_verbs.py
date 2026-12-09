"""Story verbs for the creature: what it DOES on the narrated word, layered over any monster rig.

A centerpiece entry in plan.json may carry
    "verbs": [{"verb": "move_to", "at": 30.1, "dur": 1.8, "to": [x, y, z]},
              {"verb": "lean_down_to_eye_level", "at": 32.4, "dur": 0.8, "eye_h": 1.7},
              {"verb": "turn_back_and_ignore", "at": 40.0, "dur": 1.2},
              {"verb": "face", "at": 12.0, "dur": 0.6, "target": [x, y, z]},
              {"verb": "point_arm_at", "at": 20.0, "target": [x, y, z]},
              {"verb": "guard_porch_facing_out", "at": 0.0, "yaw": 180.0},
              {"verb": "emerge_from_water", "at": 8.2, "dur": 1.4, "depth": 4.0}]
The rig keeps its own motion (breathing, cloth, the lantern); this module only moves, turns and tilts the
whole piece. pose(entry, t) is a pure function of t, so the camera solver (director world, QA) and the renderer
agree on where the creature is. Lights going out are not a creature pose: they are plan["light_events"]
(light_level()).
"""
from __future__ import annotations

import math

__all__ = ["pose", "light_level", "yaw_to", "eye_point", "lean_for"]

# eye anchor (local x, y=front, z up, metres at scale 1) per rig kind: cinematic/scenekit/kinds/*.py KIND anchors
EYE = {"lantern_ghost": (0.0, 0.37, 3.55)}
LEAN_PITCH = 34.0


def _smooth(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3.0 - 2.0 * u)


def _spring(u: float) -> float:
    """0 -> 1 with a small overshoot (a heavy body settling)."""
    if u <= 0.0:
        return 0.0
    if u >= 1.6:
        return 1.0
    return 1.0 - math.exp(-4.2 * u) * math.cos(5.5 * u)


def _yaw_to(a, b) -> float:
    """Piece yaw that turns its local +y front from a toward b (pieces rotate +y by yaw; characters' yaw 0 faces
    -y instead, so a character yaw is this + 180)."""
    return math.degrees(math.atan2(-(b[0] - a[0]), b[1] - a[1]))


def _near(a: float, b: float) -> float:
    return a + ((b - a + 180.0) % 360.0 - 180.0)


def pose(entry: dict, t: float) -> dict:
    """{"pos": (x, y, z), "yaw": deg, "pitch": deg, "drop": m} of the whole piece at t. pitch tips it forward
    (toward its +y front) about its base; drop lowers it."""
    pos = tuple(entry.get("pos", (0.0, 0.0, 0.0)))
    yaw = float(entry.get("yaw", 0.0))
    pitch, drop = 0.0, 0.0
    h = float(entry.get("h", 4.0))
    for v in sorted(entry.get("verbs", []), key=lambda v: v["at"]):
        at, dur = float(v["at"]), float(v.get("dur", 0.8))
        if t < at:
            break
        u = (t - at) / max(1e-3, dur)
        verb = v["verb"]
        if verb == "move_to":                          # glides there (around shelves: "path" corners), facing travel
            to = tuple(v["to"])
            pts = [pos] + [tuple(q) for q in v.get("path") or []] + [to]
            legs = [math.dist(pts[k][:2], pts[k + 1][:2]) for k in range(len(pts) - 1)]
            L = sum(legs)
            if u >= 1.0 or L < 1e-6:
                pos = to
                continue
            s_ = L * _smooth(u)
            k = 0
            while k < len(legs) - 1 and s_ > legs[k]:
                s_ -= legs[k]
                k += 1
            a, b = pts[k], pts[k + 1]
            w = min(1.0, s_ / max(1e-6, legs[k]))
            new = tuple(a[i] + (b[i] - a[i]) * w for i in range(3))
            if L > 0.3:
                yaw = yaw + (_near(yaw, _yaw_to(a, b)) - yaw) * _smooth(u * 3.0 if k == 0 else 1.0)
            pos = new
        elif verb in ("face", "point_arm_at", "scan_at_register", "reach_over_counter"):
            if v.get("target"):
                yaw = yaw + (_near(yaw, _yaw_to(pos, v["target"])) - yaw) * _smooth(u if verb == "face" else u * 2.0)
        elif verb == "lean_down_to_eye_level":         # tips forward and sinks so its face meets the hero's eyes
            k = _spring(u)
            pitch = float(v.get("pitch", 24.0)) * k
            eye = float(v.get("eye_h", 1.7))
            drop = (float(v["drop"]) if "drop" in v else max(0.0, (h * 0.9 - eye) * 0.45)) * k
        elif verb == "stand_up":                       # back to full height (a lean / crouch released)
            k = _smooth(u)
            pitch, drop = pitch * (1.0 - k), drop * (1.0 - k)
        elif verb == "turn_back_and_ignore":
            yaw = yaw + 180.0 * _smooth(u)
            pitch, drop = pitch * (1.0 - _smooth(u)), drop * (1.0 - _smooth(u))
        elif verb == "guard_porch_facing_out":         # faces out, scanning slowly left and right
            yaw = float(v.get("yaw", yaw)) + 9.0 * math.sin((t - at) * 2.0 * math.pi / 4.5)
        elif verb == "emerge_from_water":              # under the surface until the word, then up
            depth = float(v.get("depth", h))
            drop = drop + depth * (1.0 - _spring(u))
    for v in entry.get("verbs", []):                   # before it emerges it is under the water
        if v["verb"] == "emerge_from_water" and t < float(v["at"]):
            drop = float(v.get("depth", h))
    return {"pos": pos, "yaw": yaw, "pitch": pitch, "drop": drop}


def _eye_local(entry, pitch):
    x, y, z = (c * float(entry.get("scale", 1.0)) for c in EYE.get(entry.get("kind"), (0.0, 0.3, 0.9 * float(entry.get("h", 4.0)))))
    p = math.radians(pitch)
    return x, y * math.cos(p) + z * math.sin(p), -y * math.sin(p) + z * math.cos(p)


def lean_for(entry: dict, eye_h: float, pitch: float = LEAN_PITCH) -> tuple:
    """(forward, drop) for a lean of `pitch` degrees that brings the creature's eyes to eye_h: its face ends
    `forward` metres in front of its base, so a standoff of (gap + forward) keeps the faces `gap` apart."""
    x, y, z = _eye_local(entry, pitch)
    return y, max(0.0, z - eye_h)


def eye_point(entry: dict, t: float) -> tuple:
    """World position of the creature's eyes at t (lean, drop, turn included): what the camera frames."""
    q = pose(entry, t)
    x, y, z = _eye_local(entry, q["pitch"])
    a = math.radians(q["yaw"])
    p = q["pos"]
    return (p[0] + x * math.cos(a) - y * math.sin(a), p[1] + x * math.sin(a) + y * math.cos(a), p[2] + z - q["drop"])


def light_level(events: list[dict], t: float, kind: str = "practical") -> float:
    """Multiplier for the set's practical lights at t from plan["light_events"]: [{"t", "state": "off"|"on",
    "fade", "flicker"}]. Lights stutter for `flicker` seconds before the word, then die over `fade`."""
    level = 1.0
    for e in sorted(events or [], key=lambda e: e["t"]):
        at, fade, fl = float(e["t"]), float(e.get("fade", 0.35)), float(e.get("flicker", 0.9))
        target = 0.0 if e.get("state", "off") == "off" else 1.0
        if t < at - fl:
            break
        if t < at:                                     # the stutter: a seeded on/off pattern, mostly on
            k = int((t - (at - fl)) * 14.0)
            on = ((k * 7919 + 13) % 10) > 2
            level = level if on else level * 0.15
            continue
        level = level + (target - level) * _smooth((t - at) / max(1e-3, fade))
    return level


def light_on_word(events: list[dict], t: float) -> bool:
    """True once the last light event at or before t has finished (for QA: 'dark after the word')."""
    past = [e for e in events or [] if e["t"] <= t]
    return bool(past) and past[-1].get("state", "off") == "off"


yaw_to = _yaw_to
