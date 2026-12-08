"""barn_cornfield: a farm at the last of dusk under a rising harvest moon. A rutted dirt lane runs south between
two fields of late-season corn (thousands of instanced plants from 8 hand-built variants: arching, folding,
drying leaves, tassels, husked ears) to the farmyard: a red gambrel barn of individual battens with white-trim X
doors on a rail, an open hayloft door with hay and a lantern inside and the hay hook beam above, a cupola with a
turning weathervane; a stave silo with steel hoops, a caged ladder and a blinking beacon; a windmill pump whose
wheel turns over a wooden stock tank; a two-storey farmhouse with a porch (turned balusters, a lit porch lamp,
a TV flickering in a window), a picket-fenced yard with washing flapping on the line; an old tractor with one
headlight, round and square hay bales, pumpkins, a cart; telegraph poles with sagging wires to the house, a cold
mercury-vapour yard light that stutters. A mown clearing in the east field holds the scarecrow's post.
Cameras look south, into the afterglow, over the corn to the farm."""
from __future__ import annotations

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_a as KA  # noqa: E402
from mathutils import Vector  # noqa: E402

D2R = math.pi / 180.0
CLEAR_C, CLEAR_R = (7.0, 6.0), 5.4


def _in_clear(x, y):
    if (x - CLEAR_C[0]) ** 2 + (y - CLEAR_C[1]) ** 2 < CLEAR_R ** 2:
        return True
    return 2.0 < x < 7.5 and 4.5 < y < 12.5          # the trampled way in from the lane


def _mats(kit, K):
    M = {}
    M["red"] = kit.mat("bc_barn_red", "#8a2a20", 0.8, kind="painted_wood", tile=0.9, bump=0.4, wear=0.55,
                       rand_tint=0.25, palette=["#8a2a20", "#7a2520", "#983226"], under_color="#4a3a2c")
    M["white"] = kit.mat("bc_trim_white", "#d9d2c0", 0.7, kind="painted_wood", tile=0.8, bump=0.3, wear=0.5,
                         rand_tint=0.2, under_color="#5a4a38")
    M["roof"] = kit.mat("bc_roof_tin", "#5d5a55", 0.55, kind="corrugated", tile=0.6, bump=0.5, metallic=0.6,
                        wear=0.6, rand_tint=0.2, under_color="#6a3a1e")
    M["wood"] = kit.mat("bc_old_wood", "#6a5640", 0.85, kind="wood", tile=0.8, bump=0.5, rand_tint=0.3)
    M["dark"] = kit.mat("bc_interior", "#1a1410", 0.95)
    M["hay"] = kit.mat("bc_hay", "#b8964a", 0.9, kind="wood", tile=3.0, bump=0.7, rand_tint=0.35,
                       palette=["#b8964a", "#a08040", "#c8a85a", "#8a7444"])
    M["conc"] = kit.mat("bc_silo_stave", "#8d877b", 0.85, kind="stone", tile=1.4, bump=0.4, streaks=0.7,
                        streak_period=4.0, rand_tint=0.15, moss=0.3, moss_z=0.0, moss_band=1.2)
    M["steel"] = kit.mat("bc_galv", "#8b9093", 0.4, kind="rust", tile=0.8, metallic=0.7, wear=0.45)
    M["iron"] = K.fgm(kit, "iron_dark")
    M["siding"] = kit.mat("bc_house_siding", "#c9c2ae", 0.75, kind="siding", tile=1.0, bump=0.35, streaks=0.6,
                          streak_period=3.0, rand_tint=0.1)
    M["shingle"] = kit.mat("bc_shingle", "#3b3633", 0.8, kind="stone", tile=2.5, bump=0.5, rand_tint=0.2, moss=0.3,
                           moss_top=0.4)
    M["brick"] = kit.mat("bc_brick", "#6e3a2c", 0.85, kind="brick", tile=1.0, bump=0.4, rand_tint=0.2)
    M["trim"] = K.fgm(kit, "trim")
    M["glass_dark"] = K.fgm(kit, "glass_dark")
    M["lane"] = kit.wet(KA.ground_material(kit, "bc_lane", "#3a2e22", "#4f4030", "#5f5040", 0.85, 0.5, 0.5,
                                           speck="#6a6050"), 0.5, 0.5, 0.4)
    M["yard"] = kit.wet(KA.ground_material(kit, "bc_yard", "#3f3a32", "#55504a", "#6a645a", 0.85, 0.6, 0.45,
                                           speck="#8a847a"), 0.45, 0.4, 0.4)
    M["field"] = KA.ground_material(kit, "bc_field", "#22251a", "#33331f", "#46402c", 0.9, 0.3, 0.6, speck="#4a3f2c",
                                    tufts=0.5)
    M["grass"] = KA.ground_material(kit, "bc_mown", "#3a3a22", "#55502e", "#6e6238", 0.9, 0.7, 0.6, speck="#8a7a48",
                                    tufts=1.0)
    M["pumpkin"] = kit.mat("bc_pumpkin", "#c8641c", 0.5, kind="stone", tile=6.0, bump=0.3, rand_tint=0.3,
                           palette=["#c8641c", "#d8782a", "#b05818", "#d8b060"])
    M["rubber"] = kit.mat("bc_rubber", "#141414", 0.85, kind="stone", tile=8.0, bump=0.5)
    M["tractor"] = kit.mat("bc_tractor", "#2f6a34", 0.45, kind="rust", tile=1.2, metallic=0.3, wear=0.6)
    M["linen"] = kit.mat("bc_linen", "#d8d4c8", 0.8, kind="painted_wood", tile=0.5, bump=0.1, rand_tint=0.3,
                         palette=["#d8d4c8", "#b8c4d0", "#d0b8a8"])
    return M


