"""giant_wolf, the Blender half (rig and entry keys: scenekit/kinds/giant_wolf.py).

A huge, starved wolf. Body: metaballs meshed once in the rest pose (deep keel chest, tucked waist, rib hoops
standing proud on the flanks, knobbed spine) and skinned every frame with the rig's analytic bones; the
upper lips and the nose ride their own bones so the snarl really peels the lips off the fangs and wrinkles
the muzzle. Over it ~24,000 layered fur cards: short and sparse over the ribs (so they show), long hackles
along the spine, a heavy neck ruff and cheek fringe, a bushy tail; rows read the pose progressively
earlier so the ruff and tail lag and settle. Glowing amber eyes that track the lens, wet black nose, ears
that pin back late, fangs, drool strands that swing and drip. Ground: paw prints and dust puffs where each
paw lands (ripples, splashes and foam around the legs on water). Lights: a cold rim that comes up as it
steps into view, an amber eye glow, a dull ember glow in the throat on the snarl and howl.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from .. import pieces
from ..centerpiece import (HeroPiece, _Tubes, _bump, _link, _maprange, _math, _mix, _new_mat, _tnoise, _xyz,
                           iris_material)
from ..common import hex_rgb, rgba, smooth, wave
from ..kinds import giant_wolf as RIG
from . import _fx_c as FX
from .snow_beast import mouth_material

ORDER = RIG.BONES
BI = {n: i for i, n in enumerate(ORDER)}
J = RIG.J
MZ = RIG.MZ


def _sd(v, sg):
    return (v[0] * sg, v[1], v[2])


def _chest_x(y, z):
    """Half width of the rest rib-cage ellipsoid at (y, z) (for laying the rib hoops on it)."""
    q = 1.0 - ((y - 0.55) / 0.95) ** 2 - ((z - 2.48) / 0.6) ** 2
    return 0.46 * math.sqrt(max(0.0, q))


def body_elems():
    E = [("ELLIPSOID", (0.0, 0.55, 2.48), 1.0, (0.44, 0.95, 0.6)),      # deep keel chest
         ("ELLIPSOID", (0.0, 0.95, 2.86), 1.0, (0.4, 0.55, 0.36)),      # withers
         ("ELLIPSOID", (0.0, -0.6, 2.64), 1.0, (0.27, 0.9, 0.27)),      # starved tucked waist
         ("ELLIPSOID", (0.0, -1.85, 2.56), 1.0, (0.38, 0.55, 0.4)),     # croup
         ("CAPSULE", (0.0, 1.15, 2.86), 0.31, (0.0, 2.08, 3.44)),       # neck
         ("ELLIPSOID", (0.0, 2.4, 3.66), 1.0, (0.33, 0.42, 0.31)),      # skull
         ("ELLIPSOID", (0.0, 2.7, 3.8), 1.0, (0.2, 0.12, 0.06)),        # brow
         ("ELLIPSOID", MZ((0.0, 3.02, 3.47)), 1.0, (0.19, 0.36, 0.16)), # muzzle
         ("CAPSULE", (0.0, 2.7, 3.58), 0.12, MZ((0.0, 3.3, 3.5))),       # nasal bridge
         ("BALL", MZ((0.0, 3.47, 3.45)), 0.09)]                         # nose
    for k in range(18):                                                 # knobbed spine
        y = -2.3 + 0.2 * k
        z = 2.92 if y < 0.4 else 2.92 + 0.12 * (y - 0.4)
        E.append(("BALL", (0.0, y, z + (0.02 if y > -1.3 else 0.0)), 0.055))
    for sg in (1.0, -1.0):
        E += [("BALL", (sg * 0.21, 2.6, 3.52), 0.17),                     # cheeks / masseter
              ("BALL", (sg * 0.11, MZ((0.0, 3.05, 0.0))[1], 3.37), 0.095),  # flews
              ("BALL", (sg * 0.3, 1.0, 2.86), 0.2),                      # shoulder blade
              ("CAPSULE", _sd(J["sh"], sg), 0.16, _sd(J["el"], sg)),
              ("ELLIPSOID", (sg * 0.42, 0.86, 2.0), 1.0, (0.15, 0.2, 0.36)),
              ("CAPSULE", _sd(J["el"], sg), 0.11, _sd(J["wr"], sg)),
              ("ELLIPSOID", (sg * 0.45, 0.72, 1.15), 1.0, (0.12, 0.14, 0.28)),     # forearm muscle
              ("CAPSULE", _sd(J["wr"], sg), 0.085, (sg * 0.44, 1.06, 0.12)),
              ("ELLIPSOID", (sg * 0.44, 1.16, 0.08), 1.0, (0.12, 0.16, 0.075)),
              ("ELLIPSOID", (sg * 0.34, -1.72, 2.05), 1.0, (0.2, 0.36, 0.5)),       # thigh
              ("CAPSULE", _sd(J["hip"], sg), 0.15, _sd(J["kn"], sg)),
              ("CAPSULE", _sd(J["kn"], sg), 0.12, _sd(J["hock"], sg)),
              ("ELLIPSOID", (sg * 0.45, -1.62, 1.3), 1.0, (0.13, 0.2, 0.3)),       # gaskin
              ("CAPSULE", _sd(J["hock"], sg), 0.085, (sg * 0.44, -1.98, 0.12)),
              ("ELLIPSOID", (sg * 0.44, -1.9, 0.08), 1.0, (0.11, 0.15, 0.075))]
        for k in range(4):                                              # toes
            o = (k - 1.5) * 0.06
            E.append(("BALL", (sg * (0.44 + o), 1.27 - abs(o) * 0.4, 0.05), 0.05))
            E.append(("BALL", (sg * (0.44 + o), -1.78 - abs(o) * 0.4, 0.05), 0.045))
        for r in range(8):                                              # rib hoops on the flanks
            y0 = 1.05 - 0.15 * r
            pts = []
            for q in range(5):
                z = 2.86 - 0.17 * q
                y = y0 - 0.1 * q
                pts.append((sg * max(0.05, _chest_x(y, z) - 0.025), y, z))
            for a, b in zip(pts[:-1], pts[1:]):
                E.append(("CAPSULE", a, 0.042, b))
    E += [("CAPSULE", J["tail0"], 0.12, J["tail1"]), ("CAPSULE", J["tail1"], 0.085, J["tail2"]),
          ("CAPSULE", J["tail2"], 0.06, J["tail3"])]
    return E


def jaw_elems():
    E = [("BALL", MZ((0.0, 3.24, 3.26)), 0.085), ("ELLIPSOID", MZ((0.0, 2.95, 3.27)), 1.0, (0.14, 0.3, 0.085))]
    for sg in (1.0, -1.0):
        E.append(("CAPSULE", (sg * 0.14, 2.48, 3.32), 0.095, MZ((sg * 0.06, 3.22, 3.25))))
    return E


def skin_segs():
    S = [(BI["pelvis"], J["tail0"], J["spine"], 0.5), (BI["spine"], J["spine"], J["chest"], 0.42),
         (BI["chest"], J["chest"], (0.0, 1.2, 2.8), 0.6), (BI["neck"], J["neck"], J["head"], 0.36),
         (BI["head"], J["head"], MZ((0.0, 3.45, 3.45)), 0.34),
         (BI["tail1"], J["tail0"], J["tail1"], 0.16), (BI["tail2"], J["tail1"], J["tail2"], 0.12),
         (BI["tail3"], J["tail2"], (0.0, -4.6, 1.15), 0.09)]
    for sg, sx in ((1.0, "_l"), (-1.0, "_r")):
        S += [(BI["chest"], J["chest"], (sg * 0.3, 1.0, 2.86), 0.45),
              (BI["uarm" + sx], _sd(J["sh"], sg), _sd(J["el"], sg), 0.2),
              (BI["farm" + sx], _sd(J["el"], sg), _sd(J["wr"], sg), 0.12),
              (BI["fpaw" + sx], _sd(J["wr"], sg), (sg * 0.44, 1.3, 0.05), 0.12),
              (BI["thigh" + sx], _sd(J["hip"], sg), _sd(J["kn"], sg), 0.24),
              (BI["shin" + sx], _sd(J["kn"], sg), _sd(J["hock"], sg), 0.12),
              (BI["meta" + sx], _sd(J["hock"], sg), _sd(J["hpaw"], sg), 0.09),
              (BI["hpaw" + sx], (sg * 0.44, -1.98, 0.12), (sg * 0.44, -1.75, 0.05), 0.1)]
    return S


def _lip_mask(P):
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    return (y > 2.72) & (z < 3.44) & (z > 3.2) & (np.abs(x) > 0.035)


def _bare(P):
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    nc = MZ((0.0, 3.47, 3.45))
    nose = np.sqrt(x ** 2 + (y - nc[1]) ** 2 + (z - nc[2]) ** 2) < 0.115
    lips = _lip_mask(P) & (z < 3.33)
    soles = z < 0.07
    return nose | lips | soles


def _matte(m, base):
    """Raise the hide's roughness floor (a dry, dusty hide rather than glazed skin)."""
    for n in m.node_tree.nodes:
        if n.type == "MATH" and n.operation == "ADD" and any(l.to_socket.name == "Roughness" for l in n.outputs[0].links):
            n.inputs[1].default_value = base
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Specular IOR Level"].default_value = 0.28


