"""neon_diner_street: a rain-wet small-town main street at dusk. Road along x (y -6..6, z 0), sidewalks at
z 0.15. The SOUTH frontage faces +y (so the cameras look south into the last orange of the sky): a chrome
streamline diner (red enamel bands, fluted chrome skirt, a ribbon of big windows with lit booths, a counter
and stools inside, a barrel roof with a rooftop DINER neon sign and a spinning coffee cup), brick shops with
striped awnings, display windows and a fire escape, and a motel with a flickering arrow sign. Opposite:
telegraph poles with sagging wires, cobra-head street lights, a flashing amber signal on a mast arm, parked
cars on both curbs, hydrants, a mailbox, news boxes, steam from a manhole, a skyline with a water tower and a
blinking radio mast. The ghost drifts down the middle of the road."""
from __future__ import annotations

import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(__file__))
import _kit_a as KA  # noqa: E402
from mathutils import Vector  # noqa: E402

D2R = math.pi / 180.0


def _mats(kit, K):
    M = {}
    M["asphalt"] = kit.wet(KA.ground_material(kit, "st_asphalt", "#16171a", "#222326", "#2f2f31", 0.55, 0.5, 0.3,
                                              speck="#3d3b38"), 0.85, 0.65, 0.45)
    M["walk"] = kit.wet(kit.mat("st_sidewalk", "#6e6a64", 0.7, kind="tiles", tile=1.5, bump=0.3, macro=0.6, grime=0.6,
                                rand_tint=0.2), 0.7, 0.45, 0.4)
    M["curb"] = kit.mat("st_curb", "#77736b", 0.75, kind="stone", tile=1.2, bump=0.3, grime=0.6)
    M["paint_y"] = kit.mat("st_paint_yellow", "#c9a032", 0.6, kind="stone", tile=0.6, bump=0.1, grime=0.7)
    M["paint_w"] = kit.mat("st_paint_white", "#c8c6bc", 0.6, kind="stone", tile=0.6, bump=0.1, grime=0.7)
    M["enamel_red"] = kit.mat("st_enamel_red", "#a3161c", 0.28, kind="rust", tile=1.2, bump=0.1, metallic=0.1,
                              wear=0.25, world=False)
    M["enamel_cream"] = kit.mat("st_enamel_cream", "#e6dcc2", 0.3, kind="rust", tile=1.2, bump=0.1, wear=0.3)
    M["chrome"] = kit.mat("st_chrome", "#d9dde2", 0.12, metallic=1.0)
    M["steel"] = kit.mat("st_steel", "#9aa0a6", 0.3, kind="rust", tile=1.0, bump=0.2, metallic=0.8, wear=0.3)
    M["vinyl"] = kit.mat("st_vinyl", "#b3161f", 0.35, rand_tint=0.3, kind="fabric", tile=0.2, bump=0.15,
                         palette=["#b3161f", "#a0141c", "#c22028"])
    M["formica"] = kit.mat("st_formica", "#d9cfb3", 0.3, kind="stone", tile=0.4, bump=0.05)
    M["checker_b"] = kit.mat("st_tile_black", "#1a1a1c", 0.25)
    M["checker_w"] = kit.mat("st_tile_white", "#e8e4da", 0.25)
    M["brick"] = kit.mat("st_brick", "#7a3b2e", 0.85, kind="brick", tile=1.0, bump=0.4, streaks=0.6, streak_period=3.0,
                         rand_tint=0.2, palette=["#7a3b2e", "#5f4a3c", "#8a5540", "#6a2f2a"])
    M["stucco"] = kit.mat("st_stucco", "#c9b48a", 0.8, kind="stucco", tile=1.0, bump=0.3, streaks=0.8,
                          streak_period=2.6, streak_offset=0.3, palette=["#c9b48a", "#8fa6a0", "#b98a6e"],
                          rand_tint=0.2)
    M["trim"] = K.fgm(kit, "trim")
    M["sign_dark"] = K.fgm(kit, "sign_dark")
    M["glass_dark"] = K.fgm(kit, "glass_dark")
    M["glass"] = KA.glass_mat(kit, "diner", "#a8c0cc", 0.16)
    M["fluor"] = KA.emit_mat(kit, "fluorescent", "#eef8ff", 9.0, "#d8f0ff")
    M["shop_glow"] = kit.mat("st_shop_interior", "#ffe2b8", 0.5, emit=3.5, emit_color="#ffc98a", emit_rand=0.5,
                             emit_palette=["#ffd7a0", "#fff0d8", "#ffcf8a", "#e8f0ff"])
    M["iron"] = K.fgm(kit, "iron_dark")
    return M


