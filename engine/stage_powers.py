"""Choreography pass for action / superpower episodes: episodes/<slug>/powers.json -> plan staging (pure Python).

When an episode has powers.json, director.build() stages it here instead of the generic beat staging: who stands
where, every move, pose and expression, every shot, and the power effects (plan["powers"], rendered by
engine/power_fx.py) and their sound, all anchored to spoken words from timings.json.

Time anchors: a number (s), or "b03:zap" (first word "zap" in beat b03), "b03:zap#2" (second), "b03:start",
"b03:end", each with an optional "+0.2" / "-0.1". Steps with "cut": true land 2 frames before the word (under
the cut), which is where warps belong.

    {"places":  {"red": [x, y, yaw], ...},  "extras": {"theo": [x, y, yaw]},
     "waypoints": {"yard_open": {"pos", "target", "lens"}},
     "steps": [{"at": "b03:zap", "who": "jax", "act": "throw_bolt"},
               {"at": "b01:start", "who": "red", "walk": [x, y]},  run / back / warp [x, y, yaw]
               {"at": "b04:picked", "who": "red", "carried": [[dt, x, y, z], ...], "yaw": deg},
               {"at": "b05:skated", "who": "zoe", "circle": [cx, cy], "radius": 2.3, "from": 0, "to": 220},
               {"at": ..., "who": ..., "expr": "happy"} / "posture" / "look": who|[x,y,z]|null / "face": who|[x,y]],
     "fx":    [{"kind": "bolt", "at": "b03:zap", "dur": 0.3, "from": {"who": "jax", "part": "hand"}, ...}],
              (box / disc "keys" times are offsets from "at")
     "sfx":   [{"at": "b03:zap", "kind": "zap", "gain_db": -2}],
     "shots": [{"at": "b01:start", "framing": "establish", "waypoint": "yard_open", ...}, ...]}
"""
from __future__ import annotations

import json
import math
import re

from engine import acting as A

LOCO = {"walk": "walk_to", "run": "run_to", "back": "back_to"}


def _norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


