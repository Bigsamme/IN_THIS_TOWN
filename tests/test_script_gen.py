import json

import pytest

from engine import script_gen as g

PREMISES = ["In this town, secrets turn into MICE!", "In this world, nobody is allowed to sleep",
            "everyone's age changes every day"]


@pytest.mark.parametrize("fmt", ["punchline", "mystery"])
@pytest.mark.parametrize("premise", PREMISES)
def test_template_scripts_are_valid(premise, fmt):
    for seed in range(8):
        s = g.template_script(premise, fmt, seed)
        assert g.validate(s) == [], (seed, g.validate(s))
        assert s["lines"][0]["text"].startswith("In this town, ")
        assert sum(l["twist"] for l in s["lines"]) == 1
        twist = next(l for l in s["lines"] if l["twist"])
        assert next(b for b in s["beats"] if b["id"] == twist["beat"])["kind"] == g.TWIST_KIND[fmt]
        assert len({c["role"] for c in s["cast"]}) <= g.MAX_CAST
        assert "{r}" not in json.dumps(s)


def test_template_is_deterministic_per_seed():
    a = g.template_script(PREMISES[0], "punchline", 3)
    b = g.template_script(PREMISES[0], "punchline", 3)
    assert a == b
    texts = {g.narration_text(g.template_script(PREMISES[0], "punchline", s)) for s in range(6)}
    assert len(texts) > 1                       # different seeds give different takes


def test_parse_rule():
    assert g.parse_rule("In this town, secrets turn into MICE!") == "secrets turn into mice"
    assert g.parse_rule("In this world: Everyone is a gamer.") == "everyone is a gamer"
    assert g.parse_rule("dogs run the bank") == "dogs run the bank"


def test_long_rule_rejected():
    with pytest.raises(ValueError):
        g.generate("In this town, every single person has to wear a giant hat made of cheese on Tuesdays",
                   backend="template")


def test_validate_catches_problems():
    s = g.template_script(PREMISES[0], "punchline", 0)
    bad = json.loads(json.dumps(s))
    for l in bad["lines"]:
        l["twist"] = False
    bad["lines"] = bad["lines"][:3]
    probs = " ".join(g.validate(bad))
    assert "twist" in probs and "words" in probs


def test_narration_marks_twist():
    s = g.template_script(PREMISES[1], "mystery", 1)
    txt = g.narration_text(s)
    assert txt.count("[TWIST]") == 1


def test_cast_uses_real_characters():
    chars = ["red", "mia", "mayor", "neighbor", "zoe"]
    cast = g.pick_cast(["narrator", "neighbor", "mayor"], chars)
    assert [c["id"] for c in cast] == ["red", "neighbor", "mayor"]
    cast = g.pick_cast(["narrator", "friend"], ["mia"])        # narrator takes mia, friend falls back to the role
    assert [c["id"] for c in cast] == ["mia", "friend"]


class _FakeBlock:
    def __init__(self, text):
        self.type, self.text = "text", text


class _FakeClient:
    """Stands in for anthropic.Anthropic(): returns a canned structured-output reply."""

    def __init__(self, payload):
        self.payload, self.kwargs = payload, None
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.kwargs = kw
        return type("R", (), {"stop_reason": "end_turn", "content": [_FakeBlock(json.dumps(self.payload))]})()


def test_claude_script_maps_json_and_keeps_speakers():
    tpl = g.template_script(PREMISES[0], "punchline", 0)
    beats = []
    for b in tpl["beats"]:
        lines = [{"speaker": l["speaker"], "text": l["text"]} for l in tpl["lines"] if l["beat"] == b["id"]]
        beats.append({"kind": b["kind"], "visual": b["visual"], "lines": lines})
    beats[3]["lines"].append({"speaker": "mayor", "text": "Paper or plastic?"})
    beats[4]["lines"].append({"speaker": "ghost", "text": "Boo."})      # unknown role -> narrator
    client = _FakeClient({"title": "Mice", "rule": "secrets turn into mice", "beats": beats})
    cast = g.pick_cast(["narrator", "friend", "mayor"])
    s = g.claude_script(PREMISES[0], "punchline", cast, "claude-opus-5-5", client=client)
    assert g.validate(s) == []
    assert s["writer"] == "claude:claude-opus-5-5"
    assert any(l["speaker"] == "mayor" for l in s["lines"])
    assert not any(l["speaker"] == "ghost" for l in s["lines"])
    kw = client.kwargs
    assert kw["model"] == "claude-opus-5-5"
    assert kw["output_config"]["format"]["type"] == "json_schema"
