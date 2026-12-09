"""Director pass that follows visual_script.json: who stands where, does what, on which word, and the shots.

director.build() calls apply(plan, visual) after its own staging when the episode has a visual script. The
visual script wins: the hero's and the cast's moves, the extras' purposeful paths, the creature (placed at its
anchor, its story verbs timed to the spoken trigger word), lights going out on "gone out", and one shot plan per
beat from its camera_shot. The director keeps what the visual script does not say: expressions, gaze rules,
lip-sync, listening nods, sound and the automatic camera fixes that run afterwards.
"""
from __future__ import annotations

import math
import re

from engine import acting as A
from engine import creature_verbs as CV
from engine import pathing as PA
from engine import spatial_solver as SS

SCALE_FRAMING = {"MCU": "medium_close", "MS": "medium", "WS": "wide", "OTS": "ots", "LOW_ANGLE": "low_hero",
                 "HIGH_ANGLE": "wide"}
CREATURE_MENTION = {"it", "cashier", "creature", "monster", "something", "thing", "she", "counter", "eyes"}
MOVE_STYLE = {"static_locked": "static", "subtle_drift": "drift", "whip_pan": "whip_pan", "punch_in": "push_in",
              "follow_track": "drift"}
# creature for an interior: the hooded lantern ghost fits under a shop ceiling once scaled
INTERIOR_CREATURE = "lantern_ghost"
LOCO = ("run_to", "walk_to", "back_to", "turn_to", "warp_to")
LEAN_GAP = 1.25            # m between the hero's face and the creature's face at the end of its lean (1.1 - 1.4)
GHOST_R = 0.85             # lantern ghost robe footprint at scale 1 (director.CREATURE_R)
COVER_BEHIND = 1.0
LOOP_HOLD_S = 1.8        # the closing seconds return to the opening frame so the Short loops
SCAN_INSERT_S = 0.55               # the scanner insert holds this long after "scanned"
SCAN_INSERT_AZ = -125.0            # ... seen from the customer's side of the belt, up the lane
WHISPER_TURN_M = 1.5               # a whisperer faces this far past the listener, toward what he watches
MIN_PIECE_S = 0.8                  # no cut leaves a shot shorter than this
CASHIER_BACK = 1.0       # the cashier stands this far behind the till (x)
CUSTOMER_ACROSS = 1.45   # the customer stands this far across the belt from the till (x)         # hero's root behind a cart's centre, away from the threat


def _unit(dx, dy):
    n = math.hypot(dx, dy) or 1.0
    return dx / n, dy / n


def _rot(v, deg):
    a = math.radians(deg)
    return (v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a))


def _norm(w):
    return re.sub(r"[^a-z']", "", w.lower())


def anchors_of(env: dict) -> dict:
    out = {k: {"pos": tuple(v["pos"]), "yaw": float(v.get("yaw", 0.0))} for k, v in env.get("spawns", {}).items()}
    for k, v in (env.get("markers") or {}).items():
        out.setdefault(k, {"pos": tuple(v["pos"]), "yaw": float(v.get("yaw", 0.0))})
    return out


