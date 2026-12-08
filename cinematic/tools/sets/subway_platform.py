"""subway_platform: a deep, half-flooded underground station after hours. A long side platform with a yellow
safety edge and tactile strip, cream glazed-tile walls with a green frieze band, a station nameboard (HOLLOW
LANE), framed procedural posters, tiled steel columns, slatted benches, bins, a vending machine, a help
point, a digital clock, CCTV and speakers; a beamed ceiling with cable trays and pipes, rows of hanging
fluorescent fittings (one stuttering); hanging WAY OUT / platform signs that sway in the draught; the track pit
flooded with black water over rails and sleepers; a stopped train car with lit windows and a glowing
NOT IN SERVICE blind; dark tunnel mouths with a turning vent fan; a stair up to the street with sodium glow
spilling down. Platform top z = 1.2, flood water z = 0.45, track along x, pit between y = -4.4 and 0.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_b as KB  # noqa: E402

from mathutils import Vector  # noqa: E402

D2R = math.pi / 180.0
PZ = 1.2
WZ = 0.45
PY0, PY1 = 0.0, 7.2          # platform from the edge to the back wall
FY = -4.4                    # the far (track) wall
CZ = 5.6                     # ceiling
X0, X1 = -34.0, 34.0
EEL = (-4.0, -2.2)


def build(kit, K):
    rng = kit.rng
    wz = kit.water_z = WZ
    B = K.Batch(kit)
    tile = kit.wet(KB.mat(kit, "sp_tile_cream", "#d9d2bc", 0.35, kind="tiles", tile=8.0, bump=0.3, rand_tint=0.25,
                          grime=0.9, streaks=0.7, streak_period=1.2, streak_color="#3a3226"), 0.3, 0.0, 0.3)
    band = KB.mat(kit, "sp_tile_green", "#2f5a46", 0.3, kind="tiles", tile=8.0, bump=0.3, rand_tint=0.2, grime=0.7)
    floor = kit.wet(KB.mat(kit, "sp_floor", "#55524c", 0.6, kind="tiles", tile=1.4, bump=0.4, rand_tint=0.3, grime=0.8,
                           macro=0.6), 0.6, 0.55, 0.45)
    conc = KB.mat(kit, "sp_concrete", "#4a4844", 0.9, kind="stone", tile=0.4, bump=0.4, grime=0.9, streaks=0.8,
                  streak_period=1.0, moss=0.5, moss_z=1.0, moss_band=0.6, moss_color="#26301c")
    steel = KB.mat(kit, "sp_steel", "#3a3d40", 0.45, kind="rust", tile=0.5, metallic=0.6, wear=0.5, rand_tint=0.2)
    paint = KB.mat(kit, "sp_yellow", "#d8b21e", 0.55, kind="painted_wood", tile=0.6, wear=0.6)
    # ---------------------------------------------------------------------------------------- flood + pit
    bm = K.new_bm()
    vs = [bm.verts.new(p) for p in ((X0 - 6, FY, wz), (X1 + 6, FY, wz), (X1 + 6, PY0, wz), (X0 - 6, PY0, wz))]
    bm.faces.new(vs)
    kit.obj("sp_flood", bm, [K.lighting.water_material("sp_flood")], col="WATER")
    kit.water.append("sp_flood")
    pb = K.new_bm()
    K.bm_box(pb, (0.0, (FY + PY0) / 2, -0.35), (X1 - X0 + 12, PY0 - FY, 0.3))
    kit.obj("sp_pit_floor", pb, [conc], col="DRESSING")
    tb = K.new_bm()                                                       # sleepers, rails and the third rail
    x = X0 - 5.0
    while x < X1 + 5.0:
        K.bm_box(tb, (x, -2.2, -0.12), (0.26, 2.6, 0.16), mi=0, rand=rng.random())
        x += 0.65
    for y in (-2.92, -1.48):
        K.bm_box(tb, (0.0, y, 0.02), (X1 - X0 + 10, 0.07, 0.14), mi=1)
    K.bm_box(tb, (0.0, -3.5, 0.12), (X1 - X0 + 10, 0.08, 0.08), mi=1)
    kit.obj("sp_track", tb, [KB.mat(kit, "sp_sleeper", "#3a3026", 0.9, kind="wood", tile=0.5, rand_tint=0.4), steel],
            col="DRESSING")
    # ---------------------------------------------------------------------------------------- platform
    p = K.new_bm()
    K.bm_box(p, ((X0 + X1) / 2, (PY0 + PY1) / 2 + 0.1, PZ / 2 - 0.2), (X1 - X0, PY1 - PY0 - 0.2, PZ + 0.4))
    kit.obj("sp_platform", p, [floor], col="WALK")
    e = K.new_bm()
    x = X0
    while x < X1:                                                         # coping stones overhanging the pit
        K.bm_box(e, (x + 0.45, PY0 + 0.25, PZ - 0.07), (0.88, 0.6, 0.14), mi=0, rand=rng.random())
        x += 0.9
    K.bm_box(e, ((X0 + X1) / 2, PY0 + 0.62, PZ + 0.003), (X1 - X0, 0.12, 0.01), mi=1)
    x = X0 + 0.2
    while x < X1:                                                         # tactile strip: rows of studs
        for yy in (0.82, 0.94, 1.06):
            K.bm_cyl(e, (x, yy, PZ), 0.018, 0.012, 6, mi=2)
        x += 0.12
    K.bm_box(e, ((X0 + X1) / 2, 0.94, PZ - 0.004), (X1 - X0, 0.4, 0.01), mi=2)
    K.bm_box(e, ((X0 + X1) / 2, PY0 - 0.02, PZ * 0.5 - 0.2), (X1 - X0, 0.08, PZ + 0.4), mi=3)
    kit.obj("sp_edge", e, [KB.mat(kit, "sp_coping", "#8a8478", 0.6, kind="stone", tile=0.5, rand_tint=0.3, grime=0.8),
                           paint, KB.mat(kit, "sp_tactile", "#b8a24a", 0.7), conc], col="DRESSING", bevel=0.006)
    # ---------------------------------------------------------------------------------------- walls
    for (y, s, name) in ((PY1 + 0.15, -1, "back"), (FY - 0.15, 1, "far")):
        wb = K.new_bm()
        z0 = PZ if s < 0 else -0.3
        K.bm_box(wb, ((X0 + X1) / 2, y, (z0 + CZ) / 2), (X1 - X0, 0.3, CZ - z0), mi=0)
        K.bm_box(wb, ((X0 + X1) / 2, y + s * 0.16, z0 + 0.5), (X1 - X0, 0.04, 1.0), mi=2)     # dado
        K.bm_box(wb, ((X0 + X1) / 2, y + s * 0.16, 3.9), (X1 - X0, 0.04, 0.32), mi=1)        # green frieze
        K.bm_box(wb, ((X0 + X1) / 2, y + s * 0.17, 3.7), (X1 - X0, 0.05, 0.06), mi=1)
        K.bm_box(wb, ((X0 + X1) / 2, y + s * 0.17, 4.1), (X1 - X0, 0.05, 0.06), mi=1)
        kit.obj("sp_wall_" + name, wb, [tile, band, KB.mat(kit, "sp_dado", "#6a4a3a", 0.4, kind="tiles", tile=3.2,
                                                           grime=0.9)], col="DRESSING")
    for x in (X0, X1):                                                    # end walls with the tunnel mouths
        eb = K.new_bm()
        sx = 1 if x < 0 else -1
        K.bm_box(eb, (x, (PY0 + PY1) / 2, (PZ + CZ) / 2), (0.4, PY1 - PY0, CZ - PZ))
        K.bm_box(eb, (x, (FY + PY0) / 2, 4.4), (0.4, PY0 - FY, 2.4))
        for k in range(15):                                               # brick arch ring
            a0, a1 = math.pi * k / 15, math.pi * (k + 1) / 15
            K.bm_beam(eb, (x + sx * 0.25, -2.2 - 2.2 * math.cos(a0), 0.0 + 3.2 * math.sin(a0) + 0.1),
                      (x + sx * 0.25, -2.2 - 2.2 * math.cos(a1), 0.0 + 3.2 * math.sin(a1) + 0.1), 0.5, 0.35, mi=1,
                      rand=rng.random())
        kit.obj("sp_end_%d" % (x > 0), eb, [tile, KB.mat(kit, "sp_brick", "#5a3a2e", 0.85, kind="brick", tile=1.6,
                                                         grime=0.9)], col="DRESSING", bevel=0.01)
        vb = K.new_bm()
        K.bm_box(vb, (x - sx * 4.0, -2.2, 1.6), (8.0, 4.6, 4.0))
        kit.obj("sp_tunnel_void_%d" % (x > 0), vb, [KB.mat(kit, "sp_void", "#030303", 0.95)], col="DRESSING")
    fan = K.new_bm()                                                      # a slow vent fan over the east tunnel
    for k in range(5):
        a = 2 * math.pi * k / 5
        KB.xform(fan, K.bm_box(fan, (0.0, 0.45, 0.0), (0.06, 0.8, 0.22)), KB.M_at(0, 0, 0, a / D2R))
    K.bm_cyl(fan, (0.0, 0.0, -0.08), 0.15, 0.16, 12)
    fo = kit.obj("sp_vent_fan", fan, [steel], col="DRESSING")
    fo.location = (X1 - 0.3, -2.2, 4.4)
    fo.rotation_euler = (0.0, math.pi / 2, 0.0)
    fo["spin"] = 0.25
    # ---------------------------------------------------------------------------------------- ceiling
    cb = K.new_bm()
    K.bm_box(cb, ((X0 + X1) / 2, (FY + PY1) / 2, CZ + 0.15), (X1 - X0, PY1 - FY + 0.6, 0.3))
    x = X0 + 1.5
    while x < X1:
        K.bm_box(cb, (x, (FY + PY1) / 2, CZ - 0.22), (0.3, PY1 - FY, 0.45), mi=1, rand=rng.random())
        x += 3.0
    for y in (1.2, 4.2):                                                  # cable trays + pipes along the run
        K.bm_box(cb, ((X0 + X1) / 2, y, CZ - 0.6), (X1 - X0, 0.4, 0.06), mi=1)
    for y, r in ((-3.6, 0.12), (-3.2, 0.08), (6.6, 0.1)):
        K.bm_rod(cb, (X0, y, CZ - 0.6), (X1, y, CZ - 0.6), r, 10, mi=1)
    kit.obj("sp_ceiling", cb, [conc, steel], col="DRESSING")
    # ---------------------------------------------------------------------------------------- columns
    for k, x in enumerate(range(-15, 30, 6)):
        cl = K.new_bm()
        K.bm_box(cl, (x, 3.4, (PZ + CZ) / 2), (0.5, 0.5, CZ - PZ), mi=0, rand=rng.random())
        K.bm_box(cl, (x, 3.4, PZ + 0.5), (0.56, 0.56, 1.0), mi=1)
        K.bm_box(cl, (x, 3.4, CZ - 0.3), (0.7, 0.7, 0.3), mi=2)
        kit.obj("sp_column_%d" % k, cl, [tile, band, steel], col="SOLID", bevel=0.01)
    # ---------------------------------------------------------------------------------------- furniture
    with KB.Offset(kit, K, (0.0, 0.0, PZ)) as B2:
        for k, x in enumerate((-24.0, -12.0, 6.0, 18.0)):
            K.bench(kit, "sp_bench_%d" % k, x, PY1 - 0.55, yaw=180.0, L=2.2, col="DRESSING")
        for k, x in enumerate((-15.0, 3.0, 21.0)):
            K.litter_bin(kit, "sp_bin_%d" % k, x, PY1 - 0.4)
    vend(kit, K, "sp_vending", 11.0, PY1 - 0.45)
    # nameboards + posters on both walls
    for k, x in enumerate((-18.0, 0.0, 18.0)):
        for (y, yaw) in ((PY1 - 0.02, 0.0), (FY + 0.02, 180.0)):
            nb = K.new_bm()
            K.bm_box(nb, (x, y + (0.02 if yaw == 0 else -0.02), 2.95), (4.2, 0.06, 0.9), mi=0)
            K.bm_box(nb, (x, y + (0.0 if yaw == 0 else 0.0), 2.95), (3.8, 0.08, 0.62), mi=1)
            kit.obj("sp_nameboard_%d_%d" % (k, yaw > 0), nb, [KB.mat(kit, "sp_frame_red", "#9a2420", 0.4),
                                                               KB.mat(kit, "sp_board_white", "#ece8dc", 0.45)],
                    col="DRESSING")
            K.sign_text(kit, "sp_name_%d_%d" % (k, yaw > 0), "HOLLOW LANE", (x, y - 0.05 if yaw == 0 else y + 0.05, 2.95),
                        yaw, 0.38, KB.mat(kit, "sp_letters_blue", "#1a2a5a", 0.5), fit=3.4)
    pal = [["#c8322a", "#1e3a6a", "#e8c23a"], ["#2a6a4a", "#e8e0c8", "#1a1a1a"], ["#6a2a6a", "#f0a030", "#2a2a3a"],
           ["#1a5a8a", "#f04a3a", "#f0f0e0"]]
    for k, x in enumerate(list(range(-30, 31, 6))):
        if abs(x) in (0, 18) or x == -18:
            continue
        for (y, yaw, tag) in ((PY1 - 0.01, 0.0, "b"), (FY + 0.01, 180.0, "f")):
            if tag == "b" and x == 12:
                continue
            fr = K.new_bm()
            K.bm_box(fr, (x, y + (-0.02 if yaw == 0 else 0.02), 2.6), (1.7, 0.04, 2.3))
            kit.obj("sp_posterframe_%s%d" % (tag, k), fr, [steel], col="DRESSING")
            KB.poster_canvas(kit, K, "sp_poster_%s%d" % (tag, k), (x, y + (-0.05 if yaw == 0 else 0.05), 2.6), yaw, 1.5,
                             2.1, seed=k * 7 + (3 if tag == "f" else 0), palette=pal[(k + (tag == "f")) % 4])
    # ---------------------------------------------------------------------------------------- the stopped train
    train(kit, K, B, "sp_train", 9.5, 27.0)
    # ---------------------------------------------------------------------------------------- stair up to the street
    stairs(kit, K, B, tile, steel)
    # ---------------------------------------------------------------------------------------- lights
    tube_m = kit.mat("kb_fluoro", "#f2f8ff", 0.3, emit=14.0, emit_color="#dff0ff")
    hb = K.new_bm()
    tb2 = K.new_bm()
    fl = 0
    for k, x in enumerate(range(-30, 31, 4)):
        for y in (1.6, 5.4):
            dead = (k == 9 and y > 5)
            for dx in (-0.6, 0.6):
                K.bm_rod(hb, (x + dx, y, CZ - 0.05), (x + dx, y, CZ - 0.95), 0.01, 4)
            K.bm_box(hb, (x, y, CZ - 1.0), (1.6, 0.26, 0.08))
            if k == 4 and y < 2:
                ftb = K.new_bm()
                K.bm_beam(ftb, (x - 0.75, y, CZ - 1.08), (x + 0.75, y, CZ - 1.08), 0.06, 0.06)
                ob = K.glow_obj(kit, "sp_tube_flicker", ftb, K.flicker_mat(kit, "sp_tube", "globe_white"))
                ob["emit_flicker"], ob["phase"] = 0.9, 0.7
                continue
            if dead:
                continue
            K.bm_beam(tb2, (x - 0.75, y, CZ - 1.08), (x + 0.75, y, CZ - 1.08), 0.06, 0.06)
    kit.obj("sp_fittings", hb, [steel], col="DRESSING")
    K.glow_obj(kit, "sp_tubes", tb2, tube_m)
    for k, x in enumerate(range(-28, 29, 8)):
        for y in (1.6, 5.4):
            lt = K.plight(kit, "sp_fluoro_%d_%d" % (k, y > 3), "AREA", (x, y, CZ - 1.2), "#dceaff", 260.0, volume=0.3,
                          keep=True, size=1.6)
            if k == 2 and y < 3:
                lt["emit_flicker"], lt["phase"] = 0.9, 0.7
    for k, x in enumerate((-20.0, 0.0, 20.0)):                            # dim cool spill into the pit
        K.plight(kit, "sp_pit_fill_%d" % k, "AREA", (x, -2.2, CZ - 0.4), "#9fb8e0", 140.0, volume=0.0, keep=True,
                 size=3.0).data.specular_factor = 0.0
    # hanging signs that sway
    for k, (x, txt) in enumerate(((-16.0, "WAY OUT"), (4.0, "PLATFORM 2"), (16.0, "WAY OUT"))):
        sb = K.new_bm()
        for dx in (-0.7, 0.7):
            K.bm_rod(sb, (dx, 0.0, 0.0), (dx, 0.0, -0.7), 0.008, 4, mi=1)
        K.bm_box(sb, (0.0, 0.0, -0.95), (1.8, 0.08, 0.5), mi=0)
        ob = kit.obj("sp_hangsign_%d" % k, sb, [KB.mat(kit, "sp_sign_black", "#14161a", 0.5), steel], col="DRESSING")
        ob.location = (x, 2.6, CZ - 0.05)
        ob["sway"] = 3.0
        for yy, yaw in ((-0.05, 0.0), (0.05, 180.0)):
            t = K.sign_text(kit, "sp_hangsign_txt_%d_%d" % (k, yaw > 0), txt, (0.0, yy, -0.95), yaw, 0.22,
                            kit.mat("kb_sign_yellow", "#ffd23a", 0.4, emit=4.0, emit_color="#ffcc33"), fit=1.6)
            for o in (t if isinstance(t, (list, tuple)) else [t]):
                o.parent = ob
    clock = K.new_bm()
    K.bm_box(clock, (0.0, 2.6, CZ - 1.55), (1.2, 0.12, 0.34))
    kit.obj("sp_clock", clock, [KB.mat(kit, "sp_sign_black", "#14161a", 0.5)], col="DRESSING")
    for yy, yaw in ((2.53, 0.0), (2.67, 180.0)):
        K.sign_text(kit, "sp_clock_txt_%d" % (yaw > 0), "02:47", (0.0, yy, CZ - 1.55), yaw, 0.2,
                    kit.mat("kb_led_red", "#ff3a2a", 0.4, emit=8.0, emit_color="#ff2a1a"), fit=0.9)
    cr = K.new_bm()
    K.bm_rod(cr, (0.0, 2.6, CZ - 0.05), (0.0, 2.6, CZ - 1.38), 0.01, 4)
    kit.obj("sp_clock_rod", cr, [steel], col="DRESSING")
    for k, x in enumerate((-22.0, 8.0)):                                  # CCTV + speakers on the back wall
        cc = K.new_bm()
        K.bm_box(cc, (x, PY1 - 0.25, 4.7), (0.1, 0.4, 0.1))
        K.bm_box(cc, (x, PY1 - 0.5, 4.6), (0.18, 0.36, 0.18))
        K.bm_cyl(cc, (x - 1.0, PY1 - 0.15, 4.5), 0.16, 0.25, 10)
        kit.obj("sp_cctv_%d" % k, cc, [KB.mat(kit, "sp_white_plastic", "#cfcfc8", 0.5)], col="DRESSING")
        led = K.new_bm()
        K.bm_ball(led, (x, PY1 - 0.69, 4.6), 0.02, 6, 4)
        o = K.glow_obj(kit, "sp_cctv_led_%d" % k, led, kit.mat("kb_led_red", "#ff3a2a", 0.4, emit=8.0, emit_color="#ff2a1a"))
        o["blink"] = 1.4
    for k, (c, s) in enumerate((((-2.0, -2.2, 0.8), (40.0, 4.0, 0.8)), ((0.0, 3.0, 3.5), (60.0, 7.0, 4.0)))):
        K.fog_bank(kit, "sp_haze_%d" % k, c, s, density=0.05 if k == 0 else 0.015, drift=0.8 + k)
    B.flush()
    # ---------------------------------------------------------------------------------------- anchors
    kit.spawn("platform_mid", (-6.0, 2.05, PZ), 210.0)
    kit.spawn("platform_east", (2.5, 2.0, PZ), 240.0)
    kit.spawn("platform_west", (-15.0, 2.0, PZ), 150.0)
    kit.spawn("bench", (-12.0, 5.6, PZ), 180.0)
    kit.spawn("stair_foot", (-27.0, 4.2, PZ), 120.0)
    kit.waypoint("crane_station", (-24.0, 4.8, 4.6), (-4.0, -2.0, 2.0), 22)
    kit.waypoint("platform_glide", (-22.0, 2.2, PZ + 1.6), (-4.0, -1.5, 2.6), 24)
    kit.waypoint("platform_glide_end", (-12.0, 1.8, PZ + 1.6), (-4.0, -2.0, 3.0), 24)
    kit.waypoint("ots_platform", (-8.6, 3.0, PZ + 1.75), (-5.6, -2.0, 3.9), 20)
    kit.waypoint("low_edge", (-7.5, 0.6, PZ + 0.35), (-4.0, -2.2, 3.4), 18)
    kit.waypoint("reveal_stair", (-25.5, 5.0, 3.6), (-4.0, -2.0, 2.8), 26)
    K.audit(kit, [("eel zone", (-14.0, FY + 0.1, wz + 0.05), (4.0, -0.2, CZ - 0.5), "SOLID"),
                  ("platform clear", (-9.0, 0.4, PZ + 0.05), (-4.0, 2.6, PZ + 2.0), "SOLID")],
            sights=[("ots -> eel", kit.waypoints["ots_platform"]["pos"], (-4.0, -2.2, 3.0)),
                    ("stair -> eel", kit.waypoints["reveal_stair"]["pos"], (-4.0, -2.2, 3.0))])
    return {"name": "Flooded subway platform", "recommended_lighting": "moody_interior"}


def vend(kit, K, name, x, y):
    """A drinks machine: lit front panel with rows of cans, coin slot, a dent; it hums (light flicker)."""
    bm = K.new_bm()
    K.bm_box(bm, (x, y, PZ + 0.95), (1.0, 0.8, 1.9), mi=0)
    K.bm_box(bm, (x - 0.12, y - 0.41, PZ + 0.62), (0.6, 0.04, 0.22), mi=1)
    K.bm_box(bm, (x + 0.36, y - 0.42, PZ + 1.1), (0.12, 0.04, 0.3), mi=1)
    kit.obj(name, bm, [KB.mat(kit, "sp_vend_red", "#a8201c", 0.4, kind="painted_wood", tile=0.3, wear=0.3),
                       KB.mat(kit, "sp_vend_dark", "#18181a", 0.4)], col="SOLID", bevel=0.01)
    gb = K.new_bm()
    K.bm_box(gb, (x - 0.12, y - 0.41, PZ + 1.35), (0.62, 0.03, 0.9))
    g = K.glow_obj(kit, name + "_panel", gb, kit.mat("kb_vend_panel", "#e8f4ff", 0.2, emit=6.0, emit_color="#cfe6ff"))
    g["emit_flicker"], g["phase"] = 0.12, 2.2
    cb = K.new_bm()
    pal = ["#c8322a", "#2a6ac8", "#e8c23a", "#3aa84a", "#e8e8e8"]
    for r in range(4):
        for c in range(5):
            K.bm_cyl(cb, (x - 0.38 + 0.13 * c, y - 0.44, PZ + 1.0 + 0.2 * r), 0.035, 0.12, 8, rand=((r * 5 + c) % 5) / 5.0)
    kit.obj(name + "_cans", cb, [KB.mat(kit, "sp_cans", "#c8322a", 0.3, metallic=0.6, palette=pal, kind="fabric")],
            col="DRESSING")
    K.plight(kit, name + "_light", "POINT", (x - 0.1, y - 0.9, PZ + 1.4), "#cfe6ff", 25.0, radius=0.3, volume=0.0, keep=True)


def train(kit, K, B, name, x0, x1):
    """A stopped train car on the flooded track: steel body with a rounded roof, ribbed skirt, sliding doors,
    rows of lit windows with seats and grab poles inside, a NOT IN SERVICE blind, headlights, a cab door."""
    rng = kit.rng
    body = KB.mat(kit, "sp_train_body", "#b9bdc2", 0.4, kind="rust", tile=0.6, metallic=0.5, wear=0.25, rand_tint=0.1)
    red = KB.mat(kit, "sp_train_red", "#a8201c", 0.45, kind="painted_wood", tile=0.5, wear=0.4)
    dark = KB.mat(kit, "sp_train_dark", "#1a1c1e", 0.4)
    seat = KB.mat(kit, "sp_seat", "#2a3a6a", 0.8, kind="fabric", tile=0.2)
    y0, y1 = -3.85, -0.55
    yc = (y0 + y1) / 2
    zb, zt = 0.2, 3.7
    bm = K.new_bm()
    K.bm_box(bm, ((x0 + x1) / 2, yc, (zb + 0.9) / 2), (x1 - x0, y1 - y0, 0.9 - zb), mi=2)           # skirt
    for sd in (-1, 1):                                                    # side panels with window openings
        yy = yc + sd * (y1 - y0) / 2
        K.bm_box(bm, ((x0 + x1) / 2, yy, 1.35), (x1 - x0, 0.06, 0.9), mi=0)
        K.bm_box(bm, ((x0 + x1) / 2, yy, 3.0), (x1 - x0, 0.06, 0.7), mi=0)
        K.bm_box(bm, ((x0 + x1) / 2, yy + sd * 0.01, 1.05), (x1 - x0, 0.06, 0.18), mi=1)               # red stripe
        x = x0 + 0.3
        k = 0
        while x < x1 - 0.3:
            K.bm_box(bm, (x, yy, 2.2), (0.16, 0.07, 0.8), mi=0)
            x += 1.45 if k % 4 != 1 else 1.9
            k += 1
    K.bm_box(bm, (x0 + 0.03, yc, 2.0), (0.06, y1 - y0, 3.6), mi=0)
    K.bm_box(bm, (x1 - 0.03, yc, 2.0), (0.06, y1 - y0, 3.6), mi=0)
    for k in range(12):                                                   # rounded roof in facets
        a0, a1 = math.pi * k / 12, math.pi * (k + 1) / 12
        r = (y1 - y0) / 2
        K.bm_poly_slab(bm, [(x1, yc - r * math.cos(a0), 3.35 + 0.45 * math.sin(a0)), (x0, yc - r * math.cos(a0), 3.35 + 0.45 * math.sin(a0)),
                            (x0, yc - r * math.cos(a1), 3.35 + 0.45 * math.sin(a1)), (x1, yc - r * math.cos(a1), 3.35 + 0.45 * math.sin(a1))],
                       0.05, mi=0)
    for x in [x0 + 0.8 + i * 1.1 for i in range(int((x1 - x0 - 1.6) / 1.1) + 1)]:                    # skirt ribs
        K.bm_box(bm, (x, y1 + 0.02, 0.55), (0.05, 0.05, 0.65), mi=2)
    kit.obj(name, bm, [body, red, dark], col="DRESSING", bevel=0.01)
    wb = K.new_bm()
    K.bm_box(wb, ((x0 + x1) / 2, y1 + 0.0, 2.2), (x1 - x0 - 0.3, 0.02, 0.8))
    K.bm_box(wb, ((x0 + x1) / 2, y0 - 0.0, 2.2), (x1 - x0 - 0.3, 0.02, 0.8))
    w = K.glow_obj(kit, name + "_windows", wb, kit.mat("kb_train_win", "#fff6dc", 0.2, emit=3.2, emit_color="#ffeec8"))
    w["emit_flicker"], w["phase"] = 0.08, 0.3
    ib = K.new_bm()                                                       # interior: seats + poles silhouetted
    x = x0 + 1.0
    while x < x1 - 1.0:
        K.bm_box(ib, (x, y1 - 0.5, 1.5), (1.3, 0.5, 0.15), mi=0)
        K.bm_box(ib, (x, y1 - 0.3, 1.9), (1.3, 0.1, 0.7), mi=0)
        K.bm_rod(ib, (x + 0.8, y1 - 0.9, 0.9), (x + 0.8, y1 - 0.9, 3.3), 0.02, 6, mi=1)
        x += 2.0
    kit.obj(name + "_interior", ib, [seat, KB.mat(kit, "sp_pole", "#d8c23a", 0.3, metallic=0.8)], col="DRESSING")
    db = K.new_bm()
    K.bm_box(db, (x0 - 0.02, yc, 3.15), (0.04, 1.6, 0.25))
    K.glow_obj(kit, name + "_blind", db, kit.mat("kb_blind", "#ffb43a", 0.3, emit=6.0, emit_color="#ffa020"))
    K.sign_text(kit, name + "_blind_txt", "NOT IN SERVICE", (x0 - 0.05, yc, 3.15), -90.0, 0.16,
                KB.mat(kit, "sp_blind_ink", "#1a1006", 0.6), fit=1.45)
    for dy in (-1.1, 1.1):
        hl = K.new_bm()
        K.bm_cyl(hl, (0, 0, 0), 0.12, 0.05, 12)
        o = K.glow_obj(kit, name + "_headlight_%d" % (dy > 0), hl, kit.mat("kb_headlight", "#fffbe8", 0.2, emit=12.0,
                                                                          emit_color="#fff4d8"))
        o.location = (x0 - 0.04, yc + dy, 1.2)
        o.rotation_euler = (0.0, math.pi / 2, 0.0)
    K.plight(kit, name + "_inside", "AREA", ((x0 + x1) / 2, yc, 3.2), "#ffeec8", 300.0, volume=0.0, keep=True, size=3.0)
    K.plight(kit, name + "_beam", "SPOT", (x0 - 0.3, yc, 1.2), "#fff4d8", 200.0, radius=0.1, volume=0.6, keep=True,
             rot=(0.0, math.pi / 2, 0.0), spot=(40.0, 0.6))


def stairs(kit, K, B, tile, steel):
    """The stair up to the street at the west end: a flight between tiled walls, brass handrails, a
    WAY OUT sign, and the street's sodium glow pouring down through the opening."""
    xa, xb = -24.5, -33.0
    KB.stair_flight(kit, K, "sp_stair", (xb, 5.2, PZ + 4.4), (xa, 5.2, PZ), width=2.4, rise=0.17,
                    tread_mat=KB.mat(kit, "sp_tread", "#6a6660", 0.7, kind="stone", tile=0.5, rand_tint=0.3, grime=0.8),
                    frame_mat=steel, col="DRESSING")
    wb = K.new_bm()
    K.bm_box(wb, ((xa + xb) / 2 - 0.5, 3.75, (PZ + CZ + 4) / 2), (abs(xb - xa) - 1.0, 0.25, CZ + 4 - PZ))
    kit.obj("sp_stair_wall", wb, [tile], col="DRESSING")
    rb = K.new_bm()
    for y in (4.05, 6.35):
        K.bm_rod(rb, (xa + 0.3, y, PZ + 0.95), (xb, y, PZ + 4.4 + 0.95), 0.03, 8)
    kit.obj("sp_stair_rails", rb, [KB.mat(kit, "sp_brass", "#b08a3a", 0.3, metallic=0.9)], col="DRESSING")
    gb = K.new_bm()
    K.bm_box(gb, (xb - 1.5, 5.2, PZ + 7.5), (1.0, 3.0, 4.0))
    K.glow_obj(kit, "sp_street_glow", gb, kit.mat("kb_street_glow", "#ffb060", 0.5, emit=6.0, emit_color="#ffa040"))
    K.plight(kit, "sp_street_light", "AREA", (xb + 0.5, 5.2, PZ + 6.5), "#ffa045", 900.0, volume=0.6, keep=True, size=2.5)
    sb = K.new_bm()
    K.bm_box(sb, (xa - 0.2, 5.2, CZ - 0.5), (0.08, 2.2, 0.45))
    kit.obj("sp_wayout_board", sb, [KB.mat(kit, "sp_sign_black", "#14161a", 0.5)], col="DRESSING")
    K.sign_text(kit, "sp_wayout_txt", "WAY OUT", (xa - 0.15, 5.2, CZ - 0.5), 90.0, 0.26,
                kit.mat("kb_sign_yellow", "#ffd23a", 0.4, emit=4.0, emit_color="#ffcc33"), fit=1.9)
