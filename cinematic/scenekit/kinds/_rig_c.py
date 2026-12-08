"""Builder C's rig toolkit, pure Python (no bpy, no numpy): the checker imports the kinds that use it.

A rig is a set of BONES. Each posed bone is (R, Jr, Jp): a rest-space point p goes to Jp + R (p - Jr), all in
the piece's scale-1 local space (+y front, +z up, origin on the ground under the body). The Blender builders
skin meshes with exactly these transforms, so an anchor computed here is where the rendered feature is.
"""
from __future__ import annotations

import math

I3 = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def v_len(a):
    return math.sqrt(v_dot(a, a))


def v_norm(a):
    n = v_len(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 1.0)


def v_lerp(a, b, u):
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


def m_mul(A, B):
    return tuple(tuple(sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def m_vec(A, v):
    return (A[0][0] * v[0] + A[0][1] * v[1] + A[0][2] * v[2],
            A[1][0] * v[0] + A[1][1] * v[1] + A[1][2] * v[2],
            A[2][0] * v[0] + A[2][1] * v[1] + A[2][2] * v[2])


def m_T(A):
    return tuple(tuple(A[j][i] for j in range(3)) for i in range(3))


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def axis_angle(axis, ang):
    x, y, z = v_norm(axis)
    c, s = math.cos(ang), math.sin(ang)
    C = 1.0 - c
    return ((c + x * x * C, x * y * C - z * s, x * z * C + y * s),
            (y * x * C + z * s, c + y * y * C, y * z * C - x * s),
            (z * x * C - y * s, z * y * C + x * s, c + z * z * C))


def arc(a, b):
    """Shortest rotation taking direction a onto direction b."""
    a, b = v_norm(a), v_norm(b)
    ax = v_cross(a, b)
    s = v_len(ax)
    c = max(-1.0, min(1.0, v_dot(a, b)))
    if s < 1e-9:
        if c > 0:
            return I3
        perp = v_cross(a, (1.0, 0.0, 0.0)) if abs(a[0]) < 0.9 else v_cross(a, (0.0, 1.0, 0.0))
        return axis_angle(perp, math.pi)
    return axis_angle(ax, math.atan2(s, c))


def euler_xyz(x, y, z):
    """Blender XYZ Euler as a matrix (Rz @ Ry @ Rx)."""
    return m_mul(rz(z), m_mul(ry(y), rx(x)))


# ------------------------------------------------------------------------------------------------ bones
def bone(R, Jr, Jp):
    return (R, tuple(Jr), tuple(Jp))


def apply(b, p):
    R, Jr, Jp = b
    return v_add(Jp, m_vec(R, v_sub(p, Jr)))


def child(parent, Jr, Rlocal=I3):
    """A bone hinged at rest joint Jr on `parent`, turned by Rlocal (in the parent's posed frame)."""
    R, _, _ = parent
    return (m_mul(R, Rlocal), tuple(Jr), apply(parent, Jr))


def ik2(A, T, l1, l2, pole):
    """Two-bone IK: root A, target T, lengths, pole direction -> (middle joint, reached end)."""
    d = v_sub(T, A)
    L = v_len(d)
    L = max(abs(l1 - l2) + 1e-3, min(L, (l1 + l2) * 0.999))
    u = v_norm(d)
    end = v_add(A, v_mul(u, L))
    a = (l1 * l1 + L * L - l2 * l2) / (2.0 * l1 * L)
    a = max(-1.0, min(1.0, a))
    h = l1 * math.sqrt(max(0.0, 1.0 - a * a))
    pp = v_sub(pole, v_mul(u, v_dot(pole, u)))
    pn = v_norm(pp) if v_len(pp) > 1e-6 else v_norm(v_cross(u, (1.0, 0.0, 0.0)))
    mid = v_add(A, v_add(v_mul(u, l1 * a), v_mul(pn, h)))
    return mid, end


def limb(parent_R, A_rest, B_rest, A_pose, B_pose):
    """A bone from rest segment A_rest->B_rest to posed A_pose->B_pose, inheriting the parent's twist."""
    rest_dir = m_vec(parent_R, v_sub(B_rest, A_rest))
    R = m_mul(arc(rest_dir, v_sub(B_pose, A_pose)), parent_R)
    return (R, tuple(A_rest), tuple(A_pose))


def to_world(P, v):
    s = P["scale"]
    return v_add(P["loc"], m_vec(P["R"], (v[0] * s[0], v[1] * s[1], v[2] * s[2])))


def env2(key, t, rise=0.3, fall=0.4, hold=0.3, z_in=0.35, z_out=0.6):
    """A 0 -> ~1 -> 0 beat with spring overshoot on the way in and a settle on the way out (spring_ramp
    based, pure function of t): in over rise*dur, held, out over fall*dur. 0 when the key is absent."""
    from ..pieces import spring_ramp
    if not key:
        return 0.0
    at, dur = float(key.get("at", 0.0)), max(1e-3, float(key.get("dur", 1.0)))
    return (spring_ramp({"at": at, "dur": rise * dur}, t, z_in)
            - spring_ramp({"at": at + (rise + hold) * dur, "dur": fall * dur}, t, z_out))
