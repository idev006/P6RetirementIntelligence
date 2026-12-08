import io
from datetime import date

import pytest

from p6ri.adapters.memory import FixedClock
from p6ri.adapters.config_store import SqliteConfigStore
from p6ri.adapters.sqlite_store import Database
from p6ri.composition import build_gateway
from p6ri.domain.theme import PRESETS, SYSTEM_ADMIN, contrast_with_white
from p6ri.presentation import line, shell, view
from uc_fixture import repository


def gateway(tmp_path, preview=False):
    return build_gateway(repository(), FixedClock(date(2026, 12, 8)), preview=preview,
                         config_store=SqliteConfigStore(Database(tmp_path / "state.db")))


def publish(target, role=SYSTEM_ADMIN, **payload):
    return target.execute("theme.publish", payload, role)


def test_every_preset_is_readable():
    assert all(contrast_with_white(t.primary) >= 4.5 for t in PRESETS.values())


@pytest.mark.parametrize("role", ["", "editor", "SYSTEM_ADMIN"])
def test_only_system_admin_may_change(tmp_path, role):
    target = gateway(tmp_path)
    assert publish(target, role, name="navy")["code"] == "forbidden"
    assert target.execute("theme.rollback", role=role)["code"] == "forbidden"
    assert target.theme()["name"] == "plain"


def test_role_cannot_be_claimed_in_payload_or_chat(tmp_path):
    target = gateway(tmp_path)
    claimed = {"name": "navy", "role": SYSTEM_ADMIN}  # in the payload, not the trusted argument
    assert target.execute("theme.publish", claimed)["code"] == "forbidden"
    out = io.StringIO()
    shell.run(target, ["theme.publish name=navy role=system_admin"], out)
    target.chat("u", "theme.publish name=navy")
    assert "forbidden" in out.getvalue() and target.theme()["name"] == "plain"


@pytest.mark.parametrize(("payload", "code"), [
    ({"name": "neon"}, "unknown_theme"),
    ({"name": "navy", "primary": "red"}, "bad_color"),
    ({"name": "navy", "primary": "#FFFF00"}, "low_contrast"),
    ({"name": "navy", "title": "x" * 41}, "bad_title"),
    ({"name": "navy", "layout": "text"}, "not_editable"),
    ({"name": "navy", "warning": ""}, "not_editable"),
])
def test_invalid_theme_is_rejected(tmp_path, payload, code):
    target = gateway(tmp_path)
    assert publish(target, **payload)["code"] == code and target.theme()["version"] == "0"


def test_change_applies_to_a_running_bot_and_rolls_back(tmp_path):
    running, admin = gateway(tmp_path), gateway(tmp_path)
    publish(admin, name="navy")
    publish(admin, name="maroon", title="ทดสอบ")
    assert (running.theme()["name"], running.theme()["title"]) == ("maroon", "ทดสอบ")
    admin.execute("theme.rollback", role=SYSTEM_ADMIN)
    assert (running.theme()["name"], running.theme()["version"]) == ("navy", "3")
    admin.execute("theme.rollback", role=SYSTEM_ADMIN)
    assert running.theme()["name"] == "plain"


def card_texts(node):
    if isinstance(node, dict):
        if node.get("type") == "text":
            yield node["text"]
        for value in node.values():
            yield from card_texts(value)
    elif isinstance(node, list):
        for item in node:
            yield from card_texts(item)


@pytest.mark.parametrize("name", ["navy", "maroon", "large"])
def test_themes_never_change_the_content(tmp_path, name):
    target = gateway(tmp_path, preview=True)
    publish(target, name=name)
    for text in ["สวัสดี", "บำนาญคืออะไร", "สมาชิกกู้เงินจากกองทุนได้ไหม"]:
        result = target.chat("u", text)
        built = line.messages(result, target.theme())
        assert built[0]["type"] == "flex"
        shown = list(card_texts(built[0]["contents"]))
        assert shown[1:] == view.blocks(result)  # title first, then the exact blocks
        buttons = [b["action"]["text"] for b in
                   built[0]["contents"].get("footer", {}).get("contents", [])]
        assert buttons == [value for _, value in view.choices(result)]


def test_long_reply_falls_back_to_plain_messages(tmp_path):
    result = {"text": "ก" * 2000, "answers": [], "choices": []}
    built = line.messages(result, PRESETS["navy"].as_dict())
    assert [m["type"] for m in built] == ["text"]
