"""Render a shot list into numbered PNG frames (1080x1920, EEVEE). Run:

    blender -b --factory-startup -P render_shot.py -- shots/demo.json out/demo [--from SEC] [--to SEC]
            [--times 1.0,4.5,9.0] [--res 1080] [--samples 16]
    ffmpeg -y -framerate 24 -i out/demo/f_%05d.png -c:v libx264 -pix_fmt yuv420p -crf 18 out/demo.mp4

Per frame: animate the set, solve the camera, update the monsters (eyes track the lens), render.
"""
from __future__ import annotations

import json
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from scenekit import camera, cast, centerpiece, envload, lighting  # noqa: E402


def setup_scene(res, samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):          # 5.x name, then the 4.2-4.5 name
        try:
            sc.render.engine = eng
            break
        except TypeError:
            continue
    sc.eevee.taa_render_samples = samples
    sc.render.resolution_x = int(res * 9 / 16) // 2 * 2
    sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    try:                       # the factory default is the CPU: ~1.9 s/frame of compositing vs ~0.2 s on GPU
        sc.render.compositor_device = "GPU"
    except (AttributeError, TypeError):
        pass
    cd = bpy.data.cameras.new("cam")
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 36.0
    cd.clip_start, cd.clip_end = 0.03, 300.0
    cd.dof.use_dof = True
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def _set(node, key, val):
    """Blender 5 compositor nodes take settings as input sockets; 4.x as attributes."""
    if key in node.inputs:
        node.inputs[key].default_value = val
        return True
    attr = key.lower().replace(" ", "_")
    if hasattr(node, attr):
        setattr(node, attr, val)
        return True
    return False


def setup_compositor(sc, look):
    """Denoise -> clamped Fog Glow (lanterns bloom, faces don't wash out) -> soft vignette."""
    g = lighting.preset(look)["glare"]
    if hasattr(sc, "compositing_node_group"):                     # Blender 5.0+
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        sc.compositing_node_group = ng
        out = ng.nodes.new("NodeGroupOutput").inputs[0]
    else:                                                         # Blender 4.x
        sc.use_nodes = True
        ng = sc.node_tree
        ng.nodes.clear()
        out = ng.nodes.new("CompositorNodeComposite").inputs["Image"]
    rl = ng.nodes.new("CompositorNodeRLayers")
    den = ng.nodes.new("CompositorNodeDenoise")
    glare = ng.nodes.new("CompositorNodeGlare")
    if not _set(glare, "Type", "Fog Glow"):
        glare.glare_type = "FOG_GLOW"
    for key, val in (("Threshold", g["threshold"]), ("Strength", g["strength"]), ("Size", g["size"]),
                     ("Clamp", True), ("Maximum", g["maximum"])):
        _set(glare, key, val)
    ng.links.new(rl.outputs["Image"], den.inputs["Image"])
    ng.links.new(den.outputs["Image"], glare.inputs["Image"])
    last = glare.outputs["Image"]
    try:                                                          # vignette: blurred ellipse multiplied in
        em = ng.nodes.new("CompositorNodeEllipseMask")
        _set(em, "Size", (0.96, 0.96)) or (setattr(em, "width", 0.96), setattr(em, "height", 0.96))
        blur = ng.nodes.new("CompositorNodeBlur")
        _set(blur, "Size", (260.0, 260.0)) or (setattr(blur, "size_x", 260), setattr(blur, "size_y", 260))
        mix = ng.nodes.new("ShaderNodeMix" if hasattr(sc, "compositing_node_group") else "CompositorNodeMixRGB")
        if mix.bl_idname == "ShaderNodeMix":
            mix.data_type = "RGBA"
            a_in, b_in, out_s = mix.inputs[6], mix.inputs[7], mix.outputs[2]
        else:
            a_in, b_in, out_s = mix.inputs[1], mix.inputs[2], mix.outputs[0]
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 0.22
        ng.links.new(em.outputs["Mask"], blur.inputs["Image"])
        ng.links.new(last, a_in)
        ng.links.new(blur.outputs["Image"], b_in)
        last = out_s
    except Exception as e:                                        # a vignette is optional
        print("vignette skipped:", e)
    ng.links.new(last, out)


def fast_shadows():
    """Blender turns "transparent shadows" on for every material, which runs each material's FULL shader inside
    every shadow-map page of every light. On the fairground that was 1.4 s of a 3.5 s frame (the angler's fin
    membranes alone cost 0.3 s each). Only real alpha cutouts need it, so it is opt-in: tag a material
    m["cutout_shadow"] = 1. Measured image change with it off everywhere: < 0.25/255 mean."""
    for m in bpy.data.materials:
        if hasattr(m, "use_transparent_shadow"):
            m.use_transparent_shadow = bool(m.get("cutout_shadow", 0))


