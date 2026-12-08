"""Pure-Python helpers shared by the builder, the renderer and the checker (no bpy here)."""
from __future__ import annotations

import math


def hex_rgb(h: str) -> tuple[float, float, float]:
    """sRGB hex -> linear RGB (Blender colour sockets are linear)."""
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def rgba(h: str, a: float = 1.0):
    return (*hex_rgb(h), a)


def smooth(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def lerp(a, b, u):
    if isinstance(a, (int, float)):
        return a + (b - a) * u
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def mul(a, s):
    return tuple(x * s for x in a)


def length(a):
    return math.sqrt(sum(x * x for x in a))


def norm(a):
    n = length(a) or 1.0
    return tuple(x / n for x in a)


def rot_z(v, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2])


def wave(t: float, freq: float, phase: float = 0.0) -> float:
    """Slow organic motion (sway, breathing, handheld drift): a sum of detuned sines in -1..1."""
    return (0.6 * math.sin(2 * math.pi * freq * t + phase)
            + 0.3 * math.sin(2 * math.pi * freq * 1.618 * t + phase * 1.7 + 0.8)
            + 0.1 * math.sin(2 * math.pi * freq * 2.71 * t + phase * 2.3 + 2.1))


class Spring1D:
    """Damped spring for follow-through and overshoot (a tendril whip, a body settling after it rises)."""

    def __init__(self, stiffness: float = 110.0, damping: float = 12.0):
        self.k, self.c = stiffness, damping
        self.pos, self.vel, self.last_target = 0.0, 0.0, None

    def reset(self, value: float = 0.0):
        self.pos, self.vel, self.last_target = value, 0.0, value

    def step(self, target: float, dt: float) -> float:
        if self.last_target is None or dt <= 0.0 or dt > 0.25:
            self.reset(target)
            return self.pos
        steps = max(1, int(math.ceil(dt / 0.01)))      # semi-implicit Euler substeps: stable at 24 fps
        h = dt / steps
        for _ in range(steps):
            acc = -self.k * (self.pos - target) - self.c * self.vel
            self.vel += acc * h
            self.pos += self.vel * h
        self.last_target = target
        return self.pos


# ---------------------------------------------------------------------------------------------- cast figures
# A blocky R6 stand-in (scenekit/cast.py builds it in Blender). Its size lives here so the checker can keep
# cameras out of it without bpy. 1 stud = FIG_STUD m: legs 2, torso 2, head 1.2 studs -> 2.04 m tall.
FIG_STUD = 0.392
FIG_HALF = (2.0 * FIG_STUD, 0.5 * FIG_STUD)            # half width across the arms, half depth
FIG_H = 5.2 * FIG_STUD


def figure_box(pos, yaw):
    """World AABB of a cast figure standing at pos facing yaw (deg)."""
    hx, hy = FIG_HALF
    pts = [rot_z((sx * hx, sy * hy, 0.0), yaw) for sx in (-1, 1) for sy in (-1, 1)]
    return ([pos[0] + min(p[0] for p in pts), pos[1] + min(p[1] for p in pts), pos[2]],
            [pos[0] + max(p[0] for p in pts), pos[1] + max(p[1] for p in pts), pos[2] + FIG_H])
