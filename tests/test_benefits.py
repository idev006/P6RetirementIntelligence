"""ADR-022 phase 1. The numbers here are made up to check the arithmetic; they are not the expert's oracle."""

from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from p6ri.adapters.benefit_rules import load_rules
from p6ri.application.engines.calculator import CalculatorEngine
from p6ri.composition import build_gateway
from p6ri.domain import benefits as b
from p6ri.domain.messages import Command

ROOT = Path(__file__).resolve().parents[1]
RULES = load_rules(ROOT)


def run(code, **inputs):
    return b.FORMULAS[code]({k: str(v) for k, v in inputs.items()}, RULES[code].values)


def test_service_time_counts_both_end_days_and_rounds_half_a_year_up_only_for_the_right():
    whole = run("CAL-01", start="1990-10-01", end="2020-09-30").result
    assert (whole["years"], whole["months"], whole["days"], whole["years_for_amount"]) == (30, 0, 0, 30)
    half = run("CAL-01", start="2000-01-01", end="2024-06-30").result
    assert (half["years"], half["months"], half["years_for_amount"], half["years_for_right"]) == (24, 6, D("24.5"), 25)
    assert run("CAL-01", start="1990-10-01", end="2026-09-30").steps[0] == "ตั้งแต่ 1 ต.ค. 2533 ถึง 30 ก.ย. 2569"
    under = run("CAL-01", start="2000-01-01", end="2024-05-31").result
    assert under["years_for_right"] == 24
    assert run("CAL-01", start="2000-01-01", end="2000-12-31", extra_days=45).result["months"] == 1


def test_gratuity_and_pension_with_its_ceiling():
    assert run("CAL-02", last_salary="30,000", years=20).result["amount"] == 600000
    assert run("CAL-03", average_salary=30000, years=30).result["amount"] == 18000
    capped = run("CAL-03", average_salary=30000, years=40)
    assert capped.result["amount"] == 21000 and "ตามเพดาน" in capped.steps[-1]


def test_living_lumpsum_follows_the_age_tiers_of_the_ministerial_regulation():
    assert run("CAL-04", monthly_pension=20000, age=61).result["amount"] == 200000
    assert run("CAL-04", monthly_pension=20000, age=72, received=200000).result["amount"] == 100000  # 15 x 20,000
    assert run("CAL-04", monthly_pension=40000, age=72, received=200000).result["amount"] == 300000  # ceiling
    assert run("CAL-04", monthly_pension=40000, age=72, received=200000, collateral_left=50000).result["amount"] == 50000
    assert run("CAL-04", monthly_pension=40000, age=67).result["amount"] == 400000
    unknown = {**RULES["CAL-04"].values, "tiers": [[65, "200000"], [70, None], [None, "500000"]]}
    with pytest.raises(b.NoRuleForCase):  # a tier nobody has confirmed gives no number
        b.FORMULAS["CAL-04"]({"monthly_pension": "20000", "age": "67"}, unknown)


def test_death_lumpsum_and_the_shares_of_the_heirs():
    assert run("CAL-05", monthly_pension=20000, living_received=200000).result["amount"] == 400000
    assert run("CAL-05", monthly_pension=1000, living_received=90000).result["amount"] == 0
    few = run("CAL-06", amount=400000, children=2, spouse=1, parents=1).result
    assert (few["children"], few["spouse"], few["parents"], few["each_children"]) == (200000, 100000, 100000, 100000)
    many = run("CAL-06", amount=500000, children=3, spouse=1, parents=2).result
    assert (many["children"], many["spouse"], many["each_parents"]) == (300000, 100000, 50000)
    assert run("CAL-06", amount=300000, children=1, parents=1).result["children"] == 200000  # no spouse: the others share it
    with pytest.raises(b.NoRuleForCase):
        run("CAL-06", amount=300000)