class Stager:
    def __init__(self, plan, data):
        from engine.director import CUT_LEAD_S
        self.P, self.D = plan, data
        self.cut_lead = CUT_LEAD_S
        self.fz = float(data.get("floor_z", 0.06))   # floor height of the place the fight is staged on
        self.words = plan.timings["words"]
        self.lines = {ln["id"]: ln for ln in plan.timings.get("lines", [])}
        self.notes: list[str] = []

    # -- time ------------------------------------------------------------------------------------------------
    def beat_words(self, beat):
        return [w for w in self.words if w.get("beat") == beat]

    def t(self, spec, cut=False):
        if isinstance(spec, (int, float)):
            return float(spec)
        m = re.match(r"^(b\d+):([^#+\-]+)(?:#(\d+))?([+\-][\d.]+)?$", spec.strip())
        if not m:
            raise ValueError(f"bad time anchor {spec!r}")
        beat, word, nth, off = m.group(1), m.group(2), int(m.group(3) or 1), float(m.group(4) or 0.0)
        ws = self.beat_words(beat)
        if not ws:
            raise ValueError(f"beat {beat} has no words")
        if word == "start":
            t = ws[0]["start"]
        elif word == "end":
            t = ws[-1]["end"]
        else:
            hits = [w for w in ws if _norm(w["text"]) == _norm(word)]
            if len(hits) < nth:
                raise ValueError(f"word {word!r} #{nth} not spoken in {beat}")
            t = hits[nth - 1]["start"]
        return round(t + off - (self.cut_lead if cut else 0.0), 3)

    def word_of(self, spec):
        """(word id, offset) of an anchor, for beat-locked cues."""
        if isinstance(spec, (int, float)):
            return None, None
        t = self.t(spec)
        m = re.match(r"^(b\d+):([^#+\-]+)", spec)
        ws = [w for w in self.beat_words(m.group(1)) if abs(w["start"] - t) < 1.0]
        w = min(ws, key=lambda w: abs(w["start"] - t)) if ws else None
        return (w["id"], round(t - w["start"], 3)) if w else (None, None)

    # -- the pass --------------------------------------------------------------------------------------------
    def apply(self):
        P, D = self.P, self.D
        if D.get("lighting"):                         # the story's time of day overrides the set's default look
            P.env = {**P.env, "recommended_lighting": D["lighting"]}
        # the cast where the choreography puts them; the director's townsfolk extras are replaced by its own
        for c in list(P.extras):
            P.perfs.pop(c, None)
            P.roles.pop(c, None)
        P.extras = []
        for cid, (x, y, yaw) in D.get("extras", {}).items():
            P._add(cid, "extra", (x, y, self.fz), yaw, energy=0.4)
            P.extras.append(cid)
        for cid, (x, y, yaw) in D.get("places", {}).items():
            if cid in P.perfs:
                P.perfs[cid].pos = (x, y, self.fz)
                P.perfs[cid].yaw = float(yaw)
        for cid in P.perfs:
            P.expr(cid, 0.0, D.get("start_expr", {}).get(cid, "neutral"))
            P.posture(cid, 0.0, D.get("start_posture", {}).get(cid, "neutral"))
        for st in D.get("steps", []):
            self.step(st)
        for fx in D.get("fx", []):
            self.fx(fx)
        for s in D.get("sfx", []):
            w, off = self.word_of(s["at"])
            e = {"t": self.t(s["at"]), "kind": s["kind"], "gain_db": s.get("gain_db", 0.0)}
            if w:
                e.update(word=w, offset=off)
            P.sfx.append(e)
        self.shots()
        P.waypoints = D.get("waypoints", {})
        P.loop = bool(D.get("loop", True))           # false: a clip that does not loop back to its first frame
        P.threats = D.get("threats", {})              # who each character keeps glancing at (micro-acting)
        P._dialogue()
        P._listening()
        return self.notes

    def step(self, st):
        P = self.P
        who = st["who"]
        t = self.t(st["at"], cut=st.get("cut", False))
        for key, verb in LOCO.items():
            if key in st:
                x, y = st[key][:2]
                P.act(who, verb, t, target=(x, y, self.fz))
        if "warp" in st:
            x, y, yaw = st["warp"]
            P.act(who, "warp_to", t, target=(x, y, self.fz), hold=float(yaw))
        if "carried" in st:
            keys = [[round(t + dt, 3), x, y, z] for dt, x, y, z in st["carried"]]
            P.act(who, "carried", t, path=keys, hold=st.get("yaw"))
        if "circle" in st:
            cx, cy = st["circle"]
            r = st.get("radius", 2.3)
            cur = P.pos(who, t)                       # always from where the body is (no jump onto the ring)
            a0 = math.degrees(math.atan2(cur[1] - cy, cur[0] - cx))
            a1 = a0 + st.get("sweep", (st.get("to", 180.0) - st.get("from", 0.0)))
            if "end_angle" in st:                     # where on the ring it must stop (spacing several movers)
                a1 = a0 + ((st["end_angle"] - a0) % 360.0)
                if a1 - a0 < st.get("min_sweep", 120.0):
                    a1 += 360.0
            if "by" in st:                            # must be done running by then: shorten the sweep
                speed = A.RUN_SPEED if st.get("verb", "run_to") == "run_to" else A.WALK_SPEED
                room = max(0.5, self.t(st["by"]) - t) * speed * 0.9
                if math.radians(abs(a1 - a0)) * r > room:
                    a1 = a0 + math.copysign(math.degrees(room / r), a1 - a0)
            n = max(3, int(abs(a1 - a0) / 20))
            pts = [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
                    cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n)), self.fz) for k in range(1, n + 1)]
            P.act(who, st.get("verb", "run_to"), t, target=pts[-1], path=pts[:-1])
        if "act" in st:
            kw = {k: st[k] for k in ("hold", "release") if k in st}
            if "release" in kw and isinstance(kw["release"], str):
                kw["release"] = self.t(kw["release"])
            if st.get("target") is not None:
                kw["target"] = self._point(st["target"], t)
            P.act(who, st["act"], t, **kw)
        if "face" in st:
            P.act(who, "turn_to", t, target=self._point(st["face"], t))
        if "look" in st:
            P.gaze(who, t, None if st["look"] is None else self._point(st["look"], t, face=True))
        if "expr" in st:
            P.expr(who, t, st["expr"])
        if "posture" in st:
            P.posture(who, t, st["posture"])
        if "blinks" in st:
            P.perfs[who].blinks = bool(st["blinks"])

    def _point(self, spec, t, face=False):
        if isinstance(spec, str):
            return self.P.face(spec, t) if face else self.P.pos(spec, t)
        return tuple(spec) + ((1.6,) if len(spec) == 2 and face else (self.fz,) if len(spec) == 2 else ())

    def fx(self, fx):
        e = dict(fx)
        t = self.t(e.pop("at"))
        for k in ("pos_spec", "who_spec"):            # where the effect is ("at" in power_fx; "at" here is time)
            if k in e:
                e["at"] = e.pop(k)
        e["t"] = t
        if "dur" in e and e["kind"] != "flash":
            e["t0"], e["t1"] = t, round(t + e.pop("dur"), 3)
        if "keys" in e:
            e["keys"] = [[round(t + k[0], 3)] + list(k[1:]) for k in e["keys"]]
        if "visible" in e:
            e["visible"] = [self.t(v) if isinstance(v, str) else round(t + v, 3) for v in e["visible"]]
        w, off = self.word_of(fx["at"])
        if w:
            e.update(word=w, offset=off)
        self.P.powers.append(e)

    def shots(self):
        P = self.P
        specs = sorted(((self.t(s["at"], cut=s.get("cut", True)), s) for s in self.D["shots"]), key=lambda x: x[0])
        out = []
        for k, (t0, s) in enumerate(specs):
            t1 = specs[k + 1][0] if k + 1 < len(specs) else P.duration
            kw = {key: v for key, v in s.items() if key not in ("at", "framing", "subjects", "cut", "style")}
            if s.get("hits"):
                kw["hits"] = [self.t(h) for h in s["hits"]]
            for key in ("zoom_at", "lock_t"):              # camera-grammar times, anchored to words too
                if key in s:
                    kw[key] = self.t(s[key])
            out.append({"t0": round(max(0.0, t0) if k else 0.0, 3), "t1": round(t1, 3), "framing": s["framing"],
                        "subjects": s.get("subjects", []), "style": s.get("style", "static"), **kw})
        P.shots[:] = out


def apply(plan, ep) -> list[str]:
    data = json.loads((ep / "powers.json").read_text())
    plan.powers = []
    return Stager(plan, data).apply()
