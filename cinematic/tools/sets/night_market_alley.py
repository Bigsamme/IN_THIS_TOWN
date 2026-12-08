"""night_market_alley: a narrow old-town alley packed with a night market after rain.

Wet cobbles z = 0 run north (+y) between tall, mismatched shophouses (x = +-4.6): roller-shuttered and lit
shopfronts, upper sash windows with AC units, balconies with railings and laundry, projecting blade signs
lettered in glowing glyphs. Down both sides: food stalls under sagging striped tarps on poles, with
counters, bowls, crates, stools and gas bottles, menu boards of painted glyphs, bare bulbs, paper lanterns,
woks over gas flames sending up steam. Overhead a tangle of cables and strings of red lanterns. At the north
end a steel gate arch carries a big glyph signboard (the creature's perch, top at z 7.6); past it, the
street and the lit towers of the city.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_c as KC  # noqa: E402

XF = 4.6                    # facade line either side
GATE_Y = 18.0
GATE_TOP = 7.6


def _aim(src, dst):
    from mathutils import Vector
    d = (Vector(dst) - Vector(src)).normalized()
    return tuple(d.to_track_quat("-Z", "Y").to_euler())


def glyph(f, bm, cx, cz, s, rng, y=0.0, d=0.04, mi=0, w=0.11):
    """A made-up, script-like character from 3-6 strokes on a 3x3 grid (bars, a box radical, hooks, dots),
    s metres square, standing in the local XZ plane at local y."""
    t = w * s
    picks = rng.sample(range(10), rng.randint(3, 6))
    for k in picks:
        if k < 3:                                                   # horizontal bars (top / middle / bottom)
            z = cz + (k - 1) * s * 0.4
            L = s * rng.uniform(0.5, 0.95)
            f.box(bm, (cx + rng.uniform(-0.1, 0.1) * s, y, z), (L, d, t), mi=mi)
        elif k < 6:                                                 # vertical strokes (left / centre / right)
            x = cx + (k - 4) * s * 0.4
            L = s * rng.uniform(0.5, 0.95)
            f.box(bm, (x, y, cz + rng.uniform(-0.1, 0.1) * s), (t, d, L), mi=mi)
        elif k == 6:                                                # a small box radical
            bx, bz, bs = cx - 0.25 * s, cz + 0.2 * s, 0.38 * s
            for dz in (-bs / 2, bs / 2):
                f.box(bm, (bx, y, bz + dz), (bs, d, t * 0.8), mi=mi)
            for dx in (-bs / 2, bs / 2):
                f.box(bm, (bx + dx, y, bz), (t * 0.8, d, bs), mi=mi)
        elif k == 7:                                                # a slanting sweep
            a = rng.choice((-0.6, 0.6))
            vs = f.box(bm, (cx + 0.15 * s * (1 if a > 0 else -1), y, cz - 0.2 * s), (t, d, 0.6 * s), mi=mi)
            import bmesh
            from mathutils import Matrix
            c = f.p((cx + 0.15 * s * (1 if a > 0 else -1), y, cz - 0.2 * s))
            yw = math.radians(f.yaw)
            R = Matrix.Rotation(yw, 3, "Z") @ Matrix.Rotation(a, 3, "Y") @ Matrix.Rotation(-yw, 3, "Z")
            bmesh.ops.rotate(bm, cent=c, matrix=R, verts=list(vs))
        elif k == 8:                                                # dots
            for j in range(rng.randint(1, 3)):
                f.box(bm, (cx + rng.uniform(-0.35, 0.35) * s, y, cz + rng.uniform(-0.35, 0.35) * s), (t, d, t), mi=mi)
        else:                                                       # a hook
            f.box(bm, (cx + 0.3 * s, y, cz), (t, d, 0.7 * s), mi=mi)
            f.box(bm, (cx + 0.2 * s, y, cz - 0.35 * s), (0.25 * s, d, t), mi=mi)


def shophouse(kit, K, B, name, side, y0, y1, H, wall, lit_shop, rng, blade=None, balcony=False, ac=True):
    """A narrow shophouse facing the alley (side -1: west row facing +x, side +1: east row facing -x)."""
    yaw = 90.0 if side < 0 else -90.0
    yc = (y0 + y1) / 2
    W = y1 - y0
    f = K.LF((side * XF, yc, 0.0), yaw)                     # local x along the facade, local -y = into the alley
    trim = kit.mats.get("c_mkt_trim") or kit.mat("c_mkt_trim", "#d8d0bc", 0.6, kind="painted_wood", wear=0.5,
                                                 rand_tint=0.2)
    glass = kit.mats.get("c_mkt_glass") or kit.mat("c_mkt_glass", "#12161c", 0.1, metallic=0.2)
    bm = K.new_bm()
    f.box(bm, (0.0, 3.0, H / 2), (W, 6.0, H), rand=rng.random())                 # the block
    f.box(bm, (0.0, -0.15, H + 0.15), (W + 0.1, 0.5, 0.3), mi=1)                 # cornice
    f.box(bm, (0.0, -0.12, 3.6), (W, 0.24, 0.22), mi=1)                         # string course over the shop
    for s in (-1, 1):
        f.box(bm, (s * (W / 2 - 0.15), -0.08, 1.8), (0.3, 0.16, 3.6), mi=1)    # pilasters
    kit.obj(name, bm, [wall, trim, glass], col="SOLID", bevel=0.01)
    # shopfront: lit glazing or a roller shutter
    sb = K.new_bm()
    if lit_shop:
        sg = K.new_bm()
        f.box(sg, (0.0, -0.02, 1.55), (W - 0.8, 0.03, 2.7))
        K.glow_obj(kit, name + "_shop_glow", sg, kit.mats.get("c_shop_lit") or kit.mat(
            "c_shop_lit", "#ffe2b0", 0.3, emit=2.2, emit_color="#ffc070", emit_rand=0.4), smooth=False)
        f.box(sb, (0.0, -0.06, 1.55), (0.06, 0.08, 2.7), mi=1)
        f.box(sb, (0.0, -0.06, 2.6), (W - 0.8, 0.08, 0.06), mi=1)
        K.plight(kit, name + "_shop_light", "POINT", f.p((0.0, -0.8, 2.4)), "#ffc070", 70.0, radius=0.3,
                 volume=0.4)
    else:
        f.box(sb, (0.0, -0.05, 1.55), (W - 0.8, 0.04, 2.9))
        f.box(sb, (0.0, -0.18, 3.15), (W - 0.6, 0.3, 0.3), mi=1)
    kit.obj(name + "_front", sb, [kit.mats.get("c_mkt_shutter") or kit.mat(
        "c_mkt_shutter", "#7a7c7a", 0.5, kind="corrugated", tile=1.6, metallic=0.5, wear=0.6, grime=0.9,
        rand_tint=0.35), trim], col="DRESSING")
    # upper floors: windows, AC units, a balcony
    wb = K.new_bm()
    z = 5.2
    k = 0
    while z < H - 0.9:
        n = max(1, int(W / 2.2))
        for i in range(n):
            x = -W / 2 + W / n * (i + 0.5)
            r = rng.random()
            st = "warm" if r < 0.45 else ("dark" if r < 0.85 else "tv")
            if k == 1 and name.endswith("2"):
                st = "flicker"
            KC.window_lf(kit, K, B, f, wb, x, z, 0.9, 1.4, yf=-0.1, style=st, mi_trim=1, mi_glass=2,
                         tag="%s_%d" % (name, k))
            if ac and rng.random() < 0.4:
                f.box(wb, (x + 0.75, -0.45, z - 0.55), (0.7, 0.5, 0.45), mi=3)
                f.box(wb, (x + 0.75, -0.71, z - 0.55), (0.5, 0.02, 0.35), mi=4)
            k += 1
        z += 3.1
    kit.obj(name + "_upper", wb, [wall, trim, glass, kit.mats.get("c_galv_m") or kit.mat(
        "c_galv_m", "#9a9e9e", 0.45, kind="rust", metallic=0.6, wear=0.5, rand_tint=0.3), K.fgm(kit, "iron_dark")],
        col="DRESSING", bevel=0.005)
    if balcony:
        bb = K.new_bm()
        f.box(bb, (0.0, -0.6, 4.35), (W * 0.7, 1.2, 0.15))
        kit.obj(name + "_balcony", bb, [kit.mats.get("c_mkt_conc") or kit.mat(
            "c_mkt_conc", "#8a867c", 0.8, kind="plaster", grime=0.9, streaks=0.8)], col="DRESSING", bevel=0.01)
        a, b = f.p((-W * 0.35, -1.2, 0.0)), f.p((W * 0.35, -1.2, 0.0))
        K.railing(kit, name + "_balcony_rail", [(a[0], a[1]), (b[0], b[1])], h=1.0, spacing=0.13, post=1.2, z=4.42,
                  col="DRESSING", iron="iron_dark", finials=False)
        for j in range(3):                                              # laundry on the rail
            lb = K.new_bm()
            f.box(lb, (-W * 0.25 + j * W * 0.22, -1.24, 4.95), (0.5, 0.02, 0.6))
            lo = kit.obj(name + "_laundry_%d" % j, lb, [kit.mats.get("c_mkt_cloth") or kit.mat(
                "c_mkt_cloth", "#c8c0b0", 0.9, kind="fabric", palette=["#c8c0b0", "#5a7aa0", "#b04a3a", "#e0c060"],
                rand_tint=0.4)], col="DRESSING")
    if blade:                                                       # projecting blade sign of glowing glyphs
        text, col_, flick = blade
        zc = rng.uniform(5.0, 6.5)
        n = len(text)
        hgt = 0.7 * n + 0.3
        bs = K.new_bm()
        f.box(bs, (W * 0.25, -0.85, zc), (0.12, 1.3, hgt), mi=0)
        f.beam(bs, (W * 0.25, 0.0, zc + hgt / 2 - 0.1), (W * 0.25, -1.5, zc + hgt / 2 - 0.1), 0.05, 0.05, mi=1)
        f.beam(bs, (W * 0.25, 0.0, zc - hgt / 2 + 0.1), (W * 0.25, -1.5, zc - hgt / 2 + 0.1), 0.05, 0.05, mi=1)
        kit.obj(name + "_blade", bs, [kit.mats.get("c_blade") or kit.mat("c_blade", "#1a1418", 0.6, kind="painted_wood",
                                                                         wear=0.4), K.fgm(kit, "iron_dark")],
                col="DRESSING")
        gm = kit.mat("c_blade_neon_%s" % name, "#fff0f0", 0.3, emit=6.0, emit_color=col_)
        for sgn in (-1, 1):
            gb = K.new_bm()
            gf = K.LF(f.p((W * 0.25 + sgn * 0.07, -0.85, 0.0)), yaw + 90.0 * sgn)
            for i in range(n):
                glyph(gf, gb, 0.0, zc + hgt / 2 - 0.5 - 0.7 * i, 0.5, rng, y=0.0, d=0.03)
            go = K.glow_obj(kit, name + "_blade_glyphs_%d" % (sgn > 0), gb, gm, smooth=False)
            if flick:
                go["emit_flicker"], go["phase"] = 0.85, 1.3
        lt = K.plight(kit, name + "_blade_light", "POINT", f.p((W * 0.25, -1.0, zc)), col_, 60.0, radius=0.3,
                      volume=0.6, keep=True)
        if flick:
            lt["emit_flicker"], lt["phase"] = 0.85, 1.3


def stall(kit, K, B, name, origin, yaw, rng, tarp_col, wok=False, lanterns=2, bulb=True):
    """A food stall against the shopfronts: counter on trestles with goods, four poles carrying a striped
    tarp that sags and slopes toward the alley (its loose valance flaps), a menu board of painted glyphs,
    bare bulbs / paper lanterns under it, crates, stools, a gas bottle; optionally a wok over a gas flame
    with steam rising."""
    f = K.LF(origin, yaw)                                    # local -y faces the alley
    W, D = 2.6, 1.5
    wood = kit.mats.get("c_stall_wood") or kit.mat("c_stall_wood", "#7a5a3c", 0.7, kind="wood", rand_tint=0.4,
                                                   grime=0.6)
    steel = K.fgm(kit, "iron_dark")
    bm = K.new_bm()
    f.box(bm, (0.0, 0.0, 0.92), (W, 0.75, 0.06))                              # counter top
    f.box(bm, (0.0, 0.34, 0.47), (W, 0.04, 0.9), mi=0)                        # back skirt
    for dx in (-W / 2 + 0.1, W / 2 - 0.1):
        f.box(bm, (dx, 0.0, 0.45), (0.06, 0.7, 0.9), mi=1)
    for dx in (-W / 2, W / 2):                                               # poles
        for dy in (-0.75, 0.75):
            f.rod(bm, (dx, dy, 0.0), (dx, dy, 2.55 if dy > 0 else 2.15), 0.03, 6, mi=1)
    kit.obj(name + "_counter", bm, [wood, steel], col="SOLID", bevel=0.005)
    # tarp: a sagging striped sheet sloping toward the alley
    tm = kit.mat("c_tarp_%s" % name, tarp_col[0], 0.85, kind="fabric", tile=0.4,
                 palette=list(tarp_col), rand_tint=0.2, grime=0.7)
    tb = K.new_bm()
    nx, ny = 10, 5
    pts = {}
    for i in range(nx + 1):
        for j in range(ny + 1):
            u, v = i / nx, j / ny
            x = -W / 2 - 0.15 + (W + 0.3) * u
            y = -0.95 + 1.9 * v
            z = 2.15 + 0.42 * v - 0.14 * math.sin(math.pi * u) * math.sin(math.pi * v) - 0.04 * math.sin(math.pi * u)
            pts[(i, j)] = (x, y, z)
    for i in range(nx):
        for j in range(ny):
            q = [pts[(i, j)], pts[(i + 1, j)], pts[(i + 1, j + 1)], pts[(i, j + 1)]]
            K.bm_poly_slab(tb, [f.p(p) for p in q], 0.015, rand=K.slot(i % 2, 2, rng))
    kit.obj(name + "_tarp", tb, [tm], col="DRESSING", smooth=True)
    vb = K.new_bm()
    f.box(vb, (0.0, 0.0, -0.16), (W + 0.3, 0.015, 0.32))
    vo = kit.obj(name + "_valance", vb, [tm], col="DRESSING")
    vo.location = f.p((0.0, -0.96, 2.13))
    vo.rotation_euler = (0.0, 0.0, math.radians(yaw))
    vo["flap"] = 7.0
    # goods on the counter
    gb = K.new_bm()
    for k in range(rng.randint(5, 9)):
        x = rng.uniform(-W / 2 + 0.3, W / 2 - 0.3)
        f.rod(gb, (x, rng.uniform(-0.2, 0.2), 0.95), (x, 0.0, 1.05), rng.uniform(0.08, 0.14), 10,
              r2=rng.uniform(0.11, 0.17), rand=rng.random())
    for k in range(2):
        f.box(gb, (-W / 2 + 0.4 + 1.6 * k, 0.15, 1.08), (0.5, 0.35, 0.25), mi=1, rand=rng.random())
    kit.obj(name + "_goods", gb, [kit.mats.get("c_bowls") or kit.mat(
        "c_bowls", "#e8e0d0", 0.35, palette=["#e8e0d0", "#c84a3a", "#3a6a9a", "#e8c040"], rand_tint=0.3),
        kit.mats.get("c_crate_p") or kit.mat("c_crate_p", "#3a7ac0", 0.6, palette=["#3a7ac0", "#d84a30", "#40a050"],
                                             rand_tint=0.3)], col="DRESSING", smooth=True)
    # menu board with painted glyphs
    mb = K.new_bm()
    f.box(mb, (0.0, 0.72, 1.75), (1.5, 0.04, 0.9))
    kit.obj(name + "_menu", mb, [kit.mats.get("c_menu") or kit.mat("c_menu", "#e8dcc0", 0.7, kind="painted_wood",
                                                                   wear=0.6, palette=["#e8dcc0", "#d8b040", "#c8382a"],
                                                                   rand_tint=0.3)], col="DRESSING")
    gl = K.new_bm()
    for r in range(2):
        for c in range(4):
            glyph(f, gl, -0.54 + 0.36 * c, 1.97 - 0.42 * r, 0.26, rng, y=0.69, d=0.01)
    kit.obj(name + "_menu_glyphs", gl, [kit.mats.get("c_menu_ink") or kit.mat("c_menu_ink", "#2a1410", 0.6)],
            col="DRESSING")
    # bulbs / paper lanterns under the tarp
    for k in range(lanterns):
        x = -W / 2 + W * (k + 0.5) / lanterns
        p = f.p((x, -0.2, 1.75))
        kit.rope(name + "_lantern_cord_%d" % k, [f.p((x, -0.2, 2.25)), p], 0.004, K.fgm(kit, "wire"))
        lb = K.new_bm()
        K.bm_ball(lb, (0.0, 0.0, -0.22), 0.2, 12, 8, scale=(1.0, 1.0, 1.25))
        lo = K.glow_obj(kit, name + "_lantern_%d" % k, lb, kit.mats.get("c_paper_lantern") or kit.mat(
            "c_paper_lantern", "#ff7a50", 0.6, emit=2.6, emit_color="#ff3a1a", emit_rand=0.3))
        lo.location = p
        lo["sway"], lo["phase"] = 5.0, rng.uniform(0, 6)
        rb = K.new_bm()
        for zz in (-0.02, -0.46):
            K.bm_cyl(rb, (0.0, 0.0, zz - 0.02), 0.09, 0.04, 10)
        ro = kit.obj(name + "_lantern_caps_%d" % k, rb, [K.fgm(kit, "iron_dark")], col="DRESSING")
        ro.parent = lo
    if bulb:
        bb = K.new_bm()
        K.bm_ball(bb, f.p((0.6, 0.3, 1.95)), 0.07, 8, 6)
        K.glow_obj(kit, name + "_bulb", bb, K.fgm(kit, "globe_warm"))
    K.plight(kit, name + "_light", "POINT", f.p((0.0, -0.2, 1.7)), "#ff8a50", 55.0, radius=0.25, volume=0.5)
    # crates, stools, a gas bottle
    cb = K.new_bm()
    for k in range(rng.randint(2, 4)):
        f.box(cb, (rng.choice((-1, 1)) * (W / 2 + 0.35), rng.uniform(-0.3, 0.4), 0.2 + 0.4 * (k % 2)), (0.55, 0.4, 0.38),
              rand=rng.random())
    kit.obj(name + "_crates", cb, [kit.mats["c_crate_p"]], col="DRESSING", bevel=0.01)
    stb = K.new_bm()
    for k in range(rng.randint(2, 3)):
        x = rng.uniform(-W / 2, W / 2)
        y = -1.1 - rng.uniform(0.0, 0.3)
        f.rod(stb, (x, y, 0.0), (x, y, 0.42), 0.16, 10, r2=0.13, rand=rng.random())
    kit.obj(name + "_stools", stb, [kit.mats.get("c_stool") or kit.mat("c_stool", "#d83a2a", 0.5,
                                                                         palette=["#d83a2a", "#3a6ad8", "#e8c030"],
                                                                         rand_tint=0.3)], col="DRESSING")
    gas = K.new_bm()
    f.rod(gas, (W / 2 - 0.3, 0.5, 0.0), (W / 2 - 0.3, 0.5, 0.6), 0.15, 12)
    K.bm_ball(gas, f.p((W / 2 - 0.3, 0.5, 0.6)), 0.15, 10, 6)
    kit.obj(name + "_gas", gas, [kit.mats.get("c_gas") or kit.mat("c_gas", "#3a8a5a", 0.4, wear=0.5)], col="DRESSING")
    if wok:
        wk = K.new_bm()
        c = (-0.6, -0.05, 0.98)
        f.rod(wk, (c[0], c[1], 0.95), (c[0], c[1], 1.06), 0.18, 12)                     # burner ring
        K.bm_ball(wk, f.p((c[0], c[1], 1.3)), 0.34, 16, 8, scale=(1.0, 1.0, 0.32))
        f.rod(wk, (c[0] + 0.3, c[1], 1.3), (c[0] + 0.7, c[1], 1.38), 0.025, 6)        # handle
        kit.obj(name + "_wok", wk, [kit.mats.get("c_wok") or kit.mat("c_wok", "#1a1816", 0.35, metallic=0.8, wear=0.3)],
                col="DRESSING")
        KC.flames(kit, K, name + "_wok_flame", f.p((c[0], c[1], 1.08)), size=0.18, n=6, light=None)
        steam = KC.smoke_column(kit, K, name + "_steam", f.p((c[0], c[1], 1.35)), height=2.4, r0=0.1, r1=0.45,
                                spin=0.22, lean=(0.1, -0.15), strands=3)
        steam.data.materials[0] = KC.smoke_mat(kit, "c_steam", color="#e8e4dc", alpha=0.32, height=2.4)


def build(kit, K):
    import bpy
    rng = kit.rng
    B = K.Batch(kit)
    kit.water_z = -3.0                                     # dry: puddles only
    cob = kit.mat("c_mkt_cobble", "#5a5650", 0.55, kind="cobble", tile=1.0, bump=0.5, macro=0.7, grime=0.8,
                  rand_tint=0.3)
    kit.wet(cob, wetness=0.85, puddles=0.65, scale=0.3)
    # ------------------------------------------------------------------ the alley floor, gutter, drains, steps
    gb = K.new_bm()
    K.bm_box(gb, (0.0, 0.0, -0.15), (2 * XF + 0.4, 64.0, 0.3))
    kit.obj("alley_floor", gb, [cob], col="WALK")
    gt = K.new_bm()
    K.bm_box(gt, (0.0, 0.0, 0.004), (0.5, 64.0, 0.01))
    for k in range(7):
        K.bm_box(gt, (0.0, -27.0 + 9.0 * k, 0.012), (0.55, 0.8, 0.02), mi=1)
    kit.obj("gutter_channel", gt, [kit.mat("c_gutter_stone", "#3a3834", 0.4, kind="stone", grime=0.9),
                                   kit.mat("c_drain", "#1a1a1a", 0.4, kind="rust", metallic=0.6)], col="DRESSING")
    kit.wet(kit.mats["c_gutter_stone"], 1.0, 0.9)
    # ------------------------------------------------------------------ the shophouse rows
    walls = [kit.mat("c_wall_%d" % k, c, 0.85, kind="plaster", tile=1.2, bump=0.3, grime=0.9, streaks=0.9,
                     macro=0.7, rand_tint=0.2) for k, c in enumerate(("#6a8a84", "#b09060", "#a8706a", "#8a8a80",
                                                                      "#c8b890", "#7a6a8a"))]
    blades = {("w", 1): ("ABCD", "#ff3a5a", False), ("e", 0): ("ABC", "#3ad0ff", False), ("w", 3): ("ABCD", "#ffd23a", True),
              ("e", 2): ("ABCDE", "#ff3ab0", False), ("e", 4): ("ABC", "#5aff8a", False)}
    for side, sn in ((-1, "w"), (1, "e")):
        y = -31.0
        k = 0
        while y < 31.0:
            W = rng.uniform(5.0, 7.5)
            y1 = min(31.0, y + W)
            H = rng.uniform(9.0, 15.0)
            shophouse(kit, K, B, "house_%s%d" % (sn, k), side, y, y1, H, walls[(k * 2 + (side > 0)) % len(walls)],
                      lit_shop=rng.random() < 0.55, rng=rng, blade=blades.get((sn, k)), balcony=(k % 2 == 1),
                      ac=True)
            y = y1
            k += 1
    # ------------------------------------------------------------------ stalls down both sides
    tarps = [("#c83a2a", "#e8dcc4"), ("#2a6ab0", "#e8e0d0"), ("#2a8a5a", "#e8dcc0"), ("#e0a020", "#c83a2a"),
             ("#7a3a8a", "#e8dcc0"), ("#c8382a", "#2a2a2a")]
    stalls = [(-1, -21.0, True), (1, -16.5, False), (-1, -11.0, False), (1, -6.5, True), (-1, -1.5, False),
              (1, 3.0, False), (-1, 8.0, True), (1, 12.5, False)]
    for k, (side, y, wok) in enumerate(stalls):
        x = side * (XF - 1.25)
        stall(kit, K, B, "stall_%d" % k, (x, y, 0.0), 90.0 if side < 0 else -90.0, rng, tarps[k % len(tarps)], wok=wok,
              lanterns=2 if k % 3 else 3, bulb=(k % 2 == 0))
    # ------------------------------------------------------------------ overhead: cables and lantern strings
    for k in range(16):
        y = -28.0 + 3.6 * k + rng.uniform(-1.0, 1.0)
        za, zb = rng.uniform(5.0, 9.0), rng.uniform(5.0, 9.0)
        kit.rope("cable_%d" % k, [(-XF + 0.05, y, za), (0.0, y + rng.uniform(-0.8, 0.8), (za + zb) / 2 - rng.uniform(0.4, 1.0)),
                                  (XF - 0.05, y + rng.uniform(-1.5, 1.5), zb)], 0.012, K.fgm(kit, "wire"))
    lan_m = kit.mat("c_string_lantern", "#ff8a60", 0.6, emit=3.0, emit_color="#ff3a1a", emit_rand=0.4,
                    emit_palette=["#ff3a1a", "#ff5a2a", "#ff2a2a", "#ffb03a"])
    for k, (ya, yb, z) in enumerate(((-26.0, -18.0, 4.6), (-18.0, -8.0, 4.9), (-8.0, 2.0, 4.6), (2.0, 12.0, 4.9))):
        a, b = (-XF + 0.1, ya, z), (XF - 0.1, yb, z)
        kit.rope("lantern_string_%d" % k, [a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, z - 0.7), b], 0.006,
                 K.fgm(kit, "wire"))
        lb = K.new_bm()
        n = 9
        for j in range(1, n):
            u = j / n
            p = (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, z - 2.8 * u * (1 - u) * 1.0 - 0.25)
            K.bm_ball(lb, p, 0.17, 10, 7, scale=(1.0, 1.0, 1.2), rand=rng.random())
        lo = K.glow_obj(kit, "lanterns_overhead_%d" % k, lb, lan_m)
        lo["sway"], lo["phase"] = 1.5, k * 1.3
        lt = K.plight(kit, "lantern_string_light_%d" % k, "POINT", ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, z - 0.9),
                      "#ff5a2a", 90.0, radius=0.5, volume=0.5, shadow=False, keep=True)
    # caged wall lanterns on a few pilasters
    for k, (side, y) in enumerate(((-1, -14.0), (1, -2.0), (-1, 10.5), (1, 15.0))):
        f = K.LF((side * (XF - 0.05), y, 0.0), 90.0 if side < 0 else -90.0)
        lb = K.new_bm()
        f.beam(lb, (0.0, 0.0, 3.5), (0.0, -0.4, 3.5), 0.04, 0.05)
        f.box(lb, (0.0, -0.4, 3.42), (0.22, 0.22, 0.03))
        f.box(lb, (0.0, -0.4, 3.02), (0.2, 0.2, 0.03))
        for dx, dy in ((-0.1, -0.1), (0.1, -0.1), (0.1, 0.1), (-0.1, 0.1)):
            f.box(lb, (dx, -0.4 + dy, 3.22), (0.02, 0.02, 0.4))
        kit.obj("wall_lantern_%d" % k, lb, [K.fgm(kit, "iron_dark")], col="DRESSING", bevel=0.003)
        gl = K.new_bm()
        f.box(gl, (0.0, -0.4, 3.22), (0.17, 0.17, 0.34))
        K.glow_obj(kit, "wall_lantern_%d_glass" % k, gl, K.fgm(kit, "globe_warm"), smooth=False)
        K.plight(kit, "wall_lantern_%d_light" % k, "POINT", f.p((0.0, -0.4, 3.22)), "#ffb070", 22.0, radius=0.06,
                 volume=0.7)
    # crates and bins along the walls, a scooter
    cr = K.new_bm()
    for k in range(14):
        side = rng.choice((-1, 1))
        y = rng.uniform(-28.0, 14.0)
        if any(abs(y - s[1]) < 2.2 and s[0] == side for s in stalls):
            continue
        for j in range(rng.randint(1, 3)):
            K.bm_box(cr, (side * (XF - 0.45) + rng.uniform(-0.05, 0.05), y + rng.uniform(-0.1, 0.1), 0.22 + 0.42 * j),
                     (0.6, 0.45, 0.42), rot_z=rng.uniform(-0.2, 0.2), rand=rng.random())
    kit.obj("alley_crates", cr, [kit.mats["c_crate_p"]], col="DRESSING", bevel=0.01)
    sc = K.new_bm()
    sf = K.LF((-3.2, 14.5, 0.0), 20.0)
    for yy in (-0.6, 0.6):
        sf.rod(sc, (-0.06, yy, 0.25), (0.06, yy, 0.25), 0.25, 14, mi=1)
    sf.box(sc, (0.0, 0.0, 0.5), (0.4, 1.2, 0.3))
    sf.box(sc, (0.0, -0.1, 0.78), (0.35, 0.6, 0.12), mi=1)
    sf.rod(sc, (0.0, 0.6, 0.5), (0.0, 0.75, 1.05), 0.03, 6)
    sf.rod(sc, (-0.3, 0.75, 1.05), (0.3, 0.75, 1.05), 0.02, 6)
    kit.obj("scooter", sc, [kit.mat("c_scooter", "#b8c8c0", 0.35, metallic=0.3, wear=0.3),
                            kit.mat("c_seat", "#1a1a1a", 0.5)], col="DRESSING", bevel=0.02)
    # ------------------------------------------------------------------ the gate arch at the north end
    steel = kit.mat("c_gate_steel", "#5a1a16", 0.45, kind="rust", tile=1.0, metallic=0.4, wear=0.4, rand_tint=0.2)
    for s in (-1, 1):
        pb = K.new_bm()
        K.bm_box(pb, (s * 3.9, GATE_Y, 3.4), (0.45, 0.45, 6.8))
        K.bm_box(pb, (s * 3.9, GATE_Y, 0.15), (0.75, 0.75, 0.3))
        kit.obj("gate_post_%s" % ("e" if s > 0 else "w"), pb, [steel], col="SOLID", bevel=0.01)
    bmb = K.new_bm()
    K.bm_box(bmb, (0.0, GATE_Y, GATE_TOP - 0.45), (9.0, 2.6, 0.9))
    kit.obj("gate_beam", bmb, [steel], col="SOLID", bevel=0.02)
    top = K.new_bm()
    K.bm_box(top, (0.0, GATE_Y, GATE_TOP - 0.04), (9.2, 2.8, 0.08))
    kit.obj("gate_top", top, [kit.mat("c_gate_top", "#2a2624", 0.7, kind="plaster", grime=0.9)], col="WALK")
    sgb = K.new_bm()
    gf = K.LF((0.0, GATE_Y - 1.32, 0.0), 0.0)
    gf.box(sgb, (0.0, 0.0, 6.5), (7.4, 0.06, 1.1))
    kit.obj("gate_sign_board", sgb, [kit.mat("c_gate_board", "#1a1010", 0.6, kind="painted_wood", wear=0.4)],
            col="DRESSING")
    gg = K.new_bm()
    for i in range(6):
        glyph(gf, gg, -2.9 + 1.16 * i, 6.5, 0.8, rng, y=-0.06, d=0.04)
    go = K.glow_obj(kit, "gate_glyphs", gg, kit.mat("c_gate_neon", "#fff0d0", 0.3, emit=6.0, emit_color="#ffb02a"),
                    smooth=False)
    for k, x in enumerate((-2.8, 2.8)):
        K.plight(kit, "gate_glow_%d" % k, "POINT", (x, GATE_Y - 2.0, 6.4), "#ffb02a", 120.0, radius=0.5, volume=0.6,
                 keep=True)
    # under-beam bulbs, one flickering
    for k, x in enumerate((-2.0, 0.0, 2.0)):
        ub = K.new_bm()
        K.bm_ball(ub, (x, GATE_Y - 0.9, GATE_TOP - 1.05), 0.08, 8, 6)
        uo = K.glow_obj(kit, "gate_bulb_%d" % k, ub, K.flicker_mat(kit, "gate_bulb_%d" % k, "globe_warm") if k == 1
                        else K.fgm(kit, "globe_warm"))
        lt = K.plight(kit, "gate_bulb_light_%d" % k, "POINT", (x, GATE_Y - 0.9, GATE_TOP - 1.2), "#ffc080", 35.0,
                      radius=0.08, volume=0.6)
        if k == 1:
            for o in (uo, lt):
                o["emit_flicker"], o["phase"] = 0.95, 0.4
    # ------------------------------------------------------------------ beyond: the cross street and the towers
    cs = K.new_bm()
    K.bm_box(cs, (0.0, 40.0, -0.1), (120.0, 18.0, 0.2))
    kit.obj("cross_street", cs, [kit.mat("c_mkt_asphalt", "#1a1a1c", 0.55, kind="stone", tile=2.0)], col="DRESSING")
    kit.wet(kit.mats["c_mkt_asphalt"], 0.9, 0.7)
    fb = K.new_bm()
    fw = K.new_bm()
    for k in range(22):
        x = -70.0 + 6.5 * k + rng.uniform(-1.5, 1.5)
        h = rng.uniform(12.0, 60.0)
        w = rng.uniform(5.0, 9.0)
        y0 = 50.0 + rng.uniform(0.0, 40.0)
        K.bm_box(fb, (x, y0 + w / 2, h / 2), (w, w, h), rand=rng.random())
        for j in range(int(w * h / 10)):
            if rng.random() < 0.62:
                continue
            K.bm_box(fw, (x + round(rng.uniform(-w / 2 + 0.8, w / 2 - 0.8) / 1.6) * 1.6, y0 - 0.05,
                          round(rng.uniform(2.0, h - 1.0) / 3.0) * 3.0 + 1.0), (1.0, 0.1, 1.2), rand=rng.random())
    kit.obj("far_towers", fb, [kit.mat("c_mkt_tower", "#2a303c", 0.85, palette=["#2a303c", "#323846", "#262a33"], rand_tint=0.4, emit=0.25, emit_color="#3a4866")],
            col="DRESSING")
    K.glow_obj(kit, "far_tower_windows", fw, kit.mat("c_mkt_tower_win", "#ffe8c0", 0.3, emit=3.0, emit_color="#ffcf8a",
                                                      emit_rand=0.6, emit_palette=["#ffcf8a", "#cfe4ff", "#ffb870"]),
               smooth=False)
    # a cool shop light across the street (motivated cool source)
    cl = K.new_bm()
    K.bm_box(cl, (6.0, 33.0, 2.0), (6.0, 0.1, 3.0))
    K.glow_obj(kit, "cross_shop_window", cl, kit.mat("c_cross_shop", "#e0f0ff", 0.3, emit=4.0, emit_color="#cfe6ff"),
               smooth=False)
    K.plight(kit, "cross_shop_light", "AREA", (6.0, 32.5, 2.2), "#cfe6ff", 800.0, size=5.0, volume=0.5,
             rot=_aim((6.0, 32.5, 2.2), (2.0, 20.0, 0.0)), keep=True)
    # mist and the sky
    for k, (c, s, dn) in enumerate((((0.0, 0.0, 3.0), (10.0, 64.0, 7.0), 0.04), ((0.0, 50.0, 8.0), (160.0, 60.0, 18.0), 0.05))):
        K.fog_bank(kit, "alley_haze_%d" % k, c, s, density=dn, drift=1.5)
    KC.night_sky(kit, K, (0.0, 0.0, 2.0), az=20.0, el=40.0, dist=160.0, stars=300, clouds=14, moon_r=4.0,
                 moon_light=0.12, cloud_col="#1a1a24", rim="#a8a0c8")
    B.flush()
    # ------------------------------------------------------------------ anchors
    kit.spawn("market_mid", (0.6, 4.0, 0.0), 0.0)
    kit.spawn("wok_stall", (-1.6, -8.6, 0.0), -60.0)
    kit.spawn("south_end", (0.8, -24.0, 0.0), 0.0)
    kit.spawn("gate_foot", (-1.2, 12.0, 0.0), 10.0)
    kit.spawn("lantern_walk", (1.0, -14.0, 0.0), 180.0)
    moth = (0.0, GATE_Y, GATE_TOP + 1.6)
    kit.waypoint("crane_establish", (0.5, -27.0, 11.0), (0.0, 12.0, 5.5), 24)
    kit.waypoint("alley_glide", (-0.8, -20.0, 1.7), (0.0, 6.0, 3.0), 26)
    kit.waypoint("ots_market", (0.05, 1.6, 1.45), moth, 30)
    kit.waypoint("low_cobbles", (1.0, -2.0, 0.25), moth, 20)
    kit.waypoint("reveal_balcony", (-3.3, 4.0, 5.6), moth, 26)
    kit.waypoint("steam_close", (-0.9, -6.6, 1.5), (-3.0, -6.0, 1.7), 35)
    K.audit(kit, [("perch zone", (-3.0, GATE_Y - 1.2, GATE_TOP + 0.12), (3.0, GATE_Y + 1.2, GATE_TOP + 4.0), "SOLID")],
            sights=[("ots -> moth", kit.waypoints["ots_market"]["pos"], moth),
                    ("low -> moth", kit.waypoints["low_cobbles"]["pos"], moth),
                    ("balcony -> moth", kit.waypoints["reveal_balcony"]["pos"], moth)])
    return {"name": "Night-market alley after rain: stalls, steam, lanterns and glowing glyph signs",
            "recommended_lighting": "moody_interior"}
