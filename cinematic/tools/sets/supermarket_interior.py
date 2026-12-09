"""supermarket_interior: a small-town supermarket at night, lit by fluorescent tubes. Fully enclosed.

The room runs x -12..12, y -10..14, floor z = 0, ceiling z = 4.2; +y north. The entrance (sliding glass doors,
x -2..2) is in the south wall, with dark windows to the car park either side. Three checkout lanes stand
inside the entrance on the west side; four shelving gondolas make three aisles (AISLE_01..03) running north;
freezer cases line the east wall; a deli counter with a back room door sits along the north wall.

Markers (empties in ANCHORS and the manifest's "markers"):
    LOC_*   places to stand (also registered as spawns, so the director can use them)
    SURF_*  surfaces to set props on (counter tops, shelf fronts)
    LANE_*  walking lanes (two points each) for background shoppers
    INDOOR_* places for a creature inside (behind the counters)
Every LOC / INDOOR marker is raycast at build time: rays in 8 horizontal directions and straight up must hit
the set's own walls and ceiling, and the floor must be under it, or the build fails ("never mid-street").
"""
from __future__ import annotations

import math

ROOM = {"min": [-12.0, -10.0, 0.0], "max": [12.0, 14.0, 4.2]}
CZ = 4.2
WALL_T = 0.3

GONDOLAS_X = (-7.0, -1.5, 4.0)            # aisles 4.5 m clear: 01 at x -4.25, 02 at 1.25, 03 at 7.25 (freezers)
GONDOLA_Y = (-0.5, 10.0)
CHECKOUTS_X = (-9.0, -6.0, -3.0)
CHECKOUT_Y = -5.6
PRODUCT_COLORS = ["#d8322a", "#f2c230", "#2f6fd0", "#3aa04a", "#f08a24", "#e8e2d2", "#8a3fb0", "#1f9fa8",
                  "#c2185b", "#6d4c41"]