# ------------------------------------------------------------------------------------------------ the diner
def diner(kit, K, B, M, rng, xc=0.0, yf=-11.0):
    """Streamline diner facing +y with its front on y = yf (built in a yaw-180 frame: local -y is +y)."""
    f = K.LF((xc, yf, 0.0), 180.0)
    D, half, R = 5.2, 6.4, 2.6
    cy = D / 2
    # --- plinth, rounded ends, back wall
    pb = K.new_bm()
    f.box(pb, (0, cy, 0.25), (2 * half, D, 0.5))
    for sx in (-1, 1):
        K.bm_cyl(pb, f.p((sx * half, cy, 0.0)), R + 0.05, 0.5, 28)
    kit.obj("diner_plinth", pb, [M["brick"]], bevel=0.01)
    eb = K.new_bm()
    for sx in (-1, 1):
        K.bm_cyl(eb, f.p((sx * half, cy, 0.5)), R, 3.1, 36)
        for z0, h, mi in ((0.55, 0.62, 2), (2.75, 0.22, 1), (3.05, 0.08, 2), (3.25, 0.08, 2), (3.52, 0.12, 2)):
            K.bm_cyl(eb, f.p((sx * half, cy, z0)), R + 0.03, h, 36, mi=mi)
    f.box(eb, (0, D - 0.1, 2.05), (2 * half, 0.2, 3.1))
    kit.obj("diner_ends", eb, [M["enamel_cream"], M["enamel_red"], M["chrome"]], bevel=0.008)
    # --- front: fluted chrome skirt, window band with chrome mullions, red enamel band with chrome speed lines
    fb = K.new_bm()
    f.box(fb, (0, 0.08, 0.86), (2 * half, 0.16, 0.72), mi=0)
    x = -half + 0.05
    while x < half:
        f.rod(fb, (x, -0.02, 0.55), (x, -0.02, 1.18), 0.022, 6, mi=2)
        x += 0.085
    f.box(fb, (0, 0.08, 3.12), (2 * half, 0.16, 0.95), mi=1)
    for z in (2.82, 3.0, 3.18):
        f.box(fb, (0, -0.01, z), (2 * half + 0.02, 0.04, 0.035), mi=2)
    f.box(fb, (0, -0.03, 2.66), (2 * half + 0.1, 0.12, 0.08), mi=2)                       # head
    f.box(fb, (0, -0.05, 1.22), (2 * half + 0.1, 0.18, 0.06), mi=2)                       # sill
    bays = 8
    for k in range(bays + 1):
        xx = -half + k * 2 * half / bays
        if abs(xx) < 0.9:
            continue
        f.box(fb, (xx, 0.02, 1.94), (0.09, 0.1, 1.44), mi=2)
    f.box(fb, (0, -0.01, 3.62), (2 * half + 0.2, 0.25, 0.14), mi=2)                       # cornice
    kit.obj("diner_front", fb, [M["enamel_cream"], M["enamel_red"], M["chrome"]], bevel=0.006)
    gb = K.new_bm()
    f.box(gb, (0, 0.06, 1.94), (2 * half, 0.02, 1.42))
    go = kit.obj("diner_glass", gb, [M["glass"]], col="DRESSING")
    go.visible_shadow = False
    # --- barrel roof + conical end caps
    rb = K.new_bm()
    n = 12
    for k in range(n):
        y0, y1 = D * k / n, D * (k + 1) / n
        z0, z1 = 3.62 + 0.75 * math.sin(math.pi * y0 / D), 3.62 + 0.75 * math.sin(math.pi * y1 / D)
        f.slab(rb, [(half, y0, z0), (half, y1, z1), (-half, y1, z1), (-half, y0, z0)][::-1], 0.1)
    for sx in (-1, 1):
        K.bm_cyl(rb, f.p((sx * half, cy, 3.58)), R + 0.12, 0.72, 36, r2=0.5)
    kit.obj("diner_roof", rb, [M["steel"]], col="DRESSING", bevel=0.01)
    # --- interior: checker floor, booths, counter + stools, back bar, ceiling tubes
    ib = K.new_bm()
    s = 0.42
    nx, ny = int(2 * half / s), int((D - 0.3) / s)
    for i in range(nx):
        for j in range(ny):
            f.box(ib, (-half + (i + 0.5) * s, 0.2 + (j + 0.5) * s, 0.52), (s, s, 0.04), mi=(i + j) % 2)
    kit.obj("diner_floor", ib, [M["checker_b"], M["checker_w"]], col="DRESSING")
    bb = K.new_bm()
    for k in range(bays):
        xx = -half + (k + 0.5) * 2 * half / bays
        if abs(xx) < 0.9:
            continue
        f.box(bb, (xx, 0.65, 1.25), (0.72, 0.62, 0.05), mi=1)                             # table
        f.rod(bb, (xx, 0.65, 0.55), (xx, 0.65, 1.22), 0.04, 8, mi=2)
        for sx in (-1, 1):
            f.box(bb, (xx + sx * 0.6, 0.65, 0.98), (0.42, 1.0, 0.14), mi=0, rand=rng.random())
            f.box(bb, (xx + sx * 0.8, 0.65, 1.38), (0.12, 1.0, 0.72), mi=0, rand=rng.random())
        for j in range(rng.randint(1, 3)):                                                # cups, napkin boxes
            cx, cyy = xx + rng.uniform(-0.25, 0.25), 0.65 + rng.uniform(-0.2, 0.2)
            f.rod(bb, (cx, cyy, 1.27), (cx, cyy, 1.37), 0.04, 8, mi=1)
    f.box(bb, (0, 3.5, 1.05), (2 * half - 1.2, 0.55, 1.1), mi=3)                          # counter
    f.box(bb, (0, 3.45, 1.63), (2 * half - 1.0, 0.7, 0.06), mi=1)
    f.box(bb, (0, 3.2, 0.62), (2 * half - 1.2, 0.05, 0.08), mi=2)
    for k in range(13):                                                                    # stools
        xx = -half + 1.0 + k * (2 * half - 2.0) / 12
        f.rod(bb, (xx, 2.75, 0.55), (xx, 2.75, 1.15), 0.035, 8, mi=2)
        f.rod(bb, (xx, 2.75, 1.15), (xx, 2.75, 1.26), 0.2, 14, mi=0)
    f.box(bb, (0, D - 0.32, 2.2), (2 * half - 1.0, 0.25, 0.04), mi=2)                     # back shelves
    f.box(bb, (0, D - 0.32, 2.7), (2 * half - 1.0, 0.25, 0.04), mi=2)
    for k in range(5):
        f.rod(bb, (-3.5 + 1.7 * k, D - 0.35, 1.64), (-3.5 + 1.7 * k, D - 0.35, 2.15), 0.16, 12, mi=2)
    f.box(bb, (0, 0.2, 3.5), (2 * half, D - 0.4, 0.06), mi=1)                             # ceiling
    kit.obj("diner_interior", bb, [M["vinyl"], M["formica"], M["chrome"], M["enamel_red"]], col="DRESSING",
            bevel=0.006)
    pie = K.new_bm()
    f.box(pie, (2.6, 3.4, 1.9), (1.4, 0.5, 0.45))
    K.glow_obj(kit, "diner_pie_case", pie, KA.emit_mat(kit, "pie_case", "#fff0d6", 4.0, "#ffe2b0"), smooth=False)
    tb = K.new_bm()
    for j, yy in enumerate((1.2, 3.0)):
        for k in range(4):
            f.box(tb, (-4.5 + 3.0 * k, yy, 3.44), (1.8, 0.12, 0.05))
    K.glow_obj(kit, "diner_tubes", tb, M["fluor"], smooth=False)
    for k, xx in enumerate((-3.6, 0.0, 3.6)):
        K.plight(kit, "diner_inner_%d" % k, "AREA", f.p((xx, 2.4, 3.35)), "#e8f4ff", 140.0, volume=0.0, keep=True,
                 size=2.2, rot=(0, 0, 0))
    K.plight(kit, "diner_window_spill", "AREA", f.p((0.0, -0.4, 2.0)), "#fff0dc", 260.0, volume=0.0, keep=True,
             size=10.0, rot=(-math.pi / 2, 0, 0))
    # --- vestibule with a lit door, OPEN neon, steps
    vb = K.new_bm()
    f.box(vb, (0, -0.55, 1.75), (1.9, 1.1, 0.1), mi=0)
    f.box(vb, (0, -0.55, 3.0), (2.0, 1.2, 0.14), mi=1)
    for sx in (-1, 1):
        f.box(vb, (sx * 0.9, -0.55, 1.75), (0.12, 1.1, 2.5), mi=0)
    f.box(vb, (0, -0.6, 0.42), (2.2, 1.3, 0.16), mi=2)
    f.box(vb, (0, -1.4, 0.24), (2.4, 0.5, 0.18), mi=2)
    kit.obj("diner_vestibule", vb, [M["chrome"], M["enamel_red"], M["curb"]], bevel=0.008)
    db = K.new_bm()
    f.box(db, (0, -1.08, 1.6), (1.0, 0.03, 2.1))
    K.glow_obj(kit, "diner_door_glow", db, KA.emit_mat(kit, "door_glow", "#fff1dc", 3.0, "#ffe6c0"), smooth=False)
    K.sign_text(kit, "diner_open", "OPEN", f.p((-2.2, -0.08, 2.25)), 180.0, 0.32, K.fgm(kit, "neon_cyan"),
                col="PRACTICAL", outline=0.012)
    K.plight(kit, "diner_open_light", "POINT", f.p((-2.2, -0.5, 2.25)), "#46e6ff", 8.0, radius=0.1, volume=0.4,
             keep=True)
    # --- rooftop sign: steel frame, DINER neon letters, red neon border, chase bulbs
    sb = K.new_bm()
    for xx in (-3.2, 3.2):
        f.beam(sb, (xx, 1.5, 4.2), (xx, 1.5, 6.6), 0.12, 0.12)
        f.beam(sb, (xx, 1.5, 4.25), (xx, 2.6, 4.2), 0.08, 0.08)
    f.box(sb, (0, 1.55, 5.45), (7.0, 0.18, 1.7), mi=1)
    kit.obj("diner_sign_frame", sb, [M["iron"], M["sign_dark"]], col="DRESSING", bevel=0.01)
    K.sign_text(kit, "diner_neon", "DINER", f.p((0, 1.4, 5.45)), 180.0, 1.25, K.fgm(kit, "neon_red"),
                col="PRACTICAL", outline=0.035, fit=6.0, flicker_char=3,
                flicker_mat=K.flicker_mat(kit, "diner_E", "neon_red"))
    border = [f.p(p) for p in ((-3.4, 1.42, 4.65), (3.4, 1.42, 4.65), (3.4, 1.42, 6.25), (-3.4, 1.42, 6.25),
                               (-3.4, 1.42, 4.65))]
    KA.neon_tube(kit, "diner_neon_border", border, K.fgm(kit, "neon_cyan"), 0.025)
    for k, xx in enumerate((-2.0, 2.0)):
        K.plight(kit, "diner_neon_light_%d" % k, "POINT", f.p((xx, 0.6, 5.4)), "#ff2a3a", 60.0, radius=0.3,
                 volume=0.5, keep=True)
    for k in range(18):                                                      # chase bulbs under the sign
        bbm = K.new_bm()
        p = f.p((-3.4 + k * 6.8 / 17, 1.42, 4.5))
        K.bm_ball(bbm, p, 0.05, 8, 6)
        ob = K.glow_obj(kit, "diner_chase_%d" % k, bbm, KA.flick_mat(kit, "chase_%d" % k, "#fff0c8", 9.0, "#ffc060"))
        ob["blink"], ob["phase"] = 1.2, -k * 1.2 / 6.0
    # --- spinning coffee cup on a pole at the left end
    pb = K.new_bm()
    p0 = f.p((-half - 1.2, cy, 0.0))
    K.bm_cyl(pb, p0, 0.12, 7.0, 10)
    kit.obj("cup_pole", pb, [M["chrome"]], bevel=0.004)
    cb = K.new_bm()
    K.bm_cyl(cb, (0, 0, 0), 0.75, 1.1, 24, r2=0.95)
    K.bm_cyl(cb, (0, 0, 1.06), 0.88, 0.06, 24, mi=1)
    for k in range(12):
        a0, a1 = math.pi * (k / 12 - 0.5), math.pi * ((k + 1) / 12 - 0.5)
        K.bm_rod(cb, (0.9 + 0.35 * math.cos(a0), 0, 0.55 + 0.35 * math.sin(a0)),
                 (0.9 + 0.35 * math.cos(a1), 0, 0.55 + 0.35 * math.sin(a1)), 0.07, 8)
    cup = kit.obj("coffee_cup_sign", cb, [M["enamel_cream"], KA.mat(kit, "coffee", "#2a1408", 0.15)], col="DRESSING",
                  smooth=True)
    cup.location = (p0[0], p0[1], 7.0)
    cup["spin"] = 0.12
    nb = K.new_bm()
    K.bm_cyl(nb, (p0[0], p0[1], 6.95), 1.0, 0.06, 32)
    K.glow_obj(kit, "cup_ring_neon", nb, K.fgm(kit, "neon_pink"))
    K.plight(kit, "cup_light", "POINT", (p0[0], p0[1] + 0.8, 6.6), "#ff5fc8", 30.0, radius=0.3, volume=0.5, keep=True)