# ------------------------------------------------------------------------------------------------ the barn
def barn(kit, K, B, M, rng, ox=-4.0, oy=-24.0):
    """Gambrel barn facing +y (built in a yaw-180 frame: local -y is world +y). Width 13, depth 16."""
    f = K.LF((ox, oy, 0.0), 180.0)
    W, D, Hw = 13.0, 16.0, 5.4
    hw = W / 2
    # gambrel profile (local x, z) from eave to ridge
    prof = [(-hw, Hw), (-hw + 2.0, Hw + 3.0), (0.0, Hw + 4.6), (hw - 2.0, Hw + 3.0), (hw, Hw)]
    bm = K.new_bm()
    f.box(bm, (0, D / 2, 0.25), (W + 0.3, D + 0.3, 0.5), mi=3)                           # fieldstone footing
    pts = [(-hw, D - 0.25, 0.5)] + [(x, D - 0.25, z) for x, z in prof] + [(hw, D - 0.25, 0.5)]
    f.slab(bm, pts, 0.25)                                                                # back gable wall
    pts = [(-hw, 0.0, 4.4)] + [(x, 0.0, z) for x, z in prof] + [(hw, 0.0, 4.4)]
    f.slab(bm, pts[::-1], 0.25)                                                          # front gable above the doors
    f.box(bm, (-hw / 2, 0.125, 2.45), (hw, 0.25, 3.9))                                   # front wall, door opening
    f.box(bm, ((1.6 + hw) / 2, 0.125, 2.45), (hw - 1.6, 0.25, 3.9))                      # at local x 0..1.6
    f.box(bm, (0, D / 2, 0.52), (W - 0.4, D - 0.4, 0.04), mi=2)                          # dark floor
    f.box(bm, (-hw + 0.12, D / 2, Hw / 2 + 0.25), (0.25, D, Hw - 0.5))
    f.box(bm, (hw - 0.12, D / 2, Hw / 2 + 0.25), (0.25, D, Hw - 0.5))
    ob = kit.obj("barn_core", bm, [M["red"], M["white"], M["dark"], M["conc"]], bevel=0.01)
    # battens: individual boards over the core (front gable + sides), each rand tinted
    bb = B.bm("barn_battens", [M["red"]], col="DRESSING")
    x = -hw
    while x < hw - 0.01:
        ztop = Hw
        for (xa, za), (xb, zb) in zip(prof[:-1], prof[1:]):
            if xa <= x + 0.1 <= xb:
                ztop = za + (zb - za) * (x + 0.1 - xa) / (xb - xa)
        if not (-2.4 < x < 2.4 and True):
            f.box(bb, (x + 0.1, -0.03, 0.5 + (ztop - 0.5) / 2), (0.05, 0.04, ztop - 0.5), rand=rng.random())
        else:
            if ztop > 4.6:
                f.box(bb, (x + 0.1, -0.03, 4.6 + (ztop - 4.6) / 2), (0.05, 0.04, ztop - 4.6), rand=rng.random())
        x += 0.32
    for sx in (-1, 1):
        y = 0.2
        while y < D - 0.2:
            f.box(bb, (sx * (hw + 0.02), y, 0.5 + (Hw - 0.5) / 2), (0.04, 0.05, Hw - 0.5), rand=rng.random())
            y += 0.32
    # front: big sliding doors with white X trim, rail and hood; hayloft door open above
    db = K.new_bm()
    for k, sx in enumerate((-1, 1)):
        off = 1.6 if sx > 0 else 0.0                                                     # right door slid open
        cx = sx * 1.2 + sx * off
        f.box(db, (cx, -0.12, 2.45), (2.4, 0.08, 3.9), mi=0)
        for dz in (0.55, 2.45, 4.35):
            f.box(db, (cx, -0.18, dz), (2.4, 0.06, 0.16), mi=1)
        for xx in (cx - 1.12, cx + 1.12):
            f.box(db, (xx, -0.18, 2.45), (0.16, 0.06, 3.9), mi=1)
        for zc in (1.5, 3.4):
            for a in (1, -1):
                L = math.hypot(2.1, 1.75)
                f.beam(db, (cx - 1.05, -0.2, zc - a * 0.87), (cx + 1.05, -0.2, zc + a * 0.87), 0.13, 0.05, mi=1)
        for xx in (cx - 0.9, cx + 0.9):                                                  # rollers
            f.rod(db, (xx, -0.25, 4.55), (xx, -0.12, 4.55), 0.07, 10, mi=2)
    f.box(db, (0, -0.28, 4.62), (6.4, 0.1, 0.08), mi=2)                                  # rail
    f.box(db, (0, -0.4, 4.86), (6.6, 0.55, 0.08), mi=1)                                  # rail hood
    kit.obj("barn_doors", db, [M["red"], M["white"], M["iron"]], col="DRESSING", bevel=0.006)
    ib = K.new_bm()                                                                      # dark interior + doorway
    f.box(ib, (0.8, 3.2, 2.4), (3.0, 0.1, 3.8))
    f.box(ib, (-0.6, 1.6, 2.4), (0.1, 3.0, 3.8))
    f.box(ib, (2.2, 1.6, 2.4), (0.1, 3.0, 3.8))
    f.box(ib, (0.8, 1.6, 4.35), (3.0, 3.0, 0.1))
    kit.obj("barn_door_gap", ib, [M["dark"]], col="DRESSING")
    gb = K.new_bm()
    f.box(gb, (0.8, 3.1, 1.6), (1.0, 0.04, 2.2))
    K.glow_obj(kit, "barn_inside_glow", gb, KA.emit_mat(kit, "barn_inside", "#ffb060", 1.6, "#ff9a40"), smooth=False)
    K.plight(kit, "barn_work_lamp", "POINT", f.p((0.8, 1.8, 3.4)), "#ffb060", 60.0, radius=0.2, volume=0.6, keep=True)
    hb = K.new_bm()                                                                      # hayloft opening, hay, door
    f.box(hb, (0, 0.05, 7.1), (2.2, 0.1, 1.9), mi=0)
    for sx in (-1, 1):
        f.box(hb, (sx * 1.15, -0.06, 7.1), (0.14, 0.1, 2.1), mi=1)
    f.box(hb, (0, -0.06, 8.12), (2.5, 0.1, 0.14), mi=1)
    f.box(hb, (0, -0.06, 6.08), (2.5, 0.1, 0.14), mi=1)
    kit.obj("hayloft_frame", hb, [M["dark"], M["white"]], col="DRESSING", bevel=0.005)
    hay = B.bm("barn_hay", [M["hay"]], col="DRESSING")
    for k in range(14):
        f.box(hay, (rng.uniform(-0.8, 0.8), rng.uniform(0.3, 1.2), 6.25 + 0.4 * (k % 3) + rng.uniform(0, 0.1)),
              (0.9, 0.45, 0.38), rz=rng.uniform(-0.2, 0.2), rand=rng.random())
    for k in range(40):                                                                   # loose hay hanging out
        p = f.p((rng.uniform(-0.9, 0.9), rng.uniform(-0.1, 0.1), 6.15))
        K.bm_rod(hay, p, (p[0] + rng.uniform(-0.1, 0.1), p[1] + rng.uniform(0.05, 0.25), p[2] - rng.uniform(0.1, 0.35)),
                 0.006, 3, rand=rng.random())
    hinge = f.p((-1.12, -0.12, 7.1))                                                     # hayloft door swung open
    door = K.new_bm()
    K.bm_box(door, (0.0, 1.0, 0.0), (0.06, 2.0, 1.9))
    for k in range(6):
        K.bm_box(door, (-0.045, 0.17 + 0.33 * k, 0.0), (0.03, 0.06, 1.9), mi=0, rand=rng.random())
    K.bm_box(door, (-0.07, 1.0, 0.75), (0.03, 2.0, 0.12), mi=1)
    K.bm_box(door, (-0.07, 1.0, -0.75), (0.03, 2.0, 0.12), mi=1)
    dob = kit.obj("hayloft_door", door, [M["red"], M["white"]], col="DRESSING", bevel=0.004)
    dob.location = hinge
    dob.rotation_euler = (0.0, 0.0, 0.25)
    dob["sway"] = 0.0
    beam = K.new_bm()                                                                    # hay hook beam + pulley
    f.beam(beam, (0, -0.1, 8.6), (0, -1.5, 8.6), 0.18, 0.2)
    f.rod(beam, (0, -1.35, 8.48), (0, -1.35, 8.2), 0.012, 6)
    pul = f.p((0, -1.35, 8.1))
    K.bm_rod(beam, (pul[0] - 0.05, pul[1], pul[2]), (pul[0] + 0.05, pul[1], pul[2]), 0.11, 14)
    kit.obj("hay_beam", beam, [M["wood"]], col="DRESSING", bevel=0.01)
    hook = K.new_bm()
    K.bm_rod(hook, (0, 0, 0), (0, 0, -1.6), 0.008, 5)
    K.bm_rod(hook, (0, 0, -1.6), (0.06, 0, -1.75), 0.02, 6)
    K.bm_rod(hook, (0.06, 0, -1.75), (0.0, 0, -1.9), 0.02, 6)
    K.bm_rod(hook, (0.0, 0, -1.9), (-0.06, 0, -1.8), 0.02, 6)
    ho = kit.obj("hay_hook", hook, [M["iron"]], col="DRESSING")
    ho.location = pul
    ho["sway"] = 6.0
    lan = KA.candle_lantern(kit, B, "hayloft_lantern", *f.p((0.5, 0.4, 6.9)), energy=10.0)
    K.plight(kit, "hayloft_glow", "POINT", f.p((0.2, 0.6, 7.2)), "#ffb060", 45.0, radius=0.3, volume=0.6, keep=True)
    # roof: two slopes per side as thick tin slabs, ridge cap, overhang at the gable with fascia
    rb = K.new_bm()
    for (xa, za), (xb, zb) in zip(prof[:-1], prof[1:]):
        f.slab(rb, [(xa, -0.5, za), (xb, -0.5, zb), (xb, D + 0.4, zb), (xa, D + 0.4, za)][::-1], 0.08)
    f.box(rb, (0, D / 2 - 0.05, Hw + 4.65), (0.35, D + 0.9, 0.12), mi=1)
    kit.obj("barn_roof", rb, [M["roof"], M["steel"]], col="DRESSING", bevel=0.005)
    fb = K.new_bm()
    for (xa, za), (xb, zb) in zip(prof[:-1], prof[1:]):
        f.beam(fb, (xa, -0.55, za + 0.05), (xb, -0.55, zb + 0.05), 0.08, 0.22)
    kit.obj("barn_fascia", fb, [M["white"]], col="DRESSING", bevel=0.005)
    gb = K.new_bm()
    for sx in (-1, 1):
        KA.gutter_run(gb, f.p((sx * (hw + 0.2), -0.5, Hw - 0.05)), f.p((sx * (hw + 0.2), D + 0.4, Hw - 0.05)))
        KA.downpipe_run(gb, f.p((sx * (hw + 0.2), -0.3, Hw - 0.1)), 0.1, (0.0, 1.0 if sx else 0, 0.0))
    kit.obj("barn_gutters", gb, [M["steel"]], col="DRESSING")
    # side windows (4-light, white frames, a couple broken / lit)
    wb = K.new_bm()
    for sx in (-1, 1):
        for k, y in enumerate((3.5, 8.0, 12.5)):
            for dz in (0.0,):
                f.box(wb, (sx * (hw + 0.04), y, 2.6), (0.08, 1.1, 1.0), mi=1)
                f.box(wb, (sx * (hw + 0.08), y, 2.6), (0.04, 0.08, 1.0), mi=0)
                f.box(wb, (sx * (hw + 0.08), y, 2.6), (0.04, 1.1, 0.08), mi=0)
                f.box(wb, (sx * (hw + 0.1), y, 2.05), (0.12, 1.3, 0.08), mi=0)
    kit.obj("barn_windows", wb, [M["white"], M["glass_dark"]], col="DRESSING", bevel=0.004)
    # cupola with louvres, a little roof and the weathervane (rooster)
    cb = K.new_bm()
    cz = Hw + 4.65
    f.box(cb, (0, D / 2, cz + 0.6), (1.4, 1.4, 1.2), mi=0)
    for k in range(5):
        for sy in (-1, 1):
            f.box(cb, (0, D / 2 + sy * 0.72, cz + 0.3 + 0.18 * k), (1.1, 0.06, 0.05), mi=1)
    f.slab(cb, [(-0.95, D / 2 - 0.95, cz + 1.2), (0.95, D / 2 - 0.95, cz + 1.2), (0.0, D / 2, cz + 1.9)][::-1], 0.06)
    f.slab(cb, [(0.95, D / 2 + 0.95, cz + 1.2), (-0.95, D / 2 + 0.95, cz + 1.2), (0.0, D / 2, cz + 1.9)][::-1], 0.06)
    f.slab(cb, [(-0.95, D / 2 + 0.95, cz + 1.2), (-0.95, D / 2 - 0.95, cz + 1.2), (0.0, D / 2, cz + 1.9)][::-1], 0.06)
    f.slab(cb, [(0.95, D / 2 - 0.95, cz + 1.2), (0.95, D / 2 + 0.95, cz + 1.2), (0.0, D / 2, cz + 1.9)][::-1], 0.06)
    f.rod(cb, (0, D / 2, cz + 1.9), (0, D / 2, cz + 2.9), 0.02, 6, mi=2)
    for a in range(4):
        aa = a * math.pi / 2
        f.rod(cb, (0, D / 2, cz + 2.3), (0.35 * math.cos(aa), D / 2 + 0.35 * math.sin(aa), cz + 2.3), 0.01, 4, mi=2)
    kit.obj("barn_cupola", cb, [M["white"], M["red"], M["iron"]], col="DRESSING", bevel=0.005)
    vb = K.new_bm()
    K.bm_poly_slab(vb, [(-0.35, -0.02, 0.0), (0.25, -0.02, 0.0), (0.35, -0.02, 0.18), (0.18, -0.02, 0.3),
                        (0.1, -0.02, 0.18), (-0.15, -0.02, 0.1), (-0.3, -0.02, 0.32), (-0.42, -0.02, 0.14)], 0.02)
    K.bm_rod(vb, (-0.6, 0, -0.04), (0.6, 0, -0.04), 0.012, 5)
    K.bm_rod(vb, (0.6, 0, -0.04), (0.5, 0, 0.02), 0.01, 4)
    K.bm_rod(vb, (0.6, 0, -0.04), (0.5, 0, -0.1), 0.01, 4)
    vane = kit.obj("barn_weathervane", vb, [M["iron"]], col="DRESSING")
    vane.location = f.p((0, D / 2, cz + 2.95))
    vane["spin"] = 0.04
    # gooseneck barn light over the doors (warm), stone ramp
    gl = K.new_bm()
    f.rod(gl, (0, -0.3, 5.0), (0, -0.8, 5.25), 0.025, 6)
    f.rod(gl, (0, -0.8, 5.25), (0, -1.0, 5.05), 0.025, 6)
    K.bm_cyl(gl, f.p((0, -1.0, 4.82)), 0.32, 0.22, 20, r2=0.08)
    kit.obj("barn_gooseneck", gl, [M["steel"]], col="DRESSING")
    bulb = K.new_bm()
    K.bm_ball(bulb, f.p((0, -1.0, 4.84)), 0.07, 10, 7)
    K.glow_obj(kit, "barn_gooseneck_bulb", bulb, K.fgm(kit, "globe_warm"))
    K.plight(kit, "barn_gooseneck_light", "SPOT", f.p((0, -1.0, 4.75)), "#ffb46a", 260.0, radius=0.1, volume=0.8,
             keep=True, rot=(0.0, 0.0, 0.0), spot=(110.0, 0.5))
    rmp = K.new_bm()
    f.slab(rmp, [(-3.0, 0.0, 0.5), (3.0, 0.0, 0.5), (3.0, -1.6, 0.02), (-3.0, -1.6, 0.02)][::-1], 0.3)
    kit.obj("barn_ramp", rmp, [M["conc"]], col="WALK")
    return ob


