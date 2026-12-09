"""Headless Blender normalizer, auto-tagger and manifest generator.

Run inside Blender (never by hand):

    blender --background --factory-startup --python tools/prep_blend.py -- --job job.json

job.json:
{
  "kind": "set" | "character" | "prop",
  "name": "suburban_street",
  "inputs": [ {"file": "a.glb", "location": [x,y,z], "rotation_z": deg, "scale": s,
               "role": "wall|floor|ceiling|road|decor|...", "name": "optional"} , ...],
  "output_blend": ".../assets/sets/suburban_street.blend",
  "output_json":  ".../assets/sets/suburban_street.json",
  "thumbnail":    ".../assets/sets/suburban_street.png",
  "meta": {...source/license info copied into the manifest...},
  "options": {
     "target_height": 1.7,          # characters / props (meters)
     "target_max_dim": 0.24,        # props: longest side instead of height
     "interior": true,              # sets: build cutaway collections
     "variants": [ {"name": "...", "tint": [r,g,b], "hue_shift": 0.1, "hat": "file.glb"} ],
     "r6": {...},                   # characters: build an authentic R6 avatar (see r6_avatar.py);
                                    # the input file then only supplies the animation clips
     "outfits": {"shirt": png, "pants": png},   # classic Roblox clothing templates (make_outfits.py)
     "stud": 0.3333,                # meters per stud for R6 avatars (5.1 studs -> 1.70 m)
     "smooth_plastic": true,        # props/sets: retune materials towards Roblox SmoothPlastic
     "face_atlas": ".../assets/faces/face_atlas.png",
     "face_atlas_grid": [cols, rows],
     "mouth_atlas": ".../assets/faces/mouth_atlas.png",
     "mouth_atlas_grid": [cols, rows],
     "loc_spacing": 1.0, "max_locs": 16
  }
}

Writes a self-contained .blend (all images packed) plus a JSON manifest that is the
scene contract for scene_loader / director / camera_rig.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import traceback
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r6_avatar  # noqa: E402  (sibling module, runs inside Blender too)

# ---------------------------------------------------------------------------- utils

def log(*a):
    print("[prep_blend]", *a, flush=True)


def eevee_id():
    v = bpy.app.version
    return "BLENDER_EEVEE_NEXT" if (v[0] == 4 and 2 <= v[1] <= 5) else "BLENDER_EEVEE"


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0


def get_coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def move_to_coll(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


def world_bbox(objs):
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    found = False
    for o in objs:
        if o.type not in {"MESH", "CURVE", "SURFACE", "META", "FONT"}:
            continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
            found = True
    if not found:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    return lo, hi


def alive(o):
    """False for Python handles whose Blender object was deleted."""
    try:
        return o.name in bpy.data.objects
    except ReferenceError:
        return False


def mesh_objs(objs=None):
    objs = objs if objs is not None else bpy.context.scene.objects
    return [o for o in objs if o.type == "MESH"]


def descendants(obj):
    out = []
    stack = list(obj.children)
    while stack:
        o = stack.pop()
        out.append(o)
        stack.extend(o.children)
    return out

# ---------------------------------------------------------------------------- import

def import_file(path: str) -> list:
    path = str(path)
    before = set(bpy.data.objects)
    ext = Path(path).suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=True)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".dae" and hasattr(bpy.ops.wm, "collada_import"):
        bpy.ops.wm.collada_import(filepath=path)
    elif ext == ".blend":
        imgs_before = set(bpy.data.images)
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
        for o in dst.objects:
            if o is not None and o.type in {"MESH", "EMPTY", "ARMATURE", "CURVE"}:
                bpy.context.scene.collection.objects.link(o)
        relink_images([i for i in bpy.data.images if i not in imgs_before], Path(path).parent)
    else:
        raise ValueError(f"unsupported asset format: {path}")
    if ext in (".obj", ".fbx"):
        relink_images(list(bpy.data.images), Path(path).parent)
    vl = bpy.context.view_layer.objects
    new = [o for o in bpy.data.objects if o not in before and o.name in vl]
    for o in [o for o in bpy.data.objects if o not in before and o.name not in vl and o.users == 0]:
        bpy.data.objects.remove(o)  # importer helpers (e.g. glTF 'tmpParent') left outside the scene
    log(f"imported {Path(path).name}: {len(new)} objects")
    return new


def relink_images(images, src_dir: Path):
    """Resolve relative / moved texture paths against the asset's own folder tree."""
    root = src_dir
    for _ in range(2):  # also search one level up (zip root)
        if root.parent != root:
            root = root.parent
    for img in images:
        if img.packed_file or img.source in {"VIEWER", "GENERATED"} or not img.filepath:
            continue
        fp = img.filepath
        cand = src_dir / fp[2:] if fp.startswith("//") else Path(fp)
        if cand.exists():
            img.filepath = str(cand.resolve())
            continue
        base = Path(fp.replace("\\", "/")).name
        stem = Path(base).stem.lower()
        hits = [p for p in src_dir.rglob("*") if p.is_file() and p.name.lower() == base.lower()]
        if not hits:  # same name, different extension (e.g. .psd referenced, .jpg shipped)
            hits = [p for p in src_dir.rglob("*") if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".tga"}
                    and (p.stem.lower() == stem or stem in p.stem.lower() or p.stem.lower() in stem)]
        if not hits:  # single texture in the folder: almost certainly the one
            pics = [p for p in src_dir.rglob("*") if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg"}
                    and "preview" not in p.name.lower() and "view" not in p.name.lower()]
            hits = pics if len(pics) == 1 else []
        if hits:
            img.filepath = str(hits[0].resolve())
            try:
                img.reload()
            except Exception:
                pass
            log(f"relinked texture {base} -> {hits[0].name}")


def roots_of(objs):
    s = set(objs)
    return [o for o in objs if o.parent not in s]


def place_group(objs, location=(0, 0, 0), rotation_z=0.0, scale=1.0):
    """Wrap imported objects under a transform empty, then bake it into the children."""
    if not objs:
        return
    piv = bpy.data.objects.new("_piv", None)
    bpy.context.scene.collection.objects.link(piv)
    for r in roots_of(objs):
        mw = r.matrix_world.copy()
        r.parent = piv
        r.matrix_parent_inverse = Matrix.Identity(4)
        r.matrix_world = mw
    piv.location = Vector(location)
    piv.rotation_euler = (0, 0, math.radians(rotation_z))
    piv.scale = (scale, scale, scale)
    bpy.context.view_layer.update()
    for r in list(piv.children):
        mw = r.matrix_world.copy()
        r.parent = None
        r.matrix_world = mw
    bpy.data.objects.remove(piv)


def filter_objects(objs, only):
    """Keep only objects whose name matches `only` (regex) plus their ancestors/descendants."""
    if not only:
        return objs
    rx = re.compile(only, re.I)
    keep = set()
    for o in objs:
        if rx.search(o.name):
            keep.add(o)
            keep.update(descendants(o))
            p = o.parent
            while p is not None:
                keep.add(p)
                p = p.parent
    for o in objs:
        if o not in keep and alive(o):
            bpy.data.objects.remove(o)
    return [o for o in objs if o in keep]


def flat_color(objs, spec):
    """Override materials with flat colors. spec: [r,g,b] for all, or {name_regex: [r,g,b]}."""
    for o in objs:
        if o.type != "MESH":
            continue
        for i, slot in enumerate(o.material_slots or [None]):
            mname = slot.material.name if slot and slot.material else o.name
            if isinstance(spec, dict):
                col = next((v for k, v in spec.items() if re.search(k, mname, re.I)), spec.get("*"))
            else:
                col = spec
            if col is None:
                continue
            m = bpy.data.materials.new(f"flat_{mname}")
            m.use_nodes = True
            b = m.node_tree.nodes.get("Principled BSDF")
            b.inputs["Base Color"].default_value = (*col[:3], 1)
            b.inputs["Roughness"].default_value = 0.6
            if slot is None:
                o.data.materials.append(m)
            else:
                slot.material = m


def instance_group(tobjs, location, rotation_z, scale, offset, prefix):
    """Copy a template object group (sharing mesh data) and place it."""
    mapping = {}
    for o in tobjs:
        c = o.copy()
        c.name = f"{prefix}_{re.sub(r'.[0-9]+$', '', o.name)}"
        bpy.context.scene.collection.objects.link(c)
        c.hide_render = False
        c.hide_set(False)
        mapping[o] = c
    M = (Matrix.Translation(Vector(location)) @ Matrix.Rotation(math.radians(rotation_z), 4, "Z")
         @ Matrix.Scale(scale, 4) @ Matrix.Translation(offset))
    tset = set(tobjs)
    for o, c in mapping.items():
        if o.parent in tset:
            c.parent = mapping[o.parent]
    for o, c in mapping.items():
        if o.parent not in tset:
            c.parent = None
            c.matrix_world = M @ o.matrix_world
    bpy.context.view_layer.update()
    return list(mapping.values())


