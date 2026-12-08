"""D-01 and D-02: approved models only, and money reserved before every call."""

import json
import threading
import time
import urllib.error
from datetime import date

import pytest

from p6ri.adapters.config_store import SqliteConfigStore
from p6ri.adapters.memory import FixedClock
from p6ri.adapters.openrouter import OpenRouterChooser
from p6ri.adapters.sqlite_store import Database, SqliteBudgetLedger
from p6ri.composition import ai_policy, budget_ledger, build_chooser
from p6ri.domain.ai_policy import ModelSpec, parse_ai_policy
from p6ri.domain.messages import Candidate

SPEC = ModelSpec("test/model", 0.1, 0.5)
CANDIDATES = [Candidate("A", "q", 1.0)]


def ledger(tmp_path, limit=1.0, day=date(2026, 12, 8)):
    return SqliteBudgetLedger(Database(tmp_path / "db.sqlite"), FixedClock(day), limit)


def chooser(book, error=None, cost=0.001, seen=None):
    def transport(url, headers, body, timeout):
        if seen is not None:
            seen.append(json.loads(body))
        if error:
            raise error
        usage = {} if cost is None else {"cost": cost}
        return {"choices": [{"message": {"content": '{"choice": "A"}'}}], "usage": usage}

    return OpenRouterChooser("placeholder", SPEC, book, transport)


def test_registry_in_git_is_valid_and_within_the_cap():
    policy = ai_policy()
    assert 0 < policy.monthly_budget_usd <= 10
    assert {"deepseek/deepseek-v4.1-flash", "qwen/qwen3.8-flash"} == set(policy.models)


@pytest.mark.parametrize("config", [
    {"monthly_budget_usd": 10.01, "models": []},
    {"monthly_budget_usd": -1, "models": []},
    {"monthly_budget_usd": 1, "models": [
        {"id": "m", "enabled": True, "input_usd_per_m": 0, "output_usd_per_m": 1}]},
])
def test_bad_policy_is_refused(config):
    with pytest.raises(ValueError):
        parse_ai_policy({"ai": config})


@pytest.mark.parametrize("model", ["someone/new-model", "anthropic/claude-haiku-5.5"])
def test_unapproved_or_disabled_model_cannot_be_used(tmp_path, model):
    with pytest.raises(ValueError, match="registry"):
        build_chooser(model, "placeholder", ledger(tmp_path))


def test_actual_cost_replaces_the_reservation(tmp_path):
    book, seen = ledger(tmp_path), []
    assert chooser(book, seen=seen).choose("q", CANDIDATES) == "A"
    assert book.used() == pytest.approx(0.001)
    assert seen[0]["provider"]["max_price"] == {"prompt": 0.1, "completion": 0.5}


def test_unreported_cost_keeps_the_worst_case(tmp_path):
    book = ledger(tmp_path)
    chooser(book, cost=None).choose("q", CANDIDATES)
    assert book.used() > 0.0001


@pytest.mark.parametrize(("error", "charged"), [
    (urllib.error.HTTPError("u", 404, "m", None, None), False),
    (urllib.error.HTTPError("u", 500, "m", None, None), True),
    (TimeoutError(), True),
])
def test_reservation_is_released_only_when_certainly_not_billed(tmp_path, error, charged):
    book = ledger(tmp_path)
    assert chooser(book, error=error).choose("q", CANDIDATES) is None
    assert (book.used() > 0) is charged


def test_no_call_when_the_budget_or_ledger_is_unavailable(tmp_path):
    seen = []
    assert chooser(ledger(tmp_path, limit=0.0), seen=seen).choose("q", CANDIDATES) is None

    class Broken:
        def reserve(self, usd):
            raise OSError("disk")

    assert chooser(Broken(), seen=seen).choose("q", CANDIDATES) is None
    assert seen == []


def test_parallel_reservations_never_exceed_the_limit(tmp_path):
    book = ledger(tmp_path, limit=1.0)
    granted = []
    threads = [threading.Thread(target=lambda: granted.append(book.reserve(0.1)))
               for _ in range(40)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sum(g is not None for g in granted) == 10 and book.used() <= 1.0 + 1e-9


def test_limit_from_the_configuration_registry_does_not_deadlock(tmp_path):
    """Regression: the limit lives in the same database the reservation locks."""
    database = Database(tmp_path / "db.sqlite")
    book = budget_ledger(database, FixedClock(date(2026, 12, 8)))
    started = time.perf_counter()
    assert book.reserve(0.001) and time.perf_counter() - started < 5
    SqliteConfigStore(database).append(0, {"ai.monthly_budget_usd": 0.0}, "admin", "publish")
    assert book.reserve(0.001) is None  # a lowered budget applies at once


def test_budget_is_per_calendar_month(tmp_path):
    ledger(tmp_path).reserve(1.0)
    assert ledger(tmp_path).reserve(0.1) is None
    assert ledger(tmp_path, day=date(2027, 1, 1)).reserve(0.1)