def silo(kit, K, M, rng, x, y, r=2.7, h=14.5):
    bm = K.new_bm()
    K.bm_cyl(bm, (x, y, 0.0), r, h, 32)
    K.bm_ball(bm, (x, y, h), r * 1.02, 32, 10, scale=(1.0, 1.0, 0.45))
    ob = kit.obj("silo", bm, [M["conc"]], bevel=0.0)
    hb = K.new_bm()
    for k in range(int(h / 0.75)):
        K.bm_cyl(hb, (x, y, 0.6 + k * 0.75), r + 0.025, 0.05, 32, rand=rng.random())
    K.bm_box(hb, (x, y + r + 0.35, h / 2), (0.7, 0.7, h), mi=1)                       # chute
    for k in range(int(h / 0.3)):                                                      # ladder + cage
        K.bm_rod(hb, (x - 0.22, y + r + 0.75, 0.4 + k * 0.3), (x + 0.22, y + r + 0.75, 0.4 + k * 0.3), 0.012, 4)
    for xx in (-0.22, 0.22):
        K.bm_rod(hb, (x + xx, y + r + 0.75, 0.3), (x + xx, y + r + 0.75, h + 0.6), 0.02, 5)
    for k in range(int((h - 2.5) / 0.9)):
        z = 2.5 + k * 0.9
        for a in range(9):
            a0, a1 = math.pi * a / 8, math.pi * (a + 1) / 8
            K.bm_rod(hb, (x + 0.42 * math.cos(a0), y + r + 0.95 + 0.42 * math.sin(a0) * 0.9, z),
                     (x + 0.42 * math.cos(a1), y + r + 0.95 + 0.42 * math.sin(a1) * 0.9, z), 0.012, 4)
    for xx in (-0.4, 0.0, 0.4):
        K.bm_rod(hb, (x + xx, y + r + 0.95 + (0.38 if xx == 0 else 0.0), 2.5), (x + xx, y + r + 0.95 + (0.38 if xx == 0 else 0.0), h),
                 0.012, 4)
    kit.obj("silo_hoops", hb, [M["steel"], M["conc"]], col="DRESSING")
    rb = K.new_bm()
    K.bm_ball(rb, (x, y, h + r * 0.45 + 0.15), 0.18, 10, 7)
    ob2 = K.glow_obj(kit, "silo_beacon", rb, KA.flick_mat(kit, "silo_beacon", "#ff6a50", 16.0, "#ff2a1a"))
    ob2["blink"] = 2.2
    lt = K.plight(kit, "silo_beacon_light", "POINT", (x, y, h + r * 0.45 + 0.4), "#ff3020", 40.0, radius=0.1,
                  volume=0.6, keep=True)
    lt["blink"] = 2.2
    return ob


