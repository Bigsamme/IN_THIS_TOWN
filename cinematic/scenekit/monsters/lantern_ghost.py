"""lantern_ghost (Blender side): a tall drifting shroud carrying a swinging lantern. Rig: scenekit/kinds/lantern_ghost.py.

Layers, outside in: a pointed hood with a rolled brim over a black void and two cold eye-glows; a tattered
shoulder mantle; the long outer shroud with a jagged, trailing, faintly glowing hem; a darker under-robe whose
longer rags show between the tatters; six rag streamers flowing behind; bell sleeves whose undersides drape
and lag; long bony fingers (one hand clenched on the lantern chain, one reaching). The lantern (the macro
target) is a real object: chain links and bail, a pyramid cap with chimney and rivets, corner posts with ball
finials, guard wires, sooty cracked glass lit from inside, a dripping candle and a living flame that stays
upright while the lantern swings. Cloth lag is analytic: each cloth row is drawn where the body WAS a moment
earlier (rows further from the shoulders read further back in time), so the hem trails every move exactly.
Ground mist discs (or ripple rings on water) sit under it; a cold rim light shows only once it has risen.
"""
from __future__ import annotations

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix

from .. import pieces
from ..centerpiece import (HeroPiece, _fx_material, _link, _ripple_mask, _Tubes, angler_bone_material)
from ..common import hex_rgb, smooth, wave
from ..kinds import lantern_ghost as rig
from . import _cloth_a as C

G = rig.G


