"""Roblox avatar builder, R6 proportions with R15 joints (runs inside Blender, imported by prep_blend.py).

Builds the classic six-part R6 body in exact stud proportions, re-homes an existing
7-bone armature (root, spine, head, arm.L/R, leg.L/R, with its baked clips) onto
R6 joint pivots, dresses the body with classic Shirt/Pants template textures,
puts a crisp 2D face decal on the curved front of the cylinder head, adds separate
3D accessory meshes (hair, hats, glasses) on the head bone, and applies a
Roblox-like "SmoothPlastic" material everywhere.

Units: everything is authored in studs and multiplied by `stud` (meters per stud).
Orientation: character faces -Y, +X is the character's LEFT, Z up (same as before).

R6 numbers (classic rig, studs):
    Torso 2x2x1 centred at y=3 above the ground; legs 1x2x1 at x=+-0.5; arms 1x2x1 at x=+-1.5
    Neck  C0 (0, 1, 0), C1 (0, -0.5, 0)        -> head centre 1.5 above torso centre
    Shoulder C0 (+-1, 0.5, 0), C1 (-+0.5, 0.5, 0) -> arm pivot on the torso edge, 0.5 below the arm top
    Hip   C0 (+-1, -1, 0), C1 (+-0.5, 1, 0)      -> leg pivot at the torso bottom, outer edge
    Head  part 2x1x1 + "Head" SpecialMesh x1.25 -> visible rounded cylinder r 0.6, h 1.2: straight wall
          +-0.3 around the centre, 0.3-stud fillets top and bottom. Visible height 5.1 studs.
    Body parts are boxes with a 0.065-stud 45-degree chamfer (1 segment, hardened normals).
    Attachments: Hat/Hair (0, 0.6, 0) head; FaceFront (0, 0, -0.6); Grip/Foot (0, -1, 0) in the limb.
Numbers measured from a Studio R6 rig export (Motor6D/attachment values) and Roblox's own
head/limb mesh bounds; no Roblox file is copied or bundled - the geometry is generated here.
"""
from __future__ import annotations

import math
import os

import bpy
import bmesh
from mathutils import Matrix, Vector

# ---------------------------------------------------------------------------- constants

# template regions (x0, y0, x1, y1) on the 585x559 classic clothing template
TPL_W, TPL_H = 585, 559
TORSO = {"U": (231, 8, 359, 72), "F": (231, 74, 359, 202), "D": (231, 204, 359, 268),
         "L": (361, 74, 425, 202), "R": (165, 74, 229, 202), "B": (427, 74, 555, 202)}
LIMB_R = {"U": (217, 289, 281, 353), "F": (217, 355, 281, 483), "D": (217, 485, 281, 549),
          "L": (151, 355, 215, 483), "B": (85, 355, 149, 483), "R": (19, 355, 83, 483)}
LIMB_L = {"U": (308, 289, 372, 353), "F": (308, 355, 372, 483), "D": (308, 485, 372, 549),
          "L": (374, 355, 438, 483), "B": (440, 355, 504, 483), "R": (506, 355, 570, 483)}

PLASTIC_COAT = 0.18 # clear-coat weight on every avatar material (0 = the old flat SmoothPlastic)
HEAD_R = 0.60       # studs, visible head radius
HEAD_H = 1.20       # studs, visible head height
HEAD_FILLET = 0.30  # studs, rounding of the top/bottom rim
HEAD_BOTTOM = 3.90  # studs above ground (head centre 4.5; tucks 0.1 into the torso top like Roblox)
FACE_HALF_ANGLE = math.radians(78)  # the decal spans +-78 deg around the front

# decal layout inside the face "square" (u across +-FACE_HALF_ANGLE, v across head height)
EYES_RECT = (0.07, 0.345, 0.93, 0.785)  # u0, v0, u1, v1 of the eyes cell -> eye centres at 0.52 of head height
MOUTH_RECT = (0.26, 0.10, 0.74, 0.38)  # mouth cell


def log(*a):
    print("[r6_avatar]", *a, flush=True)


def srgb(c):
    """Catalog colours are sRGB ('#RRGGBB' or 0..1 / 0..255 lists) -> linear RGB for shaders."""
    if c is None:
        return None
    if isinstance(c, str):
        h = c.lstrip("#")
        c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    else:
        c = list(c)[:3]
        if max(c) > 1.0:
            c = [v / 255 for v in c]
    return tuple((v / 12.92) if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


# ---------------------------------------------------------------------------- materials

def _principled(nt):
    return next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")


def smooth_plastic(name, color=(0.8, 0.8, 0.8), roughness=0.3, spec=0.5):
    """Roblox SmoothPlastic: clean diffuse colour, soft broad highlight, no texture noise."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    p = _principled(mat.node_tree)
    p.inputs["Base Color"].default_value = (*color[:3], 1.0)
    p.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in p.inputs:
        p.inputs["Specular IOR Level"].default_value = spec
    elif "Specular" in p.inputs:
        p.inputs["Specular"].default_value = spec
    if "Coat Weight" in p.inputs:            # a thin clear coat: the toy-plastic sheen on edges and highlights
        p.inputs["Coat Weight"].default_value = PLASTIC_COAT
        p.inputs["Coat Roughness"].default_value = 0.22
    mat["smooth_plastic"] = True
    return mat


def apply_smooth_plastic(mat, roughness=0.32, spec=0.5, keep_roughness_above=None):
    """Retune an imported material towards SmoothPlastic (props/sets)."""
    if not mat or not mat.use_nodes:
        return False
    hit = False
    for n in mat.node_tree.nodes:
        if n.type != "BSDF_PRINCIPLED":
            continue
        r = n.inputs["Roughness"]
        if not r.is_linked and (keep_roughness_above is None or r.default_value < keep_roughness_above):
            r.default_value = roughness
        key = "Specular IOR Level" if "Specular IOR Level" in n.inputs else "Specular"
        if key in n.inputs and not n.inputs[key].is_linked:
            n.inputs[key].default_value = spec
        if "Metallic" in n.inputs and not n.inputs["Metallic"].is_linked and n.inputs["Metallic"].default_value > 0.5:
            pass  # keep real metals (trophy, car rims)
        hit = True
    return hit


def _load_image(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    try:
        img.colorspace_settings.name = colorspace
    except TypeError:
        pass
    return img


def clothing_material(name, skin, shirt_png=None, pants_png=None):
    """Body part material: skin colour with Shirt and Pants templates layered on top (alpha over)."""
    mat = smooth_plastic(name, skin)
    nt = mat.node_tree
    p = _principled(nt)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "TemplateUV"
    col = nt.nodes.new("ShaderNodeRGB")
    col.name = "Skin"
    col.outputs[0].default_value = (*skin[:3], 1.0)
    cur = col.outputs[0]
    # pants first, shirt on top (Roblox draws the shirt over the pants on the torso)
    for label, png in (("Pants", pants_png), ("Shirt", shirt_png)):
        if not png or not os.path.exists(png):
            continue
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.name = label
        tex.image = _load_image(png)
        tex.interpolation = "Linear"
        tex.extension = "EXTEND"
        nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MIX"
        nt.links.new(tex.outputs["Alpha"], mix.inputs["Factor"])
        nt.links.new(cur, mix.inputs[6])
        nt.links.new(tex.outputs["Color"], mix.inputs[7])
        cur = mix.outputs[2]
    nt.links.new(cur, p.inputs["Base Color"])
    return mat


def _rect_mask_uv(nt, uv_socket, rect, name):
    """Map face-space UV into a 0..1 cell UV for `rect`, plus a 0/1 mask for 'inside rect'."""
    u0, v0, u1, v1 = rect
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = name + "Rect"
    mp.vector_type = "POINT"
    mp.inputs["Scale"].default_value = (1 / (u1 - u0), 1 / (v1 - v0), 1)
    mp.inputs["Location"].default_value = (-u0 / (u1 - u0), -v0 / (v1 - v0), 0)
    nt.links.new(uv_socket, mp.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(mp.outputs[0], sep.inputs[0])
    mask = None
    for comp in ("X", "Y"):
        for op, thr in (("GREATER_THAN", 0.0), ("LESS_THAN", 1.0)):
            m = nt.nodes.new("ShaderNodeMath")
            m.operation = op
            m.inputs[1].default_value = thr
            nt.links.new(sep.outputs[comp], m.inputs[0])
            if mask is None:
                mask = m.outputs[0]
            else:
                mul = nt.nodes.new("ShaderNodeMath")
                mul.operation = "MULTIPLY"
                nt.links.new(mask, mul.inputs[0])
                nt.links.new(m.outputs[0], mul.inputs[1])
                mask = mul.outputs[0]
    return mp.outputs[0], mask


def head_material(name, skin, eyes_png, eyes_grid, mouth_png, mouth_grid):
    """Head: skin with two transparent decal layers (eyes+brows, mouth) on the curved front.

    Each layer picks its atlas cell with a Mapping node ("EyesMapping" / "MouthMapping"):
    Location = (col/cols, (rows-1-row)/rows). The animator keyframes that socket with CONSTANT
    interpolation, so expressions and mouth shapes switch on exact frames.
    """
    mat = smooth_plastic(name, skin)
    nt = mat.node_tree
    p = _principled(nt)
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "FaceUV"
    base = nt.nodes.new("ShaderNodeRGB")
    base.name = "Skin"
    base.outputs[0].default_value = (*skin[:3], 1.0)
    cur = base.outputs[0]
    layers = {}
    for label, png, grid, rect in (("Eyes", eyes_png, eyes_grid, EYES_RECT), ("Mouth", mouth_png, mouth_grid, MOUTH_RECT)):
        if not png or not os.path.exists(png):
            continue
        cell_uv, mask = _rect_mask_uv(nt, uv.outputs["UV"], rect, label)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.name = label + "Mapping"
        mp.vector_type = "POINT"
        mp.inputs["Scale"].default_value = (1 / grid[0], 1 / grid[1], 1)
        nt.links.new(cell_uv, mp.inputs["Vector"])
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.name = label
        tex.image = _load_image(png)
        tex.interpolation = "Linear"
        tex.extension = "CLIP"
        nt.links.new(mp.outputs[0], tex.inputs["Vector"])
        a = nt.nodes.new("ShaderNodeMath")
        a.operation = "MULTIPLY"
        nt.links.new(tex.outputs["Alpha"], a.inputs[0])
        nt.links.new(mask, a.inputs[1])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        nt.links.new(a.outputs[0], mix.inputs["Factor"])
        nt.links.new(cur, mix.inputs[6])
        nt.links.new(tex.outputs["Color"], mix.inputs[7])
        cur = mix.outputs[2]
        layers[label.lower()] = {"material": mat.name, "node": mp.name, "socket": "Location", "grid": list(grid)}
        set_cell(mat, label + "Mapping", 0, grid)
    nt.links.new(cur, p.inputs["Base Color"])
    # ink stays crisp: less specular sheen over the decal than over skin
    return mat, layers


def set_cell(mat, node_name, index, grid, frame=None):
    cols, rows = grid
    col, row = index % cols, index // cols
    mp = mat.node_tree.nodes[node_name]
    sock = mp.inputs["Location"]
    sock.default_value = (col / cols, (rows - 1 - row) / rows, 0)
    if frame is not None:
        sock.keyframe_insert("default_value", frame=frame)
        constant_interpolation(mat.node_tree)


def constant_interpolation(id_data):
    ad = getattr(id_data, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in iter_fcurves(ad.action):
        for k in fc.keyframe_points:
            k.interpolation = "CONSTANT"


def iter_fcurves(action):
    fcs = getattr(action, "fcurves", None)
    if fcs is not None:
        try:
            for fc in fcs:
                yield fc
            return
        except TypeError:
            pass
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    yield fc


# ---------------------------------------------------------------------------- geometry

def _new_obj(name, bm, coll=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


def box_part(name, size, center, template, stud, mat, bevel=0.065, vrange=(0.0, 1.0), caps=("U", "D"),
             bevel_segments=1):
    """A beveled box (studs) with every face UV-mapped to its classic template region. vrange (top, bottom
    fractions) maps the side faces to a horizontal band of the template (an R15 segment of an R6 limb);
    an end that is not in `caps` (an inner joint end) takes the band's edge row instead of the U/D square."""
    sx, sy, sz = (v * stud for v in size)
    cx, cy, cz = (v * stud for v in center)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("TemplateUV")
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    # face key -> (normal axis corners in CCW order seen from outside, mapped to image TL,TR,BR,BL)
    # character faces -Y; image left on a face = viewer's left when looking at that face from outside
    P = lambda x, y, z: (cx + x, cy + y, cz + z)  # noqa: E731
    faces = {
        "F": [P(-hx, -hy, hz), P(hx, -hy, hz), P(hx, -hy, -hz), P(-hx, -hy, -hz)],   # TL TR BR BL
        "B": [P(hx, hy, hz), P(-hx, hy, hz), P(-hx, hy, -hz), P(hx, hy, -hz)],
        "L": [P(hx, -hy, hz), P(hx, hy, hz), P(hx, hy, -hz), P(hx, -hy, -hz)],       # +X side
        "R": [P(-hx, hy, hz), P(-hx, -hy, hz), P(-hx, -hy, -hz), P(-hx, hy, -hz)],   # -X side
        "U": [P(-hx, hy, hz), P(hx, hy, hz), P(hx, -hy, hz), P(-hx, -hy, hz)],       # image bottom = front
        "D": [P(-hx, -hy, -hz), P(hx, -hy, -hz), P(hx, hy, -hz), P(-hx, hy, -hz)],   # image top = front
    }
    vcache = {}

    def V(co):
        k = tuple(round(c, 6) for c in co)
        if k not in vcache:
            vcache[k] = bm.verts.new(co)
        return vcache[k]

    t0, t1 = vrange
    for key, corners in faces.items():
        x0, y0, x1, y1 = template[key]
        if key in ("F", "B", "L", "R") and (t0, t1) != (0.0, 1.0):
            y0, y1 = y0 + (y1 - y0) * t0, y0 + (y1 - y0) * t1
        elif key in ("U", "D") and key not in caps:
            fx0, fy0, fx1, fy1 = template["F"]                      # inner end: the band's edge row
            row = fy0 + (fy1 - fy0) * (t0 if key == "U" else t1)
            x0, x1, y0, y1 = fx0, fx1, row - 1.0, row + 1.0
        # inset half a pixel so bilinear filtering never samples the neighbouring region
        u0, u1 = (x0 + 0.5) / TPL_W, (x1 - 0.5) / TPL_W
        v_top, v_bot = 1 - (y0 + 0.5) / TPL_H, 1 - (y1 - 0.5) / TPL_H
        uvs = [(u0, v_top), (u1, v_top), (u1, v_bot), (u0, v_bot)]
        vs = [V(c) for c in corners]
        # outward winding: TL,TR,BR,BL seen from outside is clockwise -> reverse for CCW
        f = bm.faces.new(list(reversed(vs)))
        for loop, uv in zip(f.loops, list(reversed(uvs))):
            loop[uvl].uv = uv
    bm.normal_update()
    ob = _new_obj(name, bm)
    ob.data.materials.append(mat)
    for poly in ob.data.polygons:
        poly.use_smooth = True
    if bevel:
        bv = ob.modifiers.new("Bevel", "BEVEL")
        bv.width = bevel * stud
        bv.segments = bevel_segments
        bv.limit_method = "ANGLE"
        bv.harden_normals = True
    return ob


def head_profile(n_fillet=7):
    """(r, z) profile in studs from bottom centre to top centre of the classic head."""
    R, H, f = HEAD_R, HEAD_H, HEAD_FILLET
    pts = [(0.0, 0.0)]
    for i in range(n_fillet + 1):  # bottom fillet
        a = -math.pi / 2 + (math.pi / 2) * i / n_fillet
        pts.append((R - f + f * math.cos(a), f + f * math.sin(a)))
    for i in range(1, 4):  # straight side
        pts.append((R, f + (H - 2 * f) * i / 4))
    for i in range(n_fillet + 1):  # top fillet
        a = (math.pi / 2) * i / n_fillet
        pts.append((R - f + f * math.cos(a), H - f + f * math.sin(a)))
    pts.append((0.0, H))
    # dedupe consecutive
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - out[-1][0]) > 1e-6 or abs(p[1] - out[-1][1]) > 1e-6:
            out.append(p)
    return out


