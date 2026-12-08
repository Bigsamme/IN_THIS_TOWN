"""school_courtyard: a red-brick 1930s high school on a moonlit night, empty after a late game. The main block
(north) is two storeys of tall classroom windows in stone surrounds over a stone plinth, a dentil cornice and a
parapet with coping; in its middle bay the entrance: stone steps, a flat canopy, a name in raised letters, and
glass double doors through which a lit hallway of steel lockers runs back to a trophy case under buzzing
fluorescent panels (one stutters). Above the entrance the clock tower: a brick shaft with stone quoins, a lit
clock face whose hands really turn, a louvred belfry and a copper pyramid roof with a finial. Two wings (a gym
west, a science wing east) close the courtyard, which has concrete paving with expansion joints, brick
planters with trees, benches, a bike rack, lamp posts, and the flagpole with a flag waving in the wind. A
covered walkway on steel posts runs south to the sports field gate through a tall chain-link fence (individual
wires); beyond it the field with painted lines, goal posts, bleachers and four floodlight towers (cold, one
failing). Behind the school: a radio mast with a blinking beacon, a treeline and the town's lit roofs on low
hills. Cameras look north from the field and the courtyard; the stilt walker stands in the courtyard."""
from __future__ import annotations

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_a as KA  # noqa: E402
from mathutils import Vector  # noqa: E402

D2R = math.pi / 180.0
YF = 22.0             # main block front wall (faces -y)
H = 8.4               # main block height (two tall storeys)
FENCE_Y = -16.0
WALK_X = 2.4          # half width of the covered walkway


def _mats(kit, K):
    M = {}
    M["paving"] = kit.wet(kit.mat("sc_paving", "#8b877e", 0.8, kind="tiles", tile=0.5, bump=0.3, rand_tint=0.15,
                                  streaks=0.3, moss=0.15), 0.3, 0.08, 0.35)
    M["grass"] = KA.ground_material(kit, "sc_field", "#18240f", "#22311a", "#33422a", 0.9, 0.4, 0.45, tufts=1.0)
    M["brick"] = kit.mat("sc_brick", "#7a3b2c", 0.86, kind="brick", tile=1.0, bump=0.45, rand_tint=0.18,
                         streaks=0.5, moss=0.2)
    M["stone"] = kit.mat("sc_stone", "#b5ab96", 0.75, kind="stone", tile=0.8, bump=0.35, rand_tint=0.15,
                         streaks=0.6, moss=0.15)
    M["roof"] = kit.mat("sc_roof", "#2a2b2e", 0.8, kind="tiles", tile=1.0, bump=0.3)
    M["glass"] = K.fgm(kit, "glass_dark")
    M["metal"] = kit.mat("sc_metal", "#4a5056", 0.45, kind="rust", tile=0.6, metallic=0.6, wear=0.4, rand_tint=0.2)
    M["alu"] = kit.mat("sc_alu", "#a8acb0", 0.35, metallic=0.8)
    M["copper"] = kit.mat("sc_copper", "#3f7a6a", 0.6, kind="rust", tile=0.5, metallic=0.5, wear=0.7)
    M["canopy"] = kit.mat("sc_canopy", "#3c434c", 0.5, metallic=0.3, rand_tint=0.1)
    M["white"] = kit.mat("sc_white", "#e8e6e0", 0.5, kind="painted_wood", tile=1.0, wear=0.3)
    M["locker"] = kit.mat("sc_locker", "#3a5a8a", 0.45, metallic=0.5, rand_tint=0.35)
    M["floor"] = kit.mat("sc_floor", "#b8b2a2", 0.25, kind="tiles", tile=1.4, rand_tint=0.2)
    M["wood"] = kit.mat("sc_bleacher", "#7a6a56", 0.8, kind="wood", tile=0.6, bump=0.4, rand_tint=0.35)
    M["chain"] = kit.mat("sc_chain", "#8a9096", 0.4, metallic=0.85, rand_tint=0.1)
    M["paint"] = kit.mat("sc_lines", "#e8e8e0", 0.6, kind="tiles", tile=0.3, wear=0.5)
    M["flag"] = kit.mat("sc_flag", "#8a1f24", 0.7, kind="tiles", tile=0.2, rand_tint=0.1)
    return M


