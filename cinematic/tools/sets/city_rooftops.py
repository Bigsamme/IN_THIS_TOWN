"""city_rooftops: tar roofs of an old downtown block at night, the lit towers of the city all round.

The hero roof is z = 0 (the street is 26 m below), +y north. On it: a timber water tower on a steel stand
(its flat lid at z 7.45 is the creature's perch), a stair bulkhead with a caged lamp, a cool security flood,
a lattice antenna mast with a blinking red light and guy wires, AC units with spinning fans, turbine vents,
a glowing skylight, a satellite dish, pipe runs on sleepers, a laundry line, a little roof-garden corner
under a festoon. Around it: a taller brick block to the east with lit sash windows and a zig-zag fire
escape, a lower roof to the west, and to the north a steel billboard frame with lit neon lettering. Below:
the street with sodium lamps and parked cars. Beyond: a ring of lit towers with blinking aviation lights.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_c as KC  # noqa: E402

STREET = -26.0
TANK = (5.5, 5.0)
LID = 7.45


def _aim(src, dst):
    from mathutils import Vector
    d = (Vector(dst) - Vector(src)).normalized()
    return tuple(d.to_track_quat("-Z", "Y").to_euler())


def facade_windows(kit, K, B, name, f, W, z0, z1, rows_h=3.2, cols_w=2.4, w=1.1, h=1.6, lit=0.45, flicker=(),
                   tv=(), bm=None, mi_trim=1, mi_glass=2, rng=None):
    """Rows of framed sash windows across a facade (frame f, local -y facing, x from -W/2..W/2)."""
    rng = rng or kit.rng
    nx = int(W / cols_w)
    k = 0
    z = z0 + rows_h * 0.5
    while z < z1 - 0.8:
        for i in range(nx):
            x = -W / 2 + cols_w * (i + 0.5)
            st = "warm" if rng.random() < lit else "dark"
            if k in flicker:
                st = "flicker"
            elif k in tv:
                st = "tv"
            KC.window_lf(kit, K, B, f, bm, x, z, w, h, yf=-0.1, style=st, mi_trim=mi_trim, mi_glass=mi_glass,
                         tag="%s_%d" % (name, k))
            k += 1
        z += rows_h


def build(kit, K):
    import bpy
    rng = kit.rng
    B = K.Batch(kit)
    kit.water_z = STREET - 1.0                         # dry: no water objects
    tar = kit.mat("c_tar", "#2a2826", 0.75, kind="plaster", tile=1.2, bump=0.35, macro=0.8, grime=0.9, rand_tint=0.2)
    kit.wet(tar, wetness=0.7, puddles=0.6, scale=0.3)
    brick = kit.mat("c_city_brick", "#6e3e30", 0.85, kind="brick", tile=1.0, bump=0.4, streaks=0.8, grime=0.8,
                    rand_tint=0.25)
    brick2 = kit.mat("c_city_brick2", "#8a7058", 0.85, kind="brick", tile=1.0, bump=0.4, streaks=0.7, grime=0.7,
                     rand_tint=0.25)
    coping = kit.mat("c_coping", "#9a958a", 0.7, kind="stone", tile=1.2, grime=0.9, streaks=0.6, rand_tint=0.2)
    trim = kit.mat("c_city_trim", "#c8c0ae", 0.6, kind="painted_wood", tile=0.8, wear=0.5, rand_tint=0.2)
    glass = kit.mat("c_city_glass", "#121822", 0.1, metallic=0.2)
    steel = K.fgm(kit, "iron_dark")
    galv = kit.mat("c_galv", "#8a9094", 0.4, kind="rust", tile=1.0, metallic=0.7, wear=0.4, rand_tint=0.3)
    # ------------------------------------------------------------------ the hero roof and its building
    rb = K.new_bm()
    K.bm_box(rb, (0.0, 0.0, -0.2), (24.0, 20.0, 0.4))
    kit.obj("roof_hero", rb, [tar], col="WALK")
    seam = B.bm("c_roof_seams", [kit.mat("c_tar_seam", "#1a1918", 0.6, rand_tint=0.3)])
    for k in range(9):
        y = -9.0 + 2.2 * k
        K.bm_box(seam, (0.0, y, 0.005), (23.4, 0.06, 0.012), rand=rng.random())
    for k in range(7):                                                           # tar patches
        K.bm_box(seam, (rng.uniform(-10, 10), rng.uniform(-8, 8), 0.004), (rng.uniform(0.6, 2.0), rng.uniform(0.5, 1.5), 0.01),
                 rot_z=rng.uniform(0, 3), rand=rng.random())
    hb = K.new_bm()                                                             # the building below the roof
    K.bm_box(hb, (0.0, 0.0, (STREET - 0.4) / 2), (24.0, 20.0, -STREET - 0.4))
    kit.obj("hero_block", hb, [brick], col="DRESSING")
    # parapets with stone coping, one object per side (tight blockers)
    for nm, c, s in (("s", (0.0, -9.85), (24.0, 0.3)), ("n", (0.0, 9.85), (24.0, 0.3)),
                     ("w", (-11.85, 0.0), (0.3, 20.0)), ("e", (11.85, 0.0), (0.3, 20.0))):
        pb = K.new_bm()
        K.bm_box(pb, (c[0], c[1], 0.45), (s[0], s[1], 0.9))
        K.bm_box(pb, (c[0], c[1], 0.95), (s[0] + 0.16 * (s[0] < 1), s[1] + 0.16 * (s[1] < 1), 0.1), mi=1)
        kit.obj("parapet_%s" % nm, pb, [brick, coping], col="SOLID", bevel=0.01)
    # south face: windows, cornice, fire escape down to the street
    sf = K.LF((0.0, -10.0, 0.0), 0.0)
    fb = K.new_bm()
    facade_windows(kit, K, B, "hero_s", sf, 22.0, -24.0, -0.6, lit=0.4, flicker=(9,), tv=(14,), bm=fb,
                   rng=rng)
    sf.box(fb, (0.0, -0.25, -0.9), (24.4, 0.5, 0.35), mi=1)                       # cornice
    sf.box(fb, (0.0, -0.15, -1.25), (24.2, 0.3, 0.2), mi=1)
    kit.obj("hero_facade_s", fb, [brick, trim, glass], col="DRESSING", bevel=0.01)
    fe = K.new_bm()                                                             # fire escape on the south face
    for k, z in enumerate((-17.6, -14.4, -11.2, -8.0, -4.8, -1.6)):
        x0 = -8.0
        sf.box(fe, (x0, -0.75, z), (4.6, 1.4, 0.06))
        for xx in (x0 - 2.3, x0 + 2.3):
            sf.box(fe, (xx, -1.45, z + 0.5), (0.04, 0.04, 1.0))
        sf.box(fe, (x0, -1.45, z + 1.0), (4.6, 0.04, 0.04))
        for j in range(24):
            sf.box(fe, (x0 - 2.25 + j * 0.195, -1.45, z + 0.5), (0.018, 0.018, 1.0))
        a, b = (x0 - 2.0, z), (x0 + 1.6, z + 3.2)
        if k % 2:
            a, b = (x0 + 2.0, z), (x0 - 1.6, z + 3.2)
        if k < 5:
            sf.beam(fe, (a[0], -0.75, a[1] + 0.05), (b[0], -0.75, b[1] - 0.05), 0.7, 0.05)
            for j in range(12):
                u = (j + 0.5) / 12
                sf.box(fe, (a[0] + (b[0] - a[0]) * u, -0.75, a[1] + (b[1] - a[1]) * u), (0.7, 0.22, 0.03))
    for z in (-17.6, -1.6):                                                     # roof ladder goose-neck
        pass
    for xx in (-8.4, -7.6):
        sf.rod(fe, (xx, -1.2, -1.6), (xx, -1.2, 1.2), 0.025, 6)
        sf.rod(fe, (xx, -1.2, 1.2), (xx, -0.2, 1.6), 0.025, 6)
    for j in range(9):
        sf.rod(fe, (-8.4, -1.2, -1.3 + 0.3 * j), (-7.6, -1.2, -1.3 + 0.3 * j), 0.015, 4)
    kit.obj("fire_escape_s", fe, [steel], col="DRESSING", bevel=0.004)
    # ------------------------------------------------------------------ stair bulkhead with door, lamp, gutter
    bf = K.LF((-7.0, 4.0, 0.0), 0.0)
    bb = K.new_bm()
    bf.box(bb, (0.0, 2.0, 1.5), (3.4, 4.0, 3.0))
    bf.box(bb, (0.0, 2.0, 3.06), (3.7, 4.3, 0.12), mi=1)
    bf.box(bb, (0.6, -0.02, 1.1), (1.0, 0.06, 2.1), mi=2)                       # door
    bf.box(bb, (0.6, -0.05, 2.2), (1.2, 0.1, 0.1), mi=1)
    for dx in (0.08, 1.12):
        bf.box(bb, (dx, -0.05, 1.1), (0.08, 0.1, 2.2), mi=1)
    bf.box(bb, (0.95, -0.08, 1.05), (0.05, 0.06, 0.18), mi=3)                   # handle
    K.gutter(bb, -7.0 - 1.85, -7.0 + 1.85, 4.0 - 0.2, 3.0, 3)
    K.downpipe(bb, -7.0 - 1.4, 4.0 - 0.2, 4.0, 3.0, 3)
    kit.obj("bulkhead", bb, [brick2, coping, kit.mat("c_bulk_door", "#3a4a3e", 0.55, kind="painted_wood", wear=0.6),
                             galv], col="SOLID", bevel=0.01)
    K.wall_lantern(kit, "bulkhead_lamp", -7.0 - 0.6, 4.0, 2.5, energy=30.0)
    fl = K.new_bm()                                                             # a cool security flood on the corner
    K.bm_box(fl, (-5.5, 3.75, 2.75), (0.32, 0.2, 0.24))
    K.bm_beam(fl, (-5.5, 4.0, 2.75), (-5.5, 3.8, 2.75), 0.05, 0.05)
    kit.obj("security_flood", fl, [steel], col="DRESSING")
    fg = K.new_bm()
    K.bm_box(fg, (-5.5, 3.64, 2.73), (0.26, 0.02, 0.18))
    K.glow_obj(kit, "security_flood_lens", fg, kit.mat("c_flood_lens", "#eef6ff", 0.2, emit=10.0, emit_color="#dbe8ff"),
               smooth=False)
    K.plight(kit, "security_flood_light", "SPOT", (-5.5, 3.6, 2.7), "#cfe0ff", 900.0, radius=0.1, volume=0.6,
             spot=(70.0, 0.5), rot=_aim((-5.5, 3.6, 2.7), (-1.0, -3.0, 0.0)), keep=True)
    # lattice antenna mast on the bulkhead roof, guy wires, a blinking aviation light
    mb = K.new_bm()
    m0, mh = (-7.6, 6.6, 3.1), 9.0
    for dx, dy in ((-0.25, -0.25), (0.25, -0.25), (0.25, 0.25), (-0.25, 0.25)):
        K.bm_rod(mb, (m0[0] + dx, m0[1] + dy, m0[2]), (m0[0] + dx * 0.3, m0[1] + dy * 0.3, m0[2] + mh), 0.025, 5)
    for j in range(14):
        z = m0[2] + j * mh / 14
        s0 = 0.25 * (1 - 0.7 * j / 14)
        s1 = 0.25 * (1 - 0.7 * (j + 1) / 14)
        for (ax, ay), (bx, by) in ((((-1, -1)), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
            K.bm_rod(mb, (m0[0] + ax * s0, m0[1] + ay * s0, z), (m0[0] + bx * s1, m0[1] + by * s1, z + mh / 14), 0.012, 4)
    K.bm_rod(mb, (m0[0], m0[1], m0[2] + mh), (m0[0], m0[1], m0[2] + mh + 2.4), 0.03, 6)
    for k in range(3):
        a = 2 * math.pi * k / 3 + 0.4
        K.bm_box(mb, (m0[0] + 0.5 * math.cos(a), m0[1] + 0.5 * math.sin(a), m0[2] + mh - 0.8), (0.12, 0.12, 0.9))
    kit.obj("antenna_mast", mb, [galv], col="DRESSING")
    for k, (gx, gy) in enumerate(((-11.0, 9.0), (-3.0, 9.0), (-11.0, 1.0))):
        kit.rope("mast_guy_%d" % k, [(m0[0], m0[1], m0[2] + mh * 0.7), (gx, gy, 0.95)], 0.008, K.fgm(kit, "wire"))
    for k, (pos, per, ph) in enumerate((((m0[0], m0[1], m0[2] + mh + 2.45), 1.6, 0.0),
                                        ((m0[0] + 0.3, m0[1], m0[2] + mh * 0.55), 1.6, 0.8))):
        ab = K.new_bm()
        K.bm_ball(ab, pos, 0.09, 10, 7)
        ao = K.glow_obj(kit, "mast_beacon_%d" % k, ab, kit.mat("c_beacon_%d" % k, "#ff6a5a", 0.3, emit=14.0,
                                                               emit_color="#ff2a1a"))
        ao["blink"], ao["phase"] = per, ph
        lt = K.plight(kit, "mast_beacon_light_%d" % k, "POINT", pos, "#ff2a1a", 40.0, radius=0.1, volume=0.8, keep=True)
        lt["blink"], lt["phase"] = per, ph
    # ------------------------------------------------------------------ the water tower
    tx, ty = TANK
    tw = K.new_bm()
    for dx, dy in ((-1.6, -1.6), (1.6, -1.6), (1.6, 1.6), (-1.6, 1.6)):         # I-beam legs
        K.bm_box(tw, (tx + dx, ty + dy, 2.0), (0.22, 0.22, 4.0))
        K.bm_box(tw, (tx + dx, ty + dy, 0.06), (0.5, 0.5, 0.12))
    for (ax, ay), (bx, by) in (((-1.6, -1.6), (1.6, -1.6)), ((1.6, -1.6), (1.6, 1.6)), ((1.6, 1.6), (-1.6, 1.6)),
                               ((-1.6, 1.6), (-1.6, -1.6))):
        K.bm_rod(tw, (tx + ax, ty + ay, 0.4), (tx + bx, ty + by, 3.6), 0.025, 5)
        K.bm_rod(tw, (tx + bx, ty + by, 0.4), (tx + ax, ty + ay, 3.6), 0.025, 5)
        K.bm_beam(tw, (tx + ax, ty + ay, 3.95), (tx + bx, ty + by, 3.95), 0.25, 0.2)
    for j in range(6):                                                         # deck beams under the tank
        K.bm_box(tw, (tx - 1.5 + 0.6 * j, ty, 4.1), (0.15, 3.6, 0.2))
    kit.obj("tank_stand", tw, [steel], col="SOLID", bevel=0.005)
    staves = K.new_bm()
    R0, n = 2.2, 34
    for k in range(n):
        a = 2 * math.pi * k / n
        K.bm_box(staves, (tx + R0 * math.cos(a), ty + R0 * math.sin(a), 4.2 + 1.6), (0.16, 2 * R0 * math.sin(math.pi / n) + 0.01, 3.2),
                 rot_z=a, rand=rng.random())
    K.bm_cyl(staves, (tx, ty, 4.2), R0 - 0.05, 0.1, 34)
    tko = kit.obj("water_tank", staves, [kit.mat("c_tank_wood", "#6a5038", 0.8, kind="wood", tile=0.6, grime=0.9,
                                                  streaks=0.9, rand_tint=0.35)], col="SOLID", bevel=0.01)
    hoops = K.new_bm()
    for j in range(6):
        z = 4.5 + 0.55 * j
        for k in range(48):
            a0, a1 = 2 * math.pi * k / 48, 2 * math.pi * (k + 1) / 48
            K.bm_rod(hoops, (tx + (R0 + 0.09) * math.cos(a0), ty + (R0 + 0.09) * math.sin(a0), z),
                     (tx + (R0 + 0.09) * math.cos(a1), ty + (R0 + 0.09) * math.sin(a1), z), 0.022, 4)
    for j in range(16):                                                         # ladder up the tank side
        K.bm_rod(hoops, (tx - 0.25, ty - R0 - 0.25, 4.2 + 0.25 * j), (tx + 0.25, ty - R0 - 0.25, 4.2 + 0.25 * j), 0.015, 4)
    for xx in (-0.25, 0.25):
        K.bm_rod(hoops, (tx + xx, ty - R0 - 0.25, 0.0), (tx + xx, ty - R0 - 0.25, LID + 0.9), 0.025, 5)
    kit.obj("tank_hoops", hoops, [kit.mat("c_hoop_rust", "#5a3a2a", 0.6, kind="rust", tile=1.0, metallic=0.6, wear=0.6)],
            col="DRESSING")
    lid = K.new_bm()
    K.bm_cyl(lid, (tx, ty, LID - 0.25), R0 + 0.12, 0.25, 34)
    kit.obj("tank_lid", lid, [kit.mat("c_tank_lid", "#3a342e", 0.75, kind="plaster", grime=0.9, rand_tint=0.2)],
            col="WALK")
    kit.wet(kit.mats["c_tank_lid"], 0.6, 0.4)
    # ------------------------------------------------------------------ AC units, turbine vents, pipes, skylight
    for k, (x, y, yaw) in enumerate(((-2.0, -6.4, 0.0), (1.4, -6.6, 0.0), (9.0, -6.0, 90.0))):
        f = K.LF((x, y, 0.0), yaw)
        ab = K.new_bm()
        f.box(ab, (0.0, 0.0, 0.1), (2.0, 1.3, 0.2), mi=1)                       # sleeper rails
        f.box(ab, (0.0, 0.0, 0.75), (1.8, 1.1, 1.1))
        for j in range(12):
            f.box(ab, (-0.85 + 0.155 * j, -0.56, 0.75), (0.05, 0.03, 0.95), mi=1)  # louvred grille
        f.box(ab, (0.4, 0.0, 1.31), (0.9, 0.9, 0.03), mi=1)
        f.rod(ab, (-0.9, 0.3, 0.5), (-1.6, 0.3, 0.5), 0.05, 8, mi=1)
        kit.obj("ac_unit_%d" % k, ab, [galv, steel], col="SOLID", bevel=0.01)
        fn = K.new_bm()
        for b in range(5):
            a = 2 * math.pi * b / 5
            K.bm_box(fn, (0.18 * math.cos(a), 0.18 * math.sin(a), 0.0), (0.34, 0.1, 0.012), rot_z=a)
        K.bm_cyl(fn, (0.0, 0.0, -0.02), 0.07, 0.05, 10)
        fo = kit.obj("ac_fan_%d" % k, fn, [steel], col="DRESSING")
        fo.location = f.p((0.4, 0.0, 1.27))
        fo["spin"] = 1.6 + 0.4 * k
    for k, (x, y) in enumerate(((-9.6, -2.0), (-3.6, 8.2))):
        vb = K.new_bm()
        K.bm_cyl(vb, (x, y, 0.0), 0.16, 0.8, 12)
        kit.obj("turbine_neck_%d" % k, vb, [galv], col="DRESSING")
        tb = K.new_bm()
        for b in range(16):
            a = 2 * math.pi * b / 16
            K.bm_beam(tb, (0.2 * math.cos(a), 0.2 * math.sin(a), 0.0),
                      (0.33 * math.cos(a + 0.5), 0.33 * math.sin(a + 0.5), 0.24), 0.07, 0.01)
        K.bm_ball(tb, (0.0, 0.0, 0.3), 0.22, 12, 6, scale=(1.0, 1.0, 0.5))
        to = kit.obj("turbine_vent_%d" % k, tb, [galv], col="DRESSING")
        to.location = (x, y, 0.85)
        to["spin"] = 0.7 + 0.3 * k
    pp = K.new_bm()                                                             # pipe runs on timber sleepers
    for (a, b) in (((-11.0, -3.6), (3.0, -3.6)), ((3.0, -3.6), (3.0, 1.4)), ((-11.0, -3.2), (-6.0, -3.2))):
        K.bm_rod(pp, (a[0], a[1], 0.35), (b[0], b[1], 0.35), 0.09, 10)
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        for j in range(int(L / 1.6) + 1):
            u = j * 1.6 / max(L, 1e-3)
            K.bm_box(pp, (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, 0.12), (0.5, 0.5, 0.2), mi=1)
    kit.obj("roof_pipes", pp, [galv, kit.mat("c_sleeper", "#3a2e24", 0.85, kind="wood", rand_tint=0.4)],
            col="DRESSING")
    sk = K.new_bm()                                                             # a hipped glass skylight
    K.bm_box(sk, (0.0, 3.0, 0.3), (2.4, 1.8, 0.6))
    for s in (-1, 1):
        K.bm_beam(sk, (s * 1.15, 2.15, 0.62), (0.0, 3.0, 1.25), 0.06, 0.06, mi=1)
        K.bm_beam(sk, (s * 1.15, 3.85, 0.62), (0.0, 3.0, 1.25), 0.06, 0.06, mi=1)
    kit.obj("skylight_curb", sk, [coping, steel], col="SOLID", bevel=0.01)
    sg = K.new_bm()
    K.bm_poly_slab(sg, [(-1.15, 2.1, 0.62), (1.15, 2.1, 0.62), (0.0, 3.0, 1.25)], 0.02)
    K.bm_poly_slab(sg, [(1.15, 3.9, 0.62), (-1.15, 3.9, 0.62), (0.0, 3.0, 1.25)], 0.02)
    K.bm_poly_slab(sg, [(-1.15, 3.9, 0.62), (-1.15, 2.1, 0.62), (0.0, 3.0, 1.25)], 0.02)
    K.bm_poly_slab(sg, [(1.15, 2.1, 0.62), (1.15, 3.9, 0.62), (0.0, 3.0, 1.25)], 0.02)
    K.glow_obj(kit, "skylight_glow", sg, kit.mat("c_skylight_lit", "#ffe2b0", 0.2, emit=1.4, emit_color="#ffb870"),
               smooth=False)
    K.plight(kit, "skylight_light", "POINT", (0.0, 3.0, 1.6), "#ffb870", 60.0, radius=0.5, volume=0.4)
    dsh = K.new_bm()                                                            # satellite dish
    K.bm_cyl(dsh, (10.2, -1.5, 0.0), 0.05, 1.2, 8)
    K.bm_ball(dsh, (10.2, -1.75, 1.45), 0.45, 16, 8, scale=(1.0, 0.35, 1.0))
    K.bm_rod(dsh, (10.2, -1.9, 1.45), (10.2, -2.4, 1.35), 0.02, 5)
    kit.obj("satellite_dish", dsh, [kit.mat("c_dish", "#d8d6d0", 0.5, wear=0.4)], col="SOLID")
    # ------------------------------------------------------------------ laundry line, roof garden under a festoon
    kit.rope("laundry_line", [(-5.2, 6.0, 2.0), (-1.0, 7.5, 1.95), (3.0, 8.9, 2.0)], 0.006, K.fgm(kit, "wire"))
    for k, x in enumerate((-4.2, -3.3, -2.2, 0.2, 1.4)):
        u = (x + 5.2) / 8.2
        y = 6.0 + 2.9 * u
        cb = K.new_bm()
        w, h = rng.uniform(0.45, 0.8), rng.uniform(0.5, 0.9)
        K.bm_box(cb, (0.0, 0.0, -h / 2), (w, 0.015, h))
        co = kit.obj("laundry_%d" % k, cb, [kit.mat("c_laundry_%d" % (k % 3), ["#c8c2b0", "#6a8aa8", "#a84a3a"][k % 3],
                                                    0.9, kind="fabric", tile=0.4)], col="DRESSING")
        co.location = (x, y, 1.95 - 0.04)
        co.rotation_euler = (0.0, 0.0, math.atan2(2.9, 8.2))
        co["flap"] = 9.0 + 3 * k
    pb = K.new_bm()
    for x, y in ((-5.2, 6.0), (3.0, 8.9)):
        K.bm_cyl(pb, (x, y, 0.0), 0.05, 2.1, 8)
    kit.obj("laundry_poles", pb, [steel], col="DRESSING")
    gf = K.LF((8.6, -2.6, 0.0), 0.0)                                            # roof-garden corner (south-east)
    gb = K.new_bm()
    gf.box(gb, (0.0, 0.0, 0.72), (1.2, 0.8, 0.05), mi=0)
    for dx in (-0.5, 0.5):
        for dy in (-0.3, 0.3):
            gf.box(gb, (dx, dy, 0.36), (0.05, 0.05, 0.72), mi=1)
    for k, (dx, dy) in enumerate(((-1.2, 0.0), (1.2, 0.2))):
        gf.box(gb, (dx, dy, 0.45), (0.5, 0.5, 0.05), mi=0)
        gf.box(gb, (dx + (0.22 if dx > 0 else -0.22), dy, 0.75), (0.05, 0.5, 0.6), mi=0)
        for ex in (-0.2, 0.2):
            gf.box(gb, (dx + ex, dy, 0.22), (0.04, 0.45, 0.44), mi=1)
    kit.obj("garden_table_chairs", gb, [kit.mat("c_teak", "#7a5a3a", 0.7, kind="wood", rand_tint=0.3), steel],
            col="SOLID", bevel=0.005)
    pot = K.new_bm()
    for k, (x, y) in enumerate(((10.6, -8.8), (11.0, -7.4), (7.0, -8.9), (10.9, 1.0))):
        K.bm_cyl(pot, (x, y, 0.0), 0.32, 0.5, 12, r2=0.38, rand=rng.random())
    kit.obj("planters", pot, [kit.mat("c_terracotta", "#9a4a2e", 0.8, kind="stucco", rand_tint=0.3)], col="DRESSING")
    shr = K.new_bm()
    for k, (x, y) in enumerate(((10.6, -8.8), (11.0, -7.4), (7.0, -8.9), (10.9, 1.0))):
        for j in range(5):
            K.bm_ball(shr, (x + rng.uniform(-0.15, 0.15), y + rng.uniform(-0.15, 0.15), 0.6 + rng.uniform(0, 0.4)),
                      rng.uniform(0.2, 0.32), 8, 6, rand=rng.random())
    kit.obj("planter_shrubs", shr, [kit.mat("c_shrub", "#2a4a24", 0.9, kind="fabric",
                                            palette=["#2a4a24", "#3a5a2a", "#4a5a30"], rand_tint=0.4)],
            col="DRESSING", smooth=True)
    pl = K.new_bm()
    for x, y in ((11.3, -9.3), (11.3, 1.6)):
        K.bm_cyl(pl, (x, y, 0.0), 0.04, 2.7, 8)
    kit.obj("festoon_poles", pl, [steel], col="DRESSING")
    K.string_lights(kit, B, "festoon_garden", (11.3, -9.3, 2.65), (11.3, 1.6, 2.65), sag=0.5, flick=(7,), lights=(4, 12),
                    energy=10.0)
    K.string_lights(kit, B, "festoon_tank", (11.3, 1.6, 2.65), (tx + 1.6, ty - 1.6, 3.4), sag=0.35, lights=(3,),
                    energy=10.0)
    K.railing(kit, "rail_roof_e", [(11.55, -9.5), (11.55, 9.5)], h=1.0, spacing=0.14, post=2.4, z=1.0,
              iron="iron_dark")
    # ------------------------------------------------------------------ the taller brick block to the east
    eb = K.new_bm()
    K.bm_box(eb, (23.0, 0.0, (STREET + 9.0) / 2), (18.0, 28.0, 9.0 - STREET))
    kit.obj("east_block", eb, [brick2], col="SOLID")
    ef = K.LF((14.0, 0.0, 0.0), -90.0)                                         # its west face, toward us
    ewb = K.new_bm()
    facade_windows(kit, K, B, "east_w", ef, 26.0, -8.0, 9.0, rows_h=3.0, cols_w=2.6, lit=0.5, flicker=(17,), tv=(6, 22),
                   bm=ewb, rng=rng)
    ef.box(ewb, (0.0, -0.3, 8.6), (28.4, 0.6, 0.4), mi=1)
    kit.obj("east_facade", ewb, [brick2, trim, glass], col="DRESSING", bevel=0.01)
    fe2 = K.new_bm()                                                            # zig-zag fire escape on it
    for k, z in enumerate((-5.0, -2.0, 1.0, 4.0, 7.0)):
        ef.box(fe2, (6.0, -0.7, z), (5.0, 1.4, 0.06))
        for j in range(26):
            ef.box(fe2, (3.6 + j * 0.19, -1.38, z + 0.5), (0.018, 0.018, 1.0))
        ef.box(fe2, (6.0, -1.38, z + 1.0), (5.0, 0.04, 0.04))
        for xx in (3.5, 8.5):
            ef.box(fe2, (xx, -0.7, z + 0.5), (0.04, 1.4, 0.04))
        if k < 4:
            a, b = (4.0, z), (7.6, z + 3.0)
            if k % 2:
                a, b = (8.0, z), (4.4, z + 3.0)
            ef.beam(fe2, (a[0], -0.7, a[1] + 0.05), (b[0], -0.7, b[1] - 0.05), 0.7, 0.05)
            for j in range(11):
                u = (j + 0.5) / 11
                ef.box(fe2, (a[0] + (b[0] - a[0]) * u, -0.7, a[1] + (b[1] - a[1]) * u), (0.7, 0.22, 0.03))
        ef.beam(fe2, (3.5, -1.4, z), (3.5, -0.05, z - 0.9), 0.05, 0.05)
        ef.beam(fe2, (8.5, -1.4, z), (8.5, -0.05, z - 0.9), 0.05, 0.05)
    kit.obj("fire_escape_e", fe2, [steel], col="DRESSING", bevel=0.004)
    K.plight(kit, "fire_escape_bulb", "POINT", ef.p((6.0, -0.4, 4.0 + 2.2)), "#ffc890", 25.0, radius=0.05, volume=0.6)
    fbb = K.new_bm()
    K.bm_ball(fbb, ef.p((6.0, -0.15, 4.0 + 2.3)), 0.07, 8, 6)
    K.glow_obj(kit, "fire_escape_bulb_glass", fbb, K.fgm(kit, "globe_warm"))
    # its roof: parapet, a second water tank silhouette, a neon "rooftop bar" sign
    ep = K.new_bm()
    K.bm_box(ep, (14.15, 0.0, 9.5), (0.3, 28.0, 1.0))
    K.bm_box(ep, (14.15, 0.0, 10.05), (0.46, 28.2, 0.1), mi=1)
    kit.obj("east_parapet", ep, [brick2, coping], col="SOLID")
    er = K.new_bm()
    K.bm_box(er, (23.0, 0.0, 9.0), (18.0, 28.0, 0.02))
    kit.obj("east_roof", er, [tar], col="DRESSING")
    t2 = K.new_bm()
    K.bm_cyl(t2, (26.0, 8.0, 12.5), 2.0, 3.0, 24)
    K.bm_cyl(t2, (26.0, 8.0, 15.5), 2.1, 1.0, 24, r2=0.05)
    for dx, dy in ((-1.3, -1.3), (1.3, -1.3), (1.3, 1.3), (-1.3, 1.3)):
        K.bm_box(t2, (26.0 + dx, 8.0 + dy, 10.75), (0.2, 0.2, 3.5))
    kit.obj("east_tank", t2, [kit.mats["c_tank_wood"], steel], col="DRESSING")
    # ------------------------------------------------------------------ the lower roof to the west, chimney stacks
    wb = K.new_bm()
    K.bm_box(wb, (-23.0, 0.0, (STREET - 5.0) / 2), (20.0, 26.0, -STREET - 5.0 + 0.0))
    kit.obj("west_block", wb, [brick], col="DRESSING")
    wr = K.new_bm()
    K.bm_box(wr, (-23.0, 0.0, -5.0), (20.0, 26.0, 0.04))
    kit.obj("west_roof", wr, [tar], col="DRESSING")
    ch = K.new_bm()
    for k, (x, y) in enumerate(((-16.0, 4.0), (-20.0, -6.0), (-27.0, 2.0))):
        K.bm_box(ch, (x, y, -5.0 + 1.3), (1.0, 1.6, 2.6), rand=rng.random())
        K.bm_box(ch, (x, y, -5.0 + 2.65), (1.2, 1.8, 0.12), mi=1)
        for j in range(3):
            K.bm_cyl(ch, (x, y - 0.5 + 0.5 * j, -5.0 + 2.7), 0.12, 0.4, 8, mi=1)
    kit.obj("west_chimneys", ch, [brick, coping], col="DRESSING")
    wf = K.LF((-13.0, 0.0, 0.0), 90.0)                                         # its east face windows
    wwb = K.new_bm()
    facade_windows(kit, K, B, "west_e", wf, 24.0, -24.0, -5.5, rows_h=3.2, cols_w=2.6, lit=0.35, flicker=(), tv=(4,),
                   bm=wwb, rng=rng)
    kit.obj("west_facade", wwb, [brick, trim, glass], col="DRESSING", bevel=0.01)
    # ------------------------------------------------------------------ the billboard to the north, neon lettering
    nb = K.new_bm()
    K.bm_box(nb, (-4.0, 26.0, (STREET + 4.0) / 2), (22.0, 20.0, 4.0 - STREET))
    kit.obj("north_block", nb, [brick2], col="DRESSING")
    nr = K.new_bm()
    K.bm_box(nr, (-4.0, 26.0, 4.0), (22.0, 20.0, 0.04))
    kit.obj("north_roof", nr, [tar], col="DRESSING")
    bx, by, bz, bw, bh = -5.0, 18.5, 6.0, 14.0, 5.2
    fr = K.new_bm()                                                             # steel lattice frame and catwalk
    for k in range(5):
        x = bx - bw / 2 + 0.5 + k * (bw - 1.0) / 4
        K.bm_box(fr, (x, by + 0.9, (4.0 + bz + bh) / 2), (0.25, 0.25, bz + bh - 4.0))
        K.bm_rod(fr, (x, by + 0.9, 4.0), (x, by + 2.8, 4.0 + 0.1), 0.06, 6)
        K.bm_rod(fr, (x, by + 2.8, 4.0), (x, by + 0.9, bz + bh * 0.6), 0.05, 6)
        if k < 4:
            K.bm_rod(fr, (x, by + 0.9, 4.2), (x + (bw - 1.0) / 4, by + 0.9, bz), 0.03, 5)
            K.bm_rod(fr, (x + (bw - 1.0) / 4, by + 0.9, 4.2), (x, by + 0.9, bz), 0.03, 5)
    K.bm_box(fr, (bx, by - 0.2, bz - 0.15), (bw + 0.4, 1.0, 0.06))                # catwalk
    for j in range(int(bw / 0.2)):
        K.bm_box(fr, (bx - bw / 2 + 0.1 + j * 0.2, by - 0.68, bz + 0.45), (0.02, 0.02, 0.9))
    K.bm_box(fr, (bx, by - 0.68, bz + 0.9), (bw + 0.4, 0.04, 0.04))
    K.bm_box(fr, (bx, by + 0.35, bz + bh / 2), (bw + 0.3, 0.12, bh + 0.3), mi=1)  # board backing
    kit.obj("billboard_frame", fr, [steel, kit.mat("c_board_back", "#1a1c22", 0.7, kind="painted_wood", wear=0.5)],
            col="DRESSING", bevel=0.004)
    neon_p = kit.mat("c_neon_pink", "#ffd0f0", 0.3, emit=7.0, emit_color="#ff3ab0")
    neon_b = kit.mat("c_neon_blue", "#d0f0ff", 0.3, emit=7.0, emit_color="#3ac8ff")
    neon_f = kit.mat("c_neon_flk", "#fff0c0", 0.3, emit=7.0, emit_color="#ffb02a")
    K.sign_text(kit, "billboard_neon_1", "LUCKY STAR", (bx, by + 0.25, bz + bh * 0.68), 0.0, 1.4, neon_p,
                extrude=0.06, fit=bw - 1.2, flicker_char=6, flicker_mat=kit.mat("c_neon_pink_flk", "#ffd0f0", 0.3, emit=7.0,
                                                                                 emit_color="#ff3ab0"), flicker=0.95)
    K.sign_text(kit, "billboard_neon_2", "HOTEL  ROOMS  24 HRS", (bx, by + 0.25, bz + bh * 0.3), 0.0, 0.7, neon_b,
                extrude=0.05, fit=bw - 2.0)
    star = K.new_bm()
    for k in range(5):
        a0, a1 = math.pi / 2 + 2 * math.pi * k / 5, math.pi / 2 + 2 * math.pi * (k + 2) / 5
        K.bm_rod(star, (bx + bw / 2 - 1.0 + 0.6 * math.cos(a0), by + 0.2, bz + bh - 0.9 + 0.6 * math.sin(a0)),
                 (bx + bw / 2 - 1.0 + 0.6 * math.cos(a1), by + 0.2, bz + bh - 0.9 + 0.6 * math.sin(a1)), 0.04, 6)
    so = K.glow_obj(kit, "billboard_star", star, neon_f)
    so["emit_flicker"], so["phase"] = 0.6, 1.7
    for k, (c, col_) in enumerate((((bx - 3.0, by - 0.6, bz + 0.2), "#ff3ab0"), ((bx + 3.0, by - 0.6, bz + 0.2), "#3ac8ff"))):
        K.plight(kit, "billboard_glow_%d" % k, "AREA", c, col_, 600.0, size=4.0, volume=0.5,
                 rot=_aim(c, (c[0], c[1] - 6.0, c[2] - 3.0)), keep=True)
    lamps = K.new_bm()                                                          # flood lamps on goosenecks
    for k in range(4):
        x = bx - bw / 2 + 1.5 + k * (bw - 3.0) / 3
        K.bm_rod(lamps, (x, by - 0.4, bz), (x, by - 1.6, bz - 0.4), 0.03, 5)
        K.bm_box(lamps, (x, by - 1.65, bz - 0.45), (0.3, 0.2, 0.15))
    kit.obj("billboard_lamps", lamps, [steel], col="DRESSING")
    # ------------------------------------------------------------------ the street below: lamps, parked cars
    st = K.new_bm()
    K.bm_box(st, (0.0, -18.0, STREET - 0.1), (120.0, 16.0, 0.2))
    kit.obj("street", st, [kit.mat("c_city_asphalt", "#1e1e20", 0.6, kind="stone", tile=2.0, grime=0.5)], col="DRESSING")
    kit.wet(kit.mats["c_city_asphalt"], 0.9, 0.7)
    sw = K.new_bm()
    for y in (-11.0, -25.0):
        K.bm_box(sw, (0.0, y, STREET + 0.08), (120.0, 2.6, 0.16))
    kit.obj("sidewalks", sw, [kit.mat("c_sidewalk", "#5a5854", 0.75, kind="tiles", tile=1.2, grime=0.7)], col="DRESSING")
    for k, x in enumerate((-20.0, 0.0, 20.0)):
        KC.pole_light(kit, K, B, "street_lamp_%d" % k, x, -11.8, STREET, h=7.0, energy=500.0, color="#ffa040", yaw=180.0)
    cars = K.new_bm()
    tails = K.new_bm()
    for k, (x, col_) in enumerate(((-14.0, 0), (-6.0, 1), (8.0, 2), (17.0, 0))):
        y = -13.6
        K.bm_box(cars, (x, y, STREET + 0.55), (4.2, 1.8, 0.7), mi=col_, rand=rng.random())
        K.bm_box(cars, (x - 0.3, y, STREET + 1.15), (2.2, 1.6, 0.55), mi=3)
        for wx in (-1.4, 1.3):
            for wy in (-0.9, 0.9):
                K.bm_cyl(cars, (x + wx, y + wy, STREET + 0.33), 0.33, 0.2, 10)
        K.bm_box(tails, (x - 2.11, y, STREET + 0.7), (0.04, 1.4, 0.12))
    kit.obj("parked_cars", cars, [kit.mat("c_car_paint", "#5a1a1a", 0.3, metallic=0.5,
                                          palette=["#5a1a1a", "#1a2a4a", "#c8c4b8", "#2a2a2a"], rand_tint=0.3),
                                  kit.mat("c_car_paint2", "#2a3a2a", 0.3, metallic=0.5),
                                  kit.mat("c_car_paint3", "#b8a060", 0.35, metallic=0.4),
                                  glass], col="DRESSING", bevel=0.05)
    K.glow_obj(kit, "car_tails", tails, kit.mat("c_tail", "#ff6050", 0.3, emit=4.0, emit_color="#ff2010"), smooth=False)
    # ------------------------------------------------------------------ the skyline: a ring of lit towers
    fw = K.new_bm()
    tw_b = K.new_bm()
    win_m = kit.mat("c_tower_win", "#ffe8c0", 0.3, emit=3.0, emit_color="#ffcf8a", emit_rand=0.6,
                    emit_palette=["#ffcf8a", "#fff0d8", "#cfe4ff", "#ffb870"])
    tops = []
    for k in range(44):
        a = 2 * math.pi * k / 44 + rng.uniform(-0.05, 0.05)
        d = rng.uniform(70.0, 190.0)
        if -0.9 < math.sin(a) < -0.2 and math.cos(a) > 0.2:                   # keep the moon side open
            d += 40.0
        x, y = d * math.cos(a), d * math.sin(a)
        h = rng.uniform(20.0, 70.0) + (60.0 if rng.random() < 0.25 else 0.0)
        w = rng.uniform(10.0, 22.0)
        yaw = math.degrees(a) + 90.0
        f = K.LF((x, y, STREET), yaw + 180.0)
        f.box(tw_b, (0.0, 0.0, h / 2), (w, w, h), rand=rng.random())
        if rng.random() < 0.5:
            f.box(tw_b, (0.0, 0.0, h + 3.0), (w * 0.6, w * 0.6, 6.0), rand=rng.random())
        tops.append((x, y, STREET + h + (6.0 if rng.random() < 0.5 else 0.0)))
        nwin = int(w * h / 18)
        for j in range(nwin):
            if rng.random() < 0.55:
                continue
            wx = rng.uniform(-w / 2 + 0.8, w / 2 - 0.8)
            wz = rng.uniform(2.0, h - 1.5)
            wz = round(wz / 3.4) * 3.4 + 1.4
            wx = round(wx / 2.2) * 2.2
            f.box(fw, (wx, -w / 2 - 0.05, wz), (1.4, 0.1, 1.5), rand=rng.random())
    kit.obj("skyline_towers", tw_b, [kit.mat("c_tower", "#14171c", 0.8, palette=["#14171c", "#1a1d22", "#111418"],
                                             rand_tint=0.4)], col="DRESSING")
    K.glow_obj(kit, "skyline_windows", fw, win_m, smooth=False)
    tops.sort(key=lambda p: -p[2])
    for k, p in enumerate(tops[:5]):
        ab = K.new_bm()
        K.bm_ball(ab, (p[0], p[1], p[2] + 1.0), 0.6, 8, 6)
        ao = K.glow_obj(kit, "tower_beacon_%d" % k, ab, kit.mat("c_tower_beacon_%d" % k, "#ff6a5a", 0.3, emit=30.0,
                                                                  emit_color="#ff2a1a"))
        ao["blink"], ao["phase"] = 2.0 + 0.3 * k, 0.7 * k
    sp = K.new_bm()                                                             # a slim spire on the tallest
    p = tops[0]
    K.bm_cyl(sp, (p[0], p[1], p[2]), 0.6, 16.0, 8, r2=0.05)
    kit.obj("tower_spire", sp, [steel], col="DRESSING")
    # ------------------------------------------------------------------ haze, sky
    for k, (c, s, dn) in enumerate((((0.0, 0.0, STREET + 4.0), (90.0, 90.0, 10.0), 0.05),
                                    ((0.0, 0.0, 8.0), (300.0, 300.0, 30.0), 0.012))):
        K.fog_bank(kit, "city_haze_%d" % k, c, s, density=dn, drift=2.0)
    KC.night_sky(kit, K, (0.0, 0.0, 2.0), az=200.0, el=24.0, dist=160.0, stars=500, clouds=12, moon_r=5.0,
                 moon_light=0.18, cloud_col="#1a1a26", rim="#b8b0d8")
    B.flush()
    # ------------------------------------------------------------------ anchors
    kit.spawn("roof_center", (-1.0, -3.0, 0.0), 30.0)
    kit.spawn("bulkhead_door", (-6.0, 2.8, 0.0), 10.0)
    kit.spawn("tank_watch", (4.0, -6.4, 0.0), 10.0)
    kit.spawn("garden", (7.2, -1.2, 0.0), 40.0)
    kit.spawn("skylight", (-1.8, 1.0, 0.0), 45.0)
    moth = (TANK[0], TANK[1], LID + 1.6)
    kit.waypoint("crane_establish", (16.0, -27.0, 15.0), (5.5, 5.0, 8.0), 24)
    kit.waypoint("roof_glide", (-6.0, -8.6, 1.7), (3.5, 2.0, 4.5), 26)
    kit.waypoint("ots_roof", (2.2, -8.4, 1.3), moth, 28)
    kit.waypoint("low_roof", (-3.0, -9.2, 0.3), moth, 20)
    kit.waypoint("reveal_east_roof", (15.0, -9.5, 11.3), moth, 26)
    kit.waypoint("skyline_wide", (-10.0, -8.4, 3.0), (30.0, 70.0, 22.0), 22)
    K.audit(kit, [("perch zone", (TANK[0] - 1.2, TANK[1] - 1.5, LID + 0.15), (TANK[0] + 1.2, TANK[1] + 1.5, LID + 4.0),
                   "SOLID")],
            sights=[("ots -> moth", kit.waypoints["ots_roof"]["pos"], moth),
                    ("low -> moth", kit.waypoints["low_roof"]["pos"], moth),
                    ("east roof -> moth", kit.waypoints["reveal_east_roof"]["pos"], moth)])
    return {"name": "Downtown tar rooftops at night, water tower and neon, the lit city all round",
            "recommended_lighting": "moonlit_night"}
