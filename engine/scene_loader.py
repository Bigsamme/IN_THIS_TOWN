"""Load prepped assets (characters, props, sets) into a Blender scene. Runs inside Blender.

Every asset is a self-contained .blend plus a JSON manifest written by tools/prep_blend.py.
Characters are appended (not linked) so every instance owns its own head material: face
expressions and mouth shapes are keyed per instance.

    import scene_loader as sl
    kid = sl.load_character("assets/characters/kid.json", location=(0, 0, 0), yaw_deg=0)
    sl.set_expression(kid, "shocked", frame=42)    # CONSTANT key -> switches exactly on frame 42
    sl.set_mouth(kid, "open_wide", frame=42)
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
FACES_JSON = ROOT / "assets" / "faces" / "faces.json"
_faces_meta = None


def faces_meta() -> dict:
    global _faces_meta
    if _faces_meta is None:
        _faces_meta = json.loads(FACES_JSON.read_text())
    return _faces_meta


@dataclass
class Asset:
    name: str
    kind: str
    manifest: dict
    root: bpy.types.Object                 # empty that carries the instance transform
    objects: list = field(default_factory=list)
    collection: bpy.types.Collection | None = None

    def obj(self, manifest_name: str):
        """Object of this instance by its name in the source .blend."""
        return self._map.get(manifest_name)


@dataclass
class Character(Asset):
    armature: bpy.types.Object | None = None
    head_material: bpy.types.Material | None = None

    @property
    def bone_map(self) -> dict:
        return self.manifest.get("bone_map", {})


def _read_manifest(path) -> dict:
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    m = json.loads(p.read_text())
    m["_dir"] = str(p.parent)
    return m


def _append_all(blend_path: str, coll: bpy.types.Collection) -> dict:
    """Append every object of a .blend into `coll`; returns {source name: new object}."""
    with bpy.data.libraries.load(blend_path, link=False) as (src, dst):
        names = [str(n) for n in src.objects]
        dst.objects = list(names)  # Blender replaces the list items with the loaded objects in place
        # clips are fake-user actions no object references: append the ones not loaded yet
        # (every R6 rig shares bone names, so one copy of each clip serves all characters)
        dst.actions = [str(a) for a in src.actions if str(a) not in bpy.data.actions]
    mapping = {}
    for src_name, ob in zip(names, dst.objects):
        if ob is None:
            continue
        coll.objects.link(ob)
        mapping[src_name] = ob
    # keep fake-user actions (clips) that came along with the armature
    return mapping


def _instance(manifest_path, instance_name=None, location=(0, 0, 0), yaw_deg=0.0, scale=1.0, cls=Asset):
    m = _read_manifest(manifest_path)
    blend = os.path.join(m["_dir"], m["blend"])
    inst = instance_name or m["name"]
    coll = bpy.data.collections.new(inst)
    bpy.context.scene.collection.children.link(coll)
    mapping = _append_all(blend, coll)
    root = bpy.data.objects.new(f"{inst}_ROOT", None)
    root.empty_display_type = "PLAIN_AXES"
    coll.objects.link(root)
    for ob in mapping.values():
        if ob.parent is None:
            ob.parent = root
    root.location = Vector(location)
    root.rotation_euler = (0, 0, math.radians(yaw_deg))
    root.scale = (scale, scale, scale)
    a = cls(name=inst, kind=m["kind"], manifest=m, root=root, objects=list(mapping.values()), collection=coll)
    a._map = mapping
    return a


def load_character(manifest_path, location=(0, 0, 0), yaw_deg=0.0, instance_name=None) -> Character:
    """Character facing -Y at yaw 0 (yaw rotates around Z; 180 faces +Y)."""
    c = _instance(manifest_path, instance_name, location, yaw_deg, 1.0, Character)
    m = c.manifest
    c.armature = c._map.get(m["armature"])
    face = m.get("face") or {}
    mat_name = (face.get("eyes") or {}).get("material")
    if mat_name:
        head_obj = next((o for o in c.objects if o.type == "MESH" and any(
            s.material and s.material.name.startswith(mat_name) for s in o.material_slots)), None)
        if head_obj:
            c.head_material = next(s.material for s in head_obj.material_slots if s.material.name.startswith(mat_name))
            bind_mouth_atlas(c)
    if c.armature and c.armature.animation_data:
        c.armature.animation_data.action = None
    default = face.get("default_expression")
    if default and c.head_material is not None:
        set_expression(c, default)
        set_mouth(c, "closed")
    return c


def load_prop(manifest_path, location=(0, 0, 0), yaw_deg=0.0, instance_name=None, scale=1.0) -> Asset:
    return _instance(manifest_path, instance_name, location, yaw_deg, scale)


def load_set(manifest_path) -> Asset:
    a = _instance(manifest_path, None, (0, 0, 0), 0.0)
    return a


# ---------------------------------------------------------------------------- faces

def _set_cell(mat, node_name, index, grid, frame=None):
    cols, rows = grid
    col, row = index % cols, index // cols
    sock = mat.node_tree.nodes[node_name].inputs["Location"]
    sock.default_value = (col / cols, (rows - 1 - row) / rows, 0)
    if frame is not None:
        sock.keyframe_insert("default_value", frame=frame)
        _constant(mat.node_tree)


def _constant(id_data):
    ad = getattr(id_data, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in iter_fcurves(ad.action):
        for k in fc.keyframe_points:
            k.interpolation = "CONSTANT"


def iter_fcurves(action):
    """Blender 4.4+/5.x layered actions (layers -> strips -> channelbags) and legacy actions."""
    fcs = getattr(action, "fcurves", None)
    if fcs is not None:
        try:
            yield from fcs
            return
        except TypeError:
            pass
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                yield from bag.fcurves


def mouth_atlas_image():
    """The current mouth atlas from disk (cast .blends pack the 2x2 atlas they were built with)."""
    meta = faces_meta()
    name = "mouth_atlas_%dx%d" % tuple(meta["mouth_grid"])
    img = bpy.data.images.get(name)
    if img is None:
        img = bpy.data.images.load(str(FACES_JSON.parent / meta["mouth_atlas"]))
        img.name = name
        try:
            img.colorspace_settings.name = "sRGB"
        except TypeError:
            pass
    return img


def bind_mouth_atlas(char: Character):
    """Point the head's Mouth decal at the current mouth atlas and grid from faces.json. Returns the grid."""
    nt = char.head_material.node_tree if char.head_material else None
    if nt is None or "MouthMapping" not in nt.nodes:
        return None
    cols, rows = faces_meta()["mouth_grid"]
    mp = nt.nodes["MouthMapping"]
    if abs(mp.inputs["Scale"].default_value[0] - 1 / cols) > 1e-4 or abs(mp.inputs["Scale"].default_value[1] - 1 / rows) > 1e-4:
        mp.inputs["Scale"].default_value = (1 / cols, 1 / rows, 1)
        mp.inputs["Location"].default_value = (0.0, (rows - 1) / rows, 0)     # cell 0
    tex = nt.nodes.get("Mouth")
    if tex is not None:
        tex.image = mouth_atlas_image()
    spec = (char.manifest.get("face") or {}).get("mouth")
    if spec:
        spec["grid"] = [cols, rows]
    return cols, rows