def head_mesh(name, stud, mat, segments=48):
    """Revolved rounded cylinder (the classic Roblox head) with a cylindrical FaceUV on the front."""
    prof = head_profile()
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("FaceUV")
    z0 = HEAD_BOTTOM
    rings = []
    for (r, z) in prof:
        if r < 1e-6:
            rings.append([bm.verts.new((0, 0, (z0 + z) * stud))])
            continue
        ring = []
        for i in range(segments):
            th = 2 * math.pi * i / segments  # th = 0 at the front (-Y)
            ring.append(bm.verts.new((math.sin(th) * r * stud, -math.cos(th) * r * stud, (z0 + z) * stud)))
        rings.append(ring)

    def face_uv(v, center_th):
        x, y, z = v.co
        th = math.atan2(x, -y)
        while th - center_th > math.pi:
            th -= 2 * math.pi
        while th - center_th < -math.pi:
            th += 2 * math.pi
        # character's right (-X) must appear on image left when seen from the front
        u = 0.5 + th / (2 * FACE_HALF_ANGLE)
        vv = (z / stud - z0) / HEAD_H
        return (u, vv)

    for a, b in zip(rings[:-1], rings[1:]):
        for i in range(segments):
            j = (i + 1) % segments
            if len(a) == 1:
                vs = [a[0], b[j], b[i]]
            elif len(b) == 1:
                vs = [a[i], a[j], b[0]]
            else:
                vs = [a[i], a[j], b[j], b[i]]
            f = bm.faces.new(vs)
            cth = 2 * math.pi * (i + 0.5) / segments
            if cth > math.pi:
                cth -= 2 * math.pi
            for loop in f.loops:
                loop[uvl].uv = face_uv(loop.vert, cth)
    bm.normal_update()
    # make normals point outward
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = _new_obj(name, bm)
    ob.data.materials.append(mat)
    for poly in ob.data.polygons:
        poly.use_smooth = True
    return ob


def head_surface(th, v, stud, offset=0.0):
    """World point (meters, rest pose) on the head at angle th (0=front, +=character's left) and height fraction v."""
    z = v * HEAD_H
    R, f, H = HEAD_R, HEAD_FILLET, HEAD_H
    if z < f:
        dz = f - z
        r = R - f + math.sqrt(max(f * f - dz * dz, 0))
    elif z > H - f:
        dz = z - (H - f)
        r = R - f + math.sqrt(max(f * f - dz * dz, 0))
    else:
        r = R
    r += offset
    return Vector((math.sin(th) * r * stud, -math.cos(th) * r * stud, (HEAD_BOTTOM + z) * stud))


# ---------------------------------------------------------------------------- accessories

def shell(name, stud, mat, hairline, gap=0.06, thickness=0.10, segments=64, rows=28,
          extend=None, top_squash=1.0, jag=None, upper=None):
    """A shell hugging the head above `hairline(th)` (height fraction 0..1, may go < 0 to hang below).

    `extend(th)` -> extra studs the shell drops straight down below the head (long hair).
    `jag(th)` -> extra hairline offset for fringes/spikes.
    """
    prof = head_profile(n_fillet=10)
    # arc-length parametrise the profile so rows are even
    L = [0.0]
    for a, b in zip(prof[:-1], prof[1:]):
        L.append(L[-1] + math.dist(a, b))
    tot = L[-1]

    def at(s):
        s = max(0.0, min(tot, s))
        for i in range(len(L) - 1):
            if L[i + 1] >= s:
                t = (s - L[i]) / max(L[i + 1] - L[i], 1e-9)
                (r0, z0), (r1, z1) = prof[i], prof[i + 1]
                return r0 + (r1 - r0) * t, z0 + (z1 - z0) * t, (r1 - r0, z1 - z0)
        return prof[-1][0], prof[-1][1], (-1, 0)

    def s_of_z(zf):  # arc-length position of the height fraction on the side wall/fillets
        target = zf * HEAD_H
        best, bd = 0.0, 1e9
        for k in range(400):
            s = tot * k / 399
            r, z, _ = at(s)
            if r > 0.05 and abs(z - target) < bd and s < tot * 0.98:
                bd, best = abs(z - target), s
        return best

    bm = bmesh.new()
    grid = []
    for i in range(segments):
        th = 2 * math.pi * i / segments
        thc = th if th <= math.pi else th - 2 * math.pi
        hl = hairline(thc) + (jag(thc) if jag else 0.0)
        ext = max(0.0, extend(thc)) if extend else 0.0
        col = []
        # hanging part below the head (straight down from the bottom of the hairline)
        s_start = s_of_z(max(min(hl, 0.98), 0.02)) if hl > 0 else s_of_z(0.25)
        s_end = max(s_start + 1e-3, s_of_z(min(upper(thc), 0.99))) if upper else tot
        if hl <= 0 or ext > 0:
            drop = ext if ext > 0 else (-hl * HEAD_H)
            r, z, _ = at(s_start)
            for k in range(6, 0, -1):
                zz = z - drop * k / 6
                col.append(Vector((math.sin(th) * (r + gap) * stud, -math.cos(th) * (r + gap) * stud,
                                   (HEAD_BOTTOM + zz) * stud)))
        for k in range(rows + 1):
            s = s_start + (s_end - s_start) * k / rows
            r, z, (dr, dz) = at(s)
            n = Vector((dz, -dr)).normalized() if (dr or dz) else Vector((0, 1))
            rr = r + n.x * gap
            zz = HEAD_H - (HEAD_H - (z + n.y * gap)) * top_squash if z > HEAD_H * 0.5 else z + n.y * gap
            col.append(Vector((math.sin(th) * rr * stud, -math.cos(th) * rr * stud, (HEAD_BOTTOM + zz) * stud)))
        grid.append(col)
    # equalise column lengths by resampling to the max length
    m = max(len(c) for c in grid)

    def resample(col, n):
        if len(col) == n:
            return col
        out = []
        for k in range(n):
            t = k * (len(col) - 1) / (n - 1)
            i = int(t)
            f = t - i
            out.append(col[i].lerp(col[min(i + 1, len(col) - 1)], f))
        return out

    grid = [resample(c, m) for c in grid]
    verts = [[bm.verts.new(p) for p in col] for col in grid]
    for i in range(segments):
        j = (i + 1) % segments
        for k in range(m - 1):
            try:
                bm.faces.new([verts[i][k], verts[j][k], verts[j][k + 1], verts[i][k + 1]])
            except ValueError:
                pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.normal_update()
    ob = _new_obj(name, bm)
    ob.data.materials.append(mat)
    for poly in ob.data.polygons:
        poly.use_smooth = True
    sol = ob.modifiers.new("Thickness", "SOLIDIFY")
    sol.thickness = thickness * stud
    sol.offset = 1.0
    sol.use_even_offset = True
    sol.use_rim = True
    sol.use_quality_normals = True
    return ob


