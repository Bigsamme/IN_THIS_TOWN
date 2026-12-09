"""script.json + timings.json -> plan.json: who stands where, who does what on which word, every shot, prop,
rule event, caption, sound cue and the continuity timeline. Pure Python (no bpy); render_episode.py executes it.

Staging ideas built in (all anchored to word ids from timings.json, never to guessed times):
  * Rule of three: the three escalation gags get odd -> worse -> absurd rule events (1, 2, then 5 props at a bigger
    scale), tighter framing each time (medium -> medium_close -> close) and a snappier cut rhythm (1, 2, 3 cuts).
  * Deadpan contrast: townsfolk stay calm (bored/neutral faces, low energy, static locked-off camera) while the rule
    happens next to them; the narrator over-reacts. Leading into the twist the narrator goes deadpan too.
  * Partial reveals (mystery): a shadow across the ground, a limb at the frame edge, wide eyes with a catchlight,
    then the full reveal.
  * Props with stakes: the narrator holds a prop from the start, fumbles it at the third gag and drops it on the
    twist; townsfolk inspect the rule props.
  * Motivated camera grammar (engine/camera_rig.py): locked_deadpan for comedy and rule reveals,
    handheld_tension for suspense, whip_pan from a gaze onto what was seen, crash_zoom ONLY on a shock / twist
    (never two in a row, never as a default), low_angle_tower for scale and power shifts, ots_dialogue for
    exchanges (one side of the 180-degree line per pair); a damped shake only on heavy hits. assign_grammar()
    translates every staged move into that grammar; validate_grammar() reports what is still unmotivated.
  * No frozen holds: animator.plan_micro_beats gives every on-screen character a small physical beat at least
    every 1.2 s (head tilt, weight shift, glance at the threat, double take, recoil step) on phrase boundaries.
  * Loop: the last shot returns to the opening establishing frame, so the end cuts cleanly into t = 0.

    python -m engine.director episodes/<slug> [--set suburban_cul_de_sac] [--variants 3] [--pick hook=1]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from dataclasses import asdict
from pathlib import Path

from engine import acting as A
from engine import creature_verbs as CV
from engine import camera_rig as C
from engine import pathing as PA
from engine import spatial_solver as SS
ROOT = Path(__file__).resolve().parent.parent

ENV_MANIFEST = ROOT / "cinematic" / "assets" / "environments" / "environments_manifest.json"
CHAR_DIR = ROOT / "assets" / "characters"
PROP_DIR = ROOT / "assets" / "props"
R6_HEIGHT = 1.665                 # measured rig height (m)
CHAR_SCALE = 1.2                  # R6 scaled to the sets' 2 m figures (doors, rails and monsters are built for it)
CHAR_H = R6_HEIGHT * CHAR_SCALE
CUT_LEAD_S = 2 / 30               # cut two frames before the word lands
KEY_BEATS = ("hook", "rule", "twist", "reveal")
TAIL_S = 0.25                    # the clip ends this long after the last spoken word (no dead tail before the loop)
CUE_WINDOW_S = 0.6               # a light / punctuation cue binds to the spoken word starting up to this long before it
CUE_KINDS = ("boom", "ding", "drop", "splash", "poof", "breaker", "zap", "explode", "thud", "freeze", "crackle")

SET_KEYWORDS = {
    "school_courtyard": ["school", "class", "teacher", "student", "homework"],
    "neon_diner_street": ["diner", "restaurant", "waitress", "burger", "pancake"],
    "graveyard_chapel": ["ghost", "grave", "dead", "haunted", "church"],
    "snowy_cabin_woods": ["snow", "winter", "cold", "freeze"],
    "barn_cornfield": ["farm", "corn", "cow", "scarecrow", "harvest"],
    "abandoned_mall": ["mall", "shop", "store", "escalator"],
    "night_market_alley": ["market", "food", "noodle", "stall"],
    "subway_platform": ["train", "subway", "commute"],
    "lakeside_campsite": ["camp", "lake", "tent", "fire"],
    "city_rooftops": ["roof", "city", "skyscraper"],
}
DEFAULT_SET = {"punchline": "suburban_cul_de_sac", "mystery": "graveyard_chapel"}
MONSTER_FOR_SET = {"graveyard_chapel": "lantern_ghost", "barn_cornfield": "scarecrow_wraith",
                   "suburban_cul_de_sac": "stilt_walker", "snowy_cabin_woods": "snow_beast"}
AMBIENCE = {"suburban_cul_de_sac": "suburb_evening", "graveyard_chapel": "night_wind",
            "neon_diner_street": "town_hum", "school_courtyard": "town_hum", "supermarket_interior": "store_hum"}
MUSIC = {"punchline": "comedy_acoustic", "mystery": "mystery_i_swear_i_saw_it"}


# ----------------------------------------------------------------------------- loading
def load_json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def env_entry(set_id):
    return load_json(ENV_MANIFEST)["environments"][set_id]


def choose_set(script) -> str:
    text = script["lines"][0]["text"].lower()          # the hook names the place; later lines only mention things
    for sid, kws in SET_KEYWORDS.items():
        if any(re.search(rf"\b{k}", text) for k in kws):
            return sid
    return DEFAULT_SET[script["format"]]


def rule_prop(rule: str) -> str | None:
    """A prop named in the rule ('secrets turn into mice' -> mouse)."""
    props = {p.stem for p in PROP_DIR.glob("*.json")}
    for w in re.findall(r"[a-z]+", rule.lower()):
        for cand in (w, w.rstrip("s"), {"mice": "mouse", "cakes": "birthday_cake"}.get(w, "")):
            if cand in props:
                return cand
    return None


# ----------------------------------------------------------------------------- placement
CREATURE_R = {"lantern_ghost": 0.85}            # floor footprint radius at scale 1 (robe hem); others ~1 m


def _free(p, blockers, pad=0.7):
    """No blocker at body height (0.1-2.0 m above p) within pad: ceilings, awnings and signs overhead are fine."""
    z = p[2] if len(p) > 2 else 0.0
    return not any(all(b["min"][i] - pad <= p[i] <= b["max"][i] + pad for i in range(2))
                   and b["min"][2] < z + 2.0 and b["max"][2] > z + 0.1 for b in blockers)


def place_near(anchor, blockers, taken, ring=(2.2, 3.0, 3.8), seed=0):
    """A free spot near anchor (not in a blocker, >1.4 m from others)."""
    r = random.Random(seed)
    for rad in ring:
        angs = list(range(0, 360, 30))
        r.shuffle(angs)
        for a in angs:
            p = (anchor[0] + rad * math.cos(math.radians(a)), anchor[1] + rad * math.sin(math.radians(a)), anchor[2])
            if _free(p, blockers) and all(math.dist(p[:2], q[:2]) > 1.4 for q in taken):
                return p
    return (anchor[0] + ring[-1], anchor[1], anchor[2])


def yaw_to(a, b):
    return math.degrees(math.atan2(b[0] - a[0], -(b[1] - a[1])))


# ----------------------------------------------------------------------------- timing helpers
class Clock:
    """Word-anchored times for one beat."""

    def __init__(self, timings, beat_id, lines=None):
        self.lines = lines if lines is not None else [l for l in timings["lines"] if l["beat"] == beat_id]
        ids = {l["id"] for l in self.lines}
        self.words = [w for w in timings["words"] if w["line"] in ids]

    @property
    def t0(self):
        return self.lines[0]["start"]

    @property
    def t1(self):
        return self.lines[-1]["end"]

    def find(self, *texts, default=None):
        """Start of the first word matching any of texts (case/punctuation-insensitive)."""
        want = {t.lower() for t in texts}
        for w in self.words:
            if re.sub(r"[^a-z']", "", w["text"].lower()) in want:
                return w["start"]
        return default if default is not None else self.t0

    def frac(self, u):
        """Start of the word nearest to fraction u of the beat (cuts land on words)."""
        t = self.t0 + (self.t1 - self.t0) * u
        return min((w["start"] for w in self.words), key=lambda s: abs(s - t), default=t)


def _norm_word(w: str) -> str:
    return "".join(ch for ch in w.lower() if ch.isalnum())


def quoted_spans(timings, line_id):
    """Word dicts inside "..." of a line (dialogue a character speaks, not the narrator)."""
    out, inside = [], False
    for w in timings["words"]:
        if w["line"] != line_id:
            continue
        starts, ends = w["text"].startswith(("\"", "“")), w["text"].rstrip(".,!?").endswith(("\"", "”"))
        if starts:
            inside = True
        if inside:
            out.append(w)
        if ends and inside:
            inside = False
    return out


# ----------------------------------------------------------------------------- the plan
class Plan:
    def __init__(self, script, timings, set_id, cfg, seed=0):
        self.script, self.timings, self.cfg, self.seed = script, timings, cfg, seed
        self.fps = int(timings["fps"])
        self.duration = timings["duration"]
        words = timings.get("words") or []
        if words:                                  # tighten the end: the last word, a breath, then the loop cut
            self.duration = round(min(self.duration, max(w["end"] for w in words) + TAIL_S), 4)
        self.spatial = SS.Log()
        self.powers: list[dict] = []           # superpower effects (stage_powers -> power_fx)
        self.waypoints: dict = {}              # episode camera waypoints on top of the set's
        self.light_cues: list[dict] = []
        self.set_id = set_id
        self.env = env_entry(set_id)
        self.perfs: dict[str, A.Performance] = {}
        self.roles: dict[str, str] = {}
        self.heights: dict[str, float] = {}
        self.manifests: dict[str, str] = {}
        self.extras: list[str] = []
        self.props: list[dict] = []
        self.rule_events: list[dict] = []
        self.shots: list[dict] = []
        self.sfx: list[dict] = []
        self.variants: dict[str, list] = {}
        self.teasers: list[dict] = []
        self.centerpieces: list[dict] = []
        self.rule_prop = rule_prop(script["rule"])
        self.light_events: list[dict] = []
        self.visual_beats: list[dict] = []
        self.visual_notes: list[dict] = []

    # -- cast ------------------------------------------------------------------------------------------------
    def cast(self):
        env = self.env
        spawns = env["spawns"]
        first = next(iter(spawns.values()))
        home = tuple(first["pos"])
        taken = [home]
        narrator = next(c for c in self.script["cast"] if c["role"] == "narrator")
        others = [c for c in self.script["cast"] if c["role"] != "narrator"]
        avail = sorted(p.stem for p in CHAR_DIR.glob("*.json"))
        used = {c["id"] for c in self.script["cast"]}
        extras = [c for c in ("gary", "grandma", "theo", "rosa", "milo", "ivy") if c in avail and c not in used][:2]
        self._add(narrator["id"], "narrator", home, first["yaw"], energy=1.0)
        for i, c in enumerate(others):
            p = place_near(home, env["blockers"], taken, seed=self.seed + i)
            taken.append(p)
            self._add(c["id"], c["role"], p, yaw_to(p, home) * 0.5 + first["yaw"] * 0.5, energy=0.35)
        # background life: two townsfolk walking a lane behind the action (they never speak)
        for i, cid in enumerate(extras):
            p = place_near(home, env["blockers"], taken, ring=(6.5, 8.0, 9.5), seed=self.seed + 10 + i)
            taken.append(p)
            self._add(cid, "extra", p, 90.0, energy=0.3)
            self.extras.append(cid)

    def _add(self, cid, role, pos, yaw, energy):
        m = load_json(CHAR_DIR / f"{cid}.json")
        self.heights[cid] = round(float(m.get("height", R6_HEIGHT)) * CHAR_SCALE, 3)
        self.perfs[cid] = A.Performance(id=cid, pos=tuple(pos), yaw=float(yaw), energy=energy,
                                        seed=abs(hash(cid)) % 997 + self.seed)
        self.roles[cid] = role
        self.manifests[cid] = str((CHAR_DIR / f"{cid}.json").relative_to(ROOT))

    def who(self, role):
        return next((c for c, r in self.roles.items() if r == role), None)

    def townsfolk(self):
        return [c for c, r in self.roles.items() if r not in ("narrator", "extra")]

    def pos(self, cid, t=0.0):
        r = A.root_at(self.perfs[cid], t)
        return (r[0], r[1], r[2])

    def face(self, cid, t=0.0):
        """Where to look when looking AT someone: their face, not their feet."""
        r = A.root_at(self.perfs[cid], t)
        return (r[0], r[1], r[2] + self.heights.get(cid, CHAR_H) * 0.86)

    # -- world for the camera solver -------------------------------------------------------------------------
    def world(self):
        return _world(self.perfs, self.heights, self.centerpieces, self.env, self.waypoints)

    # -- events ----------------------------------------------------------------------------------------------
    def rule_event(self, t, at, count=1, scale=1.0, kind="poof"):
        """The rule happening: a poof at a character and `count` rule props popping out (scaled for absurdity)."""
        if self.rule_prop is None:
            kind = "sparkle"
        self.rule_events.append({"t": round(t, 3), "at": at, "prop": self.rule_prop, "count": count,
                                 "scale": scale, "kind": kind})
        self.sfx.append({"t": round(t, 3), "kind": "poof", "gain_db": 0.0, "at": at})

    def act(self, cid, verb, t, **kw):
        if cid in self.perfs:
            self.perfs[cid].actions.append(A.Action(verb, round(t, 3), **kw))

    def gaze(self, cid, t, target):
        if cid in self.perfs:
            self.perfs[cid].gaze.append((round(t, 3), target))

    def expr(self, cid, t, name):
        if cid in self.perfs:
            self.perfs[cid].expressions.append((round(t, 3), name))

    def posture(self, cid, t, name):
        if cid in self.perfs:
            self.perfs[cid].postures.append((round(t, 3), name))

    def shot(self, t0, t1, framing, subjects=(), style="static", **kw):
        s = {"t0": round(max(0.0, t0), 3), "t1": round(t1, 3), "framing": framing, "subjects": list(subjects),
             "style": style}
        s.update(kw)
        self.shots.append(s)
        return s

    # -- staging ---------------------------------------------------------------------------------------------
    def stage(self):
        n = self.who("narrator")
        folk = self.townsfolk() or [n]
        held = self._first_prop_for_narrator()
        # everybody starts settled: narrator alert, townsfolk relaxed, all looking at the narrator or forward
        self.posture(n, 0.0, "neutral")
        self.expr(n, 0.0, "neutral")
        for i, c in enumerate(folk):
            self.posture(c, 0.0, ["hands_on_hips", "arms_crossed", "slouched_tired"][i % 3])
            self.expr(c, 0.0, "bored")
            self.gaze(c, 0.0, None)
        for c in self.extras:
            self._walk_loop(c)
        beats = self.script["beats"]
        gag_i = 0
        for b in beats:
            ck = Clock(self.timings, b["id"])
            if not ck.lines:
                continue
            kind = b["kind"]
            if kind in ("hook", "rule"):
                self._hook(ck, n, folk)
            elif kind in ("exception", "arrival"):
                self._exception(ck, n, folk)
            elif kind == "escalation":
                self._gag(ck, n, folk, gag_i, held)
                gag_i += 1
            elif kind == "gags":                       # one long beat holding all three gags: split by lines
                k = len(ck.lines)
                groups = [ck.lines[round(k * j / 3):round(k * (j + 1) / 3)] for j in range(3)] if k >= 3 else [ck.lines]
                for g in groups:
                    if g:
                        self._gag(Clock(self.timings, b["id"], g), n, folk, gag_i, held)
                        gag_i += 1
            elif kind in ("slip",):
                self._slip(ck, n, folk)
            elif kind in ("mystery",):
                self._mystery(ck, n, folk)
            elif kind in ("twist", "reveal"):
                self._twist(ck, n, folk, held, reveal=(kind == "reveal"))
            elif kind in ("punchline", "loop"):
                self._punchline(ck, n, folk, last=(b is beats[-1]))
        self._dialogue()
        self._listening()
        self._close_gaps()
        self._split_long()

    def _first_prop_for_narrator(self):
        for cand in ("soda_can", "coffee_cup", "donut", "books"):
            if (PROP_DIR / f"{cand}.json").exists():
                pid = f"held_{cand}"
                self.props.append({"id": pid, "manifest": str((PROP_DIR / f"{cand}.json").relative_to(ROOT)),
                                   "events": [{"t": 0.0, "do": "attach", "who": self.who("narrator"),
                                               "hand": "RightGripAttachment"}]})
                return pid
        return None

    def _walk_loop(self, cid):
        """Background walker: strolls between two points along the lane, turning at each end."""
        p0 = self.pos(cid)
        p1 = (p0[0] - 9.0, p0[1] + 1.5, p0[2])
        if not _free(p1, self.env["blockers"], 0.5):
            p1 = (p0[0] + 9.0, p0[1] - 1.5, p0[2])
        t, there = 0.6, True
        while t < self.duration:
            self.act(cid, "run_to", t, target=p1 if there else p0)
            t += math.dist(p0[:2], p1[:2]) / A.RUN_SPEED + 2.5
            there = not there

    def _hook(self, ck, n, folk):
        rule_w = ck.find(*re.findall(r"[a-z]+", self.script["rule"].lower())[-1:], default=ck.frac(0.6))
        cut = max(ck.t0 + 1.0, ck.frac(0.45))
        victim = folk[0]
        wp = next(iter(self.env["camera_waypoints"]))
        self.shot(0.0, cut - CUT_LEAD_S, "establish", waypoint=wp, style="drift", beat="hook")
        s = self.shot(cut - CUT_LEAD_S, ck.t1 + 0.1, "medium", [victim], style="static", az=15, beat="hook")
        self.rule_event(rule_w, victim)
        self._glance_up(victim, rule_w)
        self.gaze(n, rule_w, self.face(victim))
        self.variants["hook"] = [
            [dict(s)],
            [dict(s, framing="low_hero", style="push_in", az=25)],
            [dict(s, framing="two_shot", subjects=[victim, n], style="handheld")],
        ]
        self.perfs[n].confusing.append((ck.t0, ck.t1))

    def _glance_up(self, cid, t):
        """Deadpan: the victim just rolls its eyes up at the mouse sitting on its head, then looks back."""
        r = A.root_at(self.perfs[cid], t)
        fwd = (math.sin(math.radians(r[3])), -math.cos(math.radians(r[3])))
        up = (r[0] + fwd[0] * 0.8, r[1] + fwd[1] * 0.8, r[2] + self.heights.get(cid, CHAR_H) * 1.6)
        self.gaze(cid, t + 0.35, up)
        self.gaze(cid, t + 1.7, None)
        self.expr(cid, t + 0.3, "bored")

    def _exception(self, ck, n, folk):
        mid = ck.frac(0.6)
        me = ck.find("me", default=ck.frac(0.85))
        # deadpan contrast: calm townsfolk in a locked-off two-shot, then the narrator alone and alarmed
        pair = folk[:2] if len(folk) > 1 else [folk[0], n]
        self.shot(ck.t0 - CUT_LEAD_S, mid - CUT_LEAD_S, "two_shot", pair, style="static", beat="exception")
        self.shot(mid - CUT_LEAD_S, ck.t1 + 0.1, "medium_close", [n], style="handheld", az=10, beat="exception")
        for c in folk:
            self.act(c, "nod", ck.frac(0.2) + 0.2 * folk.index(c))
        self.posture(n, mid, "cautious_alert")
        self.expr(n, me - 0.1, "shocked")
        self.act(n, "turn_to", me - 0.4, target=self.pos(folk[0]))      # square up to them, THEN point
        self.act(n, "point", me, target=self.pos(folk[0]))
        self.gaze(n, mid, self.face(folk[0]))

    def _gag(self, ck, n, folk, i, held):
        """Rule of three: odd -> worse -> absurd; framing tighter, cuts snappier, events bigger."""
        level = min(i, 2)
        victim = folk[(i + 1) % len(folk)]
        hit = ck.find("happened", "happens", default=ck.frac(0.3))
        framing = ["medium", "medium", "medium_close"][level]            # the event stays readable...
        react = ["medium_close", "close", "extreme_close"][level]        # ...the narrator's reaction tightens
        count, scale = [(1, 1.0), (2, 1.2), (5, 1.7)][level]
        styles = ["static", "whip_pan", "push_in"][level]
        # cut rhythm: target shot length shrinks each gag (2.6 s -> 1.9 s -> 1.3 s), every cut on a word
        L = [2.6, 1.9, 1.3][level]
        starts = [w["start"] for w in ck.words]
        cuts, t = [ck.t0], ck.t0 + L
        while t < ck.t1 - 0.8 * L:
            c = min(starts, key=lambda w: abs(w - t)) if starts else t
            if c - cuts[-1] >= 0.75 * L:
                cuts.append(c)
            t = max(t, c) + L
        cuts = sorted(set(round(c, 3) for c in cuts + [ck.t1 + 0.1]))
        prev_tgt = C.face_point({"pos": self.pos(n, ck.t0), "h": self.heights.get(n, CHAR_H)})   # whip off the narrator
        for k in range(len(cuts) - 1):
            a, b = cuts[k] - CUT_LEAD_S, cuts[k + 1] - CUT_LEAD_S
            if k % 2 == 0:
                s = self.shot(a, b, framing, [victim], style=styles if k == 0 else "static", az=20 - 25 * k,
                              beat=f"gag{i + 1}", whip_from=prev_tgt)
            else:
                s = self.shot(a, b, react, [n], style="handheld", az=-15, beat=f"gag{i + 1}")
            prev_tgt = C.face_point({"pos": self.pos(s["subjects"][0], a), "h": self.heights.get(s["subjects"][0], CHAR_H)})
            if level == 2 and k == 0:
                s["hits"] = [round(hit, 3)]
        self.rule_event(hit, victim, count=count, scale=scale)
        # deadpan townsfolk: the victim barely glances; the narrator escalates its reactions
        self._glance_up(victim, hit)
        self.gaze(n, hit - 0.15, self.face(victim))
        if level == 0:
            self.act(n, "react_shock", hit + 0.08)
        elif level == 1:
            self.expr(n, hit + 0.1, "angry")
            self.posture(n, hit + 0.6, "hands_on_hips")
        else:
            self.act(n, "fumble", hit + 0.1, prop=held)
            self.expr(n, hit + 0.05, "scared")
            self.sfx.append({"t": round(hit + 0.25, 3), "kind": "fumble", "gain_db": -6})
        last_line = ck.lines[-1]
        if re.search(r"\b(rule|promise|promised)\b", last_line["text"].lower()):    # the narrator's own vow
            v0 = last_line["start"]
            self.posture(n, v0, "arms_crossed")
            self.expr(n, v0, "smug")
            self.act(n, "nod", v0 + 0.6)
            self.shot(v0 - CUT_LEAD_S, ck.t1 + 0.1, "medium_close", [n], style="static", az=5, beat=f"gag{i + 1}")

    def _slip(self, ck, n, folk):
        self.shot(ck.t0 - CUT_LEAD_S, ck.frac(0.5) - CUT_LEAD_S, "medium", [n], style="static", beat="slip")
        self.shot(ck.frac(0.5) - CUT_LEAD_S, ck.t1 + 0.1, "two_shot", folk[:2] if len(folk) > 1 else [folk[0], n],
                  style="static", beat="slip")
        for c in folk:
            self.act(c, "turn_to", ck.frac(0.5) + 0.15 * folk.index(c), target=self.pos(n))
            self.expr(c, ck.frac(0.5), "angry")

    def _mystery(self, ck, n, folk):
        """Night outing with partial reveals before the real one: shadow, edge, eyes."""
        mon = self._monster()
        a, b, c = ck.frac(0.33), ck.frac(0.66), ck.t1
        self.shot(ck.t0 - CUT_LEAD_S, a - CUT_LEAD_S, "wide", [n], style="drift", beat="mystery")
        self.teasers.append({"t0": a - CUT_LEAD_S, "t1": b - CUT_LEAD_S, "kind": "shadow", "monster": mon["id"]})
        self.shot(a - CUT_LEAD_S, b - CUT_LEAD_S, "medium", [n], style="handheld", az=150, allow_back=True,
                  beat="mystery", teaser="shadow")
        self.teasers.append({"t0": b - CUT_LEAD_S, "t1": c, "kind": "eyes", "monster": mon["id"]})
        self.shot(b - CUT_LEAD_S, c + 0.1, "extreme_close", [n], style="handheld", beat="mystery", teaser="eyes")
        self.posture(n, ck.t0, "cautious_alert")
        self.expr(n, b, "scared")

    def _monster(self):
        if not self.centerpieces:
            kind = MONSTER_FOR_SET.get(self.set_id, "lantern_ghost")
            home = self.pos(self.who("narrator"))
            p = place_near(home, self.env["blockers"], [home], ring=(7.0, 9.0, 11.0), seed=self.seed + 99)
            self.centerpieces.append({"id": "monster", "kind": kind, "pos": [round(v, 3) for v in p],
                                      "yaw": round(yaw_to(p, home), 1), "scale": 1.0, "h": 4.5})
        return self.centerpieces[0]

    def _twist(self, ck, n, folk, held, reveal=False):
        tw = self.timings.get("twist") or {"start": ck.t0 - 0.85, "end": ck.t0}
        # the pause before the twist: everything holds still on a deadpan narrator
        self.shot(tw["start"] - CUT_LEAD_S, tw["end"] - CUT_LEAD_S, "close", [n], style="static", beat="twist")
        self.posture(n, tw["start"] - 0.3, "deadpan")
        self.expr(n, tw["start"] - 0.3, "neutral")
        hit = ck.find("happened", "me", "finally", default=ck.frac(0.6))
        if reveal:
            mon = self._monster()
            self.teasers.append({"t0": tw["end"], "t1": hit, "kind": "edge", "monster": mon["id"]})
            s1 = self.shot(tw["end"] - CUT_LEAD_S, hit - CUT_LEAD_S, "medium", [n], style="handheld",
                           beat="reveal", teaser="edge")
            s2 = self.shot(hit - CUT_LEAD_S, ck.t1 + 0.1, "low_hero", [mon["id"]], style="push_in",
                           beat="reveal", hits=[round(hit + 0.1, 3)])
            self.act(n, "cower", hit + 0.1)
            self.sfx.append({"t": round(hit + 0.1, 3), "kind": "boom", "gain_db": 3})
            self.variants["reveal"] = [[s1, s2], [s1, dict(s2, framing="wide", style="static")],
                                       [s1, dict(s2, framing="medium", style="handheld", az=40)]]
            return
        s1 = self.shot(tw["end"] - CUT_LEAD_S, hit - CUT_LEAD_S, "medium_close", [n], style="push_in", beat="twist")
        s2 = self.shot(hit - CUT_LEAD_S, ck.t1 + 0.1, "medium", [n], style="static", beat="twist",
                       hits=[round(hit, 3)])
        self.rule_event(hit, n, count=3, scale=1.3)
        self.act(n, "react_shock", hit + 0.06)
        if held:
            self._prop_event(held, hit + 0.12, "drop", n)
            self.act(n, "drop", hit + 0.1, prop=held)
            self.sfx.append({"t": round(hit + 0.45, 3), "kind": "drop", "gain_db": -3, "at": n})
        self.sfx.append({"t": round(hit, 3), "kind": "boom", "gain_db": 3})
        self.variants["twist"] = [[s1, s2],
                                  [dict(s1, framing="close", style="static"), dict(s2, framing="wide")],
                                  [dict(s1, style="handheld", az=-30), dict(s2, framing="low_hero", style="push_in")]]

    def _punchline(self, ck, n, folk, last):
        stare = ck.frac(0.15)
        for i, c in enumerate(folk + self.extras):
            self.act(c, "turn_to", stare + 0.12 * i, target=self.pos(n))
            self.gaze(c, stare + 0.12 * i + 0.2, self.face(n))
            self.expr(c, stare, "shocked" if c in folk else "neutral")
        for c in self.extras:                         # the walkers stop to stare
            self.perfs[c].actions = [a for a in self.perfs[c].actions if a.start < stare - 1.0]
        loop_cut = ck.lines[-1]["start"] if last and len(ck.lines) > 1 else ck.frac(0.7)
        self.shot(ck.t0 - CUT_LEAD_S, loop_cut - CUT_LEAD_S, "wide", [n], style="static", az=-10, beat="punchline")
        self.expr(n, ck.frac(0.5), "sad")
        if last:
            # loop engineering: the final shot IS the opening frame (same waypoint, same start pose)
            wp = next(iter(self.env["camera_waypoints"]))
            self.shot(loop_cut - CUT_LEAD_S, self.duration, "establish", waypoint=wp, style="drift_in",
                      beat="loop", loop=True)
            self.expr(n, loop_cut, "smug")

    # -- passes ----------------------------------------------------------------------------------------------
    def _prop_event(self, pid, t, do, who):
        for p in self.props:
            if p["id"] == pid:
                p["events"].append({"t": round(t, 3), "do": do, "who": who})

    def _dialogue(self):
        """Quoted words belong to whoever is on screen in a gag (not the narrator): they lip-sync them."""
        for l in self.timings["lines"]:
            q = quoted_spans(self.timings, l["id"])
            if not q:
                continue
            t = q[0]["start"]
            # the line names who speaks before the quote ("Mia whispered", "it ... said"): that one lip-syncs it;
            # a quote the creature says ("it said") belongs to no character
            before = [_norm_word(w["text"]) for w in self.timings["words"] if w["line"] == l["id"] and w["start"] < t]
            named = next((c for c in self.perfs if c in before and self.roles.get(c) != "narrator"), None)
            if named is None and "it" in before:              # "then it ... said": the creature, no lip-sync
                continue
            on = next((s for s in self.shots if s["t0"] <= t < s["t1"] and s["subjects"]), None)
            speaker = named or next((c for c in (on["subjects"] if on else []) if c in self.perfs
                                     and self.roles.get(c) not in ("narrator",)),
                                    self.townsfolk()[0] if self.townsfolk() else None)
            if speaker:
                self.perfs[speaker].words += [{"text": w["text"], "start": w["start"], "end": w["end"], "line": w["line"]}
                                              for w in q]
                self.gaze(speaker, t - 0.2, self.face(self.who("narrator")))

    def _listening(self):
        """Everyone hears the narration: nods at the end of long words (scaled by their energy)."""
        words = [{"text": w["text"], "start": w["start"], "end": w["end"], "line": w["line"]}
                 for w in self.timings["words"]]
        for cid, p in self.perfs.items():
            if self.roles[cid] != "extra":
                p.listen_words = words

    def _close_gaps(self):
        """No holes, no overlaps: every frame has exactly one shot. When two shots start together (within
        0.1 s) the one staged later wins: it was added to override (a vow, a reaction)."""
        order = sorted(range(len(self.shots)), key=lambda i: (self.shots[i]["t0"], i))
        keep = []
        for i in order:
            if keep and self.shots[i]["t0"] - self.shots[keep[-1]]["t0"] < 0.1:
                keep[-1] = i
            else:
                keep.append(i)
        self.shots = [self.shots[i] for i in keep]
        for a, b in zip(self.shots, self.shots[1:]):
            a["t1"] = b["t0"]
        if self.shots:
            self.shots[0]["t0"] = 0.0
            self.shots[-1]["t1"] = round(self.duration, 3)

    def _split_long(self):
        """Shots longer than camera.cut_max_s get a second angle on the nearest word (reveals may hold longer)."""
        cmax = self.cfg.get("camera", {}).get("cut_max_s", 3.0)
        hold_max = self.cfg.get("camera", {}).get("reveal_hold_max_s", 5.0)
        out = []
        words = [w["start"] for w in self.timings["words"]]
        for s in self.shots:
            limit = hold_max if s.get("beat") in ("reveal", "loop") or s["framing"] == "establish" else cmax
            pieces, todo = [], [s]
            while todo:
                cur = todo.pop(0)
                if cur["t1"] - cur["t0"] <= limit:
                    pieces.append(cur)
                    continue
                mid = (cur["t0"] + cur["t1"]) / 2
                cut = min(words, key=lambda w: abs(w - mid)) - CUT_LEAD_S
                if not cur["t0"] + 1.0 < cut < cur["t1"] - 1.0:
                    cut = mid
                nxt = dict(cur, t0=round(cut, 3), az=cur.get("az", 0) - 35, style="locked_deadpan",
                           hits=[h for h in cur.get("hits", []) if h >= cut])
                nxt = self._rotate(nxt, len(pieces) + len(todo))
                if cur["framing"] == "establish":
                    nxt = dict(nxt, framing="wide", subjects=[self.who("narrator")], az=-25)
                nxt.pop("whip_from", None)
                first = dict(cur, t1=round(cut, 3), hits=[h for h in cur.get("hits", []) if h < cut])
                todo[:0] = [first, nxt]
            out += pieces
        self.shots = out

    def _rotate(self, shot, k):
        """Coverage for a long stretch: cut to a listener's reaction, then back to the speaker at another size."""
        if shot.get("beat") in ("loop", "twist") or shot["framing"] == "establish":
            return shot
        n = self.who("narrator")
        subj = shot["subjects"][0] if shot["subjects"] else n
        if shot.get("teaser"):                       # stay on the scared face, vary size and angle
            return dict(shot, framing=["medium", "medium_close", "close"][k % 3], az=(-1) ** k * 25)
        if k % 2 == 1:
            other = n if subj != n else (self.townsfolk() or [n])[k // 2 % max(1, len(self.townsfolk()))]
            return dict(shot, subjects=[other], framing="medium_close", az=-20 if k % 4 == 1 else 20)
        sizes = ["medium", "medium_close", "wide"] if shot["framing"] != "two_shot" else ["two_shot", "medium"]
        return dict(shot, framing=sizes[k // 2 % len(sizes)], subjects=shot["subjects"][:2 if sizes[k // 2 % len(
            sizes)] == "two_shot" else 1])

    def extend_variants(self, n):
        """Up to n options per key beat: the authored three, then seeded re-rolls (angle, size, move)."""
        sizes = ["medium", "medium_close", "close", "low_hero", "wide"]
        styles = ["locked_deadpan", "handheld_tension", "locked_deadpan"]      # no generic zooms in re-rolls
        for beat, alts in self.variants.items():
            r = random.Random(f"{self.seed}:{beat}")
            while len(alts) < n:
                base = alts[0]
                alts.append([dict(sh, az=round(r.uniform(-40, 40), 1), style=r.choice(styles), fix={},
                                  framing=sh["framing"] if sh["framing"] in ("establish", "two_shot")
                                  else r.choice(sizes)) for sh in base])
            del alts[n:]

    # -- automatic fixes (the same rules qa_validator checks) ---------------------------------------------------
    def creature_footprints(self, t):
        """(x, y, r) floor discs of the creature(s) at t (robe / body footprint, scaled)."""
        out = []
        for e in self.centerpieces:
            if t < e.get("visible_from", 0.0):
                continue
            p = CV.pose(e, t)["pos"]
            out.append((p[0], p[1], CREATURE_R.get(e["kind"], 1.0) * e.get("scale", 1.0)))
        return out

    def route(self, cid, t, target, verb):
        """A walk for cid from where it is at t to target around shelves, counters, carts, the creature and the
        other bodies where they will be when it passes (0.9 m). Returns (corner points, goal, arrival time)."""
        static = getattr(self, "_static_obs", None) or PA.Obstacles.from_env(self.env, PA.BODY_R)
        self._static_obs = static
        start = self.pos(cid, t)
        speed = A.RUN_SPEED if verb == "run_to" else A.WALK_SPEED * (0.7 if verb == "back_to" else 1.0)
        est = math.dist(start[:2], target[:2]) / speed
        people = []
        for o in self.perfs:                     # where each other body is when this one would get there
            if o == cid:
                continue
            steps = int((est * 1.6 + 1.5) / 0.2) + 1
            for k in range(steps):
                q = self.pos(o, t + 0.2 * k)
                eta = math.dist(start[:2], q[:2]) / speed
                if abs(eta - 0.2 * k) < 0.8 or (k == steps - 1 and eta >= est - 0.8):
                    people.append(q)
        obs = PA.Obstacles(static.rects, static.discs + [(x, y, r + PA.BODY_R) for x, y, r in
                                                         self.creature_footprints(t)], static.bounds)
        goal = PA.nearest_free(target, obs.with_people([q for q in people if math.dist(q[:2], target[:2]) > 0.75],
                                                        0.75), 1.5)
        path = PA.find_path(start, goal, obs, people)
        goal = path[-1]
        return [tuple(round(v, 3) for v in q) for q in path[1:-1]], tuple(round(v, 3) for v in goal), \
            t + max(0.3, PA.path_length(path) / speed)

    def route_moves(self):
        """Every run_to / walk_to / back_to not routed while staging goes AROUND shelves, counters, carts, the
        creature and the other characters (0.9 m separation): routed corner points are stored on the action."""
        moves = sorted(((a.start, c, a) for c in self.perfs for a in self.perfs[c].actions
                        if a.verb in ("run_to", "walk_to", "back_to") and a.target and a.path is None),
                       key=lambda x: x[0])
        for t, c, a in moves:
            a.path, a.target, _ = self.route(c, t, a.target, a.verb)
        return len(moves)

    GLANCE_MAX = 95.0     # deg: the furthest a head looks over the shoulder without the body turning

    def auto_turn(self):
        """Sightlines: a character told to look at something behind it turns its body first (head leads).
        While it walks, or right after another turn, it cannot turn round: the look becomes an over-the-shoulder
        glance capped at GLANCE_MAX (no head looking straight backwards)."""
        for cid, p in self.perfs.items():
            for k, (t, tgt) in enumerate(list(p.gaze)):
                if tgt is None:
                    continue
                busy = any(a.verb in ("turn_to", "run_to") and abs(a.start - t) < 0.6 for a in p.actions)
                if A.locomotion_at(p, t) == "idle" and not busy:
                    r = A.root_at(p, t)
                    want = math.degrees(math.atan2(tgt[0] - r[0], -(tgt[1] - r[1]))) - r[3]
                    want = (want + 180) % 360 - 180
                    if abs(want) > 75:
                        p.actions.append(A.Action("turn_to", round(max(0.0, t - 0.15), 3), target=tgt))
                    continue
                r = A.root_at(p, t + 0.8)                     # where the body faces once this move settles
                want = math.degrees(math.atan2(tgt[0] - r[0], -(tgt[1] - r[1]))) - r[3]
                want = (want + 180) % 360 - 180
                if abs(want) > self.GLANCE_MAX:
                    yaw = math.radians(r[3] + math.copysign(self.GLANCE_MAX * 0.8, want))
                    d = max(1.0, math.dist(tgt[:2], r[:2]))
                    p.gaze[k] = (t, (r[0] + math.sin(yaw) * d, r[1] - math.cos(yaw) * d, tgt[2]))

    # -- camera grammar + micro-acting ------------------------------------------------------------------------
    SHOCK_VERBS = ("react_shock", "flinch", "zapped", "double_take", "fall_back")

    def _shock_in(self, s):
        """Time of the first shock (shocked face or a shock action) of a shot's subjects inside the shot."""
        best = None
        for cid in s.get("subjects") or []:
            if not isinstance(cid, str) or cid not in self.perfs:
                continue
            p = self.perfs[cid]
            ts = [t for t, e in p.expressions if e in ("shocked", "scared") and s["t0"] - 0.05 <= t < s["t1"]]
            ts += [a.start for a in p.actions if a.verb in self.SHOCK_VERBS and s["t0"] - 0.05 <= a.start < s["t1"]]
            if ts:
                best = min(ts + ([best] if best is not None else []))
        return best

    def assign_grammar(self):
        """Every shot gets a story-motivated camera move: legacy styles are translated, zooms survive only on a
        shock / twist (and never twice in a row), low angles become tower shots, two-person OTS exchanges keep
        one side of the line. Returns the remaining grammar problems (notes)."""
        prev = None
        sides: dict = {}
        for s in self.shots:
            st = s.get("style", "static")
            if st in C.TRAVEL:
                if s["framing"] == "establish" or s.get("beat") in ("loop", "hook") or s.get("loop"):
                    prev = st
                    continue
                st = "handheld_tension" if s.get("beat") == "mystery" else "locked_deadpan"
            g = C.grammar(st)
            if g == "crash_zoom":
                ev = self._shock_in(s)
                motive = s.get("motive") or ("twist" if s.get("beat") in ("twist", "reveal") else
                                             "shock" if ev is not None else None)
                single = len(s.get("subjects") or []) == 1 and s["framing"] not in ("establish", "insert")
                if motive is None or prev == "crash_zoom" or not single:
                    g = "locked_deadpan"                      # unmotivated (or two faces to keep): locked frame
                else:
                    s["motive"] = motive
                    s.setdefault("zoom_at", round(max(s["t0"], ev) if ev is not None else s["t0"], 3))
            if s["framing"] == "low_hero" and g in ("locked_deadpan", "handheld_tension"):
                g = "low_angle_tower"
            if g == "ots_dialogue" and len(s.get("subjects") or []) > 1 and "shoulder" not in s:
                a, b = s["subjects"][:2]
                side = sides.setdefault(tuple(sorted((a, b))), s.get("line_side", 1))
                s["shoulder"] = C.ots_shoulder(a, b, side)
            s["style"] = g
            prev = g
        for alts in self.variants.values():              # picked options speak the same grammar (no free zooms)
            for alt in alts:
                for s in alt:
                    st = s.get("style", "static")
                    if st not in C.TRAVEL:
                        g = C.grammar(st)
                        s["style"] = "locked_deadpan" if g == "crash_zoom" and not s.get("motive") else g
        return C.validate_grammar(self.shots)

    TURN_CUT_DEG = 70

    def cut_on_turns(self):
        """A tripod shot whose subject turns round (> 70 deg) inside it is cut on the turn: the second piece is set
        up again from the front (a cut on action), so a locked camera never ends up on the back of a head."""
        world = self.world()
        out, n = [], 0
        for s in self.shots:
            if (C.grammar(s.get("style")) not in C.LOCKED or s["framing"] in ("establish", "insert")
                    or len(s.get("subjects") or []) != 1 or not isinstance(s["subjects"][0], str)
                    or C._travels(s, world)):
                out.append(s)
                continue
            turn, at = C.face_turn(s, world)
            if turn < self.TURN_CUT_DEG:
                out.append(s)
                continue
            cut = round(at + 0.12, 3)                       # just after the turn passes its middle
            if cut - s["t0"] < 0.5 or s["t1"] - cut < 0.5:  # too short to cut: set up on the longer side
                s["lock_t"] = round(s["t0"] + 0.25 * (s["t1"] - s["t0"]) if cut - s["t0"] > s["t1"] - cut
                                    else s["t1"] - 0.25 * (s["t1"] - s["t0"]), 3)
                out.append(s)
                continue
            a = dict(s, t1=cut, hits=[h for h in s.get("hits", []) if h < cut])
            b = dict(s, t0=cut, style="locked_deadpan", hits=[h for h in s.get("hits", []) if h >= cut])
            for x in (a, b):
                x.pop("lock_t", None)
                x.pop("fix", None)
            b.pop("zoom_at", None)
            b.pop("motive", None)
            out += [a, b]
            n += 1
        self.shots = out
        return n

    def link_whips(self):
        """A whip pan starts on what the previous shot was looking at (the gaze it snaps away from)."""
        world = self.world()
        for k, s in enumerate(self.shots):
            if s.get("style") == "whip_pan" and k and s.get("whip_from") is None:
                prev = self.shots[k - 1]
                s["whip_from"] = [round(v, 3) for v in C.solve(prev, max(prev["t0"], s["t0"] - 1e-3), world, k - 1)["target"]]

    def micro_acting(self):
        """Sub-beat acting: no on-screen character holds still for more than 1.2 s (animator.plan_micro_beats)."""
        from engine import animator as AN
        words = self.timings.get("words") or []
        added = 0
        threats = getattr(self, "threats", {}) or {}
        for cid, p in self.perfs.items():
            if self.roles.get(cid) == "extra":
                continue
            spans = []
            for s in self.shots:
                on = cid in (s.get("subjects") or []) or s["framing"] in ("wide", "establish", "two_shot")
                if on and s["t1"] - s["t0"] > AN.MICRO_MAX_HOLD_S:
                    spans.append((s["t0"], s["t1"]))
            merged = []
            for a, b in sorted(spans):
                if merged and a <= merged[-1][1] + 1e-3:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], b))
                else:
                    merged.append((a, b))
            exprs = sorted(p.expressions)
            expr_at = (lambda ex: (lambda t: next((e for at, e in reversed(ex) if at <= t), None)))(exprs)
            thr = threats.get(cid)
            threat = (lambda w: (lambda t: self.face(w, t)))(thr) if isinstance(thr, str) and thr in self.perfs \
                else (tuple(thr) if thr else None)
            added += len(AN.plan_micro_beats(p, words, merged, expr_at=expr_at, threat=threat))
        return added

    def enforce_180(self):
        """Consecutive singles of two characters: keep both cameras on one side of the line between them."""
        world, cam_cfg = self.world(), self.cfg.get("camera", {})
        fixed = 0
        for k in range(len(self.shots) - 1):
            a, b = self.shots[k], self.shots[k + 1]
            if len(a["subjects"]) != 1 or len(b["subjects"]) != 1 or a["subjects"] == b["subjects"]:
                continue
            if "establish" in (a["framing"], b["framing"]) or "wide" in (a["framing"], b["framing"]):
                continue
            side = C.line_side(a, b, world, k)
            if side is None or side > 0:
                continue
            az0 = C.FRAMINGS[b["framing"]][4]
            orig = (b.get("az", 0.0), b.get("fix"))
            mirror = -(2 * az0 + b.get("az", 0.0))
            for cand in (mirror, mirror + 20, mirror - 20, mirror + 40, mirror - 40):
                b["az"], b["fix"] = round(cand, 1), {}
                if not C.check_shot(b, world, cam_cfg, seed=k + 1) and (C.line_side(a, b, world, k) or 1) > 0:
                    fixed += 1
                    break
            else:
                b["az"], b["fix"] = orig[0], orig[1] or {}
        return fixed

    def fix_captions(self, rounds=3):
        """A caption that can't sit below (or above) a face means the shot is too tight: loosen it a step."""
        looser = {"extreme_close": "close", "close": "medium_close", "medium_close": "medium", "medium": "wide",
                  "two_shot": "wide", "low_hero": "wide"}
        world, cam_cfg = self.world(), self.cfg.get("camera", {})
        changed = 0
        for _ in range(rounds):
            plan_like = {"shots": self.shots, "captions": self.captions()}
            layout = C.caption_layout(plan_like, world, self.cfg)
            bad = set()
            for ch, y in zip(plan_like["captions"], layout):
                box = (C.CAPTION_X0, y, C.CAPTION_X0 + C.CAPTION_W, y + C.CAPTION_H)
                for t in (ch["t0"], (ch["t0"] + ch["t1"]) / 2):
                    if any(C.overlap(box, f["rect"]) for f in C.face_rects(plan_like, world, t)):
                        bad.add(C.shot_at(self.shots, t)[0])
            if not bad:
                break
            for k in bad:
                s = self.shots[k]
                if s["framing"] in ("fg_two", "two_ots") and s.get("ots_back", 1.0) < 1.6:   # a touch further back
                    s["ots_back"] = s.get("ots_back", 1.0) + 0.2
                    s["fix"] = {}
                    C.fix_shot(s, world, cam_cfg, seed=k)
                    changed += 1
                elif s["framing"] == "ots" and s.get("ots_back", 1.0) < 2.5:     # step back from the shoulder
                    s["ots_back"] = s.get("ots_back", 1.0) + 0.75
                    s["fix"] = {}
                    C.fix_shot(s, world, cam_cfg, seed=k)
                    changed += 1
                elif s["framing"] in looser:
                    s["framing"] = looser[s["framing"]]
                    s["fix"] = {}
                    C.fix_shot(s, world, cam_cfg, seed=k)
                    changed += 1
        return changed

    # -- camera checks and fixes -----------------------------------------------------------------------------
    def solve_cameras(self):
        world = self.world()
        cam_cfg = self.cfg.get("camera", {})
        report = []
        for i, s in enumerate(self.shots):
            ok, before = C.fix_shot(s, world, cam_cfg, seed=i)
            report.append({"shot": i, "ok": ok, "found": before, "fix": s.get("fix", {})})
        for beat, alts in self.variants.items():
            for alt in alts:
                for j, s in enumerate(alt):
                    C.fix_shot(s, world, cam_cfg, seed=j)
        return report

    # -- captions, continuity, sound ------------------------------------------------------------------------
    def captions(self):
        cc = self.cfg.get("captions", {})
        per, mx = cc.get("words_per_chunk", 4), cc.get("max_words_per_chunk", 5)
        chunks, cur = [], []
        for w in self.timings["words"]:
            cur.append(w)
            brk = w["text"].endswith((".", ",", "?", "!", ":", ";", "\"", "”")) and len(cur) >= 2
            nxt_line = False
            if len(cur) >= per and (brk or len(cur) >= mx) or brk and len(cur) >= 3:
                nxt_line = True
            if nxt_line:
                chunks.append(cur)
                cur = []
        if cur:
            chunks.append(cur)
        out = []
        for ch in chunks:
            out.append({"t0": ch[0]["start"], "t1": ch[-1]["end"],
                        "words": [{"id": w["id"], "text": w["text"], "t0": w["start"], "t1": w["end"]} for w in ch]})
        for a, b in zip(out, out[1:]):              # a chunk stays up until the next one starts
            a["t1"] = max(a["t1"], min(b["t0"], a["t1"] + 0.6))
        return out

    def continuity(self, frames):
        """Per character: state changes only through scripted events (attach/drop/fall/knock-down)."""
        tl = {"lighting": [{"t": 0.0, "mode": self.env["recommended_lighting"]}], "characters": {}, "props": {}}
        for cid in self.perfs:
            tl["characters"][cid] = {"manifest": self.manifests[cid], "outfit": cid,
                                     "events": [], "states": []}
            for a in sorted(self.perfs[cid].actions, key=lambda a: a.start):
                if a.verb in ("fall_back",):
                    tl["characters"][cid]["events"].append({"t": a.start, "set": "knocked_down"})
        for p in self.props:
            tl["props"][p["id"]] = sorted(p["events"], key=lambda e: e["t"])
        return tl

    def sound(self):
        """Footsteps from every run (surface-aware), cloth on big actions, whooshes on whip-pans. Stingers are
        nudged out of speech: onto the visual hit if it falls in a word gap, else to the end of the word."""
        wet = bool(self.env.get("wet_surfaces"))
        surface = "wet" if wet and self.env.get("recommended_lighting") not in ("golden_hour", "daylight_bright") else "hard"
        for cid, p in self.perfs.items():
            for s in A._trajectory(p):
                if s["kind"] not in ("run", "walk"):
                    continue
                t = s["t0"]
                walk = s["kind"] == "walk"
                while t < s["t1"]:
                    self.sfx.append({"t": round(t, 3), "kind": f"step_{surface}", "gain_db": (-16 if cid in
                                     self.extras else -10) - (5 if walk else 0), "at": cid})
                    t += 0.5 if walk else 0.27
            for a in p.actions:
                if a.verb in ("react_shock", "fall_back", "fumble", "cower", "point", "pick_up"):
                    self.sfx.append({"t": round(a.start, 3), "kind": "cloth", "gain_db": -14, "at": cid})
        for s in self.shots:
            if s.get("style") == "whip_pan":
                self.sfx.append({"t": s["t0"], "kind": "whoosh", "gain_db": -6})
        words = self.timings["words"]
        for e in self.sfx:
            if e["kind"] in ("boom", "ding", "sparkle", "rise", "whoosh"):
                inside = next((w for w in words if w["start"] - 0.03 < e["t"] < w["end"]), None)
                if inside and e["kind"] != "boom":
                    e["t"] = round(inside["end"] + 0.02, 3)
        self.sfx.sort(key=lambda e: e["t"])

    def _bind(self, t):
        """The spoken word a cue at t belongs to: the last word starting at most CUE_WINDOW_S before it (or the
        word it lands on). Returns (word, offset) or (None, None)."""
        words = self.timings.get("words") or []
        cands = [w for w in words if w["start"] - 0.1 <= t <= w["start"] + CUE_WINDOW_S]
        if not cands:
            return None, None
        w = max(cands, key=lambda w: w["start"]) if any(w["start"] <= t for w in cands) else cands[0]
        return w, round(t - w["start"], 3)

    def lock_cues(self):
        """Beat-locked lighting and punctuation: every light change, creature light (lantern raise, smile, reach)
        and punctuation SFX is bound to the spoken word it belongs to ({"word": id, "offset": s}) and re-timed
        from that word's start, so a re-voiced line moves its cues with it. The fluorescent tubes buzz from the
        start, stutter with the flicker and die on the word (audio_mix follows light_level); freezers and signs
        hold. light_cues is the timeline the renderer and the mixer share."""
        words = {w["id"]: w for w in self.timings.get("words") or []}
        bound = 0

        def lock(ev, key="t"):
            nonlocal bound
            if ev.get("word") in words:
                w = words[ev["word"]]
            else:
                w, off = self._bind(ev[key])
                if w is None:
                    return None
                ev["word"], ev["offset"] = w["id"], off
            ev[key] = round(w["start"] + ev["offset"], 3)
            bound += 1
            return w
        for ev in self.light_events:
            lock(ev)
        for e in self.sfx:
            if e["kind"] in CUE_KINDS:
                lock(e)
        for e in self.centerpieces:
            for k in ("raise_lantern", "smile", "reach"):
                if e.get(k):
                    lock(e[k], "at")
        cues = []
        if self.light_events:
            cues.append({"t": 0.0, "target": "fluorescents", "state": "on", "buzz": True})
            cues.append({"t": 0.0, "target": "freezers", "state": "on", "hold": True})
            for ev in sorted(self.light_events, key=lambda e: e["t"]):
                st = ev.get("state", "off")
                cues.append({"t": round(ev["t"] - ev.get("flicker", 0.9), 3), "target": "fluorescents",
                             "state": "stutter", "word": ev.get("word")})
                cues.append({"t": ev["t"], "target": "fluorescents", "state": st, "fade": ev.get("fade", 0.35),
                             "word": ev.get("word"), "offset": ev.get("offset")})
                if st == "off" and not any(e["kind"] == "breaker" and abs(e["t"] - ev["t"]) < 0.05 for e in self.sfx):
                    self.sfx.append({"t": ev["t"], "kind": "breaker", "gain_db": -4, "word": ev.get("word"),
                                     "offset": ev.get("offset")})
        for e in self.centerpieces:
            if e.get("raise_lantern"):
                cues.append({"t": e["raise_lantern"]["at"], "target": f"{e['id']}.lantern", "state": "raise",
                             "word": e["raise_lantern"].get("word"), "offset": e["raise_lantern"].get("offset")})
            if e.get("smile"):
                cues.append({"t": e["smile"]["at"], "target": f"{e['id']}.smile", "state": "glow",
                             "word": e["smile"].get("word"), "offset": e["smile"].get("offset")})
        self.light_cues = sorted(cues, key=lambda c: c["t"])
        self.sfx.sort(key=lambda e: e["t"])
        return bound

    # -- output ----------------------------------------------------------------------------------------------
    def to_json(self, picks=None):
        frames = int(math.ceil(self.duration * self.fps))
        picks = picks or {}
        shots = apply_picks(self.shots, self.variants, picks)
        return {
            "episode": self.script.get("title"), "format": self.script["format"], "fps": self.fps,
            "frames": frames, "duration": self.duration, "set": self.set_id,
            "loop": getattr(self, "loop", True),
            "lighting": self.env["recommended_lighting"], "char_scale": CHAR_SCALE, "char_h": CHAR_H,
            "characters": [{"id": c, "role": self.roles[c], "manifest": self.manifests[c], "h": self.heights[c],
                            "perf": _perf_json(self.perfs[c])} for c in self.perfs],
            "props": self.props, "rule_prop": self.rule_prop, "rule_events": self.rule_events,
            "centerpieces": self.centerpieces, "teasers": self.teasers,
            "shots": shots, "variants": self.variants, "picks": picks,
            "captions": self.captions(), "sfx": self.sfx, "light_events": self.light_events,
            "light_cues": self.light_cues, "spatial": self.spatial.to_json(),
            "powers": self.powers, "waypoints": self.waypoints,
            "setting_type": self.env.get("setting_type", "exterior_street"),
            "location_id": self.env.get("location_id"), "visual_beats": self.visual_beats,
            "visual_notes": self.visual_notes,
            "ambience": AMBIENCE.get(self.set_id, "town_hum"),
            "music": MUSIC["mystery"] if self.visual_beats and self.centerpieces else MUSIC[self.script["format"]],
            "continuity": self.continuity(frames),
        }


