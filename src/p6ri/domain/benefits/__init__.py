"""Benefit formulas of ADR-022 phase 1: pure functions on Decimal, no AI, no I/O. One module per calculator.

Every figure that a law sets (the divisor, the cap, the shares) comes in as `values` from the approved rule,
never written into a formula, so that a change of law changes data and is approved like any other rule.
Nothing here says whether a person is entitled to the money; it only works out an amount from what they give.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from . import death_lumpsum, gratuity, heir_shares, living_lumpsum, overview, pension_gpf, service_time
from .common import DISCLAIMER, IF_ENTITLED, Calculation, InvalidInput, NoRuleForCase, Rule, baht

FORMULAS = {"CAL-01": service_time.calculate, "CAL-02": gratuity.calculate, "CAL-03": pension_gpf.calculate,
            "CAL-04": living_lumpsum.calculate, "CAL-05": death_lumpsum.calculate, "CAL-06": heir_shares.calculate,
            "CAL-07": overview.calculate}


MIN_EXAMPLES = 10  # examples with known answers, given by a person, before a formula may be used


def oracle_problems(rule: Rule, examples: list[Mapping]) -> list[str]:
    """Why this rule may not be used: too few examples, an example without its author, or any result that differs."""
    mine = [e for e in examples if e.get("rule") == rule.code]
    problems = [f"{rule.code}: มีตัวอย่าง {len(mine)} ข้อ ต้องมีอย่างน้อย {MIN_EXAMPLES}"] if len(mine) < MIN_EXAMPLES else []
    for number, example in enumerate(mine, 1):
        if not str(example.get("given_by", "")).strip():
            problems.append(f"{rule.code} ตัวอย่าง {number}: ไม่ระบุผู้ให้เฉลย")
        try:
            result = FORMULAS[rule.code](example.get("inputs", {}), rule.values).result
            wrong = [key for key, value in example["expected"].items()
                     if key not in result or abs(result[key] - Decimal(str(value))) >= Decimal("0.005")]
        except (ValueError, KeyError, ArithmeticError, AttributeError) as exc:
            wrong = [type(exc).__name__]
        if wrong or not example.get("expected"):
            problems.append(f"{rule.code} ตัวอย่าง {number}: ผลไม่ตรงเฉลย ({', '.join(wrong) or 'ไม่มีเฉลย'})")
    return problems