# ================================================================================================ the building
def block(kit, K, B, M, rng, name, x0, x1, yf, d, h, skip=None, col="SOLID", tagp="m"):
    """A two-storey brick block facing -y: stone plinth, string course, cornice with dentils, parapet with
    coping, downpipes, tall classroom windows in stone surrounds. skip=(xa, xb) leaves a bay without windows."""
    mats = [M["brick"], M["stone"], M["roof"], M["glass"], M["metal"]]
    bm = K.new_bm()
    xc = (x0 + x1) / 2
    w = x1 - x0
    K.bm_box(bm, (xc, yf + d / 2, h / 2), (w, d, h))
    K.bm_box(bm, (xc, yf + d / 2, 0.45), (w + 0.16, d + 0.16, 0.9), mi=1)                   # plinth
    K.bm_box(bm, (xc, yf - 0.06, 4.25), (w, 0.14, 0.22), mi=1)                               # string course
    K.bm_box(bm, (xc, yf - 0.12, h - 0.2), (w + 0.2, 0.28, 0.3), mi=1)                       # cornice
    x = x0 + 0.2
    while x < x1 - 0.1:                                                                       # dentils
        K.bm_box(bm, (x, yf - 0.06, h - 0.43), (0.12, 0.14, 0.16), mi=1)
        x += 0.3
    K.bm_box(bm, (xc, yf + 0.15, h + 0.45), (w, 0.3, 0.9))                                    # parapet
    K.bm_box(bm, (xc, yf + 0.15, h + 0.95), (w + 0.1, 0.45, 0.12), mi=1)                      # coping
    K.bm_box(bm, (xc, yf + d / 2, h + 0.02), (w - 0.4, d - 0.4, 0.04), mi=2)                   # flat roof
    nb = int(w / 3.1)
    for k in range(nb):
        x = x0 + (k + 0.5) * w / nb
        if skip and skip[0] - 0.8 < x < skip[1] + 0.8:
            continue
        for fl, zc in ((0, 2.35), (1, 6.1)):
            st = rng.choice(["dark", "dark", "blinds", "warm", "dark"])
            if tagp == "m" and k == 2 and fl == 1:
                st = "flicker"
            K.window(kit, B, bm, x, yf, zc, 1.7, 2.3, style=st, tag="sc%s_%d%d" % (tagp, k, fl), mi_trim=1,
                     mi_glass=3)
        if k % 3 == 0:
            K.downpipe(bm, x + w / nb / 2, yf - 0.25, yf, h + 0.1, 4)
    for xx in (x0 + 0.25, x1 - 0.25):                                                        # stone quoins
        for j in range(int(h / 0.6)):
            K.bm_box(bm, (xx + (0.08 if j % 2 else 0.0) * (1 if xx < xc else -1), yf - 0.03, 0.9 + 0.6 * j + 0.27),
                     (0.6 if j % 2 else 0.45, 0.07, 0.26), mi=1)
    return kit.obj(name, bm, mats, col=col, bevel=0.01)


def entrance(kit, K, B, M, rng, bx0, bx1):
    """The middle bay: glass doors into a lit locker hallway, a canopy, steps; the bay above."""
    yf = YF
    hw, hd, hh = (bx1 - bx0), 12.0, 3.8
    xc = (bx0 + bx1) / 2
    bm = K.new_bm()                                                       # bay above the hallway + side walls
    K.bm_box(bm, (xc, yf + hd / 2, hh + (H - hh) / 2), (hw, hd, H - hh))
    K.bm_box(bm, (xc, yf + 0.15, H + 0.45), (hw, 0.3, 0.9))
    K.bm_box(bm, (xc, yf + 0.15, H + 0.95), (hw + 0.1, 0.45, 0.12), mi=1)
    K.bm_box(bm, (xc, yf - 0.12, H - 0.2), (hw + 0.2, 0.28, 0.3), mi=1)
    for sx in (-1, 1):
        K.bm_box(bm, (xc + sx * (hw / 2 - 0.2), yf + hd / 2, hh / 2), (0.4, hd, hh))
        K.bm_box(bm, (xc + sx * (hw / 2 - 0.25), yf - 0.08, hh / 2 + 0.45), (0.7, 0.16, hh + 0.9), mi=1)  # pilasters
    K.bm_box(bm, (xc, yf + hd - 0.2, hh / 2), (hw, 0.4, hh))                                   # back wall
    K.bm_box(bm, (xc, yf - 0.08, hh + 0.4), (hw, 0.16, 0.8), mi=1)                             # lintel
    for x in (xc - 1.2, xc + 1.2):
        K.window(kit, B, bm, x, yf, 6.1, 1.5, 2.3, style="warm", tag="sc_bay_%d" % int(x * 10), mi_trim=1,
                 mi_glass=3)
    kit.obj("entrance_bay", bm, [M["brick"], M["stone"], M["roof"], M["glass"], M["metal"]], col="SOLID",
            bevel=0.01)
    # hallway interior: floor, ceiling, lockers both sides, trophy case at the back, fluorescent panels
    ib = K.new_bm()
    K.bm_box(ib, (xc, yf + hd / 2, 0.03), (hw - 0.8, hd, 0.06), mi=1)
    K.bm_box(ib, (xc, yf + hd / 2, hh - 0.05), (hw - 0.8, hd, 0.1), mi=2)
    kit.obj("hall_shell", ib, [M["brick"], M["floor"], M["white"]], col="DRESSING")
    lk = B.bm("sc_lockers", [M["locker"], M["metal"]], col="DRESSING", bevel=0.003)
    for sx in (-1, 1):
        xw = xc + sx * (hw / 2 - 0.4 - 0.22)
        y = yf + 1.2
        while y < yf + hd - 1.0:
            r = rng.random()
            K.bm_box(lk, (xw, y, 1.05), (0.42, 0.37, 1.9), mi=0, rand=r)
            for k in range(4):                                                     # vents
                K.bm_box(lk, (xw - sx * 0.21, y, 1.75 - k * 0.05), (0.01, 0.22, 0.015), mi=1)
            K.bm_box(lk, (xw - sx * 0.215, y + 0.12, 1.0), (0.02, 0.03, 0.14), mi=1)          # handle
            if rng.random() < 0.08:                                                # one hangs open
                K.bm_box(lk, (xw - sx * 0.4, y - 0.2, 1.05), (0.37, 0.02, 1.85), mi=0, rand=r, rot_z=0.4)
            y += 0.39
        K.bm_box(lk, (xw, yf + hd / 2, 0.06), (0.44, hd - 2.0, 0.12), mi=1)                   # plinth
    tc = K.new_bm()
    K.bm_box(tc, (xc, yf + hd - 0.6, 1.3), (2.4, 0.5, 2.0))
    kit.obj("trophy_case", tc, [M["wood"]], col="DRESSING")
    tg = K.new_bm()
    for k in range(5):
        K.bm_cyl(tg, (xc - 0.9 + 0.45 * k, yf + hd - 0.9, 1.4), 0.07, 0.3 + 0.1 * (k % 2), 8, r2=0.1)
    kit.obj("trophies", tg, [kit.mat("sc_gold", "#c8a040", 0.3, metallic=0.9)], col="DRESSING", smooth=True)
    for k in range(4):
        pb = K.new_bm()
        K.bm_box(pb, (xc, yf + 1.8 + 2.6 * k, hh - 0.12), (0.6, 1.2, 0.04))
        mat = KA.flick_mat(kit, "fluoro_%d" % k, "#eef6ff", 9.0, "#dff0ff") if k == 2 else \
            KA.emit_mat(kit, "fluoro", "#eef6ff", 9.0, "#dff0ff")
        o = K.glow_obj(kit, "fluoro_panel_%d" % k, pb, mat, smooth=False)
        if k == 2:
            o["emit_flicker"], o["phase"] = 0.95, 1.7
    lt = K.plight(kit, "hall_light", "AREA", (xc, yf + hd / 2, hh - 0.3), "#e6f0ff", 260.0, volume=0.0, keep=True,
                  size=4.0)
    lt2 = K.plight(kit, "hall_light_flicker", "POINT", (xc, yf + 1.8 + 5.2, hh - 0.4), "#e6f0ff", 60.0, radius=0.3,
                   volume=0.0, keep=True)
    lt2["emit_flicker"], lt2["phase"] = 0.95, 1.7
    # glass double doors with aluminium frames, transom, push bars
    gd = K.new_bm()
    K.bm_box(gd, (xc, yf + 0.02, hh / 2 + 0.2), (hw - 0.8, 0.02, hh + 0.4))
    kit.obj("door_glass", gd, [KA.glass_mat(kit, "sc_door", "#b8c8d0", 0.18, 0.04)], col="DRESSING")
    fr = B.bm("sc_door_frames", [M["alu"]], col="DRESSING", bevel=0.003)
    for x in (bx0 + 0.4, xc - 1.2, xc, xc + 1.2, bx1 - 0.4):
        K.bm_box(fr, (x, yf, hh / 2), (0.08, 0.12, hh))
    for z in (0.05, 2.4, hh - 0.05):
        K.bm_box(fr, (xc, yf, z), (hw - 0.8, 0.12, 0.08))
    for x in (xc - 0.6, xc + 0.6):
        K.bm_box(fr, (x, yf - 0.09, 1.05), (0.9, 0.04, 0.05))
    # steps, canopy, lettering, lamps either side
    st = K.new_bm()
    for k in range(4):
        K.bm_box(st, (xc, yf - 0.4 - 0.35 * k, 0.6 - 0.15 * (k + 1) + 0.075), (hw + 1.6 - 0.2 * k, 0.8 + 0.35 * k * 0,
                                                                                  0.15))
    K.bm_box(st, (xc, yf - 0.3, 0.3), (hw + 1.2, 0.6, 0.6))
    kit.obj("entrance_steps", st, [M["stone"]], col="DRESSING", bevel=0.01)
    cb = K.new_bm()
    K.bm_box(cb, (xc, yf - 1.3, hh + 0.95), (hw + 1.0, 2.6, 0.22))
    K.bm_box(cb, (xc, yf - 2.6, hh + 0.88), (hw + 1.0, 0.08, 0.4), mi=1)
    for sx in (-1, 1):
        K.bm_rod(cb, (xc + sx * (hw / 2 + 0.4), yf - 2.5, hh + 0.9), (xc + sx * (hw / 2 + 0.4), yf, hh + 2.3), 0.03, 6)
    kit.obj("entrance_canopy", cb, [M["metal"], M["stone"]], col="DRESSING", bevel=0.005)
    K.sign_text(kit, "school_name", "WESTBROOK HIGH SCHOOL", (xc, yf - 0.18, hh + 1.55), 0.0, 0.42, M["stone"],
                extrude=0.05, fit=hw + 3.0)
    for sx in (-1, 1):
        K.wall_lantern(kit, "door_lantern_%d" % (sx + 1), xc + sx * (hw / 2 + 0.55), yf - 0.08, 2.6, energy=30.0)
    return xc