def apply_picks(shots, variants, picks):
    """Swap the shots of each picked beat for its variant (retimed onto the original cut points)."""
    shots = list(shots)
    for beat, idx in (picks or {}).items():
        if beat in variants and 0 <= idx < len(variants[beat]):
            alt = variants[beat][idx]
            keep = [s for s in shots if s.get("beat") != beat]
            orig = [s for s in shots if s.get("beat") == beat]
            if len(orig) >= len(alt):            # long-shot splitting may have added pieces: map onto the first n
                orig_n = orig[:len(alt) - 1] + [dict(orig[len(alt) - 1], t1=orig[-1]["t1"])]
                alt = [dict(a, t0=o["t0"], t1=o["t1"]) for a, o in zip(alt, orig_n)]
            shots = sorted(keep + alt, key=lambda s: s["t0"])
    return shots


def _perf_json(p: A.Performance) -> dict:
    d = asdict(p)
    d["pos"] = list(p.pos)
    return d


def perf_from_json(d: dict) -> A.Performance:
    d = dict(d)
    d["actions"] = [A.Action(**{k: (tuple(v) if k == "target" and v else v) for k, v in a.items()})
                    for a in d["actions"]]
    d["gaze"] = [(t, tuple(g) if g else None) for t, g in d["gaze"]]
    d["postures"] = [tuple(x) for x in d["postures"]]
    d["expressions"] = [tuple(x) for x in d["expressions"]]
    d["confusing"] = [tuple(x) for x in d["confusing"]]
    d["pos"] = tuple(d["pos"])
    return A.Performance(**d)