def _cyl(bm, r, z0, z1, segs=48, center=(0, 0), cap=True, r_top=None):
    r_top = r if r_top is None else r_top
    cx, cy = center
    lo = [bm.verts.new((cx + math.sin(2 * math.pi * i / segs) * r, cy - math.cos(2 * math.pi * i / segs) * r, z0)) for i in range(segs)]
    hi = [bm.verts.new((cx + math.sin(2 * math.pi * i / segs) * r_top, cy - math.cos(2 * math.pi * i / segs) * r_top, z1)) for i in range(segs)]
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new([lo[i], lo[j], hi[j], hi[i]])
    if cap:
        bm.faces.new(list(reversed(lo)))
        bm.faces.new(hi)
    return lo, hi


def _finish(ob, mat, bevel_w=None, stud=1.0, smooth=True):
    ob.data.materials.append(mat)
    for poly in ob.data.polygons:
        poly.use_smooth = smooth
    if bevel_w:
        bv = ob.modifiers.new("Bevel", "BEVEL")
        bv.width = bevel_w * stud
        bv.segments = 2
        bv.limit_method = "ANGLE"
        bv.harden_normals = True
    return ob


def brim(name, stud, mat, z, depth=0.62, width=1.0, tilt_deg=10, thick=0.06, yaw=0.0, segs=24, r_extra=0.0,
         R=None, arch=0.0):
    """Cap visor: half-ellipse in front of the head, tilted down; `arch` bends the sides down (studs)."""
    bm = bmesh.new()
    R = (HEAD_R + 0.07 + r_extra) if R is None else R
    pts = []
    a0 = math.acos(min(1.0, width))  # where the brim edge meets the crown
    for i in range(segs + 1):
        a = a0 + (math.pi - 2 * a0) * i / segs  # across the front
        x = math.cos(a) * R
        y = -math.sin(a) * R - depth * max(0.0, (math.sin(a) - math.sin(a0)) / (1 - math.sin(a0) + 1e-6)) ** 0.7
        pts.append((x, y))
    for i in range(segs, -1, -1):  # inner edge follows the crown so the brim has no gap
        a = a0 + (math.pi - 2 * a0) * i / segs
        pts.append((math.cos(a) * (R - 0.04), -math.sin(a) * (R - 0.04)))
    top = [bm.verts.new((x * stud, y * stud, (z - arch * (x / R) ** 2) * stud)) for x, y in pts]
    bm.faces.new(top)
    bm.normal_update()
    ob = _new_obj(name, bm)
    sol = ob.modifiers.new("Thickness", "SOLIDIFY")
    sol.thickness = thick * stud
    sol.use_even_offset = True
    ob.rotation_euler = (math.radians(-tilt_deg), 0, yaw)
    ob.location = (0, 0, 0)
    _finish(ob, mat, smooth=False)
    # pivot the tilt around the brim's back edge
    me = ob.data
    pivot = Vector((0, -R * stud, z * stud))  # hinge on the crown's front edge so the visor stays attached
    mtx = Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(tilt_deg), 4, "X") @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Translation(-pivot)
    me.transform(mtx)
    ob.rotation_euler = (0, 0, 0)
    return ob


# how far each hair style sticks out from the head (gap + thickness), so hats can sit over it
HAIR_OUTER = {"short": 0.155, "messy": 0.21, "spiky": 0.16, "long": 0.19, "ponytail": 0.16, "bun": 0.14,
              "afro": 0.30, "side_part": 0.185, "balding": 0.15, "buzz": 0.06, "bob": 0.19, "pigtails": 0.16,
              "puffs": 0.16, "curly": 0.26}

# hats that sit on top of full hair instead of squashing it into a thin band
FULL_HAIR_HATS = {"top_hat", "headband", "bow", "headphones", "space_helmet", "hairnet"}


CAP_LINE = lambda th: 0.89 - 0.24 * min(1.0, abs(th) / math.pi) ** 1.2  # noqa: E731  hat rim, above the brows


def build_hair(style, stud, mat, prefix, under_hat=False, hair_tie=None):
    """Separate 3D hair meshes. Hairline heights are fractions of head height (1 = top).

    under_hat: only the band of hair below the hat rim is built (thin), so the hat can hug the head.
    """
    objs = []
    deg = math.radians
    if under_hat and style not in (None, "", "none", "bald", "afro"):
        base = {"long": (0.86, 0.36, 0.0), "ponytail": (0.86, 0.55, 0.28), "balding": (1.2, 0.62, 0.62)}.get(style, (0.86, 0.58, 0.28))

        def hl(th, b=base):
            a = abs(th)
            if a < deg(90):
                return b[0] + (b[1] - b[0]) * (a / deg(90)) ** 1.4
            return b[1] + (b[2] - b[1]) * min(1, (a - deg(90)) / deg(90))
        ext = (lambda th: 0.0 if abs(th) < deg(62) else 0.9 * min(1, (abs(th) - deg(62)) / deg(40))) if style == "long" else None
        objs.append(shell(f"{prefix}_hair", stud, mat, hl, gap=0.02, thickness=0.06, extend=ext,
                          upper=lambda th: CAP_LINE(th) + 0.08))
        return objs

    def front_back(front, side, back, nape_width=1.0):
        def f(th):
            a = abs(th)
            if a < deg(90):
                t = a / deg(90)
                return front + (side - front) * (t ** 1.4)
            t = (a - deg(90)) / deg(90)
            return side + (back - side) * min(1, t * nape_width)
        return f

    if style in (None, "", "none", "bald"):
        return objs
    if style == "short":
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.84, 0.62, 0.30), gap=0.035, thickness=0.12,
                          jag=lambda th: 0.03 * math.sin(th * 9) if abs(th) < deg(70) else 0.0))
    elif style == "messy":
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.86, 0.58, 0.26), gap=0.05, thickness=0.16,
                          jag=lambda th: (0.07 * abs(math.sin(th * 7.0)) - 0.03) if abs(th) < deg(80) else 0.02 * math.sin(th * 5)))
        objs += hair_spikes(f"{prefix}_tufts", stud, mat, n=7, length=0.28, radius=0.15, spread=0.55, lean=0.6)
    elif style == "spiky":
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.82, 0.60, 0.30), gap=0.04, thickness=0.12))
        objs += hair_spikes(f"{prefix}_spikes", stud, mat, n=9, length=0.45, radius=0.15, spread=0.62, lean=0.25)
    elif style == "long":
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.86, 0.36, 0.0), gap=0.05, thickness=0.14,
                          extend=lambda th: 0.0 if abs(th) < deg(62) else (0.9 * min(1, (abs(th) - deg(62)) / deg(40))),
                          jag=lambda th: 0.025 * math.sin(th * 10) if abs(th) < deg(60) else 0.0))
    elif style == "ponytail":
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.86, 0.55, 0.28), gap=0.04, thickness=0.12,
                          jag=lambda th: 0.02 * math.sin(th * 11) if abs(th) < deg(60) else 0.0))
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=0.26 * stud)
        bmesh.ops.scale(bm, vec=(0.85, 0.85, 1.9), verts=bm.verts)
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(deg(-28), 3, "X"))
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, (HEAD_R + 0.30) * stud, (HEAD_BOTTOM + 0.38) * stud))
        objs.append(_finish(_new_obj(f"{prefix}_ponytail", bm), mat))
        tie = smooth_plastic(f"{prefix}_hairtie", srgb("#E0457B"))
        bm = bmesh.new()
        _cyl(bm, 0.13 * stud, -0.05 * stud, 0.05 * stud, segs=24)
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(deg(62), 3, "X"))
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, (HEAD_R + 0.10) * stud, (HEAD_BOTTOM + 0.82) * stud))
        objs.append(_finish(_new_obj(f"{prefix}_hairtie", bm), tie))
    elif style == "bun":
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.84, 0.50, 0.30), gap=0.04, thickness=0.10))
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=0.30 * stud)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0.28 * stud, (HEAD_BOTTOM + HEAD_H + 0.12) * stud))
        objs.append(_finish(_new_obj(f"{prefix}_bun", bm), mat))
    elif style == "afro":  # segmented curls: a base cap plus a cluster of round puffs, hairline above the brows
        objs.append(shell(f"{prefix}_hairbase", stud, mat, front_back(0.92, 0.52, 0.24), gap=0.04, thickness=0.12))
        objs.append(afro_puffs(f"{prefix}_hair", stud, mat, front_back(0.95, 0.50, 0.18)))
    elif style == "side_part":
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.80, 0.58, 0.28), gap=0.045, thickness=0.14,
                          jag=lambda th: (0.10 if th < -deg(10) else -0.02) * (1 - min(1, abs(th) / deg(80)))))
    elif style == "balding":
        objs.append(shell(f"{prefix}_hair", stud, mat, lambda th: 0.62 if abs(th) > deg(60) else 1.2, gap=0.03,
                          thickness=0.12))
    elif style == "buzz":  # close crop that follows the skull
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.82, 0.62, 0.30), gap=0.015, thickness=0.045))
    elif style == "bob":  # chin-length with a soft fringe
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.84, 0.25, 0.12), gap=0.05, thickness=0.14,
                          extend=lambda th: 0.0 if abs(th) < deg(58) else 0.30 * min(1, (abs(th) - deg(58)) / deg(30)),
                          jag=lambda th: 0.02 * math.sin(th * 12) if abs(th) < deg(55) else 0.0))
    elif style in ("pigtails", "puffs"):
        objs.append(shell(f"{prefix}_hair", stud, mat, front_back(0.86, 0.55, 0.30), gap=0.04, thickness=0.12,
                          jag=lambda th: 0.02 * math.sin(th * 11) if abs(th) < deg(60) else 0.0))
        tie = smooth_plastic(f"{prefix}_hairtie", srgb(hair_tie or "#E0457B"))
        for side in (1, -1):
            if style == "pigtails":  # hanging tails behind the ears
                bm = bmesh.new()
                bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=0.22 * stud)
                bmesh.ops.scale(bm, vec=(0.85, 0.85, 1.9), verts=bm.verts)
                bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(deg(-22 * side), 3, "Y"))
                c = Vector((side * (HEAD_R + 0.24), 0.18, HEAD_BOTTOM + 0.50))
                bmesh.ops.translate(bm, verts=bm.verts, vec=c * stud)
                objs.append(_finish(_new_obj(f"{prefix}_pigtail_{'L' if side > 0 else 'R'}", bm), mat))
                tz = HEAD_BOTTOM + 0.86
            else:  # round puffs high on the head, built from small curls
                c = Vector((side * (HEAD_R + 0.10), 0.12, HEAD_BOTTOM + HEAD_H * 0.92))
                bm = bmesh.new()
                for k in range(9):
                    a_ = k * 2.4
                    off = Vector((math.cos(a_) * 0.15, math.sin(a_) * 0.15, math.sin(k * 1.3) * 0.12)) if k else Vector()
                    ret = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=(0.24 if k == 0 else 0.15) * stud)
                    bmesh.ops.translate(bm, verts=ret["verts"], vec=(c + off) * stud)
                objs.append(_finish(_new_obj(f"{prefix}_puff_{'L' if side > 0 else 'R'}", bm), mat))
                tz = HEAD_BOTTOM + HEAD_H * 0.78
            bm = bmesh.new()  # hair tie where the tail leaves the head
            _cyl(bm, 0.12 * stud, -0.04 * stud, 0.04 * stud, segs=20)
            bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(deg(90), 3, "Y"))
            bmesh.ops.translate(bm, verts=bm.verts, vec=(side * (HEAD_R + 0.08) * stud, 0.14 * stud, tz * stud))
            objs.append(_finish(_new_obj(f"{prefix}_hairtie_{'L' if side > 0 else 'R'}", bm), tie))
    elif style == "curly":  # tight curls: base cap and a low cluster of small puffs
        objs.append(shell(f"{prefix}_hairbase", stud, mat, front_back(0.88, 0.55, 0.26), gap=0.04, thickness=0.12))
        objs.append(afro_puffs(f"{prefix}_hair", stud, mat, front_back(0.92, 0.55, 0.22), n=110, size=(0.70, 0.70, 0.50),
                               puff=(0.13, 0.05), cz=0.80))
    else:
        log("unknown hair style", style)
    return objs