# ------------------------------------------------------------------------------------------------ shops, motel
def shop(kit, K, M, rng, name, x0, x1, label, h=7.4, wall="brick", fire_escape=False, tv=False, yf=0.0,
         lamp=True):
    """Two-storey storefront built facing -y at y = 0 (KA.turned flips it to face +y at the south frontage):
    cornice and parapet, display windows with a lit interior and shelves, recessed door, sign band with raised
    letters, a striped awning, sash windows above (K.window), downpipe, optional iron fire escape."""
    def build(B):
        bm = K.new_bm()
        w = x1 - x0
        xc = (x0 + x1) / 2
        K.bm_box(bm, (xc, yf + 5.0, h / 2), (w, 10.0, h))
        K.bm_box(bm, (xc, yf - 0.12, h - 0.25), (w + 0.2, 0.24, 0.3), mi=1)                 # cornice
        K.bm_box(bm, (xc, yf - 0.06, h - 0.6), (w, 0.12, 0.16), mi=1)
        for k in range(int(w / 0.45)):                                                      # dentils
            K.bm_box(bm, (x0 + 0.2 + k * 0.45, yf - 0.1, h - 0.48), (0.16, 0.12, 0.12), mi=1)
        K.bm_box(bm, (xc, yf - 0.08, 3.55), (w, 0.16, 0.14), mi=1)                           # sign band
        K.bm_box(bm, (xc, yf - 0.04, 3.2), (w - 0.6, 0.08, 0.7), mi=2)
        for xx in (x0 + 0.2, x1 - 0.2):                                                      # pilasters
            K.bm_box(bm, (xx, yf - 0.1, 1.7), (0.4, 0.2, 3.4), mi=1)
        dw = 1.1
        dx = x0 + 0.9 if rng.random() < 0.5 else x1 - 0.9 - dw
        K.bm_box(bm, (dx + dw / 2, yf - 0.01, 1.2), (dw, 0.04, 2.4), mi=3)                   # recessed door
        win_x0, win_x1 = (dx + dw + 0.25, x1 - 0.45) if dx < xc else (x0 + 0.45, dx - 0.25)
        K.bm_box(bm, ((win_x0 + win_x1) / 2, yf - 0.06, 0.35), (win_x1 - win_x0 + 0.1, 0.14, 0.7), mi=1)  # stall riser
        for xx in (win_x0, (win_x0 + win_x1) / 2, win_x1):
            K.bm_box(bm, (xx, yf - 0.06, 1.85), (0.08, 0.1, 2.3), mi=1)
        K.bm_box(bm, ((win_x0 + win_x1) / 2, yf - 0.06, 3.0), (win_x1 - win_x0, 0.1, 0.08), mi=1)
        gb = B.bm("st_shop_glow", [M["shop_glow"]], col="PRACTICAL", shadow=False)
        K.bm_box(gb, ((win_x0 + win_x1) / 2, yf + 0.9, 1.9), (win_x1 - win_x0, 0.04, 2.2), rand=rng.random())
        sh = B.bm("st_shop_shelves", [M["sign_dark"], M["trim"]])
        for zz in (1.0, 1.6, 2.2):
            K.bm_box(sh, ((win_x0 + win_x1) / 2, yf + 0.7, zz), (win_x1 - win_x0 - 0.2, 0.3, 0.04))
            xx = win_x0 + 0.2
            while xx < win_x1 - 0.2:
                hh = rng.uniform(0.12, 0.35)
                K.bm_box(sh, (xx, yf + 0.7, zz + hh / 2 + 0.02), (rng.uniform(0.08, 0.2), 0.15, hh), mi=1,
                         rand=rng.random())
                xx += rng.uniform(0.15, 0.32)
        gl = B.bm("st_shop_glass", [M["glass"]], shadow=False)
        K.bm_box(gl, ((win_x0 + win_x1) / 2, yf - 0.02, 1.85), (win_x1 - win_x0, 0.02, 2.3))
        nwin = max(2, int(w / 2.2))
        for k in range(nwin):
            xx = x0 + w * (k + 0.5) / nwin
            style = rng.choice(["warm", "dark", "blinds", "dark", "warm"])
            if tv and k == 0:
                style = "flicker"
            K.window(kit, B, bm, xx, yf, 5.2, w=1.0, h=1.5, style=style,
                     shutters=None, tag="%s_%d" % (name, k))
        K.downpipe(bm, x1 - 0.3, yf - 0.12, yf, h - 0.3, 1)
        ob = kit.obj(name, bm, [M[wall], M["trim"], M["sign_dark"], M["glass_dark"]], bevel=0.01)
        K.sign_text(kit, name + "_sign", label, (xc, yf - 0.1, 3.2), 0.0, 0.42, K.fgm(kit, "letters_white"),
                    extrude=0.03, fit=w - 1.2)
        K.awning(kit, name + "_awning", (win_x0 + win_x1) / 2, yf, 2.95, win_x1 - win_x0 + 0.4, depth=1.1, drop=0.55,
                 flap=2.5)
        if lamp:
            K.wall_lantern(kit, name + "_lamp", dx + dw / 2, yf, 2.75, energy=10.0)
        if fire_escape:
            fe = K.new_bm()
            for zz in (4.1, 6.2):
                K.bm_box(fe, (xc, yf - 0.6, zz), (2.8, 1.2, 0.04))
                for xx in (xc - 1.4, xc + 1.4):
                    K.bm_rod(fe, (xx, yf - 1.2, zz), (xx, yf - 1.2, zz + 0.95), 0.015, 6)
                K.bm_beam(fe, (xc - 1.4, yf - 1.2, zz + 0.95), (xc + 1.4, yf - 1.2, zz + 0.95), 0.03, 0.03)
                n = 18
                for i in range(n + 1):
                    K.bm_rod(fe, (xc - 1.4 + 2.8 * i / n, yf - 1.2, zz), (xc - 1.4 + 2.8 * i / n, yf - 1.2, zz + 0.95),
                             0.008, 4)
                K.bm_beam(fe, (xc - 1.4, yf - 1.2, zz), (xc - 1.4, yf, zz - 0.8), 0.04, 0.04)
            for k in range(9):                                                               # the ladder
                K.bm_rod(fe, (xc + 0.9, yf - 0.9, 4.1 + k * 0.23), (xc + 1.3, yf - 0.9, 4.1 + k * 0.23), 0.012, 4)
            for xx in (xc + 0.9, xc + 1.3):
                K.bm_rod(fe, (xx, yf - 0.9, 4.1), (xx, yf - 0.9, 6.2), 0.015, 4)
            kit.obj(name + "_fire_escape", fe, [M["iron"]], col="DRESSING", bevel=0.002)
        return ob
    return build


