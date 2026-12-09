"""All values here are made-up test strings."""

from p6ri.adapters.line_api import load_line_config
from p6ri.adapters.openrouter import load_api_key
from p6ri.adapters.settings import load_settings

SECRET, TOKEN, USER = "a1" * 16, "T" * 172, "U" + "0" * 32


def test_environment_wins_over_env_file(tmp_path):
    (tmp_path / ".env").write_text("A=file\n# B=commented\nC=\n", encoding="utf-8")
    assert load_settings(tmp_path, {}) == {"A": "file"}
    assert load_settings(tmp_path, {"A": "env"}) == {"A": "env"}


def test_keys_are_read_from_the_one_env_file_and_never_shown(tmp_path):
    (tmp_path / ".env").write_text(
        f"OPENROUTER_API_KEY=test-openrouter-value\nLINE_CHANNEL_SECRET={SECRET}\n"
        f"LINE_CHANNEL_ACCESS_TOKEN={TOKEN}\nLINE_TESTER_IDS={USER}\n", encoding="utf-8")
    assert load_api_key(tmp_path, {}) == "test-openrouter-value"
    config = load_line_config(tmp_path, {})
    assert (config.channel_secret, config.access_token, config.tester_ids) == (SECRET, TOKEN, (USER,))
    assert SECRET not in repr(config) and TOKEN not in repr(config)