def water_on_screen(sc, cam, water_obs, nx=9, ny=16):
    """Does any of a 9x16 grid of camera rays hit the water first? The planar probe re-renders the whole lit
    scene mirrored (0.7 s/frame on the fairground), so it only runs on frames where the water can be seen."""
    if not water_obs:
        return False
    bpy.context.view_layer.update()                    # the camera and monsters just moved: refresh matrices
    dg = bpy.context.evaluated_depsgraph_get()
    names = {o.name for o in water_obs}
    mw = cam.matrix_world
    origin = mw.translation
    fr = cam.data.view_frame(scene=sc)                 # 4 corners in camera space, z = -focal plane
    xs = [c.x for c in fr]
    ys = [c.y for c in fr]
    z = fr[0].z
    for i in range(nx):
        for j in range(ny):
            x = min(xs) + (max(xs) - min(xs)) * (i + 0.5) / nx
            y = min(ys) + (max(ys) - min(ys)) * (j + 0.5) / ny
            d = (mw.to_3x3() @ Vector((x, y, z))).normalized()
            hit, _loc, _n, _i, ob, _m = sc.ray_cast(dg, origin, d, distance=cam.data.clip_end)
            if hit and ob is not None and ob.original.name in names:
                return True
    return False


def aim(cam, pos, tgt, lens, fstop):
    cam.location = pos
    d = Vector(tgt) - Vector(pos)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.dof.aperture_fstop = fstop
    cam.data.dof.focus_distance = max(0.1, d.length)


def main(argv):
    args = argv[argv.index("--") + 1:]
    spec_path, out_dir = args[0], os.path.abspath(args[1])   # Blender resolves bare relative paths oddly
    opt = {"--from": None, "--to": None, "--times": None, "--res": "1080", "--samples": "16"}
    for i, a in enumerate(args):
        if a in opt and i + 1 < len(args):
            opt[a] = args[i + 1]
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    os.makedirs(out_dir, exist_ok=True)
    fps = int(spec.get("fps", 24))
    sc, cam = setup_scene(int(opt["--res"]), int(opt["--samples"]))
    env_entry = envload.manifest()["environments"][spec["environment"]]
    look = spec.get("lighting") or env_entry["recommended_lighting"]
    lighting.setup_render(sc, look)
    lighting.apply_world(look)
    rig = bpy.data.collections.new("RIG")
    sc.collection.children.link(rig)
    env = envload.load_environment(spec["environment"], look=look)
    b = env_entry["bounds"]
    center = [(b["min"][i] + b["max"][i]) / 2 for i in range(3)]
    lighting.add_lights(look, rig, center)
    lighting.add_fog_volume(rig, look, [b["min"][0] - 20, b["min"][1] - 20, b["min"][2] - 2],
                            [b["max"][0] + 20, b["max"][1] + 20, b["max"][2] + 15])
    probe = None
    if env_entry["water"]["objects"]:
        probe = lighting.add_reflection_probe(rig, env["water_z"], 80.0, center)
    setup_compositor(sc, look)
    entries = {e["id"]: e for e in spec.get("centerpieces", [])}
    pieces_ = [centerpiece.build(e, rig, env["water_z"] if env_entry["water"]["objects"] else None)
               for e in entries.values()]
    for c in spec.get("cast", []):                 # optional blocky stand-ins (an over-the-shoulder needs one)
        cast.build(c, env_entry, rig)
    fast_shadows()                                 # after every material exists (set, monsters, cast)
    n = int(math.ceil(float(spec["duration"]) * fps))
    if opt["--times"]:
        frames = [int(round(float(x) * fps)) for x in opt["--times"].split(",")]
    else:
        f0 = int(float(opt["--from"]) * fps) if opt["--from"] else 0
        f1 = min(n, int(math.ceil(float(opt["--to"]) * fps))) if opt["--to"] else n
        frames = list(range(f0, f1))
    prev = None
    for f in frames:
        t = f / fps
        if prev is None or f != prev + 1:          # warm up springs on the 3 s before a jump
            for wf in range(max(0, f - fps * 3), f):
                for p in pieces_:
                    p.update(wf / fps)
        envload.animate(env, t)
        shot = camera.shot_at(spec["shots"], t)
        pos, tgt, lens, fstop = camera.solve(shot, t, env_entry, entries)
        aim(cam, pos, tgt, lens, fstop)
        for p in pieces_:
            p.update(t, pos)
        if probe is not None:
            probe.hide_render = not water_on_screen(sc, cam, env.get("water_objects"))
        sc.render.filepath = os.path.join(out_dir, "f_%05d.png" % f)
        bpy.ops.render.render(write_still=True)
        prev = f
    print("RENDERED %d frames -> %s" % (len(frames), out_dir))


if __name__ == "__main__":
    main(sys.argv)