def windmill(kit, K, M, rng, x, y, h=10.0, face_yaw=40.0):
    """Lattice-steel windmill pump: 4 splayed legs, cross bracing per panel, platform, a turning wheel of 18
    sheet blades on spokes, the tail vane, the pump rod; a wooden stock tank beside it."""
    bm = K.new_bm()
    legs = []
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        b0 = (x + 1.6 * math.cos(a), y + 1.6 * math.sin(a), 0.0)
        t0 = (x + 0.3 * math.cos(a), y + 0.3 * math.sin(a), h)
        legs.append((b0, t0))
        K.bm_rod(bm, b0, t0, 0.05, 6)
    nP = 5
    for i in range(nP):
        za, zb = h * i / nP, h * (i + 1) / nP
        for k in range(4):
            (a0, a1), (b0, b1) = legs[k], legs[(k + 1) % 4]

            def at(l, z):
                u = z / h
                return tuple(l[0][j] + (l[1][j] - l[0][j]) * u for j in range(3))
            K.bm_rod(bm, at(legs[k], za), at(legs[(k + 1) % 4], zb), 0.015, 4)
            K.bm_rod(bm, at(legs[(k + 1) % 4], za), at(legs[k], zb), 0.015, 4)
            K.bm_rod(bm, at(legs[k], zb), at(legs[(k + 1) % 4], zb), 0.025, 4)
    K.bm_box(bm, (x, y, h - 0.6), (1.3, 1.3, 0.06))
    K.bm_rod(bm, (x, y, 0.0), (x, y, h + 0.5), 0.02, 5)
    K.bm_cyl(bm, (x, y, h), 0.18, 0.55, 10)
    ob = kit.obj("windmill_tower", bm, [M["steel"]], col="DRESSING")
    fx, fy = -math.sin(face_yaw * D2R), math.cos(face_yaw * D2R)
    hub = (x + fx * 0.55, y + fy * 0.55, h + 0.45)
    wb = K.new_bm()
    n = 18
    for k in range(n):                                                                 # wheel built in local YZ
        a = 2 * math.pi * k / n
        c, s = math.cos(a), math.sin(a)
        K.bm_rod(wb, (0, 0, 0), (0, 1.55 * c, 1.55 * s), 0.012, 4)
        K.bm_poly_slab(wb, [(0.0, 0.7 * c - 0.1 * s, 0.7 * s + 0.1 * c), (0.0, 1.6 * c - 0.2 * s, 1.6 * s + 0.2 * c),
                            (0.0, 1.6 * c + 0.12 * s, 1.6 * s - 0.12 * c), (0.0, 0.7 * c + 0.06 * s, 0.7 * s - 0.06 * c)],
                        0.012, mi=1, rand=rng.random())
    for rr in (0.7, 1.15, 1.6):
        for k in range(36):
            a0, a1 = 2 * math.pi * k / 36, 2 * math.pi * (k + 1) / 36
            K.bm_rod(wb, (0, rr * math.cos(a0), rr * math.sin(a0)), (0, rr * math.cos(a1), rr * math.sin(a1)), 0.012, 4)
    K.bm_rod(wb, (-0.15, 0, 0), (0.15, 0, 0), 0.12, 10)
    wh = kit.obj("windmill_wheel", wb, [M["steel"], kit.mat("bc_blade", "#b8b4a8", 0.5, kind="rust", tile=0.8,
                                                             metallic=0.5, wear=0.6, rand_tint=0.3)],
                 col="DRESSING")
    wh.location = hub
    wh.rotation_euler = (0.0, 0.0, (face_yaw + 90.0) * D2R)
    wh["wheel"] = 0.35
    tb = K.new_bm()
    tx, ty = x - fx * 0.4, y - fy * 0.4
    K.bm_rod(tb, (x, y, h + 0.45), (x - fx * 2.4, y - fy * 2.4, h + 0.55), 0.03, 6)
    K.bm_poly_slab(tb, [(x - fx * 1.6 - fy * 0.01, y - fy * 1.6 + fx * 0.01, h + 0.1),
                        (x - fx * 2.8, y - fy * 2.8, h + 0.2), (x - fx * 2.8, y - fy * 2.8, h + 1.3),
                        (x - fx * 1.6, y - fy * 1.6, h + 0.95)], 0.02)
    kit.obj("windmill_tail", tb, [M["steel"]], col="DRESSING")
    sb = K.new_bm()                                                                    # stock tank
    K.bm_cyl(sb, (x + 2.8, y - 0.8, 0.0), 1.5, 0.75, 28)
    K.bm_cyl(sb, (x + 2.8, y - 0.8, 0.68), 1.53, 0.05, 28, mi=1)
    K.bm_cyl(sb, (x + 2.8, y - 0.8, 0.25), 1.53, 0.05, 28, mi=1)
    K.bm_rod(sb, (x + 0.15, y, 1.2), (x + 1.6, y - 0.5, 1.05), 0.04, 6, mi=1)
    kit.obj("stock_tank", sb, [M["wood"], M["steel"]], bevel=0.01)
    wt = K.new_bm()
    K.bm_cyl(wt, (x + 2.8, y - 0.8, 0.62), 1.44, 0.02, 28)
    kit.obj("stock_tank_water", wt, [kit.mat("bc_tank_water", "#0c1418", 0.03, metallic=0.0)], col="DRESSING")
    return wh