def motel(kit, K, B, M, rng, x0=34.0, yf=-12.0):
    """Single-storey motel facing +y: numbered doors with lit windows (one TV flickers), a walkway roof on posts,
    ice machine, and the tall arrow sign: MOTEL in neon, VACANCY that stutters, chasing bulbs round the arrow."""
    f = K.LF((x0, yf, 0.0), 180.0)
    L = 22.0
    bm = K.new_bm()
    f.box(bm, (-L / 2, 3.0, 1.6), (L, 6.0, 3.2), mi=0, rand=rng.random())
    f.box(bm, (-L / 2, 2.6, 3.3), (L + 0.6, 6.8, 0.2), mi=1)
    for k in range(9):                                                       # doors, windows, numbers
        xx = -L + 1.4 + k * 2.4
        f.box(bm, (xx, -0.02, 1.05), (0.9, 0.05, 2.1), mi=2, rand=rng.random())
        f.box(bm, (xx + 0.95, -0.03, 1.6), (0.9, 0.06, 0.08), mi=1)
    kit.obj("motel_block", bm, [M["stucco"], M["trim"], kit.mat("st_motel_door", "#2f5a6a", 0.5,
                                                                 kind="painted_wood", tile=0.6, wear=0.4,
                                                                 palette=["#2f5a6a", "#6a2f3a", "#3a6a3f"],
                                                                 rand_tint=0.3)], bevel=0.01)
    wb = B.bm("st_motel_win", [M["shop_glow"]], col="PRACTICAL", shadow=False)
    for k in range(9):
        xx = -L + 1.4 + k * 2.4 + 0.95
        if k == 3:
            tb = K.new_bm()
            f.box(tb, (xx, -0.02, 1.95), (0.8, 0.03, 0.6))
            ob = K.glow_obj(kit, "motel_tv", tb, KA.flick_mat(kit, "motel_tv", "#a8c0ff", 4.0, "#7f9fff"),
                            smooth=False)
            ob["emit_flicker"], ob["phase"] = 1.0, 2.0
            continue
        if rng.random() < 0.6:
            f.box(wb, (xx, -0.02, 1.95), (0.8, 0.03, 0.6), rand=rng.random())
    rb = K.new_bm()
    f.box(rb, (-L / 2, -1.2, 2.9), (L, 2.4, 0.12))
    for k in range(8):
        f.rod(rb, (-L + 1.0 + k * (L - 2.0) / 7, -2.3, 0.0), (-L + 1.0 + k * (L - 2.0) / 7, -2.3, 2.85), 0.05, 8)
    kit.obj("motel_walkway", rb, [M["trim"]], col="DRESSING", bevel=0.005)
    for k in range(4):
        K.plight(kit, "motel_walk_%d" % k, "POINT", f.p((-L + 3.0 + k * 5.5, -1.0, 2.6)), "#ffd0a0", 10.0,
                 radius=0.1, volume=0.3, shadow=False)
        lb = K.new_bm()
        K.bm_box(lb, f.p((-L + 3.0 + k * 5.5, -1.0, 2.8)), (0.25, 0.25, 0.08))
        K.glow_obj(kit, "motel_walk_lamp_%d" % k, lb, K.fgm(kit, "globe_white"), smooth=False)
    # the sign: pole, arrow box, letters, chase bulbs
    p = f.p((-1.5, -3.6, 0.0))
    sb = K.new_bm()
    K.bm_cyl(sb, p, 0.18, 8.6, 12)
    sf = K.LF((p[0], p[1], 0.0), 180.0 - 90.0)
    sf.box(sb, (0, 0, 7.4), (3.6, 0.35, 1.3), mi=1)
    sf.slab(sb, [(1.8, -0.175, 6.55), (2.9, -0.175, 7.4), (1.8, -0.175, 8.25)], 0.35, mi=1)
    sf.box(sb, (-0.3, 0, 5.75), (2.4, 0.3, 0.7), mi=1)
    kit.obj("motel_sign_frame", sb, [M["steel"], kit.mat("st_sign_teal", "#1f5a5e", 0.5, kind="rust", tile=0.8,
                                                         wear=0.5, metallic=0.3)], bevel=0.01)
    for side in (1, -1):
        yy = -0.19 * side
        rot = 90.0 if side > 0 else 270.0
        K.sign_text(kit, "motel_neon_%d" % side, "MOTEL", sf.p((0, yy, 7.4)), rot, 0.8, K.fgm(kit, "neon_pink"),
                    col="PRACTICAL", outline=0.025, fit=3.2)
        K.sign_text(kit, "motel_vacancy_%d" % side, "VACANCY", sf.p((-0.3, yy, 5.75)), rot, 0.4,
                    KA.flick_mat(kit, "vacancy", "#d0ffd8", 12.0, "#3aff6a"), col="PRACTICAL", outline=0.015,
                    fit=2.2)
    for ob in kit.cols["PRACTICAL"].objects:
        if ob.name.startswith("motel_vacancy"):
            ob["emit_flicker"], ob["phase"] = 1.0, 0.5
    path = [(-1.8 + 3.6 * i / 9, 0.0, 8.12) for i in range(10)] + \
           [(1.8 + 1.1 * i / 4, 0.0, 8.25 - 0.85 * i / 4) for i in range(1, 5)] + \
           [(2.9 - 1.1 * i / 4, 0.0, 7.4 - 0.85 * i / 4) for i in range(1, 5)] + \
           [(1.8 - 3.6 * i / 9, 0.0, 6.68) for i in range(1, 10)]
    for k, q in enumerate(path):
        bbm = K.new_bm()
        for yy in (-0.2, 0.2):
            K.bm_ball(bbm, sf.p((q[0], yy, q[2])), 0.06, 8, 6)
        ob = K.glow_obj(kit, "motel_chase_%d" % k, bbm, KA.flick_mat(kit, "mchase_%d" % k, "#fff0c8", 9.0, "#ffb050"))
        ob["blink"], ob["phase"] = 1.6, -k * 1.6 / 9.0
    K.plight(kit, "motel_sign_light", "POINT", sf.p((0.0, 0.0, 6.6)), "#ff4fb8", 70.0, radius=0.5, volume=0.5,
             keep=True)


