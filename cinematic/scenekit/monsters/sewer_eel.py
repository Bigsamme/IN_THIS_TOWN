"""The sewer eel (Blender side): a long armoured eel rearing out of black water, or out of a cracked floor.

Body: one tapered tube along the rig's spine (head -> tail tip), skinned in a slick olive hide with a pale
belly (by the tube's ventral side) and faint photophores. Over it ride overlapping armour plates (one shell
per two spine points, each wrapping the back and flanks and flaring at its rear edge like a scale, worn pale
at the rims with a glowing dorsal seam), a ridge of raked dorsal spines, and two rows of bioluminescent spots
down each flank that pulse in waves toward the tail. Head: an armoured wedge skull (signed-distance solid)
with a brow ridge, nostril pits and three glowing beady eyes per side, gill frills behind it (ribbed,
translucent fans that flare with the jaw and flutter), and the hero feature: a jaw that splits in FOUR
petals hinged round the mouth ring, each lined with wet pink gum and rows of needle teeth, opening onto a
throat that glows hot orange. Lights: a cold rim only once the body is out, a throat light that grows with the
jaw, a faint green flank light. Water: foam where the body pierces the surface (the tail humps too), breach
and strike spray; on the ground the same pit and rubble as the kraken.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from .. import pieces
from ..centerpiece import HeroPiece, _Solid, _link, _new_mat, _solid_obj, _tnoise, _val, _xyz, _bump, _sum
from ..common import hex_rgb, rgba, wave
from ..kinds import sewer_eel as RIG
from ..materials import _maprange, _math, _mix
from . import _b_fx as FX

EL = RIG.EL

HEAD = [
    ("u", (0.0, 0.1, 0.1), (0.72, 1.25, 0.5), 0.0),          # cranium
    ("u", (0.0, -0.55, 0.0), (0.62, 0.75, 0.56), 0.3),         # nape over the neck
    ("u", (0.0, 0.95, 0.05), (0.66, 0.7, 0.52), 0.3),          # snout to the mouth ring
    ("u", (0.0, 0.25, 0.45), (0.45, 1.0, 0.2), 0.25),          # brow / skull ridge
    ("u", (0.42, 0.55, 0.32), (0.26, 0.45, 0.16), 0.15),       # brow knobs over the eyes
    ("u", (-0.42, 0.55, 0.32), (0.26, 0.45, 0.16), 0.15),
    ("u", (0.0, 0.2, -0.38), (0.6, 0.9, 0.3), 0.3),            # throat pouch
    ("s", (0.0, 1.78, 0.0), (0.5, 0.42, 0.5), 0.12),           # the mouth socket the petals sit in
    ("s", (0.2, 1.35, 0.36), (0.06, 0.08, 0.05), 0.03),        # nostril pits
    ("s", (-0.2, 1.35, 0.36), (0.06, 0.08, 0.05), 0.03),
]
MOUTH_Y, MOUTH_R, PETAL_L = 1.42, 0.5, 1.05


def _spot_material(name, color, node):
    """Bioluminescent flank spots: a wet dome, emission pulsing in waves that run along the body."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    g, gt = _val(nt, node), _val(nt, "PHOTO_T")
    ph = _sum(nt, (Y, 1.6), (Z, 1.1), (gt, -5.0))
    pulse = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "POWER", _math(nt, "ADD", _math(
        nt, "MULTIPLY", _math(nt, "SINE", ph), 0.5), 0.5), 3.0), 0.85), 0.15)
    bsdf.inputs["Base Color"].default_value = rgba("#c8ff9a")
    bsdf.inputs["Roughness"].default_value = 0.1
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    bsdf.inputs["Subsurface Weight"].default_value = 0.6
    bsdf.inputs["Subsurface Radius"].default_value = (0.6, 1.0, 0.4)
    bsdf.inputs["Subsurface Scale"].default_value = 0.03
    bsdf.inputs["Emission Color"].default_value = rgba(color)
    nt.links.new(_math(nt, "MULTIPLY", pulse, g), bsdf.inputs["Emission Strength"])
    return m


