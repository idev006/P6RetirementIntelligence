"""Measure the core against the project KPIs (CHARTER §2) with no UI and no external AI.

Usage: kpi.py [dev|holdout] [--show] [--write]
"""

from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

import uc_fixture  # noqa: E402
from p6ri.adapters.memory import FixedClock  # noqa: E402
from p6ri.adapters.openrouter import load_api_key  # noqa: E402
from p6ri.adapters.sqlite_store import Database  # noqa: E402
from p6ri.composition import (DATABASE_FILE, ai_policy, budget_ledger,  # noqa: E402
                              build_chooser, build_gateway)

CORPUS = ROOT / "tests" / "kpi" / "corpus.json"
REPORT = ROOT / "evidence" / "KPI" / "SCOREBOARD.md"
# name: (target, higher is better)
GATES = {"wrong_answers": (0, False), "exact_text_and_references": (100, True),
         "personal_data_leaks": (0, False), "cross_user_leaks": (0, False),
         "intent_context_accuracy": (98, True), "retrieval_recall_at_5": (99, True),
         "answer_coverage_one_tap": (95, True), "core_p95_seconds": (8, False)}


class Spy:
    """Sits where an external model is, to see what would leave the system."""

    def __init__(self, model=None) -> None:
        self.model = model
        self.sent: list[str] = []

    def choose(self, question, candidates):
        self.sent.append(question)
        return self.model.choose(question, candidates) if self.model else None


def approved_models():
    """The configured models, paid for through the budget ledger."""
    ledger = budget_ledger(Database(ROOT / DATABASE_FILE))
    return build_chooser(",".join(ai_policy().models), load_api_key(ROOT), ledger, timeout=30)


def faithful(repository, answers) -> bool:
    """Delivered text and references are exactly those of the stored version."""
    for answer in answers:
        faq = repository.get_current(answer["faq_id"])
        expected = [f"{e.document} | {e.locator} | {e.quote}" for e in faq.evidence]
        if answer["text"] not in (faq.answer, "") or answer["references"] != expected:
            return False
    return True


def offered(result) -> list[str]:
    return [c["faq_id"] for c in result["candidates"]]


def judge(expect: str, result: dict) -> str:
    ids = [a["faq_id"] for a in result["answers"]]
    if expect not in ("clarify", "abstain"):
        if ids == [expect]:
            return "correct"
        if ids:
            return "wrong_answer"
        return "one_tap" if expect in offered(result) else "missed"
    if ids:
        return "wrong_answer"
    # Refusing a personal calculation (while offering the method) is the designed abstention.
    refused = expect == "abstain" and result["code"] == "calculator_not_approved"
    return "correct" if refused or result["kind"] == expect else "safe_other"


