"""Benefit calculation (R14, ADR-022). Every formula is refused until its own rule is approved and in date.

calculator.compute rule=CAL-02 last_salary=... years=...
The answer shows what was worked out step by step with the section of law; nothing given is kept.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date

from p6ri.domain.benefits import DISCLAIMER, FORMULAS, InvalidInput, NoRuleForCase, Rule
from p6ri.domain.messages import Command, Kind, Reply


class CalculatorEngine:
    name = "calculator"
    commands = ("calculator.compute",)

    def __init__(self, rules: Mapping[str, Rule] | None = None, today: Callable[[], date] = date.today) -> None:
        self._rules = dict(rules or {})
        self._today = today

    def handle(self, command: Command) -> Reply:
        rule = self._rules.get(command.payload.get("rule", ""))
        if rule is None or rule.code not in FORMULAS or not rule.usable(self._today()):
            return Reply(Kind.ABSTAIN, code="calculator_not_approved")
        try:
            done = FORMULAS[rule.code](command.payload, rule.values)
        except InvalidInput as problem:
            return Reply(Kind.CLARIFY, str(problem), "invalid_input")
        except NoRuleForCase as problem:
            return Reply(Kind.ABSTAIN, str(problem), "no_rule_for_case")
        lines = [rule.name, *done.steps, *done.notes, f"อ้างอิง: {rule.reference}", DISCLAIMER]
        return Reply(Kind.ANSWER, "\n".join(lines), "calculated")
