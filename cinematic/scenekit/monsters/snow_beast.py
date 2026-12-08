"""snow_beast, the Blender half (rig and entry keys: scenekit/kinds/snow_beast.py).

A hulking yeti-like biped. Body: smooth-blended metaballs meshed once in the rest pose and skinned every frame
with the rig's analytic bones (so anchors are exact). Over it ~11,000 layered fur cards (white-grey, blue
roots, frosted tips that sparkle) whose rows read the pose progressively earlier, so the pelt trails, whips
and settles on every move; frost beads ride the tips. A bare slate face with glowing frost cracks, heavy brow,
glowing ice-blue eyes that track the lens, ram horns with growth rings, a frost crust and icicles, fangs,
claws. Steaming breath puffs on every exhale and a burst on the roar. Ground: snow clumps sit on its back
while it hunches and slough off as it rises, footprints and knuckle marks, snow kicked up and a powder ring
where the step lands. On water the same events throw spray and ripple rings instead.
Lights: a cold rim that comes up as it stands, an eye glow, an ice-blue glow in the mouth on the roar.
"""
from __future__ import annotations

import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector

from .. import pieces
from ..centerpiece import (HeroPiece, _Tubes, _attr, _bump, _link, _maprange, _math, _mix, _new_mat, _tnoise,
                           _tvor, _val, _xyz, iris_material)
from ..common import hex_rgb, rgba, smooth, wave
from ..kinds import snow_beast as RIG
from . import _fx_c as FX

ORDER = RIG.BONES
BI = {n: i for i, n in enumerate(ORDER)}
J = RIG.J


def _sd(v, sg):
    return (v[0] * sg, v[1], v[2])


