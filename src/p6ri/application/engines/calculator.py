"""Benefit calculation stays refused until a formula and its oracle are approved (R14)."""

from __future__ import annotations

from p6ri.domain.messages import Command, Kind, Reply


class CalculatorEngine:
    name = "calculator"
    commands = ("calculator.compute",)

    def handle(self, command: Command) -> Reply:
        return Reply(Kind.ABSTAIN, code="calculator_not_approved")