def traffic_signal(kit, K, name, x, y, yaw, arm=5.0):
    """Mast-arm traffic signal: galvanised pole, arm over the road, a three-lamp head with visors. It is in
    late-night flash mode: the amber lamp blinks (its own material + a real light)."""
    f = K.LF((x, y, 0.0), yaw)
    bm = K.new_bm()
    f.rod(bm, (0, 0, 0), (0, 0, 6.2), 0.14, 12)
    f.box(bm, (0, 0, 0.15), (0.5, 0.5, 0.3))
    f.beam(bm, (0, 0, 5.9), (0, -arm, 5.9), 0.1, 0.12)
    f.beam(bm, (0, 0, 5.2), (0, -arm * 0.45, 5.88), 0.05, 0.05)
    head = (0, -arm + 0.3, 5.2)
    f.box(bm, (head[0], head[1], head[2]), (0.4, 0.32, 1.15), mi=1)
    f.rod(bm, (0, -arm + 0.3, 5.78), (0, -arm + 0.3, 5.9), 0.03, 6)
    for k, zz in enumerate((5.55, 5.2, 4.85)):
        for a in range(6):                                                  # visors
            aa = math.pi * (a / 5.0)
            f.box(bm, (0.15 * math.cos(aa), -arm + 0.3 - 0.25, zz + 0.12 * math.sin(aa) + 0.02), (0.07, 0.18, 0.03), mi=1)
    f.box(bm, (0.18, 0.0, 1.2), (0.2, 0.12, 0.3), mi=1)                     # push button box
    kit.obj(name, bm, [KA.mat(kit, "galvanised", "#8b9093", 0.4, kind="rust", tile=0.8, metallic=0.7, wear=0.3),
                       KA.mat(kit, "signal_yellow", "#3a3a1c", 0.5)], col="DRESSING", bevel=0.004)
    for k, (zz, col, on) in enumerate(((5.55, "#ff2a1a", False), (5.2, "#ffb020", True), (4.85, "#20ff80", False))):
        lb = K.new_bm()
        f.rod(lb, (0, -arm + 0.3 - 0.16, zz), (0, -arm + 0.3 - 0.18, zz), 0.11, 16)
        if on:
            ob = K.glow_obj(kit, name + "_amber", lb, KA.flick_mat(kit, name + "_amber", "#ffd080", 14.0, col))
            ob["blink"] = 1.1
            lt = K.plight(kit, name + "_amber_light", "POINT", f.p((0, -arm + 0.3 - 0.5, zz)), col, 30.0, radius=0.1,
                          volume=0.5, keep=True)
            lt["blink"] = 1.1
        else:
            K.glow_obj(kit, name + "_lamp_%d" % k, lb, KA.mat(kit, "dead_lens_%d" % k, {0: "#3a0c08", 2: "#08301a"}[k], 0.2))


