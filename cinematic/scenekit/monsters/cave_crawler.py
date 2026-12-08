"""The cave crawler (Blender side): a giant armoured many-legged crawler that bursts out of a broken pit.

Body: a soft ribbed underbody (a tube along the rig's spine, pale and veined) under thirteen overlapping
dorsal tergites (wide armour domes with a raised keel, a worn amber rim and a faint glowing seam), a second
layer of narrower ridge plates riding on their joints, and paired pleural spikes down both flanks. Twelve
legs (three tapered segments each, with knobbed joints, knee spurs and hooked claws) driven by the rig's IK
and gait. Head: a flattened armoured shield with a crest and brow horns, a cluster of eight glowing eyes
(two big domed ones and six beads - the macro target), two hooked mandibles on hinges that spread when it
rears, small palps, and two long antennae that whip with lag. Tail: a pair of long cerci. Lights: a cold rim
only once the body is out, an amber eye light. Ground: the pit, heaved slabs, cracks, dust and flung rubble
at the emergence, dust at the scuttle and the slam when it comes down from rearing; on water, foam and spray.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from .. import pieces
from ..centerpiece import HeroPiece, _Solid, _link, _solid_obj
from ..common import wave
from ..kinds import cave_crawler as RIG
from . import _b_fx as FX

CR = RIG.CR

HEAD = [
    ("u", (0.0, 0.05, 0.0), (0.7, 0.55, 0.32), 0.0),            # head shield
    ("u", (0.0, -0.25, 0.12), (0.62, 0.4, 0.3), 0.25),          # neck collar
    ("u", (0.0, 0.1, 0.25), (0.18, 0.5, 0.16), 0.15),           # crest keel
    ("u", (0.38, 0.3, 0.2), (0.14, 0.18, 0.2), 0.1),            # brow horns
    ("u", (-0.38, 0.3, 0.2), (0.14, 0.18, 0.2), 0.1),
    ("u", (0.0, 0.4, -0.12), (0.45, 0.25, 0.2), 0.2),           # face / clypeus
]
EYES = [(0.17, 0.5, 0.15, 0.14), (-0.17, 0.5, 0.15, 0.14),       # the two big domed eyes
        (0.36, 0.42, 0.08, 0.075), (-0.36, 0.42, 0.08, 0.075), (0.07, 0.58, 0.0, 0.065), (-0.07, 0.58, 0.0, 0.065),
        (0.3, 0.34, 0.27, 0.06), (-0.3, 0.34, 0.27, 0.06)]


def _dome_bm(n_a=18, n_y=5, a_max=100.0, thick=0.08, keel=0.12):
    """Tergite template: x across, y along toward the tail, z dorsal; unit half-width."""
    bm = bmesh.new()
    eattr = bm.verts.layers.float.new("edge")
    vs = {}
    for side in (0, 1):
        for i in range(n_y + 1):
            y = i / n_y
            for j in range(n_a + 1):
                a = math.radians(-a_max + 2 * a_max * j / n_a)
                r = 1.0 + 0.12 * y ** 1.5 - (thick if side else 0.0)
                k = keel * max(0.0, 1.0 - abs(a) / math.radians(16.0)) * (1 - side) * (0.6 + 0.4 * math.sin(math.pi * y))
                lip = 0.06 * (1.0 if j in (0, n_a) else 0.0)
                v = bm.verts.new(((r + k) * math.sin(a) * 1.05, y, (r + k) * math.cos(a) * 0.62 - lip))
                bord = max(abs(a) / math.radians(a_max), abs(y - 0.5) * 2.0) ** 3
                v[eattr] = 0.04 if (abs(a) < math.radians(4) and not side and 0.2 < y < 0.8) else max(0.3, min(1.0, bord + 0.2))
                vs[(side, i, j)] = v
    for i in range(n_y):
        for j in range(n_a):
            bm.faces.new((vs[(0, i, j)], vs[(0, i, j + 1)], vs[(0, i + 1, j + 1)], vs[(0, i + 1, j)]))
            bm.faces.new((vs[(1, i + 1, j)], vs[(1, i + 1, j + 1)], vs[(1, i, j + 1)], vs[(1, i, j)]))
    for i in range(n_y):
        for j in (0, n_a):
            q = (vs[(0, i, j)], vs[(0, i + 1, j)], vs[(1, i + 1, j)], vs[(1, i, j)])
            bm.faces.new(q if j == 0 else q[::-1])
    for i in (0, n_y):
        for j in range(n_a):
            q = (vs[(0, i, j)], vs[(1, i, j)], vs[(1, i, j + 1)], vs[(0, i, j + 1)])
            bm.faces.new(q if i == 0 else q[::-1])
    bm.verts.index_update()
    return bm, [v[eattr] for v in bm.verts]


def _spike_bm(rake=0.6, length=1.0, r=0.16, sides=7):
    """A raked spike along +z from a base ring at the origin (x across, y along, z out)."""
    bm = bmesh.new()
    eattr = bm.verts.layers.float.new("edge")
    ring = []
    for q in range(sides):
        a = 2 * math.pi * q / sides
        v = bm.verts.new((r * math.cos(a), r * math.sin(a), -0.05))
        v[eattr] = 0.6
        ring.append(v)
    mid = []
    for q in range(sides):
        a = 2 * math.pi * q / sides
        v = bm.verts.new((0.55 * r * math.cos(a), 0.55 * r * math.sin(a) + rake * 0.35 * length, 0.5 * length))
        v[eattr] = 0.8
        mid.append(v)
    tip = bm.verts.new((0.0, rake * length, length))
    tip[eattr] = 1.0
    for q in range(sides):
        bm.faces.new((ring[q], ring[(q + 1) % sides], mid[(q + 1) % sides], mid[q]))
        bm.faces.new((mid[q], mid[(q + 1) % sides], tip))
    bm.faces.new(ring[::-1])
    bm.verts.index_update()
    return bm, [v[eattr] for v in bm.verts]


def _hook_bm(length=0.75, r0=0.09, n=12, sides=8, curl=1.4):
    """A mandible: a tapered tube curling inward (toward -x) and down, serrated inner teeth."""
    bm = bmesh.new()
    rings = []
    for i in range(n):
        s = i / (n - 1)
        a = curl * s ** 1.4
        c = Vector((-0.35 * length * (1 - math.cos(a)), length * math.sin(a) / max(1e-6, curl) * 1.2, -0.12 * s))
        tg = Vector((-math.sin(a) * 0.35, math.cos(a), -0.1)).normalized()
        nx = tg.cross(Vector((0, 0, 1))).normalized()
        nz = nx.cross(tg).normalized()
        r = r0 * (1 - 0.85 * s) + 0.01
        ring = [bm.verts.new(c + (nx * math.cos(2 * math.pi * q / sides) * 1.3 + nz * math.sin(2 * math.pi * q / sides)) * r)
                for q in range(sides)]
        rings.append(ring)
        if 0.2 < s < 0.8 and i % 2 == 0:                          # serrations on the inner edge
            base = c - nx * r * 1.1
            tooth = bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=0.025, radius2=0.0, depth=0.08)["verts"]
            M = Matrix.Translation(base - nx * 0.03) @ (-nx).to_track_quat("Z", "Y").to_matrix().to_4x4()
            for v in tooth:
                v.co = M @ v.co
    for a, b in zip(rings[:-1], rings[1:]):
        for q in range(sides):
            bm.faces.new((a[q], a[(q + 1) % sides], b[(q + 1) % sides], b[q]))
    tip = bm.verts.new(rings[-1][0].co * 0.0 + sum((v.co for v in rings[-1]), Vector()) / sides
                       + Vector((-0.04, 0.06, -0.02)))
    for q in range(sides):
        bm.faces.new((rings[-1][q], rings[-1][(q + 1) % sides], tip))
    bm.faces.new(rings[0][::-1])
    return bm


class CaveCrawler(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = self.pid = entry.get("id", "cave_crawler")
        rng = random.Random(entry.get("seed", 59))
        self.shell = FX.carapace_material("%s_shell" % pid, base="#17151c", edge="#a87a48", lacquer="#3a2630",
                                          glow="#ff8a2a", glow_node="SHELL_GLOW", band_axis="Y")
        self.leg_m = FX.carapace_material("%s_legshell" % pid, base="#1e1a1c", edge="#8a6a4a", lacquer="#40282a",
                                          glow="#ff8a2a", glow_node="NO_GLOW", band_axis="Z")
        self.skull_m = FX.carapace_material("%s_skullshell" % pid, base="#17151c", edge="#a87a48", lacquer="#3a2630",
                                            glow="#ff8a2a", glow_node="NO_GLOW", band_axis="Y")
        self.flesh = FX.creature_skin("%s_flesh" % pid, light="#8a7a82", mid="#4a3a46", dark="#1a1218",
                                      belly="#b8a8a0", chroma="#2a0a10", glow="#ff8a2a", use_side=True,
                                      sss_col=(1.0, 0.5, 0.45), wet=0.8)
        self.eye_m = FX.glow_material("%s_eyes" % pid, "#ff5a1a", "EYE_GLOW", base="#200806")
        self.fang_m = FX.bone_material("%s_fangs" % pid, [(0.0, "#2a1a14"), (0.6, "#6a4a2a"), (1.0, "#d8c49a")], rough=0.25,
                                       sss=0.2)
        self._build_body(pid, rng, col)
        self._build_legs(pid, col)
        self._build_head(pid, rng, col)
        self._build_lights(pid, col)
        self._build_fx(pid, col)

    # ------------------------------------------------------------------------------------------ build
    def _build_body(self, pid, rng, col):
        n = CR["n"]
        s = np.linspace(0.0, 1.0, n)
        self.hw = np.array([RIG.half_width(v) for v in s])
        self.under = FX.VTubes("%s_under" % pid, [self.hw * 0.78], 16, [self.flesh], col, self.root, flat=0.7)
        sub = self.under.ob.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 1, 1
        self.terg_i = list(range(1, n - 1, 2))
        tb, ea = _dome_bm()
        self.terga = FX.Shells("%s_tergites" % pid, len(self.terg_i), tb, [self.shell], col, self.root, {"edge": ea})
        tb, ea = _dome_bm(n_a=10, n_y=3, a_max=40.0, thick=0.05, keel=0.18)
        self.ridge = FX.Shells("%s_ridges" % pid, len(self.terg_i), tb, [self.shell], col, self.root, {"edge": ea})
        sb, sa = _spike_bm(rake=0.7, length=1.0, r=0.12)
        self.pleura = FX.Shells("%s_pleura" % pid, 2 * len(self.terg_i), sb, [self.shell], col, self.root, {"edge": sa})
        sb, sa = _spike_bm(rake=0.15, length=1.0, r=0.1)
        self.cerci = FX.Shells("%s_cerci" % pid, 2, sb, [self.shell], col, self.root, {"edge": sa})

    def _build_legs(self, pid, col):
        self.leg_n = (5, 6, 3)
        npts = sum(self.leg_n)
        radii = []
        for k in range(12):
            p = k // 2
            sc = 1.0 - 0.06 * abs(p - 2.5)
            r = []
            for seg, m in enumerate(self.leg_n):
                for i in range(m):
                    u = i / max(1, m - 1)
                    base = (0.17, 0.12, 0.07)[seg] * sc
                    knob = 0.035 * math.exp(-((u - 0.0) / 0.18) ** 2) if seg else 0.0
                    r.append(base * (1.0 - 0.35 * u) + knob + (0.0 if seg < 2 else -0.04 * u))
            radii.append(np.maximum(np.array(r), 0.015))
        self.leg_r = radii
        self.legs = FX.VTubes("%s_legs" % pid, radii, 10, [self.leg_m], col, self.root)
        sb, sa = _spike_bm(rake=0.35, length=1.0, r=0.16)
        self.spurs = FX.Shells("%s_spurs" % pid, 24, sb, [self.leg_m], col, self.root, {"edge": sa})
        cb, ca = _spike_bm(rake=-0.5, length=1.0, r=0.2)
        self.claws = FX.Shells("%s_claws" % pid, 12, cb, [self.fang_m], col, self.root, {"edge": ca})
        self.ant = FX.VTubes("%s_antennae" % pid, [np.linspace(0.05, 0.012, CR["n_ant"])] * 2, 6, [self.leg_m], col,
                             self.root)

    def _build_head(self, pid, rng, col):
        self.head = _link(bpy.data.objects.new("%s_head" % pid, None), col, self.root)
        solid = _Solid(HEAD, seed=int(self.e.get("seed", 59)), lumps=0.015)
        self.skull = _solid_obj("%s_skull" % pid, solid, (0.0, 0.05, 0.05), 24, [self.skull_m, self.flesh],
                                lambda fc: (fc[:, 2] < -0.18).astype(int), col, self.head)
        sub = self.skull.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 1, 2
        bm = bmesh.new()
        for (x, y, z, r) in EYES:
            vs = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=r)["verts"]
            for v in vs:
                v.co += Vector((x, y, z))
        FX.solid_mesh("%s_eyes" % pid, bm, [self.eye_m], col, self.head, subsurf=None)
        bm = bmesh.new()                                          # dark sockets ringing the big eyes
        for (x, y, z, r) in EYES[:2]:
            vs = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=r * 1.3)["verts"]
            for v in vs:
                v.co = Vector((v.co.x, v.co.y * 0.6, v.co.z)) + Vector((x, y - 0.04, z))
        FX.solid_mesh("%s_sockets" % pid, bm, [self.skull_m], col, self.head, subsurf=None)
        self.mand = []
        for sd in (-1, 1):
            piv = _link(bpy.data.objects.new("%s_mandpiv%d" % (pid, sd > 0), None), col, self.head)
            piv.location = (sd * 0.24, 0.48, -0.2)
            bm = _hook_bm()
            if sd < 0:
                for v in bm.verts:
                    v.co.x = -v.co.x
                bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            ob = FX.solid_mesh("%s_mandible%d" % (pid, sd > 0), bm, [self.fang_m], col, piv, subsurf=(1, 1))
            self.mand.append((piv, sd))
        bm = bmesh.new()                                          # palps
        for sd in (-1, 1):
            a = Vector((sd * 0.12, 0.5, -0.22))
            b = a + Vector((sd * 0.08, 0.22, -0.12))
            c = b + Vector((0.0, 0.14, -0.1))
            for p0, p1, r in ((a, b, 0.035), (b, c, 0.025)):
                d = p1 - p0
                cone = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=r, radius2=r * 0.7, depth=d.length)["verts"]
                M = Matrix.Translation((p0 + p1) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
                for v in cone:
                    v.co = M @ v.co
        FX.solid_mesh("%s_palps" % pid, bm, [self.leg_m], col, self.head, subsurf=None)

    def _build_lights(self, pid, col):
        self.rim = FX.rim_light("%s_rim" % pid, col, self.root, (0.0, -5.0, 5.0), (0.0, 0.5, 1.0), size=4.0)
        self.eye_light = FX.point_light("%s_eye_light" % pid, col, self.head, (0.0, 1.1, 0.1), "#ff6a2a", 0.15, 0.3)

    def _event_times(self):
        e = self.e
        ev = []
        s = float(e.get("scale", 1.0))
        pos = e.get("pos") or [0, 0, 0]
        ek = e.get("emerge")
        if ek:
            ev.append((float(ek.get("at", 0.0)) + 0.35 * float(ek.get("dur", 1.8)), (pos[0], pos[1]), 2.2 * s, 160))
        sk = e.get("scuttle")
        if sk:
            tt = float(sk.get("at", 0.0)) + 0.2 * float(sk.get("dur", 1.6))
            P = pieces.rig_pose(e, tt)
            w = pieces.to_world(P, (0.0, 0.0, 0.0))
            ev.append((tt, (w[0], w[1]), 1.6 * s, 70))
        rk = e.get("rear_up")
        if rk:
            tt = float(rk.get("at", 0.0)) + 0.85 * float(rk.get("dur", 2.4))
            P = pieces.rig_pose(e, tt)
            w = pieces.to_world(P, P["head"])
            ev.append((tt, (w[0], w[1]), 1.5 * s, 90))
        return ev

    def _build_fx(self, pid, col):
        s = float(self.e.get("scale", 1.0))
        pos = self.e.get("pos") or [0, 0, 0]
        self.fx = FX.SurfaceFX(pid, col, self.water_z, float(pos[2]), pos, 2.2 * s, s, self._event_times(), n_cross=12,
                               seed=self.e.get("seed", 59))

    # ------------------------------------------------------------------------------------------ update
    def _knob(self, name, value):
        for m in self.knob_mats:
            n = m.node_tree.nodes.get(name)
            if n is not None:
                n.outputs[0].default_value = value

    def _vis(self, P, local, soft):
        g = self.water_z if self.water_z is not None else float((self.e.get("pos") or [0, 0, 0])[2])
        z = pieces.to_world(P, local)[2]
        return max(0.0, min(1.0, (z - g) / max(1e-3, soft)))

    def place(self, t):
        P = pieces.rig_pose(self.e, t)
        self.root.location = P["loc"]
        self.root.rotation_euler = P["rot"]
        self.root.scale = P["scale"]
        return P

    def update(self, t, cam_pos=None):
        self.last_t = t
        if not hasattr(self, "knob_mats"):
            self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(self.pid + "_") and m.use_nodes]
        P = self.place(t)
        st = pieces.state(self.e, t)
        s = st["scale"]
        sp = np.asarray(P["spine"])
        ups = np.asarray(P["ups"])
        self.under.set([sp], [-ups])
        T, V, Bn = FX.VTubes.frames(sp, -ups)
        D = -V
        ti = np.array(self.terg_i)
        hw = self.hw[ti]
        self.terga.set(sp[ti] - T[ti] * 0.18, T[ti], D[ti], np.stack([hw, hw * 0 + 0.5, hw], 1))
        self.ridge.set(sp[ti] + T[ti] * 0.08 + D[ti] * hw[:, None] * 0.12, T[ti], D[ti],
                       np.stack([hw * 0.55, hw * 0 + 0.32, hw * 0.75], 1))
        C, A, O, S = [], [], [], []
        for k, i in enumerate(self.terg_i):
            for sd in (-1, 1):
                out = Bn[i] * sd * 0.8 + V[i] * 0.45
                C.append(sp[i] + Bn[i] * sd * self.hw[i] * 1.02 + V[i] * 0.05)
                A.append(T[i])
                O.append(out)
                L = 0.28 + 0.3 * math.sin(math.pi * i / (len(sp) - 1))
                S.append((L, L, L))
        self.pleura.set(C, A, O, S)
        tail = sp[-1]
        self.cerci.set([tail, tail], [D[-1], D[-1]], [T[-1] + Bn[-1] * 0.35, T[-1] - Bn[-1] * 0.35],
                       [(0.9, 0.9, 1.3), (0.9, 0.9, 1.3)])
        self._update_legs(P)
        self._update_head(t, P)
        ant = [np.asarray(a) for a in P["ant"]]
        self.ant.set(ant, [np.tile(np.asarray(P["up"]), (len(a), 1)) for a in ant])
        out = self._vis(P, (0.0, 0.0, 1.6), 1.6 * s)
        head_out = self._vis(P, P["head"], 0.6 * s)
        self._knob("PHOTO_T", t)
        self._knob("PHOTO_GLOW", out * 0.4)
        self._knob("SHELL_GLOW", out * (0.8 + 2.5 * max(0.0, P["rear"])))
        eg = 2.5 + 6.0 * head_out * (0.7 + 0.6 * max(0.0, P["rear"])) * (0.9 + 0.1 * math.sin(2 * math.pi * 1.1 * t))
        self._knob("EYE_GLOW", eg)
        FX.set_light(self.rim, 900.0 * s * s * out * out * (3.0 - 2.0 * out))
        FX.set_light(self.eye_light, 14.0 * s * s * head_out * eg / 6.0)
        c = pieces.to_world(P, (0.0, 0.0, 0.0))
        xs = []
        if self.fx.water:
            polys = [np.array([pieces.to_world(P, q) for q in lg]) for lg in P["legs"]]
            xs = FX.crossings(polys, self.water_z, lambda j, i: 0.25 * s, 12)
        self.fx.update(t, c[:2], out, churn=0.25 + 0.4 * min(1.0, P["speed"] / 3.0), crossings=xs, yaw=P["rot"][2])
        return st

    def _update_legs(self, P):
        pts_l, vents = [], []
        SC, SA, SO, SS = [], [], [], []
        CC, CA, CO, CS = [], [], [], []
        for k, (hip, knee, ank, foot) in enumerate(P["legs"]):
            hip, knee, ank, foot = (np.asarray(v, float) for v in (hip, knee, ank, foot))
            pts = []
            for a, b, m, first in ((hip, knee, self.leg_n[0], True), (knee, ank, self.leg_n[1], False),
                                   (ank, foot, self.leg_n[2], False)):
                for i in range(m):
                    u = i / max(1, m - 1)
                    if not first and i == 0:
                        u = 0.04                                   # a hair past the joint: no duplicate point
                    pts.append(a + (b - a) * u)
            pts = np.asarray(pts)
            pts_l.append(pts)
            vents.append(np.tile(np.array([0.0, 1.0, 0.0]), (len(pts), 1)))
            sd = 1.0 if hip[0] > 0 else -1.0
            up = np.array([0.0, 0.0, 1.0])
            for j, (p, q, r) in enumerate(((knee, ank, 0.1), (ank, foot, 0.07))):
                d = q - p
                d = d / max(1e-9, np.linalg.norm(d))
                SC.append(p)
                SA.append(d)
                SO.append(up + np.array([sd * 0.6, 0.0, 0.0]))
                SS.append((r * 2.0, r * 2.0, r * 3.5))
            d = foot - ank
            d = d / max(1e-9, np.linalg.norm(d))
            CC.append(foot)
            CA.append(np.array([sd, 0.0, 0.0]))
            CO.append(d)
            CS.append((0.12, 0.12, 0.28))
        self.legs.set(pts_l, vents)
        self.spurs.set(SC, SA, SO, SS)
        self.claws.set(CC, CA, CO, CS)

    def _update_head(self, t, P):
        f = Vector(P["fwd"])
        u = Vector(P["up"])
        u = (u - f * f.dot(u)).normalized()
        x = f.cross(u).normalized()
        M = Matrix(((x[0], f[0], u[0]), (x[1], f[1], u[1]), (x[2], f[2], u[2]))).to_4x4()
        M.translation = Vector(P["head"]) + f * 0.1
        self.head.matrix_basis = M
        m = P["mand"]
        for piv, sd in self.mand:
            piv.rotation_euler = (math.radians(-8.0 * m), 0.0, -sd * math.radians(5.0 + 42.0 * m + 4.0 * wave(t, 1.7, sd)))


BUILDER = CaveCrawler
