"""ski_lodge: an A-frame ski lodge at the foot of a lit piste in the blue hour.

Ground z = 0 on the base plaza, +y north = up-hill. Near to far: a fire pit ringed by Adirondack chairs and ski
racks on the packed-snow plaza; the lodge (x -20.5..-7.5, glass gable facing -y at y = -1) with a planked deck
wrapped in balustered railings and festoons, its two-storey glass wall glowing with the fireplace, a loft
and an antler chandelier inside; a rental hut to the west; to the east the bottom terminal of a double
chairlift whose chairs climb the hill in a cut through snow-loaded spruce, a parked snowcat with cold
headlights and an orange beacon; slope lights march up the piste edge; forested shoulders, a jagged range and
a rising moon close the view. The creature's ground (x -4..4.5, y 8..16.5) is open snow at the piste's foot.
"""
from __future__ import annotations

import math
import os
import sys

from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _kit_c as KC  # noqa: E402

D2R = math.pi / 180.0
LX, LY = -14.0, -1.0                    # lodge: centre x, front (glass) y
HW, LD = 7.2, 11.0                      # half width at the eaves, depth
FLOOR = 0.9
SLOPE = 1.625                           # roof rise per metre in from the eave


def T(x, y):
    """Terrain: a flat base plaza, then the piste curving up-hill with forested banks either side."""
    b = 0.03 * math.sin(0.9 * x + 1.1) * math.sin(0.7 * y) + 0.015 * math.sin(2.3 * x + 1.7 * y)
    d = y - 14.0
    s = 0.0 if d <= 0 else (0.34 * d * d / 16.0 if d < 8.0 else 0.34 * (d - 4.0))
    xc = 2.0 + 0.06 * max(0.0, d)
    hw = 34.0 - 17.0 * min(1.0, max(0.0, d / 14.0))
    w = abs(x - xc) - hw
    if w > 0:
        s += 0.25 * w * w / (w + 14.0)
    if y < -34.0:
        s += 0.04 * (y + 34.0) ** 2 / (1.0 + 0.05 * abs(y + 34.0))
    return b + s


def piste_x(y):
    return 2.0 + 0.06 * max(0.0, y - 14.0)


def lift_x(y):
    return 12.0 + 10.0 * (y - 2.0) / 168.0


def _oriented(pts, out):
    """Order a flat outline so its Newell normal points along `out` (bm_poly_slab extrudes behind it)."""
    P = [Vector(p) for p in pts]
    n = Vector((0.0, 0.0, 0.0))
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
    return pts if n.dot(Vector(out)) > 0 else list(reversed(pts))


def _aim(src, dst):
    d = (Vector(dst) - Vector(src)).normalized()
    return tuple(d.to_track_quat("-Z", "Y").to_euler())


def z_in(dx):
    """Underside of the A-frame roof above a point dx from the lodge's centre line."""
    return 0.25 + SLOPE * (HW - abs(dx))


