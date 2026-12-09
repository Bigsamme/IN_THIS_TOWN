"""Procedural acting for R6 rigs, pure Python (no bpy): every layer is a function of the frame, summed per bone.

engine/animator.py turns the result into keys inside Blender; tests run this file directly.

R6 bone axes (measured on the rig, character facing -Y at yaw 0; angles in degrees, local Euler XYZ):
    spine / head (point up):  +x leans / nods FORWARD, +z tilts to the character's RIGHT, +y turns to its LEFT
    arm.* / leg.* (point down): +x swings BACK (-x raises forward), +z swings toward world -X:
                                for arm.R / leg.R that is OUTWARD, for arm.L / leg.L INWARD
    root (at the feet):        tilts the whole body (falls, hip sway)

Layers, in the order they are summed:
    posture     resting shapes (slouched_tired, hands_on_hips, arms_crossed, leaning_in_scheming, cautious_alert),
                blended over 10 frames, with a slow weight shift between the feet on top
    breathing   OFF by default (IDLE_BREATHING): the constant chest / shoulder bob read as fidgety; the
                sub-beat micro-acting (animator.plan_micro_beats) keeps bodies alive instead
    head        conversational micro-motion: nods on stressed words, a tilt on confusing lines, slow shakes on
                negative words, plus gaze (head turn toward a target) with quick eye darts and side-eyes
    actions     run_to, fall_back, point, react_shock, turn_to, pick_up, inspect, drop, fumble: each with an
                opposite anticipation wind-up and a damped overshoot (follow-through) when it stops
    springs     hats, hair and held props trail the head's and body's motion (damped pendulum)
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from engine import animator as AN       # Moon-style snap / settle curves (pure part of the animator)

BONES = ("root", "spine", "head", "arm.L", "arm.R", "leg.L", "leg.R",
         "forearm.L", "forearm.R", "hand.L", "hand.R", "shin.L", "shin.R", "foot.L", "foot.R")
# R15 joints (elbow / wrist / knee / ankle) bend about local X like their parents: negative = forward. An elbow
# flexes with NEGATIVE X on the forearm, a knee with POSITIVE X on the shin. R6 bodies simply ignore them.
LEG_STUDS = (1.0, 1.0)   # hip -> knee, knee -> sole (studs)
STUD_M = 0.392           # metres per stud of the scaled cast (5.1 studs -> 2.0 m)


def knee_drop(thigh_deg: float, shin_deg: float) -> float:
    """How far the hips sink (m) when the thigh swings `thigh_deg` (negative = forward) and the knee flexes
    `shin_deg`: the feet stay on the floor, so the body comes down by what the bent leg lost in height."""
    a = math.radians(thigh_deg)
    b = math.radians(thigh_deg + shin_deg)
    h = LEG_STUDS[0] * math.cos(a) + LEG_STUDS[1] * math.cos(b)
    return max(0.0, (sum(LEG_STUDS) - h) * STUD_M)

# Resting shapes: per-bone local Euler offsets (deg) on top of the idle clip.
POSTURES = {
    "neutral": {},
    "slouched_tired": {"spine": (13, 0, 0), "head": (9, 0, 0), "arm.L": (4, 0, -3), "arm.R": (4, 0, 3)},
    "hands_on_hips": {"spine": (-3, 0, 0), "arm.L": (12, 0, -32), "arm.R": (12, 0, 32), "head": (-3, 0, 0)},
    "arms_crossed": {"spine": (-4, 0, 0), "arm.L": (-30, 0, 20), "arm.R": (-30, 0, -20), "head": (-2, 0, 0),
                     "forearm.L": (-100, 0, 0), "forearm.R": (-96, 0, 0)},
    "leaning_in_scheming": {"spine": (15, 0, -4), "head": (-9, 0, 4), "arm.L": (-22, 0, 10), "arm.R": (-22, 0, -10)},
    "cautious_alert": {"spine": (7, 0, 0), "head": (2, 0, 0), "arm.L": (-24, 0, -12), "arm.R": (-24, 0, 12),
                       "leg.L": (-6, 0, -4), "leg.R": (6, 0, 4), "forearm.L": (-38, 0, 0), "forearm.R": (-38, 0, 0),
                       "shin.L": (10, 0, 0), "shin.R": (10, 0, 0)},
    "deadpan": {"spine": (0, 0, 0), "head": (0, 0, 0)},        # perfectly still upper body; breathing only
}
POSTURE_BLEND_F = 10

NEGATIVE_WORDS = {"no", "not", "never", "nobody", "nothing", "don't", "didn't", "can't", "won't", "isn't",
                  "wasn't", "nope", "none", "neither"}


# ----------------------------------------------------------------------------- curves
def smoothstep(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def damped(t: float, freq: float = 3.2, zeta: float = 0.32) -> float:
    """Step response of an under-damped spring: 0 -> 1 with overshoot, settles. t in seconds since the step."""
    if t <= 0:
        return 0.0
    w = 2 * math.pi * freq
    wd = w * math.sqrt(1 - zeta * zeta)
    return 1 - math.exp(-zeta * w * t) * (math.cos(wd * t) + zeta / math.sqrt(1 - zeta * zeta) * math.sin(wd * t))


def anticipate_move(t: float, start: float, dur: float, windup: float = 0.22, windup_s: float = 0.16,
                    freq: float = 3.0, zeta: float = 0.35) -> float:
    """Weight 0 -> 1 for a move starting at `start` (s): first a small OPPOSITE wind-up (anticipation), then the
    main move eased over `dur`, ending in a damped overshoot (follow-through). Returns a multiplier of the move."""
    a0 = start - windup_s
    if t <= a0:
        return 0.0
    if t < start:                                   # wind-up: ease to -windup
        return -windup * smoothstep((t - a0) / windup_s)
    if t < start + dur:                             # main move from -windup to ~1
        u = smoothstep((t - start) / dur)
        return -windup + (1 + windup) * u
    return 1.0 + _overshoot(t - start - dur, freq, zeta)      # settle: swing past the pose and ring down


def _overshoot(t: float, freq: float, zeta: float, amp: float = 0.14) -> float:
    """Decaying ring after a stop: starts at 0, swings +amp, settles to 0."""
    if t <= 0:
        return 0.0
    w = 2 * math.pi * freq
    return amp * math.exp(-zeta * w * t) * math.sin(w * math.sqrt(1 - zeta * zeta) * t)


def pulse(t: float, at: float, dur: float) -> float:
    """0 -> 1 -> 0 bump (sin), for nods and small accents."""
    if t <= at or t >= at + dur:
        return 0.0
    return math.sin(math.pi * (t - at) / dur)


def wave(t: float, hz: float, phase: float) -> float:
    return math.sin(2 * math.pi * hz * t + phase)


def add3(a, b, k: float = 1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def lerp3(a, b, u):
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


# ----------------------------------------------------------------------------- actions
# Every action is (bone offsets at full weight, duration s). The anticipation/overshoot envelope comes from
# anticipate_move; "hold" actions stay at full weight until `release`, others return to rest after `hold` s.
ACTIONS = {
    "point":       {"pose": {"arm.R": (-84, 0, 6), "spine": (-3, 6, 0), "head": (0, 8, 0)}, "dur": 0.22, "hold": 1.1},
    "react_shock": {"pose": {"spine": (-12, 0, 0), "head": (-14, 0, 0), "arm.L": (-22, 0, -58),
                             "arm.R": (-22, 0, 58), "leg.L": (-4, 0, -6), "leg.R": (4, 0, 6),
                             "forearm.L": (-62, 0, 0), "forearm.R": (-62, 0, 0)},
                    "dur": 0.14, "hold": 0.9, "windup": 0.35, "expression": "shocked"},
    "fall_back":   {"pose": {"root": (-86, 0, 0), "head": (-10, 0, 0), "arm.L": (-120, 0, -40),
                             "arm.R": (-120, 0, 40)}, "dur": 0.45, "hold": None, "windup": 0.3,
                    "expression": "shocked", "state": "knocked_down"},
    "turn_to":     {"pose": {}, "dur": 0.32, "hold": None},               # handled through yaw, head leads
    "pick_up":     {"pose": {"spine": (34, 0, 0), "head": (10, 0, 0), "arm.R": (-58, 0, 4), "forearm.R": (-12, 0, 0),
                             "leg.L": (-34, 0, 0), "leg.R": (-28, 0, 0), "shin.L": (62, 0, 0), "shin.R": (54, 0, 0),
                             "foot.L": (-28, 0, 0), "foot.R": (-26, 0, 0)}, "dur": 0.3,
                    "hold": 0.25, "drop": "auto"},                      # bends the knees, reaches down
    "inspect":     {"pose": {"arm.R": (-40, 0, -14), "forearm.R": (-72, 0, 0), "hand.R": (0, 0, -18),
                             "head": (16, -10, 0), "spine": (4, 0, 0)}, "dur": 0.3,
                    "hold": 1.4},
    "drop":        {"pose": {"arm.R": (-30, 0, 12), "spine": (-4, 0, 0)}, "dur": 0.12, "hold": 0.4},
    "fumble":      {"pose": {"arm.R": (-48, 0, 8), "arm.L": (-44, 0, -8), "spine": (6, 0, 0), "head": (14, 0, 0),
                             "forearm.L": (-42, 0, 0), "forearm.R": (-46, 0, 0)},
                    "dur": 0.12, "hold": 0.9, "jitter": 9.0},
    "flinch":      {"pose": {"spine": (-9, 0, 0), "head": (-12, 0, 0), "arm.L": (-8, 0, -16), "arm.R": (-8, 0, 16)},
                    "dur": 0.1, "hold": 0.7, "windup": 0.2, "expression": "shocked"},   # recoils, face stays clear
    "nod":         {"pose": {"head": (11, 0, 0)}, "dur": 0.12, "hold": 0.05, "windup": 0.1},
    "wave":        {"pose": {"arm.R": (-150, 0, 22), "forearm.R": (-28, 0, 0)}, "dur": 0.25, "hold": 1.0,
                    "jitter": 14.0},
    "reach_shelf": {"pose": {"arm.R": (-96, 0, 6), "forearm.R": (-18, 0, 0), "hand.R": (-10, 0, 0),
                             "spine": (-3, 4, 0), "head": (-6, 0, 0)}, "dur": 0.28, "hold": 0.35,
                    "windup": 0.12},                                    # reaches up and in, face stays to camera
    "big_breath":  {"pose": {"spine": (-7, 0, 0), "head": (-6, 0, 0), "arm.L": (0, 0, -7), "arm.R": (0, 0, 7)},
                    "dur": 0.7, "hold": 0.5, "windup": 0.05},           # a slow heave of the chest, nothing else
    "drink":       {"pose": {"arm.R": (-34, 0, 10), "forearm.R": (-126, 0, 0), "hand.R": (-12, 0, 0),
                             "head": (-16, 0, 0), "spine": (-4, 0, 0)}, "dur": 0.4, "hold": 1.3, "windup": 0.15},
    "hold_item":   {"pose": {"arm.R": (-4, 0, 6), "forearm.R": (-60, 0, 0), "hand.R": (0, 0, 0)}, "dur": 0.25,
                    "hold": 60.0, "windup": 0.08, "exclusive": True},                                    # carries it in front, elbow bent
    "run_to":      {"pose": {"spine": (14, 0, 0), "head": (-6, 0, 0)}, "dur": 0.2, "hold": None, "windup": 0.3},
    "walk_to":     {"pose": {"spine": (4, 0, 0)}, "dur": 0.25, "hold": None, "windup": 0.1},
    "back_to":     {"pose": {"spine": (-6, 0, 0), "head": (-4, 0, 0), "arm.L": (-18, 0, -14), "arm.R": (-18, 0, 14),
                             "forearm.L": (-34, 0, 0), "forearm.R": (-34, 0, 0)},
                    "dur": 0.25, "hold": None, "windup": 0.1},      # backing away, still facing what it fears
    "crouch":      {"pose": {"spine": (24, 0, 0), "head": (-8, 0, 0), "arm.L": (-50, 0, 18), "arm.R": (-50, 0, -18),
                             "forearm.L": (-40, 0, 0), "forearm.R": (-40, 0, 0),
                             "leg.L": (-64, 0, -4), "leg.R": (-58, 0, 4), "shin.L": (104, 0, 0), "shin.R": (98, 0, 0),
                             "foot.L": (-40, 0, 0), "foot.R": (-40, 0, 0)}, "dur": 0.25, "hold": 1.2, "windup": 0.12,
                    "drop": "auto", "expression": "scared"},                 # hides low behind cover, knees bent
    "sit":         {"pose": {"leg.L": (-88, 0, -4), "leg.R": (-88, 0, 4), "shin.L": (88, 0, 0), "shin.R": (88, 0, 0),
                             "spine": (-4, 0, 0), "arm.L": (-24, 0, -8), "arm.R": (-24, 0, 8),
                             "forearm.L": (-30, 0, 0), "forearm.R": (-30, 0, 0)},
                    "dur": 0.3, "hold": 2.0, "windup": 0.08, "drop": "auto"},   # on a bench: hips at seat height
    "throw_bolt":  {"pose": {"arm.R": (-100, 0, -8), "forearm.R": (-6, 0, 0), "hand.R": (-20, 0, 0),
                             "spine": (-6, -18, 0), "head": (-4, 8, 0), "leg.L": (-14, 0, 0), "leg.R": (10, 0, 0)},
                    "dur": 0.12, "hold": 0.5, "windup": 0.45},       # winds back, flings the arm at the target
    "lift_overhead": {"pose": {"arm.L": (-172, 0, -14), "arm.R": (-172, 0, 14), "forearm.L": (-14, 0, 0),
                               "forearm.R": (-14, 0, 0), "spine": (-8, 0, 0), "head": (-12, 0, 0),
                               "leg.L": (-14, 0, -8), "leg.R": (-14, 0, 8), "shin.L": (22, 0, 0), "shin.R": (22, 0, 0)},
                      "dur": 0.35, "hold": 1.5, "windup": 0.2, "drop": "auto",
                      "exclusive": True},         # both arms go straight up whatever the posture (arms crossed...)
    "slam_ground": {"pose": {"spine": (38, 0, 0), "head": (-14, 0, 0), "arm.R": (-74, 0, 8), "forearm.R": (-8, 0, 0),
                             "arm.L": (-30, 0, -20), "leg.L": (-50, 0, -6), "leg.R": (-20, 0, 6),
                             "shin.L": (80, 0, 0), "shin.R": (40, 0, 0)},
                    "dur": 0.14, "hold": 0.8, "windup": 0.3, "drop": "auto"},   # palm flat on the ground
    "laugh":       {"pose": {"spine": (-12, 0, 0), "head": (-18, 0, 0), "arm.L": (-30, 0, -10), "arm.R": (-30, 0, 10),
                             "forearm.L": (-80, 0, 0), "forearm.R": (-80, 0, 0)},
                    "dur": 0.2, "hold": 1.4, "jitter": 6.0, "expression": "happy"},  # hands on belly, head back
    "zapped":      {"pose": {"spine": (-10, 0, 0), "head": (-16, 0, 0), "arm.L": (-40, 0, -80), "arm.R": (-40, 0, 80),
                             "forearm.L": (-20, 0, 0), "forearm.R": (-20, 0, 0), "leg.L": (-6, 0, -12),
                             "leg.R": (6, 0, 12)},
                    "dur": 0.06, "hold": 1.1, "windup": 0.0, "jitter": 22.0, "expression": "shocked"},
    "palm_out":    {"pose": {"arm.R": (-82, 0, 4), "forearm.R": (-34, 0, 0), "hand.R": (40, 0, 0), "head": (6, 0, 0)},
                    "dur": 0.25, "hold": 1.6, "windup": 0.1},       # shows the hand (its tiny power)
    # big verbs with a full wind-up (animator.WINDUP_F: 4 frames)
    "jump":        {"pose": {"arm.L": (-150, 0, -22), "arm.R": (-150, 0, 22), "spine": (-6, 0, 0), "head": (-8, 0, 0),
                             "leg.L": (-26, 0, -4), "leg.R": (-14, 0, 4), "shin.L": (44, 0, 0), "shin.R": (30, 0, 0)},
                    "dur": 0.12, "hold": 0.3, "windup": 0.3, "arc": 0.55, "air": 0.5},   # crouch, spring up, land
    "throw":       {"pose": {"arm.R": (-104, 0, -6), "forearm.R": (-8, 0, 0), "hand.R": (-16, 0, 0),
                             "spine": (-6, -20, 0), "head": (-4, 8, 0), "leg.L": (-14, 0, 0), "leg.R": (10, 0, 0)},
                    "dur": 0.1, "hold": 0.45, "windup": 0.5},
    # sub-beat micro-acting (animator.plan_micro_beats): small, quick, never bigger than the story's beats
    "head_tilt":   {"pose": {"head": (-3, 0, 10), "spine": (0, 0, -2)}, "dur": 0.16, "hold": 0.55, "windup": 0.15},
    "double_take": {"pose": {"head": (-12, 24, 0), "spine": (-5, 6, 0), "arm.L": (-6, 0, -6), "arm.R": (-6, 0, 6)},
                    "dur": 0.07, "hold": 0.6, "windup": 0.0, "twice": 0.42},  # glance, look away, SNAP back
    "weight_shift_hip": {"pose": {"root": (0, 0, 4.5), "spine": (0, 0, -6), "leg.L": (0, 0, -4), "leg.R": (0, 0, -4),
                                  "head": (0, 0, 3)}, "dur": 0.3, "hold": 0.9, "windup": 0.12},
    "glance_to_threat": {"pose": {"spine": (-2, 0, 0)}, "dur": 0.12, "hold": 0.45, "windup": 0.0},  # head via gaze
    "recoil_step": {"pose": {"spine": (-9, 0, 0), "head": (-10, 0, 0), "leg.R": (16, 0, 0), "leg.L": (-4, 0, 0),
                             "arm.L": (-10, 0, -10), "arm.R": (-10, 0, 10)}, "dur": 0.1, "hold": 0.5, "windup": 0.12},
    "cower":       {"pose": {"spine": (28, 0, 0), "head": (18, 0, 0), "arm.L": (-56, 0, 20), "arm.R": (-56, 0, -20),
                             "forearm.L": (-58, 0, 0), "forearm.R": (-58, 0, 0),
                             "leg.L": (-30, 0, 0), "leg.R": (-30, 0, 0), "shin.L": (56, 0, 0), "shin.R": (56, 0, 0),
                             "foot.L": (-26, 0, 0), "foot.R": (-26, 0, 0)}, "dur": 0.2, "hold": 1.2,
                    "drop": "auto",
                    "expression": "scared"},
}
RUN_SPEED = 4.2          # m/s for run_to (R6 scaled to the sets)
WALK_SPEED = 1.5
EYE_H = 1.72             # eye height of the scaled R6 (0.86 x 2.0 m)


@dataclass
class Action:
    verb: str
    start: float                     # seconds
    target: tuple | None = None      # world point (run_to / turn_to / point)
    prop: str | None = None          # prop id for pick_up / inspect / drop / fumble
    release: float | None = None     # seconds; for held actions
    hold: float | None = None        # override
    path: list | None = None         # run_to / walk_to / back_to: corner points before target (routed walk)


@dataclass
class Performance:
    """Everything the director decides for one character; acting.perform() renders it to per-frame values."""
    id: str
    pos: tuple                       # start position (m)
    yaw: float                       # degrees; 0 faces -Y
    postures: list = field(default_factory=list)      # [(t, name)]
    actions: list = field(default_factory=list)       # [Action]
    gaze: list = field(default_factory=list)          # [(t, point | None)]; None = look forward
    words: list = field(default_factory=list)         # [{text, start, end, line}] this character SAYS (lip-sync)
    listen_words: list = field(default_factory=list)  # narration words this character reacts to (nods/tilts)
    confusing: list = field(default_factory=list)     # [(t0, t1)] head-tilt windows (rule lines)
    expressions: list = field(default_factory=list)   # [(t, name)]
    seed: int = 0
    energy: float = 1.0              # scales micro-motion (deadpan characters ~0.3)
    blinks: bool = True              # False: never blinks (an unsettling stare)
    visible: list = field(default_factory=list)     # [(t0, t1)] on screen only inside these; empty = always


def _posture_at(p: Performance, t: float, fps: int) -> dict:
    if not p.postures:
        return {}
    cur, prev, t_switch = p.postures[0][1], p.postures[0][1], -1e9
    for at, name in p.postures:
        if at <= t:
            prev, cur, t_switch = cur, name, at
    u = smoothstep((t - t_switch) * fps / POSTURE_BLEND_F)
    a, b = POSTURES.get(prev, {}), POSTURES.get(cur, {})
    out = {}
    for bone in set(a) | set(b):
        out[bone] = lerp3(a.get(bone, (0, 0, 0)), b.get(bone, (0, 0, 0)), u)
    return out


def _trajectory(p: Performance):
    """Root path: segments from run_to / walk_to / back_to (each along its routed corner points), warp_to and
    turn_to. A move that a later move or warp interrupts ends where the body actually is at that moment, so the
    run cycle never plays on a body that has stopped (no treadmill)."""
    acts = sorted(p.actions, key=lambda a: a.start)
    starts = [a.start for a in acts if (a.verb in ("run_to", "walk_to", "back_to", "warp_to") and a.target)
              or (a.verb == "carried" and a.path)]
    segs, pos, yaw = [], tuple(p.pos), p.yaw
    for a in acts:
        if a.verb in ("run_to", "walk_to", "back_to") and a.target:
            pts = [pos] + [(q[0], q[1], pos[2]) for q in (a.path or [])] + [(a.target[0], a.target[1], pos[2])]
            pts = [q for k, q in enumerate(pts) if k == 0 or math.dist(q[:2], pts[k - 1][:2]) > 1e-3]
            if len(pts) < 2:
                continue
            L = sum(math.dist(pts[k][:2], pts[k + 1][:2]) for k in range(len(pts) - 1))
            speed = RUN_SPEED if a.verb == "run_to" else WALK_SPEED * (0.7 if a.verb == "back_to" else 1.0)
            dur = max(0.3, L / speed)
            nxt = next((s for s in starts if s > a.start + 1e-6), None)
            t1 = a.start + dur
            seg = {"t0": a.start, "t1": t1, "p0": pos, "p1": pts[-1], "pts": pts, "len": L,
                   "kind": "run" if a.verb == "run_to" else "walk", "back": a.verb == "back_to", "yaw0": yaw}
            if nxt is not None and nxt < t1:                  # cut short: ends where it got to
                seg["t1"] = max(a.start + 1e-3, nxt)
                seg["len"] = L * (seg["t1"] - a.start) / dur
                seg["p1"] = _along(pts, seg["len"])
                seg["cut"] = True
            last = _leg_dir(pts, seg["len"])
            new_yaw = math.degrees(math.atan2(last[0], -last[1]))   # yaw 0 faces -Y
            if seg["back"]:                                   # walks backwards: keeps facing away from the target
                new_yaw += 180.0
            seg["yaw1"] = _near_angle(yaw, new_yaw)
            segs.append(seg)
            pos, yaw = seg["p1"], seg["yaw1"]
        elif a.verb == "carried" and a.path:              # lifted / thrown / riding something: keyed root
            keys = [(float(k[0]), (float(k[1]), float(k[2]), float(k[3]))) for k in a.path]
            keys = [(a.start, pos)] + [k for k in keys if k[0] > a.start]
            new_yaw = a.hold if a.hold is not None else yaw
            segs.append({"t0": a.start, "t1": keys[-1][0], "p0": pos, "p1": keys[-1][1], "keys": keys,
                         "yaw0": yaw, "yaw1": _near_angle(yaw, new_yaw), "kind": "keyed"})
            pos, yaw = keys[-1][1], _near_angle(yaw, new_yaw)
        elif a.verb == "warp_to" and a.target:            # placed there under a cut (time has passed)
            new_yaw = a.hold if a.hold is not None else yaw
            segs.append({"t0": a.start, "t1": a.start + 1e-3, "p0": pos, "p1": (a.target[0], a.target[1], pos[2]),
                         "yaw0": new_yaw, "yaw1": new_yaw, "kind": "warp"})
            pos, yaw = (a.target[0], a.target[1], pos[2]), new_yaw
        elif a.verb == "turn_to" and a.target:
            new_yaw = math.degrees(math.atan2(a.target[0] - pos[0], -(a.target[1] - pos[1])))
            segs.append({"t0": a.start, "t1": a.start + ACTIONS["turn_to"]["dur"], "p0": pos, "p1": pos,
                         "yaw0": yaw, "yaw1": _near_angle(yaw, new_yaw), "kind": "turn"})
            yaw = _near_angle(yaw, new_yaw)
    return segs


def _along(pts, s):
    """Point at arc length s on the polyline pts (clamped to its ends)."""
    if s <= 0:
        return tuple(pts[0])
    for k in range(len(pts) - 1):
        L = math.dist(pts[k][:2], pts[k + 1][:2])
        if s <= L and L > 1e-9:
            return lerp3(pts[k], pts[k + 1], s / L)
        s -= L
    return tuple(pts[-1])


def _leg_dir(pts, s):
    """Unit travel direction (x, y) of the leg at arc length s."""
    for k in range(len(pts) - 1):
        L = math.dist(pts[k][:2], pts[k + 1][:2])
        if (s <= L + 1e-6 or k == len(pts) - 2) and L > 1e-9:
            return ((pts[k + 1][0] - pts[k][0]) / L, (pts[k + 1][1] - pts[k][1]) / L)
        s -= L
    return (0.0, -1.0)


def _near_angle(a: float, b: float) -> float:
    return a + ((b - a + 180) % 360 - 180)


def root_at(p: Performance, t: float, segs=None) -> tuple:
    """(x, y, z, yaw) of the character root at t, with anticipation on starts and overshoot on stops. Moves
    follow their routed corner points; the body turns into each new leg as it reaches the corner."""
    pos, yaw = tuple(p.pos), p.yaw
    for s in (segs if segs is not None else _trajectory(p)):
        if t < s["t0"] - 0.2:
            break
        if s["kind"] == "warp":
            if t >= s["t0"]:
                pos, yaw = s["p1"], s["yaw1"]
            continue
        if s["kind"] == "keyed":
            if t < s["t0"]:
                continue
            keys = s["keys"]
            pos = keys[-1][1]
            for (ta, pa), (tb, pb) in zip(keys, keys[1:]):
                if ta <= t < tb:
                    pos = lerp3(pa, pb, smoothstep((t - ta) / max(1e-3, tb - ta)))
                    break
            yaw = s["yaw0"] + (s["yaw1"] - s["yaw0"]) * smoothstep((t - s["t0"]) / max(0.1, s["t1"] - s["t0"]))
            continue
        if s["kind"] == "turn":                           # counter-turn wind-up, snap round, settle
            delta = s["yaw1"] - s["yaw0"]
            wind = min(0.12, 6.0 / max(1.0, abs(delta)))
            yaw_w = AN.snap_envelope(t, s["t0"], max(0.1, s["t1"] - s["t0"]), windup=wind,
                                     windup_f=AN.windup_frames("turn_to"), overshoot=0.06)
            yaw = s["yaw0"] + delta * yaw_w
            continue
        if t < s["t0"] and math.dist(pos[:2], s["p0"][:2]) > 0.05:
            continue                                      # still finishing the move before: no early snap to its end
        dur = max(1e-3, s["t1"] - s["t0"])
        full = s["len"] / max(1e-6, (s["t1"] - s["t0"])) * dur
        if s["kind"] == "run":
            w = anticipate_move(t, s["t0"], dur, windup=0.04, windup_s=0.14)
            u = min(1.0, max(0.0, w))
            if t > s["t1"] and not s.get("cut"):
                u = 1.0 + _overshoot(t - s["t1"], 2.4, 0.45, amp=0.035)   # skid a little past the mark
        else:                                             # walk: even pace, eased in and out, no skid
            v = min(1.0, max(0.0, (t - s["t0"]) / dur))
            u = 0.5 - 0.5 * math.cos(math.pi * v) if v < 1.0 else 1.0
        arc = full * u
        if u > 1.0:                                       # skid continues along the last leg
            d = _leg_dir(s["pts"], s["len"])
            end = _along(s["pts"], s["len"])
            pos = (end[0] + d[0] * (arc - s["len"]), end[1] + d[1] * (arc - s["len"]), end[2])
        else:
            pos = _along(s["pts"], min(arc, s["len"]))
        if t >= s["t1"] and (s.get("cut") or t > s["t1"] + 0.6):
            pos = s["p1"]
        d = _leg_dir(s["pts"], min(max(arc, 0.0) + 0.25, s["len"]))
        leg_yaw = math.degrees(math.atan2(d[0], -d[1])) + (180.0 if s["back"] else 0.0)
        yaw_w = smoothstep((t - s["t0"] + 0.05) / max(0.1, min(0.45, dur * 0.35)))
        target = _near_angle(s["yaw0"], leg_yaw)
        yaw = s["yaw0"] + (target - s["yaw0"]) * yaw_w
        if t > s["t1"]:
            yaw = s["yaw1"]
    return (pos[0], pos[1], pos[2], yaw)


def face_yaw(p: Performance, t: float) -> float:
    """Where the FACE points (root yaw + the head/spine share of the gaze turn): cameras frame this, so a
    character looking at someone is still filmed from the front, not in profile."""
    root = root_at(p, t)
    tgt = _gaze_target(p, t)
    if tgt is None:
        return root[3]
    want = math.degrees(math.atan2(tgt[0] - root[0], -(tgt[1] - root[1]))) - root[3]
    want = (want + 180) % 360 - 180
    return root[3] + max(-70.0, min(70.0, want)) * 0.93


def locomotion_at(p: Performance, t: float, segs=None) -> str:
    """Which body clip should play: 'sprint' while the root is actually travelling at a run, 'walk' while it
    travels at a walk, else 'idle'. Gated on real root speed, so a cycle never plays in place (treadmill)."""
    segs = segs if segs is not None else _trajectory(p)
    for s in segs:
        if s["kind"] in ("run", "walk") and s["t0"] <= t < s["t1"]:
            a, b = root_at(p, t - 0.04, segs), root_at(p, t + 0.04, segs)
            speed = math.dist(a[:2], b[:2]) / 0.08
            if speed < 0.25:
                return "idle"
            return "sprint" if s["kind"] == "run" and speed > 1.6 else "walk"
    return "idle"


def drop_at(p: Performance, t: float) -> float:
    """How far the body has sunk at t (crouching, picking up): the camera aims at the face where it is."""
    return _action_offsets(p, t, 0.0)[0].get("_drop", 0.0)


def _action_offsets(p: Performance, t: float, rng_phase: float) -> tuple[dict, str | None, list]:
    out: dict = {}
    expr, states = None, []
    for a in p.actions:
        spec = ACTIONS.get(a.verb)
        if not spec or a.verb == "turn_to":
            continue
        dur = spec["dur"]
        hold = a.hold if a.hold is not None else spec["hold"]
        if a.verb in ("run_to", "walk_to", "back_to"):
            segs = [s for s in _trajectory(p) if s["kind"] in ("run", "walk") and abs(s["t0"] - a.start) < 1e-6]
            hold = (segs[0]["t1"] - a.start) if segs else 1.0
        mag = max((abs(v) for r in spec["pose"].values() for v in r), default=0.0)
        dur = AN.snap_dur(dur, mag + spec.get("jitter", 0.0), spec.get("windup", 0.22))
        w = AN.snap_envelope(t, a.start, dur, windup=spec.get("windup", 0.22), windup_f=AN.windup_frames(a.verb))
        if spec.get("twice"):                             # double take: a half look first, back, then the snap
            first = 0.45 * AN.snap_envelope(t, a.start, dur, windup=0.0) * AN.release_envelope(t - a.start - 0.14,
                                                                                               0.12, 0.0)
            w = first + AN.snap_envelope(t, a.start + spec["twice"], dur, windup=0.12, windup_f=3.0)
            a_start = a.start + spec["twice"]
        else:
            a_start = a.start
        if hold is not None:
            end = a.release if a.release is not None else a_start + dur + hold
            if t > end:                                   # let go: eased out, a small settle past rest
                w = AN.release_envelope(t - end, 0.22)
        if abs(w) < 1e-4:
            continue
        jit = spec.get("jitter", 0.0)
        for bone, rot in spec["pose"].items():
            r = rot
            if jit and w > 0.5:                           # fumbling hands / waving: quick small oscillation
                r = add3(rot, (jit * wave(t, 5.5, rng_phase), 0, jit * 0.6 * wave(t, 4.1, rng_phase + 1)))
            out[bone] = add3(out.get(bone, (0, 0, 0)), r, w)
        if spec.get("exclusive"):                         # this arm pose replaces the posture's, not adds to it
            for bone in spec["pose"]:
                out.setdefault("_excl", {})[bone] = max(out.get("_excl", {}).get(bone, 0.0),
                                                        max(0.0, min(1.0, w)))
        if spec.get("drop"):
            drop = spec["drop"]
            if drop == "auto":                            # the bent legs decide how low the body goes
                pz = spec["pose"]
                drop = sum(knee_drop(pz.get("leg." + sd, (0,))[0], pz.get("shin." + sd, (0,))[0])
                           for sd in ("L", "R")) / 2.0
            out["_drop"] = out.get("_drop", 0.0) + drop * max(0.0, min(1.0, w))
        if spec.get("arc"):                               # jump: crouch on the wind-up, parabola, land soft
            ws = AN.windup_frames(a.verb) / AN.FPS_REF
            air = spec.get("air", 0.5)
            crouch = 0.0
            if a.start - ws * 2 <= t < a.start:
                crouch = 0.16 * AN.ease_in_out((t - (a.start - ws * 2)) / (ws * 2))
            lift = 0.0
            if a.start <= t < a.start + air:
                u = (t - a.start) / air
                lift = spec["arc"] * 4 * u * (1 - u)
            elif t >= a.start + air:                      # landing squash, settles
                crouch = 0.12 * AN.release_envelope(t - a.start - air, 0.18, 0.0)
            out["_drop"] = out.get("_drop", 0.0) + crouch - lift
        if w > 0.5 and spec.get("expression"):
            expr = spec["expression"]
        if w > 0.9 and spec.get("state"):
            states.append(spec["state"])
    return out, expr, states


def _gaze_target(p: Performance, t: float):
    cur = None
    for at, tgt in p.gaze:
        if at <= t:
            cur = tgt
    return cur


def _gaze_switch(p: Performance, t: float):
    """(previous target, current target, seconds since the switch) of the gaze track at t."""
    prev, cur, t_sw = None, None, -1e9
    for at, tgt in sorted(p.gaze, key=lambda g: g[0]):
        if at <= t:
            prev, cur, t_sw = cur, tgt, at
    return prev, cur, t - t_sw


GAZE_SNAP_S = 0.13          # a head turn to a new target: ~4 frames, eased out, small overshoot


def _gaze_turn(p: Performance, tgt, root) -> tuple[float, float, float]:
    """(head turn deg, want deg, pitch deg) toward a target (or straight ahead for None)."""
    if tgt is None:
        return 0.0, 0.0, 0.0
    dx, dy = tgt[0] - root[0], tgt[1] - root[1]
    want = math.degrees(math.atan2(dx, -dy)) - root[3]
    want = (want + 180) % 360 - 180
    turn = max(-70.0, min(70.0, want))
    pitch = math.degrees(math.atan2((tgt[2] if len(tgt) > 2 else root[2] + EYE_H) - (root[2] + EYE_H),
                                    max(0.3, math.hypot(dx, dy))))
    return turn, want, pitch


def _head_offsets(p: Performance, t: float, root: tuple, rng: random.Random) -> tuple[dict, tuple]:
    """Head micro-motion + gaze. Returns (bone offsets, eye offset (dx, dy) in head-decal units)."""
    e = p.energy
    head = [0.0, 0.0, 0.0]
    spine = [0.0, 0.0, 0.0]
    # gaze: head turns (+y = character's left) toward the target, capped; the spine takes a little of it
    prev_t, tgt, since = _gaze_switch(p, t)
    eye = [0.0, 0.0]
    if tgt is not None or prev_t is not None:
        # eyes lead (they jump at once), the head snaps after them: eased out with a small overshoot
        t1, w1, p1 = _gaze_turn(p, tgt, root)
        t0_, _w0, p0 = _gaze_turn(p, prev_t, root)
        k = AN.snap_envelope(since, 0.0, GAZE_SNAP_S, windup=0.0, overshoot=0.08)
        turn = t0_ + (t1 - t0_) * k                # yaw is CCW-positive = toward the character's LEFT = bone +y
        pitch = p0 + (p1 - p0) * k
        head[1] += turn * 0.75
        spine[1] += turn * 0.18
        eye[0] = max(-1.0, min(1.0, (w1 - turn * 0.93) / 25.0))     # eyes cover what the head doesn't (yet)
        head[0] += max(-25.0, min(25.0, -pitch * 0.6))
    # eye darts: brief saccades away and back every 1.8-3.4 s (deterministic per character)
    k = int(t / 2.6)
    for j in (k - 1, k):
        r = random.Random(f"{p.seed}:dart:{j}")
        at = j * 2.6 + r.uniform(0.2, 1.6)
        if at <= t < at + 0.32:
            side = r.choice((-1, 1))
            eye[0] += side * 0.55 * (1 if t < at + 0.26 else smoothstep((at + 0.32 - t) / 0.06))
            eye[1] += r.uniform(-0.15, 0.25)
    # conversational nods on stressed (long) words, slow shakes on negatives
    for w in p.words + p.listen_words:
        word = w["text"].lower().strip(".,!?\"'")
        dur = w["end"] - w["start"]
        if word in NEGATIVE_WORDS:
            if w["start"] - 0.05 <= t <= w["start"] + 1.1:
                head[1] += 9.0 * e * wave(t - w["start"], 1.6, 0) * (1 - (t - w["start"]) / 1.2)
        elif dur > 0.32 and w in p.words:
            head[0] += 7.0 * e * pulse(t, w["start"], 0.28)
        elif dur > 0.36:
            head[0] += 3.5 * e * pulse(t, w["end"] - 0.05, 0.3)      # listeners nod at the end of a point
    # head tilt on confusing lines (the rule), eased in and out
    for t0, t1 in p.confusing:
        if t0 - 0.3 <= t <= t1 + 0.5:
            u = smoothstep((t - t0 + 0.3) / 0.5) * (1 - smoothstep((t - t1) / 0.5))
            head[2] += 9.0 * e * u
            head[0] += -3.0 * e * u
    # idle micro-motion (off unless IDLE_SWAY)
    if IDLE_SWAY:
        head[0] += 1.2 * e * wave(t, 0.21, p.seed * 0.7)
        head[1] += 1.6 * e * wave(t, 0.13, p.seed * 1.3)
    return {"head": tuple(head), "spine": tuple(spine)}, (eye[0], eye[1])


IDLE_BREATHING = False   # the user's call: no constant idle breathing motion


def _breathing(p: Performance, t: float) -> dict:
    if not IDLE_BREATHING:
        return {}
    b = wave(t, 0.27, p.seed * 0.9)
    return {"spine": (0.9 * b, 0, 0), "head": (-0.5 * b, 0, 0), "arm.L": (0, 0, -0.7 * b), "arm.R": (0, 0, 0.7 * b)}


IDLE_SWAY = False        # the user's call: no idle hip sway / head drift (bodies hold still between actions)


def _weight_shift(p: Performance, t: float) -> dict:
    """Slow transfer of weight between the feet: hips sway, spine counter-leans, the loaded leg straightens."""
    if not IDLE_SWAY:
        return {}
    s = wave(t, 0.16, p.seed * 2.1) * p.energy
    return {"root": (0, 0, 1.6 * s), "spine": (0, 0, -2.0 * s), "leg.L": (0, 0, -1.4 * s), "leg.R": (0, 0, -1.4 * s)}


NO_BLINK = {"happy", "bored", "smug", "shocked", "blink"}   # closed, lidded or wide-staring eyes don't blink


def blink_frames(seed: int, expressions: list, fps: int) -> list[bool]:
    """Per-frame blink flags: a ~0.1 s blink every 2.4-5 s (seeded, so every render matches), never while the
    eyes are already closed / lidded or staring in shock, and never across an expression change."""
    rng = random.Random(seed * 7919 + 17)
    n = len(expressions)
    out = [False] * n
    width = max(2, round(0.1 * fps))
    t = rng.uniform(0.8, 2.6)
    while True:
        f = int(t * fps)
        if f + width >= n:
            break
        window = expressions[f:f + width + 1]
        if all(e == window[0] for e in window) and window[0] not in NO_BLINK:
            for k in range(f, f + width):
                out[k] = True
        t += rng.uniform(2.4, 5.0)
    return out


def perform(p: Performance, fps: int, n_frames: int) -> dict:
    """Per-frame values for one character:
        {"root": [(x, y, z, yaw)], "bones": {bone: [(x, y, z)]}, "eyes": [(dx, dy)], "expression": [name|None],
         "clip": [name], "states": [[...]]}"""
    rng = random.Random(p.seed)
    phase = rng.uniform(0, 6.28)
    out = {"root": [], "bones": {b: [] for b in BONES}, "eyes": [], "expression": [], "clip": [], "states": []}
    expr_track = sorted(p.expressions)
    segs = _trajectory(p)
    for f in range(n_frames):
        t = f / fps
        root = root_at(p, t, segs)
        posture = _posture_at(p, t, fps)
        layers = [posture, _breathing(p, t), _weight_shift(p, t)]
        head, eye = _head_offsets(p, t, root, rng)
        act, act_expr, states = _action_offsets(p, t, phase)
        for bone, w in act.pop("_excl", {}).items():           # an exclusive pose (carrying) owns that arm
            if bone in posture:
                posture = dict(posture)
                posture[bone] = tuple(v * (1.0 - w) for v in posture[bone])
                layers[0] = posture
        if act.get("_drop"):                                   # crouching: the whole body sinks
            root = (root[0], root[1], root[2] - act.pop("_drop"), root[3])
        layers += [head, act]
        for bone in BONES:
            v = (0.0, 0.0, 0.0)
            for L in layers:
                if bone in L:
                    v = add3(v, L[bone])
            out["bones"][bone].append(v)
        expr = None
        for at, name in expr_track:
            if at <= t:
                expr = name
        out["root"].append(root)
        out["eyes"].append(eye)
        out["expression"].append(act_expr or expr)
        out["clip"].append(locomotion_at(p, t, segs))
        out["states"].append(states)
    out["blink"] = (blink_frames(p.seed, [e or "neutral" for e in out["expression"]], fps) if p.blinks
                    else [False] * len(out["expression"]))
    return out


# ----------------------------------------------------------------------------- secondary motion (springs)
def spring_follow(drive: list[float], fps: int, freq: float = 2.2, zeta: float = 0.28, gain: float = 1.0) -> list[float]:
    """A damped pendulum driven by the ACCELERATION of `drive` (one value per frame): returns its lag angle per
    frame. Hats, hair, capes and held props hang off the head/hand, so they swing opposite to sudden starts and
    stops and ring down afterwards."""
    w, out, x, v = 2 * math.pi * freq, [], 0.0, 0.0
    dt = 1.0 / fps
    prev_vel = 0.0
    for i in range(len(drive)):
        vel = (drive[i] - drive[i - 1]) * fps if i else 0.0
        acc = (vel - prev_vel) * fps if i > 1 else 0.0
        prev_vel = vel
        a = -w * w * x - 2 * zeta * w * v - gain * acc
        for _ in range(4):                                       # sub-steps: stable at 24-30 fps
            v += a * dt / 4
            x += v * dt / 4
            a = -w * w * x - 2 * zeta * w * v - gain * acc
        out.append(x)
    return out


def accessory_swing(perf: dict, fps: int, gain_deg: float = 6.0) -> list[tuple]:
    """Per-frame (x, y, z) degrees for a head accessory, from root travel (forward/back) and head turns."""
    root = perf["root"]
    yaw = [r[3] for r in root]
    fwd = []                                  # distance travelled along the facing direction
    acc_d = 0.0
    for i, r in enumerate(root):
        if i:
            dx, dy = r[0] - root[i - 1][0], r[1] - root[i - 1][1]
            a = math.radians(r[3])
            acc_d += -(dx * math.sin(a) - dy * math.cos(a))       # facing vector is (sin(yaw), -cos(yaw))
        fwd.append(acc_d)
    head_x = [b[0] for b in perf["bones"]["head"]]
    head_y = [b[1] for b in perf["bones"]["head"]]
    pitch = spring_follow(fwd, fps, gain=gain_deg * 0.05)
    pitch2 = spring_follow([math.radians(h) for h in head_x], fps, gain=0.5)
    roll = spring_follow([math.radians(h) for h in head_y] , fps, gain=0.45)
    turn = spring_follow([math.radians(y) for y in yaw], fps, gain=0.35)
    return [(math.degrees(pitch[i] * 7 + pitch2[i]), 0.0, math.degrees(roll[i] + turn[i]))
            for i in range(len(root))]


def euler_to_quat(e_deg: tuple) -> tuple:
    """XYZ Euler (deg) -> quaternion (w, x, y, z), matching Blender's 'XYZ' order."""
    x, y, z = (math.radians(a) / 2 for a in e_deg)
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    return (cx * cy * cz + sx * sy * sz, sx * cy * cz - cx * sy * sz,
            cx * sy * cz + sx * cy * sz, cx * cy * sz - sx * sy * cz)