def build(kit, K):
    import bpy
    rng = kit.rng
    B = K.Batch(kit)
    kit.water_z = -2.0                                       # dry indoors
    floor_m = kit.mat("c_store_floor", "#d9d6cf", 0.22, kind="tiles", tile=1.25, bump=0.15, macro=0.4, grime=0.5,
                      rand_tint=0.12)
    wall_m = kit.mat("c_store_wall", "#e3e0d6", 0.85, kind="plaster", tile=3.0, grime=0.35, macro=0.4)
    trim_m = kit.mat("c_store_trim", "#2e7d4f", 0.5)
    ceil_m = kit.mat("c_store_ceiling", "#c9c7c0", 0.9, kind="plaster", tile=1.2, grime=0.2)
    shelf_m = kit.mat("c_gondola", "#e9ebee", 0.4, metallic=0.2)
    steel_m = kit.mat("c_steel", "#9aa0a6", 0.3, metallic=0.8)
    belt_m = kit.mat("c_belt", "#1a1a1c", 0.7)
    counter_m = kit.mat("c_counter", "#c8452f", 0.45, kind="painted_wood", tile=1.0, wear=0.2)
    product_m = kit.mat("c_products", "#d8322a", 0.55, palette=PRODUCT_COLORS, rand_tint=0.15)
    glass_m = kit.mat("c_store_glass", "#9fb4c4", 0.05, metallic=0.0)
    night_m = kit.mat("c_night_glass", "#0b1220", 0.1, emit=0.15, emit_color="#1d2a44")
    tube_m = kit.mat("c_fluoro_tube", "#f4f7ff", 0.3, emit=9.0, emit_color="#eef3ff")
    fridge_m = kit.mat("c_fridge_glow", "#dff2ff", 0.2, emit=3.5, emit_color="#cfeaff")
    sign_m = kit.mat("c_aisle_sign", "#1f5fa8", 0.5)
    sign_txt = kit.mat("c_sign_white", "#ffffff", 0.5, emit=1.2, emit_color="#ffffff")
    red_txt = kit.mat("c_sign_red", "#ff3b2f", 0.4, emit=6.0, emit_color="#ff3b2f")

    # ------------------------------------------------------------------ shell: floor, walls, ceiling
    fl = K.new_bm()
    K.bm_box(fl, (0.0, 2.0, -0.1), (24.0, 24.0, 0.2))
    kit.obj("store_floor", fl, [floor_m], col="WALK")
    lot = K.new_bm()                                          # the car park outside the doors (seen, not walked)
    K.bm_box(lot, (0.0, -18.0, -0.12), (40.0, 15.0, 0.2))
    kit.obj("car_park", lot, [kit.mat("c_asphalt", "#2a2b2e", 0.8, kind="stone", tile=3.0)], col="DRESSING")
    x0, x1, y0, y1 = ROOM["min"][0], ROOM["max"][0], ROOM["min"][1], ROOM["max"][1]
    walls = [("wall_n", (0.0, y1 + WALL_T / 2, CZ / 2), (x1 - x0 + 2 * WALL_T, WALL_T, CZ)),
             ("wall_w", (x0 - WALL_T / 2, 2.0, CZ / 2), (WALL_T, y1 - y0, CZ)),
             ("wall_e", (x1 + WALL_T / 2, 2.0, CZ / 2), (WALL_T, y1 - y0, CZ))]
    for name, c, s in walls:
        w = K.new_bm()
        K.bm_box(w, c, s)
        K.bm_box(w, (c[0], c[1], 0.15), (s[0] + 0.02, s[1] + 0.02, 0.3), mi=1)          # kick strip
        kit.obj(name, w, [wall_m, trim_m])
    # south wall: solid piers around two windows and the door opening (x -2..2)
    for name, xa, xb in (("wall_s_w", x0 - WALL_T, -9.0), ("wall_s_mw", -4.0, -2.0), ("wall_s_me", 2.0, 4.0),
                         ("wall_s_e", 9.0, x1 + WALL_T)):
        w = K.new_bm()
        K.bm_box(w, ((xa + xb) / 2, y0 - WALL_T / 2, CZ / 2), (xb - xa, WALL_T, CZ))
        kit.obj(name, w, [wall_m])
    for name, xa, xb in (("wall_s_win_w", -9.0, -4.0), ("wall_s_win_e", 4.0, 9.0)):
        w = K.new_bm()                                        # sill below, header above the window
        K.bm_box(w, ((xa + xb) / 2, y0 - WALL_T / 2, 0.45), (xb - xa, WALL_T, 0.9))
        K.bm_box(w, ((xa + xb) / 2, y0 - WALL_T / 2, CZ - 0.5), (xb - xa, WALL_T, 1.0))
        kit.obj(name, w, [wall_m])
        g = K.new_bm()
        K.bm_box(g, ((xa + xb) / 2, y0 - WALL_T / 2, 1.8), (xb - xa, 0.04, 1.8))
        kit.obj(name + "_glass", g, [night_m], col="SOLID")
    hd = K.new_bm()
    K.bm_box(hd, (0.0, y0 - WALL_T / 2, CZ - 0.6), (4.0, WALL_T, 1.2))                    # door header
    kit.obj("wall_s_door_header", hd, [wall_m])
    dr = B.bm("doors", [steel_m, glass_m], col="DRESSING")
    for sx in (-1, 1):                                         # sliding doors parted 1.4 m: the way in is open
        cx = sx * 1.35
        K.bm_box(dr, (cx, y0 - 0.05, 1.5), (1.3, 0.06, 3.0), mi=1)
        K.bm_box(dr, (cx, y0 - 0.05, 0.04), (1.3, 0.09, 0.08))
        K.bm_box(dr, (cx, y0 - 0.05, 2.98), (1.3, 0.09, 0.08))
        K.bm_box(dr, (cx + sx * 0.62, y0 - 0.05, 1.5), (0.07, 0.09, 3.0))
    ce = K.new_bm()
    K.bm_box(ce, (0.0, 2.0, CZ + 0.1), (x1 - x0 + 2 * WALL_T, y1 - y0 + 2 * WALL_T, 0.2))
    kit.obj("ceiling", ce, [ceil_m])
    tb = K.new_bm()                                            # fluorescent troffers: emissive tubes in rows
    for ty in range(-8, 14, 4):
        for tx in (-9.0, -5.5, -1.5, 2.5, 6.5, 9.5):
            K.bm_box(tb, (tx, ty + 0.5, CZ - 0.03), (0.6, 2.4, 0.05))
    K.glow_obj(kit, "fluoro_tubes", tb, tube_m, smooth=False)
    for k, ty in enumerate(range(-8, 14, 4)):                  # the real light: one area light per row section
        for j, tx in enumerate((-7.0, -1.5, 4.5, 9.5)):
            ob = K.plight(kit, "fluoro_%d_%d" % (k, j), "AREA", (tx, ty + 0.5, CZ - 0.15), "#eef2ff", 220.0,
                          volume=0.0, shadow=(j % 2 == 0), size=1.6)
            ob.data.shape = "RECTANGLE"
            ob.data.size_y = 3.0
            ob["fluoro"] = 1

    # ------------------------------------------------------------------ gondolas (aisles)
    ga, gb = GONDOLA_Y
    L = gb - ga
    for i, gx in enumerate(GONDOLAS_X):
        g = K.new_bm()
        K.bm_box(g, (gx, (ga + gb) / 2, 0.08), (1.0, L, 0.16), mi=0)                       # base plinth
        K.bm_box(g, (gx, (ga + gb) / 2, 1.0), (0.08, L, 1.9), mi=0)                        # back panel
        for z in (0.2, 0.62, 1.04, 1.46, 1.88):
            K.bm_box(g, (gx, (ga + gb) / 2, z), (1.0, L, 0.04), mi=0)                      # shelves
        for e in (ga, gb):
            K.bm_box(g, (gx, e, 1.0), (1.04, 0.06, 2.0), mi=0)                             # end caps
        kit.obj("gondola_%d" % (i + 1), g, [shelf_m])
        pr = B.bm("products_%d" % (i + 1), [product_m], col="DRESSING")
        for side in (-1, 1):
            for z in (0.24, 0.66, 1.08, 1.5):
                y = ga + 0.15
                while y < gb - 0.25:
                    w = rng.uniform(0.18, 0.42)
                    h = rng.uniform(0.2, 0.36)
                    if rng.random() > 0.08:                                                  # a few gaps
                        K.bm_box(pr, (gx + side * 0.3, y + w / 2, z + h / 2), (0.36, w * 0.92, h),
                                 rand=K.slot(rng.randrange(len(PRODUCT_COLORS)), len(PRODUCT_COLORS), rng))
                    y += w
        # hanging aisle sign above each aisle (between this gondola and the next, the last one by the freezers)
        if True:
            ax = (gx + (GONDOLAS_X[i + 1] if i < len(GONDOLAS_X) - 1 else 10.5)) / 2
            sb = B.bm("aisle_signs", [sign_m, steel_m], col="DRESSING")
            K.bm_box(sb, (ax, 4.0, 3.3), (1.4, 0.06, 0.5))
            for sx in (-0.5, 0.5):
                K.bm_box(sb, (ax + sx, 4.0, 3.75), (0.02, 0.02, 0.4), mi=1)
            K.sign_text(kit, "aisle_sign_%d" % (i + 1), "AISLE %d" % (i + 1), (ax, 3.96, 3.3), 0.0, 0.26,
                        sign_txt, fit=1.2)

    # ------------------------------------------------------------------ checkout lanes
    for i, cx in enumerate(CHECKOUTS_X):
        c = K.new_bm()
        K.bm_box(c, (cx, CHECKOUT_Y, 0.45), (0.8, 2.6, 0.9))
        K.bm_box(c, (cx, CHECKOUT_Y, 0.91), (0.6, 2.4, 0.03), mi=1)                        # belt
        K.bm_box(c, (cx + 0.25, CHECKOUT_Y - 1.0, 1.1), (0.35, 0.4, 0.35), mi=2)            # register (cashier side, +x)
        kit.obj("checkout_%d" % (i + 1), c, [counter_m, belt_m, steel_m], bevel=0.01)
        p = B.bm("lane_lights", [steel_m], col="DRESSING")
        K.bm_box(p, (cx + 0.3, CHECKOUT_Y + 1.2, 1.1), (0.05, 0.05, 2.2))
        K.sign_text(kit, "lane_num_%d" % (i + 1), str(i + 1), (cx + 0.3, CHECKOUT_Y + 1.18, 2.3), 0.0, 0.3,
                    red_txt)
        K.plight(kit, "lane_glow_%d" % (i + 1), "POINT", (cx + 0.3, CHECKOUT_Y + 1.0, 2.3), "#ff4a3a", 6.0,
                 volume=0.0, shadow=False, keep=True)
        # the till screen and the scanner stay on when the store goes dark (battery backup): a cold glow over
        # the belt that lights whoever stands at the lane from below
        K.plight(kit, "till_glow_%d" % (i + 1), "POINT", (cx + 0.1, CHECKOUT_Y - 0.5, 1.55), "#9fe8ff", 55.0,
                 radius=0.25, volume=0.0, shadow=True, keep=True)
        K.plight(kit, "scanner_glow_%d" % (i + 1), "POINT", (cx, CHECKOUT_Y - 0.75, 1.0), "#ff2a2a", 10.0,
                 volume=0.0, shadow=False, keep=True)

    # ------------------------------------------------------------------ freezers (east wall)
    fz = K.new_bm()
    K.bm_box(fz, (11.2, 5.5, 1.1), (1.4, 13.0, 2.2))
    kit.obj("freezers", fz, [steel_m])
    fg = K.new_bm()
    for k in range(9):
        K.bm_box(fg, (10.48, -0.3 + 1.4 * k, 1.15), (0.04, 1.25, 1.7))
    K.glow_obj(kit, "freezer_doors", fg, fridge_m, smooth=False)
    for k, fy in enumerate((0.5, 5.0, 9.5)):                 # the freezers light the aisle cold blue (own power)
        ob = K.plight(kit, "freezer_light_%d" % k, "AREA", (10.2, fy, 1.4), "#9fd8ff", 160.0, volume=0.0,
                      shadow=False, keep=True, rot=(0.0, math.radians(-90.0), 0.0), size=1.2)
        ob.data.shape = "RECTANGLE"
        ob.data.size_y = 4.0
    es = K.new_bm()                                            # EXIT sign over the doors, on the emergency circuit
    K.bm_box(es, (0.0, -9.7, 3.35), (1.0, 0.08, 0.32))
    kit.obj("exit_box", es, [kit.mat("c_exit_box", "#202020", 0.5)], col="DRESSING")
    K.sign_text(kit, "exit_sign", "EXIT", (0.0, -9.75, 3.35), 180.0, 0.22, red_txt)
    K.plight(kit, "exit_glow", "POINT", (0.0, -9.4, 3.2), "#ff3b2f", 25.0, volume=0.0, shadow=False, keep=True)
    for k, (ex, ey) in enumerate(((-4.25, 2.0), (1.25, 2.0), (1.25, 9.0), (-4.25, 9.0), (7.25, 5.0), (-7.0, -5.0),
                                   (-1.0, -5.0), (4.0, -4.0))):   # emergency night lights: dim, cold, readable
        K.plight(kit, "night_light_%d" % k, "POINT", (ex, ey, 3.85), "#9fbaff", 140.0, radius=0.3, volume=0.0,
                 shadow=False, keep=True)

    # ------------------------------------------------------------------ deli counter (north)
    dc = K.new_bm()
    K.bm_box(dc, (0.0, 12.0, 0.55), (6.0, 0.9, 1.1))
    K.bm_box(dc, (0.0, 12.0, 1.15), (6.0, 0.9, 0.08), mi=1)
    kit.obj("deli_counter", dc, [counter_m, steel_m], bevel=0.01)
    K.sign_text(kit, "deli_sign", "DELI", (0.0, 13.95, 3.1), 0.0, 0.6, red_txt)
    bd = K.new_bm()                                            # the back room door, shut
    K.bm_box(bd, (4.5, 13.95, 1.1), (1.2, 0.08, 2.2))
    kit.obj("back_room_door", bd, [kit.mat("c_door_grey", "#6f747a", 0.5)], col="DRESSING")

    # ------------------------------------------------------------------ dressing: carts, baskets, wet sign
    for k in range(4):
        cart(kit, K, B, "cart_%d" % k, (6.6 + 0.55 * k, -8.4, 0.0), 0.0)
    cart(kit, K, B, "cart_aisle", (1.9, 3.0, 0.0), 8.0)
    ws = B.bm("wet_sign", [kit.mat("c_wet_sign", "#f2c230", 0.5)], col="DRESSING")
    K.bm_box(ws, (2.0, -2.0, 0.35), (0.35, 0.02, 0.7), rot_z=0.3)
    B.flush()

    # ------------------------------------------------------------------ markers
    markers = {}

    def mark(name, kind, pos, yaw=0.0, spawn=True):
        markers[name] = {"kind": kind, "pos": [round(v, 3) for v in pos], "yaw": yaw}
        if spawn:
            kit.spawn(name, pos, yaw)
        else:
            kit.empty(name, pos, yaw)

    # order matters: the director's narrator starts at the first spawn
    mark("LOC_FRONT_LANE", "LOC", (2.5, -2.4, 0.0), 0.0)
    mark("AISLE_01_MID", "LOC", (-4.25, 4.5, 0.0), 180.0)
    mark("AISLE_02_MID", "LOC", (1.25, 4.5, 0.0), 180.0)
    mark("AISLE_03_MID", "LOC", (7.25, 4.5, 0.0), 180.0)
    mark("AISLE_02_END", "LOC", (1.25, 10.9, 0.0), 180.0)
    mark("CHECKOUT_COUNTER", "LOC", (-7.2, -5.6, 0.0), 90.0)
    mark("INDOOR_BEHIND_COUNTER", "INDOOR", (-4.8, -5.6, 0.0), -90.0)
    mark("ENTRANCE_DOORS", "LOC", (0.0, -8.6, 0.0), 0.0)
    mark("FREEZER_AISLE", "LOC", (9.3, 4.0, 0.0), -90.0)
    mark("DELI_COUNTER", "LOC", (0.0, 10.9, 0.0), 0.0)
    mark("INDOOR_BEHIND_DELI", "INDOOR", (0.0, 13.0, 0.0), 180.0)
    mark("SURF_CHECKOUT_1", "SURF", (CHECKOUTS_X[0], CHECKOUT_Y, 0.93), spawn=False)
    mark("SURF_CHECKOUT_2", "SURF", (CHECKOUTS_X[1], CHECKOUT_Y + 0.2, 0.93), spawn=False)   # lane 2 belt
    mark("REGISTER_2", "SURF", (CHECKOUTS_X[1] + 0.25, CHECKOUT_Y - 1.0, 1.28), spawn=False)
    mark("COVER_CART_02", "COVER", (1.9, 3.0, 0.0), 8.0, spawn=False)                         # cart_aisle
    mark("SURF_DELI_TOP", "SURF", (0.0, 12.0, 1.2), spawn=False)
    mark("SURF_SHELF_A2", "SURF", (-1.05, 4.5, 1.08), spawn=False)
    for name, a, b in (("LANE_FRONT", (-10.5, -2.4, 0.0), (10.0, -2.4, 0.0)),
                       ("LANE_BACK", (-10.5, 11.0, 0.0), (8.5, 11.0, 0.0)),
                       ("LANE_AISLE_01", (-4.25, -1.6, 0.0), (-4.25, 10.6, 0.0)),
                       ("LANE_AISLE_03", (7.25, -1.6, 0.0), (7.25, 10.6, 0.0))):
        mark(name + "_A", "LANE", a, spawn=False)
        mark(name + "_B", "LANE", b, spawn=False)

    # ------------------------------------------------------------------ cameras (all inside the room)
    kit.waypoint("establish_corner", (10.5, -9.0, 3.4), (-6.0, -3.0, 1.0), 18)
    kit.waypoint("aisle_02_down", (1.25, -1.2, 1.7), (1.25, 9.0, 1.5), 26)
    kit.waypoint("checkout_ots", (-6.6, -8.2, 1.9), (-6.0, -2.0, 1.4), 30)
    kit.waypoint("deli_low", (1.25, 9.0, 0.45), (0.0, 12.5, 2.0), 22)
    kit.waypoint("entrance_in", (0.0, -9.4, 2.2), (-1.0, 4.0, 1.4), 22)

    K.audit(kit, [("front lane", (-11.0, -3.0, 0.1), (11.0, -1.8, 2.0), "SOLID"),
                  ("aisle 02", (-0.6, 0.0, 0.1), (3.0, 9.5, 2.0), "SOLID")])
    check = raycast_markers(kit, markers)
    bad = [n for n, r in check.items() if not r["ok"]]
    if bad:
        raise RuntimeError("markers not enclosed by the set: %s" % ", ".join(bad))
    return {"name": "Small-town supermarket at night, fluorescent tubes, three aisles and checkouts",
            "recommended_lighting": "store_fluorescent",
            "extra": {"setting_type": "interior", "location_id": "supermarket", "room": ROOM,
                      "markers": markers, "marker_check": check}}