def _drool_material(name):
    """Saliva: clear, glossy, a little milky; mostly transparent so it reads as wet strings, not icicles."""
    m, nt, bsdf = _new_mat(name)
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    bsdf.inputs["Base Color"].default_value = rgba("#cfd6d2")
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["Coat Weight"].default_value = 1.0
    nt.links.new(_maprange(nt, lw.outputs["Facing"], 0.0, 1.0, 0.25, 0.75), bsdf.inputs["Alpha"])
    return m


def fx_material(name, color, alpha, rough=0.85):
    """A flat print / stain decal: object-space noise breaks its edge and density."""
    m, nt, bsdf = _new_mat(name)
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    n = _tnoise(nt, co, 9.0, 4.0)
    bsdf.inputs["Base Color"].default_value = rgba(color)
    bsdf.inputs["Roughness"].default_value = rough
    nt.links.new(_math(nt, "MULTIPLY", _maprange(nt, n, 0.3, 0.6, 0.35, 1.0), _val_alpha(nt, name)),
                 bsdf.inputs["Alpha"])
    return m


def _val_alpha(nt, name):
    v = nt.nodes.new("ShaderNodeValue")
    v.name = v.label = "PRINT_A"
    v.outputs[0].default_value = 0.7
    return v.outputs[0]