def hair_spikes(name, stud, mat, n=8, length=0.4, radius=0.14, spread=0.6, lean=0.3):
    bm = bmesh.new()
    for k in range(n):
        th = (k / max(n - 1, 1) - 0.5) * 2 * math.radians(120)
        v = 0.88 + 0.12 * math.cos(k * 1.7)
        base = head_surface(th * spread * 1.4, v, 1.0, offset=0.02)  # in studs (stud=1)
        nrm = Vector((base.x, base.y, (base.z - (HEAD_BOTTOM + HEAD_H * 0.45)) * 1.6)).normalized()
        nrm = (nrm + Vector((0, lean * 0.6, 0.4))).normalized()
        ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=radius, radius2=0.01, depth=length)
        vs = ret["verts"]
        rot = Vector((0, 0, 1)).rotation_difference(nrm).to_matrix().to_4x4()
        mtx = Matrix.Translation(base + nrm * (length * 0.35)) @ rot
        bmesh.ops.transform(bm, matrix=mtx, verts=vs)
    bmesh.ops.scale(bm, vec=(stud, stud, stud), verts=bm.verts)
    return [_finish(_new_obj(name, bm), mat)]


def build_hat(style, stud, mat, prefix, accent=None, clear=0.0, hat_color_hex=None):
    """`clear` = extra studs of radius so the hat sits over the hair instead of inside it."""
    objs = []
    deg = math.radians
    cap_line = CAP_LINE
    if style in (None, "", "none"):
        return objs
    top = HEAD_BOTTOM + HEAD_H
    if style in ("cap", "cap_backwards"):
        objs += baseball_cap(prefix, stud, mat, clear, backwards=(style == "cap_backwards"), accent=accent)
    elif style == "beanie":
        objs.append(shell(f"{prefix}_beanie", stud, mat, cap_line, gap=0.07 + clear, thickness=0.10, top_squash=0.85))
        cuff = smooth_plastic(f"{prefix}_beaniecuff", accent or srgb("#EEEEEE"))
        objs.append(shell(f"{prefix}_beaniecuff", stud, cuff, lambda th: cap_line(th) - 0.02, gap=0.12 + clear, thickness=0.06))
        objs[-1].modifiers["Thickness"].thickness = 0.08 * stud
        # keep only a band: delete the cuff's upper rows by a boolean-free trick (scale z of top verts)
        me = objs[-1].data
        zmax = (HEAD_BOTTOM + 0.90 * HEAD_H) * stud
        for v in me.vertices:
            if v.co.z > zmax:
                v.co.z = zmax
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.18 * stud)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, (top + 0.20 + clear) * stud))
        objs.append(_finish(_new_obj(f"{prefix}_pompom", bm), cuff))
    elif style == "police_cap":
        bm = bmesh.new()
        z0 = HEAD_BOTTOM + 0.90 * HEAD_H
        _cyl(bm, (HEAD_R + 0.04 + clear) * stud, z0 * stud, (z0 + 0.20) * stud, r_top=(HEAD_R + 0.07 + clear) * stud)
        objs.append(_finish(_new_obj(f"{prefix}_hatband", bm), mat, bevel_w=0.02, stud=stud))
        bm = bmesh.new()
        _cyl(bm, (HEAD_R + 0.07 + clear) * stud, (z0 + 0.20) * stud, (z0 + 0.42) * stud, r_top=(HEAD_R + 0.22 + clear) * stud)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0.04 * stud, 0))
        objs.append(_finish(_new_obj(f"{prefix}_hatcrown", bm), mat, bevel_w=0.04, stud=stud))
        visor = smooth_plastic(f"{prefix}_visor", srgb("#141418"), roughness=0.15, spec=0.7)
        objs.append(brim(f"{prefix}_visor", stud, visor, z0 + 0.02, depth=0.36, width=0.92, tilt_deg=5, thick=0.05, r_extra=clear,
                         arch=0.05))
        gold = smooth_plastic(f"{prefix}_badge", accent or srgb("#F2C14E"), roughness=0.25, spec=0.8)
        bm = bmesh.new()
        _cyl(bm, 0.12 * stud, 0, 0.04 * stud, segs=6)
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(deg(90), 3, "X"))
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, -(HEAD_R + 0.15 + clear) * stud, (z0 + 0.31) * stud))
        objs.append(_finish(_new_obj(f"{prefix}_hatbadge", bm), gold))
    elif style == "top_hat":
        bm = bmesh.new()
        z0 = HEAD_BOTTOM + 0.86 * HEAD_H + clear * 0.8
        _cyl(bm, 0.95 * stud, z0 * stud, (z0 + 0.06) * stud, segs=48)
        objs.append(_finish(_new_obj(f"{prefix}_hatbrim", bm), mat, bevel_w=0.02, stud=stud))
        bm = bmesh.new()
        _cyl(bm, 0.56 * stud, (z0 + 0.05) * stud, (z0 + 1.05) * stud, segs=48, r_top=0.60 * stud)
        objs.append(_finish(_new_obj(f"{prefix}_hatcrown", bm), mat, bevel_w=0.03, stud=stud))
        band = smooth_plastic(f"{prefix}_hatribbon", accent or srgb("#A3161A"))
        bm = bmesh.new()
        _cyl(bm, 0.575 * stud, (z0 + 0.08) * stud, (z0 + 0.26) * stud, segs=48, cap=False)
        objs.append(_finish(_new_obj(f"{prefix}_hatband", bm), band))
        objs[-1].modifiers.new("Thickness", "SOLIDIFY").thickness = 0.02 * stud
    elif style == "hard_hat":
        objs.append(shell(f"{prefix}_hardhat", stud, mat, cap_line, gap=0.10 + clear, thickness=0.06, top_squash=0.9))
        bm = bmesh.new()
        z0 = HEAD_BOTTOM + 0.80 * HEAD_H
        _cyl(bm, (HEAD_R + 0.30) * stud, z0 * stud, (z0 + 0.05) * stud, segs=48)
        objs.append(_finish(_new_obj(f"{prefix}_hardhatbrim", bm), mat))
    elif style == "chef":
        bm = bmesh.new()
        z0 = HEAD_BOTTOM + 0.80 * HEAD_H
        _cyl(bm, (HEAD_R + 0.06) * stud, z0 * stud, (z0 + 0.30) * stud)
        objs.append(_finish(_new_obj(f"{prefix}_chefband", bm), mat))
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.78 * stud)
        bmesh.ops.scale(bm, vec=(1, 1, 0.62), verts=bm.verts)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, (z0 + 0.62) * stud))
        objs.append(_finish(_new_obj(f"{prefix}_chefpuff", bm), mat))
    elif style in ("santa_hat", "elf_hat"):
        santa = style == "santa_hat"
        trim = smooth_plastic(f"{prefix}_hattrim", accent or srgb("#F4F4F4" if santa else "#C4281C"),
                              roughness=0.55 if santa else 0.3)
        r0 = HEAD_R + (0.10 if santa else 0.07) + clear
        z0 = HEAD_BOTTOM + 0.80 * HEAD_H
        cone, tip = floppy_cone(f"{prefix}_{style}", stud, mat, r0, z0, height=1.55 if santa else 1.35,
                                bend=(0.34, 0.42) if santa else (0.0, 0.30), droop=0.42 if santa else 0.10,
                                power=0.75 if santa else 0.9)
        objs.append(cone)
        objs.append(shell(f"{prefix}_hattrim", stud, trim, lambda th: cap_line(th) - 0.02, gap=0.10 + clear,
                          thickness=0.10 if santa else 0.07, upper=lambda th: cap_line(th) + (0.12 if santa else 0.08)))
        bm = bmesh.new()  # pompom / bell on the tip
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=(0.20 if santa else 0.12) * stud)
        bmesh.ops.translate(bm, verts=bm.verts, vec=tip * stud)
        ball = trim if santa else smooth_plastic(f"{prefix}_bell", srgb("#F2C14E"), roughness=0.2, spec=0.8)
        objs.append(_finish(_new_obj(f"{prefix}_hattip", bm), ball))
    elif style == "hood":  # raincoat hood: frames the face, hangs down the back
        hl = lambda th: (0.93 - 0.85 * (abs(th) / deg(80)) ** 1.6) if abs(th) < deg(80) else 0.08 - 0.35 * min(1, (abs(th) - deg(80)) / deg(70))  # noqa: E731
        objs.append(shell(f"{prefix}_hood", stud, mat, hl, gap=0.10 + clear, thickness=0.10, top_squash=0.92))
    elif style == "space_helmet":  # clear glass bubble + collar ring; transparent, so not part of the eye check
        glass = bpy.data.materials.new(f"{prefix}_helmetglass")
        glass.use_nodes = True
        p = _principled(glass.node_tree)
        p.inputs["Base Color"].default_value = (0.85, 0.95, 1.0, 1)
        p.inputs["Roughness"].default_value = 0.04
        p.inputs["Alpha"].default_value = 0.16
        if "Specular IOR Level" in p.inputs:
            p.inputs["Specular IOR Level"].default_value = 1.0
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            if hasattr(glass, attr):
                try:
                    setattr(glass, attr, val)
                except Exception:
                    pass
        if hasattr(glass, "use_backface_culling"):
            glass.use_backface_culling = True
        bm = bmesh.new()
        zc = HEAD_BOTTOM + 0.62
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=24, radius=0.98 * stud)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, zc * stud))
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < (HEAD_BOTTOM + 0.12) * stud], context="VERTS")
        ob = _finish(_new_obj(f"{prefix}_helmet", bm), glass)
        ob["transparent"] = True
        objs.append(ob)
        bm = bmesh.new()
        _cyl(bm, 0.84 * stud, (HEAD_BOTTOM + 0.02) * stud, (HEAD_BOTTOM + 0.22) * stud, segs=40)
        collar = smooth_plastic(f"{prefix}_helmetcollar", accent or srgb("#A3A2A5"))
        objs.append(_finish(_new_obj(f"{prefix}_helmetcollar", bm), collar, bevel_w=0.03, stud=stud))
    elif style == "hairnet":
        net = smooth_plastic(f"{prefix}_hairnet", srgb(hat_color_hex or "#EDEDED"), roughness=0.6)
        _net_alpha(net)
        objs.append(shell(f"{prefix}_hairnet", stud, net, lambda th: cap_line(th) - 0.03, gap=clear + 0.015, thickness=0.02,
                          top_squash=0.95))
        objs[-1]["transparent"] = True
    elif style == "headband":
        hl = lambda th: 0.86 - 0.30 * min(1, abs(th) / math.pi)  # noqa: E731
        objs.append(shell(f"{prefix}_headband", stud, mat, hl, gap=clear + 0.01, thickness=0.06,
                          upper=lambda th: hl(th) + 0.09))
    elif style == "bow":
        c = Vector((0.36, 0.06, HEAD_BOTTOM + HEAD_H + clear * 0.55 - 0.02))
        bm = bmesh.new()
        for side in (1, -1):
            ret = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=0.2 * stud)
            bmesh.ops.scale(bm, vec=(1.0, 0.45, 0.72), verts=ret["verts"])
            bmesh.ops.rotate(bm, verts=ret["verts"], cent=(0, 0, 0), matrix=Matrix.Rotation(deg(18 * side), 3, "Y"))
            bmesh.ops.translate(bm, verts=ret["verts"], vec=(c + Vector((side * 0.17, 0, 0))) * stud)
        ret = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.08 * stud)
        bmesh.ops.translate(bm, verts=ret["verts"], vec=c * stud)
        bmesh.ops.rotate(bm, verts=bm.verts, cent=c * stud, matrix=Matrix.Rotation(deg(-25), 3, "Y"))
        objs.append(_finish(_new_obj(f"{prefix}_bow", bm), mat))
    elif style == "headphones":
        R = HEAD_R + clear + 0.10
        zc = HEAD_BOTTOM + 0.50 * HEAD_H
        Rz = HEAD_BOTTOM + HEAD_H + clear + 0.08 - zc
        path = [Vector((math.sin(a) * R, 0.05, zc + math.cos(a) * Rz)) for a in
                [deg(-92 + 184 * k / 30) for k in range(31)]]
        objs.append(_finish(_new_obj(f"{prefix}_headband", tube(path, 0.055, stud)), mat))
        cup = smooth_plastic(f"{prefix}_earcups", accent or srgb("#1B1B1F"))
        for side in (1, -1):
            bm = bmesh.new()
            _cyl(bm, 0.25 * stud, 0, 0.16 * stud, segs=32)
            bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(deg(90 * side), 3, "Y"))
            bmesh.ops.translate(bm, verts=bm.verts, vec=(side * (HEAD_R + 0.02) * stud, 0.05 * stud, zc * stud))
            objs.append(_finish(_new_obj(f"{prefix}_earcup_{'L' if side > 0 else 'R'}", bm), cup, bevel_w=0.04, stud=stud))
    else:
        log("unknown hat", style)
    return objs