def farmhouse(kit, K, M, rng, x0=-33.0, y_front=-19.0):
    """Two-storey farmhouse built facing -y (KA.turned flips it to face +y): clapboard, gable roof, chimney,
    sash windows with shutters (one TV), a full-width porch with turned posts, a railing of individual
    balusters, steps and a porch lamp."""
    W, D, H = 11.0, 8.0, 6.2

    def build(B):
        bm = K.new_bm()
        xc = x0 + W / 2
        K.bm_box(bm, (xc, D / 2, 0.3), (W + 0.2, D + 0.2, 0.6), mi=3)
        K.bm_box(bm, (xc, D / 2, 0.6 + H / 2), (W, D, H))
        K.bm_poly_slab(bm, [(x0 + W, -0.05, 0.6 + H), (x0 + W, D + 0.05, 0.6 + H), (x0 + W, D / 2, 0.6 + H + 3.2)], W)
        for xx in (x0 + 0.08, x0 + W - 0.08):
            K.bm_box(bm, (xx, -0.04, 0.6 + H / 2), (0.16, 0.08, H), mi=1)
        K.gutter(bm, x0 - 0.3, x0 + W + 0.3, -0.45, 0.55 + H, 1)
        K.downpipe(bm, x0 + W - 0.2, -0.45, 0.0, 0.55 + H, 1)
        for k, xx in enumerate((x0 + 1.6, x0 + 4.0, x0 + 7.0, x0 + 9.4)):
            st = ("warm", "dark", "warm", "blinds")[k]
            K.window(kit, B, bm, xx, 0.0, 4.6, w=1.0, h=1.5, style=st, shutters="open" if k != 1 else "hanging",
                     tag="fh_up_%d" % k)
        for k, xx in enumerate((x0 + 1.8, x0 + 8.6)):
            K.window(kit, B, bm, xx, 0.0, 2.0, w=1.1, h=1.5, style=("flicker" if k == 1 else "warm"),
                     shutters="open", tag="fh_dn_%d" % k)
        K.bm_box(bm, (x0 + 5.3, -0.03, 1.75), (1.1, 0.06, 2.3), mi=2)
        ob = kit.obj("farmhouse", bm, [M["siding"], M["white"], kit.mat("bc_door", "#3a4a3a", 0.5,
                                                                       kind="painted_wood", tile=0.6, wear=0.5),
                                       M["brick"]], bevel=0.01)
        rb = K.new_bm()
        rh = 3.2
        L = math.hypot(D / 2 + 0.6, rh + 0.3)
        for sy in (0, 1):
            ya, yb = (-0.6, D / 2) if sy == 0 else (D + 0.6, D / 2)
            K.bm_poly_slab(rb, [(x0 - 0.4, ya, 0.6 + H - 0.3), (x0 + W + 0.4, ya, 0.6 + H - 0.3),
                                (x0 + W + 0.4, yb, 0.6 + H + rh), (x0 - 0.4, yb, 0.6 + H + rh)][::(1 if sy else -1)], 0.12)
        K.bm_box(rb, (x0 + 2.5, D / 2 + 1.0, 0.6 + H + 2.4), (0.9, 0.7, 3.0), mi=1)
        K.bm_box(rb, (x0 + 2.5, D / 2 + 1.0, 0.6 + H + 3.95), (1.05, 0.85, 0.12), mi=1)
        kit.obj("farmhouse_roof", rb, [M["shingle"], M["brick"]], col="DRESSING", bevel=0.01)
        pb = K.new_bm()                                                       # porch
        K.bm_box(pb, (x0 + W / 2, -1.4, 0.55), (W - 0.6, 2.8, 0.12), mi=0)
        for k in range(6):
            xx = x0 + 0.5 + k * (W - 1.0) / 5
            K.bm_rod(pb, (xx, -2.65, 0.6), (xx, -2.65, 3.1), 0.08, 8, mi=1)
            for zz in (0.85, 1.25, 2.6):
                K.bm_rod(pb, (xx, -2.65, zz), (xx, -2.65, zz + 0.12), 0.1, 8, mi=1)
        K.bm_box(pb, (x0 + W / 2, -1.4, 3.15), (W - 0.4, 3.0, 0.14), mi=1)
        K.bm_poly_slab(pb, [(x0 + 0.1, -2.95, 3.2), (x0 + W - 0.1, -2.95, 3.2), (x0 + W - 0.1, 0.0, 3.85),
                            (x0 + 0.1, 0.0, 3.85)][::-1], 0.1, mi=2)
        for k in range(3):
            K.bm_box(pb, (x0 + 5.3, -2.95 - 0.32 * k, 0.45 - 0.18 * k), (1.6, 0.32, 0.12), mi=1)
        for seg in ((x0 + 0.5, x0 + 4.4), (x0 + 6.2, x0 + W - 0.5)):          # railing: individual balusters
            K.bm_box(pb, ((seg[0] + seg[1]) / 2, -2.65, 1.5), (seg[1] - seg[0], 0.1, 0.07), mi=1)
            K.bm_box(pb, ((seg[0] + seg[1]) / 2, -2.65, 0.72), (seg[1] - seg[0], 0.08, 0.06), mi=1)
            xx = seg[0] + 0.12
            while xx < seg[1] - 0.05:
                if rng.random() > 0.05:
                    K.bm_box(pb, (xx, -2.65, 1.11), (0.04, 0.04, 0.74), mi=1, rand=rng.random())
                xx += 0.13
        kit.obj("farmhouse_porch", pb, [M["wood"], M["white"], M["shingle"]], bevel=0.006)
        lb = K.new_bm()
        K.bm_ball(lb, (x0 + 4.3, -0.18, 2.55), 0.11, 12, 8)
        K.glow_obj(kit, "porch_lamp_globe", lb, K.fgm(kit, "globe_warm"))
        fb = K.new_bm()
        K.bm_box(fb, (x0 + 4.3, -0.05, 2.55), (0.16, 0.1, 0.3))
        K.bm_cyl(fb, (x0 + 4.3, -0.18, 2.66), 0.13, 0.04, 12)
        kit.obj("porch_lamp_fixture", fb, [M["iron"]], col="DRESSING")
        K.plight(kit, "porch_lamp", "POINT", (x0 + 4.3, -0.5, 2.5), "#ffb46a", 70.0, radius=0.1, volume=0.8, keep=True)
        return ob
    return build