class GiantWolf(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = entry.get("id", "giant_wolf")
        rng = random.Random(int(entry.get("seed", 23)))
        self.pid, self.s = pid, float(entry.get("scale", 1.0))
        pos = entry.get("pos") or [0, 0, 0]
        self.ground = float(pos[2])
        self.on_water = water_z is not None and self.ground < water_z - 0.05
        self.floor = water_z if self.on_water else self.ground
        # ---- materials
        self.m_skin = FX.hide_skin_material("%s_skin" % pid, base="#3b3835", tint="#57514a", crack="#ff9a3c",
                                            crack_node="WOLF_SCAR", coat=0.06, crack_k=0.0, pores=30.0)
        self.m_lip = FX.hide_skin_material("%s_lip" % pid, base="#140f10", tint="#3a1f22", crack="#ff7a2a",
                                           crack_node="WOLF_SCAR", coat=0.4, crack_k=0.0, pores=60.0)
        self.m_nose = FX.hide_skin_material("%s_nose" % pid, base="#080808", tint="#1c1a1a", crack="#ff7a2a",
                                            crack_node="WOLF_SCAR", coat=1.0, crack_k=0.0, pores=90.0)
        _matte(self.m_skin, 0.62)
        self.m_mouth = mouth_material("%s_mouth" % pid, glow="#ff8a2a")
        self.m_fur = FX.fur_material("%s_fur" % pid, ((0.0, "#161412"), (0.3, "#2f2a25"), (0.7, "#5a5249"),
                                                       (1.0, "#9a9083")), dirt="#4a3a2a", sheen=0.7, rough=0.66)
        self.m_ruff = FX.fur_material("%s_ruff" % pid, ((0.0, "#1a1714"), (0.4, "#3d362f"), (0.8, "#8a8172"),
                                                         (1.0, "#c4baa8")), dirt="#5a4a38", sheen=0.8, rough=0.6)
        self.m_tooth = FX.keratin_material("%s_tooth" % pid, ((0.0, "#4a2a26"), (0.15, "#b9ab8e"), (0.6, "#e2d8c0"),
                                                               (1.0, "#f4efe2")), rings=0.0)
        self.m_claw = FX.keratin_material("%s_claw" % pid, ((0.0, "#141312"), (0.7, "#2c2a28"), (1.0, "#6f6a62")),
                                          rings=8.0)
        self.m_drool = _drool_material("%s_drool" % pid)
        self.m_eye = iris_material("%s_eye" % pid, iris_in="#fff0a8", iris_mid="#ffb01e", iris_out="#8a3a00",
                                   glow=7.0)
        # ---- body (skinned), jaw (rigid)
        me = FX.metaball_mesh("%s_body" % pid, body_elems(), res=0.03)
        self.rest = FX.verts_of(me)
        self.idx, self.w = self._weights(self.rest)

        def body_slots(fc):
            sl = np.zeros(len(fc), int)
            sl[_lip_mask(fc) & (fc[:, 2] < 3.335)] = 1
            nc = MZ((0.0, 3.47, 3.45))
            sl[np.sqrt(fc[:, 0] ** 2 + (fc[:, 1] - nc[1]) ** 2 + (fc[:, 2] - nc[2]) ** 2) < 0.11] = 2
            sl[(fc[:, 1] > 2.6) & (fc[:, 2] < 3.36) & (np.abs(fc[:, 0]) < 0.1)] = 3
            return sl
        self.body = FX.mesh_obj("%s_body" % pid, me, [self.m_skin, self.m_lip, self.m_nose, self.m_mouth], col,
                                self.root, body_slots)
        sub = self.body.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 0, 1
        jme = FX.metaball_mesh("%s_jaw" % pid, jaw_elems(), res=0.022)
        self.jaw = FX.mesh_obj("%s_jaw" % pid, jme, [self.m_lip, self.m_mouth], col, self.root,
                               lambda fc: ((fc[:, 2] > 3.27) & (np.abs(fc[:, 0]) < 0.1)).astype(int))
        self.rigid = [(self.jaw, "jaw", None)]
        self._build_head(pid, rng, col)
        self._build_fur(pid, rng, col, me, jme)
        self._build_lights(pid, col)
        self._build_fx(pid, rng, col)
        self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(pid + "_") and m.use_nodes]

    def _weights(self, P):
        idx, w = FX.skin_weights(P, skin_segs(), len(ORDER))
        x, y, z = P[:, 0], P[:, 1], P[:, 2]
        lip = _lip_mask(P)
        a = np.clip((3.44 - z) / 0.09, 0.0, 1.0) * np.clip((y - 2.72) / 0.18, 0.0, 1.0) * lip
        side = np.where(x > 0, BI["lip_l"], BI["lip_r"])
        nose = (y > 2.9) & (z > 3.44) & (np.abs(x) < 0.2)
        an = np.clip((z - 3.44) / 0.08, 0.0, 1.0) * np.clip((y - 2.9) / 0.25, 0.0, 1.0) * nose * 0.7
        for i in np.nonzero(lip | nose)[0]:
            if lip[i]:
                idx[i] = (side[i], BI["head"], BI["jaw"])
                w[i] = (a[i], 1.0 - a[i], 0.0)
            else:
                idx[i] = (BI["nose"], BI["head"], BI["neck"])
                w[i] = (an[i], 1.0 - an[i], 0.0)
        return idx, w

    # ------------------------------------------------------------------------------------------- build
    def _surface_y(self, x, z, ymin=2.4):
        V = self.rest
        m = (np.abs(V[:, 0] - x) < 0.03) & (np.abs(V[:, 2] - z) < 0.03) & (V[:, 1] > ymin)
        return float(V[m, 1].max()) if m.any() else 2.86

    def _tube_obj(self, name, curves, radii, mat, col, sides=8):
        t = _Tubes(name, radii, sides, mat, col, self.root)
        t.set([np.asarray(c, float) for c in curves])
        return t

    def _build_head(self, pid, rng, col):
        self.eyes = []
        r = 0.058
        for sg in (1.0, -1.0):
            x, z = sg * RIG.EYE[0], RIG.EYE[2]
            y = self._surface_y(x, z) - 0.85 * r
            ob = _link(bpy.data.objects.new("%s_eye_%d" % (pid, len(self.eyes)), bpy.data.meshes.new("eye")), col,
                       self.root)
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
            bm.to_mesh(ob.data)
            bm.free()
            ob.data.materials.append(self.m_eye)
            ob.data.shade_smooth()
            self.eyes.append({"ob": ob, "c": (x, y, z), "r": r})
        # ears: thick tapered cones, cupped forward, rigid on their (lagging) ear bones
        for sg, sx in ((1.0, "_l"), (-1.0, "_r")):
            bm = bmesh.new()
            res = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.12, radius2=0.006, depth=0.46)
            for v in res["verts"]:
                cup = 0.04 if v.co.y > 0 else 0.0
                v.co = Vector((v.co.x, v.co.y * 0.6 - cup * (1.0 - abs(v.co.x) / 0.12), v.co.z + 0.2))
            M = Matrix.Translation(_sd(J["ear"], sg)) @ Matrix.Rotation(math.radians(-sg * 14), 4, "Y") \
                @ Matrix.Rotation(math.radians(-12), 4, "X")
            bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
            me = bpy.data.meshes.new("%s_ear%s" % (pid, sx))
            bm.to_mesh(me)
            bm.free()
            me.materials.append(self.m_lip)
            me.shade_smooth()
            eo = _link(bpy.data.objects.new(me.name, me), col, self.root)
            self.rigid.append((eo, "ear" + sx, None))
            self.ear_meshes = getattr(self, "ear_meshes", []) + [(me, "ear" + sx)]
        # teeth: upper incisors, long fangs, carnassial row (head); lower fangs and incisors (jaw)
        up, ur, lo, lr = [], [], [], []
        for sg in (1.0, -1.0):
            for k in range(3):
                root = np.array((sg * (0.022 + 0.03 * k), 3.38 - 0.02 * k, 3.33))
                up.append([root + np.array((0.0, 0.006 * q, -0.07 * q)) for q in np.linspace(0, 1, 4)])
                ur.append([0.014 * (1 - 0.6 * q) for q in np.linspace(0, 1, 3)])
            root = np.array((sg * 0.105, 3.24, 3.35))
            up.append([root + np.array((sg * 0.006 * q, 0.03 * q * q, -0.2 * q)) for q in np.linspace(0, 1, 6)])
            ur.append([0.03 * (1 - 0.85 * q) for q in np.linspace(0, 1, 5)])
            for k in range(5):
                root = np.array((sg * (0.13 + 0.008 * k), 3.08 - 0.12 * k, 3.36))
                L = 0.08 if k in (3,) else 0.05
                up.append([root + np.array((0.0, 0.0, -L * q)) for q in np.linspace(0, 1, 4)])
                up[-1][-1][1] += 0.01
                ur.append([0.022 * (1 - 0.6 * q) for q in np.linspace(0, 1, 3)])
            root = np.array((sg * 0.085, 3.2, 3.24))
            lo.append([root + np.array((sg * 0.004 * q, 0.02 * q * q, 0.17 * q)) for q in np.linspace(0, 1, 6)])
            lr.append([0.027 * (1 - 0.85 * q) for q in np.linspace(0, 1, 5)])
            for k in range(2):
                root = np.array((sg * (0.025 + 0.03 * k), 3.28, 3.25))
                lo.append([root + np.array((0.0, 0.004 * q, 0.06 * q)) for q in np.linspace(0, 1, 4)])
                lr.append([0.012 * (1 - 0.6 * q) for q in np.linspace(0, 1, 3)])
            for k in range(4):
                root = np.array((sg * (0.1 + 0.01 * k), 3.02 - 0.13 * k, 3.27))
                lo.append([root + np.array((0.0, 0.0, 0.05 * q)) for q in np.linspace(0, 1, 4)])
                lr.append([0.02 * (1 - 0.6 * q) for q in np.linspace(0, 1, 3)])
        up = [[np.array(MZ(p)) for p in c] for c in up]
        lo = [[np.array(MZ(p)) for p in c] for c in lo]
        self.rigid.append((self._tube_obj("%s_teeth_up" % pid, up, ur, self.m_tooth, col).ob, "head", None))
        self.rigid.append((self._tube_obj("%s_teeth_lo" % pid, lo, lr, self.m_tooth, col).ob, "jaw", None))
        for nm, c, sc, bn in (("throat", (0.0, 2.65, 3.37), (0.1, 0.25, 0.07), "head"),
                              ("tongue", (0.0, 2.95, 3.28), (0.08, 0.3, 0.025), "jaw")):
            bm = bmesh.new()
            bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=1.0)
            for v in bm.verts:
                v.co = Vector(MZ((c[0] + v.co.x * sc[0], c[1] + v.co.y * sc[1], c[2] + v.co.z * sc[2])))
            me = bpy.data.meshes.new("%s_%s" % (pid, nm))
            bm.to_mesh(me)
            bm.free()
            me.materials.append(self.m_mouth)
            me.shade_smooth()
            self.rigid.append((_link(bpy.data.objects.new(me.name, me), col, self.root), bn, None))
        # claws: four per paw, rigid on the paw bones
        for sx, sg in (("_l", 1.0), ("_r", -1.0)):
            for paw, yb in (("fpaw", 1.3), ("hpaw", -1.81)):
                cc, cr = [], []
                for k in range(4):
                    o = (k - 1.5) * 0.06
                    root = np.array((sg * (0.44 + o), yb - abs(o) * 0.4, 0.06))
                    cc.append([root + np.array((sg * o * 0.2 * q, 0.07 * q, -0.05 * q * q)) for q in np.linspace(0, 1, 5)])
                    cr.append([0.018 * (1 - 0.85 * q) for q in np.linspace(0, 1, 4)])
                self.rigid.append((self._tube_obj("%s_claw_%s%s" % (pid, paw, sx), cc, cr, self.m_claw, col).ob,
                                   paw + sx, None))
        # drool: strands from the lip corners and fang tips, hanging and swinging (rewritten each frame)
        self.drool_roots = [MZ(p) for p in ((0.13, 2.98, 3.29), (-0.13, 2.96, 3.29), (0.1, 3.22, 3.2),
                                            (-0.09, 3.26, 3.21), (0.0, 3.3, 3.2))]
        self.drool_len = [0.17, 0.11, 0.21, 0.14, 0.08]
        self.drool = _Tubes("%s_drool" % pid, [[0.008, 0.006, 0.004, 0.0035, 0.0035, 0.005, 0.008]] * 5, 6,
                            self.m_drool, col, self.root)

    def _build_fur(self, pid, rng, col, me, jme):
        nprng = np.random.default_rng(rng.randrange(1 << 30))
        P, N = FX.sample_surface(me, 26000, rng, lambda P, N: ~_bare(P))
        Ph, Nh = FX.sample_surface(me, 15000, rng, lambda P, N: ~_bare(P) & (P[:, 1] > 2.0) & (P[:, 2] > 3.28))
        P, N = np.concatenate([P, Ph]), np.concatenate([N, Nh])
        x, y, z = P[:, 0], P[:, 1], P[:, 2]
        n = len(P)
        L = np.full(n, 0.14)
        top = N[:, 2] > 0.35
        L = np.where(top & (np.abs(x) < 0.3) & (y > -2.4) & (y < 1.7), 0.26 + 0.18 * np.clip((y + 1.0) / 2.4, 0, 1), L)
        L = np.where((y > 1.0) & (y < 2.35) & (z > 2.45), 0.44, L)                      # neck ruff / mane
        L = np.where((y > 2.15) & (y < 2.7) & (z < 3.72) & (np.abs(x) > 0.17), 0.26, L)  # cheek fringe
        L = np.where((y > 2.45) & (z > 3.3), np.minimum(L, 0.13), L)                   # face
        L = np.where((y > MZ((0, 2.95, 0))[1]) & (z > 3.3), 0.06, L)                    # muzzle
        ribs = (np.abs(x) > 0.22) & (y > -0.35) & (y < 1.15) & (z > 2.0) & (z < 2.82)
        L = np.where(ribs, 0.035, L)                                                    # the ribs show
        L = np.where((z < 2.1) & (y > -1.3) & (y < 0.9) & (N[:, 2] < -0.3), 0.2, L)      # belly fringe
        L = np.where(z < 1.55, 0.06, L)                                                 # lean legs
        L = np.where((z < 1.9) & (z > 1.4) & (y < -1.3), 0.16, L)                       # hock feathering
        tail = y < -2.45
        L = np.where(tail, 0.46, L)
        clump = 0.85 + 0.3 * np.sin(x * 11.0 + 1.3) * np.sin(y * 6.0 + 0.4) * np.sin(z * 9.0)
        L = L * clump * nprng.uniform(0.75, 1.25, n)
        comb = np.tile((0.0, -0.85, -0.25), (n, 1))
        comb[tail] = (0.0, -0.6, -0.55)
        comb[(y > 1.0) & (y < 2.35)] = (0.0, -0.55, -0.5)
        face = (y > 2.1) & (z > 3.28)
        comb[face] = (0.0, -1.0, 0.05)
        D = N * np.where(tail, 0.9, np.where(face, 0.55, 0.35))[:, None] + comb + nprng.normal(0.0, 0.16, (n, 3))
        D /= np.linalg.norm(D, axis=1, keepdims=True)
        W = np.where(face, 0.024, 0.03) * nprng.uniform(0.7, 1.3, n)
        mane = ((y > 1.0) & (y < 2.35) & (z > 2.45)) | tail | (top & (np.abs(x) < 0.3) & (y > -0.6) & (y < 1.7))
        P = P - N * 0.008
        idx, w = self._weights(P)
        lags = [0.0, 0.03, 0.06, 0.1, 0.14, 0.19]
        self.fur = FX.Fur("%s_fur" % pid, P[~mane], N[~mane], D[~mane], L[~mane], W[~mane], idx[~mane], w[~mane],
                          self.m_fur, col, self.root, rows=5, curl=0.3, lags=lags[:5], seed=rng.randrange(1 << 30))
        self.ruff = FX.Fur("%s_ruff" % pid, P[mane], N[mane], D[mane], L[mane], W[mane] * 1.2, idx[mane], w[mane],
                           self.m_ruff, col, self.root, rows=6, curl=0.35, lags=lags, seed=rng.randrange(1 << 30))
        # short fur on the lower jaw and the backs of the ears (rigid on their bones, still lagging)
        Pj, Nj = FX.sample_surface(jme, 2500, rng, lambda P, N: (N[:, 2] < 0.45))
        Pe, Ne, Ie = [], [], []
        for em, bn in self.ear_meshes:
            a, b = FX.sample_surface(em, 700, rng, lambda P, N: N[:, 1] < 0.1)
            Pe.append(a)
            Ne.append(b)
            Ie.append(np.full(len(a), BI[bn]))
        Pe, Ne, Ie = np.concatenate(Pe), np.concatenate(Ne), np.concatenate(Ie)
        Px = np.concatenate([Pj, Pe])
        Nx = np.concatenate([Nj, Ne])
        nx = len(Px)
        cx = np.concatenate([np.tile((0.0, -0.8, -0.3), (len(Pj), 1)), np.tile((0.0, -0.2, 0.9), (len(Pe), 1))])
        Dx = Nx * 0.3 + cx + nprng.normal(0.0, 0.12, (nx, 3))
        Dx /= np.linalg.norm(Dx, axis=1, keepdims=True)
        Lx = np.concatenate([nprng.uniform(0.04, 0.1, len(Pj)), nprng.uniform(0.03, 0.07, len(Pe))])
        Ix = np.concatenate([np.full(len(Pj), BI["jaw"]), Ie])[:, None]
        self.fur_x = FX.Fur("%s_fur_jaw_ears" % pid, Px - Nx * 0.005, Nx, Dx, Lx, nprng.uniform(0.01, 0.018, nx), Ix,
                            np.ones((nx, 1)), self.m_fur, col, self.root, rows=4, curl=0.2, lags=lags[:4],
                            seed=rng.randrange(1 << 30))

    def _build_lights(self, pid, col):
        rl = bpy.data.lights.new("%s_rim" % pid, "AREA")
        rl.shape, rl.size, rl.energy = "DISK", 5.0, 0.0
        rl.color = hex_rgb("#bcd4ff")
        rl.volume_factor = 0.0
        self.rim = _link(bpy.data.objects.new("%s_rim" % pid, rl), col, self.root)
        self.rim.location = (-1.5, -6.5, 7.0)
        self.rim.rotation_euler = (Vector((0.0, 0.5, 3.0)) - Vector(self.rim.location)).to_track_quat("-Z", "Y").to_euler()
        el = bpy.data.lights.new("%s_eye_light" % pid, "POINT")
        el.color, el.energy, el.shadow_soft_size, el.volume_factor = hex_rgb("#ffab3a"), 0.0, 0.05, 0.25
        self.eye_light = _link(bpy.data.objects.new("%s_eye_light" % pid, el), col, self.root)
        ml = bpy.data.lights.new("%s_maw_light" % pid, "POINT")
        ml.color, ml.energy, ml.shadow_soft_size, ml.volume_factor = hex_rgb("#ff8a2a"), 0.0, 0.08, 0.0
        self.maw_light = _link(bpy.data.objects.new("%s_maw_light" % pid, ml), col, self.root)

    def _build_fx(self, pid, rng, col):
        e, s = self.e, self.s
        nprng = np.random.default_rng(rng.randrange(1 << 30))
        wz = self.floor
        self.strikes = RIG.events(e)
        from ..centerpiece import _fx_material, _ripple_mask, _foam_mask
        if self.on_water:
            self.m_deb = FX.solid_fx_material("%s_spray" % pid, "#dcecf6", rough=0.05, coat=1.0)
            ring_m = _fx_material("%s_ripple" % pid, "#6d8296", 0.03, _ripple_mask)
            self.m_cloud = FX.puff_material("%s_mist" % pid, "#dfeaf2", dens=0.4)
            foam_m = _fx_material("%s_foam" % pid, "#d5e0e6", 0.4, _foam_mask)
        else:
            self.m_deb = FX.solid_fx_material("%s_grit" % pid, "#4a4036", rough=0.9)
            ring_m = _fx_material("%s_dustring" % pid, "#8a7d6c", 0.9, FX.powder_ring_mask)
            self.m_cloud = FX.puff_material("%s_dust" % pid, "#9a8d7a", dens=0.55)
        # per strike: a print (land only), a dust puff or splash, a ring
        specs, clouds, self.ring_events = [], [], []
        for te, paw in self.strikes:
            P = RIG.pose(e, te + 0.02)
            p = np.array(pieces.to_world(P, P["bones"][paw][2]))
            p[2] = wz
            self.ring_events.append((te, p[:2], 0.5 if not self.on_water else 0.8))
            for j in range(6):
                a = 2 * math.pi * j / 6 + nprng.uniform(-0.3, 0.3)
                clouds.append((te + 0.02 * j, 1.6, p + np.array((math.cos(a) * 0.2, math.sin(a) * 0.2, 0.05)) * s,
                               np.array((math.cos(a) * 0.7, math.sin(a) * 0.7, 0.25)) * s, 0.08 * s, 0.45 * s))
            for _ in range(18 if self.on_water else 10):
                a = nprng.uniform(0, 2 * math.pi)
                vh = nprng.uniform(0.4, 1.4)
                v = np.array((math.cos(a) * vh, math.sin(a) * vh, nprng.uniform(1.0, 2.6))) * math.sqrt(s)
                specs.append((te + nprng.uniform(0.0, 0.05), p + np.array((0.0, 0.0, 0.04)), v,
                              nprng.uniform(0.012, 0.03) * s))
        # drool drips: drops let go of the strand ends during the snarl and the howl, and now and then at idle
        self.drips = []
        times = list(np.arange(0.7, 14.0, 2.3))
        for key in ("snarl", "howl"):
            k = e.get(key)
            if k:
                times += list(float(k["at"]) + float(k.get("dur", 2.0)) * np.linspace(0.15, 0.85, 5))
        for k, t0 in enumerate(sorted(times)):
            P = RIG.pose(e, t0)
            j = k % len(self.drool_roots)
            o = np.array(pieces.to_world(P, RIG.apply(P["bones"]["head" if j < 2 else "jaw"], self.drool_roots[j])))
            o[2] -= self.drool_len[j] * s * 0.9
            specs.append((t0, o, np.array((nprng.normal(0, 0.1), nprng.normal(0, 0.1), -0.2)), 0.018 * s))
        self.debris = FX.Ballistic(specs, wz, rest=not self.on_water, life=1.2) if specs else None
        self.deb = FX.Blobs("%s_grit" % pid, max(1, len(specs)), self.m_deb, col, None, sub=1, squash=(1.0, 0.9, 0.7),
                            seed=rng.randrange(1 << 30))
        self.cloud_specs = clouds
        self.clouds = FX.Blobs("%s_puffs" % pid, max(1, len(clouds)), self.m_cloud, col, None, sub=2,
                               seed=rng.randrange(1 << 30))
        self.rings = [FX.annulus("%s_ring%d" % (pid, k), 0.5, 96, 4, ring_m, col)
                      for k in range(max(4, len(self.ring_events)))]
        self.foam = []
        if self.on_water:
            self.foam = [FX.annulus("%s_foam%d" % (pid, k), 0.45, 48, 4, foam_m, col) for k in range(4)]
        # paw prints (land only): the four where it stands at the start, then one per strike
        self.prints = []
        if not self.on_water:
            pm = fx_material("%s_print" % pid, "#1c1814", 0.0)
            self.print_mat = pm
            P0 = RIG.pose(e, -1.0)
            for paw in ("fpaw_l", "fpaw_r", "hpaw_l", "hpaw_r"):
                self.prints.append(self._print(pid, col, pm, P0, paw, -1.0))
            for te, paw in self.strikes:
                self.prints.append(self._print(pid, col, pm, RIG.pose(e, te + 0.05), paw, te))

    def _print(self, pid, col, mat, P, paw, t_on):
        s = self.s
        bm = bmesh.new()
        for c, r, sc in (((0.0, 0.0), 0.075, (1.1, 0.9)), ((-0.06, 0.1), 0.032, (1, 1.2)), ((-0.02, 0.13), 0.032, (1, 1.2)),
                         ((0.02, 0.13), 0.032, (1, 1.2)), ((0.06, 0.1), 0.032, (1, 1.2))):
            res = bmesh.ops.create_circle(bm, cap_ends=True, segments=16, radius=r)
            for v in res["verts"]:
                v.co = Vector((c[0] + v.co.x * sc[0], c[1] + v.co.y * sc[1], 0.0))
        me = bpy.data.meshes.new("%s_print%d" % (pid, len(self.prints)))
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        ob = _link(bpy.data.objects.new(me.name, me), col)
        p = pieces.to_world(P, P["bones"][paw][2])
        ob.location = (p[0], p[1], self.ground + 0.006)
        ob.rotation_euler = (0.0, 0.0, P["rot"][2])
        ob.scale = (1.4 * s, 1.4 * s, 1.0)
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
        if cam_pos is None:
            return P
        b = P["beats"]
        R, Jr, Jp = FX.bone_arrays(P["bones"], ORDER)
        FX._set_co(self.body, FX.lbs(self.rest, self.idx, self.w, R, Jr, Jp))
        for ob, bn, L in self.rigid:
            ob.matrix_basis = FX.rigid_matrix(P["bones"][bn], L)
        self._update_eyes(P, cam_pos)
        pose_fn = lambda tt: RIG.pose(self.e, tt)                     # noqa: E731
        self.fur.update(t, pose_fn, ORDER, self.s, wind=0.02, floor=0.01, gravity=0.25)
        self.ruff.update(t, pose_fn, ORDER, self.s, wind=0.04, floor=0.01, gravity=0.3)
        self.fur_x.update(t, pose_fn, ORDER, self.s, wind=0.01, gravity=0.1)
        self._update_drool(t, P, b)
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
            lim = math.radians(22.0)
            yaw = max(-lim, min(lim, math.atan2(-d[0], max(1e-3, d[1]))))
            pit = max(-lim, min(lim, math.atan2(d[2], max(1e-3, math.hypot(d[0], d[1])))))
            L = (Matrix.Translation(ey["c"]) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Rotation(pit, 4, "X")
                 @ Matrix.Scale(ey["r"], 4))
            ey["ob"].matrix_basis = FX.rigid_matrix(head, L)

    def _update_drool(self, t, P, b):
        """Strands hang straight down in the root frame (it only yaws), lengthen in the snarl and howl, and
        swing behind the head: each point blends toward where the lip was a moment ago."""
        P1 = RIG.pose(self.e, t - 0.18)
        A, c = FX.root_delta(P, P1, self.s)
        grow = 1.0 + 0.8 * max(0.0, b["snarl"]) + 0.5 * max(0.0, b["howl"])
        curves = []
        for j, (r0, L) in enumerate(zip(self.drool_roots, self.drool_len)):
            bn = "head" if j < 2 else "jaw"
            p0 = np.array(RIG.apply(P["bones"][bn], r0))
            p1 = np.array(RIG.apply(P1["bones"][bn], r0)) @ A.T + c
            Ln = L * grow * (0.85 + 0.15 * math.sin(t * 1.7 + j))
            pts = []
            for q in np.linspace(0.0, 1.0, 8):
                lagp = p0 + (p1 - p0) * 0.8 * q ** 1.5
                sw = 0.02 * q * np.array((math.sin(t * 2.1 + j), math.cos(t * 1.6 + 2 * j), 0.0))
                pts.append(lagp + sw + np.array((0.0, 0.0, -Ln * q)))
            pts = np.array(pts)
            pts[:, 2] = np.maximum(pts[:, 2], 0.03)
            curves.append(pts)
        self.drool.set(curves)

    def _update_glow(self, t, P, b):
        s = self.s
        vis = b["visible"]
        blink = 1.0 - 0.95 * max(0.0, math.sin(2 * math.pi * 0.19 * t + 0.4)) ** 80
        g = (0.7 + 0.3 * vis + 0.5 * max(0.0, b["snarl"]) + 0.3 * max(0.0, b["howl"])) * blink
        FX.knob(self.knob_mats, "IRIS_GLOW", 8.0 * g)
        FX.knob(self.knob_mats, "MAW_GLOW", 0.15 + 1.6 * max(0.0, b["snarl"]) + 2.2 * max(0.0, b["howl"]))
        hd = P["bones"]["head"]
        self.eye_light.location = RIG.apply(hd, MZ((0.0, 3.25, 3.85)))
        self.eye_light.data.energy = 5.0 * s * s * g
        self.maw_light.location = RIG.apply(hd, MZ((0.0, 2.9, 3.32)))
        mw = max(0.0, b["snarl"]) * 0.5 + max(0.0, b["howl"])
        self.maw_light.data.energy = 12.0 * s * s * mw
        self.maw_light.hide_render = bool(mw <= 0.02)
        self.rim.data.energy = 1600.0 * s * s * smooth(vis)

    def _update_fx(self, t, P, b):
        s = self.s
        if self.debris is not None:
            p, r, a, st = self.debris.at(t)
            self.deb.set(p, r, a, st)
        C, r, a = [], [], []
        for t0, life, o, v, r0, r1 in self.cloud_specs:
            tau = t - t0
            if tau <= 0.0 or tau >= life:
                C.append(o - np.array((0.0, 0.0, 50.0)))
                r.append(0.001)
                a.append(0.0)
                continue
            dr = 1.0 - math.exp(-tau / 0.5)
            C.append(o + v * 0.5 * dr + np.array((0.0, 0.0, 0.1 * tau)))
            r.append(r0 + (r1 - r0) * dr)
            a.append(smooth(tau / 0.1) * (1.0 - tau / life) ** 1.6 * (0.55 if not self.on_water else 0.35))
        if C:
            self.clouds.set(np.array(C), np.array(r), np.array(a))
        for k, ring in enumerate(self.rings):
            if k < len(self.ring_events):
                te, xy, mag = self.ring_events[k]
                tau = t - te
                ok = 0.0 < tau < 2.5
                Rr = (0.3 + 2.2 * max(0.0, tau) ** 0.7) * s * mag
                FX.put_ring(ring, xy, self.floor + 0.015, Rr, (1.0 - tau / 2.5) ** 1.5 * 0.8 if ok else 0.0)
            else:
                ring.hide_render = True
        for k, f in enumerate(self.foam):
            paw = ("fpaw_l", "fpaw_r", "hpaw_l", "hpaw_r")[k]
            fp = pieces.to_world(P, P["bones"][paw][2])
            FX.put_ring(f, fp[:2], self.floor + 0.012, 0.42 * s, 0.55 + 0.2 * math.sin(t * 2.3 + k))
        for ob, t_on in self.prints:
            ob.hide_render = bool(t < t_on)


BUILDER = GiantWolf
