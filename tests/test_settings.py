"""All values here are made-up test strings."""

import consolidate_secrets

from p6ri.adapters.line_api import load_line_config
from p6ri.adapters.openrouter import load_api_key
from p6ri.adapters.settings import load_settings

SECRET, TOKEN, USER = "a1" * 16, "T" * 172, "U" + "0" * 32


def write_notes(root):
    (root / "ai key.txt").write_text("test-openrouter-value\n", encoding="utf-8")
    (root / "line-bot-info.txt").write_text(
        f"Channel ID 1234567890\nChannel secret {SECRET}\nChannel access token\n{TOKEN}\n"
        f"Your user ID {USER}\n", encoding="utf-8")


def test_environment_wins_over_env_file(tmp_path):
    (tmp_path / ".env").write_text("A=file\n# B=commented\nC=\n", encoding="utf-8")
    assert load_settings(tmp_path, {}) == {"A": "file"}
    assert load_settings(tmp_path, {"A": "env"}) == {"A": "env"}


def test_notes_are_gathered_into_one_env_file(tmp_path):
    write_notes(tmp_path)
    (tmp_path / ".env.example").write_text("# comment\nLINE_CHANNEL_SECRET=\n", encoding="utf-8")
    added = consolidate_secrets.consolidate(tmp_path)
    assert "LINE_CHANNEL_SECRET" in added and "OPENROUTER_API_KEY" in added
    text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert text.count("LINE_CHANNEL_SECRET=") == 1 and text.startswith("# comment")
    assert load_api_key(tmp_path, {}) == "test-openrouter-value"
    config = load_line_config(tmp_path, {})
    assert (config.channel_secret, config.access_token, config.tester_ids) == (SECRET, TOKEN, (USER,))
    assert SECRET not in repr(config) and TOKEN not in repr(config)


def test_existing_values_are_not_overwritten(tmp_path):
    write_notes(tmp_path)
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=kept\n", encoding="utf-8")
    assert "OPENROUTER_API_KEY" not in consolidate_secrets.consolidate(tmp_path)
    assert load_api_key(tmp_path, {}) == "kept"
    assert consolidate_secrets.consolidate(tmp_path) == []