def tractor(kit, K, M, rng, x, y, yaw):
    """An old row-crop tractor: big lugged rear wheels, close-set front wheels, hood with grille, exhaust stack,
    pan seat, steering wheel; one headlight still works."""
    f = K.LF((x, y, 0.0), yaw)
    bm = K.new_bm()
    for sx in (-1, 1):                                                        # rear wheels with lugs
        c = (sx * 0.85, 0.6, 0.72)
        f.rod(bm, (c[0] - sx * 0.2, c[1], c[2]), (c[0] + sx * 0.2, c[1], c[2]), 0.72, 28, mi=1)
        for k in range(22):
            a = 2 * math.pi * k / 22
            p = (c[0], c[1] + 0.72 * math.cos(a), c[2] + 0.72 * math.sin(a))
            f.box(bm, p, (0.4, 0.08, 0.08), mi=1, rz=0.0)
        f.rod(bm, (c[0] + sx * 0.21, c[1], c[2]), (c[0] + sx * 0.22, c[1], c[2]), 0.42, 20, mi=0)
    for sx in (-1, 1):
        f.rod(bm, (sx * 0.22, -1.6, 0.34), (sx * 0.08, -1.6, 0.34), 0.34, 18, mi=1)
    f.box(bm, (0, -0.6, 0.95), (0.7, 2.4, 0.6), mi=0)                          # body + hood
    f.box(bm, (0, -1.0, 1.35), (0.6, 1.4, 0.35), mi=0)
    f.box(bm, (0, -1.72, 1.15), (0.55, 0.08, 0.7), mi=2)                       # grille
    for k in range(7):
        f.box(bm, (0, -1.77, 0.85 + 0.09 * k), (0.5, 0.03, 0.02), mi=1)
    f.rod(bm, (0.2, -1.2, 1.5), (0.2, -1.2, 2.3), 0.05, 8, mi=1)               # exhaust stack
    f.rod(bm, (0.2, -1.2, 2.3), (0.2, -1.25, 2.36), 0.06, 8, mi=1)
    f.box(bm, (0, 0.85, 1.4), (0.5, 0.4, 0.08), mi=1)                          # pan seat
    f.rod(bm, (0, 0.6, 1.0), (0, 0.85, 1.35), 0.04, 6, mi=1)
    f.rod(bm, (0, -0.2, 1.4), (0, 0.25, 1.8), 0.03, 6, mi=1)                   # steering
    f.rod(bm, (0, 0.27, 1.79), (0, 0.29, 1.82), 0.22, 18, mi=1)
    for sx in (-1, 1):                                                        # fenders
        f.box(bm, (sx * 0.85, 0.6, 1.5), (0.5, 1.2, 0.05), mi=0)
    ob = kit.obj("tractor", bm, [M["tractor"], M["rubber"], M["steel"]], bevel=0.01)
    for sx, lit in ((-1, True), (1, False)):
        hb = K.new_bm()
        f.rod(hb, (sx * 0.3, -1.76, 1.55), (sx * 0.3, -1.84, 1.55), 0.09, 14)
        K.glow_obj(kit, "tractor_head_%d" % sx, hb, K.fgm(kit, "globe_warm" if lit else "globe_dead"))
    p = f.p((-0.3, -2.0, 1.55))
    d = Vector(f.p((-0.3, -6.0, 0.6))) - Vector(p)
    K.plight(kit, "tractor_headlight", "SPOT", p, "#ffd8a0", 160.0, radius=0.06, volume=0.8, keep=True,
             rot=tuple(d.to_track_quat("-Z", "Y").to_euler()), spot=(40.0, 0.4))
    return ob