def _net_alpha(mat, scale=70.0, width=0.30):
    """Hairnet look: a grid of thin strands, transparent between them."""
    nt = mat.node_tree
    p = _principled(nt)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    w1 = nt.nodes.new("ShaderNodeTexWave")
    w1.wave_type = "BANDS"
    w1.bands_direction = "DIAGONAL"
    w1.inputs["Scale"].default_value = scale
    nt.links.new(tc.outputs["Object"], w1.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeMath")
    ramp.operation = "GREATER_THAN"
    ramp.inputs[1].default_value = 1 - width
    nt.links.new(w1.outputs["Fac"], ramp.inputs[0])
    p.inputs["Alpha"].default_value = 0.0
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    mx.inputs[1].default_value = 0.10
    nt.links.new(ramp.outputs[0], mx.inputs[0])
    nt.links.new(mx.outputs[0], p.inputs["Alpha"])
    for attr, val in (("surface_render_method", "DITHERED"), ("blend_method", "HASHED")):
        if hasattr(mat, attr):
            try:
                setattr(mat, attr, val)
            except Exception:
                pass


def tube(path, radius, stud, segs=12):
    """Round tube along a polyline (studs) -> bmesh in meters."""
    bm = bmesh.new()
    rings = []
    for i, P in enumerate(path):
        T = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        ref = Vector((0, 1, 0)) if abs(T.y) < 0.9 else Vector((1, 0, 0))
        N = (ref - T * ref.dot(T)).normalized()
        B = T.cross(N)
        rings.append([bm.verts.new((P + (N * math.cos(2 * math.pi * k / segs) + B * math.sin(2 * math.pi * k / segs)) * radius) * stud)
                      for k in range(segs)])
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(segs):
            j = (k + 1) % segs
            bm.faces.new([a[k], a[j], b[j], b[k]])
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bm.normal_update()
    return bm


def floppy_cone(name, stud, mat, r0, z0, height, bend=(0.0, 0.3), droop=0.0, power=0.8, segs=36, rings=22):
    """Soft cone (santa / elf hat) along a bending spine; rings stay perpendicular to the spine. Returns (obj, tip)."""
    def P(t):
        return Vector((bend[0] * t * t, bend[1] * t * t, z0 + height * t - droop * t ** 3))
    bm = bmesh.new()
    rv = []
    for k in range(rings + 1):
        t = k / rings
        c = P(t)
        T = (P(min(1.0, t + 0.01)) - P(max(0.0, t - 0.01))).normalized()
        ref = Vector((1, 0, 0))
        N = (ref - T * ref.dot(T)).normalized()
        B = T.cross(N)
        r = max(r0 * (1 - t) ** power, 0.02)
        rv.append([bm.verts.new((c + (N * math.cos(2 * math.pi * i / segs) + B * math.sin(2 * math.pi * i / segs)) * r) * stud)
                   for i in range(segs)])
    for a, b in zip(rv[:-1], rv[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new([a[i], a[j], b[j], b[i]])
    bm.faces.new(list(reversed(rv[0])))
    bm.faces.new(rv[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _finish(_new_obj(name, bm), mat), P(1.0)


def build_beard(style, stud, mat, prefix, mustache=False):
    """Chunky beard under the mouth decal: follows the jaw up to the sideburns and hangs down in front of the torso.
    The mouth area (decal) stays open so lip sync reads."""
    if style in (None, "", "none"):
        return []
    deg = math.radians
    if style == "mustache":
        style, only_mustache = "short", True
    else:
        only_mustache = False
    cfg = {"long": dict(D=1.25, W=40, B=0.10, A=100, pw=0.8), "full": dict(D=0.80, W=58, B=0.20, A=104, pw=0.45),
           "short": dict(D=0.22, W=50, B=0.06, A=98, pw=0.6), "goatee": dict(D=0.30, W=22, B=0.06, A=26, pw=0.7)}.get(style)
    if cfg is None:
        log("unknown beard", style)
        return []

    def upper(th):  # top edge of the beard (height fraction): under the mouth at the front, sideburns at the sides
        a = abs(th)
        if style == "goatee":
            return 0.11
        if a < deg(36):
            return 0.09
        if a < deg(62):
            return 0.09 + 0.49 * ((a - deg(36)) / deg(26)) ** 0.9
        return 0.58

    def head_r(v):
        z = v * HEAD_H
        if z > HEAD_H - HEAD_FILLET:
            dz = z - (HEAD_H - HEAD_FILLET)
            return HEAD_R - HEAD_FILLET + math.sqrt(max(HEAD_FILLET ** 2 - dz * dz, 0))
        return HEAD_R

    A, W, D, Bg = deg(cfg["A"]), deg(cfg["W"]), cfg["D"], cfg["B"]
    ncol, nrow, gap = 40, 20, 0.04
    bm = bmesh.new()
    cols = []
    for i in range(ncol + 1):
        th = -A + 2 * A * i / ncol
        a = abs(th)
        drop = D * (max(0.0, math.cos(min(a / W, 1.0) * math.pi / 2)) ** cfg["pw"])
        z_top = upper(th) * HEAD_H
        z_bot = (0.05 * HEAD_H if a > deg(40) else 0.0) - drop
        col = []
        for k in range(nrow + 1):
            z = z_top + (z_bot - z_top) * k / nrow
            depth = min(1.0, (z_top - z) / 0.45)
            r = (head_r(z / HEAD_H) if z > 0 else HEAD_R) + gap + Bg * depth * max(0.0, math.cos(min(a / deg(80), 1) * math.pi / 2))
            if z < 0:  # stay in front of the torso when hanging below the head
                r = max(r, 0.53 / max(math.cos(th), 0.2) if a < deg(60) else r)
            col.append(bm.verts.new((math.sin(th) * r * stud, -math.cos(th) * r * stud, (HEAD_BOTTOM + z) * stud)))
        cols.append(col)
    for i in range(ncol):
        for k in range(nrow):
            bm.faces.new([cols[i][k], cols[i + 1][k], cols[i + 1][k + 1], cols[i][k + 1]])
    bm.normal_update()
    ob = _new_obj(f"{prefix}_beard", bm)
    ob.data.materials.append(mat)
    for poly in ob.data.polygons:
        poly.use_smooth = True
    sol = ob.modifiers.new("Thickness", "SOLIDIFY")
    sol.thickness = 0.10 * stud
    sol.offset = 1.0
    sol.use_even_offset = True
    sol.use_rim = True
    out = [ob]
    if only_mustache:
        bpy.data.objects.remove(ob)
        out = []
    if mustache or only_mustache or cfg is not None and style == "full":
        bm = bmesh.new()
        for side in (1, -1):
            th = deg(13) * side
            c = head_surface(th, 0.345, 1.0, offset=0.035)
            ret = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1.0)
            bmesh.ops.scale(bm, vec=(0.21, 0.09, 0.05), verts=ret["verts"])
            bmesh.ops.rotate(bm, verts=ret["verts"], cent=(0, 0, 0), matrix=Matrix.Rotation(deg(-14 * side), 3, "Y"))
            bmesh.ops.rotate(bm, verts=ret["verts"], cent=(0, 0, 0), matrix=Matrix.Rotation(th, 3, "Z"))
            bmesh.ops.translate(bm, verts=ret["verts"], vec=c)
        bmesh.ops.scale(bm, vec=(stud, stud, stud), verts=bm.verts)
        out.append(_finish(_new_obj(f"{prefix}_mustache", bm), mat))
    return out


def build_ears(style, stud, mat, prefix):
    """Pointed elf ears on the sides of the head (skin coloured)."""
    if style != "elf":
        return []
    bm = bmesh.new()
    for side in (1, -1):
        ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.17, radius2=0.01, depth=0.55)
        vs = ret["verts"]
        bmesh.ops.scale(bm, vec=(1.0, 0.45, 1.0), verts=vs)
        d = Vector((side * 0.80, 0.25, 0.55)).normalized()
        rot = Vector((0, 0, 1)).rotation_difference(d).to_matrix().to_4x4()
        base = Vector((side * (HEAD_R - 0.02), 0.06, HEAD_BOTTOM + 0.55 * HEAD_H))
        bmesh.ops.transform(bm, matrix=Matrix.Translation(base + d * 0.22) @ rot, verts=vs)
    bmesh.ops.scale(bm, vec=(stud, stud, stud), verts=bm.verts)
    return [_finish(_new_obj(f"{prefix}_ears", bm), mat)]


def seamed_material(mat, panels=6, offset_deg=30.0, darken=0.72, width=0.035):
    """Darker seam lines between the crown panels of a cap (object-space angle around Z)."""
    nt = mat.node_tree
    p = _principled(nt)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    at = nt.nodes.new("ShaderNodeMath")
    at.operation = "ARCTAN2"
    nt.links.new(sep.outputs["X"], at.inputs[0])
    nt.links.new(sep.outputs["Y"], at.inputs[1])

    def m(op, a, b=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        if hasattr(a, "is_linked") or hasattr(a, "links"):
            nt.links.new(a, n.inputs[0])
        else:
            n.inputs[0].default_value = a
        if b is not None:
            if hasattr(b, "links"):
                nt.links.new(b, n.inputs[1])
            else:
                n.inputs[1].default_value = b
        return n.outputs[0]

    f = m("FRACT", m("ADD", m("MULTIPLY", at.outputs[0], panels / (2 * math.pi)), offset_deg / (360 / panels)))
    dist = m("MINIMUM", f, m("SUBTRACT", 1.0, f))
    seam = m("LESS_THAN", dist, width)
    base = tuple(p.inputs["Base Color"].default_value)
    rgb = nt.nodes.new("ShaderNodeRGB")
    rgb.outputs[0].default_value = base
    dark = nt.nodes.new("ShaderNodeRGB")
    dark.outputs[0].default_value = (base[0] * darken, base[1] * darken, base[2] * darken, 1)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(seam, mix.inputs["Factor"])
    nt.links.new(rgb.outputs[0], mix.inputs[6])
    nt.links.new(dark.outputs[0], mix.inputs[7])
    nt.links.new(mix.outputs[2], p.inputs["Base Color"])
    return mat


def cap_crown(name, stud, mat, rim, r, z_eq, dome_h, segments=48, rows=18, thick=0.06):
    """Domed 6-panel crown: half-ellipsoid above z_eq, straight wall below it down to rim(th)."""
    bm = bmesh.new()
    cols = []
    for i in range(segments):
        th = 2 * math.pi * i / segments
        thc = th if th <= math.pi else th - 2 * math.pi
        zr = HEAD_BOTTOM + rim(thc) * HEAD_H
        pts = []
        if zr >= z_eq:
            phi_end = math.acos(max(-1.0, min(1.0, (zr - z_eq) / dome_h)))
            for k in range(rows + 1):
                ph = 1e-4 + (phi_end - 1e-4) * k / rows
                pts.append(Vector((math.sin(th) * r * math.sin(ph), -math.cos(th) * r * math.sin(ph), z_eq + dome_h * math.cos(ph))))
        else:
            n_d = rows - 5
            for k in range(n_d + 1):
                ph = 1e-4 + (math.pi / 2 - 1e-4) * k / n_d
                pts.append(Vector((math.sin(th) * r * math.sin(ph), -math.cos(th) * r * math.sin(ph), z_eq + dome_h * math.cos(ph))))
            for k in range(1, 6):
                pts.append(Vector((math.sin(th) * r, -math.cos(th) * r, z_eq - (z_eq - zr) * k / 5)))
        cols.append([p * stud for p in pts])
    verts = [[bm.verts.new(p) for p in col] for col in cols]
    for i in range(segments):
        j = (i + 1) % segments
        for k in range(rows):
            bm.faces.new([verts[i][k], verts[i][k + 1], verts[j][k + 1], verts[j][k]])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = _new_obj(name, bm)
    ob.data.materials.append(mat)
    for poly in ob.data.polygons:
        poly.use_smooth = True
    sol = ob.modifiers.new("Thickness", "SOLIDIFY")
    sol.thickness = thick * stud
    sol.offset = -1.0
    sol.use_even_offset = True
    sol.use_quality_normals = True
    return ob


def crown_radius_at(z, r, z_eq, dome_h):
    if z <= z_eq:
        return r
    c = min(1.0, (z - z_eq) / dome_h)
    return r * math.sqrt(max(0.0, 1 - c * c))


def baseball_cap(prefix, stud, mat, clear, backwards=False, accent=None):
    """Roblox-style baseball cap: domed 6-panel crown with seams, curved and slightly arched brim,
    top button, and a small front emblem. Rim sits above the brows (CAP_LINE)."""
    seamed_material(mat)
    r = HEAD_R + 0.07 + clear
    z_eq = HEAD_BOTTOM + 0.80 * HEAD_H
    dome_h = HEAD_H * 0.20 + 0.28
    rim = CAP_LINE
    if backwards:
        rim = lambda th: CAP_LINE(math.pi - abs(th))  # noqa: E731
    objs = [cap_crown(f"{prefix}_cap", stud, mat, rim, r, z_eq, dome_h)]
    z_front = HEAD_BOTTOM + CAP_LINE(0.0) * HEAD_H
    R_front = crown_radius_at(z_front, r, z_eq, dome_h)
    objs.append(brim(f"{prefix}_capbrim", stud, mat, z_front + 0.02, depth=0.52, width=0.80, tilt_deg=6, thick=0.07,
                     yaw=math.pi if backwards else 0.0, R=R_front + 0.02, arch=0.07))
    bm = bmesh.new()  # top button
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.075 * stud)
    bmesh.ops.scale(bm, vec=(1, 1, 0.6), verts=bm.verts)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, (z_eq + dome_h + 0.01) * stud))
    objs.append(_finish(_new_obj(f"{prefix}_capbutton", bm), mat))
    if not backwards:  # small round emblem on the front panel
        em = smooth_plastic(f"{prefix}_capemblem", accent or srgb("#F2F3F3"))
        bm = bmesh.new()
        _cyl(bm, 0.11 * stud, 0, 0.02 * stud, segs=24)
        zc = z_front + 0.17
        ph = math.acos(max(-1, min(1, (zc - z_eq) / dome_h))) if zc > z_eq else math.pi / 2
        n = Vector((0, -math.sin(ph) / r, math.cos(ph) / dome_h)).normalized()
        rot = Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4()
        pos = Vector((0, -r * math.sin(ph), z_eq + dome_h * math.cos(ph)))
        bmesh.ops.transform(bm, matrix=Matrix.Translation(pos * stud) @ rot, verts=bm.verts)
        objs.append(_finish(_new_obj(f"{prefix}_capemblem", bm), em))
    return objs


def afro_puffs(name, stud, mat, hairline, n=90, seed=7, size=(0.80, 0.80, 0.66), puff=(0.20, 0.07), cz=0.78):
    """Curly afro made of overlapping round puffs on an ellipsoid around the head (segmented look)."""
    import random as _r
    rnd = _r.Random(seed)
    bm = bmesh.new()
    cz = HEAD_BOTTOM + cz * HEAD_H
    ax, ay, az = size
    golden = math.pi * (3 - math.sqrt(5))
    for i in range(n * 2):
        zf = 1 - (i + 0.5) / (n * 2) * 2          # -1..1
        rr = math.sqrt(max(0.0, 1 - zf * zf))
        a = golden * i
        p = Vector((math.cos(a) * rr * ax, math.sin(a) * rr * ay + 0.06, cz + zf * az))
        th = math.atan2(p.x, -p.y)
        hz = (p.z - HEAD_BOTTOM) / HEAD_H
        if hz < hairline(th):
            continue
        rad = puff[0] + puff[1] * rnd.random()
        ret = bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=9, radius=rad * stud)
        bmesh.ops.translate(bm, verts=ret["verts"], vec=p * stud)
    ob = _new_obj(name, bm)
    return _finish(ob, mat)