def _frill_material(name):
    """Gill frill membrane: translucent, veined, darker ribs, glowing free edge (GILL_GLOW)."""
    m, nt, bsdf = _new_mat(name)
    uv = nt.nodes.new("ShaderNodeUVMap").outputs["UV"]
    U, V, _ = _xyz(nt, uv)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    rib = _maprange(nt, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _math(nt, "FRACT", _math(nt, "MULTIPLY", U, 6.0)), 0.5)), 0.38, 0.5)
    veins = _maprange(nt, _tnoise(nt, co, 9.0, 5.0, 0.6), 0.45, 0.6)
    c = _mix(nt, V, rgba("#3a4a2a"), rgba("#c87a5a"))
    c = _mix(nt, _math(nt, "MULTIPLY", rib, 0.8), c, rgba("#1a1e12"))
    c = _mix(nt, _math(nt, "MULTIPLY", veins, 0.3), c, rgba("#6a1a20"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.35
    bsdf.inputs["Subsurface Weight"].default_value = 0.7
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.45, 0.3)
    bsdf.inputs["Subsurface Scale"].default_value = 0.06
    bsdf.inputs["Transmission Weight"].default_value = 0.25
    bsdf.inputs["Coat Weight"].default_value = 0.6
    g = _val(nt, "GILL_GLOW")
    bsdf.inputs["Emission Color"].default_value = rgba("#a6ff5a")
    nt.links.new(_math(nt, "MULTIPLY", _maprange(nt, V, 0.94, 1.0), _math(nt, "MULTIPLY", g, 0.5)), bsdf.inputs["Emission Strength"])
    nt.links.new(_bump(nt, _sum(nt, (rib, 0.6), (veins, 0.3)), 0.4, 0.01), bsdf.inputs["Normal"])
    m.use_backface_culling = False
    return m


def _gum_material(name):
    """Inside of the jaw petals: wet pink gum, ridged, glowing deeper toward the throat (THROAT_GLOW)."""
    m, nt, bsdf = _new_mat(name)
    co = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    X, Y, Z = _xyz(nt, co)
    ridges = _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "SINE", _sum(nt, (Y, 34.0), (_tnoise(nt, co, 6.0, 3.0), 4.0))), 0.5), 0.5)
    c = _mix(nt, _math(nt, "MULTIPLY", ridges, 0.5), rgba("#c2566a"), rgba("#5a1424"))
    nt.links.new(c, bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.18
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.03
    bsdf.inputs["Subsurface Weight"].default_value = 0.5
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.3, 0.25)
    bsdf.inputs["Subsurface Scale"].default_value = 0.05
    g = _val(nt, "THROAT_GLOW")
    bsdf.inputs["Emission Color"].default_value = rgba("#ff6a2a")
    deep = _maprange(nt, Y, 0.9, 0.0)                    # petal frame: y = 0 at the hinge (deep in the mouth)
    nt.links.new(_math(nt, "MULTIPLY", _math(nt, "MULTIPLY", deep, deep), _math(nt, "MULTIPLY", g, 0.12)),
                 bsdf.inputs["Emission Strength"])
    nt.links.new(_bump(nt, ridges, 0.35, 0.01), bsdf.inputs["Normal"])
    return m