def cart(kit, K, B, name, pos, yaw):
    """A wire shopping cart (basket, handle, four wheels) as dressing."""
    m = kit.mat("c_cart_wire", "#b8bec4", 0.3, metallic=0.9)
    f = K.LF(pos, yaw)
    bm = B.bm("carts", [m, kit.mat("c_cart_wheel", "#202022", 0.7)], col="DRESSING")
    f.box(bm, (0.0, 0.0, 0.62), (0.55, 0.85, 0.03))
    for s in (-1, 1):
        f.box(bm, (s * 0.27, 0.0, 0.82), (0.02, 0.85, 0.42))
        f.box(bm, (0.0, s * 0.42, 0.82), (0.55, 0.02, 0.42))
        f.box(bm, (s * 0.25, -0.5, 0.95), (0.03, 0.03, 0.7))
    f.box(bm, (0.0, -0.52, 1.08), (0.55, 0.04, 0.04))
    for sx in (-1, 1):
        for sy in (-1, 1):
            f.box(bm, (sx * 0.22, sy * 0.33, 0.08), (0.05, 0.12, 0.14), mi=1)
            f.box(bm, (sx * 0.22, sy * 0.33, 0.35), (0.02, 0.02, 0.5))


def raycast_markers(kit, markers):
    """Every LOC / INDOOR marker must be inside the walls: 8 horizontal rays and one ray up from chest height
    must hit this set's SOLID geometry within 40 m, and a ray down must hit its WALK floor within 0.5 m."""
    import bpy
    from mathutils import Vector
    dg = bpy.context.evaluated_depsgraph_get()
    sc = bpy.context.scene
    own = {ob.name for ob in kit.root.all_objects}
    out = {}
    for name, m in markers.items():
        if m["kind"] not in ("LOC", "INDOOR"):
            continue
        o = Vector(m["pos"]) + Vector((0.0, 0.0, 1.2))
        hits = []
        for k in range(8):
            a = math.radians(45.0 * k)
            hit, _loc, _n, _i, ob, _mx = sc.ray_cast(dg, o, Vector((math.cos(a), math.sin(a), 0.0)), distance=40.0)
            hits.append(bool(hit and ob.name in own))
        up = sc.ray_cast(dg, o, Vector((0.0, 0.0, 1.0)), distance=10.0)
        down = sc.ray_cast(dg, Vector(m["pos"]) + Vector((0.0, 0.0, 0.3)), Vector((0.0, 0.0, -1.0)), distance=0.8)
        r = {"walls": sum(hits), "ceiling": bool(up[0] and up[4].name in own),
             "floor": bool(down[0] and down[4].name in own)}
        # one ray may leave through the open entrance doors; a street set misses most of them and has no ceiling
        r["ok"] = r["walls"] >= 7 and r["ceiling"] and r["floor"]
        out[name] = r
    return out