class VisualStager:
    def __init__(self, plan, visual):
        self.P, self.V = plan, visual
        self.anchors = anchors_of(plan.env)
        self.hero = plan.who("narrator")
        self.notes: list[str] = []
        self.stations: dict = {}
        self.lean = None                   # {"beat", "t", "face", "body", "u"} of the eye-level lean
        self.checkout = None               # {"beat", "t", "belt", "register"} of the checkout climax
        if not hasattr(plan, "spatial"):
            plan.spatial = SS.Log()
        self.log = plan.spatial

    # -- helpers ------------------------------------------------------------------------------------------------
    def at(self, name, default=None):
        if not name:
            return default
        if name.startswith("near:"):
            return self.at(name[5:], default)
        a = self.anchors.get(name)
        return a["pos"] if a else default

    def clock(self, b):
        from engine.director import Clock
        return Clock(self.P.timings, b["beat"])

    def word_time(self, ck, word, default):
        if not word:
            return default
        w = _norm(word)
        for x in ck.words:
            if _norm(x["text"]) == w:
                return x["start"]
        return default

    def free_spot(self, p, taken, r=0.9):
        """p, or the nearest free point on rings around it (characters never stand inside each other)."""
        from engine.director import _free
        if all(math.dist(p[:2], q[:2]) > r for q in taken) and _free(p, self.P.env["blockers"], 0.35):
            return p
        for rad in (r, r * 1.6, r * 2.2):
            for k in range(12):
                a = math.radians(30 * k + 15)
                q = (p[0] + rad * math.cos(a), p[1] + rad * math.sin(a), p[2])
                if all(math.dist(q[:2], s[:2]) > r for s in taken) and _free(q, self.P.env["blockers"], 0.35):
                    return q
        return p

    def others(self, cid, t):
        """Where everybody else (cast and creature) stands at t, so nobody is placed inside them."""
        out = [self.P.pos(c, t) for c in self.P.perfs if c != cid and self.P.roles[c] != "extra"]
        m = self.creature_pos(t)
        if m:
            out.append(m)
        return out

    def move(self, cid, t, target, verb, beat_len, face=None):
        """Get cid to target starting at t: walk / back away / run as asked, or warp under the cut when the
        distance cannot be covered in the beat (time passes between beats)."""
        P = self.P
        cur = P.pos(cid, t)
        d = math.dist(cur[:2], target[:2])
        if d < 0.35:
            return t
        speed = {"run_to": A.RUN_SPEED, "walk_to": A.WALK_SPEED, "back_to": A.WALK_SPEED * 0.7}[verb]
        if d / speed > max(1.2, beat_len * 0.6):              # on the beat's cut (2 frames before the word)
            from engine.director import CUT_LEAD_S
            if verb == "back_to":
                # backing away IS the beat: arrive (under the cut) a few slow steps short of the spot, then
                # back the rest of the way on screen
                static = PA.Obstacles.from_env(P.env, PA.BODY_R)
                path = PA.find_path(cur, target, static)
                L = PA.path_length(path)
                walk = min(L, speed * min(2.6, beat_len * 0.45))
                start = PA.point_along(path, L - walk)
                yaw = math.degrees(math.atan2(target[0] - start[0], -(target[1] - start[1]))) + 180.0
                P.act(cid, "warp_to", max(0.0, t - CUT_LEAD_S), target=tuple(start), hold=yaw)
                path2, goal, arrive = P.route(cid, t + 0.15, target, verb)
                P.act(cid, verb, t + 0.15, target=goal, path=path2)
                return arrive
            yaw = A.root_at(P.perfs[cid], t)[3]
            if face is not None:                              # placed already facing what they look at
                yaw = math.degrees(math.atan2(face[0] - target[0], -(face[1] - target[1])))
            P.act(cid, "warp_to", max(0.0, t - CUT_LEAD_S), target=target, hold=yaw)
            return t
        path, goal, arrive = P.route(cid, t + 0.15, target, verb)       # around shelves, carts and people
        P.act(cid, verb, t + 0.15, target=goal, path=path)
        return arrive

    def marker(self, name):
        m = (self.P.env.get("markers") or {}).get(name)
        return tuple(m["pos"]) if m else None

    def cover_near(self, anchor, radius=5.0):
        """A cover prop (COVER_* marker: a cart) near the anchor, or None."""
        a = self.at(anchor)
        if a is None:
            return None
        best = None
        for name, m in (self.P.env.get("markers") or {}).items():
            if m.get("kind") == "COVER" and math.dist(m["pos"][:2], a[:2]) < radius:
                if best is None or math.dist(m["pos"][:2], a[:2]) < math.dist(best[1][:2], a[:2]):
                    best = (name, tuple(m["pos"]))
        return best

    def threat_home(self, beats):
        b0 = next((b for b in beats if b["stage_actions"].get("creature_action")), None)
        return self.at((b0 or {}).get("stage_actions", {}).get("creature_anchor"), None) if b0 else None

    def _stations(self, beats):
        """Where the hero stands in each beat: 'cover' behind a cart (cart between them and the threat),
        'stay' where they already are (same anchor as before: hiding, looking), or 'anchor' (free spot there)."""
        out, prev, prev_st = {}, None, None
        threat = self.threat_home(beats)
        obs = PA.Obstacles.from_env(self.P.env, PA.BODY_R)
        for k, b in enumerate(beats):
            hc = b["hero_choreography"]
            anchor, act = hc["position_anchor"], hc["action"]
            st = {"mode": "anchor"}
            cov = self.cover_near(anchor) if act == "hiding_behind_cover" else None
            if cov and threat:
                c = cov[1]
                free_obs = PA.Obstacles(obs.rects, [q for q in obs.discs if math.dist(q[:2], c[:2]) > 0.1], obs.bounds)
                partner = any(o["action"] == "hiding_beside_hero" for o in b["other_cast_choreography"])
                pals = {}

                def accept(spot, d, lat, partner=partner, free_obs=free_obs, pals=pals):
                    # a friend hiding with him goes behind-and-beside (out of the way of whatever comes), and
                    # the creature must be able to come in on the other side
                    pal = (spot[0] + d[0] * 0.6 - lat[0] * 0.85, spot[1] + d[1] * 0.6 - lat[1] * 0.85, 0.0)
                    if partner and not free_obs.free(pal):
                        return False
                    pals[spot] = pal
                    return self._lean_room(spot, d, lat)

                sol = SS.behind_prop(c, threat, self.P.env, char_h=self.P.heights.get(self.hero, 2.0),
                                     standoff=COVER_BEHIND, accept=accept, log=self.log, subject=self.hero,
                                     prop_id=cov[0], t=round(self.clock(b).t0, 3))
                spot = sol["pos"]
                st = {"mode": "cover", "pos": spot, "cover": c, "cover_id": cov[0], "faces": c}
                if sol["shift"] is not None:
                    st.update({"partner": pals.get(spot) if partner else None, "ghost_side": sol["lat"]})
            elif anchor == prev and act != "walking_and_talking":
                st = {"mode": "stay"}
                if prev_st and prev_st.get("cover"):
                    st.update({k: prev_st.get(k) for k in ("cover", "cover_id", "pos", "faces", "partner",
                                                           "ghost_side")})
            out[b["beat"]] = st
            prev, prev_st = anchor, st
        # a crouch behind cover is held until the hero dares to look (next beat's first look word)
        for k, b in enumerate(beats):
            st = out[b["beat"]]
            if st["mode"] == "cover":
                nxt = beats[k + 1] if k + 1 < len(beats) else None
                ck = self.clock(b)
                st["release"] = ck.t1 - 0.25
                if nxt is not None and out[nxt["beat"]].get("cover"):
                    nck = self.clock(nxt)
                    st["release"] = nck.t0 + 0.1             # he dares to look: up from the crouch on the new line
        return out

    def _lean_room(self, spot, back, side, reach=3.2):
        """Is there floor for the creature to stand `reach` behind the hero on `side`, in the same aisle (a
        straight, unobstructed line to him: it never leans across a shelf)?"""
        gr = GHOST_R * 0.9
        obs = PA.Obstacles.from_env(self.P.env, gr)
        walls = PA.Obstacles.from_env(self.P.env, 0.15)
        sgn = 1 if back[0] * side[1] - back[1] * side[0] > 0 else -1
        for a in (40, 55, 30, 70, 20):
            u = _rot(back, a * sgn)
            body = (spot[0] + u[0] * reach, spot[1] + u[1] * reach, 0.0)
            if obs.free(body) and walls.segment_free(body, spot):
                return True
        return False

    # -- the pass -----------------------------------------------------------------------------------------------
    def apply(self):
        P, V = self.P, self.V
        n = self.hero
        cast = [c for c in P.perfs if P.roles[c] not in ("extra",)]
        # the visual script decides locomotion and gestures: clear what the default staging invented
        for c in P.perfs:
            P.perfs[c].actions = [a for a in P.perfs[c].actions if c != n and a.verb not in LOCO
                                  and P.roles[c] != "extra"]
        if not P.rule_prop:                                     # no magic poofs in a story without a rule prop
            P.rule_events = []
            P.sfx = [e for e in P.sfx if e["kind"] not in ("poof", "sparkle")]
        P.centerpieces, P.teasers, P.shots, P.variants = [], [], [], {}
        beats = [b for b in V["beats"] if self.clock(b).lines]
        if not beats:
            return
        # start positions: everyone at their first anchor
        taken = []
        first = beats[0]
        hp = self.free_spot(self.at(first["hero_choreography"]["position_anchor"], P.pos(n)), taken)
        P.perfs[n].pos = hp
        taken.append(hp)
        for o in first["other_cast_choreography"]:
            if o["character_id"] in P.perfs:
                p = self.free_spot(self.at(o["position_anchor"], P.pos(o["character_id"])), taken, 1.4)
                P.perfs[o["character_id"]].pos = p
                P.perfs[o["character_id"]].yaw = P.perfs[n].yaw
                taken.append(p)
        self.stations = self._stations(beats)
        self._creature(beats)
        self.first_beat = beats[0]
        for b in beats:
            ck = self.clock(b)
            self._hero(b, ck)
            self._cast(b, ck)
            self._shots(b, ck)
        self._extras(beats)
        self._props(beats)
        self._disguise(beats)
        self._smile(beats)
        self._extras_leave(beats)
        self._dialogue_shots(beats)
        P.visual_beats = [{"beat": b["beat"], "t0": round(self.clock(b).t0, 3), "t1": round(self.clock(b).t1, 3),
                           "location_id": b["location_id"], "setting_type": b["setting_type"],
                           "hero": b["hero_choreography"]["action"],
                           "hero_anchor": b["hero_choreography"]["position_anchor"],
                           "creature": b["stage_actions"].get("creature_action"),
                           "creature_anchor": b["stage_actions"].get("creature_anchor"),
                           "trigger": b["stage_actions"].get("trigger_word"),
                           "cast": [f"{o['character_id']}:{o['action']}" for o in b["other_cast_choreography"]],
                           "extras": [f"{e['who']} {e['direction']}" for e in b["background_extras_motion"]],
                           "props": [p["id"] for layer in b["props_and_set_dressing"].values() for p in layer][:4],
                           "camera": f"{b['camera_shot']['scale']}/{b['camera_shot']['movement']}"}
                          for b in beats]

    # -- hero ---------------------------------------------------------------------------------------------------
    def _hero(self, b, ck):
        P, n = self.P, self.hero
        hc = b["hero_choreography"]
        act = hc["action"]
        t0, t1 = ck.t0, ck.t1
        L = t1 - t0
        st = self.stations.get(b["beat"], {"mode": "anchor"})
        if st["mode"] == "cover":
            tgt = st["pos"]
        elif st["mode"] == "stay":
            tgt = P.pos(n, t0)
        else:
            tgt = self.free_spot(self.at(hc["position_anchor"], P.pos(n, t0)), self.others(n, t1), 1.3)
        threat = self.creature_pos(t0)
        verb = {"sprinting_away": "run_to", "hiding_behind_cover": "run_to", "backing_away_slowly": "back_to",
                "hammering_on_glass": "run_to"}.get(act, "walk_to")
        if verb == "back_to" and threat is None:
            verb = "walk_to"
        if act == "walking_and_talking" and st["mode"] == "anchor" and math.dist(P.pos(n, t0)[:2], tgt[:2]) < 0.5:
            # nowhere new to go: stroll a few steps across the frame while talking (never a statue)
            here = P.pos(n, t0)
            tgt = self.free_spot((here[0] + 2.2, here[1] - 0.6, here[2]), [])
        reg2 = self.marker("REGISTER_2") if act == "paying_at_checkout" else None
        if reg2:                                   # across the belt from the till, facing the cashier's side
            tgt = self.checkout_spot(reg2)
        arrive = self.move(n, t0, tgt, verb, L, face=reg2)
        word = lambda *ws: next((x["start"] for x in ck.words if _norm(x["text"]) in ws), None)
        if act == "reaching_for_shelf":
            g = word("grabbed", "reached", "cereal", "stocking", "picked") or (t0 + L * 0.4)
            here = P.pos(n, max(arrive, g) - 0.4)
            shelf = self.marker("SURF_SHELF_A2")
            if shelf and math.dist(shelf[:2], here[:2]) < 4.0:   # faces the shelf before reaching into it
                P.act(n, "turn_to", max(arrive, g) - 0.45, target=(shelf[0], here[1], shelf[2]))
            P.act(n, "reach_shelf" if shelf else "pick_up", max(arrive, g))
            self.grab_t = getattr(self, "grab_t", None) or (max(arrive, g) + 0.22 if word("grabbed", "picked")
                                                            else None)
        elif act == "hiding_behind_cover" and st.get("cover"):
            c = st["cover"]
            P.act(n, "turn_to", arrive + 0.05, target=c)        # the cart between them and it
            P.posture(n, arrive + 0.1, "cautious_alert")
            P.act(n, "crouch", arrive + 0.2, release=st.get("release", t1 - 0.25))
            P.expr(n, arrive + 0.2, "scared")
            if threat:
                P.gaze(n, arrive + 0.35, threat)
        elif act == "hiding_behind_cover":
            P.posture(n, arrive + 0.1, "cautious_alert")
            P.act(n, "cower", arrive + 0.2, hold=max(0.5, t1 - arrive - 0.6))
            if threat:
                P.gaze(n, arrive + 0.3, threat)
        elif act == "looking_up_in_awe" and self.lean and self.lean["beat"] == b["beat"] and st.get("cover"):
            # he dares to look: rises from the crouch, glances back over his shoulder, then freezes facing
            # front with it at his eye level beside him (his scared face toward the lens, it in mid-shot)
            lk = word("looked", "look", "peeked") or (t0 + 0.8)
            hit = self.lean["t"]
            P.expr(n, t0, "scared")
            body = A.root_at(P.perfs[n], hit)
            fwd = (math.sin(math.radians(body[3])), -math.cos(math.radians(body[3])))      # yaw 0 faces -Y
            side = _unit(self.lean["face"][0] - body[0], self.lean["face"][1] - body[1])
            turn = 1 if fwd[0] * side[1] - fwd[1] * side[0] > 0 else -1
            glance = _rot(fwd, 55 * turn)                      # a glance over his shoulder (head, not body)
            P.gaze(n, lk + 0.1, (body[0] + glance[0] * 2.0, body[1] + glance[1] * 2.0, self.lean["face"][2]))
            look = _unit(fwd[0] * 0.85 + side[0] * 0.3, fwd[1] * 0.85 + side[1] * 0.3)
            P.gaze(n, hit + 0.05, (body[0] + look[0] * 2.0, body[1] + look[1] * 2.0, P.face(n, hit)[2]))
            P.act(n, "nod", hit + 0.02, hold=0.3)              # a frozen flinch: arms stay down, its face clear
            P.expr(n, hit, "shocked")
            P.expr(n, hit + 1.3, "scared")
        elif act == "backing_away_slowly":
            P.posture(n, t0, "cautious_alert")
            if threat:
                P.gaze(n, t0 + 0.2, threat)
        elif act == "looking_up_in_awe":
            P.posture(n, t0, "cautious_alert")
            if threat:
                P.act(n, "turn_to", t0 + 0.1, target=threat)
            hit = self.word_time(ck, b["stage_actions"].get("trigger_word"), t0 + L * 0.5)
            P.act(n, "react_shock", hit + 0.05)
            P.expr(n, hit, "scared")
        elif act == "sprinting_away":
            P.expr(n, t0, "scared")
        elif act == "hammering_on_glass":
            for k in range(3):
                P.act(n, "fumble", arrive + 0.1 + 0.55 * k, hold=0.3)
        elif act == "paying_at_checkout":
            P.posture(n, arrive + 0.1, "cautious_alert")
            reg = self.marker("REGISTER_2")
            mon = self.creature_pos(t0)
            look_at = reg or mon
            if look_at:                                          # watches the till scan his cereal, terrified
                P.act(n, "turn_to", arrive + 0.05, target=look_at)
                P.gaze(n, min(arrive + 0.2, t0 - 0.1), look_at)  # from the cut: no stale look from the last place
            P.expr(n, t0, "scared")
            sc = word("scanned", "scan", "beeped")
            if sc:
                P.act(n, "flinch", sc + 0.25)                     # no arms up: his face stays in the shot
                P.expr(n, sc + 0.2, "shocked")
                P.expr(n, sc + 1.4, "scared")
        elif act == "pointing_at_threat" and threat:
            P.act(n, "turn_to", t0 + 0.1, target=threat)
            P.act(n, "point", t0 + 0.5, target=threat)
        elif act in ("pointing_at_sign", "shrugging_to_camera"):
            P.act(n, "nod", t0 + L * 0.6)

    # -- other cast ---------------------------------------------------------------------------------------------
    def _cast(self, b, ck):
        P, n = self.P, self.hero
        t0, L = ck.t0, ck.t1 - ck.t0
        for o in b["other_cast_choreography"]:
            c = o["character_id"]
            if c not in P.perfs:
                continue
            act = o["action"]
            if act == "hiding_beside_hero":
                hp = P.pos(n, ck.t1)
                st = self.stations.get(b["beat"], {})
                if st.get("cover"):                            # beside him behind the same cart, on the side away
                    cv = st["cover"]                           # from where it will come
                    f = _unit(cv[0] - hp[0], cv[1] - hp[1])
                    sides = [(-f[1], f[0]), (f[1], -f[0])]
                    if self.lean:
                        sides.sort(key=lambda q: -math.dist((hp[0] + q[0], hp[1] + q[1]), self.lean["body"][:2]))
                    obs = PA.Obstacles.from_env(P.env, PA.BODY_R)
                    cands = [(hp[0] + sides[0][0] * 1.05 - f[0] * 0.15, hp[1] + sides[0][1] * 1.05 - f[1] * 0.15, hp[2]),
                             (hp[0] - f[0] * 1.0 + sides[0][0] * 0.3, hp[1] - f[1] * 1.0 + sides[0][1] * 0.3, hp[2]),
                             (hp[0] - f[0] * 1.05, hp[1] - f[1] * 1.05, hp[2]),        # right behind him
                             (hp[0] + sides[1][0] * 1.05 - f[0] * 0.15, hp[1] + sides[1][1] * 1.05 - f[1] * 0.15, hp[2])]
                    spot = st.get("partner") or next((q for q in cands if obs.free(q)), None)
                    spot = spot or self.free_spot((hp[0] + 1.0, hp[1], hp[2]), [hp], 0.95)
                else:
                    spot = self.free_spot((hp[0] + 0.95, hp[1], hp[2]), [hp], 0.95)
                # she follows him in: sets off so she arrives just after he is down behind the cover
                red_in = next((sg["t1"] for sg in reversed(A._trajectory(P.perfs[n])) if sg["kind"] == "run"
                               and t0 - 0.1 <= sg["t0"] <= ck.t1), t0)
                if math.dist(P.pos(c, t0)[:2], hp[:2]) < 1.8:   # already at his spot: she clears it first
                    go = t0 + 0.25
                else:                                          # once he is down behind it, never across his run
                    go = max(t0 + 0.25, red_in - 0.1)
                arr = self.move(c, go, spot, "run_to", L)
                if st.get("cover"):
                    P.act(c, "turn_to", arr + 0.05, target=st["cover"])
                    P.act(c, "crouch", arr + 0.15, release=st.get("release", ck.t1 - 0.25) + 0.3)
                else:
                    P.act(c, "cower", t0 + 1.2, hold=max(0.5, L - 1.6))
                P.gaze(c, arr + 0.2, P.face(n, arr + 0.2))
            elif act == "talking_to_hero":
                P.act(c, "turn_to", t0 + 0.2, target=P.pos(n, t0))
                P.gaze(c, t0 + 0.4, P.face(n, t0 + 0.4))
            elif act == "staring_at_threat":
                m = self.creature_pos(t0)
                if m:
                    P.act(c, "turn_to", t0 + 0.3, target=m)
                    P.act(c, "react_shock", t0 + L * 0.55)
            else:                                               # working: back at the shelf, hands busy
                a = self.at(o["position_anchor"], P.pos(c, t0))
                if a in [self.at(b["hero_choreography"]["position_anchor"])]:
                    a = (a[0], a[1] + 3.0, a[2])                # same aisle as the hero: further along it
                self.move(c, t0 + 0.1, self.free_spot(a, [P.pos(n, ck.t1), P.pos(n, t0)], 1.6), "walk_to", L)
                P.act(c, "inspect", t0 + L * 0.5, hold=0.9)
                P.gaze(c, t0 + 0.2, None)

    # -- extras: every walk has a destination and a reason ------------------------------------------------------
    def _extras(self, beats):
        from engine.director import CUT_LEAD_S
        P = self.P
        ex = list(P.extras)
        for b in beats:
            ck = self.clock(b)
            for k, e in enumerate(b["background_extras_motion"][:len(ex)]):
                c = ex[k]
                a, z = self.at(e["path"][0]), self.at(e["path"][-1])
                if a is None or z is None:
                    continue
                P.act(c, "warp_to", max(0.0, ck.t0 - CUT_LEAD_S), target=a, hold=math.degrees(math.atan2(z[0] - a[0], -(z[1] - a[1]))))
                d = math.dist(a[:2], z[:2])
                P.act(c, "walk_to", ck.t0 + 0.2, target=z)
                P.act(c, "inspect", ck.t0 + 0.2 + d / A.WALK_SPEED + 0.2, hold=0.8)

    # -- creature -----------------------------------------------------------------------------------------------
    def creature_pos(self, t):
        if not self.P.centerpieces:
            return None
        e = self.P.centerpieces[0]
        if t < e.get("visible_from", 0.0):
            return None
        p = CV.pose(e, t)["pos"]
        return (p[0], p[1], p[2] + e.get("h", 3.0) * 0.8)

    def _creature(self, beats):
        P = self.P
        on = [b for b in beats if b["stage_actions"].get("creature_action")]
        if not on:
            return
        b0 = on[0]
        anchor = b0["stage_actions"].get("creature_anchor") or "INDOOR_BEHIND_COUNTER"
        home = self.at(anchor, None)
        if home is None:
            self.notes.append(f"creature anchor {anchor} missing; placed near the hero")
            home = self.free_spot(P.pos(self.hero), [P.pos(self.hero)], 6.0)
        interior = b0["setting_type"] == "interior"
        kind = INTERIOR_CREATURE if interior else __import__("engine.director", fromlist=["x"]).MONSTER_FOR_SET.get(
            P.set_id, "lantern_ghost")
        scale = 1.0
        if interior and P.env.get("room"):
            ceiling = P.env["room"]["max"][2]
            scale = round(min(1.0, (ceiling - 0.35) / 4.45), 3)          # lantern_ghost box top 4.45 m
        hero0 = P.pos(self.hero, self.clock(b0).t0)
        e = {"id": "monster", "kind": kind, "pos": [round(v, 3) for v in home],
             "yaw": round(CV.yaw_to(home, hero0), 1),
             "scale": scale, "h": round(4.4 * scale, 3), "visible_from": round(self.clock(b0).t0, 3), "verbs": []}
        P.centerpieces.append(e)
        P.light_events = []
        for b in on:
            ck = self.clock(b)
            sa = b["stage_actions"]
            verb, trig = sa["creature_action"], sa.get("trigger_word")
            t = self.word_time(ck, trig, ck.t0 + (ck.t1 - ck.t0) * 0.4)
            hero_p = self.at(b["hero_choreography"]["position_anchor"], P.pos(self.hero, ck.t0))
            if verb == "turn_off_light":
                P.light_events.append({"t": round(t, 3), "state": "off", "fade": 0.35, "flicker": 0.9})
                e.setdefault("raise_lantern", {"at": round(t + 0.4, 3), "dur": 1.0})   # its lantern: the only light
                P.sfx.append({"t": round(t, 3), "kind": "boom", "gain_db": -6})
            elif verb in CV_APPROACH:
                self._approach(e, b, ck, verb, t)
                P.sfx.append({"t": round(t, 3), "kind": "boom", "gain_db": 0})
            elif verb in ("scan_at_register", "reach_over_counter"):
                anchor_p = self.at(sa.get("creature_anchor"), home)
                reg0 = self.marker("REGISTER_2")
                if reg0 and math.dist(anchor_p[:2], reg0[:2]) < 3.0:   # the cashier's spot, right behind its till
                    anchor_p = (reg0[0] + CASHIER_BACK, reg0[1] + 0.1, 0.0)
                cur = CV.pose(e, ck.t0)["pos"]
                if math.dist(cur[:2], anchor_p[:2]) > 0.3:     # back at its till, under the cut
                    e["verbs"].append({"verb": "move_to", "at": round(ck.t0 - 0.05, 3), "dur": 0.02,
                                       "to": [round(v, 3) for v in anchor_p]})
                    e["verbs"].append({"verb": "stand_up", "at": round(ck.t0 - 0.05, 3), "dur": 0.02})
                reg = self.marker("REGISTER_2") if math.dist(anchor_p[:2], (self.marker("REGISTER_2") or
                                                                           (1e9, 1e9))[:2]) < 3.0 else None
                across = self.checkout_spot(reg) if reg else hero_p
                e["verbs"].append({"verb": "face", "at": round(ck.t0, 3), "dur": 0.02,
                                   "target": list(across)})                       # faces Red across the belt
                e["verbs"].append({"verb": "lean_down_to_eye_level", "at": round(max(ck.t0 + 0.1, t - 0.5), 3),
                                   "dur": 0.6, "pitch": 14.0, "drop": 0.25})       # bends over the scanner
                e["reach"] = {"at": round(t, 3), "dur": 0.9, "amount": 0.4}   # to the scanner, not across at Red
                P.sfx.append({"t": round(t + 0.3, 3), "kind": "ding", "gain_db": -4})
                self.checkout = {"beat": b["beat"], "t": t, "register": reg, "belt": self.marker("SURF_CHECKOUT_2")}
            elif verb == "turn_back_and_ignore":
                e["verbs"].append({"verb": verb, "at": round(t, 3), "dur": 1.2})
            elif verb == "guard_porch_facing_out":
                e["verbs"].append({"verb": verb, "at": 0.0, "yaw": float(e["yaw"])})
            elif verb == "emerge_from_water":
                e["verbs"].append({"verb": verb, "at": round(t, 3), "dur": 1.4, "depth": e["h"]})
                P.sfx.append({"t": round(t, 3), "kind": "splash", "gain_db": 0})
            else:                                             # watching: turns to keep the hero in view
                e["verbs"].append({"verb": "face", "at": round(ck.t0 + 0.3, 3), "dur": 1.2,
                                   "target": list(P.pos(self.hero, ck.t0 + 0.3))})
        e["verbs"].sort(key=lambda v: v["at"])

    def _approach(self, e, b, ck, verb, t):
        """It comes to the hero and (lean_down_to_eye_level) bends until its face is LEAN_GAP from theirs, at
        their eye height. Behind cover it comes from BEHIND the hero (the cart stays between them and where it
        was); otherwise straight at them. Its path goes around shelves and counters, never through them."""
        P, n = self.P, self.hero
        st = self.stations.get(b["beat"], {})
        hero_p = st.get("pos") or self.at(b["hero_choreography"]["position_anchor"], P.pos(n, ck.t0))
        eye_h = P.heights.get(n, 2.0) * 0.86
        fwd, drop = CV.lean_for(e, eye_h, CV.LEAN_PITCH)
        reach = LEAN_GAP + fwd if verb == "lean_down_to_eye_level" else 2.4
        gr = GHOST_R * e.get("scale", 1.0)
        obs = PA.Obstacles.from_env(P.env, gr)
        others = [P.pos(c, t) for c in P.perfs if c != n and P.roles[c] != "extra"]
        obs_p = obs.with_people(others, gr + PA.BODY_R)
        cur = CV.pose(e, ck.t0)["pos"]
        if st.get("cover"):
            back = _unit(hero_p[0] - st["cover"][0], hero_p[1] - st["cover"][1])
            gs = st.get("ghost_side")
            sgn = 1 if not gs or (back[0] * gs[1] - back[1] * gs[0]) > 0 else -1   # rotate toward its side
            dirs = [_rot(back, a * sgn) for a in (40, 55, 30, 70, 20)] + [_rot(back, -a * sgn) for a in (40, 55, 25)]
        else:
            dirs = [_unit(cur[0] - hero_p[0], cur[1] - hero_p[1])]
            dirs += [_rot(dirs[0], a) for a in (25, -25, 50, -50, 80, -80)]
        body = start = None
        if verb == "lean_down_to_eye_level":
            sol = SS.eye_level_approach(e, hero_p, char_h=P.heights.get(n, 2.0), standoff=LEAN_GAP, dirs=dirs,
                                        env=P.env, others=others, log=self.log, target_id=n, t=round(t, 3))
            body, fwd, drop = sol["body"], sol["fwd"], sol["drop"]
            u = sol["u"]
            far = (body[0] + u[0] * 2.2, body[1] + u[1] * 2.2, body[2])
            start = far if obs_p.free(far) and obs.segment_free(far, body) else None
            if sol["dir_rank"] is None:
                self.notes.append("creature lean spot crowded: nearest free spot used")
        else:
            for u in dirs:
                cand = (hero_p[0] + u[0] * reach, hero_p[1] + u[1] * reach, hero_p[2])
                far = (cand[0] + u[0] * 2.2, cand[1] + u[1] * 2.2, cand[2])
                walls = PA.Obstacles.from_env(P.env, 0.15)
                if obs_p.free(cand) and walls.segment_free(cand, hero_p):      # same aisle: never across a shelf
                    body, start = cand, (far if obs_p.free(far) and obs.segment_free(far, cand) else None)
                    break
        if body is None:
            u = dirs[0]
            body = PA.nearest_free((hero_p[0] + u[0] * reach, hero_p[1] + u[1] * reach, hero_p[2]), obs_p)
            self.notes.append("creature lean spot crowded: nearest free spot used")
        travel_t0 = max(ck.t0 + 0.25, t - 2.4)
        avail = max(1.0, t - 0.35 - travel_t0)
        direct = PA.find_path(cur, body, obs)
        if st.get("cover") or PA.path_length(direct) > 3.0 * avail:
            # it is suddenly there (under the cut), behind him, and drifts in the last metres
            from engine.director import CUT_LEAD_S
            start = start or body
            e["verbs"].append({"verb": "move_to", "at": round(ck.t0 - CUT_LEAD_S - 0.01, 3), "dur": 0.02,
                               "to": [round(v, 3) for v in start]})
            e["verbs"].append({"verb": "stand_up", "at": round(ck.t0 - CUT_LEAD_S - 0.01, 3), "dur": 0.02})
            e["verbs"].append({"verb": "face", "at": round(ck.t0 - CUT_LEAD_S - 0.005, 3), "dur": 0.02,
                               "target": list(hero_p)})                # already turned toward him
            path = PA.find_path(start, body, obs)
        else:
            path = direct
        e["verbs"].append({"verb": "move_to", "at": round(travel_t0, 3), "dur": round(avail, 3),
                           "to": [round(v, 3) for v in body],
                           "path": [[round(v, 3) for v in q] for q in path[1:-1]]})
        e["verbs"].append({"verb": "face", "at": round(t - 0.45, 3), "dur": 0.4, "target": list(hero_p)})
        if verb == "lean_down_to_eye_level":
            e["verbs"].append({"verb": verb, "at": round(t, 3), "dur": 0.8, "eye_h": round(eye_h, 3),
                               "pitch": sol["pitch"], "drop": round(drop, 3)})
            u = _unit(body[0] - hero_p[0], body[1] - hero_p[1])
            face = (hero_p[0] + u[0] * LEAN_GAP, hero_p[1] + u[1] * LEAN_GAP, hero_p[2] + eye_h)
            self.lean = {"beat": b["beat"], "t": t, "face": face, "body": body, "u": u, "hero": hero_p,
                         "cover": st.get("cover")}
        else:
            e["verbs"].append({"verb": verb, "at": round(t, 3), "target": list(hero_p)})
            e.setdefault("reach", {"at": round(t, 3), "dur": 0.9})

    # -- shots --------------------------------------------------------------------------------------------------
    def _shots(self, b, ck):
        if self.lean and b["beat"] == self.lean["beat"]:
            return self._lean_shots(b, ck)
        if self.checkout and b["beat"] == self.checkout["beat"]:
            return self._checkout_shots(b, ck)
        P, n = self.P, self.hero
        from engine.director import CUT_LEAD_S
        cs = b["camera_shot"]
        framing = SCALE_FRAMING.get(cs["scale"], "medium")
        style = MOVE_STYLE.get(cs["movement"], "static")
        mon = self.creature_pos(ck.t0) is not None
        partner = next((o["character_id"] for o in b["other_cast_choreography"]
                        if o["action"] in ("hiding_beside_hero", "talking_to_hero") and o["character_id"] in P.perfs),
                       None)
        cuts = [l["start"] for l in ck.lines] + [ck.t1 + 0.1]
        if len(ck.lines) == 1 and ck.t1 - ck.t0 > 3.0:       # one long line: cut on the action / trigger word
            mid = self.word_time(ck, b["stage_actions"].get("trigger_word"), ck.frac(0.5))
            if ck.t0 + 1.0 < mid < ck.t1 - 0.8:
                cuts = [ck.t0, mid, ck.t1 + 0.1]
        sa = b["stage_actions"]
        trig_t = self.word_time(ck, sa.get("trigger_word"), None) if sa.get("trigger_word") else None
        est = next((w for w in P.env.get("camera_waypoints", {}) if w.startswith("establish")), None)
        for i in range(len(cuts) - 1):
            a, z = cuts[i] - CUT_LEAD_S, cuts[i + 1] - CUT_LEAD_S
            kw = {"beat": b["kind"], "vs_beat": b["beat"], "vs_camera": f"{cs['scale']}/{cs['movement']}"}
            said = {_norm(w["text"]) for w in ck.words if a <= w["start"] < z}
            mpos = self.creature_pos((a + z) / 2)
            hpos = P.pos(n, (a + z) / 2)
            near = mpos is not None and math.dist(mpos[:2], hpos[:2]) < 4.5
            on_trigger = trig_t is not None and a <= trig_t < z
            if b is self.first_beat and i == 0 and est:          # open on the place: where are we?
                kw["vs_camera"] = "WS/establish"
                P.shot(a, z, "establish", [n], style="static", waypoint=est, **kw)
            elif on_trigger and sa["creature_action"] == "turn_off_light":
                kw["vs_camera"] = "WS/static_locked"             # the lights die: the whole store goes dark
                P.shot(a, z, "wide", [n], style="static", **kw)
            elif mpos is not None and near and (on_trigger or i % 2 == 0 or said & CREATURE_MENTION):
                # face to face: over the hero's shoulder at it, then over its shoulder down at the hero
                if on_trigger or i % 2 == 0:
                    kw["vs_camera"] = "OTS/punch_in" if on_trigger else "OTS/static_locked"
                    P.shot(a, z, "ots", [n, "monster"], style="static", shoulder="right", **kw)
                else:
                    kw["vs_camera"] = "HIGH_ANGLE/OTS"
                    P.shot(a, z, "ots", ["monster", n], style="static", shoulder="left", **kw)
            elif mpos is not None and (on_trigger or (i > 0 and said & CREATURE_MENTION)):
                kw["vs_camera"] = "LOW_ANGLE/punch_in" if on_trigger else "WS/static_locked"
                P.shot(a, z, "low_hero" if on_trigger else "wide", ["monster"],
                       style="push_in" if on_trigger else "static",
                       **(dict(kw, hits=[round(trig_t + 0.05, 3)]) if on_trigger else kw))
            elif i == 0:
                f = framing if framing not in ("ots", "low_hero") else "medium"
                if style == "whip_pan":
                    kw["whip_from"] = list(P.face(n, a))
                P.shot(a, z, f, [n], style=style, **kw)
            elif partner and i % 2 == 1:
                P.shot(a, z, "two_shot", [n, partner], style="static", **kw)
            else:
                P.shot(a, z, "wide" if i % 2 else "medium", [n], style="drift_in" if i % 2 else "static", **kw)
        if b["kind"] in ("hook", "twist", "reveal"):            # options for the key beats
            mine = [s for s in P.shots if s.get("vs_beat") == b["beat"]]
            P.variants[b["kind"]] = [mine, [dict(s, framing="wide" if s["framing"] != "ots" else "ots",
                                                 style="static") for s in mine],
                                     [dict(s, style="handheld", az=s.get("az", 0) + 30) for s in mine]]


    def _lean_shots(self, b, ck):
        """It leans down to the hero's eye level: his scared face big in the foreground, it in mid-shot at his
        shoulder (fg_two), never a macro of its hood. Three cuts: it drifts in / the lean / the smile."""
        P, n = self.P, self.hero
        from engine.director import CUT_LEAD_S
        t = self.lean["t"]
        yaw = A.root_at(P.perfs[n], t)[3]                       # his body faces the lens; the head may turn
        cuts = [ck.t0, t - 0.1]
        rest = [w["start"] for w in ck.words if w["start"] > t + 1.2]
        cuts += [rest[0]] if rest and rest[0] < ck.t1 - 1.0 else [(t + ck.t1) / 2]
        cuts.append(ck.t1 + 0.1)
        kw = {"beat": b["kind"], "vs_beat": b["beat"]}
        looks = [dict(fg_dist=2.6, fg_lat=0.6, lens=24.0, fg_aim=0.5, style="static", vs_camera="FG_TWO/wide"),
                 dict(fg_dist=2.1, fg_lat=0.75, lens=24.0, fg_aim=0.5, style="push_in", vs_camera="FG_TWO/lean",
                      hits=[round(t + 0.05, 3)]),
                 dict(fg_dist=1.9, fg_lat=0.8, lens=26.0, fg_aim=0.55, style="drift_in", vs_camera="FG_TWO/smile")]
        for i in range(3):
            lk = dict(looks[i])
            st = lk.pop("style")
            P.shot(cuts[i] - CUT_LEAD_S, cuts[i + 1] - CUT_LEAD_S, "fg_two", [n, "monster"], style=st,
                   fg_yaw=round(yaw, 2), **kw, **lk)

    @staticmethod
    def checkout_spot(reg):
        """Where the customer stands: across the belt from the till, a little up the lane from the scanner."""
        return (reg[0] - CUSTOMER_ACROSS, reg[1] + 0.35, 0.0)

    def _checkout_shots(self, b, ck):
        """The checkout climax (az 180: from up the open lane, never against the front wall): a side two-shot across the belt (it behind the register scanning his cereal,
        him across the belt, terrified), its high over-the-shoulder down onto his face, then the closing two-shot."""
        P, n = self.P, self.hero
        from engine.director import CUT_LEAD_S
        said = next((w["start"] for w in ck.words if _norm(w["text"]) in ("said", "says", "whispered")), None)
        cuts = [ck.t0]
        if said and ck.t0 + 1.0 < said < ck.t1 - 2.0:
            cuts.append(said)
        if len(ck.lines) > 1:
            cuts.append(ck.lines[-1]["start"])
        cuts.append(ck.t1 + 0.1)
        kw = {"beat": b["kind"], "vs_beat": b["beat"]}
        k = len(cuts) - 1
        sc = next((w["start"] for w in ck.words if _norm(w["text"]) in ("scanned", "scan", "beeped")), None)
        reg = self.marker("REGISTER_2")
        start = None                                             # where the next shot starts, after the insert
        for i in range(k):
            a, z = cuts[i] - CUT_LEAD_S, cuts[i + 1] - CUT_LEAD_S
            if start is not None:
                a, start = start, None
            if i == 0 and sc and reg and a < sc < z:             # the bridge from the aisle: his cereal box on the
                end = round(sc + SCAN_INSERT_S, 3)               # belt sliding into its hand at the scanner
                P.shot(a, end, "insert", [[reg[0] - 0.25, reg[1] + 0.5, reg[2] - 0.3]], style="drift_in",
                       az=SCAN_INSERT_AZ, lens=32.0, fill=0.9, vs_camera="INSERT/scanner", **kw)
                if z - end < MIN_PIECE_S + 0.4:                  # no room for the two-shot: his face comes next
                    start = end
                    continue
                a = end
            if i == k - 1 and k > 1:                             # the last line: wide, from behind its till onto
                first = P.shots[0] if P.shots else None          # his face, it looming in front ...
                loop_at = z - LOOP_HOLD_S if first and first.get("framing") == "establish" else z
                if loop_at - a < 1.4:                            # too short to read: the whole line is the loop
                    loop_at = a if loop_at < z else loop_at
                if loop_at > a:
                    P.shot(a, loop_at, "two_ots", ["monster", n], style="drift_in", shoulder="right", back=2.3,
                           lat=2.0, dz=-0.5, lens=18.0, vs_camera="OTS/closing_wide", **kw)
                if loop_at < z:                                  # ... then the opening frame again: it loops
                    P.shot(loop_at, z, "establish", [n], style="drift_in", waypoint=first.get("waypoint"),
                           beat="loop", loop=True, vs_beat=b["beat"], vs_camera="WS/loop_to_opening")
            elif i == 1:                                         # its line: over its shoulder down onto him
                P.shot(a, z, "two_ots", ["monster", n], style="static", shoulder="right", back=1.2, lat=1.45,
                       dz=-0.6, lens=22.0, vs_camera="OTS/high", **kw)
            else:                                                # the scan: both across the belt
                P.shot(a, z, "two_shot", [n, "monster"], style="static", lens=16.0, az=180.0,
                       vs_camera="TWO_SHOT/checkout", **kw)

    # -- story beats the creature plays before / after its reveal ------------------------------------------------
    DISGUISES = {"cashier": "lunchlady", "clerk": "lunchlady", "lunch lady": "lunchlady", "nurse": "doctor"}

    def _disguise(self, beats):
        """A creature the narration first calls a person ("the cashier never blinked") is first SEEN as that
        person: a cast member standing frozen at the creature's spot, smiling, never blinking, eyes on the doors.
        When the lights go out she is gone and the creature stands where she stood."""
        from engine.director import CHAR_DIR, CUT_LEAD_S
        P = self.P
        if not P.centerpieces or not P.light_events:
            return
        e = P.centerpieces[0]
        t_off = min(ev["t"] for ev in P.light_events if ev.get("state") == "off")
        words = [(w["start"], _norm(w["text"])) for b in beats for w in self.clock(b).words]
        role = next((r for r in self.DISGUISES if any(x == r.split()[0] for _, x in words if _ < t_off)), None)
        cid = self.DISGUISES.get(role)
        if not cid or cid in P.perfs or not (CHAR_DIR / f"{cid}.json").exists():
            return
        reg = self.marker("REGISTER_2")
        spot = (reg[0] + CASHIER_BACK, reg[1] + 0.1, 0.0) if reg else tuple(e["pos"])
        doors = self.marker("ENTRANCE_DOORS") or (spot[0], spot[1] - 4.0, 0.0)
        yaw = math.degrees(math.atan2(doors[0] - spot[0], -(doors[1] - spot[1])))
        P._add(cid, "disguise", spot, yaw, energy=0.12)
        p = P.perfs[cid]
        p.blinks = False
        p.visible = [(0.0, round(t_off, 3))]
        p.postures = [(0.0, "deadpan")]
        p.expressions = [(0.0, "neutral")]                       # wide open eyes, the fixed smile
        p.gaze = [(0.0, (doors[0], doors[1], 1.5))]
        breathed = next((t for t, x in words if x in ("breathed", "breathes", "breathing")), None)
        if breathed:                                             # the only thing she does: one slow breath ...
            p.actions.append(A.Action("big_breath", round(breathed - 0.1, 3)))
            p.gaze.append((round(breathed + 0.5, 3), P.face(self.hero, breathed + 0.5)))   # ... her eyes find him
        e["visible_from"] = round(t_off, 3)
        e["pos"] = [round(v, 3) for v in spot]
        for sh in P.shots:                                       # before the dark, the camera looks at her
            if sh["t0"] < t_off - 0.05 and "monster" in sh["subjects"]:
                sh["subjects"] = [cid if x == "monster" else x for x in sh["subjects"]]
                if sh["framing"] in ("low_hero",):
                    sh["framing"] = "medium"
        self.notes.append(f"disguise: the {role} ({cid}) stands at the till until the lights go out at {t_off:.2f}s")

    def _smile(self, beats):
        """'... and smiled the cashier's smile': the grin lights up in its hood on the word."""
        P = self.P
        if not P.centerpieces:
            return
        t = next((w["start"] for b in beats for w in self.clock(b).words if _norm(w["text"]) in ("smiled", "grinned")
                  and w["start"] >= P.centerpieces[0].get("visible_from", 0.0)), None)
        if t is not None:
            P.centerpieces[0]["smile"] = {"at": round(t, 3), "dur": 0.45}

    def _extras_leave(self, beats):
        """Background shoppers belong to the lit store: they are gone from the cut where the lights start to fail
        (no stranger strolling past the deli in the blackout)."""
        from engine.director import CUT_LEAD_S
        P = self.P
        fail = next((b for b in beats if b["stage_actions"].get("creature_action") == "turn_off_light"), None)
        if fail is None:
            return
        t = max(0.0, self.clock(fail).t0 - CUT_LEAD_S)
        for c in P.extras:
            P.perfs[c].visible = [(0.0, round(t, 3))]
            P.perfs[c].actions = [a for a in P.perfs[c].actions if a.start < t]

    def _dialogue_shots(self, beats):
        """A cast member who speaks a quote is on screen saying it: a two-shot from in front, her half-turned to
        him, him still staring at the threat, from the speech verb to the end of the quote (Mia whispering behind the cart, not a held shot of the monster)."""
        from engine.director import CUT_LEAD_S
        P, n = self.P, self.hero
        for c, p in P.perfs.items():
            if c == n or P.roles.get(c) in ("extra", "disguise") or not p.words:
                continue
            lines = sorted({w["line"] for w in p.words})
            for line in lines:
                ws = [w for w in p.words if w["line"] == line]
                verb = next((w["start"] for b in beats for w in self.clock(b).words if w["line"] == line
                             and _norm(w["text"]) in ("whispered", "said", "says", "shouted", "yelled", "hissed")
                             and w["start"] < ws[0]["start"]), ws[0]["start"] - 0.3)
                t0, t1 = verb - CUT_LEAD_S, ws[-1]["end"] + 0.25
                hp = A.root_at(P.perfs[n], verb)
                threat = self.creature_pos(verb)
                aim = (hp[0], hp[1])
                if threat:                                       # she half-turns: to him and the way he stares,
                    d = math.dist(threat[:2], hp[:2]) or 1.0     # so both faces read from in front of them
                    aim = (hp[0] + (threat[0] - hp[0]) / d * WHISPER_TURN_M, hp[1] + (threat[1] - hp[1]) / d * WHISPER_TURN_M)
                p.actions = [a for a in p.actions if not (a.verb == "turn_to" and verb - 0.4 < a.start < t1)]
                p.gaze = [g for g in p.gaze if not (verb - 0.4 < g[0] < t1)]
                P.act(c, "turn_to", round(verb - 0.3, 3), target=(aim[0], aim[1], 0.0))
                P.gaze(c, round(verb - 0.2, 3), P.face(n, verb))  # ... her eyes on him; he keeps staring at it
                p.gaze.sort(key=lambda g: g[0])                  # the latest look wins by time, not by order
                self.insert_shot({"t0": round(t0, 3), "t1": round(t1, 3), "framing": "two_shot",
                                  "subjects": [c, n], "style": "static", "lens": 24.0, "beat": "dialogue",
                                  "vs_camera": "TWO_SHOT/whisper"})

    def insert_shot(self, new):
        """Put a shot over [t0, t1]: shots it covers go, shots it overlaps are trimmed or split around it."""
        out = []
        for sh in self.P.shots:
            if sh["t1"] <= new["t0"] or sh["t0"] >= new["t1"]:
                out.append(sh)
                continue
            if sh["t0"] < new["t0"]:
                if new["t0"] - sh["t0"] < MIN_PIECE_S:    # a sliver left over: the new shot takes it
                    new = dict(new, t0=sh["t0"])
                else:
                    out.append(dict(sh, t1=new["t0"]))
            if sh["t1"] > new["t1"]:
                if sh["t1"] - new["t1"] < MIN_PIECE_S:
                    new = dict(new, t1=sh["t1"])
                else:
                    out.append(dict(sh, t0=new["t1"]))
        out.append(new)
        self.P.shots[:] = sorted(out, key=lambda x: x["t0"])

    # -- props: held, placed, cover -----------------------------------------------------------------------------
    def _props(self, beats):
        """The story's props from the visual script: the cereal box is in his hand from the word he grabs it,
        and on the checkout belt from the checkout cut (sliding to the scanner on 'scanned')."""
        P, n = self.P, self.hero
        from engine.director import CUT_LEAD_S, PROP_DIR, ROOT
        held_id, pick, place = None, None, None
        for b in beats:
            ck = self.clock(b)
            for layer in b["props_and_set_dressing"].values():
                for pr in layer:
                    if pr.get("state") in ("held", "picked_up") and pick is None:
                        held_id = pr["id"]
                        if pr["state"] == "picked_up" or held_id:
                            pick = getattr(self, "grab_t", None) or ck.t0 + 0.5
                    elif pr.get("state") == "on_belt" and place is None:
                        held_id = held_id or pr["id"]
                        where = pr["where"].split(":", 1)[-1]
                        place = (ck.t0 - CUT_LEAD_S, self.marker(where) or self.at(where), ck)
        if not held_id or not (PROP_DIR / f"{held_id}.json").exists():
            return
        P.props = [p for p in P.props if not p["id"].startswith("held_")]      # no stand-in soda can
        P.rule_events = [e for e in P.rule_events if e.get("prop") not in ("held_soda_can",)]
        import json as _json
        man = _json.loads((PROP_DIR / f"{held_id}.json").read_text())
        cman = P.manifests.get(n)
        cman = _json.loads((ROOT / cman).read_text()) if cman and (ROOT / cman).exists() else None
        grip = SS.in_hand(man, cman, n, "R", log=self.log, t=round(pick or 0.0, 3), prop_id=held_id)
        ev = [{"t": round(pick if pick is not None else 0.0, 3), "do": "attach", "who": n,
               "hand": grip["hand"], "offset": list(grip["offset"])}]
        if place and place[1]:
            t, pos, ck = place
            surf = where if where in (P.env.get("markers") or {}) else pos
            onto = SS.on_surface(man, surf, P.env, log=self.log, t=round(t, 3), prop_id=held_id)
            pos, surf_id = onto["pos"], onto["surface"]
            yaw = 0.0
            ev.append({"t": round(t, 3), "do": "place", "who": n, "pos": [round(v, 3) for v in pos], "yaw": yaw,
                       "surface": surf_id})
            reg = self.marker("REGISTER_2")
            sc = next((w["start"] for w in ck.words if _norm(w["text"]) in ("scanned", "scan", "beeped")), None)
            if reg and sc:
                to = SS.on_surface(man, surf_id or (pos[0], reg[1] + 0.35, pos[2]), P.env,   # slides down the
                                   at=(pos[0], reg[1] + 0.35, pos[2]), log=self.log,          # belt to it, on
                                   t=round(sc - 0.2, 3), prop_id=held_id)["pos"]              # the belt
                ev.append({"t": round(max(t + 0.05, sc - 0.2), 3), "do": "slide", "who": n,   # into the insert
                           "to": [round(v, 3) for v in to], "dur": 0.5, "surface": surf_id})
        P.props.append({"id": f"held_{held_id}", "manifest": str((PROP_DIR / f"{held_id}.json").relative_to(ROOT)),
                        "events": ev})
        # carried in front with the elbow bent (R15) from the grab until it goes down on the belt
        put_down = place[0] if place and place[1] else None
        P.act(n, "hold_item", (pick or 0.0) + 0.15, **({"release": round(put_down, 3)} if put_down else {}))


CV_APPROACH = ("lean_down_to_eye_level", "point_arm_at")


def apply(plan, visual) -> list[str]:
    st = VisualStager(plan, visual)
    st.apply()
    return st.notes
