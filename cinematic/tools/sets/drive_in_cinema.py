"""drive_in_cinema: a 1950s drive-in on a moonlit night with the late show still running. The screen tower
(south, facing the lot) is a tall wooden face of panel seams in a black border on a lattice of steel trusses and
braces; on it, the projected film glows: a black-and-white monster-movie frame (a castle on a crag under a big
moon, grain, scratches, vignette) that stutters with the projector. A beam cuts from the projection booth through
the haze. Cars of the era (sedans with fins, wagons, pickups, compacts) stand angled to the screen in three
curved rows, window speakers on posts between them (some hooked on a car window, cords sagging). The snack bar /
projection booth has pink and cyan neon, lit serving windows, a patio behind a railing of individual balusters,
picnic tables, and string lights fanning out to poles; the ticket booth by the entrance with its barrier arm,
and the tall roadside sign with a spinning star and chasing bulbs. Cold mercury lights on the lot edges (one
stutters), a board fence, a little playground under the screen, a field and trees behind it.
Cameras look south from the lot to the screen; the scarecrow's post stands in the grass strip under it."""
from __future__ import annotations

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_a as KA  # noqa: E402
from mathutils import Vector  # noqa: E402

D2R = math.pi / 180.0
SCREEN_Y, SCREEN_W, SCREEN_Z0, SCREEN_H = -10.0, 26.0, 4.6, 12.0
ROWS = (3.0, 10.0, 17.0)


def row_y(y0, x):
    return y0 + 0.011 * x * x


