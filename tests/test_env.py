"""The project .env loader: format rules, aliases for common misspellings, shell variables win."""
import os

from engine import config


def test_load_env_parses_quotes_comments_export_and_aliases(tmp_path, monkeypatch):
    for k in ("ELEVENLABS_API_KEY", "ANTHROPIC_API_KEY", "BLENDER_BIN", "SOME_FLAG"):
        monkeypatch.delenv(k, raising=False)
    p = tmp_path / ".env"
    p.write_text('# comment\n\nELLEVEN_LABS_API_KEY="abc 123"\nexport ANTHROPIC_API_KEY=\'sk-x\'\n'
                 "BLENDER_BIN=/a b/Blender  # local build\nnot a line\n")
    names = config.load_env(p)
    assert set(names) == {"ELEVENLABS_API_KEY", "ANTHROPIC_API_KEY", "BLENDER_BIN"}
    assert os.environ["ELEVENLABS_API_KEY"] == "abc 123"
    assert os.environ["ANTHROPIC_API_KEY"] == "sk-x"
    assert os.environ["BLENDER_BIN"] == "/a b/Blender"


def test_shell_variables_win_unless_override(tmp_path, monkeypatch):
    monkeypatch.setenv("SOME_FLAG", "shell")
    p = tmp_path / ".env"
    p.write_text("SOME_FLAG=file\n")
    assert config.load_env(p) == [] and os.environ["SOME_FLAG"] == "shell"
    config.load_env(p, override=True)
    assert os.environ["SOME_FLAG"] == "file"


def test_missing_file_is_fine(tmp_path):
    assert config.load_env(tmp_path / "nope.env") == []


def test_close_misspellings_map_to_the_real_name(tmp_path, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    p = tmp_path / ".env"
    p.write_text("ELLEVENLAPS_API_KEY=k\nMY_OWN_SETTING=1\n")
    names = config.load_env(p)
    assert "ELEVENLABS_API_KEY" in names and "MY_OWN_SETTING" in names
    monkeypatch.delenv("MY_OWN_SETTING", raising=False)
