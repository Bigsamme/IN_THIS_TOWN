#!/usr/bin/env python3
"""Turnaround sheet of R6 cast members: front, 3/4, side, back and a face close-up per character.

    python tools/turnaround.py --cast kid teen officer               # -> assets/turnaround_r6.jpg
    python tools/turnaround.py --cast kid --expressions               # all expressions of one face

Runs Blender headless (this same file, --inside) to render the tiles, then composes them with Pillow.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TILE_W, TILE_H = 540, 810
FACE_W, FACE_H = 540, 810
ANGLES = [("front", 0), ("3/4", -38), ("side", -90), ("back", 180)]


# ============================================================================ inside Blender

def inside(args):
    import bpy
    from mathutils import Vector

    sys.path.insert(0, str(ROOT / "engine"))
    import scene_loader as sl  # noqa: E402

    cfg = json.loads(args.cfg)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    v = bpy.app.version
    sc.render.engine = "BLENDER_EEVEE_NEXT" if (v[0] == 4 and 2 <= v[1] <= 5) else "BLENDER_EEVEE"
    sc.render.fps = 30
    try:
        sc.view_settings.view_transform = cfg["view_transform"]
        sc.view_settings.look = cfg["look"]
    except TypeError:
        sc.view_settings.view_transform = cfg["view_transform"]
    ev = sc.eevee
    for k, val in (("taa_render_samples", 64), ("use_shadows", True), ("use_raytracing", True),
                   ("use_fast_gi", True), ("shadow_ray_count", 2), ("shadow_step_count", 8)):
        if hasattr(ev, k):
            setattr(ev, k, val)
    # world: day sky HDRI as ambient
    world = bpy.data.worlds.new("TurnWorld")
    sc.world = world
    nt = world.node_tree
    bg = nt.nodes.get("Background") or nt.nodes.new("ShaderNodeBackground")
    hdr = ROOT / "assets" / "hdri" / "day_sky.hdr"
    if hdr.exists():
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdr))
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.6
    # sun: high, warm (Roblox day: elevation ~52 deg)
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 2.6
    sun.angle = math.radians(3)
    sun.color = (1.0, 0.95, 0.88)
    so = bpy.data.objects.new("Sun", sun)
    so.rotation_euler = (math.radians(38), 0, math.radians(-32))
    sc.collection.objects.link(so)
    # ground: clean light baseplate
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, 0))
    ground = bpy.context.active_object
    gm = bpy.data.materials.new("Baseplate")
    p = gm.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (0.16, 0.36, 0.12, 1)
    p.inputs["Roughness"].default_value = 0.6
    ground.data.materials.append(gm)
    # backdrop camera background: plain sky colour
    cam_d = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.film_transparent = False

    chars = []
    for i, name in enumerate(cfg["cast"]):
        c = sl.load_character(ROOT / "assets" / "characters" / f"{name}.json", location=(i * 12.0, 0, 0), yaw_deg=0,
                              instance_name=f"{name}_t")
        if cfg.get("pose"):
            try:
                sl.set_pose(c, cfg["pose"], cfg.get("pose_frame", 0))
            except KeyError:
                pass
        chars.append((name, c))
    out = Path(cfg["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    tiles = []

    def shoot(path, target, dist, fov_deg, w, h, height):
        sc.render.resolution_x, sc.render.resolution_y = w, h
        sc.render.resolution_percentage = 100
        cam_d.sensor_fit = "VERTICAL"
        cam_d.angle_y = math.radians(fov_deg)
        cam.location = Vector((target.x, target.y - dist, height))
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)

    for name, c in chars:
        x = c.root.location.x
        h_body = c.manifest["height"]
        for label, yaw in [a for a in ANGLES if a[0] in cfg["views"]]:
            c.root.rotation_euler = (0, 0, math.radians(yaw))
            bpy.context.view_layer.update()
            fov = 30.0
            dist = (h_body * 1.32) / (2 * math.tan(math.radians(fov) / 2))
            tgt = Vector((x, 0, h_body * 0.54))
            p = out / f"{name}_{label.replace('/', '-')}.png"
            shoot(p, tgt, dist, fov, TILE_W, TILE_H, h_body * 0.62)
            tiles.append(str(p))
        # face close-up: head centre is 4.5 studs up
        c.root.rotation_euler = (0, 0, math.radians(-14))
        stud = c.manifest.get("r6", {}).get("stud", 1 / 3)
        head_c = Vector((x, 0, 4.55 * stud))
        if "face" not in cfg["views"] and not cfg.get("expressions"):
            c.root.rotation_euler = (0, 0, 0)
            continue
        if cfg.get("expressions"):
            for ex in sl.faces_meta()["expressions"]:
                sl.set_expression(c, ex)
                p = out / f"{name}_face_{ex}.png"
                shoot(p, head_c, (0.95 * 3 * stud) / (2 * math.tan(math.radians(14))), 28, FACE_W, FACE_H, head_c.z + 0.1 * stud)
                tiles.append(str(p))
        else:
            p = out / f"{name}_face.png"
            shoot(p, head_c, (1.9 * stud) / (2 * math.tan(math.radians(14))) * 1.5, 28, FACE_W, FACE_H, head_c.z + 0.1 * stud)
            tiles.append(str(p))
        c.root.rotation_euler = (0, 0, 0)
    print("TURN_RESULT " + json.dumps(tiles), flush=True)


# ============================================================================ host side

def compose(cast, tile_dir: Path, out: Path, expressions=False, views=None):
    from PIL import Image, ImageDraw, ImageFont
    font_p = ROOT / "assets" / "fonts" / "LuckiestGuy-Regular.ttf"
    font = ImageFont.truetype(str(font_p), 34) if font_p.exists() else ImageFont.load_default()
    small = ImageFont.truetype(str(font_p), 24) if font_p.exists() else ImageFont.load_default()
    if expressions:
        exprs = json.loads((ROOT / "assets" / "faces" / "faces.json").read_text())["expressions"]
        cols = [f"face_{e}" for e in exprs]
        heads = list(exprs)
    else:
        views = views or [a[0] for a in ANGLES] + ["face"]
        heads = [v for v in [a[0] for a in ANGLES] + ["face"] if v in views]
        cols = [h.replace("/", "-") for h in heads]
    sc = 0.5
    tw, th = int(TILE_W * sc), int(TILE_H * sc)
    pad, top, left = 10, 56, 0
    label_h = 44
    W = len(cols) * (tw + pad) + pad
    H = top + len(cast) * (th + label_h + pad) + pad
    sheet = Image.new("RGB", (W, H), (24, 26, 32))
    d = ImageDraw.Draw(sheet)
    title = "IN THIS TOWN - R6 cast turnaround"
    tfont = font
    if font_p.exists():
        size = 34
        while size > 14 and d.textlength(title, font=tfont) > W - 2 * pad:
            size -= 2
            tfont = ImageFont.truetype(str(font_p), size)
    d.text((pad, 12), title, font=tfont, fill=(255, 255, 255))
    for r, name in enumerate(cast):
        y = top + r * (th + label_h + pad)
        d.text((pad, y + 6), name.upper(), font=font, fill=(255, 214, 64))
        for ci, col in enumerate(cols):
            p = tile_dir / f"{name}_{col}.png"
            if not p.exists():
                continue
            im = Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS)
            x = pad + ci * (tw + pad)
            sheet.paste(im, (x, y + label_h))
            d.text((x + 8, y + label_h + 6), heads[ci], font=small, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
    sheet.save(out, quality=92)
    return out


def main(argv=None):
    if "--inside" in sys.argv:
        ap = argparse.ArgumentParser()
        ap.add_argument("--inside", action="store_true")
        ap.add_argument("--cfg")
        a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
        return inside(a)
    ap = argparse.ArgumentParser()
    ap.add_argument("--cast", nargs="+", default=["kid", "teen", "officer"])
    ap.add_argument("--out", default=str(ROOT / "assets" / "turnaround_r6.jpg"))
    ap.add_argument("--pose", default=None, help="clip name to hold (e.g. idle)")
    ap.add_argument("--pose-frame", type=int, default=0)
    ap.add_argument("--expressions", action="store_true")
    ap.add_argument("--views", nargs="+", default=["front", "3/4", "side", "back", "face"],
                    help="subset of: front 3/4 side back face")
    ap.add_argument("--view", default=None, help="override view transform (e.g. Standard)")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from engine.config import find_blender, load_config
    cfg = load_config()
    rcfg = cfg.get("render", {})
    color = rcfg.get("color", rcfg)
    tile_dir = ROOT / "assets" / "_cache" / "turnaround"
    job = {"cast": a.cast, "out_dir": str(tile_dir), "pose": a.pose, "pose_frame": a.pose_frame,
           "expressions": a.expressions, "views": a.views,
           "view_transform": a.view or color.get("view_transform", "AgX"),
           "look": "None" if a.view == "Standard" else color.get("look", "None")}
    blender = find_blender()
    cmd = [str(blender.path), "--background", "--factory-startup", "--python-exit-code", "1",
           "--python", str(Path(__file__).resolve()), "--", "--inside", "--cfg", json.dumps(job)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or "TURN_RESULT" not in r.stdout:
        print(r.stdout[-3000:], r.stderr[-3000:])
        return 1
    out = compose(a.cast, tile_dir, Path(a.out), a.expressions, a.views)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
