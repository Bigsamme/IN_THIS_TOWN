"""Pure-Python gate (no Blender): run it after every build and before every render.

    python check_scene.py shots/demo.json

Checks the manifest entry against the .blend's sha1, that every spawn is inside the set's bounds and not
inside a blocker, and samples every shot every 0.25 s: the camera must not be inside a blocker or a monster's
box, and the line from the lens to its target must not pass through one (a set wall or a monster's body).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from scenekit import camera, pieces  # noqa: E402
from scenekit.common import figure_box, lerp  # noqa: E402

MANIFEST = os.path.join(ROOT, "assets", "environments", "environments_manifest.json")


def inside(p, mn, mx, pad=0.0):
    return all(mn[i] - pad <= p[i] <= mx[i] + pad for i in range(3))


def main(spec_path):
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    with open(MANIFEST, encoding="utf-8") as f:
        env = json.load(f)["environments"][spec["environment"]]
    errors = []
    with open(os.path.join(os.path.dirname(MANIFEST), env["blend"]), "rb") as f:
        if hashlib.sha1(f.read()).hexdigest() != env["sha1"]:
            errors.append("sha1 mismatch: the .blend changed after the manifest was written; rebuild")
    blockers = env["blockers"]
    b = env["bounds"]
    for name, sp in env["spawns"].items():
        p = sp["pos"]
        if not inside(p, b["min"], b["max"]):
            errors.append("spawn %s is outside the set bounds" % name)
        for bl in blockers:
            if inside((p[0], p[1], p[2] + 1.0), bl["min"], bl["max"]):
                errors.append("spawn %s is inside blocker %s" % (name, bl["id"]))
    for name, wp in env["camera_waypoints"].items():   # every authored waypoint must see its target
        for bl in blockers:
            if inside(wp["pos"], bl["min"], bl["max"]):
                errors.append("waypoint %s is inside blocker %s" % (name, bl["id"]))
            elif any(inside(lerp(wp["pos"], wp["target"], k / 40.0), bl["min"], bl["max"]) for k in range(1, 40)):
                errors.append("waypoint %s sightline blocked by %s" % (name, bl["id"]))
    for name, sp in env["spawns"].items() if "walk" in env else ():   # spawns stand ON a walk surface
        p = sp["pos"]
        if not any(w["min"][0] <= p[0] <= w["max"][0] and w["min"][1] <= p[1] <= w["max"][1]
                   and abs(w["max"][2] - p[2]) <= 0.15 for w in env["walk"]):
            errors.append("spawn %s is not on a walk surface" % name)
    entries = {e["id"]: e for e in spec.get("centerpieces", [])}
    t = 0.0
    while t < float(spec["duration"]):
        shot = camera.shot_at(spec["shots"], t)
        pos, tgt, _, _ = camera.solve(shot, t, env, entries)
        boxes = [(bl["id"], bl["min"], bl["max"]) for bl in blockers]
        for c in spec.get("cast", []):                 # stand-in figures: never put the lens inside one
            sp = env["spawns"][c["spawn"]]
            mn, mx = figure_box(sp["pos"], float(c.get("yaw", sp["yaw"])))
            boxes.append(("cast:" + c["spawn"], mn, mx))
        for pid, e in entries.items():
            if e.get("noblock"):
                continue
            mn, mx = pieces.box(e, t)
            # the subject of the shot may be framed tight: only its own anchor point is exempt
            boxes.append(("piece:" + pid, mn, mx))
        for bid, mn, mx in boxes:
            if inside(pos, mn, mx, 0.05):
                errors.append("t=%.2f camera inside %s" % (t, bid))
            on = str(shot.get("on", ""))
            if on.startswith("piece:" + bid.split(":", 1)[-1]) and bid.startswith("piece:"):
                continue                                       # aiming AT this piece: its body is the target
            if bid.startswith("cast:") and on == "spawn:" + bid[5:]:
                continue                                       # framing the figure itself
            for k in range(1, 20):                             # sightline lens -> target
                if inside(lerp(pos, tgt, k / 20.0), mn, mx):
                    errors.append("t=%.2f sightline blocked by %s" % (t, bid))
                    break
        t += 0.25
    for e in sorted(set(errors)):
        print("FAIL", e)
    print("OK" if not errors else "%d problems" % len(set(errors)))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