def _petal_bm(rng, n_u=14, n_v=9, half=44.0, thick=0.1):
    """One quarter of the beak: a cone-shell sector in the petal frame (y = forward from the hinge, z = out,
    hinge at the origin, mouth axis at z = -MOUTH_R). Outer face mat 0 (armour), inner 1 (gum), teeth 2."""
    bm = bmesh.new()
    eattr = bm.verts.layers.float.new("edge")
    tvl = bm.verts.layers.float.new("tv")

    def pt(u, v, inner):
        rad = MOUTH_R * (1.0 - u) ** 0.85 * (1.0 + 0.3 * math.sin(math.pi * u)) - (thick * (1 - 0.6 * u) if inner else 0.0)
        a = math.radians(v * half * (1.0 - 0.25 * u))
        hook = 0.12 * u ** 3                                   # tips hook inward
        return (rad * math.sin(a), u * PETAL_L, -MOUTH_R + rad * math.cos(a) - hook)

    rows = {}
    for side in (0, 1):
        for i in range(n_u + 1):
            for j in range(n_v + 1):
                u, v = i / n_u, -1.0 + 2.0 * j / n_v
                vv = bm.verts.new(pt(u * 0.97, v, side == 1))
                vv[eattr] = min(1.0, max(abs(v) ** 4, u ** 6) * 1.2 + 0.25)
                vv[tvl] = u
                rows[(side, i, j)] = vv
    for i in range(n_u):
        for j in range(n_v):
            f = bm.faces.new((rows[(0, i, j)], rows[(0, i + 1, j)], rows[(0, i + 1, j + 1)], rows[(0, i, j + 1)]))
            f.material_index = 0
            f = bm.faces.new((rows[(1, i, j + 1)], rows[(1, i + 1, j + 1)], rows[(1, i + 1, j)], rows[(1, i, j)]))
            f.material_index = 1
    for j in (0, n_v):                                          # side walls and tip wall
        for i in range(n_u):
            q = (rows[(0, i, j)], rows[(1, i, j)], rows[(1, i + 1, j)], rows[(0, i + 1, j)])
            f = bm.faces.new(q if j == 0 else q[::-1])
            f.material_index = 0
    for j in range(n_v):
        f = bm.faces.new((rows[(0, n_u, j)], rows[(0, n_u, j + 1)], rows[(1, n_u, j + 1)], rows[(1, n_u, j)]))
        f.material_index = 0
    for i in range(n_u):                                        # hinge wall
        pass
    for j in range(n_v):
        f = bm.faces.new((rows[(0, 0, j + 1)], rows[(0, 0, j)], rows[(1, 0, j)], rows[(1, 0, j + 1)]))
        f.material_index = 1
    # needle teeth: rows along both edges and a mid row, pointing inward and back toward the throat
    for row, vfix in ((0, -0.88), (1, 0.88), (2, 0.0)):
        for k in range(7 if row < 2 else 5):
            u = 0.12 + 0.8 * k / (6 if row < 2 else 4) + rng.uniform(-0.02, 0.02)
            base = Vector(pt(u, vfix, True))
            axis_pt = Vector((0.0, u * PETAL_L, -MOUTH_R))
            inward = (axis_pt - base)
            inward.normalize()
            ln = (0.16 + 0.1 * rng.random()) * (1.0 - 0.45 * u) * (1.25 if row == 2 else 1.0)
            tipv = base + inward * ln + Vector((0.0, -0.35 * ln, 0.0))
            r0 = 0.035 * (1.0 - 0.4 * u) + 0.01
            side_ax = inward.cross(Vector((0.0, 1.0, 0.0)))
            if side_ax.length < 1e-6:
                side_ax = Vector((1.0, 0.0, 0.0))
            side_ax.normalize()
            up_ax = side_ax.cross(inward).normalized()
            ring = []
            for q in range(6):
                a = 2 * math.pi * q / 6
                vv = bm.verts.new(base + (side_ax * math.cos(a) + up_ax * math.sin(a)) * r0 - inward * 0.02)
                vv[tvl] = 0.0
                vv[eattr] = 1.0
                ring.append(vv)
            tp = bm.verts.new(tipv)
            tp[tvl] = 1.0
            tp[eattr] = 1.0
            for q in range(6):
                f = bm.faces.new((ring[q], ring[(q + 1) % 6], tp))
                f.material_index = 2
    return bm


