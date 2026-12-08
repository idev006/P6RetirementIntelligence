"""D-05 / ADR-019: one versioned registry with validation, audit, rollback and pinning."""

import json
from datetime import date

import pytest

from p6ri.adapters.config_store import ConfigConflict, SqliteConfigStore
from p6ri.adapters.memory import FixedClock
from p6ri.adapters.sqlite_store import Database
from p6ri.composition import ai_policy, build_gateway, load_defaults
from p6ri.domain.config import SCHEMA, validate, DEFAULTS
from p6ri.domain.theme import SYSTEM_ADMIN
from uc_fixture import repository

CLOCK = FixedClock(date(2026, 12, 8))


def gateway(tmp_path, **kwargs):
    return build_gateway(repository(), CLOCK,
                         config_store=SqliteConfigStore(Database(tmp_path / "c.db")), **kwargs)


def admin(target, command, **payload):
    return target.execute(command, payload, SYSTEM_ADMIN)


def values(target):
    return json.loads(target.execute("config.list")["data"]["values"])


def test_defaults_and_profiles_are_valid():
    for key, setting in SCHEMA.items():
        assert setting.parse(setting.default) == setting.default, key
    for changes in load_defaults()["profiles"].values():
        validate(changes, DEFAULTS, ai_policy().models)


@pytest.mark.parametrize("command", ["config.set", "config.profile", "config.rollback",
                                     "config.import"])
def test_changes_need_system_admin(tmp_path, command):
    target = gateway(tmp_path)
    assert target.execute(command, {"retrieval.margin": "0.1"})["code"] == "forbidden"
    assert target.execute("config.list")["data"]["version"] == "0"


@pytest.mark.parametrize(("key", "value"), [
    ("ai.monthly_budget_usd", "10.5"),
    ("retrieval.min_score", "0"),  # would disable the quality gate
    ("context.retention_days", "365"),
    ("ai.models", "someone/new-model"),
    ("ai.enabled", "yes"),
    ("theme.primary", "#FFFF00"),
    ("privacy.filter", "false"),  # safety gates are not settings
])
def test_unsafe_values_are_refused(tmp_path, key, value):
    target = gateway(tmp_path)
    assert admin(target, "config.set", **{key: value})["code"] == "invalid_config"
    assert target.execute("config.list")["data"]["version"] == "0"


def test_preview_does_not_publish(tmp_path):
    target = gateway(tmp_path)
    shown = target.execute("config.preview", {"retrieval.margin": "0.1"})
    assert "0.05 -> 0.1" in shown["text"] and values(target)["retrieval.margin"] == 0.05


def test_publish_audit_rollback_and_shared_effect(tmp_path):
    running, console = gateway(tmp_path), gateway(tmp_path)
    admin(console, "config.set", **{"communication.contact": "ติดต่อ ก"})
    admin(console, "theme.publish", name="navy")
    admin(console, "config.set", **{"communication.contact": "ติดต่อ ข"})
    assert running.chat("u", "อยากคุยเจ้าหน้าที่")["text"] == "ติดต่อ ข"
    admin(console, "theme.rollback")  # only the theme goes back
    assert (running.theme()["name"], values(running)["communication.contact"]) == ("plain", "ติดต่อ ข")
    admin(console, "config.rollback")
    assert running.theme()["name"] == "navy"
    history = SqliteConfigStore(Database(tmp_path / "c.db")).history()
    assert [h["actor"] for h in history] == [SYSTEM_ADMIN] * 5
    assert [h["action"] for h in history][-2:] == ["rollback", "rollback"]


def test_export_import_round_trip_has_no_secrets(tmp_path):
    first = gateway(tmp_path)
    admin(first, "config.profile", name="economy")
    exported = first.execute("config.export")["text"]
    assert not any(word in exported.lower() for word in ("secret", "token", "api_key"))
    (tmp_path / "other").mkdir()
    second = gateway(tmp_path / "other")
    admin(second, "config.import", json=exported)
    assert values(second) == values(first)


def test_concurrent_publish_is_refused(tmp_path):
    store = SqliteConfigStore(Database(tmp_path / "c.db"))
    store.append(0, {}, "a", "publish")
    with pytest.raises(ConfigConflict):
        store.append(0, {}, "b", "publish")


class Recorder:
    def __init__(self):
        self.seen = []

    def __call__(self, models):
        self.seen.append(models)
        return self

    def choose(self, question, candidates):
        return None


def test_ai_follows_the_configuration(tmp_path):
    recorder = Recorder()
    target = gateway(tmp_path, chooser_for=recorder)
    target.chat("u", "บำนาญของข้าราชการตำรวจ")
    assert recorder.seen == []  # off by default
    admin(target, "config.profile", name="economy")
    target.chat("u2", "บำนาญของข้าราชการตำรวจ")
    assert recorder.seen == [("deepseek/deepseek-v4.1-flash",)]