def eye_targets(stud):
    """World points (rest pose, meters) that must stay visible: both eye centres, eye tops and outer edges."""
    ex0, ey0, ex1, ey1 = EYES_RECT
    v_c = ey0 + (ey1 - ey0) * 0.40           # make_faces: eye centre 60% down the cell
    v_top = v_c + (ey1 - ey0) * (70 / 256)   # eye half-height in the cell
    pts = []
    for side, ucell in (("R", 0.30), ("L", 0.70)):
        u = ex0 + (ex1 - ex0) * ucell
        th = (u - 0.5) * 2 * FACE_HALF_ANGLE
        dth = (ex1 - ex0) * (54 / 512) * 2 * FACE_HALF_ANGLE * 0.75
        for name, (t, v) in {"centre": (th, v_c), "top": (th, v_top - 0.01), "inner": (th + (dth if side == "R" else -dth), v_c),
                             "outer": (th - (dth if side == "R" else -dth), v_c)}.items():
            pts.append((f"{side}_{name}", head_surface(t, v, stud, offset=0.002 / stud)))
    return pts


def build_glasses(style, stud, mat, prefix):
    """Thin 3D frames around the decal's eye positions; lenses left open so the eyes stay readable."""
    if style in (None, "", "none"):
        return []
    ex0, ey0, ex1, ey1 = EYES_RECT
    v_eye = ey0 + (ey1 - ey0) * 0.40  # eye centre height inside the eyes cell (make_faces: 60% from top)
    objs = []
    bm = bmesh.new()
    lens_w, lens_h = (0.30, 0.24) if style != "round" else (0.27, 0.27)
    for side, ucell in (("R", 0.30), ("L", 0.70)):
        u = ex0 + (ex1 - ex0) * ucell
        th = (u - 0.5) * 2 * FACE_HALF_ANGLE
        c = head_surface(th, v_eye, 1.0, offset=0.07)
        n = Vector((math.sin(th), -math.cos(th), 0))
        t = Vector((math.cos(th), math.sin(th), 0))
        ring_o, ring_i = [], []
        N = 28
        for k in range(N):
            a = 2 * math.pi * k / N
            if style == "round":
                x, y = math.cos(a), math.sin(a)
            else:  # rounded rectangle via superellipse
                ca, sa = math.cos(a), math.sin(a)
                x = math.copysign(abs(ca) ** 0.45, ca)
                y = math.copysign(abs(sa) ** 0.45, sa)
            po = c + t * (x * lens_w / 2) + Vector((0, 0, y * lens_h / 2))
            pi = c + t * (x * (lens_w / 2 - 0.045)) + Vector((0, 0, y * (lens_h / 2 - 0.045)))
            ring_o.append(bm.verts.new(po))
            ring_i.append(bm.verts.new(pi))
        for k in range(N):
            j = (k + 1) % N
            bm.faces.new([ring_o[k], ring_o[j], ring_i[j], ring_i[k]])
    # bridge between the lenses and temples back to the ears
    def bar(p0, p1, r=0.022):
        d = p1 - p0
        ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=r, radius2=r, depth=d.length)
        rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ rot, verts=ret["verts"])

    uR = ex0 + (ex1 - ex0) * 0.30
    uL = ex0 + (ex1 - ex0) * 0.70
    thR, thL = (uR - 0.5) * 2 * FACE_HALF_ANGLE, (uL - 0.5) * 2 * FACE_HALF_ANGLE
    inner_R = head_surface(thR + math.radians(9), v_eye + 0.03, 1.0, offset=0.07)
    inner_L = head_surface(thL - math.radians(9), v_eye + 0.03, 1.0, offset=0.07)
    bar(inner_R, inner_L)
    for th, sgn in ((thR, -1), (thL, 1)):
        p0 = head_surface(th + sgn * math.radians(14), v_eye + 0.02, 1.0, offset=0.07)
        p1 = head_surface(sgn * math.radians(100), v_eye + 0.02, 1.0, offset=0.05)
        bar(p0, p1)
    bmesh.ops.scale(bm, vec=(stud, stud, stud), verts=bm.verts)
    ob = _new_obj(f"{prefix}_glasses", bm)
    sol = ob.modifiers.new("Thickness", "SOLIDIFY")
    sol.thickness = 0.03 * stud
    objs.append(_finish(ob, mat))
    return objs


