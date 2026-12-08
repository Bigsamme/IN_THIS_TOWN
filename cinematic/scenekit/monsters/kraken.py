"""The kraken (Blender side): a huge cephalopod rising from water, or from a broken pit in the ground.

Body: one signed-distance solid (head, arm crown, a three-lobe mantle sweeping up and back, a brow shelf with
two horn papillae, cheeks, a siphon, the socket carved for the eye) meshed onto an all-quad sphere and
subdivided. Eight tapered arms (tubes framed by the rig's ventral vectors) with two staggered rows of sucker
cups on the curl's inner side; two mantle fins that ripple. One enormous eye: a gold slit-pupil iris
(horizontal slit) on a wet globe that drifts toward the lens, fleshy upper and lower lids that snap open on
the eye_open beat, and a glowing cyan photophore ring round the socket. Skin: mottled crimson with
chromatophore clusters, a pale belly and photophores that pulse. Lights: a cold rim that blooms only once the
body is out, a gold point light at the eye and a cyan one at the ring. Water: foam at the body, foam collars
wherever an arm pierces the surface, ripple rings and spray at the breach and the lash; on the ground, a pit
with heaved slabs, cracks, dust and flung rubble.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from .. import pieces
from ..centerpiece import HeroPiece, _Membrane, _Solid, _ell, _follow, _link, _solid_obj, iris_material
from ..common import Spring1D, wave
from ..kinds import kraken as RIG
from . import _b_fx as FX

KR = RIG.KR

BODY = [
    ("u", (0.0, 0.15, 1.25), (1.55, 1.45, 1.45), 0.0),          # head
    ("u", (0.0, 0.0, 0.1), (1.7, 1.6, 0.75), 0.5),              # arm crown (half under the water)
    ("u", (0.0, -0.45, 2.7), (1.4, 1.35, 1.5), 0.6),            # mantle, three lobes up and back
    ("u", (0.0, -0.95, 4.0), (1.2, 1.15, 1.35), 0.6),
    ("u", (0.0, -1.35, 5.15), (0.85, 0.85, 1.0), 0.5),
    ("u", (0.0, 1.2, 2.38), (1.0, 0.52, 0.34), 0.3),            # brow shelf
    ("u", (0.55, 1.12, 2.6), (0.22, 0.25, 0.38), 0.15),         # horn papillae
    ("u", (-0.55, 1.12, 2.6), (0.22, 0.25, 0.38), 0.15),
    ("u", (0.0, 1.32, 1.05), (0.88, 0.45, 0.36), 0.3),          # cheek under the eye
    ("u", (1.35, 0.1, 0.95), (0.3, 0.36, 0.5), 0.25),           # siphon
    ("u", (0.9, 0.9, 0.6), (0.5, 0.5, 0.45), 0.3),              # jowls over the arm roots
    ("u", (-0.9, 0.9, 0.6), (0.5, 0.5, 0.45), 0.3),
    ("s", (0.0, 1.5, 1.8), (0.74, 0.56, 0.7), 0.12),            # the eye socket
    ("s", (1.64, 0.12, 1.15), (0.07, 0.08, 0.12), 0.04),        # siphon opening
]
BODY_C = (0.0, -0.3, 2.0)


class Kraken(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = self.pid = entry.get("id", "kraken")
        rng = random.Random(entry.get("seed", 31))
        s = float(entry.get("scale", 1.0))
        self.skin = FX.creature_skin("%s_skin" % pid, light="#b8534c", mid="#6e1f33", dark="#24081a",
                                     belly="#e8c0a8", chroma="#3a0612", glow="#46fff0", belly_lo=0.5, belly_hi=-0.4)
        self.arm_skin = FX.creature_skin("%s_armskin" % pid, light="#b8534c", mid="#6e1f33", dark="#24081a",
                                         belly="#f0cdb5", chroma="#3a0612", glow="#46fff0", use_side=True)
        self.socket = FX.creature_skin("%s_socket" % pid, light="#4a1020", mid="#2a0814", dark="#12040a",
                                       belly="#5a2030", chroma="#000000", glow="#46fff0", wet=1.0)
        self.sucker_m = FX.sucker_material("%s_sucker" % pid)
        self.iris = iris_material("%s_iris" % pid, iris_in="#fff3a0", iris_mid="#f2b21e", iris_out="#9a3a08", glow=3.0)
        self.ring_m = FX.glow_material("%s_ring" % pid, "#3dfff0", "RING_GLOW", base="#0a2a2a")
        # ---- body
        prims = list(BODY)
        union = _Solid([p for p in BODY if p[0] == "u"])
        dirs = []
        while len(dirs) < 34:                                     # warts / papillae over head and mantle
            d = np.array([rng.gauss(0, 1), rng.gauss(0, 1), abs(rng.gauss(0, 1)) + 0.15])
            d /= np.linalg.norm(d)
            if d[1] > 0.55 and abs(d[0]) < 0.6:                   # keep the face clear round the eye
                continue
            dirs.append(d)
        for p, d in zip(union.surface(BODY_C, dirs), dirs):
            rr = rng.uniform(0.07, 0.17)
            prims.insert(-2, ("u", tuple(p - d * rr * 0.35), (rr, rr, rr * rng.uniform(0.9, 1.6)), 0.06))
        self.solid = _Solid(prims, seed=entry.get("seed", 31), lumps=0.03)
        sock = (np.array(BODY[-2][1]), np.array(BODY[-2][2]))
        self.body = _solid_obj("%s_body" % pid, self.solid, BODY_C, 36, [self.skin, self.socket],
                               lambda fc: (_ell(fc, *sock) < 0.08).astype(int), col, self.root)
        sub = self.body.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 1, 2
        self._build_eye(pid, col)
        self._build_arms(pid, rng, col)
        self._build_lights(pid, col)
        self._build_fx(pid, col)
        self.eye_sp = (Spring1D(40.0, 9.0), Spring1D(40.0, 9.0))
        self.lid_sp = Spring1D(160.0, 14.0)

    # ------------------------------------------------------------------------------------------ build
    def _build_eye(self, pid, col):
        E, r = KR["eye"], KR["eye_r"]
        self.eye_pivot = _link(bpy.data.objects.new("%s_eye_pivot" % pid, None), col, self.root)
        self.eye_pivot.location = E
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=28, radius=r)
        self.eye = FX.solid_mesh("%s_eye" % pid, bm, [self.iris], col, self.eye_pivot, subsurf=None)
        self.eye.rotation_euler = (0.0, math.pi / 2, 0.0)       # the iris's slit is vertical: lay it flat
        self.lids = []
        for k, (a0, a1) in enumerate(((0.0, 98.0), (82.0, 180.0))):
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=30, radius=r * 1.07)
            kill = [v for v in bm.verts if not (a0 - 1e-3 <= math.degrees(math.acos(max(-1.0, min(1.0, v.co.z / (r * 1.07))))) <= a1 + 1e-3)]
            bmesh.ops.delete(bm, geom=kill, context="VERTS")
            for v in bm.verts:                                    # thicker, fleshy lid edge
                pol = math.degrees(math.acos(max(-1.0, min(1.0, v.co.z / (r * 1.07)))))
                edge = (pol - a0) if k else (a1 - pol)
                if edge < 12.0:
                    v.co *= 1.0 + 0.05 * (1.0 - edge / 12.0)
            piv = _link(bpy.data.objects.new("%s_lidpiv%d" % (pid, k), None), col, self.root)
            piv.location = E
            ob = FX.solid_mesh("%s_lid%d" % (pid, k), bm, [self.skin], col, piv, subsurf=(1, 1))
            so = ob.modifiers.new("thick", "SOLIDIFY")
            so.thickness = 0.06
            so.offset = 1.0
            ob.modifiers.move(1, 0)
            self.lids.append(piv)
        bm = bmesh.new()                                          # photophore ring round the socket
        seg, sides, R0, r0 = 64, 10, r * 1.12, 0.05
        vs = []
        for i in range(seg):
            a = 2 * math.pi * i / seg
            for k in range(sides):
                b = 2 * math.pi * k / sides
                rr = R0 + r0 * math.cos(b)
                vs.append(bm.verts.new((rr * math.cos(a), r * 0.42 + r0 * math.sin(b), rr * math.sin(a) * 0.98)))
        for i in range(seg):
            for k in range(sides):
                a, b = i * sides + k, i * sides + (k + 1) % sides
                c, d = ((i + 1) % seg) * sides + (k + 1) % sides, ((i + 1) % seg) * sides + k
                bm.faces.new((vs[a], vs[b], vs[c], vs[d]))
        for i in range(14):                                       # bead-like photophores on the ring
            a = 2 * math.pi * (i + 0.5) / 14
            ico = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.065)["verts"]
            for v in ico:
                v.co += Vector((R0 * 1.03 * math.cos(a), r * 0.45, R0 * 1.03 * math.sin(a) * 0.98))
        ring = FX.solid_mesh("%s_ring" % pid, bm, [self.ring_m], col, self.root, subsurf=None)
        ring.location = E
        ring.visible_shadow = False

    def _build_arms(self, pid, rng, col):
        n = KR["n"]
        s = np.linspace(0.0, 1.0, n)
        self.arm_r = [r0 * (1.0 - 0.9 * s) ** 1.15 + 0.022 for r0 in KR["arm_r0"]]
        self.arms = FX.VTubes("%s_arms" % pid, self.arm_r, 14, [self.arm_skin], col, self.root)
        sub = self.arms.ob.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 1, 1
        self.cup_specs = []                                       # (arm, point index float, side offset)
        for j in range(len(KR["arm_az"])):
            for k in range(30):
                u = 0.07 + 0.88 * k / 29
                self.cup_specs.append((j, u * (n - 1), 0.42 if k % 2 else -0.42))
        order = sorted(range(len(KR["arm_az"])), key=lambda j: KR["arm_az"][j] % 360.0)
        self.web_order = order                                    # the web between neighbouring arm roots
        self.web = _Membrane("%s_web" % pid, len(order), 7, 9, self.arm_skin, col, self.root)
        self.cups = FX.Cups("%s_suckers" % pid, len(self.cup_specs), self.sucker_m, col, self.root, seg=10)

    def _build_lights(self, pid, col):
        s = float(self.e.get("scale", 1.0))
        self.rim = FX.rim_light("%s_rim" % pid, col, self.root, (0.0, -4.5, 7.8), (0.0, 0.6, 2.6), size=4.5)
        self.eye_light = FX.point_light("%s_eye_light" % pid, col, self.root,
                                        (KR["eye"][0], KR["eye"][1] + 1.0, KR["eye"][2]), "#ffc04a", 0.15, 0.25)
        self.ring_light = FX.point_light("%s_ring_light" % pid, col, self.root,
                                         (KR["eye"][0], KR["eye"][1] + 0.5, KR["eye"][2] - 0.75), "#40ffe8", 0.3, 0.0)

    def _event_times(self):
        e, wz = self.e, (self.water_z if self.water_z is not None else float((self.e.get("pos") or [0, 0, 0])[2]))
        tb = None
        rk = e.get("rise")
        if rk:
            at, dur = float(rk.get("at", 0.0)), max(1e-3, float(rk.get("dur", 0.6)))
            for i in range(300):
                tt = at + 2.0 * dur * i / 300.0
                if pieces.to_world(pieces.rig_pose(e, tt), (0.0, -1.3, 6.0))[2] > wz:
                    tb = tt
                    break
        lk = e.get("tentacles_lash")
        tl = float(lk.get("at", 0.0)) + 0.32 * float(lk.get("dur", 1.8)) if lk else None
        return tb, tl

    def _build_fx(self, pid, col):
        s = float(self.e.get("scale", 1.0))
        pos = self.e.get("pos") or [0, 0, 0]
        tb, tl = self._event_times()
        self.t_breach = tb
        ev = []
        if tb is not None:
            ev.append((tb, (pos[0], pos[1]), 1.9 * s, 150))
        if tl is not None:
            P = pieces.rig_pose(self.e, tl)
            w = pieces.to_world(P, (0.0, 3.6, 0.0))
            ev.append((tl, (w[0], w[1]), 1.2 * s, 90))
        gz = float(pos[2])
        self.fx = FX.SurfaceFX(pid, col, self.water_z, gz, pos, 2.0 * s, s, ev, n_cross=14,
                               seed=self.e.get("seed", 31))

    # ------------------------------------------------------------------------------------------ update
    def _knob(self, name, value):
        for m in self.knob_mats:
            n = m.node_tree.nodes.get(name)
            if n is not None:
                n.outputs[0].default_value = value

    def _vis(self, P, local, soft):
        wz = self.water_z
        if wz is None:
            wz = float((self.e.get("pos") or [0, 0, 0])[2])
        z = pieces.to_world(P, local)[2]
        return max(0.0, min(1.0, (z - wz) / max(1e-3, soft)))

    def place(self, t):
        P = pieces.rig_pose(self.e, t)
        self.root.location = P["loc"]
        self.root.rotation_euler = P["rot"]
        self.root.scale = P["scale"]
        return P

    def update(self, t, cam_pos=None):
        dt = None if self.last_t is None else t - self.last_t
        self.last_t = t
        if not hasattr(self, "knob_mats"):
            self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(self.pid + "_") and m.use_nodes]
        P = self.place(t)
        st = pieces.state(self.e, t)
        s = st["scale"]
        arms = P["arms"]
        self.arms.set([a[0] for a in arms], [a[1] for a in arms])
        self._update_cups(arms)
        self._update_eye(t, dt, P, cam_pos)
        sp = [np.asarray(arms[j][0][:13]) for j in self.web_order]
        self.web.set(sp + sp[:1], sag=0.42, billow=0.06, phase=t * 1.4)
        out = self._vis(P, (0.0, 0.0, 3.0), 2.5 * s)
        eo = max(0.0, P["eye_open"])
        self._knob("PHOTO_T", t)
        self._knob("PHOTO_GLOW", out * (0.6 + 2.2 * min(1.0, eo)) * (1.0 + 0.6 * P["lash"]))
        self._knob("SUCK_GLOW", out * 0.35 * (1.0 + P["grab"]))
        ring = out * (0.8 + 7.0 * min(1.2, eo)) * (0.85 + 0.15 * math.sin(2 * math.pi * 0.7 * t))
        self._knob("RING_GLOW", ring)
        self._knob("IRIS_GLOW", 0.4 + 3.6 * min(1.2, eo))
        self._knob("PUPIL_W", max(0.035, 0.16 - 0.1 * min(1.0, eo) + 0.03 * wave(t, 0.3, 2.0)))
        FX.set_light(self.rim, 1500.0 * s * s * out * out * (3.0 - 2.0 * out))
        eye_out = self._vis(P, KR["eye"], 0.6 * s)
        FX.set_light(self.eye_light, 26.0 * s * s * min(1.2, eo) * eye_out)
        FX.set_light(self.ring_light, 9.0 * s * s * ring / 7.8 * eye_out)
        self._update_fx(t, P, out)
        return st

    def _update_cups(self, arms):
        C, N, T, R = [], [], [], []
        for j, ui, side in self.cup_specs:
            pts, vents = arms[j]
            P = np.asarray(pts)
            V = np.asarray(vents)
            i0 = int(ui)
            f = ui - i0
            i1 = min(i0 + 1, len(P) - 1)
            p = P[i0] * (1 - f) + P[i1] * f
            tg = P[i1] - P[max(0, i0 - 1)] if i1 != i0 else P[i0] - P[i0 - 1]
            tg = tg / max(1e-9, np.linalg.norm(tg))
            v = V[i0] * (1 - f) + V[i1] * f
            v = v - tg * float(v @ tg)
            v = v / max(1e-9, np.linalg.norm(v))
            b = np.cross(tg, v)
            r = self.arm_r[j][i0] * (1 - f) + self.arm_r[j][min(i1, len(self.arm_r[j]) - 1)] * f
            nrm = v * math.cos(side * 1.1) + b * math.sin(side * 1.1)
            C.append(p + nrm * r * 0.93)
            N.append(nrm)
            T.append(tg)
            R.append(r * 0.36)
        self.cups.set(C, N, T, R)

    def _update_eye(self, t, dt, P, cam_pos):
        yt = pt = 0.0
        if cam_pos is not None:
            Rm = np.array(P["R"])
            w = np.array(pieces.to_world(P, KR["eye"]))
            loc = Rm.T @ (np.array(cam_pos) - w)
            lim = math.radians(20.0)
            yt = max(-lim, min(lim, math.atan2(-loc[0], max(1e-3, loc[1]))))
            pt = max(-lim, min(lim, math.atan2(loc[2], max(1e-3, math.hypot(loc[0], loc[1])))))
        self.eye_pivot.rotation_euler = (_follow(self.eye_sp[1], pt, dt), 0.0, _follow(self.eye_sp[0], yt, dt))
        eo = P["eye_open"]
        up = math.radians(6.0 + 64.0 * eo + 3.0 * wave(t, 0.5, 0.3))
        dn = -math.radians(4.0 + 46.0 * eo)
        self.lids[0].rotation_euler = (up, 0.0, 0.0)
        self.lids[1].rotation_euler = (dn, 0.0, 0.0)

    def _update_fx(self, t, P, out):
        s = float(self.e.get("scale", 1.0))
        c = pieces.to_world(P, (0.0, 0.1, 0.0))
        xs = []
        if self.fx.water:
            polys = [np.array([pieces.to_world(P, p) for p in a[0]]) for a in P["arms"]]
            xs = FX.crossings(polys, self.water_z, lambda j, i: float(self.arm_r[j][i]) * s * 2.6, 14)
        self.fx.update(t, c[:2], out, churn=0.3 + 0.4 * P["lash"], crossings=xs, yaw=P["rot"][2])


BUILDER = Kraken