def build(kit, K):
    KA.init(K)
    rng = kit.rng = random.Random(7731)
    B = K.Batch(kit)
    M = _mats(kit, K)
    # --- ground: fields, the mown clearing, the lane and the yard
    bm = K.new_bm()
    K.bm_box(bm, (0, -20, -0.25), (220.0, 180.0, 0.5))
    kit.obj("ground", bm, [M["field"]], col="WALK")
    cb = K.new_bm()
    K.bm_cyl(cb, (CLEAR_C[0], CLEAR_C[1], -0.01), CLEAR_R + 0.6, 0.02, 40)
    K.bm_box(cb, (4.7, 8.5, 0.0), (5.0, 8.0, 0.02))
    kit.obj("clearing", cb, [M["grass"]], col="DRESSING")
    lb = K.new_bm()
    K.bm_box(lb, (0.0, 22.0, 0.0), (3.8, 70.0, 0.06))
    kit.obj("lane", lb, [M["lane"]], col="WALK")
    yb = K.new_bm()
    K.bm_box(yb, (-6.0, -16.5, 0.0), (36.0, 9.0, 0.04))
    kit.obj("farmyard", yb, [M["yard"]], col="WALK")
    mb = K.new_bm()                                                       # grass median + ruts' crowns
    y = -12.0
    while y < 56.0:
        K.bm_box(mb, (rng.uniform(-0.1, 0.1), y + 0.6, 0.035), (0.6, 1.2, 0.03), rand=rng.random())
        y += 1.25
    kit.obj("lane_median", mb, [M["grass"]], col="DRESSING")
    # --- corn: 8 variants, instanced on rows along the lane
    leaf = KA.plant_material(kit, "corn", dry_amt=0.55)
    husk = kit.mat("bc_husk", "#b39a62", 0.7, kind="wood", tile=4.0, bump=0.4, rand_tint=0.3)
    variants = [KA.corn_plant(kit, "corn_var_%d" % k, random.Random(100 + k), h=rng.uniform(2.1, 2.8),
                              dry=k / 7.0, leaf_mat=leaf, husk_mat=husk) for k in range(8)]
    pts, var, rot, scl = [], [], [], []
    for side, (x0, x1) in (("w", (-36.0, -2.9)), ("e", (2.9, 36.0))):
        x = x0
        while x < x1:
            y = -9.0 + rng.uniform(0, 0.3)
            while y < 42.0:
                if rng.random() > 0.06 and not _in_clear(x, y):
                    edge = _in_clear(x - 0.8, y) or _in_clear(x + 0.8, y) or _in_clear(x, y + 0.8) or _in_clear(x, y - 0.8)
                    tilt = 0.35 if edge and rng.random() < 0.5 else 0.06
                    pts.append((x + rng.uniform(-0.08, 0.08), y, 0.0))
                    var.append(rng.randrange(8))
                    rot.append((rng.uniform(-tilt, tilt), rng.uniform(-tilt, tilt), rng.uniform(0, 6.283)))
                    s = rng.uniform(0.85, 1.12)
                    scl.append((s * rng.uniform(0.9, 1.1), s * rng.uniform(0.9, 1.1), s))
                y += rng.uniform(0.32, 0.44)
            x += 0.95
    KA.scatter(kit, "cornfield", variants, pts, var, rot, scl)
    tp, tv, tr, ts = [], [], [], []                                       # trampled stalks lying in the clearing
    for k in range(70):
        a = rng.uniform(0, 2 * math.pi)
        r = CLEAR_R * math.sqrt(rng.uniform(0.35, 1.0))
        x, y = CLEAR_C[0] + r * math.cos(a), CLEAR_C[1] + r * math.sin(a)
        if (x - CLEAR_C[0]) ** 2 + (y - CLEAR_C[1]) ** 2 < 2.2 ** 2:
            continue
        tp.append((x, y, 0.02))
        tv.append(rng.randrange(8))
        tr.append((rng.uniform(1.35, 1.55), 0.0, a + math.pi / 2 + rng.uniform(-0.6, 0.6)))
        s_ = rng.uniform(0.7, 1.0)
        ts.append((s_, s_, s_))
    KA.scatter(kit, "trampled_corn", variants, tp, tv, tr, ts)
    # --- the farm
    barn(kit, K, B, M, rng, -4.0, -24.0)
    silo(kit, K, M, rng, 7.4, -30.0)
    windmill(kit, K, M, rng, 18.0, -17.0, 10.0, face_yaw=35.0)
    KA.turned(kit, (-27.5, -9.5, 0.0), 180.0, lambda Bp: farmhouse(kit, K, M, rng, -33.0)(Bp))
    tractor(kit, K, M, rng, 7.5, -15.5, 245.0)
    # picket fence round the farmhouse yard, gate gap on the lane side
    K.picket_fence(kit, "fence_front_w", (-34.0, -11.5), (-23.5, -11.5))
    K.picket_fence(kit, "fence_front_e", (-21.5, -11.5), (-19.0, -11.5))
    K.picket_fence(kit, "fence_side_e", (-19.0, -11.5), (-19.0, -20.0))
    K.picket_fence(kit, "fence_side_w", (-34.0, -20.0), (-34.0, -11.5))
    # washing line in the yard: sheets that flap
    for xx in (-32.0, -24.5):
        pb = K.new_bm()
        K.bm_rod(pb, (xx, -13.0, 0.0), (xx, -13.0, 2.1), 0.04, 6)
        K.bm_rod(pb, (xx - 0.4, -13.0, 2.05), (xx + 0.4, -13.0, 2.05), 0.03, 5)
        kit.obj("line_post_%d" % int(-xx), pb, [M["wood"]], col="DRESSING")
    KA.wire(kit, "wash_line", (-31.6, -13.0, 2.05), (-24.9, -13.0, 2.05), sag=0.18, r=0.006)
    for k, (xx, w, h) in enumerate(((-30.8, 1.4, 1.1), (-29.0, 1.6, 1.2), (-27.0, 0.6, 0.8), (-26.0, 0.9, 0.7))):
        sb = K.new_bm()
        zt = 2.02 - 0.18 * (1 - ((xx + 28.25) / 3.35) ** 2)
        K.bm_box(sb, (0.0, 0.0, -h / 2), (w, 0.01, h), rand=rng.random())
        so = kit.obj("washing_%d" % k, sb, [M["linen"]], col="DRESSING")
        so.location = (xx, -13.0, zt)
        so["flap"] = 14.0
    # hay bales, pumpkins, a cart, a trough
    hb = B.bm("bales", [M["hay"]], col="DRESSING")
    for k, (x, y) in enumerate(((-13.5, -19.0), (-15.0, -21.2), (-12.6, -21.6), (12.5, -21.0))):
        K.bm_rod(hb, (x - 0.65, y, 0.75), (x + 0.65, y, 0.75), 0.75, 20, rand=rng.random())
    sqb = K.new_bm()
    for k in range(9):
        lvl = 0 if k < 5 else (1 if k < 8 else 2)
        i = k - (0, 5, 8)[lvl]
        K.bm_box(sqb, (-11.2 + 1.0 * i + 0.5 * lvl, -22.8, 0.25 + 0.45 * lvl), (0.95, 0.5, 0.42), rand=rng.random())
    kit.obj("square_bales", sqb, [M["hay"]], bevel=0.02)
    pk = K.new_bm()
    for k in range(14):
        x, y = rng.uniform(-9.0, 1.0), rng.uniform(-23.4, -22.5) if rng.random() < 0.7 else rng.uniform(-18, -16)
        r = rng.uniform(0.18, 0.36)
        K.bm_ball(pk, (x, y, r * 0.75), r, 14, 8, scale=(1.0, 1.0, 0.75), rand=rng.random())
        K.bm_rod(pk, (x, y, r * 1.45), (x + 0.03, y, r * 1.45 + 0.1), 0.025, 5, rand=0.9)
    kit.obj("pumpkins", pk, [M["pumpkin"]], col="DRESSING", smooth=True)
    cart = K.new_bm()
    K.bm_box(cart, (13.0, -13.5, 0.85), (1.6, 2.6, 0.08))
    for sx in (-1, 1):
        K.bm_box(cart, (13.0 + sx * 0.8, -13.5, 1.1), (0.06, 2.6, 0.5))
        K.bm_rod(cart, (13.0 + sx * 0.9, -13.5, 0.6), (13.0 + sx * 0.98, -13.5, 0.6), 0.6, 16, mi=1)
    K.bm_rod(cart, (13.0, -14.8, 0.85), (13.0, -16.8, 0.3), 0.05, 6)
    kit.obj("hay_cart", cart, [M["wood"], M["wood"]], bevel=0.01)
    # --- lights: yard mercury light (cool, stutters), lane lantern, a barn-side lamp
    yl = K.new_bm()
    K.bm_rod(yl, (-12.5, -12.6, 0.0), (-12.5, -12.6, 7.2), 0.12, 10, r2=0.09)
    K.bm_rod(yl, (-12.5, -12.6, 6.9), (-12.5, -13.8, 7.1), 0.04, 6)
    K.bm_cyl(yl, (-12.5, -14.0, 6.85), 0.32, 0.25, 16, r2=0.1)
    kit.obj("yard_light_pole", yl, [kit.mat("bc_pole", "#3a2e24", 0.85, kind="wood", tile=0.5, bump=0.5)], col="DRESSING")
    gb = K.new_bm()
    K.bm_cyl(gb, (-12.5, -14.0, 6.72), 0.26, 0.14, 16)
    yo = K.glow_obj(kit, "yard_light_globe", gb, KA.flick_mat(kit, "mercury", "#e8fff4", 14.0, "#b0ffe0"))
    yo["emit_flicker"], yo["phase"] = 0.8, 1.0
    lt = K.plight(kit, "yard_light", "SPOT", (-12.5, -14.0, 6.6), "#a8f0d8", 900.0, radius=0.2, volume=0.9, keep=True,
                  rot=(0.0, 0.0, 0.0), spot=(120.0, 0.6))
    lt["emit_flicker"], lt["phase"] = 0.8, 1.0
    post = K.new_bm()                                                       # lantern hung on a post at the clearing
    K.bm_rod(post, (2.4, 12.6, 0.0), (2.4, 12.6, 2.4), 0.07, 8)
    K.bm_rod(post, (2.4, 12.6, 2.3), (3.0, 12.6, 2.3), 0.04, 6)
    kit.obj("lantern_post", post, [M["wood"]], bevel=0.005)
    lan = KA.candle_lantern(kit, B, "clearing_lantern", 3.0, 12.6, 2.0, energy=18.0)
    # telegraph poles down the lane with sagging wires to the house
    prev = None
    for k, y in enumerate((52.0, 34.0, 16.0, -2.0, -12.5)):
        hooks = KA.telegraph_pole(kit, B, "pole_%d" % k, -3.0, y, h=8.4, yaw=90.0, arms=1, seed=k + 3)
        if prev:
            for a, b in zip(prev, hooks):
                KA.wire(kit, "wire_%d_%d" % (k, hooks.index(b)), a, b, sag=0.6)
        prev = hooks
    KA.wire(kit, "house_drop", prev[0], (-21.5, -17.0, 6.0), sag=0.5)
    KA.wire(kit, "barn_drop", prev[3], (-4.0, -24.2, 8.0), sag=0.7)
    mbx = K.new_bm()
    K.bm_rod(mbx, (2.3, 30.0, 0.0), (2.3, 30.0, 1.05), 0.05, 6)
    K.bm_box(mbx, (2.3, 30.0, 1.2), (0.25, 0.5, 0.25))
    K.bm_cyl(mbx, (2.3, 29.75, 1.32), 0.125, 0.0, 12)
    kit.obj("mailbox", mbx, [M["steel"]], bevel=0.01)
    # --- far layers: treelines, hills, other farms, low mist over the corn, the harvest moon
    KA.treeline(kit, "treeline_s", -110.0, 110.0, -66.0, 8.0, (8.0, 15.0), seed=4, mat_key="oak")
    KA.treeline(kit, "treeline_n", -110.0, 110.0, 58.0, 6.0, (8.0, 13.0), seed=5, mat_key="oak")
    KA.treeline(kit, "treeline_e", 62.0, 70.0, -60.0, 4.0, (8.0, 12.0), seed=6, mat_key="pine")

    def hill(x, y):
        u = max(0.0, (-y - 70.0) / 40.0)
        return -0.5 + 16.0 * u ** 1.3 + 4.0 * math.sin(x * 0.04) * u
    KA.far_hills(kit, "far_hills", -110.0, 110.0, -110.0, -70.0, hill, "#1a1d24")
    KA.far_cottages(kit, B, "far_farms", 9, (-100.0, 100.0), (-100.0, -80.0), hill, seed=8, lit=0.6)
    for k, (c, s) in enumerate((((-18.0, 12.0, 0.8), (36.0, 40.0, 1.6)), ((20.0, 16.0, 0.8), (36.0, 40.0, 1.6)),
                                ((0.0, -40.0, 2.0), (200.0, 30.0, 4.0)))):
        K.fog_bank(kit, "corn_mist_%d" % k, c, s, density=0.09 if k < 2 else 0.04, drift=2.0)
    KA.moon_sky(kit, (0.0, 0.0, 0.0), -24.0, 9.0, dist=95.0, seed=2, moon_r=4.2, sun_energy=0.45)
    B.flush()
    # --- anchors (cameras look south over the corn)
    kit.spawn("lane_north", (0.0, 22.0, 0.03), 180.0)
    kit.spawn("lane_mid", (0.4, 9.5, 0.03), 230.0)
    kit.spawn("clearing", (4.4, 9.0, 0.0), 150.0)
    kit.spawn("farmyard", (-6.0, -15.0, 0.02), 0.0)
    kit.spawn("yard_east", (10.0, -12.0, 0.02), 30.0)
    kit.waypoint("crane_establish", (-12.0, 36.0, 15.0), (0.0, -18.0, 3.0), 24)
    kit.waypoint("lane_glide", (0.5, 27.0, 1.7), (3.0, 0.0, 2.4), 30)
    kit.waypoint("clearing_low", (3.4, 11.4, 0.35), (7.0, 6.0, 2.2), 22)
    kit.waypoint("ots_lane", (-0.2, 11.6, 1.95), (7.0, 6.0, 2.3), 32)
    kit.waypoint("reveal_barn", (7.2, 11.2, 2.3), (0.5, -12.0, 3.6), 24)
    kit.waypoint("yard_wide", (14.0, -6.0, 4.0), (-12.0, -22.0, 3.5), 24)
    rules = [("scarecrow clearing", (3.0, 2.0, 0.05), (11.0, 10.0, 4.0), "SOLID"),
             ("lane", (-1.8, -12.0, 0.05), (1.8, 50.0, 3.0), "SOLID")]
    sights = [("low -> scarecrow", kit.waypoints["clearing_low"]["pos"], (7.0, 6.0, 2.2)),
              ("ots -> scarecrow", kit.waypoints["ots_lane"]["pos"], (7.0, 6.0, 2.3)),
              ("reveal -> barn", kit.waypoints["reveal_barn"]["pos"], (0.5, -12.0, 3.6))]
    K.audit(kit, rules, sights)
    return {"name": "Cornfield farm at dusk under a harvest moon", "recommended_lighting": "twilight_dusk"}
