import io
from dataclasses import replace
from datetime import date

import pytest

from p6ri.adapters.memory import FixedClock, InMemoryFaqRepository, synthetic_faq
from p6ri.composition import build_gateway
from p6ri.domain.faq import Condition, Evidence
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.orchestration.core import CoreEngine
from p6ri.presentation import shell

TODAY = date(2026, 12, 8)
CONDITION = Condition("group", ("a",), "which group?")


def answer(*faqs, **facts):
    gateway = build_gateway(InMemoryFaqRepository(list(faqs)), FixedClock(TODAY))
    payload = {"faq_ids": ",".join(f.faq_id for f in faqs)}
    payload |= {f"fact.{k}": v for k, v in facts.items()}
    return gateway.execute("answer.get", payload)


class Echo:
    name = "echo"
    commands = ("echo.say",)

    def handle(self, command):
        return Reply(Kind.INFO, command.payload["text"])


def test_engine_plugs_into_core():
    core = CoreEngine([Echo()])
    assert core.dispatch(Command("echo.say", {"text": "hi"})).text == "hi"


def test_duplicate_command_is_rejected():
    with pytest.raises(ValueError, match="echo.say"):
        CoreEngine([Echo(), Echo()])


def test_engine_failure_is_contained_without_leaking_input(caplog):
    class Broken(Echo):
        def handle(self, command):
            raise RuntimeError(command.payload["text"])

    reply = CoreEngine([Broken()]).dispatch(Command("echo.say", {"text": "SECRET"}))
    assert (reply.kind, reply.code, reply.text) == (Kind.ERROR, "engine_failure", "")
    assert "SECRET" not in caplog.text


@pytest.mark.parametrize("evidence", [(), (Evidence("d", "p1", "q", False),)])
def test_unverified_evidence_is_never_delivered(evidence):
    assert answer(synthetic_faq("X", evidence=evidence))["code"] == "evidence_unverified"


@pytest.mark.parametrize("change", [
    {"answer": "changed after approval"},
    {"version": 2},
    {"effective_to": date(2099, 1, 1)},
    {"conditions": ()},
    {"evidence": (Evidence("d", "p1", "other quote", True),)},
])
def test_change_after_approval_is_never_delivered(change):
    approved = synthetic_faq("X", conditions=(CONDITION,))
    result = answer(replace(approved, **change), group="a")
    assert (result["kind"], result["code"], result["answers"]) == ("abstain", "content_changed", [])


@pytest.mark.parametrize(("start", "end", "kind"), [
    (TODAY, TODAY, "answer"),
    (date(2026, 12, 9), None, "abstain"),
    (date(2020, 1, 1), date(2026, 12, 7), "abstain"),
])
def test_effective_date_boundaries(start, end, kind):
    assert answer(synthetic_faq("X", effective_from=start, effective_to=end))["kind"] == kind


def test_multiple_answers_keep_their_own_references():
    other = (Evidence("d", "p9", "q", True),)
    result = answer(synthetic_faq("A"), synthetic_faq("B", answer="second", evidence=other))
    assert [(a["faq_id"], len(a["references"])) for a in result["answers"]] == [("A", 2), ("B", 1)]
    assert result["answers"][1]["text"] == "second"


def test_matching_fact_unlocks_answer():
    assert answer(synthetic_faq("X", conditions=(CONDITION,)), group="a")["kind"] == "answer"


def test_known_mismatch_wins_over_missing_fact():
    second = Condition("other", ("z",), "?")
    faq = synthetic_faq("X", conditions=(second, CONDITION))
    assert answer(faq, group="b")["code"] == "not_applicable"


def test_shell_ignores_byte_order_mark():
    out = io.StringIO()
    shell.run(build_gateway(), ["﻿core.commands\n"], out)
    assert out.getvalue().startswith("[info]")


def test_shell_session_runs_headless():
    out = io.StringIO()
    lines = ["answer.get faq_ids=DEMO-001", "answer.get oops", "", "exit", "core.commands"]
    shell.run(build_gateway(clock=FixedClock(TODAY)), lines, out)
    text = out.getvalue()
    assert "[answer]" in text and "อ้างอิง 2" in text
    assert "usage:" in text
    assert "[info]" not in text  # nothing runs after exit