def drop_junk():
    """Remove cameras/lights shipped inside model files and empty leftovers with no children."""
    for o in list(bpy.data.objects):
        if o.type in {"CAMERA", "LIGHT"}:
            bpy.data.objects.remove(o)


def apply_all_transforms(objs):
    """Apply loc/rot/scale on meshes (and armatures, with their skinned children)."""
    bpy.ops.object.select_all(action="DESELECT")
    sel = [o for o in objs if o.type in {"MESH", "ARMATURE", "EMPTY", "CURVE"}]
    for o in sel:
        o.hide_set(False)
        o.select_set(True)
    if not sel:
        return
    bpy.context.view_layer.objects.active = sel[0]
    try:
        bpy.ops.object.make_single_user(object=True, obdata=True, material=False, animation=False)
    except Exception as e:  # pragma: no cover
        log("make_single_user skipped:", e)
    try:
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    except Exception as e:
        log("transform_apply warning:", e)
    bpy.ops.object.select_all(action="DESELECT")


def scale_and_ground(objs, factor=1.0, center_xy=True):
    roots = roots_of(objs)
    lo, hi = world_bbox(objs)
    cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    for r in roots:
        r.matrix_world = Matrix.Scale(factor, 4) @ r.matrix_world
    bpy.context.view_layer.update()
    lo, hi = world_bbox(objs)
    off = Vector((-(lo.x + hi.x) / 2 if center_xy else 0, -(lo.y + hi.y) / 2 if center_xy else 0, -lo.z))
    for r in roots:
        r.matrix_world = Matrix.Translation(off) @ r.matrix_world
    bpy.context.view_layer.update()

# ---------------------------------------------------------------------------- materials / textures

def fix_materials():
    """Make materials EEVEE-safe; return list of image problems."""
    problems = []
    for m in bpy.data.materials:
        if hasattr(m, "surface_render_method"):
            # Alpha-blended glTF materials flicker/sort badly; dithered is stable.
            m.surface_render_method = "DITHERED"
        if hasattr(m, "use_backface_culling"):
            m.use_backface_culling = False
        if hasattr(m, "shadow_method") and m.shadow_method == "NONE":
            m.shadow_method = "OPAQUE"
    for img in bpy.data.images:
        if img.source in {"VIEWER", "GENERATED"} or img.name in {"Render Result", "Viewer Node"}:
            continue
        ok = img.packed_file is not None or (img.filepath and os.path.exists(bpy.path.abspath(img.filepath)))
        if not ok:
            try:
                ok = img.has_data or (img.size[0] > 0)
            except Exception:
                ok = False
        if not ok:
            problems.append(img.name)
    return problems


def pack_and_verify():
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        log("pack_all warning:", e)
    missing = []
    for img in bpy.data.images:
        if img.source in {"VIEWER", "GENERATED"} or img.name in {"Render Result", "Viewer Node"}:
            continue
        if img.packed_file is None:
            missing.append(img.name)
    # Remove images nobody uses (they would count as broken links otherwise).
    for img in list(bpy.data.images):
        if img.users == 0:
            bpy.data.images.remove(img)
    missing = [n for n in missing if n in bpy.data.images]
    return missing


def tint_material_tree(mat, tint=None, hue_shift=0.0, sat=1.0, val=1.0):
    """Insert a Hue/Saturation + multiply stage in front of Principled Base Color."""
    if not mat or not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bsdf:
        return
    inp = bsdf.inputs["Base Color"]
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Hue"].default_value = (0.5 + hue_shift) % 1.0
    hsv.inputs["Saturation"].default_value = sat
    hsv.inputs["Value"].default_value = val
    if inp.links:
        src = inp.links[0].from_socket
        nt.links.new(src, hsv.inputs["Color"])
    else:
        hsv.inputs["Color"].default_value = inp.default_value
    out_sock = hsv.outputs["Color"]
    if tint:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(out_sock, mix.inputs[6])
        mix.inputs[7].default_value = (*tint, 1.0)
        out_sock = mix.outputs[2]
    nt.links.new(out_sock, inp)

# ---------------------------------------------------------------------------- raycasting

class Scene3D:
    """BVH over every visible mesh, with object lookup per triangle."""

    def __init__(self, objs=None):
        dg = bpy.context.evaluated_depsgraph_get()
        verts, polys, owners = [], [], []
        for o in mesh_objs(objs):
            if o.hide_render:
                continue
            eo = o.evaluated_get(dg)
            me = eo.to_mesh()
            mw = o.matrix_world
            base = len(verts)
            verts.extend(mw @ v.co for v in me.vertices)
            for p in me.polygons:
                polys.append([base + i for i in p.vertices])
                owners.append(o.name)
            eo.to_mesh_clear()
        self.owners = owners
        self.bvh = BVHTree.FromPolygons(verts, polys, all_triangles=False) if polys else None

    def ray(self, origin, direction, dist=1e4):
        if not self.bvh:
            return None
        d = Vector(direction).normalized()
        loc, nrm, idx, dd = self.bvh.ray_cast(Vector(origin), d, dist)
        if loc is None:
            return None
        return {"loc": loc, "normal": nrm, "obj": self.owners[idx], "dist": dd}


DIRS8 = [Vector((math.cos(a), math.sin(a), 0)) for a in [i * math.pi / 4 for i in range(8)]]

# ---------------------------------------------------------------------------- set tagging

NAME_SEAT = re.compile(r"chair|couch|sofa|bench|stool|seat|armchair", re.I)
NAME_SURF = re.compile(r"table|desk|counter|nightstand|dresser|cabinet|shelf|kitchen", re.I)
STRUCTURAL = {"floor", "ceiling", "wall", "ground", "road", "building"}
NAME_OCC = re.compile(r"tree|lamp|light_?post|streetlight|pole|pillar|column|sign|hydrant|bush|plant|fence", re.I)


