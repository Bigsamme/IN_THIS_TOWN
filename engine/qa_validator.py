"""Anti-slop checks on an episode, before and after rendering. Pure Python (no bpy).

    python -m engine.qa_validator episodes/<slug> [--frames DIR]     -> qa_report.json, exit 1 on errors

Continuity
  CONT_PROP_OWNER   a prop is held by at most one character at a time, and only between attach and drop
  CONT_PROP_STATE   no prop is used (fumbled/dropped) after it left the hand, nothing is re-held without a pick-up
  CONT_STATE        a knocked-down character does nothing upright afterwards (no stand-up without an event)
  CONT_TELEPORT     no character moves faster than a sprint between two frames
  CONT_OUTFIT       one manifest (outfit) per character id, the file exists
  CONT_LIGHT        one lighting mode for the whole episode
  CONT_180          consecutive singles of two characters keep the camera on one side of the line between them
Camera / action
  CAM_*             every shot clears INSIDE / BLOCK / BACK / EDGE (camera_rig.check_shot) after auto-fix
  CUT_SHORT/LONG    shots inside cut_min_s..cut_max_s (twist pause, reveals and the loop shot are exempt;
                    inserts need 0.6 s)
  CUT_GAP           every frame belongs to exactly one shot
  CAM_STYLE         motivated moves: deadpan beats locked off, shakes only on scripted hits
  ACT_SIGHTLINE     a character looking at someone can see them (target within the head's turn range)
  LOOP_CAMERA       the last frame's camera equals the first frame's (the video loops cleanly)
Captions
  CAP_SAFE          caption boxes stay outside the bottom 20% and the right 15%
  CAP_FACE          caption boxes never cover a face on screen (they sit below faces)
Visual script (when the episode has visual_script.json)
  SETTING_MISMATCH  the set's interior/exterior or location differs from the script's (a shop on a street)
  UNMOTIVATED_CUT   the location changes without the narration going there (no flashbacks)
  ANCHOR_MISSING    a choreography anchor is not a marker of the set
  FROZEN_HERO       the hero neither moves, turns nor gestures for a whole beat
  AIMLESS_EXTRA     a background walker without a destination and a reason
  CREATURE_ANCHOR   the creature is not at its scripted anchor (behind the counter, on the porch, ...)
  TRIGGER_SYNC      a creature event (lights out, lean down, emerge) lands > 0.15 s off its spoken word
Audio (with mix_report.json)
  AUDIO_BED         bed peak not 24-28 dB under the speech peak between words, or not ducked under words
Spatial (engine/spatial_solver.audit_plan, the same metrics the solver logged)
  GEO_OVERLAP       two cast bodies closer than 0.8 m (both visible)
  GEO_COVER         a scripted hider is inside its cover prop, or not behind it
  GEO_PROP_FLOAT    a placed / sliding prop is not on its surface's top (5 mm)
  GEO_PROP_HAND     a held prop is attached to something that is not a grip
  GEO_CREATURE_CLEAR / GEO_EYE_LEVEL   an eye-level lean puts the hood / lantern into the head, or misses eye Z
  SOLVE_*           a constraint the solver could not satisfy
Cues and tail
  CUE_SYNC          a light change / punctuation SFX is off its bound word (start + offset) by > half a frame
  CUE_UNBOUND       a punctuation SFX or light change is not bound to a spoken word
  TAIL_DEAD         more than 0.5 s after the last word before the loop cut
  FROZEN_TAIL       nothing moves (camera, cast, creature) in the last second
Beat audit (qa_report.json "beats")
  per visual-script beat: what the script asks (hero / creature / props / camera), what the plan does, framing
  geometry (face edge clearance per shot), which sheet tiles show it, the flags inside it, the reviewer's
  verdict (sheet_review.json, or a registered reviewer), and whether it needs a single-beat re-render
  ACTION_MISMATCH   the hero / creature / prop / camera the beat asks for is not in the plan's window
  GEO_FRAME_EDGE    a subject's face is cut by the frame edge (or off screen) in one of the beat's shots
Rendered frames (with --frames)
  RENDER_MISSING / RENDER_BLACK
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from engine import acting as A
from engine import camera_rig as C
from engine.director import ROOT, apply_picks, perf_from_json, world_from_plan

from engine.camera_rig import (CAPTION_H, CAPTION_W, CAPTION_X0, caption_layout, face_rects,  # noqa: E402
                               line_side, overlap as _overlap, shot_at)
EXEMPT_SHORT = ("twist", "hook", "loop")
EXEMPT_LONG = ("reveal", "loop")


def _cfg():
    try:
        from engine.config import load_config
        return load_config()
    except Exception:                                              # inside Blender (no yaml): defaults
        return {"camera": {"cut_min_s": 1.2, "cut_max_s": 3.0, "back_angle_max_deg": 75,
                           "min_subject_height_frac": 0.18},
                "captions": {"safe_bottom_frac": 0.20, "safe_right_frac": 0.15}}


# ----------------------------------------------------------------------------- checks
class Report:
    def __init__(self):
        self.items = []

    def add(self, code, level, msg, **kw):
        self.items.append({"code": code, "level": level, "msg": msg, **kw})

    @property
    def errors(self):
        return [i for i in self.items if i["level"] == "error"]


def check_continuity(plan, R: Report, fps):
    perfs = {c["id"]: perf_from_json(c["perf"]) for c in plan["characters"]}
    # outfits
    seen = {}
    for c in plan["characters"]:
        if c["id"] in seen and seen[c["id"]] != c["manifest"]:
            R.add("CONT_OUTFIT", "error", f"{c['id']} has two outfits")
        seen[c["id"]] = c["manifest"]
        if not (ROOT / c["manifest"]).exists():
            R.add("CONT_OUTFIT", "error", f"missing manifest {c['manifest']}")
    # lighting
    modes = {e["mode"] for e in plan["continuity"]["lighting"]}
    if len(modes) > 1:
        R.add("CONT_LIGHT", "error", f"lighting changes mid-episode: {sorted(modes)}")
    # props
    holder = {}
    for p in plan["props"]:
        state, who = "loose", None
        for e in sorted(p["events"], key=lambda e: e["t"]):
            if e["do"] in ("attach", "pick_up"):
                if state == "held" and e["who"] != who:
                    R.add("CONT_PROP_OWNER", "error", f"{p['id']} grabbed by {e['who']} while {who} holds it", t=e["t"])
                if e["do"] == "attach" and state == "dropped":
                    R.add("CONT_PROP_STATE", "error", f"{p['id']} back in a hand without a pick-up", t=e["t"])
                state, who = "held", e["who"]
            elif e["do"] == "drop":
                if state != "held":
                    R.add("CONT_PROP_STATE", "error", f"{p['id']} dropped while not held", t=e["t"])
                state, who = "dropped", None
        holder[p["id"]] = sorted(p["events"], key=lambda e: e["t"])
        for cid, perf in perfs.items():                 # gestures that use the prop must happen while it's held
            for a in perf.actions:
                if a.prop != p["id"]:
                    continue
                st, wh = "loose", None
                for e in holder[p["id"]]:
                    if e["t"] <= a.start + 1e-6 and e["do"] != "drop":
                        st, wh = "held", e["who"]
                    elif e["t"] < a.start - 0.2 and e["do"] == "drop":
                        st, wh = "dropped", None
                if a.verb in ("fumble", "drop") and (st != "held" or wh != cid):
                    R.add("CONT_PROP_STATE", "error", f"{cid} {a.verb}s {p['id']} without holding it", t=a.start)
    # character states and teleports
    for cid, p in perfs.items():
        down = None
        for a in sorted(p.actions, key=lambda a: a.start):
            if a.verb == "fall_back":
                down = a.start
            elif down is not None and a.verb not in ("get_up", "cower", "react_shock"):
                R.add("CONT_STATE", "error", f"{cid} does '{a.verb}' upright after being knocked down", t=a.start)
        prev = None
        vmax = A.RUN_SPEED * 1.6
        cuts = [s["t0"] for s in plan["shots"]]
        # a warp (time passes between beats) is only allowed on a cut, where the viewer cannot see it happen
        warps = [a.start for a in p.actions if a.verb == "warp_to"
                 and (any(abs(a.start - c) < 0.1 for c in cuts) or a.start < 1.0 / fps + 0.2)]
        flown = [(a.start, float(a.path[-1][0])) for a in p.actions if a.verb == "carried" and a.path]
        for f in range(0, plan["frames"]):
            r = A.root_at(p, f / fps)
            if any(a - 0.05 <= f / fps <= b + 0.05 for a, b in flown):   # thrown / carried: ballistic, allowed
                prev = r
                continue
            if prev is not None:
                v = math.dist(r[:2], prev[:2]) * fps
                if v > vmax and any((f - 1) / fps - 1e-3 <= w <= f / fps + 1e-3 for w in warps):
                    prev = r
                    continue
                if v > vmax:
                    R.add("CONT_TELEPORT", "error", f"{cid} moves {v:.1f} m/s at frame {f}", t=f / fps)
                    break
            prev = r


def check_camera(plan, world, R: Report, cfg):
    cam_cfg = cfg.get("camera", {})
    shots = plan["shots"]
    cmin, cmax = cam_cfg.get("cut_min_s", 1.2), cam_cfg.get("cut_max_s", 3.0)
    hold = cam_cfg.get("reveal_hold_max_s", 5.0)
    for k, s in enumerate(shots):
        for code, d, t in C.check_shot(s, world, cam_cfg, seed=k):
            R.add(f"CAM_{code}", "error", f"shot {k} ({s['framing']} on {s['subjects']}): {d}", t=t, shot=k)
        dur = s["t1"] - s["t0"]
        short = cmin * 0.75 if s["framing"] != "insert" else 0.6     # an insert reads in a beat
        if dur < short and s.get("beat") not in EXEMPT_SHORT and k != len(shots) - 1:
            R.add("CUT_SHORT", "warn", f"shot {k} lasts {dur:.2f}s", shot=k)
        limit = hold if (s.get("beat") in EXEMPT_LONG or s["framing"] == "establish") else cmax
        if dur > limit + 0.05:
            R.add("CUT_LONG", "error", f"shot {k} lasts {dur:.2f}s (max {limit})", shot=k)
        if s.get("beat") == "exception" and s["framing"] == "two_shot" and C.grammar(s.get("style")) != "locked_deadpan":
            R.add("CAM_STYLE", "error", f"shot {k}: deadpan two-shot must be locked off", shot=k)
        hits = s.get("hits", [])
        booms = [e["t"] for e in plan["sfx"] if e["kind"] in ("boom", "explode", "thud", "crackle")] + \
            [e["t"] for e in plan["rule_events"]]
        for h in hits:
            if not any(abs(h - b) < 0.25 for b in booms):
                R.add("CAM_STYLE", "error", f"shot {k}: shake at {h:.2f}s with no hit under it", shot=k)
    for a, b in zip(shots, shots[1:]):
        if abs(a["t1"] - b["t0"]) > 1e-3:
            R.add("CUT_GAP", "error", f"gap/overlap at {a['t1']:.3f}/{b['t0']:.3f}")
    if shots[0]["t0"] > 1e-3 or abs(shots[-1]["t1"] - plan["duration"]) > 0.05:
        R.add("CUT_GAP", "error", "shots don't cover the whole episode")
    # 180-degree rule between consecutive singles of two different characters
    for k, (a, b) in enumerate(zip(shots, shots[1:])):
        if len(a["subjects"]) != 1 or len(b["subjects"]) != 1 or a["subjects"] == b["subjects"]:
            continue
        if a["framing"] in ("establish", "wide") or b["framing"] in ("establish", "wide"):
            continue
        side = line_side(a, b, world, k)
        if side is not None and side < 0:
            R.add("CONT_180", "warn", f"cut {k}->{k + 1} crosses the line between {a['subjects'][0]} and "
                                      f"{b['subjects'][0]}", t=b["t0"])
    # loop: first and last camera
    c0 = C.solve(shots[0], 0.0, world, 0)
    c1 = C.solve(shots[-1], plan["duration"] - 1e-3, world, len(shots) - 1)
    moved_on = False
    if plan.get("visual_beats"):                 # a story that ends somewhere else cannot loop on the camera
        hero = next(c for c in plan["characters"] if c["role"] == "narrator")
        hp = perf_from_json(hero["perf"])
        moved_on = math.dist(A.root_at(hp, 0.0)[:2], A.root_at(hp, plan["duration"])[:2]) > 2.0
    if plan.get("loop", True) and (math.dist(c0["pos"], c1["pos"]) > 0.1 or math.dist(c0["target"], c1["target"]) > 0.2):
        R.add("LOOP_CAMERA", "warn" if moved_on else "error", f"last frame camera is {math.dist(c0['pos'], c1['pos']):.2f} m from the first")


def check_sightlines(plan, R: Report):
    for c in plan["characters"]:
        p = perf_from_json(c["perf"])
        for t, tgt in p.gaze:
            if tgt is None:
                continue
            r = A.root_at(p, t + 0.8)
            want = math.degrees(math.atan2(tgt[0] - r[0], -(tgt[1] - r[1]))) - r[3]
            want = (want + 180) % 360 - 180
            if abs(want) > 110:
                R.add("ACT_SIGHTLINE", "warn", f"{c['id']} looks {want:.0f} deg behind itself at {t:.2f}s", t=t)


def check_captions(plan, world, R: Report, cfg, layout):
    cc = cfg.get("captions", {})
    bottom, right = 1.0 - cc.get("safe_bottom_frac", 0.20), 1.0 - cc.get("safe_right_frac", 0.15)
    for ch, y in zip(plan["captions"], layout):
        box = (CAPTION_X0, y, CAPTION_X0 + CAPTION_W, y + CAPTION_H)
        if box[3] > bottom + 1e-6 or box[2] > right + 1e-6:
            R.add("CAP_SAFE", "error", f"caption at {ch['t0']:.2f}s leaves the safe zone", t=ch["t0"])
        for t in (ch["t0"], (ch["t0"] + ch["t1"]) / 2):
            for f in face_rects(plan, world, t):
                if _overlap(box, f["rect"]):
                    R.add("CAP_FACE", "error", f"caption at {t:.2f}s covers {f['id']}'s face", t=t)
                    break


def check_frames(plan, frames_dir: Path, R: Report):
    from PIL import Image, ImageStat
    files = sorted(frames_dir.glob("f_*.png"))
    want = plan["frames"]
    if len(files) < want:
        R.add("RENDER_MISSING", "error", f"{len(files)}/{want} frames rendered")
    dark = []
    for f in files[::3]:                                  # every 3rd frame, downsized: cheap and dense
        m = ImageStat.Stat(Image.open(f).convert("L").resize((54, 96))).mean[0]
        if m < 12:
            dark.append(f.name)
    if dark:
        R.add("RENDER_BLACK", "error", f"{len(dark)} sampled frames are near-black (lens blocked?): {dark[:4]}")


def check_visual(ep: Path, plan, R: Report):
    from engine import creature_verbs as CV
    from engine import visual_script as VS
    from engine.director import env_entry
    vs = VS.load(ep)
    if vs is None:
        return
    entry = dict(env_entry(plan["set"]))
    from engine.scene_builder import _location_of_set
    entry.setdefault("location_id", _location_of_set(plan["set"]))
    level = {"SETTING_MISMATCH": "error", "UNMOTIVATED_CUT": "error", "ANCHOR_MISSING": "error",
             "FROZEN_HERO": "error", "AIMLESS_EXTRA": "error", "NO_MOTIVATION": "warn", "MISSING_KEY": "error",
             "BAD_CAMERA": "warn"}
    for pr in VS.validate(vs, entry, plan["set"]):
        R.add(pr["code"], level.get(pr["code"], "warn"), f"{pr['beat']}: {pr['msg']}")
    perfs = {c["id"]: perf_from_json(c["perf"]) for c in plan["characters"]}
    hero = next(c["id"] for c in plan["characters"] if c["role"] == "narrator")
    words = json.loads((ep / "timings.json").read_text())["words"]
    mon = (plan.get("centerpieces") or [None])[0]
    markers = {**{k: v["pos"] for k, v in entry.get("spawns", {}).items()},
               **{k: v["pos"] for k, v in (entry.get("markers") or {}).items()}}
    for vb, b in zip(plan.get("visual_beats", []), [x for x in vs["beats"] if x["beat"] in
                                                     {y["beat"] for y in plan.get("visual_beats", [])}]):
        t0, t1 = vb["t0"], vb["t1"]
        p = perfs[hero]
        r0, r1 = A.root_at(p, t0), A.root_at(p, t1)
        moved = math.dist(r0[:2], r1[:2]) > 0.3 or abs(((r1[3] - r0[3]) + 180) % 360 - 180) > 20
        gest = any(t0 - 0.2 <= a.start <= t1 for a in p.actions)
        if not (moved or gest):
            R.add("FROZEN_HERO", "error", f"{vb['beat']}: {hero} does nothing for {t1 - t0:.1f}s "
                                          f"({vb['hero']} at {vb['hero_anchor']})")
        if mon and vb.get("creature_anchor") and not vb["creature_anchor"].startswith("near:") and t1 > \
                mon.get("visible_from", 0.0):
            a = markers.get(vb["creature_anchor"])
            q = CV.pose(mon, (t0 + t1) / 2)
            if a and vb["creature"] not in ("lean_down_to_eye_level", "point_arm_at") and \
                    math.dist(q["pos"][:2], a[:2]) > 1.5:
                R.add("CREATURE_ANCHOR", "error", f"{vb['beat']}: creature {math.dist(q['pos'][:2], a[:2]):.1f} m "
                                                  f"from {vb['creature_anchor']}")
        trig = vb.get("trigger")
        if trig and vb.get("creature") in VS.EVENT_VERBS:
            w = next((x for x in words if t0 - 0.05 <= x["start"] <= t1 and
                      x["text"].lower().strip(".,!?\"'") == trig), None)
            if w is None:
                R.add("TRIGGER_SYNC", "error", f"{vb['beat']}: trigger word {trig!r} not spoken in the beat")
                continue
            if vb["creature"] == "turn_off_light":
                ts = [e["t"] for e in plan.get("light_events", [])]
            else:
                ts = [v["at"] for v in (mon or {}).get("verbs", []) if v["verb"] in
                      (vb["creature"],)] + [((mon or {}).get(k) or {}).get("at", -9) for k in ("reach",)]
            if not ts or min(abs(t - w["start"]) for t in ts) > 0.15:
                R.add("TRIGGER_SYNC", "error", f"{vb['beat']}: {vb['creature']} not on the word {trig!r} "
                                               f"({w['start']:.2f}s; events {ts[:3]})")
    for e in plan.get("visual_beats", []):
        for x in e.get("extras", []):
            if not x.strip():
                R.add("AIMLESS_EXTRA", "error", f"{e['beat']}: extra without a direction")


def check_physical(plan, R: Report, step: float = 0.1):
    """Bodies never pass through each other or the set: characters keep >= 0.8 m apart (0.9 m target), stay out
    of shelves / counters / carts, the creature's robe stays out of them, no run cycle plays in place, and an
    eye-level lean keeps the faces 1.1 - 1.4 m apart."""
    from engine import creature_verbs as CV
    from engine import pathing as PA
    from engine.director import CREATURE_R, env_entry
    env = env_entry(plan["set"])
    perfs = {c["id"]: perf_from_json(c["perf"]) for c in plan["characters"]}
    roles = {c["id"]: c["role"] for c in plan["characters"]}
    heights = {c["id"]: c.get("h", plan.get("char_h", 2.0)) for c in plan["characters"]}
    segs = {c: A._trajectory(p) for c, p in perfs.items()}
    hard = PA.Obstacles.from_env(env, 0.12)                      # body core inside a shelf / counter / cart
    cast = [c for c in perfs if roles[c] != "extra"]
    seen = set()
    n = int(plan["duration"] / step)
    for k in range(n):
        t = k * step
        pos = {c: A.root_at(perfs[c], t, segs[c]) for c in perfs}
        for i, a in enumerate(cast):
            for b in cast[i + 1:]:
                d = math.dist(pos[a][:2], pos[b][:2])
                if d < 0.8 and ("sep", a, b) not in seen:
                    seen.add(("sep", a, b))
                    R.add("CHAR_COLLISION", "error", f"{a} and {b} {d:.2f} m apart at {t:.1f}s (min 0.8)")
        for c in perfs:
            if not hard.free(pos[c]) and ("blk", c) not in seen:
                seen.add(("blk", c))
                R.add("CHAR_IN_SET", "error" if roles[c] != "extra" else "warn",
                      f"{c} inside a shelf / counter / cart at {t:.1f}s ({pos[c][0]:.2f}, {pos[c][1]:.2f})")
            clip = A.locomotion_at(perfs[c], t, segs[c])
            if clip in ("sprint", "walk"):
                p0, p1 = A.root_at(perfs[c], t - 0.05, segs[c]), A.root_at(perfs[c], t + 0.05, segs[c])
                if math.dist(p0[:2], p1[:2]) / 0.1 < 0.2 and ("tread", c) not in seen:
                    seen.add(("tread", c))
                    R.add("TREADMILL", "error", f"{c} plays '{clip}' in place at {t:.1f}s")
        for e in plan.get("centerpieces", []):
            if t < e.get("visible_from", 0.0):
                continue
            q = CV.pose(e, t)
            r = CREATURE_R.get(e["kind"], 1.0) * e.get("scale", 1.0) * 0.8   # the hem may brush, not sink in
            ring = [(q["pos"][0] + r * math.cos(a), q["pos"][1] + r * math.sin(a)) for a in
                    [j * math.pi / 6 for j in range(12)]] + [q["pos"][:2]]
            if any(not hard.free(p) for p in ring) and ("cp", e["id"], round(t)) not in seen:
                seen.add(("cp", e["id"], round(t)))
                R.add("CREATURE_IN_SET", "error", f"{e['id']} robe inside a shelf / counter at {t:.1f}s "
                                                  f"({q['pos'][0]:.2f}, {q['pos'][1]:.2f})")
    hero = next((c["id"] for c in plan["characters"] if c["role"] == "narrator"), None)
    for e in plan.get("centerpieces", []):
        for v in e.get("verbs", []):
            if v["verb"] != "lean_down_to_eye_level" or v.get("pitch", 24) < 20 or hero is None:
                continue
            end = min([w["at"] for w in e["verbs"] if w["at"] > v["at"] and w["verb"] in
                       ("stand_up", "move_to", "turn_back_and_ignore")] + [plan["duration"]])
            for t in [v["at"] + v.get("dur", 0.8) + 0.1 * j for j in range(0, 40)]:
                if t >= end:
                    break
                r = A.root_at(perfs[hero], t, segs[hero])
                face = (r[0], r[1], r[2] + heights[hero] * 0.86)
                gap = math.dist(CV.eye_point(e, t)[:2], face[:2])
                if not 1.05 <= gap <= 1.45:
                    R.add("LEAN_GAP", "error", f"lean at {v['at']:.1f}s: faces {gap:.2f} m apart at {t:.1f}s "
                                               f"(want 1.1-1.4)")
                    break


def check_props(ep: Path, plan, R: Report):
    """Props the visual script names are really spawned: held ones attached, belt ones placed."""
    from engine import visual_script as VS
    vs = VS.load(ep)
    if vs is None:
        return
    have = {p["id"].replace("held_", ""): {e["do"] for e in p["events"]} for p in plan.get("props", [])}
    for b in vs["beats"]:
        for layer in b["props_and_set_dressing"].values():
            for pr in layer:
                st = pr.get("state")
                if st in ("held", "picked_up") and "attach" not in have.get(pr["id"], set()):
                    R.add("PROP_MISSING", "error", f"{b['beat']}: {pr['id']} should be in the hand")
                if st == "on_belt" and "place" not in have.get(pr["id"], set()):
                    R.add("PROP_MISSING", "error", f"{b['beat']}: {pr['id']} should be on the belt")


def check_audio(ep: Path, R: Report):
    mr = ep / "mix_report.json"
    if not mr.exists():
        return
    lv = json.loads(mr.read_text()).get("levels") or {}
    if not lv:
        return
    g, u = lv.get("bed_between_words_db", 0), lv.get("bed_under_words_db", 0)
    if not -28.5 <= g <= -23.5:
        R.add("AUDIO_BED", "error", f"bed {g} dB under the speech peak between words (want -24..-28)")
    if u > g - 5.5:
        R.add("AUDIO_BED", "error", f"bed only {g - u:.1f} dB ducked under words (want 6-8)")


def check_spatial(plan, R: Report):
    from engine import spatial_solver as SS
    from engine.director import env_entry
    for it in SS.audit_plan(plan, env_entry(plan["set"])):
        R.add(it.pop("code"), it.pop("level"), it.pop("msg"), **it)


def check_cues(ep: Path, plan, R: Report):
    """Beat-locked cues: every light change and punctuation SFX sits on its bound word (start + offset)."""
    from engine.director import CUE_KINDS
    words = {w["id"]: w for w in json.loads((ep / "timings.json").read_text()).get("words", [])}
    half = 0.5 / plan["fps"]
    evs = [("light", e, "t") for e in plan.get("light_events", [])] + \
          [("sfx:" + e["kind"], e, "t") for e in plan["sfx"] if e["kind"] in CUE_KINDS] + \
          [(f"creature:{k}", e[k], "at") for e in plan.get("centerpieces", []) for k in ("raise_lantern", "smile")
           if e.get(k)]
    for name, e, key in evs:
        w = words.get(e.get("word"))
        if w is None:
            R.add("CUE_UNBOUND", "warn", f"{name} at {e[key]:.2f}s is not bound to a spoken word", t=e[key])
            continue
        want = w["start"] + e.get("offset", 0.0)
        if abs(e[key] - want) > half:
            R.add("CUE_SYNC", "error", f"{name} at {e[key]:.3f}s, its word {w['text']!r} + {e.get('offset', 0):.2f}"
                                       f" is {want:.3f}s", t=e[key])


def check_tail(ep: Path, plan, world, R: Report):
    words = json.loads((ep / "timings.json").read_text()).get("words", [])
    if not words:
        return
    end = max(w["end"] for w in words)
    if plan["duration"] - end > 0.5:
        R.add("TAIL_DEAD", "error", f"{plan['duration'] - end:.2f}s after the last word before the loop cut")
    t1, t0 = plan["duration"] - 1e-3, max(0.0, plan["duration"] - 1.0)
    k, sh = C.shot_at(plan["shots"], t1)
    c0, c1 = C.solve(sh, t0, world, k), C.solve(sh, t1, world, k)
    cam = math.dist(c0["pos"], c1["pos"]) + math.dist(c0["target"], c1["target"])
    bodies = max([math.dist(f(t0)["pos"][:2], f(t1)["pos"][:2]) for f in world["subjects"].values()] + [0.0])
    if cam < 0.02 and bodies < 0.05:
        R.add("FROZEN_TAIL", "warn", f"last second: camera moves {cam:.3f} m, bodies {bodies:.3f} m")


# ----------------------------------------------------------------------------- beat audit (contact sheets)
HERO_EXPECT = {                        # visual-script hero action -> plan verbs / postures that show it
    "walking_and_talking": {"walk_to", "run_to"}, "reaching_for_shelf": {"reach_shelf", "pick_up"},
    "backing_away_slowly": {"back_to"}, "hiding_behind_cover": {"crouch"}, "sprinting_away": {"run_to"},
    "looking_up_in_awe": {"nod", "react_shock", "look_up", "gaze"}, "paying_at_checkout": {"place", "flinch"},
}
_REVIEWERS: list = []


def register_reviewer(fn):
    """fn(beat_entry, sheet_paths) -> {"verdict": "ok"|"flag", "note": str} | None. A reviewer (a person
    through sheet_review.json, or a vision model) judges each beat's sheet tiles against its visual_script
    action; a "flag" marks the beat for a single-beat re-render."""
    _REVIEWERS.append(fn)
    return fn


def _sheet_review_file(ep: Path):
    f = ep / "sheet_review.json"
    data = json.loads(f.read_text()) if f.exists() else {}

    def rev(entry, sheets):
        return data.get(entry["beat"])
    return rev


def beat_audit(ep: Path, plan, world, R: Report, per_sheet=12) -> list[dict]:
    from engine import visual_script as VS
    from engine.stage_visual import SCALE_FRAMING
    vs = VS.load(ep)
    if vs is None or not plan.get("visual_beats"):
        return []
    perfs = {c["id"]: perf_from_json(c["perf"]) for c in plan["characters"]}
    hero = next(c["id"] for c in plan["characters"] if c["role"] == "narrator")
    script = {b["beat"]: b for b in vs["beats"]}
    mon = (plan.get("centerpieces") or [None])[0]
    reviewers = [_sheet_review_file(ep)] + _REVIEWERS
    sheets = sorted(ep.glob("sheet_*.jpg"))
    out = []
    for vb in plan["visual_beats"]:
        b = script.get(vb["beat"], {})
        t0, t1 = vb["t0"], vb["t1"]
        flags = []
        # what the script asks vs what the plan does
        hp = perfs[hero]
        did = {a.verb for a in hp.actions if t0 - 0.3 <= a.start < t1} | \
              {n for t, n in hp.postures if t0 - 0.3 <= t < t1}
        if any(t0 - 0.3 <= t < t1 and g is not None for t, g in hp.gaze):
            did.add("gaze")
        did |= {e["do"] for pr in plan.get("props", []) for e in pr["events"] if t0 - 0.3 <= e["t"] < t1}
        act = (b.get("hero_choreography") or {}).get("action")
        want = HERO_EXPECT.get(act)
        if want and not (want & did):
            flags.append({"code": "ACTION_MISMATCH", "level": "warn",
                          "msg": f"hero '{act}' asked; plan does {sorted(did) or 'nothing'}"})
        cv = (b.get("stage_actions") or {}).get("creature_action")
        if cv and mon:
            cdid = {v["verb"] for v in mon.get("verbs", []) if t0 - 0.3 <= v["at"] < t1}
            if cv == "turn_off_light":
                cdid |= {"turn_off_light" for e in plan.get("light_events", []) if t0 <= e["t"] < t1}
            if cv.startswith("watch"):
                cdid.add(cv) if t1 > mon.get("visible_from", 0.0) or cdid else None
            if cv in ("scan_at_register", "reach_over_counter") and mon.get("reach") and t0 <= mon["reach"]["at"] < t1:
                cdid.add(cv)
            if cv not in cdid:
                flags.append({"code": "ACTION_MISMATCH", "level": "warn",
                              "msg": f"creature '{cv}' asked; plan does {sorted(cdid) or 'nothing'}"})
        shots = [(k, s) for k, s in enumerate(plan["shots"]) if s["t0"] < t1 and s["t1"] > t0]
        scale = (b.get("camera_shot") or {}).get("scale")
        wantf = SCALE_FRAMING.get(scale)
        def looks_up(k, s):                    # a low angle: the lens below what it frames, tilted up
            c = C.solve(s, (max(s["t0"], t0) + min(s["t1"], t1)) / 2, world, k)
            return c["target"][2] - c["pos"][2] > 0.2
        if wantf and not any(s["framing"] == wantf or s.get("vs_camera", "").startswith(scale) or
                             (scale == "LOW_ANGLE" and looks_up(k, s)) for k, s in shots):
            flags.append({"code": "ACTION_MISMATCH", "level": "warn",
                          "msg": f"camera {scale} ({wantf}) asked; shots are {[s['framing'] for _, s in shots]}"})
        # framing geometry: each shot's subjects' faces clear of the frame edge
        framing = []
        for k, s in shots:
            tm = (max(s["t0"], t0) + min(s["t1"], t1)) / 2
            cam = C.solve(s, tm, world, k)
            subs = [x for x in s["subjects"] if isinstance(x, str)]
            if s["framing"] in ("ots", "two_ots") and subs:
                subs = subs[1:]                          # the shoulder we look over
            clear = {}
            for sid in subs:
                sub = world["subjects"][sid](tm)
                if sub.get("hidden"):
                    continue
                pr = C.project(cam, C.face_point(sub))
                if pr is None:
                    clear[sid] = None
                else:
                    x, y = (pr[0] + 1) / 2, (1 - pr[1]) / 2
                    clear[sid] = round(min(x, 1 - x, y, 1 - y), 3)
                if s["framing"] not in ("insert", "establish") and (clear[sid] is None or clear[sid] < 0.05):
                    flags.append({"code": "GEO_FRAME_EDGE", "level": "warn", "t": round(tm, 2),
                                  "msg": f"shot {k} ({s['framing']}): {sid}'s face "
                                         f"{'off screen' if clear[sid] is None else f'{clear[sid]:.2f} from the frame edge'}"})
            framing.append({"shot": k, "framing": s["framing"], "t": round(tm, 2), "face_edge_clearance": clear})
        for f in flags:
            R.add(f["code"], f["level"], f"{vb['beat']}: {f['msg']}", **({"t": f["t"]} if "t" in f else {}))
        inside = [i for i in R.items if i.get("t") is not None and t0 - 0.05 <= i["t"] < t1 + 0.05
                  and i["code"] not in ("ACTION_MISMATCH", "GEO_FRAME_EDGE")]
        tiles = [{"sheet": f"sheet_{k // per_sheet + 1:02d}.jpg", "tile": k % per_sheet + 1, "shot": k}
                 for k, s in shots if t0 - 0.2 <= (s["t0"] + s["t1"]) / 2 <= t1 + 0.3]
        entry = {"beat": vb["beat"], "t0": round(t0, 3), "t1": round(t1, 3), "spoken": b.get("spoken", ""),
                 "asks": {"hero": act, "creature": cv, "camera": scale, "trigger": vb.get("trigger"),
                          "props": vb.get("props", [])},
                 "plan": {"hero": sorted(did), "shots": [s["framing"] for _, s in shots]},
                 "framing": framing, "sheet_tiles": tiles,
                 "flags": flags + [{k: i[k] for k in ("code", "level", "msg")} for i in inside]}
        review = None
        for rv in reviewers:
            review = rv(entry, sheets) or review
        entry["review"] = review or {"verdict": "pending"}
        bad = [f for f in entry["flags"] if f["level"] == "error"] or \
              (review or {}).get("verdict") == "flag" or any(f["code"] == "ACTION_MISMATCH" for f in flags)
        entry["rerender"] = bool(bad)
        if bad:
            entry["rerender_cmd"] = (f"python -m engine.make_short {ep} --preview {max(0.0, t0 - 0.3):.2f} "
                                     f"{min(plan['duration'], t1 + 0.3):.2f}")
        out.append(entry)
    return out


def validate(ep: Path, frames: Path | None = None, picks=None) -> dict:
    plan = json.loads((ep / "plan.json").read_text())
    if picks:
        plan["shots"] = apply_picks(plan["shots"], plan["variants"], picks)
    cfg = _cfg()
    world = world_from_plan(plan)
    R = Report()
    check_continuity(plan, R, plan["fps"])
    check_camera(plan, world, R, cfg)
    check_sightlines(plan, R)
    layout = caption_layout(plan, world, cfg)
    check_captions(plan, world, R, cfg, layout)
    check_visual(ep, plan, R)
    check_physical(plan, R)
    check_props(ep, plan, R)
    check_audio(ep, R)
    check_spatial(plan, R)
    check_cues(ep, plan, R)
    check_tail(ep, plan, world, R)
    if frames is not None and frames.exists():
        check_frames(plan, frames, R)
    beats = beat_audit(ep, plan, world, R)
    spatial = plan.get("spatial", [])
    rep = {"episode": plan.get("episode"), "errors": len(R.errors),
           "warnings": len([i for i in R.items if i["level"] == "warn"]), "items": R.items,
           "spatial": {"summary": _spatial_summary(spatial), "records": spatial},
           "cues": plan.get("light_cues", []),
           "beats": beats, "rerender_beats": [b["beat"] for b in beats if b["rerender"]],
           "caption_y": layout}
    (ep / "qa_report.json").write_text(json.dumps(rep, indent=1))
    return rep


def _spatial_summary(records):
    out: dict = {}
    for r in records:
        d = out.setdefault(r["kind"], {"solved": 0, "adjusted": 0, "failed": 0})
        d[r["status"]] += 1
    return out


def print_beats(rep):
    print("spatial constraints:")
    for kind, d in rep["spatial"]["summary"].items():
        print(f"  {kind:20s} solved {d['solved']}  adjusted {d['adjusted']}  failed {d['failed']}")
    for r in rep["spatial"]["records"]:
        m = ", ".join(f"{k} {v:.2f}" if isinstance(v, float) else f"{k} {v}" for k, v in r["metrics"].items())
        print(f"    {r['t']:6.2f}s {r['kind']:19s} {r['subject']} -> {r['target']} [{r['status']}] {m}")
    print("cues:")
    for c in rep["cues"]:
        print(f"  {c['t']:6.2f}s {c['target']:16s} {c['state']:8s} word {c.get('word') or '-'}")
    print("beats:")
    for b in rep["beats"]:
        tiles = ", ".join(f"{x['sheet'][6:8]}#{x['tile']}" for x in b["sheet_tiles"])
        state = "RE-RENDER" if b["rerender"] else "ok"
        print(f"  {b['beat']} {b['t0']:5.2f}-{b['t1']:5.2f}s {state:9s} hero {b['asks']['hero']}, creature "
              f"{b['asks']['creature'] or '-'}, cam {b['asks']['camera']} | shots {'/'.join(b['plan']['shots'])} "
              f"| tiles {tiles} | review {b['review']['verdict']}")
        for f in b["flags"]:
            print(f"      [{f['level']}] {f['code']}: {f['msg']}")
        if b.get("rerender_cmd"):
            print(f"      {b['rerender_cmd']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode")
    ap.add_argument("--frames", default=None)
    ap.add_argument("--pick", action="append", default=[])
    ap.add_argument("--beats", action="store_true", help="print the spatial solve and the per-beat audit")
    a = ap.parse_args(argv)
    picks = {k: int(v) for k, v in (p.split("=") for p in a.pick)}
    ep = Path(a.episode)
    rep = validate(ep, Path(a.frames) if a.frames else None, picks)
    print(f"QA {ep.name}: {rep['errors']} errors, {rep['warnings']} warnings")
    if a.beats:
        print_beats(rep)
    for i in rep["items"][:40]:
        print(f"  [{i['level']}] {i['code']}: {i['msg']}")
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
