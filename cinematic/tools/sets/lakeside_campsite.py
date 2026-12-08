"""lakeside_campsite: a pine-ringed campground on a lake shore on a still summer night.

Ground z = 0 on the meadow, +y north toward the lake (shore ~ y 12, water z -0.5). Near to far: log benches
round a stone fire ring with a crackling fire; a picnic table with a lantern; three tents glowing from
inside (one lantern guttering); a camper RV with lit windows, a striped awning and festoon lights; a
plank dock with a rail and a lamp running out into the lake, canoes on the beach and one tied up; fireflies
drifting over long grass; the treeline, the far shore's forest, a mountain range and the moon low over the
water. The creature's ground (x -4..0.5, y 3.5..15.5) is open meadow and beach.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_c as KC  # noqa: E402

WZ = -0.5


def shore(x):
    return 12.0 + 1.2 * math.sin(x * 0.1 + 0.5) + 0.4 * math.sin(x * 0.37)


def T(x, y):
    """Meadow at z ~ 0, a beach falling under the lake past the shore line, rising wooded ground behind."""
    b = 0.03 * math.sin(0.8 * x + 0.4) * math.sin(0.6 * y + 1.0) + 0.015 * math.sin(2.1 * x - 1.3 * y)
    sy = shore(x)
    if y > sy - 1.5:
        d = y - (sy - 1.5)
        b -= 0.28 * d if d < 6.0 else 1.68 + 0.05 * (d - 6.0)
    back = max(0.0, -22.0 - y) + max(0.0, abs(x) - 30.0) * (1.0 if y < sy - 4 else 0.25)
    b += 0.02 * back * back / (1.0 + 0.02 * back)
    return b


def _aim(src, dst):
    from mathutils import Vector
    d = (Vector(dst) - Vector(src)).normalized()
    return tuple(d.to_track_quat("-Z", "Y").to_euler())


def build(kit, K):
    import bpy
    from scenekit import lighting
    rng = kit.rng
    B = K.Batch(kit)
    kit.water_z = WZ
    # ------------------------------------------------------------------ ground and lake
    meadow = kit.mat("c_meadow", "#3b3a26", 0.9, kind="stone", tile=5.0, bump=0.5, rand_tint=0.3, grime=0.6,
                     moss=1.0, moss_top=1.3, moss_z=-99.0, moss_band=0.15, moss_color="#3f5a26")
    sand = kit.mat("c_beach", "#4a4334", 0.9, kind="stone", tile=3.0, bump=0.6, grime=0.5, macro=0.4)
    dirt = kit.mat("c_dirt_path", "#4a3c2c", 0.9, kind="stone", tile=2.0, bump=0.4, grime=0.7)
    xs = [-30.0 + 0.5 * i for i in range(121)]
    ys = [-22.0 + 0.5 * j for j in range(63)]

    def mi(x, y, z):
        if y > shore(x) - 2.6:
            return 1
        if abs(x - 9.0) < 1.6 and y < -6 or (math.hypot(x, y) < 3.4):
            return 2
        return 0
    KC.grid(kit, K, "ground_meadow", xs, ys, T, [meadow, sand, dirt], col="WALK", mi_f=mi)
    oxs = [-240.0 + 2.0 * i for i in range(241)]
    oys = [-140.0 + 2.0 * j for j in range(91)]
    KC.grid(kit, K, "terrain_back", oxs, oys, lambda x, y: T(x, y) - 0.05, [meadow, sand, dirt], col="DRESSING",
            mi_f=mi)
    bed = K.new_bm()
    K.bm_box(bed, (0.0, 120.0, WZ - 2.6), (600.0, 230.0, 0.2))
    kit.obj("lake_bed", bed, [sand], col="DRESSING")
    wb = K.new_bm()
    K.bm_box(wb, (0.0, 125.0, WZ), (600.0, 240.0, 0.0001))
    kit.obj("lake_water", wb, [lighting.water_material("c_lake_water")], col="WATER")
    kit.water.append("lake_water")
    # far shore: wooded ground rising out of the lake, then the range
    fs = K.new_bm()
    fxs = [-300.0 + 10.0 * i for i in range(61)]
    rows = []
    for j, yy in enumerate((240.0, 250.0, 270.0, 300.0)):
        rows.append([fs.verts.new((x, yy, WZ - 0.5 + (0.0, 3.0, 10.0, 24.0)[j] + 4.0 * math.sin(x * 0.02 + j)))
                     for x in fxs])
    for j in range(3):
        for i in range(len(fxs) - 1):
            fs.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
    kit.obj("far_shore", fs, [kit.mat("c_far_ground", "#141a16", 0.9)], col="DRESSING", smooth=True)
    ridge = kit.mat("c_ridge_dark", "#1c2330", 0.9, kind="stone", tile=8.0, bump=0.3, grime=0.0, moss=1.0,
                    moss_top=1.6, moss_z=-99.0, moss_band=0.1, moss_color="#5a6a80")
    KC.ridge_line(kit, K, "far_range", -420.0, 420.0, 330.0, 15.0,
                  [(-200.0, 70.0, 110.0), (-60.0, 95.0, 80.0), (70.0, 60.0, 70.0), (220.0, 85.0, 100.0)],
                  rng, ridge, depth=60.0, step=8.0)
    # beach pebbles and drift logs
    stone = kit.mat("c_shore_rock", "#5a5650", 0.8, kind="stone", tile=1.2, bump=0.8, rand_tint=0.4, grime=0.5,
                    moss=0.6, moss_top=0.8, moss_z=-99.0, moss_band=0.2, moss_color="#3a4a26")
    rb = B.bm("c_rocks", [stone], smooth=True)
    for k in range(90):
        x = rng.uniform(-34.0, 34.0)
        y = shore(x) + rng.uniform(-2.2, 1.8)
        if -5.0 < x < 1.5 and y < 16.0:
            continue
        s = rng.uniform(0.08, 0.45) if rng.random() < 0.85 else rng.uniform(0.5, 0.9)
        KC.rock(K, rb, (x, y, T(x, y) - 0.05), (s * rng.uniform(1.0, 1.5), s, s * 0.7), rng)
    bark = KC.bark_mat(kit)
    lb = B.bm("c_driftwood", [kit.mat("c_driftwood", "#8a8174", 0.8, kind="wood", tile=1.0, bump=0.6)], smooth=True)
    for x, a in ((8.0, 0.3), (17.0, -0.5), (-20.0, 0.2)):
        y = shore(x) - 0.8
        K.bm_rod(lb, (x - 2.0 * math.cos(a), y - 2.0 * math.sin(a), T(x, y) + 0.12),
                 (x + 2.0 * math.cos(a), y + 2.0 * math.sin(a), T(x, y) + 0.1), 0.2, 10, r2=0.13)
    # ------------------------------------------------------------------ the fire ring and log benches
    ring = K.new_bm()
    for k in range(14):
        a = 2 * math.pi * k / 14
        KC.rock(K, ring, (1.0 * math.cos(a), 1.0 * math.sin(a), 0.12), (0.28, 0.22, 0.24), rng)
    kit.obj("fire_ring", ring, [stone], col="SOLID", smooth=True)
    lg = B.bm("c_fire_logs", [kit.mat("c_charred", "#1f1a16", 0.9, kind="wood", tile=2.0, bump=0.6)], smooth=True)
    for k in range(6):
        a = k * 1.05
        K.bm_rod(lg, (-0.6 * math.cos(a), -0.6 * math.sin(a), 0.08), (0.12 * math.cos(a), 0.12 * math.sin(a), 0.5),
                 0.075, 8)
    KC.flames(kit, K, "campfire", (0.0, 0.0, 0.12), size=0.8, n=9, light=(220.0, "#ff7020"))
    em = K.new_bm()
    K.bm_cyl(em, (0.0, 0.0, 0.04), 0.7, 0.07, 16)
    eo = K.glow_obj(kit, "campfire_embers", em, kit.mat("c_embers", "#ff6a1a", 0.6, emit=6.0, emit_color="#ff4a10"),
                    smooth=False)
    eo["emit_flicker"] = 0.3
    gr = B.bm("c_grill", [K.fgm(kit, "iron_dark")])
    for k in range(7):
        K.bm_rod(gr, (-0.45, -0.45 + 0.15 * k, 0.62), (0.45, -0.45 + 0.15 * k, 0.62), 0.008, 4)
    for sx in (-0.5, 0.5):
        K.bm_rod(gr, (sx, -0.5, 0.0), (sx, -0.5, 0.62), 0.012, 4)
        K.bm_rod(gr, (sx, 0.5, 0.0), (sx, 0.5, 0.62), 0.012, 4)
    K.bm_cyl(gr, (0.25, -0.1, 0.63), 0.11, 0.12, 12)                         # a coffee pot on the grate
    bench = kit.mat("c_log_bench", "#5a4030", 0.85, kind="wood", tile=1.0, bump=0.7, rand_tint=0.3)
    for k, a in enumerate((200.0, 250.0, 320.0)):
        r = 2.7
        cx, cy = r * math.cos(math.radians(a)), r * math.sin(math.radians(a))
        t = math.radians(a + 90)
        bb = K.new_bm()
        K.bm_rod(bb, (cx - 1.0 * math.cos(t), cy - 1.0 * math.sin(t), 0.22), (cx + 1.0 * math.cos(t), cy + 1.0 * math.sin(t), 0.22),
                 0.22, 12, rand=rng.random())
        for s in (-0.7, 0.7):
            K.bm_box(bb, (cx + s * math.cos(t), cy + s * math.sin(t), 0.05), (0.3, 0.3, 0.1), rand=rng.random())
        kit.obj("log_bench_%d" % k, bb, [bench], col="SOLID", smooth=True)
    # ------------------------------------------------------------------ picnic table with a lantern
    pf = K.LF((5.2, -3.4, 0.0), 15.0)
    pt = K.new_bm()
    for k in range(5):
        pf.box(pt, (0.0, -0.36 + 0.18 * k, 0.78), (2.4, 0.16, 0.05), rand=rng.random())
    for s in (-1, 1):
        for k in range(2):
            pf.box(pt, (0.0, s * (0.78 + 0.13 * k), 0.45), (2.4, 0.13, 0.045), rand=rng.random())
        for xx in (-0.95, 0.95):
            pf.beam(pt, (xx, s * 1.05, 0.0), (xx, s * 0.08, 0.76), 0.1, 0.06)
    for xx in (-0.95, 0.95):
        pf.box(pt, (xx, 0.0, 0.42), (0.08, 2.2, 0.08))
    kit.obj("picnic_table", pt, [kit.mat("c_picnic_wood", "#7a5a3a", 0.75, kind="wood", tile=0.9, bump=0.5,
                                         rand_tint=0.4, grime=0.5)], col="SOLID", bevel=0.008)
    lant = K.new_bm()
    pf.box(lant, (0.4, 0.0, 0.83), (0.16, 0.16, 0.04))
    for dx in (-0.06, 0.06):
        for dy in (-0.06, 0.06):
            pf.rod(lant, (0.4 + dx, dy, 0.83), (0.4 + dx, dy, 1.08), 0.008, 4)
    pf.ball(lant, (0.4, 0.0, 1.12), 0.08, 8, 5, scale=(1.0, 1.0, 0.5))
    pf.rod(lant, (0.33, 0.0, 1.14), (0.47, 0.0, 1.14), 0.01, 4)
    kit.obj("table_lantern", lant, [kit.mat("c_lantern_green", "#2f4a32", 0.4, metallic=0.5, wear=0.3)],
            col="DRESSING", bevel=0.003)
    lg2 = K.new_bm()
    pf.ball(lg2, (0.4, 0.0, 0.96), 0.07, 10, 7, scale=(1.0, 1.0, 1.4))
    K.glow_obj(kit, "table_lantern_glass", lg2, K.fgm(kit, "globe_warm"))
    K.plight(kit, "table_lantern_light", "POINT", pf.p((0.4, 0.0, 0.98)), "#ffb466", 45.0, radius=0.06, volume=0.6)
    cl = K.new_bm()
    pf.box(cl, (-1.6, 0.9, 0.24), (0.7, 0.42, 0.46))
    pf.box(cl, (-1.6, 0.9, 0.49), (0.74, 0.46, 0.06), mi=1)
    kit.obj("cooler", cl, [kit.mat("c_cooler", "#2f6aa8", 0.4, wear=0.3, rand_tint=0.2),
                           kit.mat("c_cooler_lid", "#e8e4dc", 0.5)], col="SOLID", bevel=0.03)
    mg = B.bm("c_mugs", [kit.mat("c_enamel", "#d8d4cc", 0.3, palette=["#d8d4cc", "#2a5a8a", "#a8322a"],
                                 rand_tint=0.2)])
    for k, (xx, yy) in enumerate(((-0.6, -0.2), (-0.3, 0.25), (0.9, 0.2))):
        K.bm_cyl(mg, pf.p((xx, yy, 0.805)), 0.045, 0.1, 10, rand=rng.random())
    # ------------------------------------------------------------------ tents
    KC.dome_tent(kit, K, B, "tent_orange", (-9.0, 3.0, 0.0), 160.0, color="#d7742a", glow=1.0, light=45.0)
    KC.dome_tent(kit, K, B, "tent_blue", (-13.0, -2.5, 0.0), 120.0, rx=1.4, ry=1.2, h=1.15, color="#2f6fa8",
                 glow=0.8, flicker=True, light=35.0)
    KC.a_tent(kit, K, B, "tent_green", (6.5, 5.0, 0.0), 200.0, color="#3f6b4a", glow=1.0, light=30.0)
    # ------------------------------------------------------------------ the RV
    f = K.LF((11.6, -3.4, 0.0), -90.0)
    body = kit.mat("c_rv_body", "#e8e2d4", 0.45, kind="painted_wood", tile=0.6, wear=0.15, grime=0.5, streaks=0.6)
    stripe = kit.mat("c_rv_stripe", "#b8562a", 0.4, palette=["#b8562a"])
    stripe2 = kit.mat("c_rv_stripe2", "#5a3a26", 0.4)
    dark = kit.mat("c_rv_dark", "#1b1c1e", 0.6)
    rv = K.new_bm()
    f.box(rv, (0.0, 1.2, 1.75), (8.6, 2.4, 2.5))                                 # box body
    f.box(rv, (0.0, 1.2, 3.05), (8.3, 2.3, 0.14))                                # roof cap
    f.box(rv, (5.0, 1.2, 1.2), (1.5, 2.35, 1.5))                                  # cab nose
    f.beam(rv, (4.25, 1.2, 3.0), (5.75, 1.2, 1.95), 2.3, 0.2)                    # sloped windscreen frame
    f.box(rv, (0.0, -0.01, 1.35), (8.62, 0.03, 0.22), mi=1)                       # stripes
    f.box(rv, (0.0, -0.01, 1.08), (8.62, 0.03, 0.1), mi=2)
    f.box(rv, (0.0, 1.2, 0.45), (8.4, 2.2, 0.3), mi=3)                            # skirt / chassis
    f.box(rv, (0.5, 1.2, 3.3), (0.9, 0.8, 0.36), mi=3)                            # roof AC
    f.box(rv, (-2.6, 1.6, 3.18), (0.6, 0.6, 0.12), mi=3)                          # roof vent
    kit.obj("rv_body", rv, [body, stripe, stripe2, dark], col="SOLID", bevel=0.06)
    wh = B.bm("c_rv_wheels", [kit.mat("c_tyre", "#141414", 0.85), kit.mat("c_hub", "#9a9a9a", 0.3, metallic=0.8)])
    for xx in (-2.6, -1.6, 3.6):
        for yy in (-0.02, 2.42):
            f.rod(wh, (xx, yy - 0.15, 0.42), (xx, yy + 0.15, 0.42), 0.42, 18)
            f.rod(wh, (xx, yy - 0.17 if yy < 1 else yy + 0.15, 0.42), (xx, yy - 0.15 if yy < 1 else yy + 0.17, 0.42),
                  0.22, 12, mi=1)
    trim = B.bm("c_rv_trim", [kit.mat("c_rv_frame", "#6f7276", 0.35, metallic=0.7),
                              kit.mat("c_rv_glass_dark", "#121820", 0.08)], bevel=0.004)
    wbm = K.new_bm()
    KC.window_lf(kit, K, B, f, wbm, -2.8, 2.0, 1.4, 0.8, -0.02, "warm", None, 0, 1, "rv_a", light=(60.0, "#ffb060"))
    KC.window_lf(kit, K, B, f, wbm, -0.6, 2.0, 1.0, 0.8, -0.02, "tv", None, 0, 1, "rv_b", light=(25.0, "#8fb0ff"))
    KC.window_lf(kit, K, B, f, wbm, 2.9, 2.0, 0.9, 0.7, -0.02, "flicker", None, 0, 1, "rv_c")
    kit.obj("rv_windows", wbm, [kit.mats["c_rv_frame"], kit.mats["c_rv_glass_dark"]], col="DRESSING", bevel=0.003)
    f.box(trim, (4.95, 1.2, 2.45), (0.1, 2.0, 0.7), mi=1)                       # windscreen
    dr = K.new_bm()
    f.box(dr, (1.2, -0.03, 1.4), (0.78, 0.05, 1.95))
    kit.obj("rv_door", dr, [body], col="DRESSING", bevel=0.01)
    dw = K.new_bm()
    f.box(dw, (1.2, -0.07, 1.95), (0.42, 0.03, 0.5))
    K.glow_obj(kit, "rv_door_window", dw, kit.mat("c_rv_door_glow", "#ffcf8a", 0.3, emit=4.0, emit_color="#ffa851"),
               smooth=False)
    st = K.new_bm()
    for k in range(2):
        f.box(st, (1.2, -0.35 - 0.3 * k, 0.5 - 0.22 * k), (0.8, 0.32, 0.05))
    f.rod(st, (1.68, -0.1, 0.3), (1.68, -0.65, 1.3), 0.02, 6)
    f.rod(st, (1.68, -0.65, 0.0), (1.68, -0.65, 1.3), 0.02, 6)
    kit.obj("rv_steps", st, [kit.mats["c_rv_frame"]], col="DRESSING", bevel=0.004)
    pl = K.new_bm()
    f.box(pl, (0.55, -0.08, 2.5), (0.22, 0.12, 0.14))
    K.glow_obj(kit, "rv_porch_lamp", pl, K.fgm(kit, "globe_warm"), smooth=False)
    K.plight(kit, "rv_porch_light", "POINT", f.p((0.55, -0.25, 2.45)), "#ffc27a", 40.0, radius=0.08, volume=0.6)
    # awning: striped canvas rolled out on two arms, festoon lights along its edge
    aw = K.new_bm()
    K.bm_poly_slab(aw, [f.p((-3.6, -0.05, 2.75)), f.p((0.2, -0.05, 2.75)), f.p((0.2, -2.6, 2.35)),
                        f.p((-3.6, -2.6, 2.35))], 0.02)
    ao = kit.obj("rv_awning", aw, [kit.mat("c_awning_stripe", "#c4682e", 0.7, kind="fabric", tile=1.0,
                                           palette=["#c4682e", "#e8dcc4"], rand_tint=0.3)], col="DRESSING")
    va = K.new_bm()
    for k in range(12):
        x0 = -3.6 + k * 0.317
        K.bm_poly_slab(va, [f.p((x0, -2.62, 2.36)), f.p((x0 + 0.317, -2.62, 2.36)),
                            f.p((x0 + 0.16, -2.62, 2.18))], 0.01)
    vo = kit.obj("rv_valance", va, [kit.mats["c_awning_stripe"]], col="DRESSING")
    vo["flap"] = 4.0
    for xx in (-3.5, 0.1):
        f.rod(trim, (xx, -2.6, 0.0), (xx, -2.6, 2.36), 0.025, 6)
        f.rod(trim, (xx, -0.05, 1.0), (xx, -2.6, 2.3), 0.02, 6)
    K.string_lights(kit, B, "awning_lights", f.p((-3.5, -2.66, 2.3)), f.p((0.1, -2.66, 2.3)), sag=0.18, spacing=0.3,
                    lights=(5,), flick=(9,), dead=0.05)
    pr = B.bm("c_propane", [kit.mat("c_propane_white", "#dcdad2", 0.4, wear=0.3)])
    for dy in (0.8, 1.6):
        K.bm_cyl(pr, f.p((-4.55, dy, 0.6)), 0.17, 0.6, 12)
        K.bm_ball(pr, f.p((-4.55, dy, 1.2)), 0.17, 10, 6)
    # camp chairs under the awning
    cc = B.bm("c_camp_chairs", [kit.mat("c_chair_fabric", "#2a4a6a", 0.8, kind="fabric", tile=2.0,
                                        palette=["#2a4a6a", "#7a2a2a", "#3a5a3a"]), kit.mats["c_rv_frame"]])
    for k, (xx, yy) in enumerate(((-2.4, -1.4), (-1.2, -1.7))):
        g = K.LF(f.p((xx, yy, 0.0)), -90.0 + 160.0 + k * 25)
        r = K.slot(k, 3, rng)
        g.box(cc, (0.0, 0.0, 0.45), (0.55, 0.5, 0.04), rand=r)
        g.box(cc, (0.0, 0.26, 0.75), (0.55, 0.04, 0.6), rand=r)
        for sx in (-0.27, 0.27):
            g.rod(cc, (sx, -0.25, 0.0), (sx, 0.25, 0.45), 0.012, 4, mi=1)
            g.rod(cc, (sx, 0.25, 0.0), (sx, -0.25, 0.45), 0.012, 4, mi=1)
            g.rod(cc, (sx, -0.25, 0.62), (sx, 0.2, 0.62), 0.015, 4, mi=1)
    # ------------------------------------------------------------------ the dock
    dz = 0.25
    deck = K.plank_deck(kit, "dock_deck", -14.2, -12.0, 9.0, 27.0, pitch=0.24, joints=0)
    deck.location.z = dz
    pb = B.bm("c_dock_piles", [kit.mat("c_pile", "#3a3028", 0.85, kind="wood", tile=1.0, bump=0.6, grime=0.8,
                                       streaks=0.6)], smooth=False)
    for y in (9.3, 12.0, 15.0, 18.0, 21.0, 24.0, 26.7):
        for x in (-14.15, -12.05):
            K.bm_cyl(pb, (x, y, WZ - 2.6), 0.13, 2.6 - WZ + dz + (0.9 if y > 26 else 0.0), 10, rand=rng.random())
        K.bm_beam(pb, (-14.25, y, dz - 0.15), (-11.95, y, dz - 0.15), 0.18, 0.2)
    K.railing(kit, "dock_rail", [(-14.1, 12.5), (-14.1, 26.85)], h=1.0, spacing=0.16, post=2.4, z=dz, iron="iron_dark")
    lpx, lpy = -12.2, 26.6
    K.lantern_post(kit, "dock_lamp", lpx, lpy, dz, height=2.2, energy=45.0)
    ld = K.new_bm()                                                           # swim ladder at the end
    for xx in (-13.5, -13.0):
        K.bm_rod(ld, (xx, 27.05, dz + 0.9), (xx, 27.05, WZ - 1.0), 0.025, 8)
    for k in range(5):
        K.bm_rod(ld, (-13.5, 27.05, dz - 0.3 * k), (-13.0, 27.05, dz - 0.3 * k), 0.018, 6)
    kit.obj("dock_ladder", ld, [kit.mat("c_steel_bright", "#b8bcc0", 0.25, metallic=0.9)], col="DRESSING")
    sg = K.new_bm()
    K.bm_beam(sg, (-12.0, 10.0, dz), (-12.0, 10.0, dz + 1.6), 0.08, 0.08)
    K.bm_box(sg, (-12.0, 9.95, dz + 1.45), (1.2, 0.05, 0.42), mi=1)
    kit.obj("dock_sign", sg, [kit.mats["c_pile"], kit.mat("c_sign_white_board", "#e4e0d4", 0.6, kind="painted_wood",
                                                         tile=1.0, wear=0.6)], col="SOLID", bevel=0.005)
    K.sign_text(kit, "dock_sign_text", "NO DIVING", (-12.0, 9.91, dz + 1.45), 0.0, 0.2, K.fgm(kit, "letters_red"),
                fit=1.0)
    # canoes: two upturned on the beach, one tied to the dock
    KC.canoe(kit, K, "canoe_beach_a", (-8.0, shore(-8.0) - 1.2, T(-8.0, shore(-8.0) - 1.2) - 0.02), 75.0,
             color="#b8402e", flip=True)
    KC.canoe(kit, K, "canoe_beach_b", (-9.4, shore(-9.4) - 2.4, T(-9.4, shore(-9.4) - 2.4) - 0.02), 95.0,
             color="#2a6a5a", flip=True)
    cn = KC.canoe(kit, K, "canoe_tied", (-10.9, 19.5, WZ - 0.22), 2.0, color="#d8c8a0", bob=0.8)
    kit.rope("canoe_line", [(-12.0, 21.0, dz + 0.05), (-11.3, 21.6, WZ + 0.05), (-10.9, 21.8, WZ + 0.3)], 0.012,
             kit.mat("c_rope", "#b8a888", 0.8))
    pd = B.bm("c_paddles", [kit.mats["c_canoe_wood"]])
    for k in range(2):
        x = -6.5 - 0.4 * k
        y = shore(x) - 3.4
        K.bm_beam(pd, (x, y, 0.06), (x + 1.2, y + 0.3, 0.06), 0.04, 0.03)
        K.bm_box(pd, (x + 1.45, y + 0.36, 0.05), (0.55, 0.18, 0.02), rot_z=0.25)
    # ------------------------------------------------------------------ signs, path lantern, clothes line
    sp = K.new_bm()
    K.bm_beam(sp, (12.0, -11.0, -0.1), (12.0, -11.0, 2.2), 0.14, 0.14)
    K.bm_beam(sp, (15.6, -11.0, -0.1), (15.6, -11.0, 2.2), 0.14, 0.14)
    K.bm_box(sp, (13.8, -11.05, 1.75), (3.9, 0.1, 0.7), mi=1)
    K.bm_box(sp, (13.8, -11.0, 2.25), (4.1, 0.4, 0.08))
    kit.obj("camp_sign", sp, [kit.mats["c_pile"], kit.mat("c_sign_brown", "#5a3a22", 0.7, kind="wood", tile=1.5)],
            col="SOLID", bevel=0.01)
    K.sign_text(kit, "camp_sign_text", "PINE LAKE", (13.8, -11.12, 1.82), 0.0, 0.36,
                kit.mat("c_sign_cream", "#efe2c2", 0.5), fit=3.4)
    K.sign_text(kit, "camp_sign_sub", "CAMPGROUND", (13.8, -11.12, 1.52), 0.0, 0.16, kit.mats["c_sign_cream"], fit=2.2)
    sn = K.new_bm()
    K.bm_beam(sn, (3.2, -6.5, -0.1), (3.2, -6.5, 1.0), 0.1, 0.1)
    K.bm_box(sn, (3.2, -6.56, 0.85), (0.5, 0.04, 0.3), mi=1)
    kit.obj("site_post", sn, [kit.mats["c_pile"], kit.mats["c_sign_brown"]], col="SOLID", bevel=0.005)
    K.sign_text(kit, "site_post_text", "14", (3.2, -6.6, 0.85), 0.0, 0.2, kit.mats["c_sign_cream"], fit=0.35)
    K.lantern_post(kit, "path_lantern", 8.0, -8.0, 0.0, height=1.6, energy=30.0)
    kit.rope("clothes_line", [(-11.0, -6.0, 1.8), (-8.0, -6.8, 1.6), (-5.0, -7.6, 1.8)], 0.006, K.fgm(kit, "wire"))
    for k, (x, y, c) in enumerate(((-9.8, -6.35, "#c23b2e"), (-8.6, -6.68, "#e8e4da"), (-7.0, -7.1, "#2f5a8a"))):
        tw = K.new_bm()
        K.bm_box(tw, (0.0, 0.0, -0.35), (0.7, 0.02, 0.7))
        to = kit.obj("towel_%d" % k, tw, [kit.mat("c_towel_%d" % k, c, 0.9, kind="fabric", tile=3.0)], col="DRESSING")
        to.location = (x, y, 1.66 - 0.02 * k)
        to.rotation_euler = (0.0, 0.0, -0.26)
        to["flap"] = 9.0
    # ------------------------------------------------------------------ pines and grass
    pm, bkm = KC.pine_mat(kit, snow=False), bark
    near = B.bm("c_pines_near", [pm, bkm])
    mid = B.bm("c_pines_mid", [pm, bkm])
    far = B.bm("c_pines_far", [KC.pine_mat(kit, snow=False)])

    def free(x, y, pad=0.0):
        if -18.0 - pad < x < 19.0 + pad and -14.0 - pad < y < 30.0:
            return False                                            # the campsite, dock and lake front
        if y > shore(x) - 3.0:
            return False                                            # beach and lake
        return True
    trunks = []
    placed = 0
    while placed < 120:
        x, y = rng.uniform(-50.0, 50.0), rng.uniform(-45.0, 14.0)
        if not free(x, y, 1.0):
            continue
        h = rng.uniform(11.0, 19.0)
        KC.pine(K, near, x, y, T(x, y), h, h * rng.uniform(0.24, 0.3), rng, sparse=0.15)
        trunks.append((x, y))
        placed += 1
    placed = 0
    while placed < 450:
        x, y = rng.uniform(-160.0, 160.0), rng.uniform(-130.0, 12.0)
        if not free(x, y) or (abs(x) < 50 and y > -45):
            continue
        h = rng.uniform(12.0, 20.0)
        KC.pine(K, mid, x, y, T(x, y), h, h * 0.28, rng, tiers=6)
        placed += 1
    for k in range(1100):                                            # the far shore's forest
        x, y = rng.uniform(-300.0, 300.0), rng.uniform(244.0, 300.0)
        z = WZ - 0.5 + 3.0 + (y - 250.0) * 0.45 + 4.0 * math.sin(x * 0.02 + 1)
        h = rng.uniform(10.0, 18.0)
        KC.far_cone(K, far, x, y, max(WZ, z), h, h * 0.27, rng)
    for k, (x, y) in enumerate(trunks):
        if abs(x) < 40.0 and y > -35.0:
            tb = K.new_bm()
            K.bm_cyl(tb, (x, y, T(x, y) - 0.2), 0.34, 3.0, 8)
            o = kit.obj("pine_trunk_%d" % k, tb, [bkm], col="SOLID")
            o.hide_render = True

    def no_grass(x, y):
        return (math.hypot(x, y) < 3.6 or y > shore(x) - 1.8 or (8.0 < x < 15.5 and -9.0 < y < 2.5)
                or (3.2 < x < 7.2 and -5.5 < y < -1.3) or math.hypot(x + 9.0, y - 3.0) < 2.0
                or math.hypot(x + 13.0, y + 2.5) < 1.8 or math.hypot(x - 6.5, y - 5.0) < 1.8
                or (abs(x - 9.0) < 1.6 and y < -6))
    KC.grass_tufts(kit, K, B, 2600, (-30.0, 28.0, -24.0, 13.0), T, avoid=no_grass)
    KC.fireflies(kit, K, "fireflies", [(-5.0, 6.0, 0.0), (-16.0, 4.0, 0.0), (3.0, 9.0, 0.0), (12.0, 6.0, 0.0),
                                       (-20.0, -8.0, 0.0), (18.0, -2.0, 0.0), (-2.0, 12.5, 0.0), (8.0, -14.0, 0.0),
                                       (-10.0, 9.0, 0.0), (22.0, 9.0, 0.0)])
    # ------------------------------------------------------------------ mist on the water, sky
    for k, (c, s, dn) in enumerate((((0.0, 40.0, 0.2), (160.0, 40.0, 2.4), 0.07),
                                    ((-60.0, 110.0, 0.5), (160.0, 60.0, 3.5), 0.05),
                                    ((60.0, 150.0, 0.5), (160.0, 60.0, 3.5), 0.05))):
        K.fog_bank(kit, "lake_mist_%d" % k, c, s, density=dn, drift=2.0 + k)
    KC.night_sky(kit, K, (0.0, -6.0, 2.0), az=172.0, el=13.0, dist=160.0, stars=1500, clouds=10, moon_r=5.5,
                 moon_light=0.22)
    B.flush()
    # ------------------------------------------------------------------ anchors
    kit.spawn("fireside", (0.5, -1.88, 0.0), 14.0)
    kit.spawn("picnic", (4.6, -5.6, 0.0), 20.0)
    kit.spawn("dock_end", (-13.1, 25.0, dz), 180.0)
    kit.spawn("rv_door", (10.2, -2.2, 0.0), -70.0)
    kit.spawn("tent_door", (-8.0, 1.0, 0.0), 30.0)
    kit.waypoint("crane_establish", (15.0, -24.0, 12.0), (-2.0, 4.0, 1.5), 24)
    kit.waypoint("meadow_glide", (6.0, -14.0, 1.8), (-4.0, 4.0, 2.0), 26)
    kit.waypoint("ots_fire", (1.75, -2.85, 2.2), (-2.0, 8.0, 2.8), 32)
    kit.waypoint("low_grass", (3.5, -1.0, 0.25), (-2.0, 8.0, 3.0), 20)
    kit.waypoint("reveal_dock", (-12.6, 20.0, 1.6), (-2.0, 8.0, 2.6), 24)
    kit.waypoint("lake_wide", (-4.0, -16.0, 3.0), (-1.0, 20.0, 1.0), 22)
    wolf = (-2.0, 8.0, 2.8)
    K.audit(kit, [("creature zone", (-4.0, 3.5, 0.1), (0.5, 15.5, 6.0), "SOLID")],
            sights=[("ots_fire -> wolf", kit.waypoints["ots_fire"]["pos"], wolf),
                    ("low_grass -> wolf", kit.waypoints["low_grass"]["pos"], wolf),
                    ("reveal_dock -> wolf", kit.waypoints["reveal_dock"]["pos"], wolf)])
    return {"name": "Lakeside campground under the pines, moonlit summer night", "recommended_lighting": "moonlit_night"}
