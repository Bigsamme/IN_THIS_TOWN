"""The dual script: what is HEARD (voice_script) and what is SEEN (visual_script), beat by beat.

The narration says "behind the counter", "the lights had gone out", "I ran": the picture has to show exactly
that, in that place, on that word. visual_script.json is the contract between the writer and the director:

  {"episode", "format", "locations": [{location_id, setting_type, set_id}],
   "beats": [{
     "beat", "kind", "lines": [ids], "spoken": "...",
     "location_id", "setting_type": interior | exterior_street | threshold, "transition": bool,
     "camera_shot": {"scale": MCU|MS|WS|OTS|LOW_ANGLE|HIGH_ANGLE,
                     "movement": static_locked|subtle_drift|whip_pan|punch_in|follow_track, "subject"},
     "hero_choreography": {"character_id", "action", "position_anchor", "facing_target", "relative_to_threat",
                           "motivation_why"},
     "other_cast_choreography": [{"character_id", "action", "position_anchor", "facing_target",
                                  "direction_of_motion", "motivation_why"}],
     "background_extras_motion": [{"who", "path": [anchor, anchor], "direction", "why"}],
     "props_and_set_dressing": {"foreground": [...], "midground": [...], "background": [...]},
        each prop {"id", "where": "SURF_x | LOC_x | floor:ANCHOR", "state": held|moved|interacted|static}
     "stage_actions": {"hero_action", "hero_position_anchor", "creature_action", "creature_anchor",
                       "trigger_word"}}]}

Pure Python (no bpy, no network): the template writer below derives a complete visual script from the voice
script with keyword rules, so the pipeline never waits on an LLM; validate() is what the director and QA
enforce. A visual script written by hand (or by Claude) in the same shape is used as is.

    python -m engine.visual_script episodes/<slug>          # (re)write voice_script.* and visual_script.*
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_MANIFEST = ROOT / "cinematic" / "assets" / "environments" / "environments_manifest.json"

SCALES = ("MCU", "MS", "WS", "OTS", "LOW_ANGLE", "HIGH_ANGLE")
MOVES = ("static_locked", "subtle_drift", "whip_pan", "punch_in", "follow_track")
SETTING_TYPES = ("interior", "exterior_street", "threshold")

# location_id -> setting type, the words that put the story there, the procedural set that stages it
LOCATIONS = {
    "supermarket": {"setting_type": "interior", "set": "supermarket_interior",
                    "words": ["supermarket", "grocery", "grocery store", "aisle", "checkout", "cashier", "cereal",
                              "freezer", "shopping cart", "deli", "register", "store"]},
    "mall": {"setting_type": "interior", "set": "abandoned_mall", "words": ["mall", "escalator", "food court"]},
    "subway": {"setting_type": "interior", "set": "subway_platform",
               "words": ["subway", "train", "platform", "tracks", "commute"]},
    "porch": {"setting_type": "threshold", "set": "snowy_cabin_woods",
              "words": ["porch", "doorstep", "front door", "cabin"]},
    "lighthouse": {"setting_type": "exterior_street", "set": "cliff_lighthouse",
                   "words": ["lighthouse", "cliff", "beam"]},
    "lake": {"setting_type": "exterior_street", "set": "lakeside_campsite",
             "words": ["lake", "campsite", "camp", "tent", "campfire"]},
    "graveyard": {"setting_type": "exterior_street", "set": "graveyard_chapel",
                  "words": ["graveyard", "grave", "cemetery", "chapel", "church"]},
    "school": {"setting_type": "exterior_street", "set": "school_courtyard",
               "words": ["school", "classroom", "teacher", "homework"]},
    "diner": {"setting_type": "exterior_street", "set": "neon_diner_street",
              "words": ["diner", "waitress", "pancake", "burger"]},
    "farm": {"setting_type": "exterior_street", "set": "barn_cornfield",
             "words": ["farm", "barn", "corn", "scarecrow"]},
    "street": {"setting_type": "exterior_street", "set": "suburban_cul_de_sac",
               "words": ["street", "neighbor", "neighbour", "sidewalk", "driveway", "house"]},
}
DEFAULT_LOCATION = "street"
# a new place in the narration only moves the picture when the line actually goes there
TRANSITION_WORDS = ("went to", "walked into", "walked to", "ran to", "ran into", "drove to", "back at", "arrived",
                    "got to", "headed to", "into the", "inside the", "out of the", "outside the", "back to")

# per location: where things happen (manifest markers / spawns of its set)
ANCHORS = {
    "supermarket": {"home": "LOC_FRONT_LANE", "threat": "INDOOR_BEHIND_COUNTER", "cover": "AISLE_02_MID",
                    "far": "AISLE_02_END", "exit": "ENTRANCE_DOORS", "counter": "CHECKOUT_COUNTER", "belt": "SURF_CHECKOUT_2",
                    "cover_props": ["COVER_CART_02"],
                    "aisles": ["AISLE_01_MID", "AISLE_02_MID", "AISLE_03_MID"], "side": "FREEZER_AISLE",
                    "back": "DELI_COUNTER", "indoor": "INDOOR_BEHIND_DELI",
                    "lanes": [["LANE_FRONT_A", "LANE_FRONT_B"], ["LANE_AISLE_01_A", "LANE_AISLE_01_B"],
                              ["LANE_BACK_A", "LANE_BACK_B"]]},
}

HERO_ACTIONS = {   # action: words that trigger it (checked in order; first hit wins)
    "sprinting_away": ["ran", "run", "running", "sprinted", "fled", "bolted", "escape"],
    "hammering_on_glass": ["banged", "bang", "pounded", "hammered", "knocked", "glass"],
    "paying_at_checkout": ["scanned", "paid", "rang up", "at the checkout"],
    "hiding_behind_cover": ["hid", "hide", "hiding", "ducked", "behind the shelf", "behind the cart"],
    "crouching_under_train": ["under the train", "crawled", "crouched"],
    "climbing_stairs": ["stairs", "climbed", "upstairs"],
    "looking_up_in_awe": ["huge", "giant", "towered", "looked up", "tall", "ceiling"],
    "backing_away_slowly": ["slowly", "backed", "step back", "stepped back"],
    "pushing_cart": ["cart", "trolley", "pushing"],
    "reaching_for_shelf": ["grabbed", "reached", "shelf", "picked up", "cereal", "milk"],
    "pointing_at_threat": ["pointed", "pointing"],
}
HERO_DEFAULT = {"hook": "walking_and_talking", "rule": "pointing_at_sign", "exception": "turning_to_look",
                "arrival": "walking_and_talking", "escalation": "backing_away_slowly", "gags": "turning_to_look",
                "slip": "reaching_for_shelf", "mystery": "backing_away_slowly", "twist": "looking_up_in_awe",
                "reveal": "looking_up_in_awe", "punchline": "shrugging_to_camera", "loop": "walking_and_talking"}
FROZEN = {"", "standing", "standing_still", "idle", "frozen", "static", "none"}

CREATURE_ACTIONS = {
    "turn_off_light": ["gone out", "went out", "lights out", "turned off", "switched off", "dark"],
    "emerge_from_water": ["rose", "surfaced", "came up out of", "out of the water", "emerged"],
    "lean_down_to_eye_level": ["leaned down", "bent down", "eye level", "leaned in", "crouched down"],
    "point_arm_at": ["pointed at", "pointed its", "pointing at"],
    "turn_back_and_ignore": ["turned its back", "ignored", "turned away", "walked away"],
    "guard_porch_facing_out": ["guarding", "guard", "on the porch", "stood watch"],
    "scan_at_register": ["scanned", "rang up"],
    "reach_over_counter": ["reached over", "over the counter"],
    "watch_from_behind_counter": ["behind the counter", "watching", "staring", "waiting"],
}
CREATURE_WORDS = ("it", "thing", "creature", "monster", "something", "eyes", "shape", "figure", "clerk",
                  "cashier", "shadow")
CREATURE_ENTRY_KINDS = ("exception", "escalation", "gags", "slip", "mystery", "twist", "reveal", "punchline")

CAMERA_FOR = {   # hero action -> (scale, movement)
    "sprinting_away": ("WS", "follow_track"), "hammering_on_glass": ("MS", "punch_in"),
    "hiding_behind_cover": ("WS", "static_locked"), "crouching_under_train": ("LOW_ANGLE", "static_locked"),
    "climbing_stairs": ("WS", "follow_track"), "looking_up_in_awe": ("LOW_ANGLE", "punch_in"),
    "backing_away_slowly": ("WS", "subtle_drift"), "pushing_cart": ("WS", "follow_track"),
    "reaching_for_shelf": ("MS", "subtle_drift"), "pointing_at_threat": ("OTS", "whip_pan"),
    "walking_and_talking": ("MS", "follow_track"), "pointing_at_sign": ("MCU", "static_locked"),
    "paying_at_checkout": ("OTS", "static_locked"),
    "turning_to_look": ("MS", "whip_pan"), "shrugging_to_camera": ("MCU", "static_locked"),
}
EXTRAS = {   # per location: purposeful background motion (who, from, to, direction, why); two per beat, rotating
    "supermarket": [("shopper with a basket", "LANE_AISLE_01_A", "LANE_AISLE_01_B", "north up aisle 1",
                     "looking for the bread at the back"),
                    ("night stocker", "LANE_BACK_B", "LANE_BACK_A", "west along the back lane",
                     "wheeling boxes to the empty shelves"),
                    ("tired dad", "LANE_FRONT_A", "LANE_FRONT_B", "east toward the doors",
                     "paid and heading out to the car")],
}
# creature verbs that happen ON a word (the director times them to it); the rest are states
EVENT_VERBS = ("turn_off_light", "emerge_from_water", "lean_down_to_eye_level", "point_arm_at",
               "turn_back_and_ignore", "scan_at_register", "reach_over_counter")
# verbs that bring the creature to the hero (it leans down to THEIR eye level)
APPROACH_VERBS = ("lean_down_to_eye_level", "point_arm_at")
NUMBERS = {"one": 1, "two": 2, "three": 3, "1": 1, "2": 2, "3": 3}
DRESSING = {
    "supermarket": {"midground": [{"id": "shopping_cart", "where": "floor:AISLE_02_MID", "state": "static"},
                                  {"id": "checkout_register", "where": "SURF_CHECKOUT_1", "state": "static"}],
                    "background": [{"id": "freezer_doors", "where": "LOC_FREEZER_AISLE", "state": "static"},
                                   {"id": "wet_floor_sign", "where": "floor:LOC_FRONT_LANE", "state": "static"}]},
}
COVER_PROPS = {"shopping_cart"}
GRAB_WORDS = ("grabbed", "picked up", "last box")
PROPS_HELD = {"cereal": "cereal_box", "milk": "milk_carton", "basket": "basket", "cart": "shopping_cart",
              "coffee": "coffee_cup", "soda": "soda_can", "flashlight": "flashlight", "phone": "phone"}


# ----------------------------------------------------------------------------- proofreading
def proofread(text: str, first_person: bool = True) -> tuple[str, list[str]]:
    """Mechanical fixes a TTS voice would read out wrong. Returns (text, fixes)."""
    fixes, t = [], text
    rules = [
        # "It was 15 when..." in a first-person story means "I was 15"
        (r"\bIt was (\d{1,2})\b(?=\s*(?:,|\.|!|\?|when|and|years old|$|the (?:summer|year|day|night|time|first)))",
         r"I was \1", first_person),
        (r"\b(the|a|an|to|of|and|in|on|is|it|was|my|i)\s+\1\b", r"\1", True),   # "the the"
        (r"(?<![A-Za-z'])i(?![A-Za-z'])", "I", True),            # lone lower-case i
        (r"\s+([,.!?;:])", r"\1", True),                          # space before punctuation
        (r"([,.!?;:])(?=[A-Za-z])", r"\1 ", True),                # missing space after punctuation
        (r"\s{2,}", " ", True),
    ]
    for pat, rep, on in rules:
        if not on:
            continue
        new = re.sub(pat, rep, t, flags=re.I if pat.startswith(r"\b(the") else 0)
        if new != t:
            fixes.append(f"{pat} -> {rep}")
            t = new
    t = t.strip()
    if t and t[0].islower():
        t, _ = t[0].upper() + t[1:], fixes.append("capitalised")
    if t and t[-1] not in ".!?\"'…":
        t += "."
        fixes.append("end punctuation")
    return t, fixes


def dedupe_ending(lines: list[dict]) -> list[str]:
    """The final words must be said once: a last line that repeats the end of the line before it, or that ends
    by repeating its own last phrase ("gone out, gone out."), is cut back. Edits lines in place."""
    fixes = []
    if not lines:
        return fixes
    last = lines[-1]
    words = last["text"].split()
    for n in (4, 3, 2):                                       # "...had gone out gone out." -> "...had gone out."
        if len(words) >= 2 * n:
            a = [_norm(w) for w in words[-2 * n:-n]]
            b = [_norm(w) for w in words[-n:]]
            if a == b and all(a):
                last["text"] = " ".join(words[:-n]).rstrip(",;") + "."
                fixes.append(f"{last['id']}: repeated last {n} words removed")
                break
    if len(lines) > 1:
        prev = [_norm(w) for w in lines[-2]["text"].split()]
        cur = [_norm(w) for w in last["text"].split()]
        if cur and len(cur) <= len(prev) and prev[-len(cur):] == cur:
            fixes.append(f"{last['id']}: repeats the end of {lines[-2]['id']} (dropped)")
            lines.pop()
    return fixes


def _norm(w: str) -> str:
    return re.sub(r"[^a-z0-9']", "", w.lower())


# ----------------------------------------------------------------------------- the template writer
def _has(text: str, phrase: str) -> bool:
    return re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", text) is not None


def find_location(text: str) -> str | None:
    low = text.lower()
    best = None
    for lid, spec in LOCATIONS.items():
        for w in spec["words"]:
            m = re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), lid)
    return best[1] if best else None


def _hero_action(text: str, kind: str) -> str:
    low = text.lower()
    for act, words in HERO_ACTIONS.items():
        if any(_has(low, w) for w in words):
            return act
    return HERO_DEFAULT.get(kind, "walking_and_talking")


def _creature_action(text: str) -> tuple[str | None, str | None]:
    low = text.lower()
    for act, words in CREATURE_ACTIONS.items():
        for w in words:
            if _has(low, w):
                return act, w.split()[-1]                    # trigger word = last word of the phrase ("out")
    return None, None


def build(script: dict, set_entry: dict | None = None) -> tuple[dict, dict]:
    """(voice_script, visual_script) from a script.json dict. Proofreads the spoken lines (in a copy)."""
    lines = [dict(l) for l in script["lines"]]
    first_person = any(re.search(r"\b(I|my|me)\b", l["text"]) for l in lines)
    fixes = []
    for l in lines:
        new, f = proofread(l["text"], first_person)
        if f:
            fixes.append({"line": l["id"], "before": l["text"], "after": new, "rules": f})
        l["text"] = new
    for f in dedupe_ending(lines):
        fixes.append({"line": "end", "rules": [f]})
    voice = {"episode": script.get("title"), "format": script.get("format"), "lines": lines, "proofread": fixes}

    cast = script.get("cast", [])
    hero = next((c["id"] for c in cast if c["role"] == "narrator"), cast[0]["id"] if cast else "narrator")
    others = [c for c in cast if c["id"] != hero]
    by_beat: dict[str, list] = {}
    for l in lines:
        by_beat.setdefault(l["beat"], []).append(l)
    # the opening location is the first place the narration names (default: street); a later place only takes
    # over when a line goes there (TRANSITION_WORDS); otherwise it is a memory or a mention, never a cut
    first_loc = next((find_location(l["text"]) for l in lines if find_location(l["text"])), None)
    first_loc = first_loc or (set_entry or {}).get("location_id") or DEFAULT_LOCATION
    loc, creature_on, hero_anchor = first_loc, False, None
    beats, locations = [], [first_loc]
    for b in script["beats"]:
        bl = by_beat.get(b["id"], [])
        spoken = " ".join(l["text"] for l in bl)
        low = spoken.lower()
        named = find_location(spoken)
        transition = bool(named and named != loc and any(w in low for w in TRANSITION_WORDS))
        if transition:
            loc = named
            locations.append(loc)
        spec = LOCATIONS.get(loc, LOCATIONS[DEFAULT_LOCATION])
        A = ANCHORS.get(loc, {})
        kind = b["kind"]
        hero_act = _hero_action(spoken, kind)
        c_act, trig = _creature_action(spoken)
        if kind in ("hook", "rule") and c_act not in ("emerge_from_water", "turn_off_light"):
            c_act, trig = None, None                         # the hook names the rule; the creature comes later
        if c_act or (kind in CREATURE_ENTRY_KINDS and any(_has(low, w) for w in CREATURE_WORDS)):
            creature_on = True
        if creature_on and not c_act:
            c_act = "watch_from_behind_counter" if spec["setting_type"] == "interior" else "stalk_closer"
        if c_act not in EVENT_VERBS:
            trig = None
        aisle = re.search(r"aisle (one|two|three|[123])", low)
        aisle_anchor = f"AISLE_0{NUMBERS[aisle.group(1)]}_MID" if aisle and A.get("aisles") else None
        moved = {"sprinting_away": A.get("exit"), "hiding_behind_cover": aisle_anchor or A.get("cover"),
                 "backing_away_slowly": A.get("far"), "pushing_cart": aisle_anchor or A.get("cover"),
                 "reaching_for_shelf": aisle_anchor or (hero_anchor if hero_anchor in A.get("aisles", [])
                                                        else (A.get("aisles") or [None])[0]),
                 "hammering_on_glass": A.get("exit"), "paying_at_checkout": A.get("counter"),
                 "walking_and_talking": aisle_anchor}.get(hero_act)
        hero_anchor = moved or hero_anchor or A.get("home", "spawn_0")   # no reason to move: stay put
        threat = A.get("threat") if creature_on else None
        if c_act in ("turn_back_and_ignore", "guard_porch_facing_out"):
            threat = A.get("indoor", threat)
        if c_act in APPROACH_VERBS:
            threat = f"near:{hero_anchor}"                   # it comes to the hero
        rel = ("far" if hero_act in ("sprinting_away", "backing_away_slowly") else
               "behind_cover" if hero_act == "hiding_behind_cover" else "near") if threat else "none"
        scale, move = CAMERA_FOR.get(hero_act, ("MS", "subtle_drift"))
        if kind in ("twist", "reveal") and creature_on:
            scale, move = "LOW_ANGLE", "punch_in"
        subject = "creature" if kind in ("twist", "reveal") and creature_on else hero
        props = {k: list(v) for k, v in DRESSING.get(loc, {}).items()}
        held = next((pid for w, pid in PROPS_HELD.items() if _has(low, w)), None)
        if held in COVER_PROPS:                              # "hid behind the shopping cart": cover, not carried
            props.setdefault("foreground", []).insert(0, {"id": held, "where": f"cover:{hero_anchor}",
                                                          "state": "cover", "between": [hero, "creature"]})
        elif held and hero_act == "paying_at_checkout":      # "scanned my cereal": on the belt, not in the hand
            props.setdefault("foreground", []).insert(0, {"id": held, "where": f"surface:{A.get('belt', 'counter')}",
                                                          "state": "on_belt"})
        elif held:
            grab = any(_has(low, w) for w in GRAB_WORDS)
            props.setdefault("foreground", []).insert(0, {"id": held, "where": f"held:{hero}",
                                                          "state": "picked_up" if grab else "held"})
        pool = EXTRAS.get(loc, [])
        extras = [{"who": who, "path": [a, b2], "direction": d, "why": why}
                  for who, a, b2, d, why in (pool[(len(beats) + k) % len(pool)] for k in range(min(2, len(pool))))]
        other = []
        for i, c in enumerate(others):
            name = c["id"].lower()
            speaks = any(l.get("speaker") == c["role"] for l in bl) or _has(low, name)
            with_hero = speaks and hero_act == "hiding_behind_cover"
            other.append({"character_id": c["id"],
                          "action": ("hiding_beside_hero" if with_hero else "talking_to_hero") if speaks else
                          ("staring_at_threat" if creature_on and kind in ("twist", "reveal") else
                           "stocking_shelves"),
                          "position_anchor": hero_anchor if with_hero else _pick_spot(A, i + 1),
                          "facing_target": hero if speaks else ("creature" if creature_on and kind in
                                                                ("twist", "reveal") else "shelf"),
                          "direction_of_motion": "to the hero's side" if with_hero else
                          ("toward hero" if speaks else "along the shelf"),
                          "motivation_why": "hiding with the narrator, warning them" if with_hero else
                          ("answering the narrator" if speaks else
                           ("she saw it too" if creature_on and kind in ("twist", "reveal")
                            else "on shift, stocking shelves"))})
        beats.append({
            "beat": b["id"], "kind": kind, "lines": [l["id"] for l in bl], "spoken": spoken,
            "location_id": loc, "setting_type": spec["setting_type"], "transition": transition,
            "mentioned_location": named if named and named != loc else None,
            "camera_shot": {"scale": scale, "movement": move, "subject": subject},
            "hero_choreography": {"character_id": hero, "action": hero_act, "position_anchor": hero_anchor,
                                  "facing_target": "creature" if threat and kind in ("twist", "reveal")
                                  else ("exit" if hero_act == "sprinting_away" else "camera"),
                                  "relative_to_threat": rel,
                                  "motivation_why": _why(hero_act, kind, creature_on)},
            "other_cast_choreography": other,
            "background_extras_motion": extras,
            "props_and_set_dressing": props,
            "stage_actions": {"hero_action": hero_act, "hero_position_anchor": hero_anchor,
                              "creature_action": c_act, "creature_anchor": threat, "trigger_word": trig},
        })
    visual = {"episode": script.get("title"), "format": script.get("format"),
              "locations": [{"location_id": l, "setting_type": LOCATIONS[l]["setting_type"],
                             "set_id": LOCATIONS[l]["set"]} for l in dict.fromkeys(locations)],
              "beats": beats}
    return voice, visual


def _pick_spot(A: dict, i: int) -> str:
    spots = A.get("aisles") or [A.get("home", "spawn_1")]
    return spots[min(i, len(spots) - 1)]


def _why(act: str, kind: str, threat: bool) -> str:
    return {
        "sprinting_away": "it is coming and the doors are the only way out",
        "hammering_on_glass": "the doors are locked and someone outside might hear",
        "hiding_behind_cover": "it must not see them",
        "backing_away_slowly": "running would make it notice" if threat else "something feels wrong",
        "looking_up_in_awe": "it is far bigger than anyone said",
        "reaching_for_shelf": "they still came here to shop",
        "pushing_cart": "acting normal is the rule",
        "walking_and_talking": "showing the viewer around their town",
        "pointing_at_sign": "the rule is written right there",
        "turning_to_look": "a sound behind them",
        "shrugging_to_camera": "letting the viewer in on the joke",
        "pointing_at_threat": "making the viewer look",
        "paying_at_checkout": "pretending this is a normal night at the till",
    }.get(act, f"the {kind} beat needs it")


# ----------------------------------------------------------------------------- validation
def validate(visual: dict, set_entry: dict | None = None, set_id: str | None = None) -> list[dict]:
    """[{code, beat, msg}] for every broken promise. Codes: MISSING_KEY, FROZEN_HERO, NO_MOTIVATION,
    AIMLESS_EXTRA, UNMOTIVATED_CUT, BAD_CAMERA, SETTING_MISMATCH, ANCHOR_MISSING."""
    out = []
    need = ("location_id", "setting_type", "camera_shot", "hero_choreography", "other_cast_choreography",
            "background_extras_motion", "props_and_set_dressing", "stage_actions")
    prev = None
    anchors = set()
    if set_entry:
        anchors = set(set_entry.get("spawns", {})) | set(set_entry.get("markers", {}))
    for b in visual.get("beats", []):
        bid = b.get("beat")
        for k in need:
            if k not in b:
                out.append({"code": "MISSING_KEY", "beat": bid, "msg": f"no {k}"})
        hc = b.get("hero_choreography", {})
        if hc.get("action", "") in FROZEN:
            out.append({"code": "FROZEN_HERO", "beat": bid, "msg": f"hero action {hc.get('action')!r}"})
        if not hc.get("motivation_why"):
            out.append({"code": "NO_MOTIVATION", "beat": bid, "msg": "hero has no motivation_why"})
        for o in b.get("other_cast_choreography", []):
            if not o.get("motivation_why"):
                out.append({"code": "NO_MOTIVATION", "beat": bid, "msg": f"{o.get('character_id')} unmotivated"})
        for e in b.get("background_extras_motion", []):
            if not e.get("why") or len(e.get("path", [])) < 2 or not e.get("direction"):
                out.append({"code": "AIMLESS_EXTRA", "beat": bid, "msg": f"{e.get('who')} walks with no reason"})
        cs = b.get("camera_shot", {})
        if cs.get("scale") not in SCALES or cs.get("movement") not in MOVES:
            out.append({"code": "BAD_CAMERA", "beat": bid, "msg": f"{cs}"})
        loc = b.get("location_id")
        if prev is not None and loc != prev and not b.get("transition"):
            out.append({"code": "UNMOTIVATED_CUT", "beat": bid,
                        "msg": f"jumps {prev} -> {loc} without the narration going there (flashback?)"})
        prev = loc
        if set_entry is not None:
            st = set_entry.get("setting_type", "exterior_street")
            # interior vs outdoors is what must never be wrong; a threshold (porch, doorstep) plays on an
            # exterior set that has the doorway in it
            if (b.get("setting_type") == "interior") != (st == "interior") or (set_entry.get("location_id") and
                                               set_entry["location_id"] != loc):
                out.append({"code": "SETTING_MISMATCH", "beat": bid,
                            "msg": f"script says {loc} [{b.get('setting_type')}], set {set_id} is "
                                   f"{set_entry.get('location_id', '?')} [{st}]"})
            sa = b.get("stage_actions", {})
            for a in (sa.get("hero_position_anchor"), sa.get("creature_anchor"),
                      hc.get("position_anchor")):
                a = a[5:] if a and a.startswith("near:") else a
                if a and anchors and a not in anchors:
                    out.append({"code": "ANCHOR_MISSING", "beat": bid, "msg": f"{a} is not a marker of {set_id}"})
    return out


# ----------------------------------------------------------------------------- files
def voice_text(voice: dict) -> str:
    return "\n".join(f"[{l['beat']} {l['speaker']}] " + ("[TWIST] " if l.get("twist") else "") + l["text"]
                     for l in voice["lines"]) + "\n"


def visual_markdown(visual: dict) -> str:
    out = [f"# Visual script: {visual.get('episode')}", ""]
    for b in visual["beats"]:
        h, sa, cs = b["hero_choreography"], b["stage_actions"], b["camera_shot"]
        tag = "INTERIOR" if b["setting_type"] == "interior" else b["setting_type"].upper()
        out += [f"## {b['beat']} {b['kind']} - {b['location_id']} [{tag}]" + (" (transition)" if b["transition"]
                                                                              else ""),
                f"> {b['spoken']}", "",
                f"- **Camera:** {cs['scale']} / {cs['movement']} on {cs['subject']}",
                f"- **Hero ({h['character_id']}):** {h['action']} at {h['position_anchor']}, facing "
                f"{h['facing_target']}, threat: {h['relative_to_threat']} - *{h['motivation_why']}*"]
        if sa.get("creature_action"):
            out.append(f"- **Creature:** {sa['creature_action']} at {sa['creature_anchor']}"
                       + (f", on the word \"{sa['trigger_word']}\"" if sa.get("trigger_word") else ""))
        for o in b["other_cast_choreography"]:
            out.append(f"- **{o['character_id']}:** {o['action']} at {o['position_anchor']}, "
                       f"{o['direction_of_motion']} - *{o['motivation_why']}*")
        for e in b["background_extras_motion"]:
            out.append(f"- **Extra ({e['who']}):** {' -> '.join(e['path'])}, {e['direction']} - *{e['why']}*")
        for layer, items in b["props_and_set_dressing"].items():
            if items:
                out.append(f"- **Props {layer}:** " + ", ".join(f"{p['id']} ({p['where']}, {p['state']})"
                                                               for p in items))
        out.append("")
    return "\n".join(out)


def write(ep: Path, script: dict | None = None, set_entry: dict | None = None) -> tuple[dict, dict]:
    script = script or json.loads((ep / "script.json").read_text(encoding="utf-8"))
    voice, visual = build(script, set_entry)
    fixed = {l["id"]: l["text"] for l in voice["lines"]}
    if [l["text"] for l in script["lines"]] != [fixed.get(l["id"]) for l in script["lines"]]:
        script["lines"] = [dict(l, text=fixed[l["id"]]) for l in script["lines"] if l["id"] in fixed]
        (ep / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    (ep / "voice_script.json").write_text(json.dumps(voice, indent=1, ensure_ascii=False), encoding="utf-8")
    (ep / "voice_script.txt").write_text(voice_text(voice), encoding="utf-8")
    (ep / "visual_script.json").write_text(json.dumps(visual, indent=1, ensure_ascii=False), encoding="utf-8")
    (ep / "visual_script.md").write_text(visual_markdown(visual), encoding="utf-8")
    return voice, visual


def load(ep: Path) -> dict | None:
    p = ep / "visual_script.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode")
    a = ap.parse_args(argv)
    ep = Path(a.episode)
    voice, visual = write(ep)
    probs = validate(visual)
    print(f"{ep}/visual_script.json: {len(visual['beats'])} beats, locations "
          f"{[l['location_id'] for l in visual['locations']]}; {len(voice['proofread'])} proofread fixes; "
          f"{len(probs)} problems")
    for p in probs:
        print(f"  {p['code']} {p['beat']}: {p['msg']}")
    return 0 if not probs else 1


if __name__ == "__main__":
    sys.exit(main())
