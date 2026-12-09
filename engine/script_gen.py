"""Premise -> structured beat sheet and narration script (Step 3, part 1).

Two formats (config script.default_format, or --format):
    punchline   45-60 s loop: hook, exception, 3 escalating gags, twist, punchline + comment prompt ending
                "Because in this town..." so the last word flows into the hook (150-200 words)
    mystery     2:00-2:45 arc in 8 parts: rule, arrival/warning, gags, slip, mystery, reveal (twist), punchline, loop hook

Two writers:
    anthropic   Claude writes the script as JSON (structured outputs). Used when credentials exist (ANTHROPIC_API_KEY or
                an `ant auth login` profile) and script.llm_backend is auto/anthropic.
    template    Offline, seeded fallback. Generic but always valid, so the rest of the pipeline never waits on a network.

Output (episodes/<slug>/script.json):
    {premise, format, title, rule, hook, cast:[{id, role}], beats:[{id, kind, visual}],
     lines:[{id, beat, speaker, text, twist}], words, writer}
Exactly one line carries twist=True: voice_align puts the dramatic pause right before it.

    python -m engine.script_gen "In this town, secrets turn into mice" --format punchline
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
from pathlib import Path

from engine.config import ROOT, load_config

# Spoken-length targets. Narration ends up ~3 words/s after the 1.25x speed-up, so these word counts land on the
# format's running time (punchline 45-60 s, mystery 2:00-2:45).
WORD_RANGE = {"punchline": (150, 200), "mystery": (360, 500)}
RULE_MAX_WORDS = 9          # "the rule in under 10 words"
MAX_CAST = 4                # speaking characters, narrator included

PUNCHLINE_KINDS = ["hook", "exception", "escalation", "escalation", "escalation", "twist", "punchline"]
MYSTERY_KINDS = ["rule", "arrival", "gags", "slip", "mystery", "reveal", "punchline", "loop"]
TWIST_KIND = {"punchline": "twist", "mystery": "reveal"}

# Preferred cast per role, first one found in assets/characters wins. Distinct silhouettes: a kid in a cap, an
# adult neighbor, the suited mayor, an officer.
ROLE_PICKS = {
    "narrator": ["red", "ben", "mia", "kai"],
    "neighbor": ["neighbor", "grandma", "gary", "rosa"],
    "mayor": ["mayor", "principal", "doctor_suit"],
    "friend": ["mia", "zoe", "milo", "theo"],
}


# ----------------------------------------------------------------------------- premise + cast
def parse_rule(premise: str) -> str:
    """'In this town, secrets turn into MICE!' -> 'secrets turn into mice'."""
    r = premise.strip().strip('"').strip()
    r = re.sub(r"^(in this (town|world))[\s,:;-]*", "", r, flags=re.I)
    r = r.rstrip(".!?… ").strip()
    if r and not (len(r) > 1 and r[:2].isupper()):     # keep acronyms, lower the first letter
        r = r[0].lower() + r[1:]
    # all-caps words are shouting in titles, not proper nouns
    r = " ".join(w.lower() if w.isupper() and len(w) > 1 else w for w in r.split())
    return r


def slugify(text: str, n: int = 6) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return "_".join(words[:n]) or "episode"


def available_characters() -> list[str]:
    d = ROOT / "assets" / "characters"
    return sorted(p.stem for p in d.glob("*.json")) if d.exists() else []


def pick_cast(roles: list[str], chars: list[str] | None = None) -> list[dict]:
    chars = available_characters() if chars is None else chars
    used, cast = set(), []
    for role in roles:
        pick = next((c for c in ROLE_PICKS.get(role, []) if c in chars and c not in used), None)
        pick = pick or next((c for c in chars if c not in used), role)   # any free character, else the role name
        used.add(pick)
        cast.append({"id": pick, "role": role})
    return cast


# ----------------------------------------------------------------------------- template writer
# {r} is the rule clause ("secrets turn into mice"). Lines stay generic on purpose: they must read well for any rule.
# Each slot has variants; the seed picks one, so reruns are reproducible and different seeds give different takes.
PUNCHLINE_T = {
    "hook": [["In this town, {r}."]],
    "exception": [
        ["Nobody here even blinks anymore. Not the mailman, not my teacher, not even my own mom.",
         "Everyone acts like it's the most normal thing in the world. Everyone except me."],
        ["It's been like this since before I was born, and the whole town treats it like the weather.",
         "Everyone just shrugs and moves on. Everyone except me."],
    ],
    "escalation": [
        ["At school, it happened right in the middle of a math test, and the whole class just kept on writing."],
        ["At the grocery store, it happened in the checkout line. The cashier didn't even look up.",
         "She just asked, \"Paper or plastic?\""],
        ["Then it happened at the mayor's big speech, live on stage, in front of the entire town.",
         "And everybody clapped like it was part of the show."],
        ["At my birthday party, it happened while I was blowing out the candles.",
         "My grandma said, \"Make a wish, sweetie,\" like nothing was wrong."],
        ["Even at the doctor's office, it happened twice in the waiting room, and the nurse just called the next name."],
    ],
    "pressure": [
        ["So I made one rule of my own. No matter what, I would never let it happen to me."],
        ["So I promised myself one thing. Whatever happened, it would never, ever happen to me."],
    ],
    "twist": [
        ["That plan worked perfectly. Every single day. Until this morning, when it happened to me, in front of everyone."],
        ["And it worked, for twelve whole years. Then this morning, at the bus stop, it finally happened to me."],
    ],
    "punchline": [
        ["And for the first time in my life, the whole town stopped and stared.",
         "Turns out it's only normal when it happens to somebody else.",
         "Would you last one day here? Tell me in the comments. Because in this town..."],
        ["The whole street went silent. Then my mom leaned over and whispered, \"Welcome to the club.\"",
         "So now I'm the one pretending it's normal.",
         "Could you live here? Let me know in the comments. Because in this town..."],
    ],
}

MYSTERY_T = {
    "rule": [["In this town, {r}."]],
    "arrival": [
        ["We moved here on a Tuesday. I was carrying the last box inside when our neighbor walked straight over.",
         "She grabbed my arm, looked around, and said, \"You know the rule, right? Here, {r}. Don't ever ask why.\"",
         "Then she went back inside and closed every single curtain in her house."],
        ["My family moved here in the middle of the night, because the moving truck was six hours late.",
         "Our new neighbor was waiting on the porch anyway. The first thing he said was, \"Here, {r}.\"",
         "The second thing he said was, \"And whatever you do, don't ask the mayor about it.\""],
    ],
    "gags": [
        ["The first week was the strangest week of my life. At school, it happened during roll call, and the teacher just kept reading names.",
         "At the diner, it happened right next to my pancakes. The waitress topped up my orange juice and walked away.",
         "At the park, it happened to a whole soccer team at once, and the referee didn't even blow the whistle.",
         "Even the town newspaper printed it on page nine, right between the weather and the bake sale results.",
         "Everybody here had a little routine for it. A nod, a shrug, a quick look at the clock tower. Then back to normal."],
        ["By Friday I had seen it happen everywhere. In the library, the librarian just stamped the books a little louder.",
         "At the barber shop, it happened mid haircut, and the barber kept on trimming like a professional.",
         "At the bus stop, it happened to the bus driver, and somehow we still arrived three minutes early.",
         "Every time, people did the same thing. They glanced up at the old clock tower, counted to three, and carried on.",
         "Nobody ever talked about it. Not once. Not even the kids."],
    ],
    "slip": [
        ["Then, on Saturday, I made a mistake. At dinner I asked my dad, out loud, why it happens here and nowhere else.",
         "The whole restaurant went quiet. A fork hit the floor. Somebody's baby stopped crying mid scream.",
         "My dad paid the bill, grabbed my hand, and we walked home without saying a single word."],
        ["Then my little brother broke the only rule nobody ever told us. He asked about it at school, during show and tell.",
         "The teacher's smile froze. She wrote something on a pink slip, folded it twice, and sent it straight to the mayor.",
         "That night, a black car parked outside our house and just sat there, engine running."],
    ],
    "mystery": [
        ["That night I couldn't sleep. At exactly midnight, every streetlight in town switched off at once.",
         "I looked out the window and saw them. Everyone. The neighbor, the teacher, the waitress, the referee.",
         "All of them walking in a perfect line toward the old clock tower, carrying flashlights.",
         "So I put on my shoes, and I followed them, staying in the shadows the whole way there.",
         "The tower door was open. Inside, there was a staircase going down, not up. Way, way down."],
        ["At midnight the clock tower rang thirteen times. I counted twice to be sure.",
         "Then the whole town came out of their houses in pajamas, holding candles, and started walking toward the square.",
         "I snuck out the back door and followed them through the fog, past the school and the dark diner.",
         "In the middle of the square was a hatch I had never noticed before, with a ladder going down into the ground.",
         "One by one, they climbed in. When the last one disappeared, I took a deep breath and climbed in after them."],
    ],
    "reveal": [
        ["At the bottom was a giant room full of machines, humming and blinking in the dark.",
         "And right in the middle sat the reason {r}. A tiny control panel, with one big red lever, held in place by duct tape.",
         "The whole town stood around it in silence, taking turns pushing the lever back up whenever it slipped."],
        ["Down there was an enormous cave, lit by hundreds of candles.",
         "And in the middle sat the oldest man I had ever seen, fast asleep in a rocking chair, snoring like a chainsaw.",
         "Every time he snored, the ground shook a little, and that's why {r}. The whole town was down there whispering, keeping him asleep."],
    ],
    "punchline": [
        ["Then a hand landed on my shoulder. It was the mayor.",
         "He looked down at me, sighed, and said, \"Well, now you know. Grab a lever, kid. Your shift starts Tuesday.\""],
        ["Then the mayor turned around and looked right at me.",
         "He didn't yell. He just handed me a candle and said, \"Congratulations. You're on the night shift now.\""],
    ],
    "loop": [
        ["So now I'm the one who walks up to every new family the day they move in.",
         "I grab their arm, I look around, and I tell them the only thing they really need to know.",
         "In this town, {r}."],
    ],
}

VISUALS = {
    "hook": "Wide establishing shot: the rule happening in the open street while townsfolk ignore it.",
    "exception": "Narrator alone in frame, the only shocked face among calm townsfolk.",
    "escalation": "Fast gag: the rule happens in a new everyday place, bystanders do not react.",
    "twist": "Freeze, push in on the narrator as it finally happens to them.",
    "punchline": "Crowd turns to stare; hold on the narrator's face, then a beat for the comment prompt.",
    "rule": "Wide establishing shot of the town with the rule happening in plain sight.",
    "arrival": "Moving truck, the neighbor hurries over and whispers the warning.",
    "gags": "Montage of 3-5 quick examples of daily life under the rule.",
    "slip": "The rule-breaking moment: a silent room, everyone turning to look.",
    "mystery": "Night: lights out, townsfolk walking in a line, the narrator following in shadow.",
    "reveal": "The hidden place and the true reason, lit dramatically.",
    "loop": "Bookend: the narrator now greets a new family, matching the opening frame.",
}


def _pick(pool: list, rng: random.Random):
    return pool[rng.randrange(len(pool))]


def template_script(premise: str, fmt: str, seed: int = 0, chars: list[str] | None = None) -> dict:
    rng = random.Random(f"{seed}:{premise}:{fmt}")     # str seed: stable across runs and Python versions
    rule = parse_rule(premise)
    T = PUNCHLINE_T if fmt == "punchline" else MYSTERY_T
    blocks: list[tuple[str, list[str], str]] = []      # (kind, lines, speaker role)
    if fmt == "punchline":
        gags = rng.sample(T["escalation"], 3)
        blocks += [("hook", _pick(T["hook"], rng), "narrator"),
                   ("exception", _pick(T["exception"], rng), "narrator")]
        blocks += [("escalation", g, "narrator") for g in gags]
        # the narrator's own rule is the setup the twist pays off: it rides at the end of the last gag beat
        blocks[-1] = ("escalation", blocks[-1][1] + _pick(T["pressure"], rng), "narrator")
        blocks += [("twist", _pick(T["twist"], rng), "narrator"),
                   ("punchline", _pick(T["punchline"], rng), "narrator")]
        cast = pick_cast(["narrator", "friend", "mayor"], chars)
    else:
        for kind in MYSTERY_KINDS:
            blocks.append((kind, _pick(T[kind], rng), "narrator"))
        cast = pick_cast(["narrator", "neighbor", "mayor"], chars)
    return _assemble(premise, fmt, rule, blocks, cast, writer="template")


def _assemble(premise, fmt, rule, blocks, cast, writer, title=None) -> dict:
    beats, lines = [], []
    twist_kind = TWIST_KIND[fmt]
    twist_set = False
    for bi, (kind, texts, speaker) in enumerate(blocks, 1):
        bid = f"b{bi:02d}"
        beats.append({"id": bid, "kind": kind, "visual": VISUALS.get(kind, "")})
        for t in texts:
            text = t.replace("{r}", rule).strip()
            is_twist = (kind == twist_kind and not twist_set)
            twist_set = twist_set or is_twist
            lines.append({"id": f"l{len(lines) + 1:03d}", "beat": bid, "speaker": speaker, "text": text,
                          "twist": is_twist})
    hook = lines[0]["text"] if lines else ""
    return {
        "premise": premise, "format": fmt, "title": title or f"In This Town, {rule[:1].upper()}{rule[1:]}",
        "rule": rule, "hook": hook, "cast": cast, "beats": beats, "lines": lines,
        "words": sum(count_words(l["text"]) for l in lines), "writer": writer,
    }


# ----------------------------------------------------------------------------- validation
def count_words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text))


def validate(script: dict) -> list[str]:
    """Problems that break the format. Empty list = valid."""
    p = []
    fmt = script.get("format")
    if fmt not in WORD_RANGE:
        return [f"unknown format {fmt!r}"]
    rule_words = count_words(script.get("rule", ""))
    if not 1 <= rule_words <= RULE_MAX_WORDS:
        p.append(f"rule has {rule_words} words; the hook rule must be 1-{RULE_MAX_WORDS} words")
    lines = script.get("lines", [])
    if not lines:
        return p + ["no lines"]
    first = lines[0]["text"].lower()
    if not first.startswith(("in this town", "in this world")):
        p.append("first line must open with 'In this town' / 'In this world'")
    lo, hi = WORD_RANGE[fmt]
    words = sum(count_words(l["text"]) for l in lines)
    if not lo <= words <= hi:
        p.append(f"{words} words; {fmt} needs {lo}-{hi}")
    twists = [l for l in lines if l.get("twist")]
    if len(twists) != 1:
        p.append(f"{len(twists)} twist lines; need exactly 1")
    kinds = [b["kind"] for b in script.get("beats", [])]
    want = PUNCHLINE_KINDS if fmt == "punchline" else MYSTERY_KINDS
    if fmt == "mystery" and kinds != want:
        p.append(f"mystery beats must be {want}, got {kinds}")
    if fmt == "punchline" and (kinds[:2] != want[:2] or kinds[-2:] != want[-2:] or kinds.count("escalation") < 3):
        p.append(f"punchline beats must be hook, exception, 3+ escalation, twist, punchline; got {kinds}")
    speakers = {l["speaker"] for l in lines}
    roles = {c["role"] for c in script.get("cast", [])}
    if len(roles) > MAX_CAST:
        p.append(f"{len(roles)} cast roles; max {MAX_CAST}")
    if speakers - roles:
        p.append(f"speakers not in cast: {sorted(speakers - roles)}")
    beat_ids = {b["id"] for b in script.get("beats", [])}
    if any(l["beat"] not in beat_ids for l in lines):
        p.append("a line points at a missing beat")
    if any(not l["text"].strip() for l in lines):
        p.append("empty line")
    return p


# ----------------------------------------------------------------------------- Claude writer
SCRIPT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "rule", "beats"],
    "properties": {
        "title": {"type": "string"},
        "rule": {"type": "string", "description": "the town rule, 1-9 words, no 'In this town' prefix"},
        "beats": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["kind", "visual", "lines"],
                "properties": {
                    "kind": {"type": "string"},
                    "visual": {"type": "string", "description": "what the viewer sees, one sentence"},
                    "lines": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["speaker", "text"],
                            "properties": {"speaker": {"type": "string"}, "text": {"type": "string"}},
                        },
                    },
                },
            },
        },
    },
}

SYSTEM_PROMPT = """You write narration for "In This Town" vertical Shorts: blocky Roblox-style 3D micro-stories read by \
one fast, energetic narrator. Every video opens with a single bizarre town rule and escalates through quick visual gags \
to a twist.