# ---------------------------------------------------------------------------- rig re-homing

R6_BONES = {  # bone -> (head studs, tail studs)
    "root":  ((0, 0, 0), (0, 0, 0.75)),
    "spine": ((0, 0, 2.0), (0, 0, 4.0)),
    "head":  ((0, 0, 4.0), (0, 0, 5.1)),
    "arm.L": ((1.0, 0, 3.5), (1.0, 0, 1.6)),
    "arm.R": ((-1.0, 0, 3.5), (-1.0, 0, 1.6)),
    "leg.L": ((1.0, 0, 2.0), (1.0, 0, 0.1)),
    "leg.R": ((-1.0, 0, 2.0), (-1.0, 0, 0.1)),
}

# R15 joints added under the R6 limbs (same direction and roll as their parent, so a rotation about local X
# bends the same way: negative = forward. Elbow flex is negative X on the forearm, knee flex positive X on the shin)
R15_BONES = {  # bone -> (parent, head studs, tail studs)
    "forearm.L": ("arm.L", (1.5, 0, 3.0), (1.5, 0, 2.3)),
    "forearm.R": ("arm.R", (-1.5, 0, 3.0), (-1.5, 0, 2.3)),
    "hand.L":    ("forearm.L", (1.5, 0, 2.3), (1.5, 0, 2.0)),
    "hand.R":    ("forearm.R", (-1.5, 0, 2.3), (-1.5, 0, 2.0)),
    "shin.L":    ("leg.L", (0.5, 0, 1.0), (0.5, 0, 0.3)),
    "shin.R":    ("leg.R", (-0.5, 0, 1.0), (-0.5, 0, 0.3)),
    "foot.L":    ("shin.L", (0.5, 0, 0.3), (0.5, 0, 0.0)),
    "foot.R":    ("shin.R", (-0.5, 0, 0.3), (-0.5, 0, 0.0)),
}
JOINT_OVERLAP = 0.08   # studs a lower segment reaches up into the one above, so a bent joint shows no gap

# Roblox attachment names (R6) -> (bone, studs in rest pose world space)
ATTACHMENTS = {
    "HatAttachment":        ("head",  (0, 0, HEAD_BOTTOM + HEAD_H)),
    "HairAttachment":       ("head",  (0, 0, HEAD_BOTTOM + HEAD_H)),
    "FaceFrontAttachment":  ("head",  (0, -HEAD_R, HEAD_BOTTOM + HEAD_H * 0.5)),
    "FaceCenterAttachment": ("head",  (0, 0, HEAD_BOTTOM + HEAD_H * 0.5)),
    "NeckAttachment":       ("spine", (0, 0, 4.0)),
    "BodyFrontAttachment":  ("spine", (0, -0.5, 3.0)),
    "BodyBackAttachment":   ("spine", (0, 0.5, 3.0)),
    "WaistCenterAttachment": ("spine", (0, 0, 2.0)),
    "LeftCollarAttachment": ("spine", (1.0, 0, 4.0)),
    "RightCollarAttachment": ("spine", (-1.0, 0, 4.0)),
    "LeftShoulderAttachment": ("arm.L", (1.5, 0, 4.0)),
    "RightShoulderAttachment": ("arm.R", (-1.5, 0, 4.0)),
    "LeftGripAttachment":   ("arm.L", (1.5, 0, 2.0)),
    "RightGripAttachment":  ("arm.R", (-1.5, 0, 2.0)),
    "LeftFootAttachment":   ("leg.L", (0.5, 0, 0.0)),
    "RightFootAttachment":  ("leg.R", (-0.5, 0, 0.0)),
}
R15_ATTACHMENT_BONES = {   # same names and rest positions, carried by the R15 segment that holds them
    "LeftGripAttachment": ("hand.L", (1.5, 0, 2.1)), "RightGripAttachment": ("hand.R", (-1.5, 0, 2.1)),
    "LeftFootAttachment": ("foot.L", (0.5, 0, 0.0)), "RightFootAttachment": ("foot.R", (-0.5, 0, 0.0)),
    "LeftElbowAttachment": ("forearm.L", (1.5, 0, 3.0)), "RightElbowAttachment": ("forearm.R", (-1.5, 0, 3.0)),
    "LeftKneeAttachment": ("shin.L", (0.5, 0, 1.0)), "RightKneeAttachment": ("shin.R", (-0.5, 0, 1.0)),
}


def add_r15_bones(arm, stud):
    """Elbows, wrists, knees and ankles under the R6 limb bones (rest pose: a straight R6 limb)."""
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for name, (parent, h, t) in R15_BONES.items():
        e = eb.get(name) or eb.new(name)
        e.head = Vector(h) * stud
        e.tail = Vector(t) * stud
        e.roll = eb[parent].roll
        e.parent = eb[parent]
        e.use_connect = False
        e.use_deform = False
    bpy.ops.object.mode_set(mode="OBJECT")
    for name in R15_BONES:
        arm.pose.bones[name].rotation_mode = "QUATERNION"


def r15_limb(prefix, side, kind, stud, mat):
    """One R6 limb (1x1x2 studs) as three R15 blocks: upper / lower / hand (or thigh / shin / foot), each mapped
    to its band of the classic template so shirts and pants still line up. Returns [(object, bone)]."""
    sx = 1.0 if side == "L" else -1.0
    tpl = LIMB_L if side == "L" else LIMB_R
    o = JOINT_OVERLAP
    if kind == "arm":
        x, z_top = 1.5 * sx, 4.0
        segs = [("upper_arm", "arm.L", 1.00, 1.00, 3.0, 4.0),
                ("lower_arm", "forearm.L", 0.96, 0.96, 2.3, 3.0 + o),
                ("hand", "hand.L", 0.90, 0.90, 2.0, 2.3 + o)]
    else:
        x, z_top = 0.5 * sx, 2.0
        segs = [("upper_leg", "leg.L", 1.00, 1.00, 1.0, 2.0),
                ("lower_leg", "shin.L", 0.96, 0.96, 0.3, 1.0 + o),
                ("foot", "foot.L", 1.00, 1.04, 0.0, 0.3 + o)]
    out = []
    for i, (nm, bone, w, d, z0, z1) in enumerate(segs):
        bone = bone.replace(".L", "." + side)
        # template band: the limb's 2 studs top -> bottom are the template's 0..1
        t0 = max(0.0, (z_top - z1) / 2.0)
        t1 = (z_top - z0) / 2.0
        caps = tuple(c for c, ok in (("U", i == 0), ("D", i == 2)) if ok)
        yoff = -(d - 1.0) / 2.0                                   # a longer foot reaches forward (-y)
        ob = box_part(f"{prefix}_{nm}_{'left' if side == 'L' else 'right'}", (w, d, z1 - z0),
                      (x, yoff, (z0 + z1) / 2), tpl, stud, mat, bevel=0.07, vrange=(t0, t1), caps=caps,
                      bevel_segments=2)
        out.append((ob, bone))
    return out