@pytest.mark.parametrize("code,inputs", [
    ("CAL-01", {"start": "2020-01-02", "end": "2020-01-01"}), ("CAL-01", {"start": "x", "end": "2020-01-01"}),
    ("CAL-02", {"last_salary": "-1", "years": "10"}), ("CAL-02", {"last_salary": "NaN", "years": "10"}),
    ("CAL-02", {"years": "10"}), ("CAL-03", {"average_salary": "0", "years": "10"}),
    ("CAL-04", {"monthly_pension": "1000", "age": "61.5"}), ("CAL-06", {"amount": "10", "spouse": "2"})])
def test_values_that_cannot_be_right_are_refused(code, inputs):
    with pytest.raises(b.InvalidInput):
        b.FORMULAS[code](inputs, RULES[code].values)


def test_every_rule_in_the_project_is_closed_and_the_bot_still_refuses():
    assert sorted(RULES) == sorted(b.FORMULAS) and not any(r.usable(date(2027, 1, 1)) for r in RULES.values())
    gateway = build_gateway()
    for code in b.FORMULAS:
        assert gateway.execute("calculator.compute", {"rule": code, "last_salary": "1", "years": "1"})["code"] == "calculator_not_approved"


def approved(code="CAL-02", until="2027-12-31"):
    return replace(RULES[code], approved_by="ผู้เชี่ยวชาญทดสอบ", approved_on="2027-01-01", valid_until=until)


def test_an_approved_rule_answers_with_its_working_and_law_until_its_review_date():
    engine = CalculatorEngine({"CAL-02": approved()}, today=lambda: date(2027, 6, 1))
    reply = engine.handle(Command("calculator.compute", {"rule": "CAL-02", "last_salary": "30000", "years": "20"}))
    assert reply.code == "calculated" and "600,000.00" in reply.text and "มาตรา 62" in reply.text and b.DISCLAIMER in reply.text
    assert engine.handle(Command("calculator.compute", {"rule": "CAL-02"})).code == "invalid_input"
    late = CalculatorEngine({"CAL-02": approved()}, today=lambda: date(2028, 1, 1))
    assert late.handle(Command("calculator.compute", {"rule": "CAL-02", "last_salary": "1", "years": "1"})).code == "calculator_not_approved"


def test_a_rule_needs_ten_examples_from_a_person_and_all_of_them_must_match():
    def example(n, expected=None, by="ผู้เชี่ยวชาญ"):
        return {"rule": "CAL-02", "given_by": by, "inputs": {"last_salary": str(1000 * n), "years": "10"},
                "expected": {"amount": str(expected if expected is not None else 10000 * n)}}

    good = [example(n) for n in range(1, 11)]
    assert b.oracle_problems(approved(), good) == []
    assert b.oracle_problems(approved(), good[:9])
    assert b.oracle_problems(approved(), good[:9] + [example(10, expected=100001)])
    assert b.oracle_problems(approved(), good[:9] + [example(10, by="")])


def test_an_approval_written_in_the_file_does_nothing_without_passing_examples(tmp_path):
    import json

    (tmp_path / "config").mkdir()
    data = json.loads((ROOT / "config" / "benefit_rules.json").read_text(encoding="utf-8"))
    for rule in data["rules"]:
        rule.update(approved_by="someone", approved_on="2027-01-01", valid_until="2027-12-31")
    (tmp_path / "config" / "benefit_rules.json").write_text(json.dumps(data), encoding="utf-8")
    assert not any(r.usable(date(2027, 6, 1)) for r in load_rules(tmp_path).values())


def test_every_rule_quotes_the_law_it_comes_from_and_links_to_it():
    for rule in RULES.values():
        assert rule.reference and len(rule.quote) > 40 and rule.url.startswith("https://"), rule.code


def test_no_source_file_of_the_calculator_is_longer_than_800_lines():
    files = [*ROOT.glob("src/p6ri/domain/benefits/*.py"), *ROOT.glob("web/calc/src/**/*.*")]
    assert files and all(len(f.read_text(encoding="utf-8").splitlines()) <= 800 for f in files)