def build(kit, K):
    KA.init(K)
    rng = kit.rng = random.Random(2424)
    B = K.Batch(kit)
    M = _mats(kit, K)
    # --- street surfaces
    bm = K.new_bm()
    K.bm_box(bm, (0, 0, -0.15), (140.0, 12.0, 0.3))
    K.bm_box(bm, (-14.0, 22.0, -0.15), (8.0, 32.0, 0.3))
    kit.obj("road", bm, [M["asphalt"]], col="WALK")
    for name, yc in (("sidewalk_s", -8.0), ("sidewalk_n", 8.0)):
        bm = K.new_bm()
        K.bm_box(bm, (0, yc, 0.0), (140.0, 4.0, 0.3))
        kit.obj(name, bm, [M["walk"]], col="WALK")
    cb = K.new_bm()
    for yc in (-6.05, 6.05):
        K.bm_box(cb, (0, yc, 0.0), (140.0, 0.22, 0.32), rand=0.5)
    kit.obj("curbs", cb, [M["curb"]], col="DRESSING", bevel=0.02)
    lb = K.new_bm()                                                           # road markings
    x = -68.0
    while x < 68.0:
        if not (-19.0 < x < -9.0):
            K.bm_box(lb, (x, -0.09, 0.006), (3.0, 0.12, 0.012), rand=rng.random())
            K.bm_box(lb, (x, 0.09, 0.006), (3.0, 0.12, 0.012), rand=rng.random())
        x += 4.0
    wb = K.new_bm()
    for k in range(9):
        K.bm_box(wb, (-9.6, -5.0 + k * 1.25, 0.006), (1.6, 0.6, 0.012), rand=rng.random())
        K.bm_box(wb, (-18.4, -5.0 + k * 1.25, 0.006), (1.6, 0.6, 0.012), rand=rng.random())
    K.bm_box(wb, (-8.6, -3.0, 0.006), (0.3, 6.0, 0.012))
    kit.obj("lines_yellow", lb, [M["paint_y"]], col="DRESSING")
    kit.obj("lines_white", wb, [M["paint_w"]], col="DRESSING")
    mh = K.new_bm()
    for (x, y) in ((4.5, 2.2), (-26.0, -2.0), (22.0, 1.5)):
        K.bm_cyl(mh, (x, y, 0.0), 0.4, 0.02, 20)
    kit.obj("manholes", mh, [M["iron"]], col="DRESSING")
    K.fog_bank(kit, "manhole_steam", (4.5, 2.2, 1.4), (1.6, 1.6, 2.8), density=0.5, drift=0.4)
    # --- south frontage, facing +y: shops, the diner, more shops, the motel
    diner(kit, K, B, M, rng, 0.0, -11.0)
    for name, x0, x1, label, wall, fe, tv in (("shop_hardware", -32.0, -24.0, "HARDWARE", "brick", True, False),
                                              ("shop_barber", -24.0, -18.0, "BARBER", "stucco", False, True),
                                              ("shop_records", 10.0, 17.0, "RECORDS", "brick", False, False),
                                              ("shop_drugs", 17.0, 25.0, "DRUGS", "stucco", True, False),
                                              ("shop_cafe", 25.0, 31.5, "PAWN", "brick", False, False)):
        KA.turned(kit, ((x0 + x1) / 2, -5.3, 0.0), 180.0,
                  lambda Bp, a=(name, x0, x1, label, wall, fe, tv): shop(kit, K, M, rng, a[0], a[1], a[2], a[3],
                                                                         wall=a[4], fire_escape=a[5], tv=a[6])(Bp))
    motel(kit, K, B, M, rng, 34.0, -12.0)
    # --- parking-lot gap fill between diner and shops: side walls, bins, a dumpster
    for xx in (-12.4,):
        bb = K.new_bm()
        K.bm_box(bb, (xx, -14.0, 1.2), (0.3, 6.0, 2.4))
        kit.obj("lot_wall_%d" % int(xx), bb, [M["brick"]], bevel=0.01)
    db = K.new_bm()
    K.bm_box(db, (-15.0, -15.5, 0.65), (2.0, 1.2, 1.3))
    K.bm_box(db, (-15.0, -15.5, 1.33), (2.1, 1.3, 0.08), mi=1)
    kit.obj("dumpster", db, [KA.mat(kit, "dumpster", "#2e4a3a", 0.6, kind="rust", tile=0.8, wear=0.6, metallic=0.3),
                             M["iron"]], bevel=0.02)
    # --- north side: a second row of storefronts (these face -y, K's own convention), cross street at x -19..-9
    labels = ["BAKERY", "LAUNDROMAT", "TV REPAIR", "BOOKS", "SHOES", "TAILOR", "BOWLING", "HOTEL", "GROCERY",
              "BANK", "FLORIST", "BILLIARDS", "LOANS", "PHOTO", "RADIO"]
    rng.shuffle(labels)
    x, k = -62.0, 0
    while x < 62.0:
        w = rng.uniform(6.5, 9.5)
        if -19.0 < x + w and x < -9.0:
            x = -9.0
            continue
        shop(kit, K, M, rng, "north_%d" % k, x, x + w, labels[k % len(labels)], h=rng.uniform(6.2, 9.8),
             wall=rng.choice(("brick", "stucco", "brick")), fire_escape=rng.random() < 0.25, tv=rng.random() < 0.2,
             yf=10.0, lamp=rng.random() < 0.6)(B)
        x += w + 0.15
        k += 1
    # --- street furniture
    for k, (x, y, yaw, col, kind) in enumerate(((-28.0, -4.9, 90, "#7a2e2e", "sedan"), (-21.5, -4.9, 90, "#2f4f6f", "wagon"),
                                                (13.0, -4.9, 90, "#d8cfa8", "sedan"), (20.0, -4.9, 270, "#3f5f3a", "pickup"),
                                                (-24.0, 4.9, 270, "#5a5f66", "sedan"), (9.5, 4.9, 270, "#8f6a2a", "compact"),
                                                (27.0, 4.9, 90, "#202a38", "sedan"))):
        KA.car(kit, "car_%d" % k, x, y, yaw, col, kind, seed=k, lights=k in (1, 4))
    for k, x in enumerate((-40.0, -26.0, -12.0, 4.0, 19.0, 34.0, 49.0)):
        hooks = KA.telegraph_pole(kit, B, "pole_%d" % k, x, 9.2, h=8.6, yaw=0.0, arms=2, seed=k)
        if k:
            for a, b in zip(prev, hooks):
                KA.wire(kit, "wire_%d_%d" % (k, hooks.index(b)), a, b, sag=0.55 + 0.1 * (hooks.index(b) % 3))
        prev = hooks
    for k, (a, b) in enumerate((((4.0, 9.2, 8.3), (1.0, -10.6, 4.4)), ((-12.0, 9.2, 8.3), (-12.4, -11.0, 2.4)),
                                ((19.0, 9.2, 8.3), (21.0, -10.6, 6.6)))):
        KA.wire(kit, "cross_wire_%d" % k, a, b, sag=0.9)
    for k, x in enumerate((-30.0, -2.0, 13.5, 38.0)):
        K.street_lamp(kit, "cobra_s_%d" % k, x, -6.7, yaw=180.0, height=6.5, energy=520.0)
    for k, x in enumerate((-22.0, 24.0)):
        K.street_lamp(kit, "cobra_n_%d" % k, x, 6.7, yaw=0.0, height=6.5, energy=480.0)
    traffic_signal(kit, K, "signal_ne", -9.2, 6.9, 0.0, arm=5.5)
    traffic_signal(kit, K, "signal_sw", -18.8, -6.9, 180.0, arm=5.5)
    for k, (x, y) in enumerate(((-6.8, -7.0), (16.0, 7.0))):                   # hydrants, mailbox, news boxes
        fb = K.new_bm()
        K.bm_cyl(fb, (x, y, 0.15), 0.16, 0.55, 12)
        K.bm_cyl(fb, (x, y, 0.7), 0.2, 0.06, 12)
        K.bm_ball(fb, (x, y, 0.78), 0.15, 10, 6)
        K.bm_rod(fb, (x - 0.25, y, 0.5), (x + 0.25, y, 0.5), 0.06, 8)
        kit.obj("hydrant_%d" % k, fb, [KA.mat(kit, "hydrant", "#b8261e", 0.5, kind="rust", tile=0.5, wear=0.5,
                                              metallic=0.2)], bevel=0.01)
    mb = K.new_bm()
    K.bm_box(mb, (6.6, -7.4, 0.75), (0.55, 0.5, 1.1))
    K.bm_cyl(mb, (6.6, -7.4, 1.2), 0.25, 0.5, 12)
    kit.obj("mailbox", mb, [KA.mat(kit, "mailbox", "#1f3b7a", 0.5, kind="rust", tile=0.5, wear=0.4, metallic=0.2)],
            bevel=0.01)
    mb = K.new_bm()
    for k in range(4):
        K.bm_box(mb, (-3.0 + k * 0.65, -7.6, 0.75), (0.5, 0.45, 1.2), mi=1, rand=rng.random())
    kit.obj("news_boxes", mb, [KA.mat(kit, "mailbox", "#1f3b7a", 0.5, kind="rust", tile=0.5, wear=0.4, metallic=0.2),
                          KA.mat(kit, "newsbox", "#c8a030", 0.5, kind="rust", tile=0.5, wear=0.5, metallic=0.2,
                                 palette=["#c8a030", "#2f6f3a", "#b8261e", "#2a5f8f"], rand_tint=0.3)], bevel=0.01)
    K.bench(kit, "bus_bench", 24.0, 7.3, 180.0, L=1.9)
    K.litter_bin(kit, "bin_0", -7.6, 7.2)
    K.litter_bin(kit, "bin_1", 8.2, -7.3)
    # --- skyline: hills, city blocks with lit windows, a water tower, a radio mast with a red blinker
    def hill(x, y):
        u = max(0.0, (-y - 40.0) / 80.0)
        return -0.5 + 14.0 * u ** 1.2 + (5.0 * math.sin(x * 0.03) + 2.5 * math.sin(x * 0.07 + 1.0)) * u
    KA.far_hills(kit, "far_hills", -120.0, 120.0, -120.0, -40.0, hill, "#1a1f2a")
    sk = K.new_bm()
    sw = B.bm("st_sky_windows", [KA.mat(kit, "far_window", "#ffcf8a", 0.4, emit=5.0, emit_color="#ffb060",
                                         emit_rand=0.6)], col="PRACTICAL", shadow=False)
    for k in range(60):
        x, y = rng.uniform(-110, 110), rng.uniform(-100, -45)
        if abs(x) < 25 and y > -60:
            continue
        w, h, d = rng.uniform(6, 16), rng.uniform(6, 30) * (1.6 if abs(x) < 50 else 1.0), rng.uniform(6, 14)
        z0 = hill(x, y) - 0.5
        K.bm_box(sk, (x, y, z0 + h / 2), (w, d, h))
        for j in range(rng.randint(0, 6)):
            K.bm_box(sw, (x + rng.uniform(-w / 2 + 0.6, w / 2 - 0.6), y + d / 2 + 0.05, z0 + rng.uniform(1.5, h - 1.0)),
                     (0.9, 0.05, 1.1), rand=rng.random())
    kit.obj("skyline", sk, [KA.mat(kit, "skyline", "#161b24", 0.95)], col="DRESSING")
    wt = K.new_bm()
    tx, ty = -34.0, -52.0
    z0 = hill(tx, ty)
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        K.bm_rod(wt, (tx + 3.2 * math.cos(a), ty + 3.2 * math.sin(a), z0), (tx + 2.2 * math.cos(a), ty + 2.2 * math.sin(a),
                                                                           z0 + 14.0), 0.18, 6)
    K.bm_cyl(wt, (tx, ty, z0 + 14.0), 3.0, 4.5, 16)
    K.bm_cyl(wt, (tx, ty, z0 + 18.5), 3.1, 1.6, 16, r2=0.3)
    kit.obj("water_tower", wt, [KA.mat(kit, "skyline", "#161b24", 0.95)], col="DRESSING")
    K.sign_text(kit, "water_tower_text", "MILLBROOK", (tx, ty + 3.05, z0 + 16.2), 180.0, 0.9,
                KA.mat(kit, "tower_paint", "#5a5f66", 0.8))
    mast = K.new_bm()
    mx, my = 46.0, -80.0
    z0 = hill(mx, my)
    K.bm_cyl(mast, (mx, my, z0), 0.9, 42.0, 3, r2=0.15)
    kit.obj("radio_mast", mast, [KA.mat(kit, "skyline", "#161b24", 0.95)], col="DRESSING")
    for k, zz in enumerate((21.0, 42.2)):
        rb = K.new_bm()
        K.bm_ball(rb, (mx, my, z0 + zz), 0.5, 8, 6)
        ob = K.glow_obj(kit, "mast_blink_%d" % k, rb, KA.flick_mat(kit, "mast_%d" % k, "#ff6050", 14.0, "#ff2a1a"))
        ob["blink"], ob["phase"] = 2.0, 0.3 * k
    for k, (c, s, d) in enumerate((((0.0, 0.0, 0.25), (90.0, 12.0, 0.5), 0.05), ((0.0, -40.0, 3.0), (200.0, 30.0, 8.0), 0.02))):
        K.fog_bank(kit, "street_haze_%d" % k, c, s, density=d, drift=2.0)
    B.flush()
    # --- anchors (cameras mostly look south, into the dusk glow over the diner)
    kit.spawn("north_walk", (-0.8, 8.2, 0.15), 180.0)
    kit.spawn("diner_door", (0.0, -8.6, 0.15), 0.0)
    kit.spawn("road_center", (-5.0, -1.0, 0.0), 270.0)
    kit.spawn("south_walk_east", (16.0, -8.2, 0.15), 0.0)
    kit.spawn("crosswalk", (-14.0, 2.5, 0.0), 180.0)
    kit.waypoint("crane_establish", (-15.0, 15.0, 11.5), (2.0, -10.0, 2.5), 22)
    kit.waypoint("north_glide", (-22.0, 8.6, 1.7), (2.0, -8.0, 2.6), 26)
    kit.waypoint("street_low", (6.5, 4.0, 0.35), (1.5, -0.5, 2.6), 20)
    kit.waypoint("ots_north", (0.1, 9.45, 1.95), (1.5, -0.5, 3.0), 30)
    kit.waypoint("reveal_diner", (6.5, 7.6, 2.3), (1.0, -0.8, 2.9), 20)
    kit.waypoint("motel_wide", (30.0, 7.5, 3.0), (44.0, -11.0, 5.0), 22)
    rules = [("ghost lane", (-1.0, -3.0, 0.1), (4.5, 3.0, 6.0), "SOLID")]
    sights = [("ots -> ghost", kit.waypoints["ots_north"]["pos"], (1.5, -0.5, 3.0)),
              ("low -> ghost", kit.waypoints["street_low"]["pos"], (1.5, -0.5, 3.0))]
    K.audit(kit, rules, sights)
    return {"name": "Rain-wet main street with a chrome diner at dusk", "recommended_lighting": "twilight_dusk"}