def add_marker(name, loc, yaw=0.0, coll=None, size=0.25, props=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "SINGLE_ARROW" if name.startswith(("SEAT", "CAM")) else "PLAIN_AXES"
    e.empty_display_size = size
    e.location = Vector(loc)
    e.rotation_euler = (0, 0, yaw)
    for k, v in (props or {}).items():
        e[k] = v
    (coll or bpy.context.scene.collection).objects.link(e)
    return e


def farthest_point_sample(points, k):
    if not points:
        return []
    chosen = [min(points, key=lambda p: (p.x ** 2 + p.y ** 2))]
    while len(chosen) < min(k, len(points)):
        best = max(points, key=lambda p: min((p - c).length for c in chosen))
        chosen.append(best)
    return chosen


def sample_floor(sc3d, lo, hi, spacing, clearance=0.8, floor_max_z=0.35, ceiling=None):
    """Grid of open floor points: downward hit on an upward face near ground, no obstacles nearby."""
    grid = {}
    nx = max(1, int((hi.x - lo.x) / spacing))
    ny = max(1, int((hi.y - lo.y) / spacing))
    top = hi.z + 1.0
    for ix in range(nx + 1):
        for iy in range(ny + 1):
            x = lo.x + ix * spacing
            y = lo.y + iy * spacing
            if ceiling is not None:
                # Interiors: start below the ceiling so the ceiling does not block the probe.
                h = sc3d.ray(Vector((x, y, ceiling - 0.05)), (0, 0, -1), ceiling + 2)
            else:
                h = sc3d.ray(Vector((x, y, top)), (0, 0, -1), top + 5)
            ok = False
            z = 0.0
            if h and h["normal"].z > 0.9 and h["loc"].z <= floor_max_z:
                z = h["loc"].z
                ok = True
                for hz in (0.35, 1.0, 1.6):
                    o = Vector((x, y, z + hz))
                    for d in DIRS8:
                        hh = sc3d.ray(o, d, clearance)
                        if hh:
                            ok = False
                            break
                    if not ok:
                        break
                if ok:
                    up = sc3d.ray(Vector((x, y, z + 0.05)), (0, 0, 1), 2.0)
                    if up:
                        ok = False
            grid[(ix, iy)] = (ok, Vector((x, y, z)))
    return grid, nx, ny


def find_lanes(grid, nx, ny, spacing, min_len=6.0, max_lanes=4):
    runs = []
    for axis in ("x", "y"):
        outer, inner = (ny, nx) if axis == "x" else (nx, ny)
        for a in range(outer + 1):
            start = None
            for b in range(inner + 2):
                key = (b, a) if axis == "x" else (a, b)
                ok = grid.get(key, (False, None))[0]
                if ok and start is None:
                    start = b
                if (not ok) and start is not None:
                    end = b - 1
                    length = (end - start) * spacing
                    if length >= min_len:
                        k0 = (start, a) if axis == "x" else (a, start)
                        k1 = (end, a) if axis == "x" else (a, end)
                        runs.append((length, grid[k0][1], grid[k1][1], axis, a))
                    start = None
    runs.sort(key=lambda r: -r[0])
    picked = []
    for r in runs:
        if all(not (r[3] == p[3] and abs(r[4] - p[4]) < 3) for p in picked):
            picked.append(r)
        if len(picked) >= max_lanes:
            break
    return picked


def camera_anchors(sc3d, target, n=6, radius=3.2, height=1.55, head=1.5):
    """Unobstructed hero camera positions around a target floor point."""
    tgt = Vector((target.x, target.y, target.z + head))
    good = []
    for i in range(24):
        a = i * 2 * math.pi / 24
        for r in (radius, radius * 0.75, radius * 1.3):
            cam = Vector((target.x + r * math.cos(a), target.y + r * math.sin(a), target.z + height))
            # not inside geometry: every axis ray must travel at least 0.25m, and floor exists below
            inside = False
            for d in DIRS8 + [Vector((0, 0, 1))]:
                hh = sc3d.ray(cam, d, 0.25)
                if hh:
                    inside = True
                    break
            below = sc3d.ray(cam, (0, 0, -1), 5)
            if inside or not below:
                continue
            v = tgt - cam
            hh = sc3d.ray(cam, v, v.length - 0.3)
            if hh:
                continue
            good.append((a, cam))
            break
    # spread them out by azimuth
    picked = []
    for a, cam in good:
        if all(abs(math.remainder(a - pa, 2 * math.pi)) > math.radians(40) for pa, _ in picked):
            picked.append((a, cam))
        if len(picked) >= n:
            break
    return picked


def classify_cutaways(objs, lo, hi, interior):
    """Perimeter walls -> COL_Cutaway_<side>; high flat slabs -> COL_Cutaway_Ceiling."""
    if not interior:
        return {}
    root = get_coll("CUTAWAY")
    sides = {s: get_coll(f"COL_Cutaway_{s}", root) for s in ("North", "South", "East", "West", "Ceiling")}
    out = {s: [] for s in sides}
    span = hi - lo
    for o in mesh_objs(objs):
        olo, ohi = world_bbox([o])
        d = ohi - olo
        c = (olo + ohi) / 2
        role = o.get("role", "")
        if role == "ceiling" or (d.z < 0.35 and olo.z > 2.0 and d.x > span.x * 0.4):
            side = "Ceiling"
        elif role == "wall" or (d.z > 1.8 and min(d.x, d.y) < 0.45 and max(d.x, d.y) > 0.9):
            # dominant face normal decides orientation; position decides side
            nrm = Vector((0, 0, 0))
            for p in o.data.polygons:
                n = (o.matrix_world.to_3x3() @ p.normal)
                n.z = 0
                nrm += n * p.area
            thin_x = d.x < d.y
            if thin_x:
                side = "East" if c.x > (lo.x + hi.x) / 2 else "West"
                if not (abs(c.x - hi.x) < 1.0 or abs(c.x - lo.x) < 1.0):
                    continue
            else:
                side = "North" if c.y > (lo.y + hi.y) / 2 else "South"
                if not (abs(c.y - hi.y) < 1.0 or abs(c.y - lo.y) < 1.0):
                    continue
        else:
            continue
        sides[side].objects.link(o)  # extra link: object stays in its original collection too
        o["cutaway"] = side
        out[side].append(o.name)
    return out


def tag_occluders(objs):
    occ = []
    for o in mesh_objs(objs):
        lo, hi = world_bbox([o])
        d = hi - lo
        tall_thin = d.z > 2.2 and max(d.x, d.y) < 2.5
        if tall_thin or NAME_OCC.search(o.name) or o.get("role") in {"tree", "lamp", "pole", "occluder"}:
            if d.z > 1.2:
                o["occ"] = True
                occ.append(o.name)
    return occ


def seat_markers(sc3d, objs, coll):
    seats = []
    for o in mesh_objs(objs):
        if o.get("role") in STRUCTURAL or not (NAME_SEAT.search(o.name) or o.get("role") == "seat"):
            continue
        lo, hi = world_bbox([o])
        hits = []
        for fx in (0.35, 0.5, 0.65):
            for fy in (0.35, 0.5, 0.65):
                x = lo.x + (hi.x - lo.x) * fx
                y = lo.y + (hi.y - lo.y) * fy
                h = sc3d.ray(Vector((x, y, hi.z + 0.2)), (0, 0, -1), hi.z + 1)
                if h and h["obj"] == o.name and h["normal"].z > 0.8 and 0.2 < h["loc"].z < 0.9:
                    hits.append(h["loc"])
        if not hits:
            continue
        z = sorted(p.z for p in hits)[len(hits) // 2]
        seat_pts = [p for p in hits if abs(p.z - z) < 0.08]
        c = sum(seat_pts, Vector()) / len(seat_pts)
        # backrest = mesh mass above the seat; facing points away from it
        back = Vector()
        n = 0
        for v in o.data.vertices:
            w = o.matrix_world @ v.co
            if w.z > z + 0.25:
                back += w
                n += 1
        if n:
            back /= n
            f = (c - back)
            f.z = 0
            yaw = math.atan2(f.y, f.x) if f.length > 1e-3 else 0.0
        else:
            yaw = 0.0
        width = max(hi.x - lo.x, hi.y - lo.y)
        slots = 1 if width < 1.0 else min(3, int(width / 0.6))
        for i in range(slots):
            off = 0.0 if slots == 1 else (i - (slots - 1) / 2) * 0.6
            side = Vector((-math.sin(yaw), math.cos(yaw), 0)) * off
            name = f"SEAT_{len(seats) + 1:02d}"
            add_marker(name, (c.x + side.x, c.y + side.y, z), yaw, coll, props={"parent_obj": o.name})
            seats.append({"name": name, "loc": [round(c.x + side.x, 3), round(c.y + side.y, 3), round(z, 3)],
                          "yaw": round(yaw, 4), "object": o.name})
    return seats


def surface_markers(sc3d, objs, coll):
    surfs = []
    for o in mesh_objs(objs):
        if o.get("role") in STRUCTURAL or not (NAME_SURF.search(o.name) or o.get("role") == "surface"):
            continue
        if o.get("role") not in {"surface"} and (NAME_SEAT.search(o.name) or re.search(r"lamp|light", o.name, re.I)):
            continue
        lo, hi = world_bbox([o])
        h = sc3d.ray(Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z + 0.3)), (0, 0, -1), hi.z + 1)
        if h and h["obj"] != o.name:  # something sits on it (lamp, monitor): use its own top
            h = {"loc": Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z)), "normal": Vector((0, 0, 1)), "obj": o.name}
        if not h or h["normal"].z < 0.8 or h["loc"].z < 0.3:
            continue
        name = f"SURF_{len(surfs) + 1:02d}"
        add_marker(name, h["loc"], 0, coll, props={"parent_obj": o.name})
        surfs.append({"name": name, "z": round(h["loc"].z, 3), "object": o.name,
                      "bounds": [round(lo.x, 3), round(lo.y, 3), round(hi.x, 3), round(hi.y, 3)]})
    return surfs


def zfight_offsets(objs):
    """Lift flat ground-layer pieces (roads, sidewalks, rugs) by +0.01 m per stacked layer."""
    flats = []
    for o in mesh_objs(objs):
        lo, hi = world_bbox([o])
        if (hi.z - lo.z) < 0.03 and lo.z < 0.3:
            flats.append((o, lo, hi))
    lifted = 0
    for i, (o, lo, hi) in enumerate(flats):
        overlaps = 0
        for (p, plo, phi) in flats[:i]:
            if lo.x < phi.x and hi.x > plo.x and lo.y < phi.y and hi.y > plo.y and abs(lo.z - plo.z) < 0.011:
                overlaps += 1
        if overlaps:
            o.matrix_world = Matrix.Translation((0, 0, 0.01 * overlaps)) @ o.matrix_world
            lifted += 1
    return lifted


