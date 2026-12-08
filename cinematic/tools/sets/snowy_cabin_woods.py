"""snowy_cabin_woods: a log cabin in a snowbound pine clearing on a moonlit night.

Ground z = 0, +y north. Near to far: the cabin (front faces -y) with a covered porch, firewood stacks, a
woodshed and chopping block; boot prints down the path past a lantern post and a sled to a frozen creek
(y ~ -10) with a plank footbridge and a THIN ICE sign; beyond the creek an open strip of snow where the
creature rises (x -4..6, y -21..-13 stays empty) against dense pines; then forested hills, a far cabin light,
a jagged snowy ridge and the moon in a cloud break above it. Smoke climbs from the stone chimney.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_c as KC  # noqa: E402

CREEK = lambda x: -10.0 + 1.4 * math.sin(x * 0.16 + 0.6) + 0.5 * math.sin(x * 0.41)   # noqa: E731


def _creek_d(x, y):
    return abs(y - CREEK(x))


def build(kit, K):
    rng = kit.rng
    B = K.Batch(kit)
    kit.water_z = -0.3                            # nothing liquid: the creek is frozen (no water objects)
    snow = KC.snow_mat(kit)
    # ------------------------------------------------------------------ ground: the walkable clearing
    def gz(x, y):
        d = _creek_d(x, y)
        ch = -0.34 * max(0.0, 1.0 - (d / 1.9) ** 2) if d < 1.9 else 0.0
        bump = 0.025 * math.sin(x * 0.9 + 1.1) * math.sin(y * 0.7) + 0.015 * math.sin(x * 2.3 + y * 1.7)
        return ch + bump
    xs = [-18.0 + 0.5 * i for i in range(73)]
    ys = [-26.0 + 0.5 * j for j in range(81)]
    KC.grid(kit, K, "ground_clearing", xs, ys, gz, [snow], col="WALK")
    # outer terrain: snow rising into wooded hills on every side (slightly under the clearing at the seam)
    def hz(x, y):
        dx = max(0.0, abs(x) - 17.0)
        dy = max(0.0, -26.0 - y, y - 13.5)
        d = math.hypot(dx, dy)
        return -0.08 + 0.05 * d + 0.0045 * d * d + 2.2 * math.sin(x * 0.05 + 1.0) * min(1.0, d / 30.0) \
            + 1.6 * math.sin(y * 0.07 + x * 0.02) * min(1.0, d / 25.0)
    oxs = [-140.0 + 5.0 * i for i in range(57)]
    oys = [-200.0 + 5.0 * j for j in range(57)]
    KC.grid(kit, K, "terrain_hills", oxs, oys, hz, [snow], col="DRESSING")
    # frozen creek: ice ribbon sunk in the channel, rocks with snow caps along both banks
    ice = KC.ice_mat(kit)
    ib = K.new_bm()
    cx = [-40.0 + 0.6 * i for i in range(134)]
    rows = []
    for x in cx:
        c = CREEK(x)
        w = 1.25 + 0.25 * math.sin(x * 0.7)
        rows.append([ib.verts.new((x, c + w * (k / 3.0 - 0.5) * 2.0 * 0.5 * 2, -0.27 + 0.01 * math.sin(x * 3 + k)))
                     for k in range(4)])
    for i in range(len(rows) - 1):
        for k in range(3):
            ib.faces.new((rows[i][k], rows[i + 1][k], rows[i + 1][k + 1], rows[i][k + 1]))
    kit.obj("creek_ice", ib, [ice], col="DRESSING", smooth=True)
    stone = kit.mat("c_rock", "#5f6266", 0.8, kind="stone", tile=1.2, bump=0.8, rand_tint=0.4, grime=0.5, **KC.SNOWCAP)
    rb = B.bm("c_rocks", [stone], smooth=True)
    for k in range(70):
        x = rng.uniform(-36.0, 36.0)
        side = rng.choice((-1, 1))
        y = CREEK(x) + side * rng.uniform(1.2, 2.1)
        if -5.5 < x < 7.5 and y < -12.5:
            continue
        s = rng.uniform(0.18, 0.6)
        KC.rock(K, rb, (x, y, -0.12), (s * rng.uniform(1.0, 1.6), s, s * 0.8), rng)
    # ------------------------------------------------------------------ the cabin
    W, D = 8.0, 6.5
    cab = KC.log_cabin(kit, K, B, "cabin", (-6.0, 4.0, 0.0), 0.0, W=W, D=D, H=3.0,
                       front_open=((-3.0, -1.8, 0.75, 2.25), (0.0, 1.15, 0.0, 2.35), (2.0, 3.2, 0.75, 2.25)),
                       side_open=((0.6, 1.8, 0.8, 2.2),), back_open=((-1.0, 0.2, 0.9, 2.1),))
    f = cab["f"]
    trim = kit.mat("c_trim", "#4a3324", 0.75, kind="wood", tile=0.8, bump=0.5, rand_tint=0.3, **KC.SNOWCAP)
    glass = kit.mat("c_glass_dark", "#14202c", 0.06, metallic=0.1)
    wb = K.new_bm()
    yf = -0.17
    KC.window_lf(kit, K, B, f, wb, -2.4, 1.5, 1.0, 1.3, yf, "warm", "open", 0, 1, "front_l", light=(55.0, "#ffb060"))
    KC.window_lf(kit, K, B, f, wb, 2.6, 1.5, 1.0, 1.3, yf, "warm", "open", 0, 1, "front_r", light=(45.0, "#ffa851"))
    # door: planks with Z brace, iron strap hinges, a glowing transom; door frame
    db = B.bm("c_door", [kit.mat("c_door_wood", "#5a3a26", 0.7, kind="wood", tile=0.6, bump=0.5, rand_tint=0.35),
                         K.fgm(kit, "iron_dark")], bevel=0.004)
    for k in range(5):
        f.box(db, (0.17 + k * 0.205, yf - 0.02, 1.02), (0.19, 0.05, 2.02), rand=rng.random())
    for zz in (0.35, 1.75):
        f.box(db, (0.58, yf - 0.06, zz), (1.0, 0.04, 0.12), rand=rng.random())
        f.box(db, (0.25, yf - 0.08, zz), (0.5, 0.02, 0.05), mi=1)
    f.beam(db, (0.12, yf - 0.06, 0.4), (1.03, yf - 0.06, 1.7), 0.1, 0.04, rand=rng.random())
    f.ball(db, (0.95, yf - 0.1, 1.05), 0.04, 8, 6, mi=1)
    tm = kit.mat("c_transom", "#ffcf8a", 0.3, emit=5.0, emit_color="#ffa851")
    f.box(B.bm("c_transom", [tm], col="PRACTICAL", shadow=False), (0.58, yf, 2.22), (1.0, 0.03, 0.18))
    for dx in (-0.04, 1.19):
        f.box(wb, (dx, yf - 0.05, 1.15), (0.1, 0.12, 2.4), mi=0)
    f.box(wb, (0.58, yf - 0.05, 2.38), (1.35, 0.12, 0.1), mi=0)
    # east side window (a flickering hearth inside) and the back window (dark)
    fs = K.LF((-2.0 + 0.0, 4.0, 0.0), 90.0)
    KC.window_lf(kit, K, B, fs, wb, -1.2, 1.5, 1.0, 1.2, -0.17, "flicker", "closed", 0, 1, "east")
    K.plight(kit, "c_hearth_light", "POINT", (-2.9, 5.2, 1.0), "#ff7a2a", 60.0, radius=0.4, volume=0.3, shadow=False)
    fb_ = K.LF((-6.0, 10.5, 0.0), 180.0)
    KC.window_lf(kit, K, B, fb_, wb, 0.4, 1.5, 1.2, 1.2, -0.17, "dark", "closed", 0, 1, "back")
    kit.obj("cabin_trim", wb, [trim, glass], col="DRESSING", bevel=0.006)
    # ------------------------------------------------------------------ the porch
    pz = 0.45
    deck = K.plank_deck(kit, "porch_deck", -10.6, -1.4, 1.35, 3.84, joints=2)
    deck.location.z = pz
    pb = K.new_bm()
    for xx in (-10.5, -1.5):                                       # sill logs / skirt
        K.bm_beam(pb, (xx, 1.4, pz - 0.25), (xx, 3.8, pz - 0.25), 0.2, 0.3, rand=rng.random())
    K.bm_beam(pb, (-10.6, 1.42, pz - 0.25), (-1.4, 1.42, pz - 0.25), 0.2, 0.3, rand=rng.random())
    for k in range(3):                                             # steps
        K.bm_box(pb, (-5.42, 1.18 - k * 0.3, pz - 0.15 * (k + 1)), (1.6, 0.32, 0.12), rand=rng.random())
    kit.obj("porch_frame", pb, [kit.mat("c_log", "#6b4a32", 0.8)], col="DRESSING", bevel=0.01)
    stp = K.new_bm()
    K.bm_box(stp, (-5.42, 0.95, 0.15), (1.6, 0.9, 0.3), rand=rng.random())
    kit.obj("porch_steps", stp, [K.fgm(kit, "deck")], col="WALK", bevel=0.01)
    posts = (-10.45, -7.9, -6.3, -4.55, -3.0, -1.55)
    for k, xx in enumerate(posts):
        bm = K.new_bm()
        K.bm_box(bm, (xx, 1.55, pz + 1.08), (0.2, 0.2, 2.16), rand=rng.random())
        K.bm_beam(bm, (xx, 1.55, pz + 1.7), (xx + (0.35 if k % 2 == 0 else -0.35), 1.55, pz + 2.1), 0.1, 0.1, rand=rng.random())
        kit.obj("porch_post_%d" % k, bm, [kit.mat("c_rail_wood", "#7b6a58", 0.85)], col="SOLID", bevel=0.01)
    KC.rustic_rail(kit, K, "porch_rail_w", [(-10.45, 1.55), (-6.3, 1.55)], z=pz)
    KC.rustic_rail(kit, K, "porch_rail_e", [(-4.55, 1.55), (-1.55, 1.55)], z=pz)
    KC.rustic_rail(kit, K, "porch_rail_ws", [(-10.45, 1.55), (-10.45, 3.75)], z=pz)
    # porch roof (lean-to), snow on it, gutter + downpipe, icicles, a carved name board
    rb2 = K.new_bm()
    z_lo, z_hi = pz + 2.2, 3.15
    K.bm_poly_slab(rb2, [(-10.9, 1.2, z_lo), (-1.1, 1.2, z_lo), (-1.1, 3.75, z_hi), (-10.9, 3.75, z_hi)], 0.1)
    K.bm_beam(rb2, (-10.8, 1.55, pz + 2.12), (-1.2, 1.55, pz + 2.12), 0.18, 0.2)
    for xx in posts:
        K.bm_beam(rb2, (xx, 1.3, z_lo - 0.02), (xx, 3.8, z_hi - 0.02), 0.08, 0.16)
    K.gutter(rb2, -10.9, -1.1, 1.13, z_lo + 0.02, 1)
    K.downpipe(rb2, -1.25, 1.13, 1.45, z_lo + 0.02, 1)
    kit.obj("porch_roof", rb2, [kit.mat("c_roof_tin", "#5a5f62", 0.5), K.fgm(kit, "iron_dark")], col="DRESSING", bevel=0.008)
    sb = K.new_bm()
    K.bm_poly_slab(sb, [(-11.0, 1.12, z_lo + 0.24), (-1.0, 1.12, z_lo + 0.24), (-1.0, 3.7, z_hi + 0.22),
                        (-11.0, 3.7, z_hi + 0.22)], 0.2)
    K.bm_rod(sb, (-11.0, 1.12, z_lo + 0.12), (-1.0, 1.12, z_lo + 0.12), 0.11, 10)
    kit.obj("porch_roof_snow", sb, [snow], col="DRESSING", bevel=0.03)
    KC.icicles(K, B.bm("c_icicles", [kit.mat("c_icicle", "#d8eeff", 0.05)], shadow=False, smooth=True),
               (-10.9, 1.05, z_lo - 0.05), (-1.1, 1.05, z_lo - 0.05), rng, density=8.0, lmax=0.5)
    board = kit.mat("c_board", "#3d2a1c", 0.7, kind="wood", tile=0.5, bump=0.5)
    gb = K.new_bm()
    K.bm_poly_slab(gb, [(-7.0, 1.42, z_lo - 0.1), (-4.0, 1.42, z_lo - 0.1), (-4.0, 1.42, z_lo - 0.55),
                        (-7.0, 1.42, z_lo - 0.55)], 0.06)
    kit.obj("name_board", gb, [board], col="DRESSING", bevel=0.01)
    K.sign_text(kit, "name_board_text", "PINE HOLLOW", (-5.5, 1.36, z_lo - 0.33), 0.0, 0.3,
                kit.mat("c_carved", "#e3cfa2", 0.6), extrude=0.02, fit=2.7)
    # porch dressing: firewood against the wall, a rocking chair, a bucket, a pair of snowshoes
    wood = kit.mat("c_firewood", "#8a6040", 0.85, kind="wood", tile=1.4, bump=0.8, rand_tint=0.55,
                   palette=["#8a6040", "#a37a55", "#6f4a30", "#b38a60"])
    fw = B.bm("c_firewood", [wood], bevel=0.006)
    KC.firewood(K, fw, K.LF((0, 0, 0), 0.0), -10.1, -7.3, 3.55, pz, 6, depth=0.42, rng=rng)
    KC.firewood(K, fw, K.LF((0, 0, 0), 0.0), -2.9, -1.7, 3.55, pz, 4, depth=0.42, rng=rng)
    cb = K.new_bm()
    cf = K.LF((-8.6, 2.5, pz), 160.0)
    for s in (-1, 1):
        cf.rod(cb, (s * 0.28, -0.45, 0.0), (s * 0.28, 0.45, 0.0), 0.03, 6)
        for yy in (-0.25, 0.25):
            cf.beam(cb, (s * 0.26, yy, 0.02), (s * 0.26, yy, 0.45), 0.05, 0.05)
        cf.beam(cb, (s * 0.26, 0.25, 0.45), (s * 0.26, 0.38, 1.1), 0.05, 0.05)
    for k in range(6):
        cf.box(cb, (0, -0.25 + k * 0.1, 0.47), (0.6, 0.08, 0.03), rand=rng.random())
    for k in range(4):
        cf.beam(cb, (-0.27, 0.27 + k * 0.035, 0.6 + k * 0.13), (0.27, 0.27 + k * 0.035, 0.6 + k * 0.13), 0.06, 0.03)
    kit.obj("rocking_chair", cb, [K.fgm(kit, "slat")], col="DRESSING", bevel=0.005)
    # wall lanterns either side of the door, string lights under the porch eave
    for k, x in enumerate((-6.55, -4.15)):
        K.wall_lantern(kit, "door_lantern_%d" % k, x, 3.83, 2.15, energy=22.0)
    hooks = [(-10.4, 1.3, pz + 2.02), (-5.6, 1.3, pz + 2.02), (-1.6, 1.3, pz + 2.02)]
    K.string_lights(kit, B, "porch_lights_a", hooks[0], hooks[1], sag=0.22, spacing=0.36, lights=(6,), flick=(9,))
    K.string_lights(kit, B, "porch_lights_b", hooks[1], hooks[2], sag=0.2, spacing=0.36, lights=(5,), dead=0.15)
    # ------------------------------------------------------------------ woodshed, chopping block, axe
    wf = K.LF((-11.9, 7.0, 0.0), 90.0)
    ws = K.new_bm()
    for xx in (-2.0, 2.0):
        for yy in (-0.9, 0.9):
            wf.beam(ws, (xx, yy, 0.0), (xx, yy, 2.4 if yy > 0 else 2.0), 0.16, 0.16, rand=rng.random())
    kit.obj("woodshed_frame", ws, [kit.mat("c_log", "#6b4a32", 0.8)], col="SOLID", bevel=0.01)
    wr = K.new_bm()
    wf.slab(wr, [(-2.3, -1.2, 1.95), (2.3, -1.2, 1.95), (2.3, 1.2, 2.5), (-2.3, 1.2, 2.5)], 0.08)
    kit.obj("woodshed_roof", wr, [kit.mat("c_roof_tin", "#5a5f62", 0.5)], col="DRESSING")
    wsn = K.new_bm()
    wf.slab(wsn, [(-2.4, -1.3, 2.2), (2.4, -1.3, 2.2), (2.4, 1.25, 2.73), (-2.4, 1.25, 2.73)], 0.18)
    kit.obj("woodshed_snow", wsn, [snow], col="DRESSING", bevel=0.03)
    KC.firewood(K, fw, wf, -1.8, 1.8, 0.35, 0.02, 8, depth=0.45, rng=rng)
    tarp = K.new_bm()
    K.bm_poly_slab(tarp, [(-0.0, 0.0, 0.0), (0.0, 0.0, -1.2), (0.03, 3.6, -1.1), (0.03, 3.6, 0.0)], 0.01)
    to = kit.obj("woodshed_tarp", tarp, [kit.mat("c_tarp", "#2f4f6a", 0.85, kind="fabric", tile=0.6, bump=0.3)], col="DRESSING")
    to.location = (-12.95, 5.2, 1.95)
    to["flap"] = 4.0
    blk = K.new_bm()
    K.bm_cyl(blk, (-11.3, 2.4, 0.0), 0.32, 0.55, 14, rand=rng.random())
    K.bm_rod(blk, (-11.3, 2.4, 0.55), (-11.05, 2.15, 1.05), 0.022, 6)
    K.bm_box(blk, (-11.3, 2.4, 0.6), (0.2, 0.05, 0.14), rot_z=0.8, mi=1)
    kit.obj("chopping_block", blk, [wood, K.fgm(kit, "iron_dark")], col="SOLID", bevel=0.01)
    bulb = K.new_bm()
    K.bm_ball(bulb, (0, 0, -0.3), 0.07, 10, 8)
    bo = K.glow_obj(kit, "woodshed_bulb", bulb, K.fgm(kit, "globe_warm"))
    bo.location = (-11.9, 7.0, 2.25)
    bo["sway"] = 6.0
    wire = K.new_bm()
    K.bm_rod(wire, (0, 0, 0), (0, 0, -0.24), 0.006, 4)
    wo = kit.obj("woodshed_bulb_wire", wire, [K.fgm(kit, "wire")], col="DRESSING")
    wo.location = bo.location
    wo["sway"] = 6.0
    lt = K.plight(kit, "woodshed_bulb_light", "POINT", (-11.9, 7.0, 1.95), "#ffc27a", 28.0, radius=0.05, volume=0.6)
    # ------------------------------------------------------------------ path: boot prints, lantern post, sled, mailbox
    KC.boot_prints(kit, K, B, [(-5.4, 0.4), (-3.2, -1.8), (0.6, -3.0), (2.6, -6.0), (3.2, -8.0)], z=0.01)
    KC.boot_prints(kit, K, B, [(3.6, -8.2), (2.2, -5.4), (-1.0, -2.6), (-4.8, 0.3)], z=0.01)
    K.lantern_post(kit, "path_lantern", 1.6, -1.6, 0.0, height=2.2, energy=40.0)
    KC.sled(kit, K, "sled", (-2.4, -1.0, 0.0), 28.0)
    mb = K.new_bm()
    K.bm_beam(mb, (4.2, 1.5, -0.1), (4.2, 1.5, 1.1), 0.12, 0.12, rand=rng.random())
    K.bm_box(mb, (4.2, 1.45, 1.25), (0.28, 0.5, 0.28), rand=rng.random(), mi=1)
    K.bm_cyl(mb, (4.2, 1.2, 1.25), 0.14, 0.0001, 12, mi=1)
    K.bm_box(mb, (4.36, 1.55, 1.45), (0.02, 0.06, 0.22), mi=2)
    kit.obj("mailbox", mb, [kit.mat("c_rail_wood", "#7b6a58", 0.85),
                            kit.mat("c_mailbox", "#3b4b5b", 0.4, kind="rust", tile=0.5, metallic=0.6, wear=0.5, **KC.SNOWCAP),
                            K.fgm(kit, "letters_red")], col="SOLID", bevel=0.01)
    KC.split_rail(kit, K, "fence_west", [(-15.5, 12.0), (-14.4, 9.0), (-15.6, 6.0), (-14.3, 3.0), (-15.5, 0.0),
                                         (-14.2, -3.0), (-15.4, -6.0)])
    KC.split_rail(kit, K, "fence_drive", [(5.2, 4.0), (6.4, 1.0), (5.1, -2.0), (6.3, -5.0)])
    # utility pole with a sagging wire to the cabin gable
    up = K.new_bm()
    K.bm_cyl(up, (9.5, 6.0, -0.2), 0.14, 8.0, 10, r2=0.11, rand=rng.random())
    K.bm_beam(up, (8.7, 6.0, 7.3), (10.3, 6.0, 7.3), 0.12, 0.12, rand=rng.random())
    for xx in (8.85, 10.15):
        K.bm_cyl(up, (xx, 6.0, 7.36), 0.05, 0.14, 8, mi=1)
    kit.obj("utility_pole", up, [kit.mat("c_pole", "#4a3b2e", 0.85, kind="wood", tile=0.7, bump=0.6),
                                 kit.mat("c_insulator", "#7fa7b8", 0.15)], col="SOLID", bevel=0.01)
    kit.rope("power_wire", [(8.85, 6.0, 7.4), (3.0, 6.6, 5.4), (-1.9, 7.2, 5.7)], 0.01, K.fgm(kit, "wire"))
    kit.rope("power_wire_b", [(10.15, 6.0, 7.4), (30.0, 9.0, 6.2), (52.0, 12.0, 8.5)], 0.01, K.fgm(kit, "wire"))
    # ------------------------------------------------------------------ the creek crossing
    bf = K.LF((8.6, CREEK(8.6), 0.0), 90.0)
    br = K.new_bm()
    for k in range(23):
        xx = -2.75 + k * 0.25
        bf.box(br, (xx, 0.0, 0.2 + 0.08 * math.cos(xx / 2.8 * 1.57)), (0.22, 1.35, 0.07), rand=rng.random())
    for s in (-0.6, 0.6):
        bf.beam(br, (-2.9, s, 0.1), (0.0, s, 0.22), 0.18, 0.2, rand=rng.random())
        bf.beam(br, (0.0, s, 0.22), (2.9, s, 0.1), 0.18, 0.2, rand=rng.random())
    kit.obj("bridge_deck", br, [K.fgm(kit, "deck")], col="DRESSING", bevel=0.01)
    for s in (-0.66, 0.66):
        pts = [bf.p((-2.8, s, 0.0))[:2], bf.p((2.8, s, 0.0))[:2]]
        KC.rustic_rail(kit, K, "bridge_rail_%s" % ("a" if s < 0 else "b"), pts, z=0.2, h=0.9, spacing=0.4)
    lp = K.new_bm()
    p0 = bf.p((2.9, 0.75, 0.0))
    K.bm_beam(lp, (p0[0], p0[1], -0.1), (p0[0], p0[1], 2.3), 0.12, 0.12, rand=rng.random())
    K.bm_beam(lp, (p0[0], p0[1], 2.2), (p0[0] - 0.55, p0[1], 2.2), 0.08, 0.08, rand=rng.random())
    kit.obj("bridge_lantern_post", lp, [kit.mat("c_rail_wood", "#7b6a58", 0.85)], col="SOLID", bevel=0.01)
    hb = K.new_bm()
    K.bm_box(hb, (0, 0, -0.22), (0.16, 0.16, 0.24))
    K.bm_cyl(hb, (0, 0, -0.1), 0.12, 0.08, 4, r2=0.02)
    K.bm_rod(hb, (0, 0, 0.0), (0, 0, -0.1), 0.006, 4)
    hl = kit.obj("bridge_lantern", hb, [K.fgm(kit, "iron_dark")], col="DRESSING")
    hl.location = (p0[0] - 0.5, p0[1], 2.16)
    hl["sway"] = 8.0
    hg = K.new_bm()
    K.bm_box(hg, (0, 0, -0.22), (0.12, 0.12, 0.2))
    hgo = K.glow_obj(kit, "bridge_lantern_glass", hg, K.fgm(kit, "globe_warm"), smooth=False)
    hgo.location = hl.location
    hgo["sway"] = 8.0
    K.plight(kit, "bridge_lantern_light", "POINT", (p0[0] - 0.5, p0[1], 1.92), "#ffb766", 30.0, radius=0.06, volume=0.7)
    sp = K.new_bm()
    K.bm_beam(sp, (-3.4, -7.6, -0.2), (-3.4, -7.6, 1.5), 0.1, 0.1, rand=rng.random())
    K.bm_poly_slab(sp, [(-4.05, -7.66, 1.62), (-2.75, -7.66, 1.62), (-2.75, -7.66, 1.08), (-4.05, -7.66, 1.08)], 0.04, mi=1)
    kit.obj("sign_thin_ice", sp, [kit.mat("c_rail_wood", "#7b6a58", 0.85),
                                  kit.mat("c_sign_paint", "#d8cfb4", 0.7, kind="painted_wood", tile=1.0, wear=0.7, **KC.SNOWCAP)],
            col="SOLID", bevel=0.006)
    K.sign_text(kit, "sign_thin_ice_text", "THIN ICE", (-3.4, -7.72, 1.35), 0.0, 0.26, K.fgm(kit, "letters_red"), fit=1.15)
    # ------------------------------------------------------------------ the pine forest, in layers
    pm, bk = KC.pine_mat(kit), KC.bark_mat(kit)
    near = B.bm("c_pines_near", [pm, bk], bevel=0.0)
    mid = B.bm("c_pines_mid", [pm, bk])
    far = B.bm("c_pines_far", [KC.pine_mat(kit, snow=True)])

    def free(x, y, pad=0.0):
        if -16.5 - pad < x < 13.0 + pad and -12.0 - pad < y < 14.0 + pad:
            return False                                           # the clearing, cabin, path, creek
        if -6.5 - pad < x < 9.0 + pad and -24.0 - pad < y < -11.5:
            return False                                           # the creature's strip of open snow
        if 9.0 < x < 18.0 and -16.0 < y < 0.0:
            return False                                           # the reveal waypoint's lane
        return True
    trunks = []
    placed = 0
    while placed < 95:
        x, y = rng.uniform(-30.0, 30.0), rng.uniform(-34.0, 26.0)
        if not free(x, y, 0.5):
            continue
        h = rng.uniform(9.0, 16.0)
        KC.pine(K, near, x, y, hz(x, y) if abs(x) > 17 or y < -26 or y > 13.5 else 0.0, h, h * rng.uniform(0.27, 0.34), rng)
        trunks.append((x, y))
        placed += 1
    for k in range(260):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(32.0, 75.0)
        x, y = d * math.sin(a), -6.0 + d * math.cos(a) * 1.2
        h = rng.uniform(10.0, 18.0)
        KC.pine(K, mid, x, y, hz(x, y), h, h * 0.3, rng, tiers=6)
    for k in range(900):
        x, y = rng.uniform(-140.0, 140.0), rng.uniform(-200.0, 75.0)
        if math.hypot(x, y + 6.0) < 70.0:
            continue
        h = rng.uniform(10.0, 20.0)
        KC.far_cone(K, far, x, y, hz(x, y), h, h * 0.28, rng)
    for k, (x, y) in enumerate(trunks):                            # trunks near the clearing are solid
        if abs(x) < 24.0 and -28.0 < y < 20.0:
            tb = K.new_bm()
            K.bm_cyl(tb, (x, y, -0.2), 0.32, 3.0, 8)
            o = kit.obj("pine_trunk_%d" % k, tb, [bk], col="SOLID")
            o.hide_render = True
    # ------------------------------------------------------------------ far layers
    ridge = kit.mat("c_ridge", "#2a3240", 0.9, kind="stone", tile=8.0, bump=0.3, grime=0.0, moss=1.0, moss_top=1.6,
                    moss_z=-99.0, moss_band=0.1, moss_color="#cfdbea")
    KC.ridge_line(kit, K, "far_ridge", -260.0, 260.0, -230.0, 10.0,
                  [(-120.0, 55.0, 70.0), (-30.0, 72.0, 60.0), (40.0, 48.0, 55.0), (130.0, 66.0, 80.0), (210.0, 40.0, 50.0)],
                  rng, ridge, depth=40.0, step=7.0)
    KC.ridge_line(kit, K, "far_ridge_n", -260.0, 260.0, 120.0, 12.0,
                  [(-90.0, 40.0, 60.0), (20.0, 52.0, 70.0), (140.0, 35.0, 60.0)], rng, ridge, depth=40.0, step=8.0)
    fc = K.new_bm()                                                # a far cabin on the hillside, one lit window
    x, y = -46.0, -78.0
    z0 = hz(x, y) - 0.3
    K.gable_block(fc, x, x + 5.0, y, y + 4.0, z0, 2.6, 1.8)
    kit.obj("far_cabin", fc, [kit.mat("c_far_wall", "#1c1a1a", 0.9)], col="DRESSING")
    fw2 = K.new_bm()
    K.bm_box(fw2, (x + 2.5, y + 4.04, z0 + 1.3), (0.7, 0.05, 0.6), rand=0.5)
    K.glow_obj(kit, "far_cabin_window", fw2, K.fgm(kit, "far_window"), smooth=False)
    K.plight(kit, "far_cabin_light", "POINT", (x + 2.5, y + 4.6, z0 + 1.3), "#ffb060", 60.0, radius=0.3, volume=1.0)
    smk = KC.smoke_column(kit, K, "chimney_smoke", cab["chimney_top"], height=8.0, r0=0.22, r1=1.5)
    KC.smoke_column(kit, K, "far_cabin_smoke", (x + 1.0, y + 2.0, z0 + 4.6), height=6.0, r0=0.3, r1=1.4, spin=0.1)
    ember = K.new_bm()
    K.bm_box(ember, (0, 0, 0), (0.6, 0.85, 0.05))
    eo = K.glow_obj(kit, "chimney_ember", ember, kit.mat("c_ember", "#ff7a2a", 0.5, emit=3.0, emit_color="#ff5a1a"), smooth=False)
    eo.location = (cab["chimney_top"][0], cab["chimney_top"][1], cab["chimney_top"][2] - 0.02)
    eo["emit_flicker"] = 0.5
    # mist lying in the creek hollow and between the far trees
    for k, (c, s, dn) in enumerate((((0.0, -10.0, 0.4), (60.0, 5.0, 1.2), 0.09),
                                    ((0.0, -40.0, 2.0), (90.0, 30.0, 5.0), 0.05),
                                    ((-40.0, -5.0, 2.0), (30.0, 60.0, 4.0), 0.05),
                                    ((40.0, -5.0, 2.0), (30.0, 60.0, 4.0), 0.05))):
        K.fog_bank(kit, "mist_%d" % k, c, s, density=dn, drift=1.5 + 0.5 * k)
    E = (-4.6, 2.6, 2.4)
    KC.night_sky(kit, K, E, az=24.0, el=17.0, dist=90.0)
    B.flush()
    # ------------------------------------------------------------------ anchors
    kit.spawn("porch", (-4.6, 2.6, pz), 180.0)
    kit.spawn("lantern_path", (0.4, -2.6, 0.0), 160.0)
    kit.spawn("creek_bank", (2.4, -7.0, 0.0), 180.0)
    kit.spawn("woodpile", (-11.4, 0.9, 0.0), 150.0)
    kit.spawn("steps", (-5.4, -0.6, 0.0), 180.0)
    kit.waypoint("crane_establish", (9.0, -7.0, 8.5), (-5.5, 1.0, 2.4), 22)
    kit.waypoint("path_glide", (-1.6, 1.0, 1.7), (1.5, -14.0, 2.6), 26)
    kit.waypoint("ots_steps", (-6.28, 0.81, 2.0), (0.5, -17.5, 3.2), 32)
    kit.waypoint("ice_low", (3.2, -9.4, 0.12), (0.5, -17.5, 3.6), 20)
    kit.waypoint("reveal_trees", (13.5, -7.5, 2.0), (0.5, -17.0, 3.6), 18)
    kit.waypoint("porch_wide", (-9.6, 2.0, 1.9), (2.0, -10.0, 1.5), 22)
    beast = (0.5, -17.5, 4.0)
    K.audit(kit, [("creature zone", (-4.4, -21.0, 0.05), (6.0, -13.0, 9.0), "SOLID"),
                  ("porch walkway", (-9.8, 1.8, pz + 0.05), (-2.2, 3.3, pz + 1.9), "SOLID")],
            sights=[("ots_steps -> beast", kit.waypoints["ots_steps"]["pos"], beast),
                    ("ice_low -> beast", kit.waypoints["ice_low"]["pos"], beast),
                    ("reveal -> beast", kit.waypoints["reveal_trees"]["pos"], beast)])
    return {"name": "Snowbound log cabin in a pine clearing, moonlit", "recommended_lighting": "moonlit_night"}