def screen_material(kit, name="di_screen_film"):
    """The projected frame, procedural on the screen's UVs: a night-sky gradient, a big moon with a halo, a
    crag and a castle (towers, battlements, a lit window) in silhouette, a misty valley, film grain, scratches
    and dust, a hot centre and a dark vignette. Emission colour = the image; strength stays a plain number so
    envload's emit_flicker can stutter it like a projector lamp."""
    import bpy
    from scenekit.common import rgba
    from scenekit.materials import _maprange, _math, _mix, _noise
    if name in kit.mats:
        return kit.mats[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    uv = nt.nodes.new("ShaderNodeTexCoord").outputs["UV"]
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv, sep.inputs[0])
    U, V = sep.outputs["X"], sep.outputs["Y"]

    def rect(u0, u1, v0, v1, soft=0.004):
        a = _math(nt, "MULTIPLY", _maprange(nt, U, u0 - soft, u0 + soft), _maprange(nt, U, u1 + soft, u1 - soft))
        b = _math(nt, "MULTIPLY", _maprange(nt, V, v0 - soft, v0 + soft), _maprange(nt, V, v1 + soft, v1 - soft))
        return _math(nt, "MULTIPLY", a, b)

    def circle(cu, cv, r, soft, aspect=2.17):
        du = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", U, cu), aspect)
        dv = _math(nt, "SUBTRACT", V, cv)
        d = _math(nt, "SQRT", _math(nt, "ADD", _math(nt, "MULTIPLY", du, du), _math(nt, "MULTIPLY", dv, dv)))
        return _maprange(nt, d, r + soft, r - soft), d
    sky = _maprange(nt, V, 0.2, 1.0, 0.42, 0.06)
    moon, md = circle(0.66, 0.7, 0.13, 0.006)
    halo = _math(nt, "MULTIPLY", _maprange(nt, md, 0.13, 0.42, 0.35, 0.0), 1.0)
    crater = _maprange(nt, _noise(nt, uv, 18.0, 4.0, 0.6), 0.45, 0.7, 0.0, 0.25)
    img = _math(nt, "ADD", sky, halo)
    img = _math(nt, "ADD", _math(nt, "MULTIPLY", img, _math(nt, "SUBTRACT", 1.0, moon)),
                _math(nt, "MULTIPLY", moon, _math(nt, "SUBTRACT", 1.0, crater)))
    hills = _math(nt, "ADD", 0.26, _math(nt, "MULTIPLY", _noise(nt, _math(nt, "MULTIPLY", U, 1.0), 2.5, 3.0, 0.5), 0.12))
    sil = _maprange(nt, _math(nt, "SUBTRACT", V, hills), 0.004, -0.004)
    crag = _maprange(nt, _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", U, 0.3)), 1.6),
                                         _math(nt, "SUBTRACT", V, 0.5)), 0.004, -0.004)
    castle = 0.0
    parts = [rect(0.22, 0.38, 0.48, 0.58), rect(0.21, 0.245, 0.48, 0.68), rect(0.355, 0.39, 0.48, 0.65),
             rect(0.285, 0.315, 0.5, 0.75)]
    for k in range(6):                                                   # battlements
        u0 = 0.225 + k * 0.026
        parts.append(rect(u0, u0 + 0.013, 0.58, 0.6))
    castle = parts[0]
    for p in parts[1:]:
        castle = _math(nt, "MAXIMUM", castle, p)
    spire = _maprange(nt, _math(nt, "ADD", _math(nt, "MULTIPLY", _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", U, 0.3)), 6.0),
                                          _math(nt, "SUBTRACT", V, 0.84)), 0.004, -0.004)
    spire = _math(nt, "MULTIPLY", spire, _maprange(nt, V, 0.74, 0.75))
    dark = _math(nt, "MAXIMUM", _math(nt, "MAXIMUM", sil, crag), _math(nt, "MAXIMUM", castle, spire))
    win = rect(0.295, 0.305, 0.66, 0.68, 0.002)
    img = _math(nt, "MULTIPLY", img, _math(nt, "SUBTRACT", 1.0, _math(nt, "MULTIPLY", dark, 0.93)))
    img = _math(nt, "ADD", img, _math(nt, "MULTIPLY", win, 0.8))
    mist = _math(nt, "MULTIPLY", _maprange(nt, V, 0.32, 0.12, 0.0, 0.25),
                 _maprange(nt, _noise(nt, uv, 4.0, 3.0, 0.5), 0.35, 0.7))
    img = _math(nt, "ADD", img, mist)
    grain = _maprange(nt, _noise(nt, uv, 900.0, 1.0, 0.5), 0.3, 0.7, -0.07, 0.07)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (60.0, 0.6, 1.0)
    nt.links.new(uv, mp.inputs["Vector"])
    scratch = _maprange(nt, _math(nt, "ABSOLUTE", _math(nt, "SUBTRACT", _noise(nt, mp.outputs["Vector"], 3.0, 1.0, 0.5), 0.5)),
                        0.0, 0.006, 0.25, 0.0)
    dust = _maprange(nt, _noise(nt, uv, 140.0, 1.0, 0.5), 0.74, 0.8, 0.0, -0.4)
    img = _math(nt, "ADD", _math(nt, "ADD", img, grain), _math(nt, "ADD", scratch, dust))
    vig, _ = circle(0.5, 0.5, 0.42, 0.45, 1.0)
    img = _math(nt, "MULTIPLY", img, _math(nt, "ADD", _math(nt, "MULTIPLY", vig, 0.75), 0.25), clamp=True)
    col = _mix(nt, img, rgba("#000000"), rgba("#f2f0ff"))
    nt.links.new(col, bsdf.inputs["Emission Color"])
    nt.links.new(col, bsdf.inputs["Base Color"])
    bsdf.inputs["Emission Strength"].default_value = 2.2
    bsdf.inputs["Roughness"].default_value = 0.9
    kit.mats[name] = m
    return m


def _mats(kit, K):
    M = {}
    M["gravel"] = kit.wet(KA.ground_material(kit, "di_gravel", "#2c2a27", "#3d3a35", "#4f4b44", 0.85, 0.6, 0.5,
                                             speck="#6a665e"), 0.4, 0.35, 0.4)
    M["grass"] = KA.ground_material(kit, "di_grass", "#16200f", "#24301a", "#343e24", 0.9, 0.35, 0.5, tufts=0.9)
    M["wood"] = kit.mat("di_screen_wood", "#3a3a3c", 0.8, kind="painted_wood", tile=1.0, bump=0.3, wear=0.4,
                        rand_tint=0.2)
    M["black"] = kit.mat("di_black", "#0d0d0f", 0.7, kind="painted_wood", tile=1.0, bump=0.2, wear=0.3)
    M["steel"] = kit.mat("di_steel", "#5e6266", 0.45, kind="rust", tile=1.0, metallic=0.6, wear=0.55,
                         rand_tint=0.2)
    M["stucco"] = kit.mat("di_stucco", "#c8b9a0", 0.8, kind="stucco", tile=1.0, bump=0.3, streaks=0.7,
                          streak_period=2.5)
    M["trim"] = K.fgm(kit, "trim")
    M["iron"] = K.fgm(kit, "iron_dark")
    M["board"] = kit.mat("di_fence", "#4f4436", 0.85, kind="wood", tile=0.6, bump=0.5, rand_tint=0.4)
    M["sign"] = kit.mat("di_sign_teal", "#1f5f66", 0.5, kind="rust", tile=0.8, metallic=0.3, wear=0.5)
    M["glass_dark"] = K.fgm(kit, "glass_dark")
    M["warm"] = kit.mat("di_window", "#ffe0b0", 0.5, emit=3.0, emit_color="#ffc888", emit_rand=0.4)
    M["speaker"] = kit.mat("di_speaker", "#6a7068", 0.5, kind="rust", tile=0.4, metallic=0.5, wear=0.5,
                           rand_tint=0.3)
    return M


def screen_tower(kit, K, B, M, rng):
    y0, w, z0, h = SCREEN_Y, SCREEN_W, SCREEN_Z0, SCREEN_H
    bm = K.new_bm()                                                       # the face: a thick wall of panels
    K.bm_box(bm, (0, y0 - 0.25, z0 + h / 2), (w + 1.2, 0.5, h + 1.0))
    ob = kit.obj("screen_face", bm, [M["wood"]], bevel=0.02)
    sb = K.new_bm()
    sb.verts.ensure_lookup_table()
    v = [sb.verts.new(p) for p in ((-w / 2, y0 + 0.01, z0), (w / 2, y0 + 0.01, z0), (w / 2, y0 + 0.01, z0 + h),
                                   (-w / 2, y0 + 0.01, z0 + h))]
    f = sb.faces.new(v)
    uvl = sb.loops.layers.uv.new("UVMap")
    for loop, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop[uvl].uv = uv
    so = kit.obj("screen_image", sb, [screen_material(kit)], col="PRACTICAL")
    so.visible_shadow = False
    so["emit_flicker"], so["phase"] = 0.35, 0.7
    seams = B.bm("screen_seams", [M["wood"]], col="DRESSING")
    for k in range(1, 13):
        K.bm_box(seams, (-w / 2 + k * w / 13, y0 + 0.005, z0 + h / 2), (0.012, 0.01, h), rand=rng.random())
    for k in range(1, 6):
        K.bm_box(seams, (0, y0 + 0.005, z0 + k * h / 6), (w, 0.01, 0.01), rand=rng.random())
    fr = K.new_bm()                                                       # black masking border + cap
    K.bm_box(fr, (0, y0 + 0.05, z0 - 0.35), (w + 1.3, 0.12, 0.7))
    K.bm_box(fr, (0, y0 + 0.05, z0 + h + 0.35), (w + 1.3, 0.12, 0.7))
    for sx in (-1, 1):
        K.bm_box(fr, (sx * (w / 2 + 0.35), y0 + 0.05, z0 + h / 2), (0.7, 0.12, h + 1.4))
    K.bm_box(fr, (0, y0 - 0.25, z0 + h + 0.85), (w + 1.6, 0.9, 0.3), mi=1)
    kit.obj("screen_border", fr, [M["black"], M["steel"]], col="DRESSING", bevel=0.01)
    tr = B.bm("screen_trusses", [M["steel"]], col="DRESSING")             # the lattice behind it
    for k in range(9):
        x = -w / 2 - 0.3 + k * (w + 0.6) / 8
        K.bm_beam(tr, (x, y0 - 0.6, 0.0), (x, y0 - 0.6, z0 + h + 0.8), 0.25, 0.25, rand=rng.random())
        K.bm_beam(tr, (x, y0 - 5.0, 0.0), (x, y0 - 0.7, z0 + h * 0.75), 0.2, 0.2, rand=rng.random())
        for zz in (3.0, 7.0, 11.0):
            yb = y0 - 0.6 - 4.4 * (1 - min(1.0, zz / (z0 + h * 0.75)))
            K.bm_beam(tr, (x, y0 - 0.6, zz), (x, yb, zz), 0.1, 0.1, rand=rng.random())
        if k < 8:
            x2 = -w / 2 - 0.3 + (k + 1) * (w + 0.6) / 8
            for zz in (2.0, 6.0, 10.0, 14.0):
                K.bm_beam(tr, (x, y0 - 0.65, zz), (x2, y0 - 0.65, zz + 3.0), 0.08, 0.08, rand=rng.random())
                K.bm_beam(tr, (x, y0 - 0.65, zz + 3.0), (x2, y0 - 0.65, zz), 0.08, 0.08, rand=rng.random())
    bw = K.new_bm()                                                       # base wall under the screen
    K.bm_box(bw, (0, y0 - 0.2, z0 / 2 - 0.5), (w + 1.2, 0.5, z0 - 1.0))
    kit.obj("screen_base", bw, [M["stucco"]], bevel=0.01)
    K.plight(kit, "screen_spill", "AREA", (0.0, y0 + 0.6, z0 + h / 2), "#dfe6ff", 1600.0, volume=0.0, keep=True,
             size=w * 0.8, rot=(-math.pi / 2, 0.0, 0.0))
    for k, x in enumerate((-9.0, 9.0)):                                    # red aircraft lights on the top corners
        rb = K.new_bm()
        K.bm_ball(rb, (x, y0 - 0.25, z0 + h + 1.1), 0.12, 8, 6)
        o = K.glow_obj(kit, "screen_top_light_%d" % k, rb, KA.flick_mat(kit, "screen_top_%d" % k, "#ff6050", 12.0,
                                                                         "#ff2a1a"))
        o["blink"], o["phase"] = 2.6, 1.3 * k
    return ob


def playground(kit, K, M, rng, x0=-8.0, y0=-5.5):
    bm = K.new_bm()
    for sx in (-1, 1):
        for sy in (-1, 1):
            K.bm_rod(bm, (x0 + sx * 2.0, y0 + sy * 0.9, 0.0), (x0 + sx * 1.7, y0, 2.5), 0.05, 6)
    K.bm_rod(bm, (x0 - 1.8, y0, 2.5), (x0 + 1.8, y0, 2.5), 0.06, 8)
    kit.obj("swing_frame", bm, [M["steel"]], col="DRESSING")
    for k, xx in enumerate((-0.8, 0.8)):
        sb = K.new_bm()
        for dx in (-0.22, 0.22):
            K.bm_rod(sb, (dx, 0, 0), (dx, 0, -1.95), 0.008, 4)
        K.bm_box(sb, (0, 0, -1.97), (0.5, 0.2, 0.04))
        s = kit.obj("swing_%d" % k, sb, [M["iron"]], col="DRESSING")
        s.location = (x0 + xx, y0, 2.48)
        s.rotation_euler = (0.25 * k, 0.0, 0.0)
        s["sway"] = 9.0 + 5.0 * k
    sl = K.new_bm()
    K.bm_poly_slab(sl, [(x0 + 3.0, y0 - 0.3, 1.6), (x0 + 5.2, y0 - 0.3, 0.2), (x0 + 5.2, y0 + 0.3, 0.2),
                        (x0 + 3.0, y0 + 0.3, 1.6)], 0.05)
    for k in range(6):
        K.bm_rod(sl, (x0 + 2.7, y0 - 0.3, 0.27 * k), (x0 + 2.7, y0 + 0.3, 0.27 * k), 0.02, 5)
    for sy in (-0.3, 0.3):
        K.bm_rod(sl, (x0 + 2.6, y0 + sy, 0.0), (x0 + 3.0, y0 + sy, 1.7), 0.035, 6)
    kit.obj("slide", sl, [M["steel"]], col="DRESSING")


def speaker_post(kit, K, B, M, rng, x, y, hooked=None):
    """Pipe post with a junction box and two window speakers hanging on hooks; if `hooked` (car window point)
    is given, one speaker hangs on that window instead, its coiled cord sagging back to the post."""
    pb = B.bm("speaker_posts", [M["steel"]], col="DRESSING")
    K.bm_rod(pb, (x, y, 0.0), (x, y, 1.15), 0.04, 6, rand=rng.random())
    K.bm_box(pb, (x, y, 1.2), (0.2, 0.14, 0.16), rand=rng.random())
    sp = B.bm("speakers", [M["speaker"], M["glass_dark"]], col="DRESSING")
    for sx in (-1, 1):
        if hooked and sx > 0:
            p = Vector(hooked)
            K.bm_box(sp, tuple(p + Vector((0.0, 0.0, -0.12))), (0.06, 0.22, 0.18), rand=rng.random())
            K.bm_box(sp, tuple(p + Vector((0.032, 0.0, -0.12))), (0.01, 0.18, 0.14), mi=1)
            KA.wire(kit, "cord_%d_%d" % (int(x * 10), int(y * 10)), (x + 0.1, y, 1.1), tuple(p + Vector((0, 0, -0.2))),
                    sag=0.45, r=0.008)
            continue
        K.bm_box(sp, (x + sx * 0.17, y, 1.05), (0.14, 0.22, 0.18), rand=rng.random())
        K.bm_box(sp, (x + sx * 0.245, y, 1.05), (0.01, 0.18, 0.14), mi=1)


def snack_bar(kit, K, B, M, rng, y0=22.0):
    """Snack bar + projection booth, its long south face toward the screen at y = y0 (built facing -y, K's own
    convention): stucco walls, a flat roof with a deep fascia, lit serving windows with a counter, the booth's
    projector ports, neon SNACK BAR and a cyan sweep, a patio with a railing of individual balusters."""
    W, D, H = 16.0, 8.0, 3.6
    bm = K.new_bm()
    K.bm_box(bm, (0, y0 + D / 2, H / 2), (W, D, H))
    K.bm_box(bm, (0, y0 + D / 2 - 0.1, H + 0.3), (W + 0.6, D + 0.8, 0.6), mi=1)
    K.bm_box(bm, (0, y0 + D / 2 + 1.0, H + 0.6 + 1.2), (6.0, 4.0, 2.4))         # projection booth
    K.bm_box(bm, (0, y0 + D / 2 + 1.0, H + 0.6 + 2.5), (6.4, 4.4, 0.2), mi=1)
    ob = kit.obj("snack_bar", bm, [M["stucco"], M["trim"]], bevel=0.01)
    wb = B.bm("snack_windows", [M["warm"]], col="PRACTICAL", shadow=False)
    gb = B.bm("snack_frames", [M["trim"], M["steel"]], col="DRESSING")
    for k in range(4):
        x = -6.0 + k * 4.0
        K.bm_box(wb, (x, y0 - 0.02, 1.9), (2.6, 0.04, 1.2), rand=rng.random())
        K.bm_box(gb, (x, y0 - 0.25, 1.25), (2.9, 0.5, 0.08))                      # counter
        for xx in (x - 1.35, x, x + 1.35):
            K.bm_box(gb, (xx, y0 - 0.05, 1.9), (0.06, 0.08, 1.3), mi=1)
        K.bm_box(gb, (x, y0 - 0.05, 2.55), (2.8, 0.08, 0.08), mi=1)
    for k, x in enumerate((-1.6, 0.0, 1.6)):                                   # projector ports
        pb = K.new_bm()
        K.bm_box(pb, (x, y0 + D / 2 - 1.02, H + 1.9), (0.5, 0.04, 0.36))
        K.glow_obj(kit, "projector_port_%d" % k, pb, KA.emit_mat(kit, "port", "#eef2ff", 14.0, "#dfe6ff"),
                   smooth=False)
    K.sign_text(kit, "snack_neon", "SNACK BAR", (0.0, y0 - 0.55, H + 0.32), 0.0, 0.55, K.fgm(kit, "neon_pink"),
                col="PRACTICAL", outline=0.02, fit=7.5, flicker_char=6,
                flicker_mat=K.flicker_mat(kit, "snack_B", "neon_pink"))
    KA.neon_tube(kit, "snack_sweep", [(-7.6, y0 - 0.62, H + 0.05), (7.6, y0 - 0.62, H + 0.05)], K.fgm(kit, "neon_cyan"),
                 0.03)
    KA.neon_tube(kit, "snack_sweep2", [(-7.6, y0 - 0.62, H + 0.58), (7.6, y0 - 0.62, H + 0.58)], K.fgm(kit, "neon_cyan"),
                 0.03)
    K.plight(kit, "snack_neon_light", "POINT", (0.0, y0 - 1.6, H + 0.2), "#ff4fb8", 80.0, radius=0.5, volume=0.5,
             keep=True)
    K.plight(kit, "snack_counter_light", "AREA", (0.0, y0 - 1.2, 2.6), "#ffd0a0", 220.0, volume=0.0, keep=True,
             size=12.0, rot=(0.0, 0.0, 0.0))
    K.sign_text(kit, "refresh_neon", "REFRESHMENTS", (0.0, y0 + D + 0.55, H + 0.32), 180.0, 0.45,
                K.fgm(kit, "neon_cyan"), col="PRACTICAL", outline=0.015, fit=7.5)
    pt = K.new_bm()                                                            # patio + railing
    K.bm_box(pt, (0, y0 - 3.0, 0.08), (W, 5.6, 0.16))
    kit.obj("snack_patio", pt, [kit.mat("di_patio", "#6d675e", 0.8, kind="tiles", tile=1.0, bump=0.3, grime=0.6)],
            col="WALK")
    for seg in ((-8.0, -1.3), (1.3, 8.0)):
        rb = K.new_bm()
        K.bm_box(rb, ((seg[0] + seg[1]) / 2, y0 - 5.8, 1.05), (seg[1] - seg[0], 0.09, 0.07), mi=0)
        K.bm_box(rb, ((seg[0] + seg[1]) / 2, y0 - 5.8, 0.3), (seg[1] - seg[0], 0.07, 0.06), mi=0)
        x = seg[0]
        while x <= seg[1] + 1e-3:
            K.bm_box(rb, (x, y0 - 5.8, 0.6), (0.1, 0.1, 1.15), mi=1)
            x += 2.2
        x = seg[0] + 0.12
        while x < seg[1] - 0.05:
            if rng.random() > 0.04:
                K.bm_box(rb, (x, y0 - 5.8, 0.67), (0.035, 0.035, 0.72), mi=0, rand=rng.random())
            x += 0.12
        kit.obj("patio_rail_%d" % int(seg[0]), rb, [M["trim"], M["steel"]], bevel=0.004)
    tb = B.bm("picnic_tables", [M["board"]], col="DRESSING")
    for k, (x, y) in enumerate(((-5.0, y0 - 3.2), (-1.8, y0 - 2.4), (4.5, y0 - 3.5))):
        K.bm_box(tb, (x, y, 0.85), (1.9, 0.8, 0.06), rand=rng.random())
        for sy in (-1, 1):
            K.bm_box(tb, (x, y + sy * 0.65, 0.5), (1.9, 0.3, 0.05), rand=rng.random())
        for sx in (-1, 1):
            K.bm_beam(tb, (x + sx * 0.75, y - 0.7, 0.16), (x + sx * 0.75, y + 0.7, 0.16), 0.06, 0.06)
            K.bm_beam(tb, (x + sx * 0.75, y - 0.6, 0.16), (x + sx * 0.75, y, 0.84), 0.06, 0.06)
            K.bm_beam(tb, (x + sx * 0.75, y + 0.6, 0.16), (x + sx * 0.75, y, 0.84), 0.06, 0.06)
    return ob


def ticket_booth(kit, K, M, rng, x, y):
    bm = K.new_bm()
    K.bm_box(bm, (x, y, 1.3), (2.0, 2.4, 2.6))
    K.bm_box(bm, (x, y, 2.75), (2.8, 3.2, 0.25), mi=1)
    K.bm_box(bm, (x + 1.01, y, 1.65), (0.04, 1.6, 0.9), mi=2)
    ob = kit.obj("ticket_booth", bm, [M["stucco"], M["trim"], M["glass_dark"]], bevel=0.01)
    gb = K.new_bm()
    K.bm_box(gb, (x + 0.95, y, 1.65), (0.02, 1.5, 0.8))
    K.glow_obj(kit, "ticket_window", gb, KA.emit_mat(kit, "ticket_glow", "#fff0d0", 5.0, "#ffd08a"), smooth=False)
    K.plight(kit, "ticket_light", "POINT", (x + 1.6, y, 1.8), "#ffc070", 40.0, radius=0.2, volume=0.5, keep=True)
    K.sign_text(kit, "ticket_sign", "TICKETS", (x + 1.42, y, 2.75), 90.0, 0.26, K.fgm(kit, "letters_red"),
                extrude=0.03)
    bb = K.new_bm()                                                             # barrier arm, striped
    K.bm_box(bb, (x + 1.8, y + 1.6, 0.5), (0.3, 0.3, 1.0), mi=0)
    for k in range(8):
        K.bm_box(bb, (x + 1.8, y + 1.8 + 0.45 * k, 1.0), (0.08, 0.45, 0.08), mi=k % 2)
    kit.obj("barrier_arm", bb, [kit.mat("di_bar_red", "#b8261e", 0.5), kit.mat("di_bar_white", "#e8e4d8", 0.5)],
            col="DRESSING", bevel=0.005)
    return ob


def roadside_sign(kit, K, M, rng, x, y):
    """The tall roadside sign: two poles, a tilted teal board with STARLITE in neon, DRIVE-IN below, a chasing
    bulb arrow, and a spinning star on top."""
    bm = K.new_bm()
    for dx in (-1.5, 1.5):
        K.bm_rod(bm, (x + dx, y, 0.0), (x + dx, y, 7.5), 0.12, 10)
    K.bm_box(bm, (x, y, 6.6), (5.8, 0.35, 2.2), mi=1)
    K.bm_box(bm, (x, y, 4.6), (4.6, 0.3, 1.1), mi=1)
    kit.obj("roadside_sign", bm, [M["steel"], M["sign"]], bevel=0.01)
    K.sign_text(kit, "starlite_neon", "STARLITE", (x, y + 0.2, 6.6), 180.0, 0.95, K.fgm(kit, "neon_cyan"),
                col="PRACTICAL", outline=0.03, fit=5.2)
    K.sign_text(kit, "drivein_neon", "DRIVE-IN", (x, y + 0.18, 4.6), 180.0, 0.6, K.fgm(kit, "neon_red"),
                col="PRACTICAL", outline=0.02, fit=4.2)
    K.plight(kit, "roadside_light", "POINT", (x, y + 1.2, 5.6), "#40e0ff", 90.0, radius=0.5, volume=0.5, keep=True)
    for k in range(20):
        u = k / 19.0
        bb = K.new_bm()
        K.bm_ball(bb, (x - 2.9 + 5.8 * u, y + 0.2, 7.78), 0.07, 8, 6)
        o = K.glow_obj(kit, "roadside_bulb_%d" % k, bb, KA.flick_mat(kit, "rbulb_%d" % k, "#fff0c8", 10.0, "#ffc060"))
        o["blink"], o["phase"] = 1.4, -k * 1.4 / 7.0
    st = K.new_bm()
    pts = []
    for k in range(10):
        a = math.pi / 2 + k * math.pi / 5
        r = 0.9 if k % 2 == 0 else 0.38
        pts.append((r * math.cos(a), 0.0, r * math.sin(a)))
    K.bm_poly_slab(st, pts, 0.12)
    star = kit.obj("roadside_star", st, [KA.emit_mat(kit, "star", "#fff4c0", 8.0, "#ffd060")], col="PRACTICAL")
    star.location = (x, y, 8.6)
    star["spin"] = 0.18
    return star


def build(kit, K):
    KA.init(K)
    rng = kit.rng = random.Random(9911)
    B = K.Batch(kit)
    M = _mats(kit, K)
    # --- ground
    g = K.new_bm()
    K.bm_box(g, (0, -15, -0.25), (220.0, 170.0, 0.5))
    kit.obj("field", g, [M["grass"]], col="WALK")
    lot = K.new_bm()
    K.bm_box(lot, (0.0, 12.0, 0.0), (68.0, 34.0, 0.04))
    K.bm_box(lot, (-20.0, 44.0, 0.0), (6.0, 30.0, 0.04))
    kit.obj("lot", lot, [M["gravel"]], col="WALK")
    ramps = B.bm("car_ramps", [M["gravel"]], col="DRESSING")
    for y0 in ROWS:                                                          # low humps the cars nose up on
        for k in range(-30, 31):
            x = k * 1.0
            K.bm_box(ramps, (x, row_y(y0, x) - 1.4, 0.04), (1.05, 1.2, 0.08), rand=rng.random())
    # --- screen, playground, scarecrow strip
    screen_tower(kit, K, B, M, rng)
    playground(kit, K, M, rng)
    # --- cars in curved rows, angled to the screen; speaker posts between the slots
    palette = ["#7a2e2e", "#2f4f6f", "#d8cfa8", "#3f5f3a", "#8f6a2a", "#5a5f66", "#a8c0c0", "#6a3a5a", "#202a38",
               "#c8b070"]
    kinds = ["sedan", "sedan", "wagon", "pickup", "compact", "sedan"]
    n = 0
    for ri, y0 in enumerate(ROWS):
        for k in range(-8, 9):
            x = k * 3.4
            y = row_y(y0, x)
            px, py = x + 1.7, row_y(y0, x + 1.7) - 0.6
            empty = rng.random() < 0.35 or (ri == 0 and 0.0 < x < 6.0) or (ri == 0 and -12.5 < x < -3.5)
            if abs(x) > 27.0:
                continue
            yaw = math.degrees(math.atan2(-x, (10.0 + y)))
            hooked = None
            if not empty:
                KA.car(kit, "car_%d" % n, x, y, yaw, rng.choice(palette), rng.choice(kinds), seed=n,
                       lights=rng.random() < 0.12)
                hooked = (x + 1.0, y - 0.4, 1.35) if rng.random() < 0.5 else None
                n += 1
            if px < 27.0:
                speaker_post(kit, K, B, M, rng, px, py, hooked)
    # --- snack bar / booth, string lights, the projector beam
    snack_bar(kit, K, B, M, rng, 22.0)
    hooks = []
    for k, (x, y) in enumerate(((-14.0, 15.0), (14.0, 15.0), (-24.0, 6.0), (24.0, 6.0), (0.0, 13.0))):
        pb = K.new_bm()
        K.bm_rod(pb, (x, y, 0.0), (x, y, 4.6), 0.08, 8, r2=0.06)
        kit.obj("festoon_pole_%d" % k, pb, [M["board"]], bevel=0.005)
        hooks.append((x, y, 4.5))
    corners = [(-8.0, 21.6, 3.9), (8.0, 21.6, 3.9), (-3.0, 21.6, 3.9), (3.0, 21.6, 3.9)]
    for k, (a, b) in enumerate(((corners[0], hooks[0]), (corners[1], hooks[1]), (hooks[0], hooks[2]),
                                (hooks[1], hooks[3]), (corners[2], hooks[4]), (corners[3], hooks[4]))):
        K.string_lights(kit, B, "festoon_%d" % k, a, b, sag=0.7, spacing=0.6, dead=0.12,
                        flick=(3,) if k == 2 else (), lights=(4,) if k < 4 else (), energy=10.0)
    beam_from = (0.0, 25.0 - 1.06, 3.6 + 1.9)
    tgt = Vector((0.0, SCREEN_Y, SCREEN_Z0 + SCREEN_H / 2))
    d = tgt - Vector(beam_from)
    bl = K.plight(kit, "projector_beam", "SPOT", beam_from, "#e8eeff", 4000.0, radius=0.05, volume=1.0, keep=True,
                  rot=tuple(d.to_track_quat("-Z", "Y").to_euler()), spot=(46.0, 0.15))
    bl["emit_flicker"], bl["phase"] = 0.35, 0.7
    # --- entrance: ticket booth, barrier, roadside sign
    ticket_booth(kit, K, M, rng, -23.0, 40.0)
    roadside_sign(kit, K, M, rng, -27.0, 54.0)
    # --- lot lights (cold mercury, one stutters), board fence
    for k, (x, y) in enumerate(((-31.0, 0.0), (31.0, 0.0), (-31.0, 24.0), (31.0, 24.0))):
        lb = K.new_bm()
        K.bm_rod(lb, (x, y, 0.0), (x, y, 8.0), 0.12, 10, r2=0.08)
        sx = -1 if x > 0 else 1
        K.bm_rod(lb, (x, y, 7.8), (x + sx * 1.4, y, 8.0), 0.04, 6)
        K.bm_cyl(lb, (x + sx * 1.6, y, 7.75), 0.32, 0.25, 16, r2=0.1)
        kit.obj("lot_light_%d" % k, lb, [M["board"]], col="DRESSING")
        gb = K.new_bm()
        K.bm_cyl(gb, (x + sx * 1.6, y, 7.62), 0.26, 0.14, 16)
        mat = KA.flick_mat(kit, "lotlight_%d" % k, "#e8fff4", 12.0, "#b0ffe0")
        o = K.glow_obj(kit, "lot_light_globe_%d" % k, gb, mat)
        lt = K.plight(kit, "lot_light_%d_l" % k, "SPOT", (x + sx * 1.6, y, 7.5), "#a8e8e0", 700.0, radius=0.2,
                      volume=0.8, keep=True, rot=(0.0, 0.0, 0.0), spot=(110.0, 0.6))
        if k == 2:
            for oo in (o, lt):
                oo["emit_flicker"], oo["phase"] = 0.9, 2.0
    fb = B.bm("board_fence", [M["board"]], col="DRESSING")
    for sx in (-1, 1):
        y = -6.0
        while y < 30.0:
            K.bm_box(fb, (sx * 34.0, y, 1.0), (0.05, 0.16, rng.uniform(1.85, 2.05)), rand=rng.random())
            y += 0.18
        for zz in (0.5, 1.5):
            K.bm_box(fb, (sx * 34.1, 12.0, zz), (0.06, 36.0, 0.1))
    # --- field behind: trees, treeline, hills, mist, moon
    for k in range(9):
        x = rng.uniform(-40, 40)
        y = rng.uniform(-32, -18)
        if abs(x) < 16:
            x += 30 * (1 if x >= 0 else -1)
        KA.conifer(kit, B, "field_pine_%d" % k, x, y, h=rng.uniform(8, 13), r=rng.uniform(2.4, 3.4), mat_key="pine",
                   seed=k)
    for k in range(5):
        KA.bare_tree(kit, B, "field_oak_%d" % k, rng.uniform(-30, 30), rng.uniform(-40, -26), h=rng.uniform(7, 10),
                     seed=k)
    KA.treeline(kit, "treeline_s", -110.0, 110.0, -55.0, 10.0, (9.0, 16.0), seed=3, mat_key="pine")
    KA.treeline(kit, "treeline_n", -110.0, 110.0, 62.0, 6.0, (8.0, 12.0), seed=4, mat_key="oak")

    def hill(x, y):
        u = max(0.0, (-y - 62.0) / 40.0)
        return -0.5 + 18.0 * u ** 1.2 + 5.0 * math.sin(x * 0.035) * u
    KA.far_hills(kit, "far_hills", -110.0, 110.0, -100.0, -62.0, hill, "#10161f")
    KA.far_cottages(kit, B, "far_houses", 7, (-100.0, 100.0), (-95.0, -75.0), hill, seed=5, lit=0.5)
    for k, (c, s) in enumerate((((0.0, 10.0, 1.0), (70.0, 40.0, 2.0)), ((0.0, -25.0, 1.5), (120.0, 30.0, 3.0)))):
        K.fog_bank(kit, "haze_%d" % k, c, s, density=0.06 if k == 0 else 0.05, drift=2.0)
    KA.moon_sky(kit, (0.0, 0.0, 0.0), 35.0, 24.0, dist=95.0, seed=6, moon_r=3.2, sun_energy=0.5)
    B.flush()
    # --- anchors
    kit.spawn("front_strip", (-1.5, -1.6, 0.02), 0.0)
    kit.spawn("aisle_1", (1.8, 6.4, 0.02), 200.0)
    kit.spawn("aisle_2", (0.0, 13.5, 0.02), 180.0)
    kit.spawn("patio", (0.0, 18.5, 0.16), 180.0)
    kit.spawn("entrance", (-20.0, 38.0, 0.02), 180.0)
    kit.waypoint("crane_establish", (-18.0, 30.0, 14.0), (0.0, -8.0, 8.0), 22)
    kit.waypoint("aisle_glide", (-18.0, 6.6, 1.6), (4.0, -8.0, 6.0), 26)
    kit.waypoint("strip_low", (2.8, 1.2, 0.35), (5.0, -3.5, 2.0), 20)
    kit.waypoint("ots_aisle", (2.55, 7.7, 1.95), (5.0, -3.5, 2.3), 30)
    kit.waypoint("reveal_lot", (8.0, -7.2, 1.9), (-7.0, 15.0, 3.0), 20)
    kit.waypoint("snack_wide", (12.0, 12.5, 3.2), (0.0, 21.0, 2.5), 24)
    rules = [("scarecrow strip", (2.0, -6.5, 0.05), (9.0, 0.3, 4.0), "SOLID")]
    sights = [("low -> scarecrow", kit.waypoints["strip_low"]["pos"], (5.0, -3.5, 2.0)),
              ("ots -> scarecrow", kit.waypoints["ots_aisle"]["pos"], (5.0, -3.5, 2.3))]
    K.audit(kit, rules, sights)
    return {"name": "1950s drive-in cinema, moonlit, the late show running", "recommended_lighting": "moonlit_night"}