def bake_joint_clips(arm):
    """Give every baked clip elbows, knees and ankles: knees flex as a leg swings forward (gait) and whenever a
    thigh lifts (sitting, kicks, picking up), feet stay near level, elbows relax (bend more in a sprint). The
    R6 clips only key the limb roots; this writes forearm / shin / foot keys next to them, once, at build time."""
    def pitch(q):                                   # rotation about the bone's local X, degrees
        return math.degrees(2.0 * math.atan2(q[1], q[0]))

    def curves(act):
        fcs = {}
        for fc in iter_fcurves(act):
            if fc.data_path.endswith("rotation_quaternion") and '"' in fc.data_path:
                fcs[(fc.data_path.split('"')[1], fc.array_index)] = fc
        return fcs

    def new_curve(act, path, idx, group):
        fcs = getattr(act, "fcurves", None)
        try:
            if fcs is not None:
                return fcs.new(path, index=idx, action_group=group)
        except (TypeError, AttributeError, RuntimeError):
            pass
        bag = act.layers[0].strips[0].channelbags[0]
        return bag.fcurves.new(path, index=idx)

    gains = {"walk": (52.0, 22.0), "sprint": (95.0, 85.0), "idle": (0.0, 8.0), "static": (0.0, 6.0)}
    for act in bpy.data.actions:
        fcs = curves(act)
        if ("leg.L", 0) not in fcs:
            continue
        f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
        frames = list(range(f0, f1 + 1))
        gait, elbow_base = gains.get(act.name, (0.0, 10.0))
        keys = {}
        for side in ("L", "R"):
            th = [pitch([fcs[("leg." + side, i)].evaluate(f) if ("leg." + side, i) in fcs else (1, 0, 0, 0)[i]
                         for i in range(4)]) for f in frames]
            ar = [pitch([fcs[("arm." + side, i)].evaluate(f) if ("arm." + side, i) in fcs else (1, 0, 0, 0)[i]
                         for i in range(4)]) for f in frames]
            n = len(frames)
            vel = [(th[(k + 1) % n] - th[(k - 1) % n]) / 2.0 for k in range(n)] if n > 2 else [0.0] * n
            vmax = max([-v for v in vel] + [1e-3])
            tmax = max([t for t in th] + [1e-3])
            knee, foot, elbow = [], [], []
            for k in range(n):
                swing = max(0.0, -vel[k]) / vmax if gait else 0.0
                trail = max(0.0, th[k]) / tmax if gait else 0.0
                kn = max(gait * (swing ** 0.8) + 0.25 * gait * trail, 0.95 * max(0.0, -th[k] - 10.0), 3.0)
                kn = min(kn, 115.0)
                knee.append(kn)
                foot.append(-0.55 * (th[k] + kn) if gait else -0.5 * max(0.0, th[k] + kn - 20.0))
                elbow.append(-(elbow_base + 0.35 * max(0.0, -ar[k] - 10.0)))
            keys["shin." + side], keys["foot." + side], keys["forearm." + side] = knee, foot, elbow
        for bone, vals in keys.items():
            path = f'pose.bones["{bone}"].rotation_quaternion'
            if (bone, 0) in fcs:
                continue
            cs = [new_curve(act, path, i, bone) for i in range(4)]
            for f, deg in zip(frames, vals):
                h = math.radians(deg) / 2.0
                q = (math.cos(h), math.sin(h), 0.0, 0.0)
                for i in range(4):
                    cs[i].keyframe_points.insert(f, q[i], options={"FAST"})
            for c in cs:
                c.update()


def rehome_armature(arm, stud, old_height):
    """Move bone pivots to the R6 joints. Bone directions and roll are unchanged, so every baked
    clip (local rotations) still plays exactly as authored; root translation keys are rescaled."""
    bpy.context.view_layer.objects.active = arm
    for o in bpy.context.selected_objects:
        o.select_set(False)
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for name, (h, t) in R6_BONES.items():
        if name not in eb:
            continue
        e = eb[name]
        roll = e.roll
        e.head = Vector(h) * stud
        e.tail = Vector(t) * stud
        e.roll = roll
    bpy.ops.object.mode_set(mode="OBJECT")
    new_h = (HEAD_BOTTOM + HEAD_H) * stud
    k = new_h / max(old_height, 1e-4)
    for act in bpy.data.actions:
        for fc in iter_fcurves(act):
            if fc.data_path.endswith(".location"):
                for kp in fc.keyframe_points:
                    kp.co[1] *= k
                    kp.handle_left[1] *= k
                    kp.handle_right[1] *= k
    return k


def parent_to_bone(ob, arm, bone):
    mw = ob.matrix_world.copy()
    ob.parent = arm
    ob.parent_type = "BONE"
    ob.parent_bone = bone
    bpy.context.view_layer.update()
    ob.matrix_world = mw


def add_attachments(arm, stud, prefix, r15=False):
    out = {}
    table = dict(ATTACHMENTS, **(R15_ATTACHMENT_BONES if r15 else {}))
    for name, (bone, p) in table.items():
        e = bpy.data.objects.new(f"{prefix}_{name}", None)
        e.empty_display_type = "ARROWS"
        e.empty_display_size = 0.08
        bpy.context.scene.collection.objects.link(e)
        e.location = Vector(p) * stud
        bpy.context.view_layer.update()  # matrix_world must reflect the location before re-parenting
        parent_to_bone(e, arm, bone)
        e.hide_render = True
        out[name] = {"object": e.name, "bone": bone, "rest_world": [round(c * stud, 4) for c in p]}
    return out


# ---------------------------------------------------------------------------- main entry

def build(arm, spec, stud, prefix, faces, outfits, old_height):
    """Replace whatever meshes hang on `arm` with an authentic R6 avatar described by `spec`.

    spec keys: skin, body_colors{head,torso,arms,legs}, hair{style,color,tie}, hat{style,color,accent},
               glasses{style,color}, beard{style,color,mustache}, ears, face_variant, default_expression
    faces: {"eyes": png, "eyes_grid": [c,r], "mouth": png, "mouth_grid": [c,r]}
    outfits: {"shirt": png, "pants": png}
    """
    # drop old meshes (Blocky parts) but keep the armature and its clips
    for o in list(bpy.data.objects):
        if o.type == "MESH":
            bpy.data.objects.remove(o)
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    k = rehome_armature(arm, stud, old_height)
    r15 = spec.get("body", "r15") == "r15"
    if r15:
        add_r15_bones(arm, stud)
        bake_joint_clips(arm)
    bpy.context.view_layer.update()

    skin = srgb(spec.get("skin", "#EAB892"))
    bc = {k: srgb(v) for k, v in (spec.get("body_colors") or {}).items()}
    c_head = bc.get("head", skin)
    c_torso = bc.get("torso", skin)
    c_arms = bc.get("arms", skin)
    c_legs = bc.get("legs", skin)
    shirt, pants = outfits.get("shirt"), outfits.get("pants")
    m_torso = clothing_material(f"{prefix}_torso", c_torso, shirt, pants)
    m_arms = clothing_material(f"{prefix}_arms", c_arms, shirt, None)
    m_legs = clothing_material(f"{prefix}_legs", c_legs, None, pants)
    eyes_png = faces.get("eyes_f") if spec.get("face_variant") == "f" and faces.get("eyes_f") else faces.get("eyes")
    m_head, layers = head_material(f"{prefix}_head", c_head, eyes_png, faces.get("eyes_grid", [3, 3]),
                                   faces.get("mouth"), faces.get("mouth_grid", [2, 2]))

    parts = {
        "torso": (box_part(f"{prefix}_torso", (2, 1, 2), (0, 0, 3), TORSO, stud, m_torso,
                           bevel=0.075 if r15 else 0.065, bevel_segments=2 if r15 else 1), "spine"),
        "arm.L": (box_part(f"{prefix}_arm_left", (1, 1, 2), (1.5, 0, 3), LIMB_L, stud, m_arms), "arm.L"),
        "arm.R": (box_part(f"{prefix}_arm_right", (1, 1, 2), (-1.5, 0, 3), LIMB_R, stud, m_arms), "arm.R"),
        "leg.L": (box_part(f"{prefix}_leg_left", (1, 1, 2), (0.5, 0, 1), LIMB_L, stud, m_legs), "leg.L"),
        "leg.R": (box_part(f"{prefix}_leg_right", (1, 1, 2), (-0.5, 0, 1), LIMB_R, stud, m_legs), "leg.R"),
        "head": (head_mesh(f"{prefix}_head", stud, m_head), "head"),
    }
    if r15:                                  # R15 blocks replace the four single-block limbs
        for key in ("arm.L", "arm.R", "leg.L", "leg.R"):
            bpy.data.objects.remove(parts.pop(key)[0])
        for side in ("L", "R"):
            for kind, m in (("arm", m_arms), ("leg", m_legs)):
                for ob, bone in r15_limb(prefix, side, kind, stud, m):
                    parts[ob.name] = (ob, bone)
    meshes = []
    for key, (ob, bone) in parts.items():
        parent_to_bone(ob, arm, bone)
        ob["r6_part"] = key if key in ("torso", "head") else bone
        meshes.append(ob)

    acc = []
    hair = spec.get("hair") or {}
    hat = spec.get("hat") or {}
    under_hat = bool(hat.get("style")) and hat.get("style") not in FULL_HAIR_HATS
    m_hair = None
    if hair.get("style"):
        m_hair = smooth_plastic(f"{prefix}_hairmat", srgb(hair.get("color", "#5A3A22")), roughness=0.42, spec=0.45)
        acc += [(o, "hair") for o in build_hair(hair["style"], stud, m_hair, prefix, under_hat=under_hat,
                                                hair_tie=hair.get("tie"))]
    if hat.get("style"):
        m_hat = smooth_plastic(f"{prefix}_hatmat", srgb(hat.get("color", "#C4281C")))
        clear = (0.07 if under_hat else HAIR_OUTER.get(hair.get("style"), 0.0)) if hair.get("style") else 0.0
        kind = "helmet" if hat["style"] == "space_helmet" else "hat"
        acc += [(o, kind) for o in build_hat(hat["style"], stud, m_hat, prefix, srgb(hat.get("accent")), clear=clear,
                                             hat_color_hex=hat.get("color"))]
    beard = spec.get("beard") or {}
    if beard.get("style"):
        m_beard = smooth_plastic(f"{prefix}_beardmat", srgb(beard.get("color", hair.get("color", "#5A3A22"))),
                                 roughness=0.5, spec=0.4)
        acc += [(o, "beard") for o in build_beard(beard["style"], stud, m_beard, prefix, mustache=beard.get("mustache", False))]
    if spec.get("ears"):
        acc += [(o, "ears") for o in build_ears(spec["ears"], stud, smooth_plastic(f"{prefix}_earsmat", c_head), prefix)]
    gl = spec.get("glasses") or {}
    if gl.get("style"):
        m_gl = smooth_plastic(f"{prefix}_glassesmat", srgb(gl.get("color", "#1B1B1F")), roughness=0.2, spec=0.6)
        acc += [(o, "glasses") for o in build_glasses(gl["style"], stud, m_gl, prefix)]
    accessories = []
    for o, kind in acc:
        parent_to_bone(o, arm, "head")
        o["accessory"] = kind
        if hasattr(o, "visible_shadow"):
            o.visible_shadow = not o.get("transparent", False)
        accessories.append({"object": o.name, "type": kind, "bone": "head"})
    attachments = add_attachments(arm, stud, prefix, r15=r15)
    face = {
        "type": "head_decal",
        "eyes": layers.get("eyes"),
        "mouth": layers.get("mouth"),
        "eyes_rect": list(EYES_RECT),
        "mouth_rect": list(MOUTH_RECT),
        "default_expression": spec.get("default_expression", "neutral"),
        "variant": spec.get("face_variant", "m"),
        "interpolation": "CONSTANT",
    }
    return {
        "meshes": [o.name for o in meshes],
        "accessories": accessories,
        "attachments": attachments,
        "face": face,
        "stud": stud,
        "body": "r15" if r15 else "r6",
        "joints": sorted(R15_BONES) if r15 else [],
        "root_motion_scale": round(k, 4),
        "body_height": round((HEAD_BOTTOM + HEAD_H) * stud, 4),
        "proportions_studs": {"torso": [2, 1, 2], "arm": [1, 1, 2], "leg": [1, 1, 2],
                              "head": [HEAD_R * 2, HEAD_R * 2, HEAD_H]},
    }