def _sm(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


class LanternGhost(HeroPiece):
    def __init__(self, entry, col, water_z=None):
        super().__init__(entry, col, water_z)
        pid = self.pid = entry.get("id", "ghost")
        self.rng = rng = random.Random(entry.get("seed", 31))
        self.ground = float(water_z) if water_z is not None else float((entry.get("pos") or [0, 0, 0])[2])
        self.m_shroud = C.cloth_material("%s_shroud" % pid, pale="#c6d0d6", dark="#5d6872", stain="#46523f",
                                         hem="#232a2f", glow="#a8ecff", sss=0.5)
        self.m_under = C.cloth_material("%s_underrobe" % pid, pale="#59626b", dark="#20262c", stain="#2c3529",
                                        hem="#0f1316", glow="#7fd6ff", sss=0.3)
        self.m_mantle = C.cloth_material("%s_mantle" % pid, pale="#9aa49f", dark="#3f4945", stain="#3a4530",
                                         hem="#1d2224", glow="#a8ecff", sss=0.4, aspect=(5.0, 2.0))
        self.m_void = C.void_material("%s_void" % pid)
        self.m_eye = C.glow_material("%s_eye" % pid, "#f4fbff", "#5fc8ff", "EYE_GLOW")
        self.m_smile = C.glow_material("%s_smile" % pid, "#f4fbff", "#5fc8ff", "SMILE_GLOW", base="#020304")
        self.m_bone = angler_bone_material("%s_finger" % pid, ((0.0, "#4a5450"), (0.35, "#8e978e"), (0.85, "#b9bfae"),
                                                              (1.0, "#2a2622")), rough=0.45, sss=0.35, coat=0.3)
        self.m_iron = C.iron_material("%s_iron" % pid)
        self.m_brass = C.iron_material("%s_brass" % pid, "#6b5126")
        self.m_glass = C.lantern_glass_material("%s_glass" % pid)
        self.m_wax = C.wax_material("%s_wax" % pid)
        self.m_flame = C.flame_material("%s_flame" % pid)
        self.m_mist = C.mist_disc_material("%s_mist" % pid, "#b9c7dd")
        self._build_cloth(pid, rng, col)
        self._build_head(pid, col)
        self._build_arms(pid, rng, col)
        self._build_lantern(pid, rng, col)
        self._build_fx(pid, col)
        self._build_lights(pid, col)
        self.knob_mats = [m for m in bpy.data.materials if m.name.startswith(pid + "_") and m.use_nodes]

    # ---------------------------------------------------------------------------------------------- build
    def _jag(self, rng, n, lo, hi, long_p=0.12, long_add=0.28):
        """Per-column hem offsets: sawtooth rags, a few long strips, lightly smoothed so tatters have width."""
        j = np.array([rng.uniform(lo, hi) + (long_add if rng.random() < long_p else 0.0) for _ in range(n)])
        j = 0.5 * j + 0.25 * np.roll(j, 1) + 0.25 * np.roll(j, -1)
        j[-1] = j[0]
        return j

    def _build_cloth(self, pid, rng, col):
        # outer shroud: rows top->hem, columns around (seam at the back), angle 0 = front
        self.sh_rc = (30, 57)
        R, Cn = self.sh_rc
        self.sh_a = np.linspace(-math.pi, math.pi, Cn)
        self.sh_jag = self._jag(rng, Cn, -0.5, 0.05, 0.18, 0.34)
        glow = np.outer(np.linspace(0, 1, R) ** 7, np.ones(Cn))
        self.shroud = C.Grid("%s_shroud" % pid, R, Cn, self.m_shroud, col, self.root, glow=glow)
        self.ur_rc = (22, 45)
        R2, C2 = self.ur_rc
        self.ur_a = np.linspace(-math.pi, math.pi, C2)
        self.ur_jag = self._jag(rng, C2, -0.1, 0.1, 0.2, 0.14)
        self.under = C.Grid("%s_underrobe" % pid, R2, C2, self.m_under, col, self.root,
                            glow=np.outer(np.linspace(0, 1, R2) ** 5, np.ones(C2)))
        self.mt_rc = (13, 57)
        R3, C3 = self.mt_rc
        self.mt_a = np.linspace(-math.pi, math.pi, C3)
        self.mt_jag = self._jag(rng, C3, -0.22, 0.04, 0.15, 0.16)
        self.mantle = C.Grid("%s_mantle" % pid, R3, C3, self.m_mantle, col, self.root,
                             glow=np.outer(np.linspace(0, 1, R3) ** 8 * 0.6, np.ones(C3)))
        # streamers: rag strips flowing from the back
        self.streams = []
        for k in range(6):
            a = math.pi + rng.uniform(-0.75, 0.75)
            v0 = rng.uniform(0.18, 0.62)
            L = rng.uniform(1.1, 2.0)
            w = rng.uniform(0.14, 0.26)
            g = C.Grid("%s_streamer%d" % (pid, k), 12, 3, self.m_shroud if k % 2 else self.m_under, col, self.root,
                       glow=np.outer(np.linspace(0, 1, 12) ** 4, np.ones(3)))
            self.streams.append({"a": a, "v": v0, "L": L, "w": w, "g": g, "ph": rng.uniform(0, 6.28)})

    def _build_head(self, pid, col):
        self.hd_rc = (18, 35)
        R, Cn = self.hd_rc
        v = np.linspace(0, 1, R)
        self.hd_a0 = 0.72 * _sm((v - 0.08) / 0.25) * (1.0 - _sm((v - 0.62) / 0.33))
        edge = np.zeros((R, Cn))
        edge[:, :2] = 1.0
        edge[:, -2:] = 1.0
        edge *= (self.hd_a0 > 0.05)[:, None]
        self.hood = C.Grid("%s_hood" % pid, R, Cn, self.m_shroud, col, self.root, glow=edge * 0.7)
        self.brim = C.Grid("%s_brim" % pid, 2 * R, 9, self.m_mantle, col, self.root,
                           glow=np.full((2 * R, 9), 0.5))
        bm = bmesh.new()
        hx, hy, hz = G["head"]
        C.ball(bm, (hx, hy + 0.02, hz - 0.02), 1.0, (0.33, 0.31, 0.38), 24, 14)
        self.void = C.static_obj("%s_void" % pid, bm, self.m_void, col, self.root)
        bm = bmesh.new()
        for ex, ey, ez in G["eyes"]:
            tmp = bmesh.new()
            bmesh.ops.create_uvsphere(tmp, u_segments=16, v_segments=10, radius=1.0)
            tilt = 0.35 if ex > 0 else -0.35
            M = (Matrix.Translation((ex, ey, ez)) @ Matrix.Rotation(tilt, 4, "Y")
                 @ Matrix.Diagonal((0.042, 0.02, 0.018, 1.0)))
            bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
            tmp.to_mesh(me := bpy.data.meshes.new("tmp_eye"))
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
            tmp.free()
        self.eyes = C.static_obj("%s_eyes" % pid, bm, self.m_eye, col, self.root, shadow=False)
        # the cashier's smile: a thin crescent of cold light under the eyes, dark (invisible in the void) until
        # the entry's "smile" key lights it
        bm = bmesh.new()
        hw, n = 0.15, 15
        for i in range(n):
            u = -1.0 + 2.0 * i / (n - 1)
            x, z = u * hw, 3.395 + 0.06 * u * u
            slope = math.atan(2 * 0.06 * u / hw)
            tmp = bmesh.new()
            bmesh.ops.create_uvsphere(tmp, u_segments=12, v_segments=8, radius=1.0)
            thick = 0.013 * (1.0 - 0.45 * u * u)
            M = (Matrix.Translation((x, 0.355 - 0.03 * u * u, z)) @ Matrix.Rotation(-slope, 4, "Y")
                 @ Matrix.Diagonal((0.024, 0.012, thick, 1.0)))
            bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
            tmp.to_mesh(me := bpy.data.meshes.new("tmp_smile"))
            bm.from_mesh(me)
            bpy.data.meshes.remove(me)
            tmp.free()
        self.smile = C.static_obj("%s_smile" % pid, bm, self.m_smile, col, self.root, shadow=False)

    def _build_arms(self, pid, rng, col):
        self.sl_rc = (15, 17)
        R, Cn = self.sl_rc
        self.sleeves = {}
        for side in ("r", "l"):
            tat = np.array([rng.uniform(0.0, 0.16) for _ in range(Cn)])
            tat[-1] = tat[0]
            g = np.zeros((R, Cn))
            g[-2:, :] = 1.0
            self.sleeves[side] = {"g": C.Grid("%s_sleeve_%s" % (pid, side), R, Cn, self.m_mantle, col, self.root,
                                              glow=g), "tat": tat}
        q = np.linspace(0.0, 1.0, 6)
        fr = [0.016 * (1 - 0.55 * q) * (1 + 0.25 * np.maximum(0, np.sin(q * math.pi * 3)) ** 4)] * 5
        self.fingers = {s: _Tubes("%s_fingers_%s" % (pid, s), fr + [np.array((0.038, 0.042, 0.034))], 7, self.m_bone, col,
                                  self.root) for s in ("r", "l")}
        self.fing_len = [0.2, 0.25, 0.27, 0.24, 0.19]

    def _build_lantern(self, pid, rng, col):
        self.lpiv = _link(bpy.data.objects.new("%s_lantern" % pid, None), col, self.root)
        self.lpiv.rotation_mode = "YXZ"
        bm = bmesh.new()
        for k, z in enumerate((-0.03, -0.072, -0.114)):                           # chain
            C.torus(bm, (0, 0, z), 0.021, 0.0055, "Y" if k % 2 == 0 else "X", 14, 6)
        arc = [(0.105 * math.cos(a), 0.0, -0.245 + 0.105 * math.sin(a)) for a in np.linspace(0, math.pi, 13)]
        for a, b in zip(arc[:-1], arc[1:]):                                         # bail
            C.cyl(bm, a, b, 0.0065, 8)
        for sx in (-1, 1):
            C.ball(bm, (sx * 0.108, 0, -0.25), 0.016, segs=10, rings=6)
        cap = bmesh.new()                                                           # pyramid cap
        bmesh.ops.create_cone(cap, cap_ends=True, cap_tris=False, segments=4, radius1=0.2, radius2=0.045, depth=0.085)
        bmesh.ops.transform(cap, matrix=Matrix.Translation((0, 0, -0.262)) @ Matrix.Rotation(math.pi / 4, 4, "Z"),
                            verts=cap.verts)
        me = bpy.data.meshes.new("tmp_cap")
        cap.to_mesh(me)
        cap.free()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
        C.cyl(bm, (0, 0, -0.225), (0, 0, -0.165), 0.034, 14)                       # chimney + hat
        C.cyl(bm, (0, 0, -0.165), (0, 0, -0.152), 0.058, 16, r2=0.02)
        for k in range(10):                                                         # chimney vents
            a = 2 * math.pi * k / 10
            C.box(bm, (0.036 * math.cos(a), 0.036 * math.sin(a), -0.195), (0.008, 0.012, 0.028), mi=1, rz=a)
        C.box(bm, (0, 0, -0.307), (0.3, 0.3, 0.022))                                # top plate
        for k in range(16):                                                         # rivets round the cap rim
            u = k / 16.0 * 4
            side, f = int(u), u - int(u)
            pts = [(-0.14 + 0.28 * f, -0.142), (0.142, -0.14 + 0.28 * f), (0.14 - 0.28 * f, 0.142), (-0.142, 0.14 - 0.28 * f)]
            x, y = pts[side]
            C.ball(bm, (x, y, -0.3), 0.007, segs=6, rings=4, mi=1)
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = sx * 0.124, sy * 0.124
                C.cyl(bm, (x, y, -0.318), (x, y, -0.725), 0.011, 8)                 # corner posts
                C.ball(bm, (x, y, -0.302), 0.019, segs=10, rings=6, mi=1)          # finials
                C.ball(bm, (sx * 0.15, sy * 0.15, -0.778), 0.021, segs=10, rings=6)  # feet
        for k in range(4):                                                          # guard wires + mid band
            a = k * math.pi / 2
            ca, sa = math.cos(a), math.sin(a)
            for o in (-0.06, 0.0, 0.06):
                x, y = 0.137 * ca - o * sa, 0.137 * sa + o * ca
                C.cyl(bm, (x, y, -0.335), (x, y, -0.705), 0.0042, 6)
            C.box(bm, (0.134 * ca, 0.134 * sa, -0.512), (0.012 if k % 2 == 0 else 0.27, 0.27 if k % 2 == 0 else 0.012, 0.014), mi=1)
        C.box(bm, (0, 0, -0.728), (0.292, 0.292, 0.024))                            # bottom plate + skirt
        C.box(bm, (0, 0, -0.753), (0.31, 0.31, 0.03))
        self.l_iron = C.static_obj("%s_lantern_iron" % pid, bm, [self.m_iron, self.m_brass], col, self.lpiv)
        self.l_iron.data.polygons.foreach_set("use_smooth", [False] * len(self.l_iron.data.polygons))
        bm = bmesh.new()
        for k in range(4):                                                          # glass panes
            a = k * math.pi / 2
            C.box(bm, (0.118 * math.cos(a), 0.118 * math.sin(a), -0.515), (0.006, 0.232, 0.385), rz=a)
        self.l_glass = C.static_obj("%s_lantern_glass" % pid, bm, self.m_glass, col, self.lpiv, smooth=False,
                                    shadow=False)
        bm = bmesh.new()
        C.cyl(bm, (0, 0, -0.74), (0, 0, -0.585), 0.033, 16)                         # candle
        C.cyl(bm, (0, 0, -0.74), (0, 0, -0.725), 0.06, 16, r2=0.045)               # drip dish
        for k in range(7):
            a = rng.uniform(0, 6.28)
            L = rng.uniform(0.02, 0.07)
            C.ball(bm, (0.034 * math.cos(a), 0.034 * math.sin(a), -0.59 - L / 2), 1.0, (0.009, 0.009, L / 2 + 0.008), 8, 6)
        self.l_wax = C.static_obj("%s_candle" % pid, bm, self.m_wax, col, self.lpiv)
        bm = bmesh.new()
        C.cyl(bm, (0, 0, -0.59), (0, 0, -0.555), 0.0028, 6)
        C.static_obj("%s_wick" % pid, bm, self.m_iron, col, self.lpiv)
        bm = bmesh.new()
        C.ball(bm, (0, 0, 0.03), 1.0, (0.019, 0.019, 0.05), 16, 10)
        for v in bm.verts:                                                          # teardrop: pinch the top
            k = max(0.0, (v.co.z - 0.03) / 0.05)
            v.co.x *= 1.0 - 0.75 * k
            v.co.y *= 1.0 - 0.75 * k
        self.flame = C.static_obj("%s_flame" % pid, bm, self.m_flame, col, self.lpiv, shadow=False)
        self.flame.location = (0, 0, -(G["bail"] + G["flame_dz"]) - 0.03)

    def _build_fx(self, pid, col):
        self.mist = [C.disc("%s_mist%d" % (pid, k), self.m_mist, col) for k in range(5)]
        self.burst = C.disc("%s_mist_burst" % pid, self.m_mist, col)
        self.rings = []
        if self.water_z is not None:
            rm = _fx_material("%s_ripple" % pid, "#5b7187", 0.03, _ripple_mask)
            self.rings = [C.disc("%s_ripple%d" % (pid, k), rm, col, 160, 3, 0.955) for k in range(5)]
            for r in self.rings:
                r.color = (1, 1, 1, 0)

    def _build_lights(self, pid, col):
        s = float(self.e.get("scale", 1.0))
        rl = bpy.data.lights.new("%s_rim" % pid, "AREA")
        rl.shape, rl.size, rl.energy = "DISK", 4.0, 0.0
        rl.color = hex_rgb("#b4ccff")
        rl.volume_factor = 0.0
        self.rim = _link(bpy.data.objects.new("%s_rim" % pid, rl), col, self.root)
        self.rim.location = (0.0, -3.6, 6.4)
        from mathutils import Vector
        self.rim.rotation_euler = (Vector((0.0, 0.3, 2.8)) - Vector(self.rim.location)).to_track_quat("-Z", "Y").to_euler()
        ll = bpy.data.lights.new("%s_lantern_light" % pid, "POINT")
        ll.color = hex_rgb("#ffb85c")
        ll.energy = 0.0
        ll.shadow_soft_size = 0.02 * s
        ll.volume_factor = 0.4
        self.l_light = _link(bpy.data.objects.new("%s_lantern_light" % pid, ll), col, self.lpiv)
        self.l_light.location = (0, 0, -(G["bail"] + G["flame_dz"]))
        el = bpy.data.lights.new("%s_eye_light" % pid, "POINT")
        el.color = hex_rgb("#8fd4ff")
        el.energy = 0.0
        el.shadow_soft_size = 0.05
        el.volume_factor = 0.0
        el.use_shadow = False
        self.e_light = _link(bpy.data.objects.new("%s_eye_light" % pid, el), col, self.root)
        hx, hy, hz = G["head"]
        self.e_light.location = (hx, hy + 0.44, hz)

    # --------------------------------------------------------------------------------------------- per frame
    def place(self, t):
        P = rig.pose(self.e, t)
        self.root.location = P["loc"]
        self.root.rotation_euler = P["rot"]
        self.root.scale = P["scale"]
        return P

    def _lag_maps(self, t, P, dmax=0.42, K=8):
        """Affine maps (A_k, b_k) taking local points posed at t - d_k into the current local frame."""
        R0 = np.array(P["R"])
        S0 = np.array(P["scale"])
        L0 = np.array(P["loc"])
        maps = []
        for k in range(K):
            d = dmax * k / (K - 1)
            Q = rig.pose(self.e, t - d)
            Rk, Sk, Lk = np.array(Q["R"]), np.array(Q["scale"]), np.array(Q["loc"])
            A = (R0.T @ Rk) * Sk[None, :] / S0[:, None]
            b = (R0.T @ (Lk - L0)) / S0
            maps.append((A, b))
        return maps

    def _apply_lag(self, Pts, vrow, maps, gain=0.9, cap=0.85, dmax_frac=1.0):
        """Pts (rows, cols, 3); row v reads the body at t - dmax*v: the further down the cloth, the later."""
        K = len(maps)
        out = np.empty_like(Pts)
        for i, v in enumerate(vrow):
            f = min(K - 1.0, v * dmax_frac * (K - 1))
            k0 = int(f)
            k1 = min(K - 1, k0 + 1)
            w = f - k0
            A = maps[k0][0] * (1 - w) + maps[k1][0] * w
            b = maps[k0][1] * (1 - w) + maps[k1][1] * w
            p = Pts[i]
            q = p @ A.T + b
            d = (q - p) * (gain * v ** 1.1)
            n = np.linalg.norm(d, axis=-1, keepdims=True)
            d = d * np.minimum(1.0, cap / np.maximum(n, 1e-9))
            d[..., 2] = np.maximum(d[..., 2], -0.3)
            out[i] = p + d
        return out

    def _collide(self, Pts, arms, rad=0.2):
        """Push cloth vertices out of the arms (a crude capsule test against both skeletons)."""
        flat = Pts.reshape(-1, 3)
        for A in arms:
            A = np.asarray(A)
            a, b = A[:-1], A[1:]
            ab = b - a
            ap = flat[:, None, :] - a[None]
            u = np.clip((ap * ab[None]).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-9)[None], 0, 1)
            cp = a[None] + u[..., None] * ab[None]
            dv = flat[:, None, :] - cp
            dist = np.linalg.norm(dv, axis=-1)
            k = dist.argmin(1)
            dm = dist[np.arange(len(flat)), k]
            dvm = dv[np.arange(len(flat)), k]
            push = np.maximum(0.0, rad - dm)
            flat = flat + dvm / np.maximum(dm, 1e-6)[:, None] * push[:, None]
        return flat.reshape(Pts.shape)

    def _robe(self, a, jag, rows, t, top, L0, back, r0, r1, fold, flut, ph=0.0):
        v = np.linspace(0, 1, rows)[:, None]
        A = a[None, :]
        L = L0 + back * (1 - np.cos(A)) / 2 + jag[None, :]
        z = top - v * L
        r = r0 + r1 * v ** 0.8
        sh = 1.0 + 0.28 * np.clip(1 - v / 0.22, 0, 1)
        f = (fold[0] + fold[1] * v) * np.sin(7 * A + 0.7 * np.sin(0.33 * t + 3 * v + ph)) \
            + 0.035 * v * np.sin(12 * A + 1.7 + 0.6 * np.sin(0.27 * t + 2 * v + ph))
        fl = flut * v ** 1.6 * np.sin(2 * math.pi * (0.5 * t - 1.1 * v) + 2 * A + ph)
        curl = 0.07 * _sm((v - 0.86) / 0.14)
        rr = r + f + fl + curl
        x = rr * np.sin(A) * sh
        y = rr * np.cos(A) * 0.82 - 0.05 - 0.42 * v ** 1.8 + 0.04 * v * np.sin(2 * math.pi * 0.4 * t + ph)
        z = z + 0.03 * v ** 2 * np.sin(2 * math.pi * (0.45 * t - 1.3 * v) + 3 * A)
        return np.stack(np.broadcast_arrays(x, y, z), -1)

    def _hood(self, t):
        R, Cn = self.hd_rc
        v = np.linspace(0, 1, R)[:, None]
        a0 = self.hd_a0[:, None]
        A = a0 + (2 * math.pi - 2 * a0) * np.linspace(0, 1, Cn)[None, :]
        el = np.radians(88.0 - 150.0 * v)
        fl = _sm((v - 0.6) / 0.4)
        rad = 0.5 * (1 + 0.42 * fl) * (1 + 0.012 * np.sin(5 * A + t))
        hx, hy, hz = G["head"]
        x = hx + rad * np.cos(el) * np.sin(A)
        y = hy + rad * np.cos(el) * np.cos(A) * 1.08
        z = hz + rad * np.sin(el) * 1.12 - 0.16 * fl
        tip = np.exp(-((A - math.pi) / 0.8) ** 2) * np.exp(-(v / 0.3) ** 2)
        y = y - 0.34 * tip
        z = z + 0.14 * tip - 0.03 * tip * np.sin(t * 0.7)
        ew = (np.exp(-((A - a0) / 0.3) ** 2) + np.exp(-((2 * math.pi - a0 - A) / 0.3) ** 2)) * (a0 > 0.02)
        y = y + 0.09 * ew
        x = x + 0.03 * ew * np.sign(np.sin(A))
        return np.stack(np.broadcast_arrays(x, y, z), -1)

    def update(self, t, cam_pos=None):
        dt = None if self.last_t is None else t - self.last_t
        self.last_t = t
        P = self.place(t)
        b = P["beats"]
        maps = self._lag_maps(t, P)
        arms = [np.array(P["arm_r"]), np.array(P["arm_l"])]
        # robes
        sh = self._robe(self.sh_a, self.sh_jag, self.sh_rc[0], t, 3.02, 2.72, 0.22, 0.3, 0.5, (0.012, 0.08), 0.06)
        sh = self._collide(self._apply_lag(sh, np.linspace(0, 1, self.sh_rc[0]), maps), arms, 0.2)
        self.shroud.set(sh)
        ur = self._robe(self.ur_a, self.ur_jag, self.ur_rc[0], t, 2.9, 2.72, 0.18, 0.25, 0.4, (0.01, 0.05), 0.045, 1.3)
        ur = self._collide(self._apply_lag(ur, np.linspace(0, 1, self.ur_rc[0]), maps, 0.95), arms, 0.16)
        self.under.set(ur)
        mt = self._robe(self.mt_a, self.mt_jag, self.mt_rc[0], t, 3.3, 0.9, 0.18, 0.2, 0.66, (0.01, 0.04), 0.03, 2.1)
        mt = self._collide(self._apply_lag(mt, np.linspace(0, 1, self.mt_rc[0]) * 0.45, maps, 0.7), arms, 0.24)
        self.mantle.set(mt)
        # streamers hang off the back of the shroud and flow behind
        for s in self.streams:
            i = int(s["v"] * (self.sh_rc[0] - 1))
            j = int(np.argmin(np.abs(self.sh_a - (s["a"] - 2 * math.pi if s["a"] > math.pi else s["a"]))))
            root = sh[i, j]
            q = np.linspace(0, 1, 12)[:, None]
            side = np.array((math.cos(s["a"]), -math.sin(s["a"]), 0.0))
            fl = 0.14 * q * np.sin(2 * math.pi * (0.7 * t - 1.4 * q) + s["ph"])
            cen = (root[None, :] + np.array((0.0, -0.62, -0.75))[None, :] * s["L"] * q
                   + np.array((0, 0, 1.0))[None, :] * 0.1 * q * np.sin(2 * math.pi * (0.55 * t - q) + s["ph"])
                   + side[None, :] * fl)
            w = s["w"] * (1 - 0.6 * q)
            pts = np.stack([cen - side * w / 2, cen, cen + side * w / 2], 1)
            pts = self._apply_lag(pts, np.clip(s["v"] + 0.6 * q[:, 0], 0, 1), maps, 1.0)
            s["g"].set(pts)
        # hood + brim roll
        hd = self._hood(t)
        hd = self._apply_lag(hd, np.linspace(0, 0.08, self.hd_rc[0]), maps, 0.5)
        self.hood.set(hd)
        edge = np.vstack([hd[::-1, 0], hd[:, -1]])
        edge = edge + np.array((0, 0.012, 0))
        bp, _ = C.tube_points(edge, np.full(len(edge), 0.03), 8, ref=(0.0, 1.0, 0.0))
        self.brim.set(bp)
        # sleeves, hands
        self._update_arms(t, P, arms)
        self._update_lantern(t, P, b)
        self._update_glow(t, P, b)
        self._update_fx(t, P, b)
        return P

    def _update_arms(self, t, P, arms):
        R, Cn = self.sl_rc
        Pm = rig.pose(self.e, t - 0.14)
        for side, arm, armp in (("r", arms[0], np.array(Pm["arm_r"])), ("l", arms[1], np.array(Pm["arm_l"]))):
            Csl = C.resample(arm, 40)[:35]
            Cp = C.resample(armp, 40)[:35]
            Cl = C.resample(Csl, R)
            Clp = C.resample(Cp, R)
            q = np.linspace(0, 1, R)
            rad = 0.125 + 0.15 * q ** 2.2
            P0, (T, N, Bn, th) = C.tube_points(Cl, rad, Cn - 1, ref=(0.0, 1.0, 0.0))
            off = P0 - Cl[:, None, :]
            hang = np.maximum(0.0, -off[..., 2] / np.maximum(rad[:, None], 1e-6))
            vel = (Cl - Clp)
            lag = -vel * 1.1
            n = np.linalg.norm(lag, axis=-1, keepdims=True)
            lag = lag * np.minimum(1.0, 0.35 / np.maximum(n, 1e-9))
            drape = (0.24 * q ** 1.5)[:, None] * hang
            ex = np.zeros_like(P0)
            ex[..., 2] -= drape
            ex += lag[:, None, :] * (q[:, None] * (0.4 + hang))[..., None]
            tat = self.sleeves[side]["tat"]
            for k, wgt in ((R - 1, 1.0), (R - 2, 0.45)):
                ex[k] += T[k][None, :] * (tat * wgt)[:, None] + np.array((0, 0, -0.5))[None, :] * (tat * wgt)[:, None]
            ex[..., 0] += 0.012 * np.sin(2 * math.pi * (0.8 * t - 2 * q))[:, None] * hang
            self.sleeves[side]["g"].set(P0 + ex)
            self._hand(side, t, arm, P)

    def _hand(self, side, t, arm, P):
        H = np.array(arm[-1])
        W = np.array(C.resample(arm, 40)[34])
        T = H - W
        T /= max(1e-6, np.linalg.norm(T))
        up = np.array((0.0, 0.0, 1.0))
        L = np.cross(T, up)
        if np.linalg.norm(L) < 1e-3:
            L = np.array((1.0, 0.0, 0.0))
        L /= np.linalg.norm(L)
        U = np.cross(L, T)
        pts = []
        if side == "r":                                       # clenched round the chain at the pivot
            piv = np.array(P["lantern_pivot"])
            for k in range(5):
                off = (-0.045 + 0.03 * k) if k < 4 else 0.0
                if k < 4:
                    c = piv + L * off
                    ang = np.linspace(-0.4, 3.9, 7) + 0.08 * math.sin(t * 1.3 + k)
                    p = c[None, :] + 0.04 * (np.cos(ang)[:, None] * up[None, :] + np.sin(ang)[:, None] *
                                             np.array((0.0, 1.0, 0.0))[None, :])
                    p[0] = W + T * 0.08 + L * off * 0.8 + up * 0.02
                    pts.append(p)
                else:                                         # thumb wraps the other way
                    c = piv - L * 0.06
                    ang = np.linspace(1.8, -1.2, 7)
                    p = c[None, :] + 0.035 * (np.cos(ang)[:, None] * up[None, :] + np.sin(ang)[:, None] * L[None, :])
                    p[0] = W + T * 0.04 - L * 0.04
                    pts.append(p)
            palm = np.array([W - T * 0.02, W + T * 0.04, W + T * 0.08, piv + up * 0.03])
        else:                                                 # reaching: long fingers fanned, curling
            b = P["beats"]["reach"]
            curl = 0.75 - 0.55 * min(1.0, b) + 0.12 * wave(t, 0.6, 1.0)
            for k in range(5):
                spread = math.radians(-26 + 13 * k) * (0.6 + 0.4 * min(1.0, b))
                d = T * math.cos(spread) + L * math.sin(spread)
                base = H + L * (-0.05 + 0.025 * k) - U * (0.03 if k == 4 else 0.0)
                Ln = self.fing_len[k]
                p = [base]
                dd = d.copy()
                for j in range(6):
                    ang = curl * (0.18 + 0.1 * j) + 0.06 * math.sin(t * 2.1 + k + j)
                    dd = dd * math.cos(ang) - U * math.sin(ang) * np.linalg.norm(dd)
                    dd /= np.linalg.norm(dd)
                    p.append(p[-1] + dd * Ln / 6)
                pts.append(np.array(p))
            palm = np.array([W - T * 0.02, W + T * 0.05, H - T * 0.02, H + T * 0.02])
        self.fingers[side].set(pts + [palm])

    def _update_lantern(self, t, P, b):
        self.lpiv.location = P["lantern_pivot"]
        rx, ry = P["lantern_swing"]
        self.lpiv.rotation_euler = (rx, ry, 0.0)
        # the flame stays upright while the lantern swings, and licks
        f = 1.0 + 0.12 * math.sin(t * 17.0) * math.sin(t * 5.3) + 0.06 * math.sin(t * 31.0)
        self.flame.rotation_mode = "XYZ"
        self.flame.rotation_euler = (-rx * 0.85 + 0.08 * math.sin(t * 9.0), -ry * 0.85, 0.0)
        self.flame.scale = (1.0 - 0.05 * (f - 1), 1.0 - 0.05 * (f - 1), f)

    def _vis(self, P, local, soft):
        z = pieces.to_world(P, local)[2]
        return max(0.0, min(1.0, (z - self.ground) / max(1e-3, soft)))

    def _flicker(self, t):
        g = 0.88 + 0.07 * math.sin(t * 13.1) * math.sin(t * 7.7) + 0.05 * math.sin(t * 23.0 + 1.0)
        gut = max(0.0, wave(t * 1.7, 0.4, 2.0) - 0.75) * 2.0
        return g * (1.0 - 0.5 * gut)

    def _update_glow(self, t, P, b):
        s = float(self.e.get("scale", 1.0))
        a01 = b["appear01"]
        rk = pieces.ramp(self.e.get("reach"), t) if self.e.get("reach") else 0.0
        rl = pieces.ramp(self.e.get("raise_lantern"), t) if self.e.get("raise_lantern") else 0.0
        fl = self._flicker(t)
        lant_vis = self._vis(P, P["lantern"], 0.4 * s)
        lg = (0.7 + 0.5 * rl) * fl * lant_vis
        mats = self.knob_mats
        C.knob(mats, "LANTERN_GLOW", 7.0 * lg)
        C.knob(mats, "FLAME_GLOW", 26.0 * lg)
        self.l_light.data.energy = 38.0 * s * s * lg
        self.l_light.hide_render = lg <= 1e-4
        eye = smooth((a01 - 0.55) / 0.45) * (7.0 + 9.0 * rk + 3.0 * rl) * (0.9 + 0.1 * math.sin(t * 3.1))
        eye *= self._vis(P, G["head"], 0.3 * s)
        C.knob(mats, "EYE_GLOW", eye)
        sm = pieces.ramp(self.e.get("smile"), t) if self.e.get("smile") else 0.0
        C.knob(mats, "SMILE_GLOW", eye * 0.9 * sm)
        C.knob(mats, "EYE_GLOW_T", t * 0.4)
        self.e_light.data.energy = 1.6 * s * s * eye
        self.e_light.hide_render = eye <= 1e-4
        cg = (0.35 + 1.6 * math.sin(math.pi * min(1.0, a01)) + 0.6 * rk) * (0.85 + 0.15 * wave(t, 0.4, 0.3))
        C.knob(mats, "CLOTH_GLOW", cg)
        C.knob(mats, "CLOTH_GLOW_T", t * 0.35)
        C.knob(mats, "MIST_T", t)
        k = self._vis(P, (0.0, 0.0, 2.4), 2.0 * s)
        self.rim.data.energy = 900.0 * s * s * k * k * (3.0 - 2.0 * k)

    def _update_fx(self, t, P, b):
        s = float(self.e.get("scale", 1.0))
        c = pieces.to_world(P, (0.0, -0.2, 0.0))
        a01 = b["appear01"]
        ak = self.e.get("appear")
        heights = (0.03, 0.16, 0.34, 0.6, 0.95)
        for k, m in enumerate(self.mist):
            ph = (t * (0.05 + 0.02 * k) + k * 1.3)
            m.location = (c[0] + 0.25 * math.sin(ph), c[1] + 0.2 * math.cos(ph * 1.3), self.ground + heights[k] * s)
            m.rotation_euler = (0.0, 0.0, ph)
            sc = (2.2 + 0.45 * k) * s * (1.0 + 0.35 * (1.0 - a01))
            m.scale = (sc, sc * 0.85, 1.0)
            al = (0.6 - 0.08 * k) * (0.55 + 0.45 * math.sin(math.pi * min(1.0, a01)) + 0.45 * (1 - a01))
            m.color = (1, 1, 1, max(0.0, min(1.0, al)))
            m.hide_render = al < 0.01
        tau = (t - float(ak.get("at", 0.0))) if ak else -1.0
        dur = float(ak.get("dur", 2.0)) if ak else 1.0
        ok = 0.0 < tau < dur * 2.2
        r = (1.0 + 4.5 * (1 - math.exp(-max(0.0, tau) / (0.7 * dur)))) * s
        self.burst.location = (c[0], c[1], self.ground + 0.08 * s)
        self.burst.scale = (r, r, 1.0)
        al = (1.0 - tau / (dur * 2.2)) ** 1.5 * 0.9 if ok else 0.0
        self.burst.color = (1, 1, 1, al)
        self.burst.hide_render = al < 0.01
        for k, ring in enumerate(self.rings):
            ph = (t * 0.22 + k / len(self.rings)) % 1.0
            R = (0.9 + 3.2 * ph) * s
            ring.location = (c[0], c[1], self.ground + 0.01)
            ring.scale = (R, R, 1.0)
            al = 0.45 * (1 - ph) ** 1.5 * min(1.0, ph * 6) * self._vis(P, (0.0, 0.0, 1.0), 0.5 * s)
            ring.color = (1, 1, 1, al)
            ring.hide_render = al < 0.01


BUILDER = LanternGhost