Rules for every script:
- The first line is exactly "In this town, <rule>." The rule is 1-9 words and can be shown on screen at once.
- Every sentence must be something the viewer can SEE: places, objects, reactions. No abstract commentary.
- Short spoken sentences, plain words, no stage directions, no emojis, no sound-effect words.
- Use only the speakers you are given (role names). Most lines are "narrator"; other roles only for short quoted lines.
- The story stays inside the premise. Don't add new rules.

Formats:
punchline (150-200 words total), beat kinds in order: hook, exception (narrator is the odd one out), escalation x3 \
(three fast gags showing social pressure or consequences, each in a new place), twist (the rule backfires or the \
narrator wins publicly), punchline (a short, punchy final sentence with a comment prompt, ending on the words \
"Because in this town..." so the video loops straight back into the hook).
mystery (360-500 words total), beat kinds in order: rule, arrival (a neighbor warns the narrator), gags (3-5 rapid \
examples of life under the rule), slip (someone breaks the rule), mystery (clues, a night outing), reveal (the dark or \
absurd true reason the rule exists), punchline (delivered by the mayor or a parent), loop (the last line bridges back \
into the first line so the video loops)."""


def _has_anthropic_credentials() -> bool:
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True
    return (Path.home() / ".config" / "anthropic").exists()      # `ant auth login` profile


def claude_script(premise: str, fmt: str, cast: list[dict], model: str, problems: list[str] | None = None,
                  client=None) -> dict:
    import anthropic

    client = client or anthropic.Anthropic()
    roles = [c["role"] for c in cast]
    ask = (f"Premise: {premise}\nFormat: {fmt}\nSpeakers (roles): {', '.join(roles)}\n"
           f"Write the script as JSON.")
    if problems:
        ask += "\nYour previous draft had these problems, fix them:\n- " + "\n- ".join(problems)
    resp = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",                 # a policy decline re-runs on a fallback model inside the same call
        system=SYSTEM_PROMPT,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCRIPT_SCHEMA}},
        messages=[{"role": "user", "content": ask}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("Claude declined to write this premise")
    text = next(b.text for b in resp.content if b.type == "text")
    data = json.loads(text)
    rule = parse_rule(data["rule"])
    blocks = [(b["kind"], [l["text"] for l in b["lines"]], None) for b in data["beats"]]
    script = _assemble(premise, fmt, rule, [(k, t, "narrator") for k, t, _ in blocks], cast, writer=f"claude:{model}",
                       title=data.get("title"))
    # keep Claude's speakers (assemble defaulted them to the narrator)
    flat = [l for b in data["beats"] for l in b["lines"]]
    for line, src in zip(script["lines"], flat):
        line["speaker"] = src["speaker"] if src["speaker"] in roles else "narrator"
    return script


# ----------------------------------------------------------------------------- entry points
def generate(premise: str, fmt: str | None = None, seed: int = 0, backend: str | None = None) -> dict:
    cfg = load_config().get("script", {})
    fmt = fmt or cfg.get("default_format", "punchline")
    if fmt not in WORD_RANGE:
        raise ValueError(f"format must be punchline or mystery, not {fmt!r}")
    rule = parse_rule(premise)
    if count_words(rule) > RULE_MAX_WORDS:
        raise ValueError(f"rule '{rule}' has {count_words(rule)} words; keep it to {RULE_MAX_WORDS} or fewer")
    backend = backend or cfg.get("llm_backend", "auto")
    use_claude = backend == "anthropic" or (backend == "auto" and _has_anthropic_credentials())
    if use_claude:
        roles = ["narrator", "neighbor", "mayor"] if fmt == "mystery" else ["narrator", "friend", "mayor"]
        cast = pick_cast(roles)
        model = cfg.get("anthropic_model", "claude-opus-5-5")
        script, problems = None, None
        try:
            for _ in range(2):                               # one repair round with the validator's notes
                script = claude_script(premise, fmt, cast, model, problems)
                problems = validate(script)
                if not problems:
                    return script
        except Exception as e:                               # no network / no valid sign-in: auto falls back
            if backend == "anthropic":
                raise
            problems = [f"{type(e).__name__}: {e}"[:200]]
        if backend == "anthropic":
            raise ValueError("Claude's script is still invalid: " + "; ".join(problems))
        print("[script_gen] Claude draft invalid (" + "; ".join(problems) + "), using the template writer",
              file=sys.stderr)
    script = template_script(premise, fmt, seed)
    problems = validate(script)
    if problems:
        raise ValueError("template script invalid: " + "; ".join(problems))
    return script


def narration_text(script: dict) -> str:
    """Plain narration with the [TWIST] marker, for reading or recording by hand."""
    out = []
    for l in script["lines"]:
        out.append(("[TWIST] " if l["twist"] else "") + l["text"])
    return "\n".join(out) + "\n"


def write_episode(script: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "narration.txt").write_text(narration_text(script), encoding="utf-8")
    return out_dir / "script.json"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("premise")
    ap.add_argument("--format", choices=sorted(WORD_RANGE), default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--backend", choices=["auto", "anthropic", "template"], default=None)
    ap.add_argument("--out", help="episode folder (default episodes/<slug>)")
    a = ap.parse_args(argv)
    script = generate(a.premise, a.format, a.seed, a.backend)
    out = Path(a.out) if a.out else ROOT / "episodes" / slugify(script["rule"])
    path = write_episode(script, out)
    print(f"{path}  [{script['writer']}, {script['format']}, {script['words']} words, {len(script['lines'])} lines]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