def _sunk(pos, drop):
    return (pos[0], pos[1], pos[2] - drop) if drop else pos


def _world(perfs, heights, centerpieces, env, waypoints=None):
    """The camera solver's world: every character's root + FACE direction per time, blockers, waypoints."""
    subs = {}
    for cid, p in perfs.items():
        subs[cid] = (lambda perf, h: (lambda t: {"pos": _sunk(A.root_at(perf, t)[:3], A.drop_at(perf, t)),
                                                 "yaw": A.face_yaw(perf, t),
                                                 "h": h, "hidden": bool(perf.visible) and not any(
                                                     a <= t < b for a, b in perf.visible)}))(p, heights.get(cid, CHAR_H))
    for cp in centerpieces:
        if "verbs" in cp:                    # story verbs move / turn / lean it (visual script); camera yaw convention
            subs[cp["id"]] = (lambda c: (lambda t: (lambda q: {"pos": (q["pos"][0], q["pos"][1],
                                                                       q["pos"][2] - q["drop"]),
                                                               "yaw": q["yaw"] + 180.0, "h": c.get("h", 4.0),
                                                               "face": CV.eye_point(c, t),
                                                               "hidden": t < c.get("visible_from", 0.0)})(
                CV.pose(c, t))))(cp)
            continue
        subs[cp["id"]] = (lambda c: (lambda t: {"pos": tuple(c["pos"]), "yaw": c.get("yaw", 0.0),
                                                "h": c.get("h", 4.0)}))(cp)
    return {"subjects": subs, "waypoints": {**env["camera_waypoints"], **(waypoints or {})},
            "blockers": env["blockers"]}