def process_set(job, objs):
    opts = job.get("options", {})
    interior = bool(opts.get("interior"))
    lo, hi = world_bbox(objs)
    lifted = zfight_offsets(objs)
    bpy.context.view_layer.update()
    sc3d = Scene3D(objs)
    mcoll = get_coll("MARKERS")
    ceiling = None
    if interior:
        ceilings = [o for o in mesh_objs(objs) if o.get("role") == "ceiling"]
        if ceilings:
            ceiling = min(world_bbox([c])[0].z for c in ceilings)
    spacing = float(opts.get("loc_spacing", 1.0))
    grid, nx, ny = sample_floor(sc3d, lo, hi, spacing, ceiling=ceiling,
                                clearance=float(opts.get("clearance", 0.8)))
    open_pts = [p for ok, p in grid.values() if ok]
    locs = farthest_point_sample(open_pts, int(opts.get("max_locs", 16)))
    loc_list = []
    for i, p in enumerate(locs):
        name = f"LOC_{i + 1:02d}"
        add_marker(name, p, 0, mcoll)
        loc_list.append({"name": name, "loc": [round(p.x, 3), round(p.y, 3), round(p.z, 3)]})
    lanes = []
    if not interior:
        for i, (length, a, b, axis, _) in enumerate(find_lanes(grid, nx, ny, spacing)):
            name = f"LANE_{i + 1:02d}"
            e = add_marker(name, a, 0, mcoll, props={"end": [b.x, b.y, b.z], "length": length})
            lanes.append({"name": name, "start": [round(a.x, 3), round(a.y, 3), round(a.z, 3)],
                          "end": [round(b.x, 3), round(b.y, 3), round(b.z, 3)], "length": round(length, 2)})
    seats = seat_markers(sc3d, objs, mcoll)
    surfs = surface_markers(sc3d, objs, mcoll)
    cutaways = classify_cutaways(objs, lo, hi, interior)
    # Interiors: compute camera anchors with cutaway walls removed (they get hidden per shot).
    if interior and any(cutaways.values()):
        hidden = set(n for v in cutaways.values() for n in v)
        sc3d_cam = Scene3D([o for o in objs if o.name not in hidden])
    else:
        sc3d_cam = sc3d
    cams = []
    for l in loc_list[:3]:
        p = Vector(l["loc"])
        for a, cam in camera_anchors(sc3d_cam, p, n=6 if len(loc_list) < 2 else 2):
            name = f"CAM_{len(cams) + 1:02d}"
            f = (Vector((p.x, p.y, p.z + 1.4)) - cam)
            yaw = math.atan2(f.y, f.x)
            add_marker(name, cam, yaw, mcoll, props={"target": l["name"]})
            cams.append({"name": name, "loc": [round(cam.x, 3), round(cam.y, 3), round(cam.z, 3)],
                         "target": l["name"], "azimuth_deg": round(math.degrees(a), 1)})
        if len(cams) >= 6:
            break
    occ = tag_occluders(objs)
    return {
        "bounds": {"min": [round(v, 3) for v in lo], "max": [round(v, 3) for v in hi]},
        "interior": interior,
        "markers": {"LOC": loc_list, "SEAT": seats, "SURF": surfs, "LANE": lanes, "CAM": cams},
        "cutaway": cutaways,
        "occluders": occ,
        "zfight_lifted": lifted,
        "open_floor_points": len(open_pts),
    }

# ---------------------------------------------------------------------------- characters

BONE_PATTERNS = {
    "hips":   [r"hips?$", r"pelvis", r"^root$", r"hip", r"torso_?root"],
    "spine":  [r"spine$", r"spine_?0?1", r"chest", r"torso", r"body", r"spine"],
    "neck":   [r"neck"],
    "head":   [r"head$", r"head"],
    "arm_L":  [r"(upper_?)?arm[._ ]?l(eft)?$", r"l(eft)?[._ ]?(upper_?)?arm", r"shoulder[._ ]?l", r"arm.*left", r"left.*arm"],
    "arm_R":  [r"(upper_?)?arm[._ ]?r(ight)?$", r"r(ight)?[._ ]?(upper_?)?arm", r"shoulder[._ ]?r", r"arm.*right", r"right.*arm"],
    "hand_L": [r"hand[._ ]?l(eft)?$", r"l(eft)?[._ ]?hand", r"left.*hand", r"wrist[._ ]?l"],
    "hand_R": [r"hand[._ ]?r(ight)?$", r"r(ight)?[._ ]?hand", r"right.*hand", r"wrist[._ ]?r"],
    "leg_L":  [r"(upper_?)?leg[._ ]?l(eft)?$", r"thigh[._ ]?l", r"l(eft)?[._ ]?(upper_?)?leg", r"l(eft)?[._ ]?thigh", r"leg.*left", r"left.*(leg|thigh)", r"upleg.*l"],
    "leg_R":  [r"(upper_?)?leg[._ ]?r(ight)?$", r"thigh[._ ]?r", r"r(ight)?[._ ]?(upper_?)?leg", r"r(ight)?[._ ]?thigh", r"leg.*right", r"right.*(leg|thigh)", r"upleg.*r"],
    "foot_L": [r"foot[._ ]?l", r"l(eft)?[._ ]?foot", r"left.*foot", r"ankle[._ ]?l"],
    "foot_R": [r"foot[._ ]?r", r"r(ight)?[._ ]?foot", r"right.*foot", r"ankle[._ ]?r"],
}


def _clean(n):
    n = re.sub(r"^(mixamorig|armature|rig|def|bip0?1|character)[:_ .-]*", "", n, flags=re.I)
    return n.strip().lower()


def map_bones(arm):
    names = [b.name for b in arm.data.bones]
    used = set()
    mapping = {}
    for key, pats in BONE_PATTERNS.items():
        for pat in pats:
            rx = re.compile(pat, re.I)
            cand = [n for n in names if n not in used and rx.search(_clean(n))]
            # exclude lower-arm/forearm/lower-leg/hand/foot when looking for upper limbs
            if key.startswith(("arm", "leg")):
                cand = [n for n in cand if not re.search(r"fore|lower|low|hand|foot|shin|calf|toe|finger|twist", _clean(n))]
            if key in {"head"}:
                cand = [n for n in cand if not re.search(r"end|top|nub|tip", _clean(n))] or cand
            if cand:
                # prefer the bone closest to the root (shortest chain)
                cand.sort(key=lambda n: (len(arm.data.bones[n].parent_recursive), len(n)))
                mapping[key] = cand[0]
                used.add(cand[0])
                break
    # Fallback for L/R by position when names gave nothing
    for side_key, sign in (("arm_L", 1), ("arm_R", -1), ("leg_L", 1), ("leg_R", -1)):
        if side_key in mapping:
            continue
        kind = side_key.split("_")[0]
        cands = []
        for b in arm.data.bones:
            if b.name in used:
                continue
            h = arm.matrix_world @ b.head_local
            if kind == "arm" and h.z > 0.55 * arm_height(arm) and abs(h.x) > 0.08:
                cands.append((sign * h.x, b.name))
            if kind == "leg" and h.z < 0.55 * arm_height(arm) and abs(h.x) > 0.04:
                cands.append((sign * h.x, b.name))
        # glTF characters face -Y in Blender, so character-left is world +X
        cands = [c for c in cands if c[0] > 0]
        if cands:
            cands.sort(key=lambda c: len(arm.data.bones[c[1]].parent_recursive))
            mapping[side_key] = cands[0][1]
            used.add(cands[0][1])
    return mapping


def arm_height(arm):
    zs = [(arm.matrix_world @ b.tail_local).z for b in arm.data.bones] + [(arm.matrix_world @ b.head_local).z for b in arm.data.bones]
    return max(zs) - min(zs) if zs else 1.0


def head_info(arm, head_bone, meshes):
    """Front face center + size of the head, measured from vertices weighted to the head bone."""
    hb = arm.data.bones[head_bone]
    hm = arm.matrix_world @ hb.matrix_local
    pts = []
    for m in meshes:
        vg = m.vertex_groups.get(head_bone)
        mw = m.matrix_world
        if vg is not None:
            gi = vg.index
            for v in m.data.vertices:
                for g in v.groups:
                    if g.group == gi and g.weight > 0.5:
                        pts.append(mw @ v.co)
                        break
        elif m.parent == arm and m.parent_type == "BONE" and m.parent_bone == head_bone:
            pts.extend(mw @ v.co for v in m.data.vertices)
    if not pts:
        # head = top 22% of all mesh vertices
        allp = [m.matrix_world @ v.co for m in meshes for v in m.data.vertices]
        zmax = max(p.z for p in allp)
        zmin = min(p.z for p in allp)
        pts = [p for p in allp if p.z > zmax - 0.22 * (zmax - zmin)]
    lo = Vector(map(min, *[tuple(p) for p in pts])) if len(pts) > 1 else pts[0]
    hi = Vector(map(max, *[tuple(p) for p in pts])) if len(pts) > 1 else pts[0]
    return lo, hi, hm


