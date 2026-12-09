"""On-demand scene builder: the set a visual script needs, found in the library or built, and checked.

    find(location_id)          -> set id already built (cinematic manifest) or None
    ensure(location_id)        -> set id; builds the procedural set (Blender) when it is missing, then checks it
    check_markers(entry)       -> problems: markers outside the room, inside a blocker, or failing the build-time
                                  raycast (rays in 8 directions + up must hit the set's own walls / ceiling)
    mismatches(visual, set_id) -> SETTING_MISMATCH / ANCHOR_MISSING problems of a visual script against a set
    resolve(visual, set_id)    -> (set_id, problems): swaps a mismatching set for the right one (building it if
                                  needed) before anything renders

Library order: cinematic/assets/environments (procedural, seeded sets built by cinematic/tools), then the older
assets/sets/*.json (CC0 sets from Step 2). Nothing is downloaded: a location without a procedural builder is a
SETTING_MISMATCH error that names the missing builder (cinematic/tools/sets/<set>.py), never a silent street.

    python -m engine.scene_builder supermarket            # find or build, then check
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from engine import visual_script as VS

ROOT = Path(__file__).resolve().parent.parent
ENV_MANIFEST = ROOT / "cinematic" / "assets" / "environments" / "environments_manifest.json"
SET_BUILDERS = ROOT / "cinematic" / "tools" / "sets"
OLD_SETS = ROOT / "assets" / "sets"
BUILD_SCRIPT = ROOT / "cinematic" / "tools" / "build_environment.py"


def manifest() -> dict:
    if not ENV_MANIFEST.exists():
        return {}
    return json.loads(ENV_MANIFEST.read_text(encoding="utf-8")).get("environments", {})


def set_for(location_id: str) -> str:
    return VS.LOCATIONS.get(location_id, VS.LOCATIONS[VS.DEFAULT_LOCATION])["set"]


def setting_type_of(entry: dict) -> str:
    return entry.get("setting_type", "exterior_street")


def find(location_id: str) -> str | None:
    """A built set that stages this location: the location's own set, else any set tagged with it."""
    envs = manifest()
    sid = set_for(location_id)
    if sid in envs and (ROOT / "cinematic" / "assets" / "environments" / envs[sid]["blend"]).exists():
        return sid
    for k, e in envs.items():
        if e.get("location_id") == location_id:
            return k
    return None


def blender_bin() -> str:
    from engine.config import find_blender
    return str(find_blender().path)


def build(set_id: str, log: Path | None = None) -> None:
    if not (SET_BUILDERS / f"{set_id}.py").exists():
        raise FileNotFoundError(f"no procedural builder cinematic/tools/sets/{set_id}.py")
    cmd = [blender_bin(), "-b", "--factory-startup", "-P", str(BUILD_SCRIPT), "--", set_id]
    r = subprocess.run(cmd, cwd=ROOT / "cinematic", capture_output=True, text=True)
    if log:
        log.write_text(r.stdout + r.stderr)
    if r.returncode != 0 or "SAVED" not in r.stdout:
        tail = "\n".join((r.stdout + r.stderr).splitlines()[-8:])
        raise RuntimeError(f"building {set_id} failed:\n{tail}")


def ensure(location_id: str, log: Path | None = None) -> str:
    sid = find(location_id)
    if sid:
        return sid
    sid = set_for(location_id)
    print(f"[scene_builder] {location_id}: no built set, building {sid} (procedural)", file=sys.stderr)
    build(sid, log)
    if find(location_id) != sid:
        raise RuntimeError(f"{sid} built but not in the manifest")
    return sid


def _inside(p, mn, mx, pad=0.0):
    return all(mn[i] - pad <= p[i] <= mx[i] + pad for i in range(3))


def check_markers(entry: dict) -> list[str]:
    """Markers of an interior must be inside its room and clear of every blocker; the build-time raycast must
    have passed. Exterior sets have no room: only the blocker test applies to their spawns."""
    out = []
    room = entry.get("room")
    marks = entry.get("markers") or {k: {"kind": "LOC", "pos": v["pos"]} for k, v in entry.get("spawns", {}).items()}
    for name, m in marks.items():
        p = m["pos"]
        if room and not _inside(p, room["min"], room["max"], 0.01):
            out.append(f"{name} is outside the room")
        if m.get("kind", "LOC") in ("LOC", "INDOOR"):
            for b in entry.get("blockers", []):
                if any(_inside((p[0] + dx, p[1] + dy, p[2] + dz), b["min"], b["max"])
                       for dx in (-0.2, 0.2) for dy in (-0.2, 0.2) for dz in (0.3, 1.2)):
                    out.append(f"{name} stands inside {b['id']}")
                    break
    for name, r in (entry.get("marker_check") or {}).items():
        if not r.get("ok"):
            out.append(f"{name} failed the inside-walls raycast {r}")
    if setting_type_of(entry) == "interior" and not entry.get("marker_check"):
        out.append("interior set has no raycast marker check (rebuild it)")
    return out


def mismatches(visual: dict, set_id: str) -> list[dict]:
    entry = manifest().get(set_id)
    if entry is None:
        return [{"code": "SETTING_MISMATCH", "beat": None, "msg": f"set {set_id} is not built"}]
    entry = dict(entry, location_id=entry.get("location_id") or _location_of_set(set_id))
    return [p for p in VS.validate(visual, entry, set_id) if p["code"] in ("SETTING_MISMATCH", "ANCHOR_MISSING")]


def _location_of_set(set_id: str) -> str | None:
    return next((lid for lid, spec in VS.LOCATIONS.items() if spec["set"] == set_id), None)


def resolve(visual: dict, set_id: str | None = None, build_missing: bool = True) -> tuple[str, list[dict]]:
    """The set for the visual script's (single, locked) location. A requested set that does not match the
    script's setting is swapped (and the swap reported), so a supermarket never renders on a street."""
    loc = visual["beats"][0]["location_id"] if visual.get("beats") else VS.DEFAULT_LOCATION
    notes = []
    if set_id and not mismatches(visual, set_id):
        return set_id, notes
    if set_id:
        notes.append({"code": "SETTING_MISMATCH", "beat": None,
                      "msg": f"--set {set_id} does not stage {loc}; swapped", "fixed": True})
    sid = ensure(loc) if build_missing else (find(loc) or set_for(loc))
    left = mismatches(visual, sid)
    probs = check_markers(manifest().get(sid, {}))
    return sid, notes + left + [{"code": "MARKER", "beat": None, "msg": m} for m in probs]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("location")
    ap.add_argument("--rebuild", action="store_true")
    a = ap.parse_args(argv)
    if a.rebuild:
        build(set_for(a.location))
    sid = ensure(a.location)
    e = manifest()[sid]
    probs = check_markers(e)
    print(f"{a.location} -> {sid} [{setting_type_of(e)}], {len(e.get('markers') or e['spawns'])} markers, "
          f"{len(probs)} problems")
    for p in probs:
        print("  ", p)
    return 0 if not probs else 1


if __name__ == "__main__":
    sys.exit(main())