def world_from_plan(plan: dict) -> dict:
    """The camera solver's world, rebuilt from plan.json (for QA and the renderer)."""
    perfs = {c["id"]: perf_from_json(c["perf"]) for c in plan["characters"]}
    heights = {c["id"]: c.get("h", plan["char_h"]) for c in plan["characters"]}
    return _world(perfs, heights, plan.get("centerpieces", []), env_entry(plan["set"]), plan.get("waypoints"))


def build(episode: Path, set_id=None, seed=0, picks=None, n_variants=3) -> tuple[dict, list]:
    from engine.config import load_config
    cfg = load_config()
    script = load_json(episode / "script.json")
    timings = load_json(episode / "timings.json")
    from engine import visual_script as VS
    visual = VS.load(episode)
    notes = []
    if visual is not None:                   # the visual script names the place: find or build its set
        from engine import scene_builder as SB
        set_id, notes = SB.resolve(visual, set_id)
    set_id = set_id or choose_set(script)
    plan = Plan(script, timings, set_id, cfg, seed)
    plan.visual_notes = notes
    plan.cast()
    if (episode / "powers.json").exists():   # an action / superpower episode: its own choreography
        from engine import stage_powers
        plan.visual_notes += [{"code": "NOTE", "msg": m} for m in stage_powers.apply(plan, episode)]
        visual = None
    else:
        plan.stage()
    if visual is not None:
        from engine import stage_visual
        plan.visual_notes += [{"code": "NOTE", "msg": m} for m in stage_visual.apply(plan, visual)]
        plan._close_gaps()
        plan._split_long()
    plan.route_moves()
    SS.enforce_separation(plan, plan.spatial)
    plan.auto_turn()
    plan.visual_notes += [{"code": "CAMERA_GRAMMAR", "msg": m} for m in plan.assign_grammar()]
    n_micro = plan.micro_acting()
    plan.cut_on_turns()
    plan.extend_variants(n_variants)
    report = plan.solve_cameras()
    plan.link_whips()
    n180 = plan.enforce_180()
    ncap = plan.fix_captions()
    report.append({"shot": -1, "ok": True, "found": [], "fix": {"180": n180, "captions": ncap, "micro_beats": n_micro}})
    plan.sound()
    plan.lock_cues()
    out = plan.to_json(picks)
    return out, report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode")
    ap.add_argument("--set", default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--pick", action="append", default=[], help="beat=index, e.g. hook=1")
    ap.add_argument("--variants", type=int, default=3, help="options per key beat (hook, twist, reveal)")
    a = ap.parse_args(argv)
    picks = {k: int(v) for k, v in (p.split("=") for p in a.pick)}
    ep = Path(a.episode)
    plan, report = build(ep, a.set, a.seed, picks, a.variants)
    (ep / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
    extra = next((r["fix"] for r in report if r["shot"] == -1), {})
    report = [r for r in report if r["shot"] != -1]
    bad = [r for r in report if not r["ok"]]
    fixed = [r for r in report if r["ok"] and r["found"]]
    print(f"{ep / 'plan.json'}  [{plan['set']}, {len(plan['shots'])} shots, {len(plan['characters'])} characters, "
          f"{len(plan['rule_events'])} rule events, {len(plan['sfx'])} sfx; camera auto-fixed {len(fixed)}, "
          f"unresolved {len(bad)}; 180-rule fixes {extra.get('180', 0)}, caption loosenings {extra.get('captions', 0)}, "
          f"micro-beats {extra.get('micro_beats', 0)}]")
    for r in bad:
        print("  UNRESOLVED shot", r["shot"], r["found"][:3])
    return 0


if __name__ == "__main__":
    sys.exit(main())