def build(kit, K):
    import bpy
    rng = kit.rng
    B = K.Batch(kit)
    kit.water_z = -0.5                                  # no water: the brook is frozen under the snow
    snow = KC.snow_mat(kit)
    packed = KC.snow_mat(kit, "c_snow_packed", tint="#e4e9ef", shadow="#a9b6c8", sparkle=0.9, drift=0.15)
    # ------------------------------------------------------------------ ground
    xs = [-32.0 + 0.5 * i for i in range(125)]
    ys = [-30.0 + 0.5 * j for j in range(89)]
    KC.grid(kit, K, "ground_plaza", xs, ys, T, [packed], col="WALK")
    oxs = [-220.0 + 4.0 * i for i in range(111)]
    oys = [-120.0 + 4.0 * j for j in range(131)]
    KC.grid(kit, K, "terrain_slopes", oxs, oys, lambda x, y: T(x, y) - 0.06, [snow], col="DRESSING")
    # ------------------------------------------------------------------ the A-frame lodge
    wood = kit.mat("c_lodge_timber", "#5a3a26", 0.7, kind="wood", tile=0.8, bump=0.5, rand_tint=0.35, **KC.SNOWCAP)
    roof = kit.mat("c_lodge_shingle", "#3a3632", 0.75, kind="tiles", tile=1.4, bump=0.6, wear=0.3, rand_tint=0.2,
                   **KC.SNOWCAP)
    stone = kit.mat("c_fieldstone", "#6f6a64", 0.85, kind="stone", tile=1.1, bump=0.9, rand_tint=0.4, grime=0.6,
                    **KC.SNOWCAP)
    ceil = kit.mat("c_lodge_ceiling", "#a87850", 0.6, kind="wood", tile=0.6, bump=0.3, rand_tint=0.3)
    glass = kit.mat("c_lodge_glass", "#24323e", 0.04, alpha=0.16)
    x0, x1, y1 = LX - HW, LX + HW, LY + LD
    sh = K.new_bm()
    K.bm_box(sh, (LX, LY + LD / 2, FLOOR / 2 - 0.25), (2 * HW - 0.2, LD, FLOOR + 0.5), mi=2)      # stone plinth
    for s in (-1, 1):                                                        # roof slabs, thick, overhanging
        e, r = LX + s * (HW + 0.25), LX
        ze, zr = 0.55 - 0.25 * SLOPE * 0.0, z_in(0) + 0.42
        pts = [(e, LY - 0.9, ze), (e, y1 + 0.7, ze), (r, y1 + 0.7, zr), (r, LY - 0.9, zr)]
        K.bm_poly_slab(sh, _oriented(pts, (s * SLOPE, 0.0, 1.0)), 0.36, mi=1)
        ip = [(LX + s * (HW - 0.2), LY + 0.05, z_in(HW - 0.2) + 0.02), (LX + s * (HW - 0.2), y1 - 0.1, z_in(HW - 0.2) + 0.02),
              (LX, y1 - 0.1, z_in(0) + 0.02), (LX, LY + 0.05, z_in(0) + 0.02)]
        K.bm_poly_slab(sh, _oriented(ip, (-s * SLOPE, 0.0, -1.0)), 0.04, mi=3)  # planked ceiling inside
    back = [(x0 + 0.4, y1 - 0.2, FLOOR), (x1 - 0.4, y1 - 0.2, FLOOR), (LX, y1 - 0.2, z_in(0))]
    K.bm_poly_slab(sh, _oriented(back, (0, -1, 0)), 0.3, mi=0)
    K.bm_box(sh, (LX, LY + LD / 2, FLOOR - 0.05), (2 * HW - 0.4, LD - 0.2, 0.1), mi=3)               # floor
    lodge = kit.obj("lodge_shell", sh, [wood, roof, stone, ceil], col="SOLID", bevel=0.02)
    # snow lying on both roof slopes (thick, stops short of the ridge and the eave drip edge)
    sn = K.new_bm()
    for s in (-1, 1):
        e, r = LX + s * (HW + 0.15), LX + s * 0.5
        pts = [(e, LY - 0.85, 0.55 + 0.38), (e, y1 + 0.65, 0.55 + 0.38),
               (r, y1 + 0.65, z_in(0.5) + 0.42 + 0.33), (r, LY - 0.85, z_in(0.5) + 0.42 + 0.33)]
        K.bm_poly_slab(sn, _oriented(pts, (s * SLOPE, 0.0, 1.0)), 0.24)
        K.bm_rod(sn, (e, LY - 0.85, 0.8), (e, y1 + 0.65, 0.8), 0.16, 10)                        # rounded lip
    kit.obj("lodge_roof_snow", sn, [snow], col="DRESSING", smooth=False, bevel=0.06)
    # front glass gable: heavy rake beams, mullions, transoms, glass, doors at both sides
    fr = B.bm("c_lodge_frame", [wood, kit.mat("c_door_red", "#7a2a22", 0.5, kind="painted_wood", tile=1.0, wear=0.35)],
              bevel=0.01)
    for s in (-1, 1):
        K.bm_beam(fr, (LX + s * (HW + 0.1), LY - 0.55, 0.55), (LX, LY - 0.55, z_in(0) + 0.5), 0.34, 0.5)  # bargeboard
        K.bm_beam(fr, (LX + s * (HW - 0.3), LY - 0.05, FLOOR), (LX, LY - 0.05, z_in(0)), 0.24, 0.24)
    K.bm_box(fr, (LX, LY - 0.05, FLOOR + 0.1), (2 * HW - 0.4, 0.26, 0.2))
    dxs = [-6.0 + 1.2 * k for k in range(11)]
    for dx in dxs:
        top = z_in(dx) - 0.1
        if top > FLOOR + 0.3:
            K.bm_box(fr, (LX + dx, LY - 0.03, (FLOOR + top) / 2), (0.12, 0.18, top - FLOOR))
    for zz in (3.3, 6.1, 8.9):
        hw_ = HW - 0.25 - (zz - 0.25) / SLOPE
        K.bm_box(fr, (LX, LY - 0.03, zz), (2 * hw_, 0.2, 0.14))
    gl = K.new_bm()
    K.bm_poly_slab(gl, _oriented([(x0 + 0.5, LY, FLOOR + 0.2), (x1 - 0.5, LY, FLOOR + 0.2), (LX, LY, z_in(0) - 0.15)],
                                 (0, -1, 0)), 0.025)
    go = kit.obj("lodge_glass", gl, [glass], col="DRESSING")
    go.visible_shadow = False
    for s in (-1, 1):                                                        # paired doors under the side bays
        dx = s * 4.8
        for d2 in (-0.55, 0.55):
            K.bm_box(fr, (LX + dx + d2, LY - 0.08, FLOOR + 1.1), (1.0, 0.07, 2.2), mi=1)
            K.bm_box(fr, (LX + dx + d2 - 0.36 * (d2 / 0.55), LY - 0.15, FLOOR + 1.1), (0.04, 0.06, 0.5))
        K.bm_box(fr, (LX + dx, LY - 0.1, FLOOR + 2.3), (2.4, 0.16, 0.16))
    # the sign board high in the gable
    sb = K.new_bm()
    K.bm_box(sb, (LX, LY - 0.25, 7.55), (4.3, 0.12, 0.8), rand=0.4)
    for s in (-1, 1):
        K.bm_rod(sb, (LX + s * 1.8, LY - 0.25, 7.95), (LX + s * 1.8, LY - 0.1, 8.9), 0.02, 5)
    kit.obj("lodge_sign_board", sb, [kit.mat("c_sign_board", "#3b2618", 0.7, kind="wood", tile=1.5, bump=0.6)],
            col="DRESSING", bevel=0.02)
    K.sign_text(kit, "lodge_sign_text", "TIMBERLINE", (LX, LY - 0.32, 7.55), 0.0, 0.46,
                kit.mat("c_sign_cream", "#efe2c2", 0.5), fit=3.9)
    # gutters & downpipes along the eaves, icicles from the snow lip
    gt = B.bm("c_gutters", [K.fgm(kit, "iron_dark")], bevel=0.003)
    for s in (-1, 1):
        ex = LX + s * (HW + 0.32)
        K.bm_rod(gt, (ex, LY - 0.9, 0.5), (ex, y1 + 0.7, 0.5), 0.07, 8)
        K.bm_rod(gt, (ex, LY - 0.6, 0.5), (ex, LY - 0.6, -0.1), 0.04, 6)
        KC.icicles(K, B.bm("c_icicles", [kit.mat("c_icicle", "#d8eeff", 0.05)], shadow=False, smooth=True),
                   (ex, LY - 0.85, 0.42), (ex, y1 + 0.6, 0.42), rng, density=6.0, lmax=0.5)
    for k, s in enumerate((-1, 1)):
        K.bm_rod(B.bm("c_icicles", [kit.mat("c_icicle", "#d8eeff", 0.05)], shadow=False, smooth=True),
                 (LX + s * 0.3, LY - 0.8, z_in(0) + 0.6), (LX + s * 0.3, LY - 0.8, z_in(0) - 0.4), 0.05, 6, r2=0.003)
    # ------------------------------------------------------------------ inside: fireplace, loft, chandelier
    ch = K.new_bm()
    cx, cy = LX, y1 - 1.0
    K.bm_box(ch, (cx - 1.0, cy, FLOOR + 1.3), (0.7, 1.4, 2.6))
    K.bm_box(ch, (cx + 1.0, cy, FLOOR + 1.3), (0.7, 1.4, 2.6))
    K.bm_box(ch, (cx, cy + 0.45, FLOOR + 1.1), (1.4, 0.5, 2.2))                    # firebox back
    K.bm_box(ch, (cx, cy, FLOOR + 2.4), (2.8, 1.5, 0.8))
    K.bm_cyl(ch, (cx, cy, FLOOR + 2.8), 1.15, z_in(0) + 3.0 - FLOOR - 2.8, 6, r2=0.85)  # tapering stone stack
    K.bm_box(ch, (cx, cy - 0.85, FLOOR + 2.0), (3.4, 0.3, 0.22), mi=1)                # timber mantel
    K.bm_box(ch, (cx, cy - 1.1, FLOOR + 0.1), (3.2, 0.8, 0.2))                        # hearth
    kit.obj("lodge_chimney", ch, [stone, wood], col="DRESSING", bevel=0.03)
    KC.flames(kit, K, "hearth_fire", (cx, cy - 0.2, FLOOR + 0.25), size=0.75, n=8, light=(120.0, "#ff7a2a"))
    lg = B.bm("c_logs", [kit.mat("c_log_end", "#3a2516", 0.85, kind="wood", tile=2.0)], smooth=True)
    for k in range(4):
        K.bm_rod(lg, (cx - 0.5, cy - 0.3 + k * 0.12, FLOOR + 0.25), (cx + 0.5, cy - 0.1 + k * 0.05, FLOOR + 0.3), 0.09, 8)
    emb = K.new_bm()
    K.bm_box(emb, (cx, cy - 0.15, FLOOR + 0.2), (1.2, 0.6, 0.05))
    eo = K.glow_obj(kit, "hearth_embers", emb, kit.mat("c_embers", "#ff6a1a", 0.6, emit=6.0, emit_color="#ff4a10"),
                    smooth=False)
    eo["emit_flicker"] = 0.3
    smoke = KC.smoke_column(kit, K, "lodge_chimney_smoke", (cx, cy, z_in(0) + 3.1), height=9.0, r0=0.3, r1=1.7)
    loft = K.new_bm()
    lz = 5.2
    lw = HW - (lz - 0.25) / SLOPE - 0.3
    K.bm_box(loft, (LX, (LY + 5.0 + y1) / 2 + 0.0, lz - 0.15), (2 * lw, y1 - LY - 6.0, 0.3))
    for dx in (-lw + 0.3, lw - 0.3):
        K.bm_box(loft, (LX + dx, LY + 5.0, (FLOOR + lz) / 2), (0.25, 0.25, lz - FLOOR))
    kit.obj("lodge_loft", loft, [wood], col="DRESSING", bevel=0.02)
    K.railing(kit, "loft_rail", [(LX - lw + 0.2, LY + 5.0), (LX + lw - 0.2, LY + 5.0)], h=1.0, spacing=0.16, post=2.2,
              z=lz, col="DRESSING", finials=False)
    tb = B.bm("c_lodge_tables", [wood], bevel=0.01)
    for k, (tx, ty) in enumerate(((-3.2, 1.6), (0.0, 2.2), (3.2, 1.6), (-3.0, 3.8), (3.0, 3.8))):
        X, Y = LX + tx, LY + ty
        K.bm_box(tb, (X, Y, FLOOR + 0.75), (2.0, 0.85, 0.08), rand=rng.random())
        for ex in (-0.85, 0.85):
            K.bm_box(tb, (X + ex, Y, FLOOR + 0.37), (0.1, 0.7, 0.74))
        for ey in (-0.7, 0.7):
            K.bm_box(tb, (X, Y + ey, FLOOR + 0.45), (1.9, 0.3, 0.06), rand=rng.random())
    sofa = B.bm("c_sofa", [kit.mat("c_sofa_leather", "#5b2a1c", 0.45, rand_tint=0.2)], bevel=0.04, smooth=False)
    for s in (-1, 1):
        K.bm_box(sofa, (cx + s * 2.6, cy - 2.2, FLOOR + 0.25), (0.9, 2.2, 0.5))
        K.bm_box(sofa, (cx + s * 3.0, cy - 2.2, FLOOR + 0.6), (0.25, 2.2, 0.75))
    # antler chandelier: iron ring on chains, candle bulbs (one emissive batch), a soft light at its heart
    chz = 7.4
    cr = K.new_bm()
    ccx, ccy = LX, LY + 3.2
    n = 10
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        K.bm_rod(cr, (ccx + 1.1 * math.cos(a0), ccy + 1.1 * math.sin(a0), chz),
                 (ccx + 1.1 * math.cos(a1), ccy + 1.1 * math.sin(a1), chz), 0.05, 6)
        p = (ccx + 1.1 * math.cos(a0), ccy + 1.1 * math.sin(a0), chz)
        q = (ccx + 1.45 * math.cos(a0 + 0.2), ccy + 1.45 * math.sin(a0 + 0.2), chz + 0.45)
        K.bm_rod(cr, p, q, 0.03, 5, r2=0.012)
    for a in (0.0, 2.1, 4.2):
        K.bm_rod(cr, (ccx + 1.1 * math.cos(a), ccy + 1.1 * math.sin(a), chz), (ccx, ccy, z_in(0) - 0.2), 0.015, 4)
    kit.obj("lodge_chandelier", cr, [K.fgm(kit, "iron_dark")], col="DRESSING")
    bulbs = K.new_bm()
    for k in range(n):
        a = 2 * math.pi * k / n
        K.bm_ball(bulbs, (ccx + 1.1 * math.cos(a), ccy + 1.1 * math.sin(a), chz + 0.12), 0.06, 8, 6,
                  rand=rng.random(), scale=(1.0, 1.0, 1.5))
    K.glow_obj(kit, "lodge_chandelier_bulbs", bulbs, K.fgm(kit, "bulb_lit"))
    K.plight(kit, "chandelier_light", "POINT", (ccx, ccy, chz - 0.2), "#ffb46a", 260.0, radius=0.9, volume=0.4)
    K.plight(kit, "lodge_fill_light", "POINT", (LX, LY + 6.5, 3.0), "#ff9e50", 160.0, radius=1.5, volume=0.2,
             shadow=False)
    K.plight(kit, "loft_light", "POINT", (LX + 1.5, LY + 7.5, lz + 1.2), "#ffbb78", 70.0, radius=0.5, volume=0.2)
    # warm back-lit plaster above the loft (the lit room reads through the glass from far away)
    pw = K.new_bm()
    K.bm_poly_slab(pw, _oriented([(LX - lw, y1 - 0.36, lz + 0.1), (LX + lw, y1 - 0.36, lz + 0.1),
                                  (LX, y1 - 0.36, z_in(0) - 0.3)], (0, -1, 0)), 0.02)
    K.glow_obj(kit, "lodge_loft_wall", pw, kit.mat("c_loft_glow", "#d9a070", 0.8, emit=0.9, emit_color="#ffb070"),
               smooth=False)
    # ------------------------------------------------------------------ the deck
    dz = FLOOR
    deck = K.plank_deck(kit, "lodge_deck", -21.6, -3.4, -6.2, -1.0, joints=2)
    deck.location.z = dz
    jb = B.bm("c_deck_frame", [wood], bevel=0.01)
    for xx in (-21.4, -17.0, -12.6, -8.2, -3.6):
        for yy in (-6.0, -3.5):
            K.bm_box(jb, (xx, yy, (dz - 0.1) / 2 - 0.1), (0.22, 0.22, dz + 0.1))
    K.bm_box(jb, (-12.5, -6.1, dz - 0.2), (18.2, 0.12, 0.3))
    for k in range(5):                                                       # front stairs
        K.bm_box(jb, (-9.0, -6.55 - k * 0.32, dz - 0.18 * (k + 1)), (2.2, 0.32, 0.1), rand=rng.random())
    stp = K.new_bm()
    K.bm_box(stp, (-9.0, -7.1, 0.12), (2.2, 1.0, 0.24))
    kit.obj("deck_bottom_step", stp, [K.fgm(kit, "deck")], col="WALK", bevel=0.01)
    K.railing(kit, "deck_rail_front_w", [(-21.5, -6.05), (-10.15, -6.05)], h=1.0, spacing=0.14, post=2.4, z=dz,
              iron="iron_dark")
    K.railing(kit, "deck_rail_front_e", [(-7.85, -6.05), (-3.5, -6.05), (-3.5, -1.2)], h=1.0, spacing=0.14, post=2.4,
              z=dz, iron="iron_dark")
    K.railing(kit, "deck_rail_west", [(-21.5, -6.05), (-21.5, -1.2)], h=1.0, spacing=0.14, post=2.4, z=dz,
              iron="iron_dark")
    # festoon posts and string lights: along the front and up to the gable
    hooks = []
    pb = B.bm("c_festoon_posts", [wood], bevel=0.008)
    for xx in (-21.4, -15.6, -10.3, -7.7, -3.6):
        K.bm_box(pb, (xx, -6.15, dz + 1.6), (0.14, 0.14, 3.2))
        K.bm_beam(pb, (xx, -6.15, dz + 3.15), (xx, -5.85, dz + 3.15), 0.06, 0.06)
        hooks.append((xx, -5.85, dz + 3.1))
    for k, (a, b) in enumerate(zip(hooks[:-1], hooks[1:])):
        K.string_lights(kit, B, "deck_lights_%d" % k, a, b, sag=0.35, spacing=0.4, lights=(5,),
                        flick=(7,) if k == 2 else (), dead=0.08)
    for k, (h, dx) in enumerate(((hooks[1], -4.0), (hooks[2], -2.0), (hooks[3], 2.0))):
        K.string_lights(kit, B, "gable_lights_%d" % k, h, (LX + dx, LY - 0.7, z_in(dx) - 0.4), sag=0.5, spacing=0.42,
                        lights=(4,) if k == 1 else (), dead=0.1)
    for k, x in enumerate((-18.2, -16.8, -11.6, -5.6, -4.6)):
        KC.adirondack(kit, K, B, K.LF((x, -2.6 - 0.6 * (k % 2), dz), 180.0 + rng.uniform(-20, 20)), 0, 0, 0)
    K.wall_lantern(kit, "lodge_lantern_w", LX - 4.8 - 1.5, LY - 0.05, FLOOR + 2.1, energy=26.0)
    K.wall_lantern(kit, "lodge_lantern_e", LX + 4.8 + 1.5, LY - 0.05, FLOOR + 2.1, energy=26.0)
    # flags on poles by the stairs
    for k, (fx, col) in enumerate(((-11.0, "#b8302a"), (-7.0, "#1f4f8a"))):
        fp = K.new_bm()
        K.bm_cyl(fp, (fx, -7.6, -0.2), 0.06, 8.2, 8, r2=0.035)
        K.bm_ball(fp, (fx, -7.6, 8.05), 0.09, 8, 6)
        kit.obj("flagpole_%d" % k, fp, [K.fgm(kit, "iron_dark")], col="SOLID")
        fb = K.new_bm()
        K.bm_box(fb, (0.55, 0.0, -0.85), (1.1, 0.02, 1.7))
        fo = kit.obj("flag_%d" % k, fb, [kit.mat("c_flag_%d" % k, col, 0.7, kind="painted_wood", tile=2.0, wear=0.2)],
                     col="DRESSING")
        fo.location = (fx + 0.06, -7.6, 7.85 - 1.1)
        fo.rotation_euler = (0.0, -math.pi / 2, rng.uniform(-0.3, 0.3))
        fo["flap"] = 14.0
    # ------------------------------------------------------------------ plaza: fire pit, chairs, ski racks
    fpx, fpy = -2.0, -11.0
    pit = K.new_bm()
    for k in range(16):
        a = 2 * math.pi * k / 16
        KC.rock(K, pit, (fpx + 1.05 * math.cos(a), fpy + 1.05 * math.sin(a), 0.12), (0.32, 0.24, 0.26), rng)
    kit.obj("fire_pit", pit, [stone], col="SOLID", smooth=True)
    for k in range(5):
        a = k * 1.25
        K.bm_rod(lg, (fpx - 0.5 * math.cos(a), fpy - 0.5 * math.sin(a), 0.12),
                 (fpx + 0.15 * math.cos(a), fpy + 0.15 * math.sin(a), 0.45), 0.08, 8)
    KC.flames(kit, K, "pit_fire", (fpx, fpy, 0.15), size=0.85, n=9, light=(180.0, "#ff7020"))
    pe = K.new_bm()
    K.bm_cyl(pe, (fpx, fpy, 0.05), 0.75, 0.08, 14)
    K.glow_obj(kit, "pit_embers", pe, kit.mats["c_embers"], smooth=False)
    for k in range(5):
        a = math.radians(200 + k * 36)
        x, y = fpx + 2.6 * math.cos(a), fpy + 2.6 * math.sin(a)
        yaw = math.degrees(math.atan2(-(fpx - x), (fpy - y))) + 180.0
        KC.adirondack(kit, K, B, K.LF((x, y, 0.0), yaw), 0, 0, 0)
    KC.ski_rack(kit, K, B, "ski_rack_deck", (-12.6, -8.8, 0.0), 0.0, n=9)
    KC.ski_rack(kit, K, B, "ski_rack_lift", (6.0, -4.5, 0.0), 75.0, n=7)
    # snow banks shovelled along the plaza edges
    bk = B.bm("c_snowbanks", [snow], smooth=True)
    for k in range(26):
        x = rng.uniform(-30.0, 28.0)
        y = rng.choice((-27.0, -25.5)) + rng.uniform(-1.0, 1.0)
        KC.rock(K, bk, (x, y, 0.0), (rng.uniform(1.2, 2.4), rng.uniform(0.8, 1.3), rng.uniform(0.5, 0.9)), rng)
    # ------------------------------------------------------------------ rental hut (west)
    hut = KC.log_cabin(kit, K, B, "rental_hut", (-28.0, -2.0, 0.0), 20.0, W=6.0, D=4.5, H=2.8,
                       front_open=((-2.2, -0.9, 0.8, 2.1), (-0.3, 0.7, 0.0, 2.2), (1.2, 2.4, 0.8, 2.1)),
                       side_open=(), back_open=(), chimney=False)
    hf = hut["f"]
    wb = K.new_bm()
    KC.window_lf(kit, K, B, hf, wb, -1.55, 1.45, 1.1, 1.2, -0.17, "flicker", "open", 0, 1, "hut_l")
    KC.window_lf(kit, K, B, hf, wb, 1.8, 1.45, 1.1, 1.2, -0.17, "tv", None, 0, 1, "hut_r", light=(30.0, "#8fb0ff"))
    kit.obj("rental_hut_windows", wb, [kit.mat("c_trim", "#4a3324", 0.75, kind="wood", tile=0.8, bump=0.5,
                                                rand_tint=0.3, **KC.SNOWCAP), kit.mat("c_glass_dark", "#14202c", 0.06)],
            col="DRESSING", bevel=0.004)
    sbm = K.new_bm()
    hf.box(sbm, (0.0, -0.2, 3.25), (3.4, 0.1, 0.6), rand=0.3)
    kit.obj("rental_sign", sbm, [kit.mat("c_sign_green", "#24493a", 0.6, kind="painted_wood", tile=1.0, wear=0.5)],
            col="DRESSING", bevel=0.01)
    K.sign_text(kit, "rental_sign_text", "SKI RENTAL", hf.p((0.0, -0.27, 3.25)), 20.0, 0.32,
                kit.mat("c_sign_cream", "#efe2c2", 0.5), fit=3.0)
    # ------------------------------------------------------------------ the chairlift
    zB = 3.9
    b0 = (lift_x(2.0), 2.0, zB)
    t0 = (lift_x(170.0), 170.0, T(lift_x(170.0), 170.0) + 4.2)
    up = KC.chairlift(kit, K, B, "lift", b0, t0, R=3000.0, gap=1.8, spacing=12.0, speed=1.15, duration=13.0,
                      towers=(0.13, 0.3, 0.48, 0.66, 0.84), terrain=T)
    # bottom terminal: bullwheel, A-legs, canopy with lit sign, loading ramp, operator hut
    steel = kit.mats["c_lift_steel"]
    tm = K.new_bm()
    bx, by = b0[0], b0[1]
    K.bm_cyl(tm, (bx, by - 0.2, zB - 0.05), 1.05, 0.22, 24)                             # bullwheel
    K.bm_cyl(tm, (bx, by - 0.2, zB + 0.17), 0.3, 0.9, 12)
    K.bm_box(tm, (bx, by + 1.6, zB + 1.2), (1.4, 4.2, 0.8))                              # drive housing
    for s in (-1, 1):
        K.bm_beam(tm, (bx + s * 1.9, by + 1.0, -0.2), (bx + s * 0.6, by + 1.0, zB + 0.9), 0.3, 0.3)
        K.bm_beam(tm, (bx + s * 1.9, by + 2.6, -0.2), (bx + s * 0.6, by + 2.6, zB + 0.9), 0.3, 0.3)
    kit.obj("lift_terminal", tm, [steel], col="SOLID", bevel=0.02)
    cn = K.new_bm()
    K.bm_poly_slab(cn, _oriented([(bx - 3.4, by - 3.2, zB + 2.3), (bx + 3.4, by - 3.2, zB + 2.3),
                                  (bx + 3.4, by + 4.5, zB + 2.9), (bx - 3.4, by + 4.5, zB + 2.9)], (0, 0, 1)), 0.18)
    K.bm_box(cn, (bx, by - 3.25, zB + 1.95), (6.9, 0.16, 0.75), mi=1)                     # sign fascia
    for xx in (bx - 3.2, bx + 3.2):
        K.bm_box(cn, (xx, by + 4.2, (zB + 2.5) / 2), (0.24, 0.24, zB + 2.6))
    kit.obj("lift_canopy", cn, [kit.mat("c_canopy", "#2c3036", 0.5, kind="corrugated", tile=1.0, metallic=0.5,
                                         wear=0.3, **KC.SNOWCAP),
                                 kit.mat("c_fascia", "#1d3557", 0.5, kind="painted_wood", tile=1.0, wear=0.3)],
            col="DRESSING", bevel=0.01)
    cs = K.new_bm()
    K.bm_poly_slab(cs, _oriented([(bx - 3.4, by - 3.2, zB + 2.62), (bx + 3.4, by - 3.2, zB + 2.62),
                                  (bx + 3.4, by + 4.5, zB + 3.18), (bx - 3.4, by + 4.5, zB + 3.18)], (0, 0, 1)), 0.2)
    kit.obj("lift_canopy_snow", cs, [snow], col="DRESSING", bevel=0.05)
    K.sign_text(kit, "lift_sign_text", "SUMMIT EXPRESS", (bx, by - 3.36, zB + 1.95), 0.0, 0.42,
                kit.mat("c_lift_sign_glow", "#fff2d6", 0.4, emit=5.0, emit_color="#ffe6b0"), fit=6.2)
    flood = KC.pole_light(kit, K, B, "lift_flood", bx - 4.2, by - 1.5, 0.0, h=6.5, energy=0.0, yaw=60.0)
    K.plight(kit, "lift_flood_light", "SPOT", flood, "#cfe2ff", 900.0, radius=0.15, volume=0.8, keep=True,
             rot=_aim(flood, (2.0, 10.0, 0.0)), spot=(70.0, 0.5))
    ramp = K.new_bm()
    K.bm_box(ramp, (bx, by - 0.6, 0.25), (6.0, 6.0, 0.5))
    kit.obj("lift_load_ramp", ramp, [packed], col="WALK", bevel=0.05)
    mz = B.bm("c_maze", [kit.mat("c_maze_pole", "#c8c2b4", 0.5, kind="painted_wood", tile=1.0, wear=0.4)])
    for k in range(7):
        y = by - 4.6 - k * 1.3
        for xx in (bx - 2.4, bx + 2.4):
            K.bm_cyl(mz, (xx, y, 0.0), 0.04, 1.0, 6)
        kit.rope("maze_rope_%d" % k, [(bx - 2.4, y, 0.95), (bx, y, 0.8), (bx + 2.4, y, 0.95)], 0.012,
                 kit.mat("c_maze_rope", "#c23b2e", 0.6))
    oh = K.new_bm()
    K.bm_box(oh, (bx + 5.0, by - 2.0, 1.3), (2.0, 2.0, 2.6))
    K.bm_poly_slab(oh, _oriented([(bx + 3.8, by - 3.2, 2.75), (bx + 6.2, by - 3.2, 2.75), (bx + 6.2, by - 0.8, 2.9),
                                  (bx + 3.8, by - 0.8, 2.9)], (0, 0, 1)), 0.15, mi=1)
    kit.obj("operator_hut", oh, [kit.mat("c_hut_red", "#8a2f26", 0.6, kind="painted_wood", tile=1.0, wear=0.4,
                                         **KC.SNOWCAP), kit.mats["c_canopy"]], col="SOLID", bevel=0.02)
    ow = K.new_bm()
    K.bm_box(ow, (bx + 5.0, by - 3.02, 1.65), (1.4, 0.05, 0.9))
    K.glow_obj(kit, "operator_window", ow, kit.mat("c_op_window", "#d8f0ff", 0.3, emit=5.0, emit_color="#bfe6ff"),
               smooth=False)
    K.plight(kit, "operator_light", "POINT", (bx + 5.0, by - 2.0, 2.0), "#d0e6ff", 40.0, radius=0.3, volume=0.3,
             keep=True)
    # ------------------------------------------------------------------ the snowcat (cold headlights, beacon)
    sx, sy, syaw = 22.0, 8.0, -100.0
    f = K.LF((sx, sy, T(sx, sy)), syaw)
    sc = K.new_bm()
    for s in (-1, 1):
        f.box(sc, (s * 1.45, 0.0, 0.55), (0.9, 4.6, 1.0), mi=1)                    # tracks
        for k in range(5):
            f.rod(sc, (s * 1.95, -1.8 + k * 0.9, 0.5), (s * 1.0, -1.8 + k * 0.9, 0.5), 0.42, 12, mi=2)
    f.box(sc, (0.0, 0.2, 1.35), (2.2, 4.0, 0.9))                                    # hull
    f.box(sc, (0.0, -0.6, 2.4), (2.1, 1.9, 1.3))                                    # cab
    f.box(sc, (0.0, -0.6, 3.1), (2.2, 2.0, 0.12))
    f.box(sc, (0.0, -3.0, 0.7), (4.4, 0.3, 1.2), mi=2)                              # blade
    for s in (-1, 1):
        f.beam(sc, (s * 0.8, -2.85, 0.9), (s * 0.8, -1.9, 1.3), 0.15, 0.15, mi=2)
    f.box(sc, (0.0, 3.0, 0.6), (3.6, 1.2, 0.7), mi=2)                               # tiller
    kit.obj("snowcat", sc, [kit.mat("c_cat_red", "#c0392b", 0.4, kind="rust", tile=0.6, metallic=0.3, wear=0.25,
                                    **KC.SNOWCAP), kit.mat("c_track", "#1a1b1d", 0.8),
                            kit.mat("c_cat_steel", "#4a4f55", 0.4, metallic=0.7)], col="SOLID", bevel=0.03)
    cg = K.new_bm()
    f.box(cg, (0.0, -1.57, 2.45), (1.9, 0.04, 0.9))
    for s in (-1, 1):
        f.box(cg, (s * 1.07, -0.6, 2.45), (0.04, 1.6, 0.9))
    K.glow_obj(kit, "snowcat_cab_glass", cg, kit.mat("c_cab_glow", "#9fb8d8", 0.1, emit=0.6, emit_color="#9fc0ff"),
               smooth=False)
    hl = K.new_bm()
    for s in (-1, 1):
        f.box(hl, (s * 0.7, -1.62, 3.0), (0.32, 0.06, 0.14))
        f.box(hl, (s * 0.95, -1.72, 1.6), (0.3, 0.06, 0.18))
    K.glow_obj(kit, "snowcat_headlamps", hl, kit.mat("c_headlamp", "#f2f8ff", 0.2, emit=22.0, emit_color="#dbe9ff"),
               smooth=False)
    for s in (-1, 1):
        p = f.p((s * 0.95, -1.9, 1.6))
        K.plight(kit, "snowcat_head_%d" % (s + 1), "SPOT", tuple(p), "#d6e6ff", 700.0, radius=0.08, volume=1.0,
                 keep=True, rot=_aim(p, f.p((s * 1.2, -12.0, 0.2))), spot=(55.0, 0.35))
    bc = K.new_bm()
    K.bm_cyl(bc, (0, 0, 0), 0.13, 0.2, 10, r2=0.09)
    bo = K.glow_obj(kit, "snowcat_beacon", bc, kit.mat("c_beacon", "#ff9a20", 0.3, emit=30.0, emit_color="#ff8a10"))
    bo.location = tuple(f.p((0.0, -0.6, 3.18)))
    bo["blink"], bo["phase"] = 0.9, 0.2
    bl = K.plight(kit, "snowcat_beacon_light", "POINT", tuple(f.p((0.0, -0.6, 3.5))), "#ff8a10", 90.0, radius=0.1,
                  volume=0.6, keep=True)
    bl["blink"], bl["phase"] = 0.9, 0.2
    # ------------------------------------------------------------------ slope lights up the piste's west edge
    spots = []
    for k in range(13):
        y = 18.0 + k * 11.0
        x = piste_x(y) - 15.5 + rng.uniform(-0.4, 0.4)
        p = KC.pole_light(kit, K, B, "slope_%d" % k, x, y, T(x, y), h=5.0, yaw=-90.0,
                          energy=300.0 if k % 3 == 0 else 0.0, glow_key="c_pole_glow_flk" if k == 4 else "c_pole_glow")
        spots.append(p)
    for k in range(9):                                                      # and along the lift line, dimmer
        y = 24.0 + k * 15.0
        x = lift_x(y) + 3.2
        KC.pole_light(kit, K, B, "liftline_%d" % k, x, y, T(x, y), h=4.0, yaw=90.0)
    # trail marker post at the foot of the piste
    tp = K.new_bm()
    K.bm_beam(tp, (-7.0, 13.0, -0.1), (-7.0, 13.0, 2.6), 0.12, 0.12)
    for k, (zz, w) in enumerate(((2.25, 1.7), (1.65, 1.7))):
        K.bm_poly_slab(tp, _oriented([(-7.9, 12.9, zz - 0.22), (-6.1, 12.9, zz - 0.22), (-5.75, 12.9, zz),
                                      (-6.1, 12.9, zz + 0.22), (-7.9, 12.9, zz + 0.22)], (0, -1, 0)), 0.04, mi=1 + k)
    kit.obj("trail_sign", tp, [wood, kit.mat("c_trail_blue", "#1f4f9a", 0.5), kit.mat("c_trail_black", "#16171a", 0.5)],
            col="SOLID", bevel=0.005)
    K.sign_text(kit, "trail_sign_a", "BEAR RUN", (-6.95, 12.85, 2.25), 0.0, 0.2, kit.mat("c_sign_white", "#f2f2ee", 0.5),
                fit=1.4)
    K.sign_text(kit, "trail_sign_b", "THE CHUTE", (-6.95, 12.85, 1.65), 0.0, 0.2, kit.mats["c_sign_white"], fit=1.4)
    # piste-edge boundary poles with orange tips
    pp = B.bm("c_piste_poles", [kit.mat("c_pole_orange", "#e06a1a", 0.5), K.fgm(kit, "iron_dark")])
    for k in range(18):
        y = 15.0 + k * 7.0
        for s in (-1, 1):
            x = piste_x(y) + s * 15.0
            if s > 0 and abs(x - lift_x(y)) < 4.0:
                continue
            K.bm_cyl(pp, (x, y, T(x, y) - 0.1), 0.03, 1.6, 6)
            K.bm_cyl(pp, (x, y, T(x, y) + 1.2), 0.035, 0.4, 6, mi=0)
    # ------------------------------------------------------------------ snow-loaded spruce
    pm, bkm = KC.pine_mat(kit), KC.bark_mat(kit)
    near = B.bm("c_pines_near", [pm, bkm])
    mid = B.bm("c_pines_mid", [pm, bkm])
    far = B.bm("c_pines_far", [KC.pine_mat(kit, snow=True)])

    def free(x, y, pad=0.0):
        if -34.0 - pad < x < 30.0 + pad and -30.0 - pad < y < 15.0 + pad:
            return False                                                # base area
        if y > 10.0 and abs(x - piste_x(y)) < 17.0 + pad:
            return False                                                # the piste
        if y > -6.0 and abs(x - lift_x(y)) < 5.0 + pad:
            return False                                                # the lift cut
        return True
    trunks = []
    placed = 0
    while placed < 150:
        x, y = rng.uniform(-60.0, 60.0), rng.uniform(-50.0, 70.0)
        if not free(x, y, 0.8):
            continue
        h = rng.uniform(9.0, 17.0)
        KC.pine(K, near, x, y, T(x, y), h, h * rng.uniform(0.26, 0.33), rng)
        trunks.append((x, y))
        placed += 1
    for k in range(30):                                                    # a few close to the plaza edge
        x, y = rng.uniform(-40.0, 40.0), rng.uniform(-40.0, -30.5)
        h = rng.uniform(8.0, 14.0)
        KC.pine(K, near, x, y, T(x, y), h, h * 0.3, rng)
    placed = 0
    while placed < 650:
        x, y = rng.uniform(-150.0, 150.0), rng.uniform(-80.0, 220.0)
        if not free(x, y, 0.0) or (abs(x) < 60 and -50 < y < 70):
            continue
        h = rng.uniform(10.0, 18.0)
        KC.pine(K, mid, x, y, T(x, y), h, h * 0.3, rng, tiers=6)
        placed += 1
    placed = 0
    while placed < 1400:
        x, y = rng.uniform(-220.0, 220.0), rng.uniform(-110.0, 390.0)
        if not free(x, y, -2.0) or (abs(x) < 150 and -80 < y < 220):
            continue
        h = rng.uniform(11.0, 20.0)
        KC.far_cone(K, far, x, y, T(x, y), h, h * 0.27, rng)
        placed += 1
    for k, (x, y) in enumerate(trunks):
        if abs(x) < 45.0 and -40.0 < y < 30.0:
            tb = K.new_bm()
            K.bm_cyl(tb, (x, y, T(x, y) - 0.2), 0.32, 3.0, 8)
            o = kit.obj("pine_trunk_%d" % k, tb, [bkm], col="SOLID")
            o.hide_render = True
    # ------------------------------------------------------------------ far range, mist, sky
    ridge = kit.mat("c_ridge", "#2a3240", 0.9, kind="stone", tile=8.0, bump=0.3, grime=0.0, moss=1.0, moss_top=1.6,
                    moss_z=-99.0, moss_band=0.1, moss_color="#cfdbea")
    KC.ridge_line(kit, K, "range_near", -320.0, 320.0, 400.0, 60.0,
                  [(-160.0, 70.0, 90.0), (-40.0, 95.0, 70.0), (60.0, 120.0, 80.0), (190.0, 80.0, 90.0)],
                  rng, ridge, depth=60.0, step=7.0)
    KC.ridge_line(kit, K, "range_far", -420.0, 420.0, 560.0, 70.0,
                  [(-250.0, 110.0, 120.0), (-90.0, 150.0, 110.0), (130.0, 170.0, 120.0), (300.0, 120.0, 110.0)],
                  rng, kit.mat("c_ridge_far", "#3a4458", 0.9, moss=1.0, moss_top=1.6, moss_z=-99.0, moss_band=0.1,
                               moss_color="#b7c6dc"), depth=60.0, step=10.0)
    for k, (c, s, dn) in enumerate((((0.0, 60.0, 6.0), (120.0, 60.0, 12.0), 0.03),
                                    ((-60.0, 0.0, 3.0), (40.0, 80.0, 6.0), 0.04),
                                    ((70.0, 20.0, 3.0), (40.0, 80.0, 6.0), 0.04))):
        K.fog_bank(kit, "mist_%d" % k, c, s, density=dn, drift=1.5 + 0.5 * k)
    KC.night_sky(kit, K, (0.0, -20.0, 2.0), az=158.0, el=12.0, dist=150.0, stars=260, clouds=10, moon_r=5.0,
                 moon_light=0.12)
    B.flush()
    fo = bpy.data.objects.get("c_pole_glow_flk")
    if fo is not None:
        fo["emit_flicker"], fo["phase"] = 0.9, 1.3
    # ------------------------------------------------------------------ anchors
    kit.spawn("deck_east", (-5.0, -3.6, dz), 160.0)
    kit.spawn("fire_pit", (-0.2, -8.6, 0.0), 180.0)
    kit.spawn("lift_maze", (bx, by - 6.5, 0.0), 200.0)
    kit.spawn("plaza", (-4.0, -16.0, 0.0), 170.0)
    kit.spawn("deck_stairs", (-9.0, -7.3, 0.24), 180.0)
    kit.waypoint("crane_establish", (16.0, -32.0, 15.0), (-6.0, 8.0, 4.0), 24)
    kit.waypoint("plaza_glide", (3.0, -21.0, 2.0), (0.0, 7.0, 3.2), 28)
    kit.waypoint("ots_deck", (-4.35, -5.05, dz + 1.8), (0.0, 12.0, 3.4), 32)
    kit.waypoint("low_snow", (3.0, -2.5, 0.3), (0.0, 12.0, 4.0), 20)
    kit.waypoint("reveal_lift", (6.5, -8.5, 2.2), (0.0, 12.0, 3.5), 22)
    kit.waypoint("reveal_uphill", (-3.0, 32.0, T(-3.0, 32.0) + 5.5), (0.0, 12.0, 2.5), 24)
    beast = (0.0, 12.0, 4.0)
    K.audit(kit, [("creature zone", (-4.0, 8.0, 0.1), (4.5, 16.5, 9.0), "SOLID"),
                  ("deck walkway", (-20.8, -5.6, dz + 0.05), (-4.0, -2.0, dz + 1.9), "SOLID")],
            sights=[("ots_deck -> beast", kit.waypoints["ots_deck"]["pos"], beast),
                    ("low_snow -> beast", kit.waypoints["low_snow"]["pos"], beast),
                    ("reveal_lift -> beast", kit.waypoints["reveal_lift"]["pos"], beast)])
    return {"name": "A-frame ski lodge at the foot of a lit piste, blue hour", "recommended_lighting": "twilight_dusk"}