def build_face_material(name, atlas_path, grid, alpha_clip=True):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = "FaceMapping"
    mp.vector_type = "POINT"
    mp.inputs["Scale"].default_value = (1.0 / grid[0], 1.0 / grid[1], 1)
    img = bpy.data.images.load(atlas_path, check_existing=True)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Closest" if max(img.size) <= 512 else "Linear"
    tex.extension = "CLIP"
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.inputs["Strength"].default_value = 1.0
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], emis.inputs["Color"])
    nt.links.new(tex.outputs["Alpha"], mix.inputs["Fac"])
    nt.links.new(transp.outputs[0], mix.inputs[1])
    nt.links.new(emis.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "NONE"
    # Cell (0,0) = top-left. Mapping location selects a cell: x=col/cols, y=(rows-1-row)/rows
    set_face_cell(mat, 0, grid)
    return mat


def set_face_cell(mat, index, grid):
    cols, rows = grid
    col, row = index % cols, index // cols
    mp = mat.node_tree.nodes["FaceMapping"]
    # UV' = UV*scale + loc. We want UV in [0,1] -> cell rect. With scale=1/cols, loc=col/cols.
    mp.inputs["Location"].default_value = (col / cols, (rows - 1 - row) / rows, 0)


def add_face_planes(arm, mapping, meshes, opts, prefix):
    head_bone = mapping.get("head")
    if not head_bone:
        return None
    lo, hi, hm = head_info(arm, head_bone, meshes)
    size = hi - lo
    # front of the character is -Y (glTF convention after import)
    front_y = lo.y - 0.004
    cx = (lo.x + hi.x) / 2
    cz = lo.z + size.z * 0.47
    w = size.x * 0.96
    res = {}
    specs = [
        ("eyes", opts.get("face_atlas"), opts.get("face_atlas_grid", [3, 2]), cz + size.z * 0.10, w, w * 0.5),
        ("mouth", opts.get("mouth_atlas"), opts.get("mouth_atlas_grid", [2, 2]), cz - size.z * 0.20, w * 0.56, w * 0.28),
    ]
    for part, atlas, grid, z, pw, ph in specs:
        if not atlas or not os.path.exists(atlas):
            continue
        me = bpy.data.meshes.new(f"{prefix}_{part}_plane")
        bm = bmesh.new()
        verts = [bm.verts.new((cx - pw / 2, front_y, z - ph / 2)), bm.verts.new((cx + pw / 2, front_y, z - ph / 2)),
                 bm.verts.new((cx + pw / 2, front_y, z + ph / 2)), bm.verts.new((cx - pw / 2, front_y, z + ph / 2))]
        f = bm.faces.new(verts)
        uv = bm.loops.layers.uv.new("UVMap")
        for loop, co in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
            loop[uv].uv = co
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(f"{prefix}_FACE_{part}", me)
        bpy.context.scene.collection.objects.link(ob)
        mat = build_face_material(f"{prefix}_face_{part}", atlas, grid)
        ob.data.materials.append(mat)
        # parent to head bone, keep world placement
        mw = ob.matrix_world.copy()
        ob.parent = arm
        ob.parent_type = "BONE"
        ob.parent_bone = head_bone
        bpy.context.view_layer.update()
        ob.matrix_world = mw
        ob["face_part"] = part
        if hasattr(ob, "visible_shadow"):
            ob.visible_shadow = False
        res[part] = {"object": ob.name, "material": mat.name, "grid": list(grid),
                     "node": "FaceMapping", "socket": "Location"}
    return res


def list_actions():
    acts = []
    for a in bpy.data.actions:
        fr = a.frame_range
        acts.append({"name": a.name, "frames": [round(fr[0], 2), round(fr[1], 2)]})
    return acts


# --- R6-style node rigs (rigid parts animated by object transforms) -> real armature

R6_PARTS = {  # part-object name pattern -> (bone name, parent bone, points_down, bone_map key)
    r"^root$":             ("root",  None,    False, "hips"),
    r"^torso$|^body$":     ("spine", "root",  False, "spine"),
    r"^head$":             ("head",  "spine", False, "head"),
    r"^arm[-_ ]?left$":    ("arm.L", "spine", True,  "arm_L"),
    r"^arm[-_ ]?right$":   ("arm.R", "spine", True,  "arm_R"),
    r"^leg[-_ ]?left$":    ("leg.L", "root",  True,  "leg_L"),
    r"^leg[-_ ]?right$":   ("leg.R", "root",  True,  "leg_R"),
}


def find_r6_parts(objs):
    parts = {}
    for o in objs:
        base = re.sub(r"\.\d+$", "", o.name).lower()
        for pat, spec in R6_PARTS.items():
            if re.search(pat, base):
                parts[spec[0]] = (o, spec)
    return parts if {"spine", "head", "arm.L", "arm.R", "leg.L", "leg.R"} <= set(parts) else None


def _assign_action(obj, action):
    ad = obj.animation_data or obj.animation_data_create()
    ad.action = action
    if hasattr(ad, "action_slot") and hasattr(action, "slots"):
        ident = "OB" + obj.name
        slot = next((s for s in action.slots if s.identifier == ident), None)
        ad.action_slot = slot
        return slot is not None
    return True


def convert_node_rig(objs, top, scale_factor, ground_offset):
    """Turn a rigid-part rig into an Armature with bone-parented parts and baked actions."""
    parts = find_r6_parts(objs)
    if not parts:
        return None
    sc = bpy.context.scene
    # 1) Normalize scale/position on the top transform so animation translations scale too.
    top.matrix_world = Matrix.Translation(ground_offset) @ Matrix.Scale(scale_factor, 4) @ top.matrix_world
    bpy.context.view_layer.update()
    anim_objs = [o for o in objs if o.animation_data]
    src_actions = [a for a in bpy.data.actions]
    # rest pose = no action
    # rest pose = the pack's "static" clip if present (T-pose), else current values
    static = next((a for a in src_actions if a.name.lower() in {"static", "t-pose", "tpose", "rest"}), None)
    for o in anim_objs:
        if static:
            _assign_action(o, static)
        else:
            o.animation_data.action = None
    sc.frame_set(0)
    bpy.context.view_layer.update()
    rest = {b: o.matrix_world.copy() for b, (o, _) in parts.items()}
    rest_basis = {o.name: o.matrix_basis.copy() for o in anim_objs}
    # 2) Sample every action (world matrices of each part per frame).
    #    Nodes a clip does not animate must sit at their rest transform; otherwise they keep the
    #    previous clip's last pose (e.g. the root stayed lying down after "die").
    samples = {}
    for act in src_actions:
        f0, f1 = int(math.floor(act.frame_range[0])), int(math.ceil(act.frame_range[1]))
        for o in anim_objs:
            if not _assign_action(o, act):
                o.animation_data.action = None
                o.matrix_basis = rest_basis[o.name]
        frames = {}
        for f in range(f0, f1 + 1):
            sc.frame_set(f)
            bpy.context.view_layer.update()
            frames[f] = {b: o.matrix_world.copy() for b, (o, _) in parts.items()}
        samples[act.name] = (f0, f1, frames)
    for o in anim_objs:
        o.animation_data.action = None
    sc.frame_set(0)
    bpy.context.view_layer.update()
    # 3) Free the part meshes from the empty hierarchy, bake scale into mesh data.
    for o in anim_objs:  # stop evaluating clips; parts would keep the last sampled pose
        o.animation_data_clear()
    for b, (o, _) in parts.items():
        o.parent = None
        o.matrix_world = rest[b]  # explicit rest pose
    bpy.context.view_layer.update()
    meshes = [o for b, (o, _) in parts.items() if o.type == "MESH"]
    apply_all_transforms(meshes)
    # 4) Build the armature at the rest pivots.
    arm_data = bpy.data.armatures.new("RIG")
    arm = bpy.data.objects.new("RIG", arm_data)
    sc.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones
    part_h = {}
    for b, (o, spec) in parts.items():
        lo, hi = world_bbox([o]) if o.type == "MESH" else (rest[b].translation, rest[b].translation)
        part_h[b] = max(hi.z - lo.z, 0.1)
    order = ["root", "spine", "head", "arm.L", "arm.R", "leg.L", "leg.R"]
    for b in order:
        if b not in parts:
            continue
        o, (bn, parent, down, key) = parts[b]
        piv = rest[b].translation
        e = eb.new(bn)
        e.head = piv
        L = (part_h[b] * 0.9) if b != "root" else 0.25
        e.tail = piv + Vector((0, 0, -L if down else L))
        e.roll = 0.0
        if parent and parent in eb:
            e.parent = eb[parent]
            e.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    # 5) Parent meshes rigidly to their bones.
    for b, (o, _) in parts.items():
        if o.type != "MESH":
            continue
        mw = o.matrix_world.copy()
        o.parent = arm
        o.parent_type = "BONE"
        o.parent_bone = b
        bpy.context.view_layer.update()
        o.matrix_world = mw
    # 6) Bake actions onto bones: bone_pose = D(t) @ B_rest, D(t) = M(t) @ M_rest^-1
    brest = {b.name: (arm.matrix_world @ b.matrix_local).copy() for b in arm_data.bones}
    new_actions = []
    for name, (f0, f1, frames) in samples.items():
        act = bpy.data.actions.new(name + "__rig")
        act.use_fake_user = True
        ad = arm.animation_data or arm.animation_data_create()
        ad.action = act
        for f, mats in frames.items():
            for b in order:
                if b not in parts or b not in arm.pose.bones:
                    continue
                D = mats[b] @ rest[b].inverted()
                target = D @ brest[b]
                pb = arm.pose.bones[b]
                pb.rotation_mode = "QUATERNION"
                pb.matrix = arm.matrix_world.inverted() @ target
                bpy.context.view_layer.update()
                for path in ("location", "rotation_quaternion"):
                    pb.keyframe_insert(path, frame=f)
        new_actions.append(act)
    ad = arm.animation_data
    ad.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    # 7) Clean up: original actions and empties.
    for a in src_actions:
        bpy.data.actions.remove(a)
    for a in new_actions:
        a.name = a.name.replace("__rig", "")
    for o in list(bpy.data.objects):
        if o.type == "EMPTY":
            bpy.data.objects.remove(o)
    bpy.context.view_layer.update()
    bone_map = {spec[3]: spec[0] for b, (o, spec) in parts.items()}
    return arm, bone_map


def clean_painted_face(head_obj, out_dir):
    """Erase painted eyes/brows/mouth/beard from the head's front-face texture region."""
    import numpy as np
    me = head_obj.data
    uvl = me.uv_layers.active
    if not uvl or not me.materials:
        log("face cleanup: no UVs/materials on", head_obj.name)
        return None
    rot = head_obj.matrix_world.to_3x3().normalized()
    front = [p for p in me.polygons if (rot @ p.normal).y < -0.9]
    if not front:
        log("face cleanup: no -Y facing polygons on", head_obj.name)
        return None
    us = [uvl.data[l].uv.x for p in front for l in p.loop_indices]
    vs = [uvl.data[l].uv.y for p in front for l in p.loop_indices]
    mat = me.materials[0]
    tex = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None) if mat and mat.use_nodes else None
    if not tex:
        log("face cleanup: no image texture in", mat.name if mat else None)
        return None
    img = tex.image
    W, H = img.size
    px = np.empty(W * H * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, 4)
    u0, u1 = min(us) % 1.0, max(us) % 1.0 or 1.0
    vmin, vmax = min(vs), max(vs)
    v0 = vmin - math.floor(vmin)
    v1 = v0 + (vmax - vmin)
    x0, x1 = int(round(u0 * W)), int(round(u1 * W))
    y0, y1 = int(round(v0 * H)), int(round(v1 * H))   # rows bottom-up, like v
    reg = px[y0:y1, x0:x1, :3]
    h, w = reg.shape[:2]
    # skin = median of the cheek bands (sides, 35-60% down from the top)
    top = lambda f: int(h * (1 - f))  # convert "fraction from top" to row index
    band = np.concatenate([reg[top(0.60):top(0.35), : max(2, w // 7)].reshape(-1, 3),
                           reg[top(0.60):top(0.35), w - max(2, w // 7):].reshape(-1, 3)])
    # most frequent quantized color in the band
    q = (band * 32).astype(int)
    keys, counts = np.unique(q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2], return_counts=True)
    k = keys[np.argmax(counts)]
    sel = (q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2]) == k
    skin = np.median(band[sel], axis=0)
    hair = np.median(reg[top(0.06):, :].reshape(-1, 3), axis=0)
    yy, xx = np.mgrid[0:h, 0:w]
    from_top = 1.0 - (yy + 0.5) / h
    fx = (xx + 0.5) / w
    d_skin = np.linalg.norm(reg - skin, axis=2)
    d_hair = np.linalg.norm(reg - hair, axis=2)
    zone = (from_top > 0.22) & (fx > 0.05) & (fx < 0.95)
    keep_hair = (d_hair < 0.08) & (from_top < 0.34)
    erase = zone & (d_skin > 0.06) & ~keep_hair
    reg[erase] = skin
    px[y0:y1, x0:x1, :3] = reg
    new = bpy.data.images.new(img.name + "_noface", W, H, alpha=True)
    new.pixels.foreach_set(px.reshape(-1))
    path = os.path.join(out_dir, f"{head_obj.name}_{img.name}_noface.png")
    new.filepath_raw = path
    new.file_format = "PNG"
    new.save()
    new.pack()
    # every material using the old image now uses the cleaned copy
    for m in bpy.data.materials:
        if m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image == img:
                    n.image = new
    return {"skin": [round(float(c), 4) for c in skin], "erased_px": int(erase.sum()), "region_px": [x0, y0, x1, y1]}


EYE_CAMS = [  # (yaw deg, pitch deg, distance m) around the head: front, 3/4 both sides, player-cam heights, close-up
    (yaw, pitch, dist) for yaw in (0, 38, -38) for pitch in (0, 12, 22) for dist in (3.0,)] + [(0, 3, 0.9), (38, 3, 0.9), (-38, 3, 0.9)]


def _world_bvh(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    eo = ob.evaluated_get(dg)
    me = eo.to_mesh()
    mw = ob.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    eo.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys) if polys else None


def eye_sightlines(arm, stud, accessories):
    """Rays from every EYE_CAMS camera to each eye sample point; returns {object name: [blocked ray labels]}."""
    bpy.context.view_layer.update()
    head_c = arm.matrix_world @ Vector((0, 0, 4.5 * stud))
    trees = {o.name: _world_bvh(o) for o in accessories}
    blocked = {}
    for label, p in r6_avatar.eye_targets(stud):
        tgt = arm.matrix_world @ p
        for yaw, pitch, dist in EYE_CAMS:
            y, pt = math.radians(yaw), math.radians(pitch)
            cam = head_c + Vector((math.sin(y) * math.cos(pt), -math.cos(y) * math.cos(pt), math.sin(pt))) * dist
            d = tgt - cam
            L = d.length
            # the far eye in a 3/4 view may turn away from the lens; only test points that face the camera
            nrm = Vector((tgt.x - head_c.x, tgt.y - head_c.y, 0)).normalized()
            if nrm.dot(-d.normalized()) < 0.15:
                continue
            for name, tree in trees.items():
                if tree is None:
                    continue
                hit = tree.ray_cast(cam, d.normalized(), L - 1e-3)
                if hit[0] is not None:
                    blocked.setdefault(name, []).append(f"{label}@yaw{yaw}/pitch{pitch}/d{dist}")
    return blocked


def ensure_eye_clearance(arm, stud, step=0.03, max_raise=0.36):
    """Automated check after parenting hats/hair: both eyes must be visible from the front, 3/4 and
    close-up cameras (glasses excluded: their open frames sit around the eyes). Blocking hat/hair
    groups are raised along the head bone until clear; fails the build if they cannot be cleared."""
    acc = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.get("accessory") in ("hat", "hair")]
    first = eye_sightlines(arm, stud, acc)
    raised = {}
    blocked = first
    while blocked:
        kinds = {bpy.data.objects[n]["accessory"] for n in blocked}
        if any(raised.get(k, 0.0) + step > max_raise + 1e-9 for k in kinds):
            break
        for k in kinds:
            for o in acc:
                if o.get("accessory") == k:
                    o.matrix_world = Matrix.Translation((0, 0, step * stud)) @ o.matrix_world
            raised[k] = round(raised.get(k, 0.0) + step, 3)
        blocked = eye_sightlines(arm, stud, acc)
    res = {"ok": not blocked, "rays_per_eye_point": len(EYE_CAMS), "initially_blocked": sorted(first),
           "raised_studs": raised, "still_blocked": {k: v[:4] for k, v in blocked.items()}}
    log("eye clearance:", res)
    if blocked:
        raise RuntimeError(f"eyes still covered after raising accessories: {res['still_blocked']}")
    return res


def process_r6_character(job, arm):
    """Authentic R6 avatar on the converted rig: procedural body, template clothes, head decal, 3D accessories."""
    opts = job.get("options", {})
    stud = float(opts.get("stud", 1 / 3))
    arm.name = job["name"] + "_RIG"
    faces = {"eyes": opts.get("face_atlas"), "eyes_f": opts.get("face_atlas_f"),
             "eyes_grid": opts.get("face_atlas_grid", [3, 2]),
             "mouth": opts.get("mouth_atlas"), "mouth_grid": opts.get("mouth_atlas_grid", [2, 2])}
    old_h = float(opts.get("target_height", 1.7))
    res = r6_avatar.build(arm, opts["r6"], stud, job["name"], faces, opts.get("outfits") or {}, old_h)
    bpy.context.view_layer.update()
    eye_check = ensure_eye_clearance(arm, stud)
    mapping = job.get("_bone_map") or map_bones(arm)
    arm["bone_map"] = json.dumps(mapping)
    arm["r6"] = True
    arm.show_in_front = False
    arm.hide_render = True
    out = {
        "armature": arm.name,
        "meshes": res["meshes"],
        "accessories": res["accessories"],
        "attachments": res["attachments"],
        "bone_map": mapping,
        "bone_count": len(arm.data.bones),
        "height": res["body_height"],
        "actions": list_actions(),
        "face": res["face"],
        "rig_type": "r6",
        "eye_clearance": eye_check,
        "body": res.get("body", "r6"),
        "joints": res.get("joints", []),
        "r6": {"stud": stud, "proportions_studs": res["proportions_studs"],
               "root_motion_scale": res["root_motion_scale"], "spec": opts["r6"]},
        "forward": "-Y",
        "fps": bpy.context.scene.render.fps,
    }
    return out


def process_character(job, objs):
    opts = job.get("options", {})
    arms = [o for o in objs if o.type == "ARMATURE"]
    face_clean = None
    if not arms and job.get("_converted_rig"):
        arms = [bpy.data.objects[job["_converted_rig"]]]
    if opts.get("r6"):
        if not arms:
            raise RuntimeError("R6 build needs an armature with clips (converted Blocky rig)")
        return process_r6_character(job, max(arms, key=lambda a: len(a.data.bones)))
    if opts.get("clean_face", True):
        head = next((o for o in bpy.context.scene.objects if o.type == "MESH" and re.sub(r"\.\d+$", "", o.name).lower() == "head"), None)
        log("face cleanup head object:", head.name if head else None)
        if head:
            face_clean = clean_painted_face(head, os.path.dirname(job["output_blend"]))
    if not arms:
        raise RuntimeError("character has no armature")
    arm = max(arms, key=lambda a: len(a.data.bones))
    arm.name = job["name"] + "_RIG"
    if job.get("_converted_rig"):
        job["_converted_rig"] = arm.name
    meshes = [o for o in mesh_objs([o for o in objs if alive(o)])]
    for m in meshes:
        if not m.name.startswith(job["name"]):
            m.name = f"{job['name']}_{m.name}"
    # rest pose for measuring
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    mapping = job.get("_bone_map") or map_bones(arm)
    lo, hi = world_bbox(meshes)
    face = add_face_planes(arm, mapping, meshes, opts, job["name"])
    arm["bone_map"] = json.dumps(mapping)
    return {
        "armature": arm.name,
        "meshes": [m.name for m in meshes],
        "bone_map": mapping,
        "bone_count": len(arm.data.bones),
        "height": round(hi.z - lo.z, 3),
        "actions": list_actions(),
        "face": face,
        "painted_face_cleanup": face_clean,
        "rig_type": job.get("_rig_type", "armature"),
        "forward": "-Y",
        "fps": bpy.context.scene.render.fps,
    }

# ---------------------------------------------------------------------------- thumbnails

PREVIEW = {"hdri": None}


def render_set_camera_preview(path, manifest, objs, width=540, height=960):
    """9:16 eye-level still from the first auto-placed CAM marker (validates the anchors)."""
    cams = manifest.get("markers", {}).get("CAM", [])
    locs = {l["name"]: l for l in manifest.get("markers", {}).get("LOC", [])}
    if not cams:
        return None
    cm = cams[0]
    tgt = Vector(locs[cm["target"]]["loc"]) + Vector((0, 0, 1.3))
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = width, height
    world = bpy.data.worlds.new("_preview_world")
    sc_world_prev = sc.world
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    hdri = PREVIEW.get("hdri")
    if hdri and os.path.exists(hdri):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(hdri, check_existing=True)
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 1.0
    else:
        bg.inputs["Color"].default_value = (0.62, 0.72, 0.86, 1)
    temp = []
    sun = bpy.data.lights.new("_prev_sun", "SUN")
    sun.energy = 2.5
    sun.angle = math.radians(3)
    so = bpy.data.objects.new("_prev_sun", sun)
    so.rotation_euler = (math.radians(48), 0, math.radians(35))
    sc.collection.objects.link(so)
    temp.append(so)
    hidden = []
    for o in objs:  # hide cutaway walls the camera would look through
        if alive(o) and o.get("cutaway"):
            cpos = Vector(cm["loc"])
            olo, ohi = world_bbox([o])
            if (o["cutaway"] == "Ceiling" and cpos.z > olo.z) or (o["cutaway"] != "Ceiling" and olo.x - 0.5 <= cpos.x <= ohi.x + 0.5 and olo.y - 0.5 <= cpos.y <= ohi.y + 0.5) \
                    or _segment_hits_box(cpos, tgt, olo, ohi):
                hidden.append(o)
                o.hide_render = True
    cam_d = bpy.data.cameras.new("_prev_cam")
    cam_d.lens = 24
    cam_d.clip_start = 0.05
    cam_d.clip_end = 400
    co = bpy.data.objects.new("_prev_cam", cam_d)
    sc.collection.objects.link(co)
    temp.append(co)
    co.location = Vector(cm["loc"])
    co.rotation_euler = (tgt - co.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = co
    sc.render.filepath = str(path)
    try:
        bpy.ops.render.render(write_still=True)
    except Exception as e:
        log("camera preview failed:", e)
    for o in hidden:
        o.hide_render = False
    for o in temp:
        data = o.data
        bpy.data.objects.remove(o)
        if isinstance(data, bpy.types.Camera):
            bpy.data.cameras.remove(data)
        elif isinstance(data, bpy.types.Light):
            bpy.data.lights.remove(data)
    sc.world = sc_world_prev
    bpy.data.worlds.remove(world)
    return os.path.basename(path)


def _segment_hits_box(a, b, lo, hi):
    for i in range(21):
        p = a.lerp(b, i / 20)
        if lo.x <= p.x <= hi.x and lo.y <= p.y <= hi.y and lo.z <= p.z <= hi.z:
            return True
    return False


def render_thumbnail(path, objs, kind, size=512):
    sc = bpy.context.scene
    sc.render.engine = eevee_id()
    sc.render.resolution_x = size
    sc.render.resolution_y = size
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    try:
        sc.view_settings.view_transform = "Standard"  # matches config render.color (Roblox sRGB look)
        sc.view_settings.look = "None"
    except Exception:
        pass
    if hasattr(sc, "eevee"):
        ev = sc.eevee
        if hasattr(ev, "taa_render_samples"):
            ev.taa_render_samples = 16
    world = sc.world or bpy.data.worlds.new("ThumbWorld")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.62, 0.72, 0.86, 1)
        bg.inputs["Strength"].default_value = 0.9
    temp = []
    sun = bpy.data.lights.new("_thumb_sun", "SUN")
    sun.energy = 3.0
    so = bpy.data.objects.new("_thumb_sun", sun)
    so.rotation_euler = (math.radians(50), 0, math.radians(35))
    sc.collection.objects.link(so)
    temp.append(so)
    lo, hi = world_bbox([o for o in objs if not o.name.startswith("_thumb") and o.visible_get()])
    hidden_cut = []
    if kind == "set":
        for o in objs:
            if o.get("cutaway") in {"Ceiling", "South", "West"}:
                hidden_cut.append(o)
                o.hide_render = True
        lo, hi = world_bbox([o for o in objs if not o.hide_render])
    c = (lo + hi) / 2
    radius = max((hi - lo).length / 2, 0.1)
    cam_d = bpy.data.cameras.new("_thumb_cam")
    cam_d.lens = 50
    co = bpy.data.objects.new("_thumb_cam", cam_d)
    sc.collection.objects.link(co)
    temp.append(co)
    if kind == "set":
        dirv = Vector((-0.55, -0.75, 0.62)).normalized()
        dist = radius / math.tan(math.radians(36) / 2) * 0.85
    else:
        dirv = Vector((0.45, -1.0, 0.35)).normalized()
        dist = radius / math.tan(math.radians(36) / 2) * 1.05
    co.location = c + dirv * dist
    co.rotation_euler = (c - co.location).to_track_quat("-Z", "Y").to_euler()
    cam_d.clip_end = dist * 4 + 50
    sc.camera = co
    sc.render.filepath = str(path)
    sc.render.image_settings.file_format = "PNG"
    try:
        bpy.ops.render.render(write_still=True)
    except Exception as e:
        log("thumbnail render failed:", e)
    for o in hidden_cut:
        o.hide_render = False
    for o in temp:
        data = o.data
        bpy.data.objects.remove(o)
        if isinstance(data, bpy.types.Camera):
            bpy.data.cameras.remove(data)
        elif isinstance(data, bpy.types.Light):
            bpy.data.lights.remove(data)

# ---------------------------------------------------------------------------- variants

def make_variant(base_job, base_manifest, variant, out_blend, out_json, thumb):
    """Re-tint the current (already prepped) character and save as a separate .blend."""
    for m in bpy.data.materials:
        if m.name.endswith(("_face_eyes", "_face_mouth")):
            continue
        tint_material_tree(m, variant.get("tint"), variant.get("hue_shift", 0.0),
                           variant.get("saturation", 1.0), variant.get("value", 1.0))
    objs = list(bpy.context.scene.objects)
    if variant.get("hat"):
        arm = bpy.data.objects.get(base_manifest["armature"])
        hb = base_manifest["bone_map"].get("head")
        new = import_file(variant["hat"])
        drop_junk()
        apply_all_transforms(new)
        mlo, mhi = world_bbox([o for o in objs if o.type == "MESH" and not o.name.endswith(("FACE_eyes", "FACE_mouth"))])
        hlo, hhi = world_bbox(new)
        head_w = (mhi.x - mlo.x) * 0.9
        s = head_w / max(hhi.x - hlo.x, 1e-3)
        place_group(new, (0, 0, 0), 0, s)
        hlo, hhi = world_bbox(new)
        for r in roots_of(new):
            r.matrix_world = Matrix.Translation(Vector(((mlo.x + mhi.x) / 2 - (hlo.x + hhi.x) / 2,
                                                         (mlo.y + mhi.y) / 2 - (hlo.y + hhi.y) / 2,
                                                         mhi.z - hlo.z - 0.02))) @ r.matrix_world
        bpy.context.view_layer.update()
        if arm and hb:
            for r in roots_of(new):
                mw = r.matrix_world.copy()
                r.parent = arm
                r.parent_type = "BONE"
                r.parent_bone = hb
                bpy.context.view_layer.update()
                r.matrix_world = mw
    man = dict(base_manifest)
    man["name"] = variant["name"]
    man["variant_of"] = base_job["name"]
    man["variant"] = {k: v for k, v in variant.items() if k != "name"}
    finish(man, out_blend, out_json, thumb, "character", list(bpy.context.scene.objects))

# ---------------------------------------------------------------------------- save

def stats():
    tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for o in mesh_objs():
        eo = o.evaluated_get(dg)
        me = eo.to_mesh()
        tris += sum(len(p.vertices) - 2 for p in me.polygons)
        eo.to_mesh_clear()
    return {"objects": len(bpy.context.scene.objects), "meshes": len(mesh_objs()), "triangles": tris,
            "materials": len(bpy.data.materials), "images": len([i for i in bpy.data.images if i.source not in {"VIEWER", "GENERATED"}])}


def finish(manifest, out_blend, out_json, thumb, kind, objs):
    problems = fix_materials()
    if thumb:
        render_thumbnail(thumb, objs, kind)
        if kind == "set":
            manifest["preview"] = render_set_camera_preview(str(thumb).replace(".png", "_cam.png"), manifest, objs)
    missing = pack_and_verify()
    manifest["textures"] = {"missing": missing, "problems_before_pack": problems, "packed": len(bpy.data.images)}
    manifest["stats"] = stats()
    lo, hi = world_bbox(objs)
    manifest["dimensions"] = [round(v, 3) for v in (hi - lo)]
    manifest["blender_version"] = bpy.app.version_string
    manifest["blend"] = os.path.basename(out_blend)
    manifest["thumbnail"] = os.path.basename(thumb) if thumb else None
    for o in bpy.context.scene.objects:  # leave scene clean of selection state
        o.select_set(False)
    os.makedirs(os.path.dirname(out_blend), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True, copy=True)
    with open(out_json, "w") as fh:
        json.dump(manifest, fh, indent=2)
    log(f"saved {out_blend} (missing textures: {len(missing)})")
    print("PREP_RESULT " + json.dumps({"ok": not missing, "blend": str(out_blend), "json": str(out_json),
                                        "missing": missing}), flush=True)

# ---------------------------------------------------------------------------- main

def run(job):
    reset_scene()
    kind = job["kind"]
    opts = job.get("options", {})
    PREVIEW["hdri"] = opts.get("preview_hdri")
    bpy.context.scene.render.fps = int(opts.get("fps", 30))
    bpy.context.scene.render.fps_base = 1.0
    objs = []
    templates = {}
    for idx, item in enumerate(job["inputs"]):
        if kind == "set":
            key = (item["file"], json.dumps(item.get("flat_color")), item.get("only"))
            if key not in templates:
                tnew = import_file(item["file"])
                drop_junk()
                tnew = filter_objects([o for o in tnew if alive(o)], item.get("only"))
                apply_all_transforms(tnew)
                if item.get("flat_color"):
                    flat_color(tnew, item["flat_color"])
                tlo, thi = world_bbox(tnew)
                off = Vector((-(tlo.x + thi.x) / 2, -(tlo.y + thi.y) / 2, -tlo.z)) if item.get("center", True) else Vector()
                for o in tnew:
                    o.hide_render = True
                    o.hide_set(True)
                templates[key] = (tnew, off)
            tnew, off = templates[key]
            new = instance_group(tnew, item.get("location", (0, 0, 0)), item.get("rotation_z", 0.0),
                                 item.get("scale", 1.0), off, item.get("name") or f"p{idx:03d}")
        else:
            new = import_file(item["file"])
            drop_junk()
            new = filter_objects([o for o in new if alive(o)], item.get("only") or opts.get("only"))
            if kind != "character":
                apply_all_transforms(new)
            fc = item.get("flat_color") or opts.get("flat_color")
            if fc:
                flat_color(new, fc)
        for o in new:
            if item.get("role"):
                o["role"] = item["role"]
            o["source_file"] = os.path.basename(item["file"])
        objs.extend(new)
    for tnew, _ in templates.values():  # templates were only sources for the instances
        for o in tnew:
            if alive(o):
                bpy.data.objects.remove(o)
    objs = [o for o in objs if alive(o)]
    # Normalize scale
    lo, hi = world_bbox(objs)
    dims = hi - lo
    factor = 1.0
    if kind == "character":
        th = float(opts.get("target_height", 1.7))
        factor = th / max(dims.z, 1e-4)
    elif kind == "prop":
        if opts.get("target_max_dim"):
            factor = float(opts["target_max_dim"]) / max(max(dims), 1e-4)
        elif opts.get("target_height"):
            factor = float(opts["target_height"]) / max(dims.z, 1e-4)
    else:
        factor = float(opts.get("set_scale", 1.0))
    converted = None
    if kind == "character" and not any(o.type == "ARMATURE" for o in objs) and find_r6_parts(objs):
        tops = [o for o in roots_of(objs) if o.type == "EMPTY"]
        top = tops[0] if tops else roots_of(objs)[0]
        # offset computed after scaling: center xy and put feet on Z=0
        c = (lo + hi) / 2 * factor
        off = Vector((-c.x, -c.y, -lo.z * factor))
        converted = convert_node_rig(objs, top, factor, off)
        arm, bmap = converted
        job["_converted_rig"] = arm.name
        job["_bone_map"] = bmap
        job["_rig_type"] = "r6_converted"
        objs = list(bpy.context.scene.objects)
    elif kind == "set":
        pass  # sets keep their authored frame: walkable floor at Z=0, layout coordinates in meters
    else:
        scale_and_ground(objs, factor, center_xy=True)
        if kind == "character":
            apply_all_transforms(objs)
    bpy.context.view_layer.update()

    manifest = {
        "name": job["name"],
        "kind": kind,
        "meta": job.get("meta", {}),
        "scale_factor": round(factor, 5),
        "sources": [os.path.basename(i["file"]) for i in job["inputs"]],
    }
    if kind in ("prop", "set") and opts.get("smooth_plastic", True):
        rough = 0.32 if kind == "prop" else 0.5
        n = sum(r6_avatar.apply_smooth_plastic(m, roughness=rough, spec=0.5 if kind == "prop" else 0.4)
                for m in bpy.data.materials if m.users)
        manifest["smooth_plastic"] = {"materials": n, "roughness": rough}
    if kind == "set":
        manifest.update(process_set(job, objs))
    elif kind == "character":
        manifest.update(process_character(job, objs))
    else:
        manifest["origin"] = "bottom_center"
        manifest["grip"] = opts.get("grip", "center")
    objs = list(bpy.context.scene.objects)
    finish(manifest, job["output_blend"], job["output_json"], job.get("thumbnail"), kind, objs)

    if kind == "character":
        for v in opts.get("variants", []):
            bpy.ops.wm.open_mainfile(filepath=job["output_blend"])
            d = os.path.dirname(job["output_blend"])
            make_variant(job, manifest, v,
                         os.path.join(d, v["name"] + ".blend"),
                         os.path.join(d, v["name"] + ".json"),
                         os.path.join(d, v["name"] + ".png"))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--job" not in argv:
        print("usage: blender -b --python prep_blend.py -- --job job.json")
        sys.exit(2)
    job = json.loads(Path(argv[argv.index("--job") + 1]).read_text())
    try:
        run(job)
    except Exception:
        traceback.print_exc()
        print("PREP_RESULT " + json.dumps({"ok": False, "error": traceback.format_exc()[-800:]}), flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
