"""Benefit calculation (R14, ADR-022). Every formula is refused until its own rule is approved and in date.

calculator.list                                         the calculators, their law and whether each may be used
calculator.compute rule=CAL-02 last_salary=... years=...
The answer shows what was worked out step by step with the section of law; nothing given is kept.
role "trial" (set only by an entry point that has checked the team's code) may try a rule that is not yet
approved; the answer then always carries the warning that it must not be relied on.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date

from p6ri.domain.benefits import DISCLAIMER, FORMULAS, InvalidInput, NoRuleForCase, Rule
from p6ri.domain.messages import Command, Kind, Reply

TRIAL_ROLE = "trial"
TRIAL_WARNING = "โหมดทดลอง: สูตรนี้ยังไม่ได้รับรองจากผู้เชี่ยวชาญ ห้ามใช้ตัดสินใจ"


class CalculatorEngine:
    name = "calculator"
    commands = ("calculator.compute", "calculator.list")

    def __init__(self, rules: Mapping[str, Rule] | None = None, today: Callable[[], date] = date.today) -> None:
        self._rules = dict(rules or {})
        self._today = today

    def _used(self, rule: Rule) -> list:
        return [self._rules.get(code) for code in rule.values.get("uses", ())]

    def _approved(self, rule: Rule) -> bool:
        """A rule built on others ("uses") is only as approved as the least of them."""
        today = self._today()
        return all(r is not None and r.usable(today) for r in (rule, *self._used(rule)))

    def handle(self, command: Command) -> Reply:
        trial = command.role == TRIAL_ROLE
        if command.name == "calculator.list":
            rules = [{"code": r.code, "name": r.name, "reference": r.reference, "quote": r.quote, "url": r.url,
                      "approved": self._approved(r), "open": trial or self._approved(r)}
                     for r in self._rules.values() if r.code in FORMULAS]
            return Reply(Kind.INFO, code="calculators", data={"rules": rules, "trial": trial})
        rule = self._rules.get(command.payload.get("rule", ""))
        approved = rule is not None and self._approved(rule)
        if rule is None or rule.code not in FORMULAS or not (approved or trial):
            return Reply(Kind.ABSTAIN, code="calculator_not_approved")
        try:
            others = {r.code: r.values for r in self._used(rule) if r}
            done = FORMULAS[rule.code](command.payload, {**rule.values, **others})
        except InvalidInput as problem:
            return Reply(Kind.CLARIFY, str(problem), "invalid_input")
        except NoRuleForCase as problem:
            return Reply(Kind.ABSTAIN, str(problem), "no_rule_for_case")
        warning = () if approved else (TRIAL_WARNING,)
        lines = [*warning, rule.name, *done.steps, *done.notes, f"อ้างอิง: {rule.reference}", DISCLAIMER]
        data = {"result": {key: f"{value:f}" for key, value in done.result.items()}, "steps": list(done.steps),
                "extra": dict(done.extra),
                "notes": list(done.notes), "disclaimer": DISCLAIMER, "approved": approved,
                "warning": "" if approved else TRIAL_WARNING,
                "reference": rule.reference, "quote": rule.quote, "url": rule.url}
        return Reply(Kind.ANSWER, "\n".join(lines), "calculated", data=data)