def mouth_material(name, glow="#8ee8ff"):
    """Inside the mouth: wine-dark wet flesh with palate ridges, a cold glow from the throat (MAW_GLOW)."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    w = nt.nodes.new("ShaderNodeTexWave")
    w.wave_type = "BANDS"
    w.bands_direction = "Y"
    w.inputs["Scale"].default_value = 9.0
    w.inputs["Distortion"].default_value = 4.0
    nt.links.new(co, w.inputs["Vector"])
    n = _tnoise(nt, co, 8.0, 5.0)
    c = _mix(nt, n, rgba("#2a0a12"), rgba("#5a1a2a"))
    c = _mix(nt, _math(nt, "MULTIPLY", w.outputs["Fac"], 0.5), c, rgba("#150307"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.22
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.25, 0.15)
    bsdf.inputs["Subsurface Scale"].default_value = 0.03
    nt.links.new(_bump(nt, _math(nt, "ADD", w.outputs["Fac"], n), 0.4, 0.01), bsdf.inputs["Normal"])
    deep = _math(nt, "POWER", _maprange(nt, Y, 1.2, 0.7), 2.0)
    dots = _maprange(nt, _tvor(nt, co, 30.0), 0.0, 0.08, 1.0, 0.0)
    bsdf.inputs["Emission Color"].default_value = rgba(glow)
    nt.links.new(_math(nt, "MULTIPLY", _val(nt, "MAW_GLOW"), _math(nt, "ADD", deep, _math(nt, "MULTIPLY", dots, 0.3))),
                 bsdf.inputs["Emission Strength"])
    return m


# rest-pose anatomy: (type, centre / a, surface radius, axis scales / b)
def body_elems():
    E = [("ELLIPSOID", (0.0, -0.02, 1.68), 1.0, (0.62, 0.52, 0.44)),
         ("ELLIPSOID", (0.0, 0.08, 2.15), 1.0, (0.7, 0.6, 0.56)),
         ("ELLIPSOID", (0.0, 0.12, 2.78), 1.0, (0.86, 0.62, 0.6)),
         ("ELLIPSOID", (0.0, -0.14, 3.06), 1.0, (0.72, 0.48, 0.46)),     # the shoulder hump
         ("CAPSULE", (0.0, 0.28, 3.22), 0.3, (0.0, 0.58, 3.58)),         # neck
         ("ELLIPSOID", (0.0, 0.7, 3.76), 1.0, (0.39, 0.41, 0.35)),       # skull
         ("ELLIPSOID", (0.0, 1.02, 3.9), 1.0, (0.36, 0.15, 0.1)),        # heavy brow ridge
         ("ELLIPSOID", (0.0, 1.06, 3.47), 1.0, (0.3, 0.24, 0.16)),       # muzzle
         ("ELLIPSOID", (0.0, 1.24, 3.56), 1.0, (0.12, 0.055, 0.06)),     # flat nose pad
         ]
    for sg in (1.0, -1.0):
        E += [("BALL", (sg * 0.86, 0.16, 3.04), 0.36),                    # deltoid mass
              ("BALL", (sg * 0.38, 0.5, 2.86), 0.3),                      # pecs
              ("BALL", (sg * 0.26, 0.86, 3.6), 0.16),                     # cheeks
              ("CAPSULE", _sd(J["sh"], sg), 0.29, _sd(J["el"], sg)),
              ("ELLIPSOID", (sg * 1.1, 0.16, 2.66), 1.0, (0.27, 0.27, 0.36)),
              ("CAPSULE", _sd(J["el"], sg), 0.24, _sd(J["wr"], sg)),
              ("ELLIPSOID", (sg * 1.28, 0.12, 1.92), 1.0, (0.29, 0.29, 0.38)),   # gorilla forearm
              ("ELLIPSOID", (sg * 1.31, 0.33, 1.16), 1.0, (0.19, 0.17, 0.24)),   # paw
              ("CAPSULE", (sg * 0.38, -0.1, 1.62), 0.36, _sd(J["kn"], sg)),
              ("BALL", (sg * 0.36, -0.22, 1.62), 0.36),                   # haunch
              ("CAPSULE", _sd(J["kn"], sg), 0.25, _sd(J["an"], sg)),
              ("ELLIPSOID", (sg * 0.5, 0.06, 0.62), 1.0, (0.26, 0.27, 0.32)),     # calf
              ("ELLIPSOID", (sg * 0.54, 0.2, 0.1), 1.0, (0.24, 0.43, 0.12))]      # foot
        for k in range(3):                                                 # fingers, toes
            o = (k - 1) * 0.1
            E.append(("CAPSULE", (sg * (1.31 + o * 0.6), 0.38 + 0.02 * k, 1.02), 0.065,
                      (sg * (1.31 + o * 0.8), 0.48, 0.8)))
            E.append(("BALL", (sg * (0.54 + o * 1.2), 0.56, 0.08), 0.085))
    return E


def jaw_elems():
    E = [("ELLIPSOID", (0.0, 0.98, 3.27), 1.0, (0.25, 0.27, 0.1)), ("BALL", (0.0, 1.14, 3.25), 0.09)]
    for sg in (1.0, -1.0):
        E.append(("CAPSULE", (sg * 0.24, 0.72, 3.41), 0.085, (sg * 0.2, 1.0, 3.28)))
    return E


def skin_segs():
    S = [(BI["pelvis"], J["pelvis"], J["spine"], 0.6), (BI["spine"], J["spine"], J["chest"], 0.62),
         (BI["chest"], J["chest"], J["neck"], 0.7), (BI["neck"], J["neck"], J["head"], 0.32),
         (BI["head"], J["head"], (0.0, 1.15, 3.62), 0.45), (BI["jaw"], J["jaw"], (0.0, 1.12, 3.28), 0.05)]
    for sg, sx in ((1.0, "_l"), (-1.0, "_r")):
        S += [(BI["chest"], J["chest"], (sg * 0.6, 0.18, 3.1), 0.6),
              (BI["uarm" + sx], _sd(J["sh"], sg), _sd(J["el"], sg), 0.32),
              (BI["farm" + sx], _sd(J["el"], sg), _sd(J["wr"], sg), 0.3),
              (BI["hand" + sx], _sd(J["wr"], sg), _sd(J["tip"], sg), 0.22),
              (BI["thigh" + sx], _sd(J["hip"], sg), _sd(J["kn"], sg), 0.4),
              (BI["shin" + sx], _sd(J["kn"], sg), _sd(J["an"], sg), 0.3),
              (BI["foot" + sx], _sd(J["an"], sg), _sd(J["toe"], sg), 0.28)]
    return S


def _bare(P):
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    face = (y > 0.98) & (z > 3.2) & (z < 3.8) & (np.abs(x) < 0.25)
    paw = (np.abs(x) > 1.08) & (z < 1.2)
    sole = z < 0.06
    return face | paw | sole


class SnowBeast(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = entry.get("id", "snow_beast")
        seed = int(entry.get("seed", 41))
        rng = random.Random(seed)
        self.pid, self.s = pid, float(entry.get("scale", 1.0))
        pos = entry.get("pos") or [0, 0, 0]
        self.ground = float(pos[2])
        self.on_water = water_z is not None and self.ground < water_z + 0.3
        self.floor = water_z if self.on_water else self.ground
        # ---- materials
        self.m_pelt = FX.hide_skin_material("%s_pelt" % pid, base="#7d8792", tint="#a9b3bb", crack="#7fe9ff",
                                            crack_node="PELT_NONE", coat=0.1, crack_k=0.0)
        self.m_hide = FX.hide_skin_material("%s_hide" % pid, base="#1c2129", tint="#333c48", crack="#86ecff",
                                            crack_node="CRACK_GLOW", coat=0.4, frost=0.3, crack_w=0.008)
        self.m_mouth = mouth_material("%s_mouth" % pid)
        self.m_fur = FX.fur_material("%s_fur" % pid, ((0.0, "#6b7682"), (0.3, "#a7b1ba"), (0.7, "#d6dde3"),
                                                       (1.0, "#eef4f8")), frost=0.8, dirt="#9c9486")
        self.m_beard = FX.fur_material("%s_beard" % pid, ((0.0, "#5b6670"), (0.5, "#c9d2d9"), (1.0, "#ffffff")),
                                       frost=1.2)
        self.m_horn = FX.keratin_material("%s_horn" % pid, ((0.0, "#4a423a"), (0.3, "#8c8272"), (0.75, "#cfc6b4"),
                                                             (1.0, "#efe9dd")), frost=1.0, rings=22.0)
        self.m_claw = FX.keratin_material("%s_claw" % pid, ((0.0, "#2b2e33"), (0.7, "#4b4f56"), (1.0, "#b8c6d0")),
                                          frost=0.5, rings=6.0)
        self.m_tooth = FX.keratin_material("%s_tooth" % pid, ((0.0, "#5a2a30"), (0.18, "#cfc6ae"), (1.0, "#f1efe6")),
                                           rings=0.0)
        self.m_ice = FX.ice_material("%s_ice" % pid, glow_node="ICE_GLOW", gain=0.6)
        self.m_eye = iris_material("%s_eye" % pid, iris_in="#c8fbff", iris_mid="#3fc8ff", iris_out="#123c9e", glow=6.0)
        self.m_steam = FX.puff_material("%s_steam" % pid, "#e8f3ff", "#a8e6ff", emit_k=0.35, dens=0.85)
        # ---- body skin (skinned) and the jaw (rigid on its bone)
        me = FX.metaball_mesh("%s_body" % pid, body_elems(), res=0.036)
        self.rest = FX.verts_of(me)
        self.idx, self.w = FX.skin_weights(self.rest, skin_segs(), len(ORDER))

        def body_slots(fc):
            sl = np.where(_bare(fc), 1, 0)
            palate = (fc[:, 1] > 0.86) & (fc[:, 2] < 3.4) & (np.abs(fc[:, 0]) < 0.24)
            return np.where(palate, 2, sl)
        self.body = FX.mesh_obj("%s_body" % pid, me, [self.m_pelt, self.m_hide, self.m_mouth], col, self.root,
                                body_slots)
        sub = self.body.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 0, 1
        jme = FX.metaball_mesh("%s_jaw" % pid, jaw_elems(), res=0.025)
        self.jaw = FX.mesh_obj("%s_jaw" % pid, jme, [self.m_hide, self.m_mouth], col, self.root,
                               lambda fc: ((fc[:, 2] > 3.3) & (fc[:, 1] > 0.76) & (np.abs(fc[:, 0]) < 0.2)).astype(int))
        self.jaw_rest = FX.verts_of(jme)
        self.rigid = []                                       # (object, bone, local matrix)
        self.rigid.append((self.jaw, "jaw", None))
        self._build_head(pid, rng, col)
        self._build_claws(pid, rng, col)
        self._build_fur(pid, rng, col, me, jme)
        self._build_lights(pid, col)
        self._build_fx(pid, rng, col)
        self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(pid + "_") and m.use_nodes]

    # ------------------------------------------------------------------------------------------- build
    def _surface_y(self, x, z, ymin=0.6):
        """Front surface of the rest head at (x, z): the max y of nearby skin vertices."""
        V = self.rest
        m = (np.abs(V[:, 0] - x) < 0.035) & (np.abs(V[:, 2] - z) < 0.035) & (V[:, 1] > ymin)
        return float(V[m, 1].max()) if m.any() else 1.06

    def _tube_obj(self, name, curves, radii, mat, col, sides=10):
        t = _Tubes(name, radii, sides, mat, col, self.root)
        t.set([np.asarray(c, float) for c in curves])
        return t.ob

    def _build_head(self, pid, rng, col):
        # eyes: set into the skull under the brow, a dark socket ring around each
        self.eyes = []
        r = 0.068
        for sg in (1.0, -1.0):
            x, z = sg * RIG.EYE[0], RIG.EYE[2]
            y = self._surface_y(x, z) - 0.6 * r
            ob = _link(bpy.data.objects.new("%s_eye_%d" % (pid, len(self.eyes)), bpy.data.meshes.new("eye")), col, self.root)
            import bmesh
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
            bm.to_mesh(ob.data)
            bm.free()
            ob.data.materials.append(self.m_eye)
            ob.data.shade_smooth()
            self.eyes.append({"ob": ob, "c": (x, y, z), "r": r})
        # horns: ram curls with growth rings and a frost crust; icicles hanging from the curl
        curves, radii = [], []
        for sg in (1.0, -1.0):
            P = RIG.horn_curve(sg)
            curves.append(P)
            n = len(P)
            radii.append([0.17 * (1.0 - 0.86 * (i / (n - 1)) ** 1.1) for i in range(n - 1)])
        self.horns = self._tube_obj("%s_horns" % pid, curves, radii, self.m_horn, col, sides=14)
        self.rigid.append((self.horns, "head", None))
        ice, irad = [], []
        for sg in (1.0, -1.0):
            P = RIG.horn_curve(sg)
            for i in (9, 12, 14, 16, 19):
                p = np.array(P[i]) + np.array((0.0, 0.0, -0.1 * (1.0 - 0.6 * i / 26)))
                L = rng.uniform(0.08, 0.2)
                ice.append([p + np.array((rng.uniform(-0.01, 0.01), rng.uniform(-0.01, 0.01), -L * q)) for q in np.linspace(0, 1, 5)])
                irad.append([0.022 * (1 - q) + 0.003 for q in np.linspace(0, 1, 4)])
        # icicles in the beard / brow fringe
        for k in range(14):
            a = rng.uniform(-1.2, 1.2)
            p = np.array((0.27 * math.sin(a), 0.98 + 0.12 * math.cos(a), 3.2))
            L = rng.uniform(0.05, 0.14)
            ice.append([p + np.array((0.0, 0.0, -L * q)) for q in np.linspace(0, 1, 5)])
            irad.append([0.012 * (1 - q) + 0.002 for q in np.linspace(0, 1, 4)])
        self.icicles_head = self._tube_obj("%s_icicles" % pid, ice[:10], irad[:10], self.m_ice, col, sides=6)
        self.icicles_jaw = self._tube_obj("%s_icicles_jaw" % pid, ice[10:], irad[10:], self.m_ice, col, sides=6)
        self.rigid += [(self.icicles_head, "head", None), (self.icicles_jaw, "jaw", None)]
        # teeth: an upper row on the muzzle's lip line (two long fangs), lower tusks and incisors on the jaw
        up, ur, lo, lr = [], [], [], []
        for k in range(13):
            a = math.radians(-66 + 11 * k)
            fang = k in (2, 10)
            L = 0.2 if fang else rng.uniform(0.06, 0.1)
            root = np.array((0.215 * math.sin(a), 1.06 + 0.2 * math.cos(a), 3.37))
            tip = root + np.array((0.0, 0.02, -L))
            up.append([root + (tip - root) * q + np.array((0.0, -0.025 * q * q, 0.0)) for q in np.linspace(0, 1, 5)])
            ur.append([(0.034 if fang else 0.02) * (1 - q * 0.8) for q in np.linspace(0, 1, 4)])
        for k in range(9):
            a = math.radians(-56 + 14 * k)
            tusk = k in (1, 7)
            L = 0.2 if tusk else rng.uniform(0.05, 0.08)
            root = np.array((0.19 * math.sin(a), 0.98 + 0.17 * math.cos(a), 3.31))
            tip = root + np.array((0.03 * math.sin(a), 0.03, L))
            lo.append([root + (tip - root) * q + np.array((0.0, 0.03 * q * q, 0.0)) for q in np.linspace(0, 1, 5)])
            lr.append([(0.036 if tusk else 0.018) * (1 - q * 0.8) for q in np.linspace(0, 1, 4)])
        self.teeth_up = self._tube_obj("%s_teeth_up" % pid, up, ur, self.m_tooth, col, sides=8)
        self.teeth_lo = self._tube_obj("%s_teeth_lo" % pid, lo, lr, self.m_tooth, col, sides=8)
        self.rigid += [(self.teeth_up, "head", None), (self.teeth_lo, "jaw", None)]
        # throat (glows on the roar) and tongue
        import bmesh
        for nm, c, sc, bone, mat in (("throat", (0.0, 0.8, 3.4), (0.16, 0.14, 0.12), "head", self.m_mouth),
                                     ("tongue", (0.0, 0.95, 3.33), (0.14, 0.22, 0.045), "jaw", self.m_mouth)):
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1.0)
            for v in bm.verts:
                v.co = Vector((c[0] + v.co.x * sc[0], c[1] + v.co.y * sc[1], c[2] + v.co.z * sc[2]))
            me = bpy.data.meshes.new("%s_%s" % (pid, nm))
            bm.to_mesh(me)
            bm.free()
            me.materials.append(mat)
            me.shade_smooth()
            self.rigid.append((_link(bpy.data.objects.new(me.name, me), col, self.root), bone, None))

    def _build_claws(self, pid, rng, col):
        hands, feet = [], []
        for sg, sx in ((1.0, "_l"), (-1.0, "_r")):
            hc, hr, fc, fr = [], [], [], []
            for k in range(3):
                o = (k - 1) * 0.1
                root = np.array((sg * (1.31 + o * 0.8), 0.48, 0.8))
                tip = root + np.array((sg * o * 0.2, 0.14, -0.12))
                hc.append([root + (tip - root) * q + np.array((0.0, 0.0, -0.05 * math.sin(q * math.pi))) for q in np.linspace(0, 1, 6)])
                hr.append([0.03 * (1 - q * 0.85) for q in np.linspace(0, 1, 5)])
                root = np.array((sg * (0.54 + o * 1.2), 0.62, 0.08))
                tip = root + np.array((sg * o * 0.3, 0.17, -0.07))
                fc.append([root + (tip - root) * q + np.array((0.0, 0.0, 0.04 * math.sin(q * math.pi))) for q in np.linspace(0, 1, 6)])
                fr.append([0.035 * (1 - q * 0.85) for q in np.linspace(0, 1, 5)])
            self.rigid.append((self._tube_obj("%s_hclaw%s" % (pid, sx), hc, hr, self.m_claw, col, 8), "hand" + sx, None))
            self.rigid.append((self._tube_obj("%s_fclaw%s" % (pid, sx), fc, fr, self.m_claw, col, 8), "foot" + sx, None))

    def _build_fur(self, pid, rng, col, me, jme):
        nprng = np.random.default_rng(rng.randrange(1 << 30))

        def keep(P, N):
            return ~_bare(P)
        P, N = FX.sample_surface(me, 30000, rng, keep)
        Ph, Nh = FX.sample_surface(me, 5000, rng, lambda P, N: keep(P, N) & (P[:, 2] > 3.45) & (P[:, 1] > 0.2))
        P, N = np.concatenate([P, Ph]), np.concatenate([N, Nh])
        x, y, z = P[:, 0], P[:, 1], P[:, 2]
        n = len(P)
        L = np.full(n, 0.3)
        L = np.where((z > 2.45) & ((y < 0.35) | (np.abs(x) > 0.7)), 0.52, L)        # mane over shoulders / back
        L = np.where((np.abs(x) > 1.0) & (z > 1.35) & (z < 2.05), 0.5, L)            # forearm cuffs
        L = np.where((z > 0.14) & (z < 0.72), 0.44, L)                                # shaggy boots
        L = np.where((z > 3.42) & (y > 0.25), 0.4, L)                                 # shaggy crown
        L = np.where((z > 3.42) & (y > 0.25) & (np.abs(x) > 0.25), 0.3, L)            # cheek ruff
        L = np.where((z > 3.8) & (y > 0.92), 0.13, L)                                 # brow fringe
        L = np.where(((np.abs(x) > 1.05) & (z < 1.3)) | (z < 0.2), 0.1, L)           # paws, feet
        L = np.where((y > 0.45) & (z > 1.8) & (z < 2.6) & (np.abs(x) < 0.5), 0.26, L)  # belly
        clump = 0.85 + 0.3 * np.sin(x * 9.0 + 1.3) * np.sin(y * 7.0 + 0.4) * np.sin(z * 8.0)
        L = L * clump * nprng.uniform(0.72, 1.25, n)
        comb = np.tile((0.0, -0.18, -0.85), (n, 1))
        head = (z > 3.42) & (y > 0.25)
        comb[head] = (0.0, -0.35, 0.05)
        D = N * np.where(head, 1.0, 0.5)[:, None] + comb + nprng.normal(0.0, 0.18, (n, 3))
        D /= np.linalg.norm(D, axis=1, keepdims=True)
        W = np.where(head, 0.016, 0.026) * nprng.uniform(0.7, 1.3, n)
        P = P - N * 0.01                                                             # roots under the skin
        idx, w = FX.skin_weights(P, skin_segs(), len(ORDER))
        self.fur = FX.Fur("%s_fur" % pid, P, N, D, L, W, idx, w, self.m_fur, col, self.root, rows=6, curl=0.4, lags=[0.0, 0.025, 0.05, 0.08, 0.11, 0.15],
                          seed=seed_of(rng))
        # beard on the jaw (rigid on the jaw bone, still lagging)
        Pj, Nj = FX.sample_surface(jme, 2200, rng, lambda P, N: (N[:, 2] < 0.25) & (P[:, 1] < 1.12))
        nj = len(Pj)
        Dj = Nj * 0.4 + np.tile((0.0, 0.25, -0.9), (nj, 1)) + nprng.normal(0.0, 0.15, (nj, 3))
        Dj /= np.linalg.norm(Dj, axis=1, keepdims=True)
        Lj = nprng.uniform(0.18, 0.38, nj)
        idxj = np.full((nj, 1), BI["jaw"])
        wj = np.ones((nj, 1))
        self.beard = FX.Fur("%s_beard" % pid, Pj - Nj * 0.008, Nj, Dj, Lj, nprng.uniform(0.015, 0.03, nj), idxj, wj,
                            self.m_beard, col, self.root, rows=5, curl=0.25, seed=seed_of(rng))
        # frost beads riding a few hundred tips of the long upper fur
        cand = np.nonzero((z > 2.3) | (np.abs(x) > 1.0))[0]
        self.bead_ix = nprng.choice(cand, size=min(420, len(cand)), replace=False)
        self.beads = FX.Blobs("%s_frost" % pid, len(self.bead_ix), self.m_ice, col, self.root, sub=0,
                              squash=(1.0, 1.0, 1.6), seed=seed_of(rng))
        self.bead_r = nprng.uniform(0.008, 0.022, len(self.bead_ix))

    def _build_lights(self, pid, col):
        s = self.s
        rl = bpy.data.lights.new("%s_rim" % pid, "AREA")
        rl.shape, rl.size, rl.energy = "DISK", 4.5, 0.0
        rl.color = hex_rgb("#b9dcff")
        rl.volume_factor = 0.0
        self.rim = _link(bpy.data.objects.new("%s_rim" % pid, rl), col, self.root)
        self.rim.location = (0.4, -4.2, 6.4)
        self.rim.rotation_euler = (Vector((0.0, 0.6, 2.9)) - Vector(self.rim.location)).to_track_quat("-Z", "Y").to_euler()
        el = bpy.data.lights.new("%s_eye_light" % pid, "POINT")
        el.color, el.energy, el.shadow_soft_size, el.volume_factor = hex_rgb("#7fe6ff"), 0.0, 0.05, 0.25
        self.eye_light = _link(bpy.data.objects.new("%s_eye_light" % pid, el), col, self.root)
        ml = bpy.data.lights.new("%s_maw_light" % pid, "POINT")
        ml.color, ml.energy, ml.shadow_soft_size, ml.volume_factor = hex_rgb("#8ee8ff"), 0.0, 0.12, 0.0
        self.maw_light = _link(bpy.data.objects.new("%s_maw_light" % pid, ml), col, self.root)

    def _build_fx(self, pid, rng, col):
        e, s = self.e, self.s
        self.ev = RIG.events(e)
        nprng = np.random.default_rng(rng.randrange(1 << 30))
        # ---- breath: three puffs every exhale (one per 2.6 s), a long burst on the roar
        specs = []
        tb = -2.0
        while tb < 40.0:
            for k in range(3):
                specs.append((tb + 0.14 * k, 1.8, 0.9, 0.07, 0.32))
            tb += 2.6
        if "roar" in self.ev:
            for k in range(26):
                specs.append((self.ev["roar"] + 0.035 * k, 1.6, 2.4 - 0.05 * k, 0.07, 0.36))
        self.puff = []
        for t0, life, speed, r0, r1 in specs:
            P = RIG.pose(e, t0)
            o = np.array(pieces.to_world(P, P["live"]["breath"]))
            hd = P["bones"]["head"]
            fwd = np.array(RIG.apply(hd, (0.0, 1.0, 3.4))) - np.array(RIG.apply(hd, (0.0, 0.0, 3.4)))
            fwd = np.array(P["R"]) @ (fwd / np.linalg.norm(fwd))
            v = (fwd + nprng.normal(0.0, 0.25, 3) + np.array((0.0, 0.0, 0.15))) * speed * math.sqrt(s)
            self.puff.append((t0, life, o, v, r0 * s, r1 * s))
        self.steam = FX.Blobs("%s_steam" % pid, len(self.puff), self.m_steam, col, None, sub=2, seed=seed_of(rng))
        # ---- ground: snow or water
        wz = self.floor
        if self.on_water:
            self.m_deb = FX.solid_fx_material("%s_spray" % pid, "#dcecf6", rough=0.05, coat=1.0)
            from ..centerpiece import _fx_material, _ripple_mask, _foam_mask
            ring_m = _fx_material("%s_ripple" % pid, "#6d8296", 0.03, _ripple_mask)
            self.m_cloud = FX.puff_material("%s_mist" % pid, "#dfeaf2", dens=0.5)
            self.foam_m = _fx_material("%s_foam" % pid, "#d5e0e6", 0.4, _foam_mask)
        else:
            self.m_deb = FX.solid_fx_material("%s_snowchunk" % pid, "#f6f9fc", rough=0.7, sss=0.7,
                                              emit="#dfefff", emit_k=0.08, sparkle=1.2)
            from ..centerpiece import _fx_material
            ring_m = _fx_material("%s_powder" % pid, "#eef4fa", 0.9, FX.powder_ring_mask)
            self.m_cloud = FX.puff_material("%s_powder_puff" % pid, "#eef4fb", dens=0.75)
        self.rings = [FX.annulus("%s_ring%d" % (pid, k), 0.5 if not self.on_water else 0.9, 128, 4, ring_m, col)
                      for k in range(6)]
        self.foam = []
        if self.on_water:
            self.foam = [FX.annulus("%s_foam%d" % (pid, k), 0.45, 64, 5, self.foam_m, col) for k in range(2)]
        # back snow (rides the hunched back, sloughs off on the rise) and kicked snow at the step
        bspecs, self.back = [], None
        if "rise" in self.ev and not self.on_water:
            V = self.rest
            cand = np.nonzero((V[:, 2] > 2.4) & (V[:, 1] < 0.45) & (np.abs(V[:, 0]) < 1.0))[0]
            pick = nprng.choice(cand, size=min(170, len(cand)), replace=False)
            self.back = {"p": V[pick], "idx": self.idx[pick], "w": self.w[pick],
                         "r": nprng.uniform(0.05, 0.16, len(pick)) * s}
        self.cloud_specs = []
        events = []
        if "rise" in self.ev:
            events.append(("rise", self.ev["rise"], 1.0))
        if "step" in self.ev:
            events.append(("step", self.ev["step"], 1.0))
        for name, te, k in events:
            P = RIG.pose(e, te)
            if name == "step":
                foot = np.array(pieces.to_world(P, P["live"]["foot_r"]))
                foot[2] = wz
                n = 110
                for _ in range(n):
                    a = nprng.uniform(0, 2 * math.pi)
                    o = foot + np.array((math.cos(a), math.sin(a), 0.0)) * nprng.uniform(0.2, 0.5) * s
                    o[2] = wz + 0.05
                    vh = nprng.uniform(0.6, 2.6) * math.sqrt(s)
                    v = np.array((math.cos(a) * vh, math.sin(a) * vh, nprng.uniform(1.5, 4.2) * math.sqrt(s)))
                    bspecs.append((te + nprng.uniform(0.0, 0.08), o, v, nprng.uniform(0.025, 0.07) * s))
                for j in range(9):
                    a = 2 * math.pi * j / 9
                    self.cloud_specs.append((te + 0.04 * j, 2.2, foot + np.array((math.cos(a), math.sin(a), 0.1)) * 0.5 * s,
                                             np.array((math.cos(a) * 1.2, math.sin(a) * 1.2, 0.6)) * s, 0.25 * s, 1.0 * s))
                self.ring_events = getattr(self, "ring_events", []) + [(te, foot[:2], 1.0), (te + 0.25, foot[:2], 0.7)]
            else:
                c = np.array(pieces.to_world(P, (0.0, 0.3, 0.0)))
                c[2] = wz
                for j in range(12):
                    a = 2 * math.pi * j / 12
                    self.cloud_specs.append((te + 0.05 * j, 2.6, c + np.array((math.cos(a) * 1.3, math.sin(a) * 1.3, 0.2)) * s,
                                             np.array((math.cos(a), math.sin(a), 0.35)) * 0.9 * s, 0.35 * s, 1.3 * s))
                self.ring_events = getattr(self, "ring_events", []) + [(te, c[:2], 1.4)]
                if self.on_water:
                    for _ in range(120):
                        a = nprng.uniform(0, 2 * math.pi)
                        o = c + np.array((math.cos(a) * 1.1, math.sin(a) * 0.9, 0.0)) * s
                        o[2] = wz + 0.05
                        v = np.array((math.cos(a) * nprng.uniform(0.5, 2.0), math.sin(a) * nprng.uniform(0.5, 2.0),
                                      nprng.uniform(2.0, 5.0))) * math.sqrt(s)
                        bspecs.append((te + nprng.uniform(0.0, 0.4), o, v, nprng.uniform(0.02, 0.05) * s))
        self.ring_events = getattr(self, "ring_events", [])
        self.debris = FX.Ballistic(bspecs, wz, rest=not self.on_water, life=6.0) if bspecs else None
        nb = (len(bspecs) if bspecs else 0) + (len(self.back["p"]) if self.back else 0)
        self.deb = FX.Blobs("%s_debris" % pid, max(1, nb), self.m_deb, col, None, sub=1, squash=(1.0, 0.85, 0.7),
                            seed=seed_of(rng)) if nb else None
        self.back_launch = None
        if self.back is not None:
            te = self.ev["rise"]
            P = RIG.pose(e, te)
            R, Jr, Jp = FX.bone_arrays(P["bones"], ORDER)
            loc = FX.lbs(self.back["p"], self.back["idx"], self.back["w"], R, Jr, Jp)
            o = np.array([pieces.to_world(P, tuple(p)) for p in loc])
            o[:, 2] += 0.08 * s
            out = o - np.array(pieces.to_world(P, (0.0, 0.0, o[:, 2].mean() / s)))
            out[:, 2] = 0.0
            out /= np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-6)
            v = (out * nprng.uniform(0.4, 1.8, (len(o), 1)) + np.array((0.0, 0.0, 1.0)) * nprng.uniform(0.4, 2.2, (len(o), 1)))
            v *= math.sqrt(s)
            t0 = te + nprng.uniform(0.0, 0.35, len(o))
            self.back_launch = FX.Ballistic(list(zip(t0, o, v, self.back["r"])), wz, rest=True, life=8.0)
        self.clouds = FX.Blobs("%s_clouds" % pid, max(1, len(self.cloud_specs)), self.m_cloud, col, None, sub=2,
                               seed=seed_of(rng)) if self.cloud_specs else None
        # footprints and knuckle marks (snow only): where it crouched, and where the step lands
        self.prints = []
        if not self.on_water:
            m_print = self._print_material(pid)
            t_start = float((e.get("rise") or {}).get("at", 0.0)) - 0.01
            P0 = RIG.pose(e, t_start)
            for sx in ("_l", "_r"):
                fp = np.array(pieces.to_world(P0, RIG.apply(P0["bones"]["foot" + sx], _sd((0.53, 0.2, 0.0), 1 if sx == "_l" else -1))))
                self.prints.append(self._print(pid, m_print, col, fp, P0, 1.0, 0.0, -1.0))
            if e.get("rise"):
                for sx in ("_l", "_r"):
                    hp = np.array(pieces.to_world(P0, P0["bones"]["hand" + sx][2]))
                    self.prints.append(self._print(pid, m_print, col, hp, P0, 0.8, -1.0, -1.0, toes=4, claw=False))
            if "step" in self.ev:
                P1 = RIG.pose(e, self.ev["step"] + 0.4)
                fp = np.array(pieces.to_world(P1, RIG.apply(P1["bones"]["foot_r"], (-0.53, 0.2, 0.0))))
                self.prints.append(self._print(pid, m_print, col, fp, P1, 1.0, self.ev["step"], -1.0))

    def _print_material(self, pid):
        m, nt, bsdf = _new_mat("%s_print" % pid)
        co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
        X, Y, Z = _xyz(nt, co)
        deep = _maprange(nt, Z, 0.0, -0.06)
        n = _tnoise(nt, co, 14.0, 4.0)
        c = _mix(nt, deep, rgba("#eef4fa"), rgba("#9fb6d0"))
        nt.links.new(c, bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.7
        bsdf.inputs["Subsurface Weight"].default_value = 0.5
        bsdf.inputs["Subsurface Radius"].default_value = (0.5, 0.7, 1.0)
        bsdf.inputs["Subsurface Scale"].default_value = 0.05
        nt.links.new(_bump(nt, n, 0.6, 0.02), bsdf.inputs["Normal"])
        sp = _maprange(nt, _tvor(nt, co, 120.0), 0.0, 0.05, 1.0, 0.0)
        bsdf.inputs["Emission Color"].default_value = rgba("#ffffff")
        nt.links.new(_math(nt, "MULTIPLY", sp, 1.5), bsdf.inputs["Emission Strength"])
        return m

    def _print(self, pid, mat, col, p, P, size, t_on, t_off, toes=3, claw=True):
        s = self.s
        ob = FX.footprint_obj("%s_print%d" % (pid, len(self.prints)), mat, col, length=0.62 * size, width=0.38 * size,
                              toes=toes, claw=claw)
        ob.location = (float(p[0]), float(p[1]), self.ground + 0.012)
        ob.rotation_euler = (0.0, 0.0, P["rot"][2])
        ob.scale = (s, s, s)
        ob.visible_shadow = False
        return (ob, t_on)

    # ------------------------------------------------------------------------------------------- update
    def place(self, t):
        P = RIG.pose(self.e, t)
        self.root.location = P["loc"]
        self.root.rotation_euler = P["rot"]
        self.root.scale = P["scale"]
        return P

    def update(self, t, cam_pos=None):
        self.last_t = t
        P = self.place(t)
        if cam_pos is None:                       # spring warm-up pass: everything here is analytic
            return P
        b = P["beats"]
        R, Jr, Jp = FX.bone_arrays(P["bones"], ORDER)
        FX._set_co(self.body, FX.lbs(self.rest, self.idx, self.w, R, Jr, Jp))
        for ob, bn, L in self.rigid:
            ob.matrix_basis = FX.rigid_matrix(P["bones"][bn], L)
        self._update_eyes(P, cam_pos)
        pose_fn = lambda tt: RIG.pose(self.e, tt)                     # noqa: E731
        self.fur.update(t, pose_fn, ORDER, self.s, wind=0.035, floor=0.01, gravity=0.55)
        self.beard.update(t, pose_fn, ORDER, self.s, wind=0.03, gravity=0.4)
        tips = self.fur.cur[self.bead_ix, -1]
        sub = self.fur.cur[self.bead_ix, -2]
        self.beads.set(tips - (tips - sub) * 0.15, self.bead_r, np.ones(len(self.bead_ix)))
        self._update_glow(t, P, b)
        self._update_fx(t, P, b)
        return P

    def _update_eyes(self, P, cam_pos):
        head = P["bones"]["head"]
        Rh = np.array(head[0])
        cl = np.array(P["R"]).T @ (np.array(cam_pos) - np.array(P["loc"])) / self.s
        for ey in self.eyes:
            c = np.array(RIG.apply(head, ey["c"]))
            d = Rh.T @ (cl - c)
            lim = math.radians(24.0)
            yaw = max(-lim, min(lim, math.atan2(-d[0], max(1e-3, d[1]))))
            pit = max(-lim, min(lim, math.atan2(d[2], max(1e-3, math.hypot(d[0], d[1])))))
            L = (Matrix.Translation(ey["c"]) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(pit, 4, "X")
                 @ Matrix.Scale(ey["r"], 4))
            ey["ob"].matrix_basis = FX.rigid_matrix(head, L)

    def _update_glow(self, t, P, b):
        s = self.s
        stand = max(0.0, min(1.0, 1.0 - b["h"]))
        roar = max(0.0, b["roar"])
        blink = 1.0 - 0.9 * max(0.0, math.sin(2 * math.pi * 0.23 * t + 1.0)) ** 60
        g = (0.55 + 0.45 * stand + 0.8 * roar) * blink
        FX.knob(self.knob_mats, "IRIS_GLOW", 7.0 * g)
        FX.knob(self.knob_mats, "CRACK_GLOW", 0.25 + 1.6 * roar + 0.2 * stand)
        FX.knob(self.knob_mats, "MAW_GLOW", 0.3 + 5.0 * max(0.0, b["jaw"]))
        FX.knob(self.knob_mats, "ICE_GLOW", 0.3 + 0.8 * roar)
        face = P["live"]["face"]
        hd = P["bones"]["head"]
        self.eye_light.location = RIG.apply(hd, (0.0, 1.45, 3.78))
        self.eye_light.data.energy = 9.0 * s * s * g
        self.maw_light.location = RIG.apply(hd, (0.0, 1.0, 3.33))
        self.maw_light.data.energy = 30.0 * s * s * max(0.0, b["jaw"])
        self.maw_light.hide_render = bool(b["jaw"] <= 0.02)
        k = 0.2 + 0.8 * smooth(stand)
        self.rim.data.energy = 1500.0 * s * s * k

    def _update_fx(self, t, P, b):
        s = self.s
        # breath
        C, r, a = [], [], []
        for t0, life, o, v, r0, r1 in self.puff:
            tau = t - t0
            if tau <= 0.0 or tau >= life:
                C.append(o - np.array((0.0, 0.0, 50.0)))
                r.append(0.001)
                a.append(0.0)
                continue
            dr = 1.0 - math.exp(-tau / 0.7)
            C.append(o + v * 0.7 * dr + np.array((0.0, 0.0, 0.22 * tau * s)))
            r.append(r0 + (r1 - r0) * (1.0 - math.exp(-tau / 0.7)))
            a.append(smooth(tau / 0.1) * (1.0 - tau / life) ** 2.2 * 0.42)
        self.steam.set(np.array(C), np.array(r), np.array(a))
        # powder / mist clouds
        if self.clouds is not None:
            C, r, a = [], [], []
            for t0, life, o, v, r0, r1 in self.cloud_specs:
                tau = t - t0
                if tau <= 0.0 or tau >= life:
                    C.append(o - np.array((0.0, 0.0, 50.0)))
                    r.append(0.001)
                    a.append(0.0)
                    continue
                dr = 1.0 - math.exp(-tau / 0.6)
                C.append(o + v * 0.6 * dr + np.array((0.0, 0.0, 0.15 * tau)))
                r.append(r0 + (r1 - r0) * dr)
                a.append(smooth(tau / 0.15) * (1.0 - tau / life) ** 1.4 * 0.7)
            self.clouds.set(np.array(C), np.array(r), np.array(a))
        # debris: snow riding the back until it sloughs off, kicked snow / spray
        if self.deb is not None:
            parts = []
            if self.back is not None:
                bp, br, ba, bs = self.back_launch.at(t)
                pre = t < self.back_launch.t0
                if pre.any():
                    R, Jr, Jp = FX.bone_arrays(P["bones"], ORDER)
                    loc = FX.lbs(self.back["p"][pre], self.back["idx"][pre], self.back["w"][pre], R, Jr, Jp)
                    loc[:, 2] += 0.06
                    bp[pre] = np.array([pieces.to_world(P, tuple(p)) for p in loc])
                    br[pre] = self.back["r"][pre]
                    ba[pre] = 1.0
                    bs[pre] = 0.0
                parts.append((bp, br, ba, bs))
            if self.debris is not None:
                parts.append(self.debris.at(t))
            self.deb.set(np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts]),
                         np.concatenate([p[2] for p in parts]), np.concatenate([p[3] for p in parts]))
        # rings: powder (snow) or ripples (water)
        for k, ring in enumerate(self.rings):
            if k < len(self.ring_events):
                te, xy, mag = self.ring_events[k]
                tau = t - te
                ok = 0.0 < tau < 3.0
                Rr = (0.6 + 3.2 * max(0.0, tau) ** 0.7) * s * mag
                FX.put_ring(ring, xy, self.floor + 0.02, Rr, (1.0 - tau / 3.0) ** 1.5 * 0.85 if ok else 0.0)
            elif self.on_water:
                ph = (t * 0.2 + k / 3.0) % 1.0
                c = pieces.to_world(P, (0.0, 0.2, 0.0))
                FX.put_ring(ring, c[:2], self.floor + 0.01, (1.4 + 4.0 * ph) * s, 0.3 * (1 - ph) ** 1.5 * min(1.0, ph * 8))
            else:
                ring.hide_render = True
        for k, f in enumerate(self.foam):
            sx = "_l" if k == 0 else "_r"
            fp = pieces.to_world(P, P["bones"]["shin" + sx][2])
            FX.put_ring(f, fp[:2], self.floor + 0.015, 0.7 * s, 0.6 + 0.2 * math.sin(t * 2.0 + k))
        for ob, t_on in self.prints:
            ob.hide_render = bool(t < t_on)


def seed_of(rng):
    return rng.randrange(1 << 30)


BUILDER = SnowBeast