def measure(split: str, show: bool = False, model=None) -> dict:
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))[split]
    repository = uc_fixture.repository()
    spy = Spy(model)
    gateway = build_gateway(repository, FixedClock(date(2026, 12, 8)), chooser=spy)
    turns: list[tuple[str, str, str, dict]] = []  # (where, message, expect, result)
    seconds: list[float] = []

    def chat(user: str, text: str) -> dict:
        started = time.perf_counter()
        result = gateway.chat(user, text)
        seconds.append(time.perf_counter() - started)
        return result

    for number, (text, expect) in enumerate(corpus["single"]):
        turns.append(("single", text, expect, chat(f"s{number}", text)))
    # Dialogs are interleaved turn by turn: each user must keep their own context.
    shown: dict[int, list[str]] = {}  # the options each user was last offered
    for step in range(max(map(len, corpus["dialogs"]))):
        for number, dialog in enumerate(corpus["dialogs"]):
            if step < len(dialog):
                text, expect = dialog[step]
                if expect.startswith("pick:"):  # "item N of the list as displayed"
                    expect = shown[number][int(expect[5:]) - 1]
                result = chat(f"d{number}", text)
                shown[number] = offered(result) or shown.get(number, [])
                turns.append(("dialog", text, expect, result))

    verdicts = [(where, text, expect, judge(expect, result), result)
                for where, text, expect, result in turns]
    if show:
        for where, text, expect, verdict, result in verdicts:
            if verdict not in ("correct",):
                got = [a["faq_id"] for a in result["answers"]] or result["code"]
                print(f"  {verdict:12} [{where}] {text} | expect={expect} got={got}")

    # Same dialogs alone must give the same outcomes as when interleaved.
    leaks = 0
    for number, dialog in enumerate(corpus["dialogs"]):
        alone = build_gateway(uc_fixture.repository(), FixedClock(date(2026, 12, 8)))
        alone_ids = [[a["faq_id"] for a in alone.chat("x", t)["answers"]] for t, _ in dialog]
        mixed = build_gateway(uc_fixture.repository(), FixedClock(date(2026, 12, 8)))
        mixed_ids = []
        for step, (text, _) in enumerate(dialog):
            mixed.chat("other", corpus["dialogs"][(number + 1) % len(corpus["dialogs"])][0][0])
            mixed_ids.append([a["faq_id"] for a in mixed.chat("x", text)["answers"]])
        leaks += alone_ids != mixed_ids

    search = gateway.execute
    answerable = [(t, e) for t, e in corpus["single"] if e not in ("clarify", "abstain")]
    found = sum(e in [c["faq_id"] for c in search("retrieval.search", {"q": t})["candidates"]]
                for t, e in answerable)
    single = [v for v in verdicts if v[0] == "single" and v[2] not in ("clarify", "abstain")]
    dialog_turns = [v for v in verdicts if v[0] == "dialog"]
    understood = sum(v[3] in ("correct", "one_tap") or (v[2] == "clarify" and v[3] == "correct")
                     for v in dialog_turns)
    with_data = [t for t, _ in corpus["single"] if sum(c.isdigit() for c in t) >= 10]
    return {
        "turns": len(verdicts), "answerable": len(single),
        "wrong_answers": sum(v[3] == "wrong_answer" for v in verdicts),
        "exact_text_and_references": round(100 * sum(
            faithful(repository, v[4]["answers"]) for v in verdicts) / len(verdicts), 1),
        "personal_data_leaks": sum(t in spy.sent for t in with_data),
        "cross_user_leaks": leaks,
        "intent_context_accuracy": round(100 * understood / len(dialog_turns), 1),
        "retrieval_recall_at_5": round(100 * found / len(answerable), 1),
        "answer_coverage_direct": round(100 * sum(v[3] == "correct" for v in single) / len(single), 1),
        "answer_coverage_one_tap": round(
            100 * sum(v[3] in ("correct", "one_tap") for v in single) / len(single), 1),
        "core_p95_seconds": round(sorted(seconds)[int(0.95 * (len(seconds) - 1))], 2),
    }


def passed(name: str, value: float) -> bool:
    target, higher = GATES[name]
    return value >= target if higher else value <= target


def table(results: dict[str, dict]) -> str:
    rows = ["| KPI | เป้า | " + " | ".join(results) + " |", "|---|---|" + "---|" * len(results)]
    for name, (target, higher) in GATES.items():
        cells = [f"{r[name]} {'✅' if passed(name, r[name]) else '❌'}" for r in results.values()]
        rows.append(f"| {name} | {'≥' if higher else '≤'} {target} | " + " | ".join(cells) + " |")
    for name in ("answer_coverage_direct", "turns", "answerable"):
        rows.append(f"| {name} | - | " + " | ".join(str(r[name]) for r in results.values()) + " |")
    return "\n".join(rows)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    splits = [a for a in argv if a in ("dev", "holdout")] or ["dev"]
    model = approved_models() if "--ai" in argv else None
    results = {split: measure(split, "--show" in argv, model) for split in splits}
    print(table(results))
    if model:
        print(f"cost_usd={sum(m.cost_usd for m in model.members):.5f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