def _face_slot(char: Character, part: str):
    face = char.manifest.get("face") or {}
    spec = face.get(part)
    if not spec or char.head_material is None:
        raise KeyError(f"{char.name} has no '{part}' face layer")
    return spec


def set_expression(char: Character, expression: str | int, frame: int | None = None):
    spec = _face_slot(char, "eyes")
    idx = expression if isinstance(expression, int) else faces_meta()["expressions"][expression]
    _set_cell(char.head_material, spec["node"], idx, spec["grid"], frame)


def set_mouth(char: Character, mouth: str | int, frame: int | None = None):
    spec = _face_slot(char, "mouth")
    idx = mouth if isinstance(mouth, int) else faces_meta()["mouths"][mouth]
    _set_cell(char.head_material, spec["node"], idx, bind_mouth_atlas(char) or spec["grid"], frame)


# ---------------------------------------------------------------------------- poses

def set_pose(char: Character, clip: str, frame: float = 0.0):
    """Hold a single frame of a clip (for stills)."""
    act = bpy.data.actions.get(clip) or next((a for a in bpy.data.actions if a.name.startswith(clip)), None)
    if act is None or char.armature is None:
        raise KeyError(clip)
    ad = char.armature.animation_data or char.armature.animation_data_create()
    ad.action = act
    if hasattr(ad, "action_slot") and getattr(act, "slots", None):
        ad.action_slot = act.slots[0]
    bpy.context.scene.frame_set(int(frame))


def attachment_world(char: Character, name: str) -> Matrix:
    """World matrix of a Roblox-named attachment (HatAttachment, RightGripAttachment, ...)."""
    att = char.manifest.get("attachments", {}).get(name)
    if not att:
        raise KeyError(name)
    ob = char._map.get(att["object"])
    bpy.context.view_layer.update()
    return ob.matrix_world.copy()
