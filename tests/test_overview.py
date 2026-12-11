"""The overview of one person's rights: both groups, both choices. Figures are made up."""

from decimal import Decimal

from p6ri.adapters.benefit_rules import load_rules
from p6ri.application.engines.calculator import CalculatorEngine
from p6ri.composition import PROJECT_ROOT
from p6ri.domain.messages import Command

RULES = load_rules(PROJECT_ROOT)


def ask(role="trial", **inputs):
    payload = {"rule": "CAL-07", **{k: str(v) for k, v in inputs.items()}}
    return CalculatorEngine(RULES).handle(Command("calculator.compute", payload, role=role))


def amounts(reply):
    return {key: Decimal(value) for key, value in reply.data["result"].items()}


def test_a_member_sees_both_choices_and_what_comes_later():
    reply = ask(member="yes", years=32, last_salary=47000, average_salary=45000)
    assert amounts(reply) == {k: Decimal(v) for k, v in {
        "gratuity": 1504000, "pension": 28800, "living_60": 200000, "living_65": 200000, "living_70": 32000,
        "living_total": 432000, "death": 432000, "death_no_living": 864000, "special_aid": 86400}.items()}
    assert len(reply.data["extra"]["rights"]) == 7 and reply.data["warning"]


def test_a_non_member_is_figured_from_the_last_salary_and_has_no_fund_money():
    reply = ask(member="no", years=30, last_salary=40000)
    assert amounts(reply)["pension"] == 24000
    rights = reply.data["extra"]["rights"]
    assert len(rights) == 5 and not any("กบข" in r["label"] for r in rights)
    assert not any(r["gratuity"] for r in rights)  # taking the lump sum ends every continuing right


def test_under_ten_years_there_is_no_pension():
    reply = ask(member="no", years=8, last_salary=30000)
    assert amounts(reply) == {"gratuity": 240000}
    assert not reply.data["extra"]["eligible"] and not any(r["pension"] for r in reply.data["extra"]["rights"])


def test_it_asks_for_what_is_missing_and_stays_closed_without_approval():
    assert ask(member="", years=30, last_salary=1).code == "invalid_input"
    assert ask(member="yes", years=30, last_salary=40000).code == "invalid_input"  # needs the 60-month average
    assert ask(role="", member="no", years=30, last_salary=40000).code == "calculator_not_approved"