def _frill_bm(n_r=6, n_a=12, span=110.0, length=1.0):
    """A fan in its local frame: hinge along z at the origin, fanning toward -y (back) and +x (out)."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    grid = {}
    for i in range(n_r + 1):
        for j in range(n_a + 1):
            r = 0.08 + length * i / n_r
            a = math.radians(-span / 2 + span * j / n_a)
            scal = 1.0 + 0.12 * math.sin(j * math.pi / 2.0) * (i / n_r)     # scalloped free edge
            ruffle = 0.05 * math.sin(j * 2.1) * (i / n_r) ** 1.5
            grid[(i, j)] = (bm.verts.new((r * scal * 0.75 + ruffle, -r * scal * math.cos(a) * 0.9, r * scal * math.sin(a))),
                            (j / n_a, i / n_r))
    for i in range(n_r):
        for j in range(n_a):
            ks = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
            f = bm.faces.new([grid[k][0] for k in ks])
            for lp, k in zip(f.loops, ks):
                lp[uvl].uv = (grid[k][1][0] * 2.0, grid[k][1][1])
    return bm


def _plate_bm(n_a=16, n_y=5, a_max=118.0, thick=0.11):
    """Armour plate template (x across, y along the body toward the tail, z = dorsal), unit radius."""
    bm = bmesh.new()
    eattr = bm.verts.layers.float.new("edge")
    vs = {}
    for side in (0, 1):
        for i in range(n_y + 1):
            y = i / n_y
            for j in range(n_a + 1):
                a = math.radians(-a_max + 2 * a_max * j / n_a)
                r = (1.0 + 0.16 * y ** 1.6 + 0.04 * math.cos(3 * a)) - (thick if side else 0.0)
                ridge = 0.07 * max(0.0, 1.0 - abs(a) / math.radians(14)) * (1 - side)
                v = bm.verts.new(((r + ridge) * math.sin(a), y, (r + ridge) * math.cos(a)))
                bord = max(abs(a) / math.radians(a_max), abs(y - 0.5) * 2.0) ** 3
                v[eattr] = 0.04 if (abs(a) < math.radians(5) and 0.15 < y < 0.85 and not side) else max(0.3, min(1.0, bord + 0.25))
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
    bm.verts.ensure_lookup_table()
    return bm, [v[eattr] for v in bm.verts]


def _spike_bm():
    bm = bmesh.new()
    eattr = bm.verts.layers.float.new("edge")
    ring = []
    for q in range(8):
        a = 2 * math.pi * q / 8
        v = bm.verts.new((0.16 * math.cos(a), 0.3 * math.sin(a) + 0.1, 0.92))
        v[eattr] = 0.6
        ring.append(v)
    tip = bm.verts.new((0.0, 0.75, 1.75))
    tip[eattr] = 1.0
    for q in range(8):
        bm.faces.new((ring[q], ring[(q + 1) % 8], tip))
    bm.faces.new(ring[::-1])
    bm.verts.ensure_lookup_table()
    return bm, [v[eattr] for v in bm.verts]


class SewerEel(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = self.pid = entry.get("id", "sewer_eel")
        rng = random.Random(entry.get("seed", 47))
        self.skin = FX.creature_skin("%s_skin" % pid, light="#6f7a4a", mid="#36402a", dark="#141a10",
                                     belly="#8a8462", chroma="#2a1a0e", glow="#9dff4a", use_side=True,
                                     sss_col=(0.8, 0.9, 0.4), dot_scale=12.0, wet=0.9)
        self.head_skin = FX.creature_skin("%s_headskin" % pid, light="#6f7a4a", mid="#36402a", dark="#141a10",
                                          belly="#c9c29a", chroma="#2a1a0e", glow="#9dff4a", belly_lo=-0.1,
                                          belly_hi=-0.5, sss_col=(0.8, 0.9, 0.4), wet=0.9)
        self.mouth_m = _gum_material("%s_gum" % pid)
        self.armour = FX.carapace_material("%s_armour" % pid, base="#1e2418", edge="#9a9470", lacquer="#3a3a22",
                                           glow="#9dff4a", glow_node="SHELL_GLOW", band_axis="Y")
        self.teeth = FX.bone_material("%s_teeth" % pid, [(0.0, "#6a5a3a"), (0.5, "#d8cfae"), (1.0, "#fff8e8")],
                                      rough=0.25, sss=0.3)
        self.spot_m = _spot_material("%s_spots" % pid, "#9dff4a", "SPOT_GLOW")
        self.eye_m = FX.glow_material("%s_eyes" % pid, "#d4ff3a", "EYE_GLOW", base="#1a2008")
        self.throat_m = FX.glow_material("%s_throat" % pid, "#ff7a2a", "THROAT_GLOW", base="#401008", fresnel=True)
        self.frill_m = _frill_material("%s_frill" % pid)
        self._build_body(pid, rng, col)
        self._build_head(pid, rng, col)
        self._build_lights(pid, col)
        self._build_fx(pid, col)

    # ------------------------------------------------------------------------------------------ build
    def _build_body(self, pid, rng, col):
        nn, nt = EL["n_neck"], EL["n_tail"]
        self.n = n = nn + nt - 1
        r = np.zeros(n)
        for i in range(n):
            if i < nn:                                           # head end -> base: thickening neck
                u = i / (nn - 1)
                r[i] = 0.46 + 0.16 * u ** 0.8
            else:
                u = (i - nn + 1) / (nt - 1)
                r[i] = 0.62 * (1.0 - u) ** 0.9 + 0.035
        self.r = r
        self.body = FX.VTubes("%s_body" % pid, [r], 16, [self.skin], col, self.root)
        sub = self.body.ob.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 1, 1
        self.plate_i = list(range(2, n - 6, 2))
        tb, ea = _plate_bm()
        self.plates = FX.Shells("%s_plates" % pid, len(self.plate_i), tb, [self.armour], col, self.root, {"edge": ea})
        self.scute_i = list(range(1, n - 8))
        tb, ea = _plate_bm(n_a=10, n_y=2, a_max=58.0, thick=0.05)
        self.scute_m = FX.carapace_material("%s_scutes" % pid, base="#6a6248", edge="#c9bf98", lacquer="#4a4230",
                                            glow="#9dff4a", glow_node="SHELL_GLOW", band_axis="Y")
        self.scutes = FX.Shells("%s_scutes" % pid, len(self.scute_i), tb, [self.scute_m], col, self.root, {"edge": ea})
        self.spike_i = [i for k, i in enumerate(self.plate_i) if k % 2 == 0 and i < n - 16]
        sb, sa = _spike_bm()
        self.spikes = FX.Shells("%s_spikes" % pid, len(self.spike_i), sb, [self.armour], col, self.root, {"edge": sa})
        self.spot_spec = []                                      # (spine idx, angle from the belly, size)
        for i in range(3, n - 10, 2):
            for side in (-1.0, 1.0):
                self.spot_spec.append((i + (0 if side < 0 else 1), side * 1.75, 0.065 + 0.025 * rng.random()))
                if i % 4 == 1:
                    self.spot_spec.append((i, side * 1.25, 0.045 + 0.015 * rng.random()))
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        for v in bm.verts:
            v.co.z = v.co.z * 0.45 + 0.0
        self.spots = FX.Shells("%s_spots" % pid, len(self.spot_spec), bm, [self.spot_m], col, self.root)

    def _build_head(self, pid, rng, col):
        self.head = _link(bpy.data.objects.new("%s_head" % pid, None), col, self.root)
        solid = _Solid(HEAD, seed=entry_seed(self.e), lumps=0.02)
        mouth = (np.array(HEAD[7][1]), np.array(HEAD[7][2]))

        def classify(fc):
            d = np.linalg.norm((fc - mouth[0]) / mouth[1], axis=1)
            return (d < 1.15).astype(int)

        self.skull = _solid_obj("%s_skull" % pid, solid, (0.0, 0.2, 0.05), 28, [self.head_skin, self.mouth_m],
                                classify, col, self.head)
        sub = self.skull.modifiers.new("smooth", "SUBSURF")
        sub.levels, sub.render_levels = 1, 2
        # armour caps on the skull: a crest of overlapping plates down the head
        bm = bmesh.new()
        for k in range(5):
            y0 = 1.05 - 0.36 * k
            sc = 0.9 - 0.05 * k
            tb, _ = _plate_bm(n_a=12, n_y=3, a_max=70.0, thick=0.06)
            m = Matrix.Translation((0.0, y0, 0.0)) @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Diagonal((0.55 * sc, 0.42, 0.52 * sc, 1.0))
            tb.transform(m)
            tmp = bpy.data.meshes.new("tmp")
            tb.to_mesh(tmp)
            tb.free()
            bm.from_mesh(tmp)
            bpy.data.meshes.remove(tmp)
        cap = FX.solid_mesh("%s_crest" % pid, bm, [self.armour], col, self.head, subsurf=(1, 1))
        cap.location = (0.0, 0.0, 0.08)
        # beady eyes: three a side above the mouth corners
        bm = bmesh.new()
        for sx in (-1.0, 1.0):
            for k, (y, z, rr) in enumerate(((0.78, 0.3, 0.085), (0.6, 0.4, 0.065), (0.92, 0.18, 0.055))):
                ico = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rr)["verts"]
                for v in ico:
                    v.co += Vector((sx * (0.55 - 0.06 * k), y, z))
        FX.solid_mesh("%s_eyes" % pid, bm, [self.eye_m], col, self.head, subsurf=None)
        # throat: a glowing well behind the petals
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=0.36)
        th = FX.solid_mesh("%s_throat" % pid, bm, [self.throat_m], col, self.head, subsurf=None)
        th.location = (0.0, MOUTH_Y - 0.3, 0.0)
        th.scale = (1.0, 0.6, 1.0)
        # four jaw petals on hinge pivots round the mouth ring
        self.petals = []
        for k in range(4):
            phi = math.radians(45.0 + 90.0 * k)
            spin = _link(bpy.data.objects.new("%s_petal_ring%d" % (pid, k), None), col, self.head)
            spin.location = (0.0, MOUTH_Y, 0.0)
            spin.rotation_euler = (0.0, phi, 0.0)            # about the head's forward (y) axis
            piv = _link(bpy.data.objects.new("%s_petal_hinge%d" % (pid, k), None), col, spin)
            piv.location = (0.0, 0.0, MOUTH_R)
            bm = _petal_bm(rng)
            me = bpy.data.meshes.new("%s_petal%d" % (pid, k))
            bm.to_mesh(me)
            bm.free()
            for m in (self.armour, self.mouth_m, self.teeth):
                me.materials.append(m)
            me.shade_smooth()
            ob = _link(bpy.data.objects.new("%s_petal%d" % (pid, k), me), col, piv)
            sub = ob.modifiers.new("smooth", "SUBSURF")
            sub.levels, sub.render_levels = 1, 1
            self.petals.append((piv, k))
        # gill frills: three ribbed fans a side behind the skull
        self.frills = []
        fb = _frill_bm()
        me = bpy.data.meshes.new("%s_frill" % pid)
        fb.to_mesh(me)
        fb.free()
        me.materials.append(self.frill_m)
        me.shade_smooth()
        for sx in (-1.0, 1.0):
            for k, (y, z, sc) in enumerate(((-0.25, 0.25, 0.95), (-0.55, 0.0, 1.15), (-0.85, -0.22, 0.85))):
                piv = _link(bpy.data.objects.new("%s_frillpiv%d%d" % (pid, int(sx > 0), k), None), col, self.head)
                piv.location = (sx * 0.5, y, z)
                ob = _link(bpy.data.objects.new("%s_frill%d%d" % (pid, int(sx > 0), k), me), col, piv)
                ob.scale = (sx * sc, sc, sc)
                so = ob.modifiers.new("thick", "SOLIDIFY")
                so.thickness = 0.02
                self.frills.append((piv, sx, k))

    def _build_lights(self, pid, col):
        self.rim = FX.rim_light("%s_rim" % pid, col, self.root, (0.0, -6.0, 9.0), (0.0, 1.0, 3.5), size=4.0)
        self.throat_light = FX.point_light("%s_throat_light" % pid, col, self.head, (0.0, MOUTH_Y + 0.9, 0.0),
                                           "#ff7a30", 0.2, 0.2)
        self.flank_light = FX.point_light("%s_flank_light" % pid, col, self.root, (0.0, 3.2, 2.2), "#9dff4a", 1.0, 0.0)

    def _event_times(self):
        e = self.e
        wz = self.water_z if self.water_z is not None else float((e.get("pos") or [0, 0, 0])[2])
        tb = None
        sk = e.get("surface")
        if sk:
            at, dur = float(sk.get("at", 0.0)), max(1e-3, float(sk.get("dur", 1.0)))
            for i in range(300):
                tt = at + 2.0 * dur * i / 300.0
                P = pieces.rig_pose(e, tt)
                if pieces.to_world(P, P["head"])[2] > wz:
                    tb = tt
                    break
        ts, xy = None, None
        stk = e.get("strike")
        if stk:
            at, dur = float(stk.get("at", 0.0)), float(stk.get("dur", 1.2))
            best = 1e9
            for i in range(80):
                tt = at + 1.2 * dur * i / 80.0
                P = pieces.rig_pose(e, tt)
                w = pieces.to_world(P, P["live"]["jaw"])
                if w[2] < best:
                    best, ts, xy = w[2], tt, (w[0], w[1])
        return tb, ts, xy

    def _build_fx(self, pid, col):
        s = float(self.e.get("scale", 1.0))
        pos = self.e.get("pos") or [0, 0, 0]
        tb, ts, xy = self._event_times()
        ev = []
        if tb is not None:
            ev.append((tb, (pos[0], pos[1]), 1.6 * s, 140))
        if ts is not None:
            ev.append((ts, xy, 1.2 * s, 100))
        self.fx = FX.SurfaceFX(pid, col, self.water_z, float(pos[2]), pos, 1.3 * s, s, ev, n_cross=10,
                               seed=self.e.get("seed", 47))

    # ------------------------------------------------------------------------------------------ update
    def _knob(self, name, value):
        for m in self.knob_mats:
            n = m.node_tree.nodes.get(name)
            if n is not None:
                n.outputs[0].default_value = value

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
        pts = list(reversed(P["neck"])) + P["tail"][1:]
        ven = list(reversed(P["neck_v"])) + P["tail_v"][1:]
        self.body.set([pts], [ven])
        T, V, B = FX.VTubes.frames(pts, ven)
        Pa = np.asarray(pts)
        D = -V                                                   # dorsal
        idx = np.array(self.plate_i)
        self.plates.set(Pa[idx], T[idx], D[idx], np.stack([self.r[idx] * 1.02, self.r[idx] * 0.0 + 0.5,
                                                           self.r[idx] * 1.02], 1))
        ci = np.array(self.scute_i)
        self.scutes.set(Pa[ci], T[ci], V[ci], np.stack([self.r[ci] * 0.97, self.r[ci] * 0.0 + 0.34, self.r[ci] * 0.97], 1))
        si = np.array(self.spike_i)
        rs = self.r[si] * 0.75
        self.spikes.set(Pa[si] + T[si] * 0.1, T[si], D[si], np.stack([rs, rs, rs * 1.2], 1) / 0.75 * 0.75)
        C, A, O, S = [], [], [], []
        for i, ang, size in self.spot_spec:
            nrm = V[i] * math.cos(ang) + B[i] * math.sin(ang)
            C.append(Pa[i] + nrm * self.r[i] * 0.98)
            A.append(T[i])
            O.append(nrm)
            S.append((size, size, size))
        self.spots.set(C, A, O, S)
        self._update_head(t, dt, P)
        out = self._vis(P, (0.0, 0.0, 2.5), 2.0 * s)
        head_out = self._vis(P, P["head"], 0.8 * s)
        jaw = P["jaw"]
        self._knob("PHOTO_T", t)
        self._knob("PHOTO_GLOW", out * 0.8)
        self._knob("SPOT_GLOW", out * (1.8 + 1.5 * P["coil"] + 2.0 * max(0.0, P["strike"])))
        self._knob("SHELL_GLOW", out * (0.6 + 1.2 * P["coil"]))
        self._knob("EYE_GLOW", 1.5 + 5.0 * head_out * (0.6 + 0.4 * min(1.0, jaw)))
        self._knob("THROAT_GLOW", 0.6 + 3.2 * min(1.3, jaw))
        self._knob("GILL_GLOW", head_out * (0.15 + 0.9 * min(1.0, jaw)))
        FX.set_light(self.rim, 1100.0 * s * s * out * out * (3.0 - 2.0 * out))
        FX.set_light(self.throat_light, 40.0 * s * s * head_out * min(1.3, jaw) ** 1.5)
        FX.set_light(self.flank_light, 10.0 * s * s * out * (1.0 + P["coil"]))
        c = pieces.to_world(P, (0.0, 0.0, 0.0))
        xs = []
        if self.fx.water:
            poly = np.array([pieces.to_world(P, p) for p in pts])
            xs = FX.crossings([poly], self.water_z, lambda j, i: float(self.r[i]) * s * 2.4, 10)
        self.fx.update(t, c[:2], out, churn=0.3 + 0.5 * max(0.0, P["strike"]), crossings=xs, yaw=P["rot"][2])
        return st

    def _vis(self, P, local, soft):
        wz = self.water_z
        if wz is None:
            wz = float((self.e.get("pos") or [0, 0, 0])[2])
        z = pieces.to_world(P, local)[2]
        return max(0.0, min(1.0, (z - wz) / max(1e-3, soft)))

    def _update_head(self, t, dt, P):
        f = Vector(P["fwd"])
        u = Vector(P["up"])
        u = (u - f * f.dot(u)).normalized()
        x = f.cross(u).normalized()
        M = Matrix(((x[0], f[0], u[0]), (x[1], f[1], u[1]), (x[2], f[2], u[2]))).to_4x4()
        M.translation = Vector(P["head"])
        self.head.matrix_basis = M
        jaw = P["jaw"]
        for piv, k in self.petals:
            flutter = 0.04 * math.sin(2 * math.pi * 1.7 * t + k * 1.3) * min(1.0, jaw)
            piv.rotation_euler = (math.radians(4.0 + 50.0 * min(1.25, jaw)) + flutter, 0.0, 0.0)
        for piv, sx, k in self.frills:
            fl = math.radians(12.0 + 46.0 * min(1.2, jaw) + 7.0 * math.sin(2 * math.pi * 2.3 * t + k * 0.9 + sx))
            piv.rotation_euler = (0.0, 0.0, sx * fl)


def entry_seed(e):
    return int(e.get("seed", 47))


BUILDER = SewerEel