def clock_tower(kit, K, B, M, rng, xc):
    """Brick shaft above the entrance bay, stone quoins, a lit clock face whose hands turn (wheel tags), a
    louvred belfry, a copper pyramid roof with a finial and a weathervane."""
    yc = YF + 3.0
    tw, z0, z1 = 5.2, H, H + 9.5
    bm = K.new_bm()
    K.bm_box(bm, (xc, yc, (z0 + z1) / 2), (tw, tw, z1 - z0))
    K.bm_box(bm, (xc, yc, z0 + 3.2), (tw + 0.3, tw + 0.3, 0.25), mi=1)
    K.bm_box(bm, (xc, yc, z1 + 0.15), (tw + 0.4, tw + 0.4, 0.3), mi=1)
    for sx in (-1, 1):
        for sy in (-1, 1):
            for j in range(int((z1 - z0) / 0.6)):
                off = 0.1 if j % 2 else 0.0
                K.bm_box(bm, (xc + sx * (tw / 2 - 0.2 - off), yc + sy * (tw / 2 + 0.02), z0 + 0.3 + 0.6 * j),
                         (0.5 if j % 2 else 0.4, 0.06, 0.27), mi=1)
    # belfry: an open stage on four piers with louvres, then the roof
    b0, b1 = z1 + 0.3, z1 + 3.6
    for sx in (-1, 1):
        for sy in (-1, 1):
            K.bm_box(bm, (xc + sx * (tw / 2 - 0.45), yc + sy * (tw / 2 - 0.45), (b0 + b1) / 2), (0.9, 0.9, b1 - b0))
    for side in range(4):
        a = side * math.pi / 2
        nx, ny = math.sin(a), -math.cos(a)
        for k in range(9):
            z = b0 + 0.35 + 0.3 * k
            cx_, cy_ = xc + nx * (tw / 2 - 0.5), yc + ny * (tw / 2 - 0.5)
            K.bm_box(bm, (cx_, cy_, z), (abs(ny) * (tw - 1.8) + 0.08, abs(nx) * (tw - 1.8) + 0.08, 0.05),
                     mi=4, rot_z=0.0)
    K.bm_box(bm, (xc, yc, b1 + 0.15), (tw + 0.3, tw + 0.3, 0.3), mi=1)
    ap = bm.verts.new((xc, yc, b1 + 4.5))
    hb_ = tw / 2 + 0.3
    base = [bm.verts.new((xc + sx * hb_, yc + sy * hb_, b1 + 0.3)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for k in range(4):
        f_ = bm.faces.new((base[k], base[(k + 1) % 4], ap))
        f_.material_index = 2
    K.bm_rod(bm, (xc, yc, b1 + 4.4), (xc, yc, b1 + 6.0), 0.04, 6, mi=4)
    K.bm_ball(bm, (xc, yc, b1 + 4.6), 0.18, 10, 7, mi=4)
    kit.obj("clock_tower", bm, [M["brick"], M["stone"], M["copper"], M["glass"], M["metal"]], col="DRESSING",
            bevel=0.01)
    vb = K.new_bm()
    K.bm_box(vb, (0.0, 0.0, 0.0), (1.2, 0.02, 0.02))
    K.bm_poly_slab(vb, [(0.6, -0.01, 0.0), (0.35, -0.01, 0.18), (0.35, -0.01, -0.18)], 0.02)
    vo = kit.obj("tower_vane", vb, [M["metal"]], col="DRESSING")
    vo.location = (xc, yc, b1 + 5.6)
    vo["spin"] = 0.03
    # clock face (front, facing -y) with ticks, and hands that turn
    cz = z0 + 6.0
    fy = yc - tw / 2 - 0.05
    fb = K.new_bm()
    K.bm_cyl(fb, (0, 0, 0), 1.6, 0.06, 48)
    fo = K.glow_obj(kit, "clock_face", fb, KA.emit_mat(kit, "clock_face", "#f4ecd4", 2.6, "#ffe6b0"))
    fo.location, fo.rotation_euler = (xc, fy, cz), (90.0 * D2R, 0.0, 0.0)
    rim = K.new_bm()
    for k in range(48):
        a0, a1 = 2 * math.pi * k / 48, 2 * math.pi * (k + 1) / 48
        K.bm_rod(rim, (xc + 1.68 * math.cos(a0), fy - 0.02, cz + 1.68 * math.sin(a0)),
                 (xc + 1.68 * math.cos(a1), fy - 0.02, cz + 1.68 * math.sin(a1)), 0.09, 6)
    for k in range(12):
        a = 2 * math.pi * k / 12
        L = 0.32 if k % 3 == 0 else 0.17
        K.bm_rod(rim, (xc + 1.45 * math.sin(a), fy - 0.07, cz + 1.45 * math.cos(a)),
                 (xc + (1.45 - L) * math.sin(a), fy - 0.07, cz + (1.45 - L) * math.cos(a)), 0.035, 4, mi=1)
    kit.obj("clock_rim", rim, [M["stone"], kit.mat("sc_hand", "#101010", 0.4, metallic=0.6)], col="DRESSING")
    for nm, L, wdt, turns, ang0 in (("clock_hand_hour", 0.85, 0.11, 0.004, 0.0), ("clock_hand_min", 1.3, 0.07, 0.05, 140.0)):
        hb = K.new_bm()
        K.bm_box(hb, (0.0, 0.0, L / 2 - 0.15), (0.03, wdt, L))
        K.bm_box(hb, (0.0, 0.0, L - 0.05), (0.03, wdt * 1.8, 0.16))
        ho = kit.obj(nm, hb, [kit.mat("sc_hand", "#101010", 0.4, metallic=0.6)], col="DRESSING")
        ho.location = (xc, fy - 0.12 - (0.03 if "min" in nm else 0.0), cz)
        ho.rotation_euler = (ang0 * D2R, 0.0, -90.0 * D2R)
        ho["wheel"] = turns
    K.plight(kit, "clock_light", "POINT", (xc, fy - 1.0, cz), "#ffe2a8", 60.0, radius=0.6, volume=0.3, keep=True)


def covered_walkway(kit, K, B, M, rng, xc, y0, y1):
    pb = B.bm("sc_walk_posts", [M["metal"], M["white"]], col="DRESSING", bevel=0.004)
    y = y0
    posts = []
    while y >= y1:
        for sx in (-1, 1):
            K.bm_box(pb, (xc + sx * WALK_X, y, 1.55), (0.14, 0.14, 3.1))
            K.bm_box(pb, (xc + sx * WALK_X, y, 0.06), (0.3, 0.3, 0.12))
            posts.append((xc + sx * WALK_X, y))
        y -= 4.0
    rb = K.new_bm()
    K.bm_box(rb, (xc, (y0 + y1) / 2, 3.25), (2 * WALK_X + 1.0, y0 - y1 + 0.6, 0.18))
    for sx in (-1, 1):
        K.bm_box(rb, (xc + sx * (WALK_X + 0.5), (y0 + y1) / 2, 3.15), (0.06, y0 - y1 + 0.6, 0.38), mi=1)
        K.bm_box(rb, (xc + sx * WALK_X, (y0 + y1) / 2, 3.05), (0.12, y0 - y1, 0.22), mi=0)
    kit.obj("walkway_roof", rb, [M["canopy"], M["white"]], col="DRESSING", bevel=0.004)
    for k in range(int((y0 - y1) / 6.0) + 1):
        y = y0 - 2.0 - 6.0 * k
        gb = K.new_bm()
        K.bm_box(gb, (xc, y, 3.12), (0.25, 1.2, 0.04))
        K.glow_obj(kit, "walk_light_%d" % k, gb, KA.emit_mat(kit, "walk_light", "#f0f4ff", 8.0, "#e0ecff"),
                   smooth=False)
        if k % 2 == 0:
            K.plight(kit, "walk_light_%d_l" % k, "POINT", (xc, y, 2.9), "#e8eeff", 70.0, radius=0.2, volume=0.3,
                     keep=True, shadow=False)


def chain_fence(kit, K, B, M, rng, x0, x1, y, h=3.0, gap=None):
    pb = B.bm("sc_fence_posts", [M["chain"]], col="DRESSING")
    mb = B.bm("sc_fence_mesh", [M["chain"]], col="DRESSING")
    x = x0
    while x < x1 - 0.01:
        xn = min(x1, x + 3.0)
        if gap and gap[0] < (x + xn) / 2 < gap[1]:
            x = xn
            continue
        K.bm_rod(pb, (x, y, 0.0), (x, y, h + 0.05), 0.045, 8)
        K.bm_rod(pb, (xn, y, 0.0), (xn, y, h + 0.05), 0.045, 8)
        K.bm_rod(pb, (x, y, h), (xn, y, h), 0.03, 6)
        K.bm_rod(pb, (x, y, 0.1), (xn, y, 0.1), 0.012, 4)
        s = 0.22
        n = int((xn - x) / s)
        for k in range(-int(h / s), n + 1):                                     # diamond mesh, both diagonals
            for sgn in (1, -1):
                a = Vector((x + k * s, y, 0.1)) if sgn > 0 else Vector((x + k * s, y, h))
                b = a + Vector((h - 0.1, 0.0, (h - 0.1) * sgn if sgn > 0 else -(h - 0.1)))
                # clip the diagonal to the panel
                t0, t1 = 0.0, 1.0
                dx = b.x - a.x
                if dx:
                    ta, tb = (x - a.x) / dx, (xn - a.x) / dx
                    t0, t1 = max(t0, min(ta, tb)), min(t1, max(ta, tb))
                if t1 - t0 < 0.02:
                    continue
                p, q = a.lerp(b, t0), a.lerp(b, t1)
                K.bm_rod(mb, (p.x, y + 0.02 * sgn, p.z), (q.x, y + 0.02 * sgn, q.z), 0.005, 3)
        x = xn


def floodlight_tower(kit, K, M, name, x, y, aim, flick=False, energy=2600.0):
    bm = K.new_bm()
    K.bm_rod(bm, (x, y, 0.0), (x, y, 16.0), 0.25, 10, r2=0.16)
    K.bm_box(bm, (x, y, 16.3), (3.2, 0.3, 1.8))
    for k in range(10):
        K.bm_rod(bm, (x + 0.3 * ((k % 2) * 2 - 1), y, 0.8 + 1.5 * k), (x + 0.3 * ((k % 2) * 2 - 1), y + 0.2, 0.8 + 1.5 * k),
                 0.02, 4)
    kit.obj(name, bm, [M["metal"]], col="DRESSING", bevel=0.005)
    d = Vector((aim[0] - x, aim[1] - y, aim[2] - 16.3)).normalized()
    gb = K.new_bm()
    for i in range(4):
        for j in range(2):
            K.bm_box(gb, (x - 1.2 + 0.8 * i, y + 0.2 * (1 if aim[1] > y else -1), 15.8 + 0.8 * j), (0.6, 0.06, 0.6))
    mat = KA.flick_mat(kit, name, "#e6f2ff", 16.0, "#cfe6ff") if flick else KA.emit_mat(kit, "flood", "#e6f2ff", 16.0,
                                                                                        "#cfe6ff")
    g = K.glow_obj(kit, name + "_lamps", gb, mat, smooth=False)
    lt = K.plight(kit, name + "_light", "SPOT", (x, y + 0.5 * (1 if aim[1] > y else -1), 16.0), "#d8e8ff", energy,
                  radius=0.6, volume=0.8, keep=True, rot=tuple(d.to_track_quat("-Z", "Y").to_euler()), spot=(70.0, 0.4))
    if flick:
        for o in (g, lt):
            o["emit_flicker"], o["phase"] = 0.9, 2.6
    return lt


def flagpole(kit, K, M, x, y):
    bm = K.new_bm()
    K.bm_rod(bm, (x, y, 0.0), (x, y, 11.0), 0.08, 10, r2=0.045)
    K.bm_ball(bm, (x, y, 11.08), 0.12, 10, 7)
    K.bm_cyl(bm, (x, y, 0.0), 0.9, 0.35, 8)
    K.bm_rod(bm, (x + 0.08, y, 1.2), (x + 0.08, y, 10.8), 0.006, 3)                   # halyard
    kit.obj("flagpole", bm, [M["alu"]], col="DRESSING", smooth=True)
    fb = K.new_bm()
    nu, nv = 16, 9
    L, Hf = 2.6, 1.6
    vs = []
    for i in range(nu):
        for j in range(nv):
            u, v = i / (nu - 1), j / (nv - 1)
            wave = 0.18 * u * math.sin(2.6 * math.pi * u - 0.6 + 0.8 * v) + 0.04 * u * math.sin(9 * u + 3 * v)
            vs.append(fb.verts.new((Hf * (v - 0.5), L * u, wave)))
    for i in range(nu - 1):
        for j in range(nv - 1):
            a = i * nv + j
            fb.faces.new((vs[a], vs[a + nv], vs[a + nv + 1], vs[a + 1]))
    # local X = along the pole (hinge), local Y = out along the flag, local Z = ripple
    fo = kit.obj("flag", fb, [M["flag"]], col="DRESSING", smooth=True)
    fo.location = (x + 0.08, y, 10.0)
    fo.rotation_euler = (0.0, -90.0 * D2R, -44.0 * D2R)
    fo["flap"] = 18.0


def bleachers(kit, K, B, M, rng, x0, x1, y):
    bm = B.bm("sc_bleachers", [M["wood"], M["metal"]], col="DRESSING", bevel=0.004)
    for k in range(6):
        z = 0.45 + 0.42 * k
        yy = y - 0.75 * k
        K.bm_box(bm, ((x0 + x1) / 2, yy, z), (x1 - x0, 0.32, 0.06), mi=0, rand=rng.random())
        K.bm_box(bm, ((x0 + x1) / 2, yy + 0.2, z - 0.2), (x1 - x0, 0.03, 0.36), mi=0, rand=rng.random())
    x = x0 + 0.2
    while x < x1:
        K.bm_beam(bm, (x, y + 0.2, 0.0), (x, y - 3.75, 2.55), 0.08, 0.08, mi=1)
        K.bm_beam(bm, (x, y - 3.75, 0.0), (x, y - 3.75, 3.6), 0.06, 0.06, mi=1)
        x += 2.0
    K.bm_rod(bm, (x0, y - 3.85, 3.5), (x1, y - 3.85, 3.5), 0.03, 6, mi=1)


def courtyard_lamp(kit, K, M, name, x, y, flick=False):
    bm = K.new_bm()
    K.bm_rod(bm, (x, y, 0.0), (x, y, 4.0), 0.06, 10, r2=0.05)
    K.bm_cyl(bm, (x, y, 0.0), 0.14, 0.45, 10, r2=0.08)
    K.bm_cyl(bm, (x, y, 4.35), 0.28, 0.12, 12, r2=0.04)
    kit.obj(name, bm, [M["metal"]], col="DRESSING", bevel=0.003)
    gb = K.new_bm()
    K.bm_ball(gb, (x, y, 4.15), 0.24, 12, 8)
    mat = KA.flick_mat(kit, name, "#ffe6bc", 10.0, "#ffc070") if flick else KA.emit_mat(kit, "court_globe", "#ffe6bc",
                                                                                       10.0, "#ffc070")
    g = K.glow_obj(kit, name + "_globe", gb, mat)
    lt = K.plight(kit, name + "_light", "POINT", (x, y, 4.15), "#ffcc88", 90.0, radius=0.2, volume=0.6, keep=True)
    if flick:
        for o in (g, lt):
            o["emit_flicker"], o["phase"] = 0.6, 0.9
    return lt


def planter(kit, K, B, M, rng, x, y, sx=3.0, sy=3.0, k=0):
    bm = B.bm("sc_planters", [M["brick"], M["stone"]], col="DRESSING", bevel=0.008)
    for dx, dy, wx, wy in ((0, -sy / 2, sx, 0.3), (0, sy / 2, sx, 0.3), (-sx / 2, 0, 0.3, sy), (sx / 2, 0, 0.3, sy)):
        K.bm_box(bm, (x + dx, y + dy, 0.3), (wx, wy, 0.6), mi=0, rand=rng.random())
        K.bm_box(bm, (x + dx, y + dy, 0.64), (wx + 0.08, wy + 0.08, 0.08), mi=1)
    sb = K.new_bm()
    K.bm_box(sb, (x, y, 0.45), (sx - 0.3, sy - 0.3, 0.1))
    kit.obj("planter_soil_%d" % k, sb, [KA.ground_material(kit, "sc_soil", "#1e1812", "#2a2018", "#3a2c20", 0.95,
                                                           0.6, 0.6)], col="DRESSING")


# ================================================================================================ build
def build(kit, K):
    KA.init(K)
    rng = kit.rng = random.Random(1937)
    B = K.Batch(kit)
    M = _mats(kit, K)
    # --- ground: field grass everywhere, the courtyard paving between the wings
    g = K.new_bm()
    K.bm_box(g, (0.0, 0.0, -0.25), (200.0, 180.0, 0.5))
    kit.obj("field", g, [M["grass"]], col="WALK")
    pv = K.new_bm()
    K.bm_box(pv, (0.0, 5.0, 0.03), (52.0, 34.0, 0.06))
    K.bm_box(pv, (0.0, -14.0, 0.03), (2 * WALK_X + 1.0, 6.0, 0.06))
    kit.obj("courtyard", pv, [M["paving"]], col="WALK")
    jb = B.bm("sc_joints", [kit.mat("sc_joint", "#3a3934", 0.9)], col="DRESSING")
    for k in range(-8, 9):
        K.bm_box(jb, (k * 3.0, 5.0, 0.061), (0.03, 34.0, 0.004))
    for k in range(12):
        K.bm_box(jb, (0.0, -11.5 + k * 3.0, 0.061), (52.0, 0.03, 0.004))
    # --- buildings: main block with the entrance bay in the middle, two wings turned to face the courtyard
    bay = (-3.0, 3.0)
    block(kit, K, B, M, rng, "main_block_w", -27.0, bay[0], YF, 14.0, H)
    block(kit, K, B, M, rng, "main_block_e", bay[1], 27.0, YF, 14.0, H, tagp="e")
    xc = entrance(kit, K, B, M, rng, bay[0], bay[1])
    clock_tower(kit, K, B, M, rng, xc)
    # west wing (gym): faces +x; built facing -y along x then turned by +90 deg about its front-centre
    KA.turned(kit, (-26.0, 9.0, 0.0), 90.0, lambda Bp: block(kit, K, Bp, M, rng, "gym_wing", -26.0 - 11.0,
                                                               -26.0 + 11.0, 9.0, 14.0, 10.0, tagp="g"))
    KA.turned(kit, (26.0, 9.0, 0.0), -90.0, lambda Bp: block(kit, K, Bp, M, rng, "science_wing", 26.0 - 11.0,
                                                               26.0 + 11.0, 9.0, 14.0, H, tagp="s"))
    K.sign_text(kit, "gym_sign", "GYMNASIUM", (-25.8, 9.0, 9.0), 90.0, 0.55, M["stone"], extrude=0.05)
    # --- courtyard dressing
    flagpole(kit, K, M, 17.5, 3.5)
    for k, (x, y) in enumerate(((-15.0, 13.0), (15.0, 13.0), (-15.0, -3.0), (15.0, -3.0))):
        planter(kit, K, B, M, rng, x, y, k=k)
        KA.bare_tree(kit, B, "court_tree_%d" % k, x, y, h=rng.uniform(6.5, 8.0), seed=20 + k, spread=0.9)
    for k, (x, y, yaw) in enumerate(((-15.0, 10.6, 0.0), (15.0, 10.6, 0.0), (-11.8, -3.0, 90.0), (11.8, -3.0, -90.0),
                                     (-6.5, 18.5, 0.0), (6.5, 18.5, 0.0))):
        K.bench(kit, "bench_%d" % k, x, y, yaw)
    rb = K.new_bm()                                                      # bike rack
    for k in range(7):
        x = 7.0 + 0.7 * k
        K.bm_rod(rb, (x, 19.2, 0.0), (x, 19.2, 0.8), 0.025, 6)
        K.bm_rod(rb, (x, 19.2, 0.8), (x, 20.2, 0.8), 0.025, 6)
        K.bm_rod(rb, (x, 20.2, 0.8), (x, 20.2, 0.0), 0.025, 6)
    kit.obj("bike_rack", rb, [M["alu"]], col="DRESSING")
    lamps = []
    for k, (x, y) in enumerate(((-8.0, 2.0), (14.5, 0.0), (-8.0, 15.0), (8.0, 16.5), (-20.0, 5.0), (20.5, 9.5))):
        lamps.append(courtyard_lamp(kit, K, M, "court_lamp_%d" % k, x, y, flick=(k == 4)))
    for k in range(3):                                                  # litter bins by the benches
        K.litter_bin(kit, "bin_%d" % k, (-17.0, 17.0, 4.0)[k], (10.6, 10.6, 18.6)[k])
    # --- covered walkway from the steps south to the field gate
    covered_walkway(kit, K, B, M, rng, 0.0, YF - 3.2, -12.0)
    # --- field: chain-link fence with a gate, field markings, goals, bleachers, floodlights
    chain_fence(kit, K, B, M, rng, -36.0, 36.0, FENCE_Y, gap=(-3.0, 3.0))
    gp = K.new_bm()                                                     # gate leaves standing open
    for sx in (-1, 1):
        x = sx * 3.0
        K.bm_rod(gp, (x, FENCE_Y, 0.0), (x, FENCE_Y - 2.4, 0.0 + 0.02), 0.03, 6)
        K.bm_rod(gp, (x, FENCE_Y, 2.2), (x, FENCE_Y - 2.4, 2.2), 0.03, 6)
        K.bm_rod(gp, (x, FENCE_Y - 2.4, 0.0), (x, FENCE_Y - 2.4, 2.2), 0.03, 6)
    kit.obj("field_gate", gp, [M["chain"]], col="DRESSING")
    ln = B.bm("sc_field_lines", [M["paint"]], col="DRESSING")
    for y in (-22.0, -78.0):
        K.bm_box(ln, (0.0, y, 0.01), (48.0, 0.12, 0.02))
    for x in (-24.0, 24.0):
        K.bm_box(ln, (x, -50.0, 0.01), (0.12, 56.0, 0.02))
    for k in range(1, 10):
        K.bm_box(ln, (0.0, -22.0 - 5.6 * k, 0.01), (48.0, 0.1, 0.02))
    gl = K.new_bm()
    for y in (-23.0,):
        K.bm_rod(gl, (0.0, y, 0.0), (0.0, y, 3.0), 0.09, 8)
        K.bm_rod(gl, (-2.8, y, 3.0), (2.8, y, 3.0), 0.08, 8)
        for sx in (-1, 1):
            K.bm_rod(gl, (sx * 2.8, y, 3.0), (sx * 2.8, y, 9.0), 0.06, 8)
    kit.obj("goal_post", gl, [kit.mat("sc_goal", "#d8c040", 0.45, metallic=0.3)], col="DRESSING")
    bleachers(kit, K, B, M, rng, -34.0, -22.0, -20.0)
    bleachers(kit, K, B, M, rng, 22.0, 34.0, -20.0)
    floodlight_tower(kit, K, M, "flood_sw", -30.0, -28.0, (0.0, -40.0, 0.0))
    floodlight_tower(kit, K, M, "flood_se", 30.0, -28.0, (0.0, -40.0, 0.0), flick=True)
    floodlight_tower(kit, K, M, "flood_nw", -32.0, -12.0, (-4.0, 4.0, 0.0), energy=1600.0)
    floodlight_tower(kit, K, M, "flood_ne", 32.0, -12.0, (4.0, 4.0, 0.0), energy=1600.0)
    # --- behind the school: roof units, a radio mast, treeline, hills, the town
    ru = B.bm("sc_roof_units", [M["metal"]], col="DRESSING", bevel=0.01)
    for x in (-18.0, -10.0, 12.0, 20.0):
        K.bm_box(ru, (x, YF + 8.0, H + 0.7), (2.2, 1.6, 1.4), rand=rng.random())
    mb = K.new_bm()
    mx, my = 30.0, 70.0
    for k in range(3):
        a = 2 * math.pi * k / 3
        K.bm_rod(mb, (mx + 1.0 * math.cos(a), my + 1.0 * math.sin(a), 0.0), (mx + 0.25 * math.cos(a),
                                                                            my + 0.25 * math.sin(a), 38.0), 0.06, 5)
    for j in range(18):
        z = 1.0 + 2.1 * j
        r = 1.0 - 0.75 * z / 38.0
        for k in range(3):
            a, b2 = 2 * math.pi * k / 3, 2 * math.pi * (k + 1) / 3
            K.bm_rod(mb, (mx + r * math.cos(a), my + r * math.sin(a), z), (mx + r * math.cos(b2), my + r * math.sin(b2),
                                                                          z + 1.0), 0.025, 3)
    kit.obj("radio_mast", mb, [M["metal"]], col="DRESSING")
    for k, z in enumerate((20.0, 38.4)):
        bb = K.new_bm()
        K.bm_ball(bb, (mx, my, z), 0.3, 10, 7)
        o = K.glow_obj(kit, "mast_beacon_%d" % k, bb, KA.flick_mat(kit, "mast_%d" % k, "#ff5a40", 20.0, "#ff2a1a"))
        o["blink"], o["phase"] = 2.4, 0.6 * k
    lt = K.plight(kit, "mast_light", "POINT", (mx, my, 38.6), "#ff3020", 150.0, radius=0.1, volume=0.4, keep=True)
    lt["blink"] = 2.4
    for k in range(10):
        x = rng.uniform(-45.0, 45.0)
        y = rng.uniform(40.0, 52.0)
        KA.conifer(kit, B, "school_pine_%d" % k, x, y, h=rng.uniform(10.0, 15.0), r=rng.uniform(2.8, 3.8),
                   mat_key="pine", seed=50 + k)
    for k, (x, y) in enumerate(((-42.0, 10.0), (42.0, 12.0), (-44.0, -8.0), (44.0, -6.0))):
        KA.bare_tree(kit, B, "side_oak_%d" % k, x, y, h=rng.uniform(9.0, 12.0), seed=60 + k)
    KA.treeline(kit, "treeline_n", -95.0, 95.0, 60.0, 10.0, (10.0, 16.0), seed=11, mat_key="oak")
    KA.treeline(kit, "treeline_s", -95.0, 95.0, -95.0, 8.0, (9.0, 14.0), seed=12, mat_key="pine")

    def hill(x, y):
        u = max(0.0, (y - 68.0) / 32.0)
        return -0.5 + 20.0 * u ** 1.2 + 5.0 * math.sin(x * 0.035 + 1.0) * u
    KA.far_hills(kit, "far_hills", -110.0, 110.0, 68.0, 100.0, hill, "#121822")
    KA.far_cottages(kit, B, "town_roofs", 12, (-95.0, 95.0), (72.0, 92.0), hill, seed=13, lit=0.6)
    for k, (cc, s) in enumerate((((0.0, -40.0, 1.0), (90.0, 50.0, 2.0)), ((0.0, 60.0, 2.0), (200.0, 30.0, 4.0)))):
        K.fog_bank(kit, "haze_%d" % k, cc, s, density=0.05, drift=2.0)
    KA.moon_sky(kit, (0.0, 0.0, 0.0), 200.0, 26.0, dist=95.0, seed=15, moon_r=2.8, sun_energy=0.45)
    B.flush()
    # --- anchors (the stilt walker stands in the courtyard at ~(10, 7))
    kit.spawn("walkway_mid", (-1.2, -6.0, 0.06), 0.0)
    kit.spawn("courtyard_sw", (-5.0, -1.0, 0.06), 20.0)
    kit.spawn("steps", (1.5, 18.0, 0.06), 180.0)
    kit.spawn("gate", (0.5, -14.5, 0.06), 0.0)
    kit.spawn("walk_east", (4.6, -5.0, 0.06), 25.0)
    kit.spawn("bench_w", (-13.0, 5.0, 0.06), 60.0)
    kit.waypoint("crane_establish", (-14.0, -44.0, 18.0), (0.0, 20.0, 9.0), 24)
    kit.waypoint("field_glide", (6.0, -30.0, 1.8), (-6.0, 22.0, 6.0), 26)
    kit.waypoint("low_hero", (8.0, -6.0, 0.35), (10.0, 7.0, 5.0), 20)
    kit.waypoint("ots_walkway", (3.3, -8.6, 2.0), (10.0, 7.0, 4.8), 30)
    kit.waypoint("reveal_flag", (23.0, -5.0, 2.0), (10.0, 7.5, 5.2), 22)
    kit.waypoint("tower_wide", (14.0, -8.0, 7.0), (0.0, 22.0, 13.0), 22)
    rules = [("walker clearing", (6.0, 2.5, 0.3), (14.0, 11.0, 8.0), "SOLID")]
    sights = [("low -> walker", kit.waypoints["low_hero"]["pos"], (10.0, 7.0, 5.5)),
              ("ots -> walker", kit.waypoints["ots_walkway"]["pos"], (10.0, 7.0, 5.0))]
    K.audit(kit, rules, sights)
    return {"name": "1930s brick high school courtyard, moonlit, after the game", "recommended_lighting":
            "moonlit_night"}
