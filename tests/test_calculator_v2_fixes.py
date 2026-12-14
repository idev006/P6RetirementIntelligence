"""The four wrong results of docs/design/CALCULATOR_V2.md section 1. Figures are made up; no expert has checked them."""

from decimal import Decimal as D

from p6ri.adapters.benefit_rules import load_rules
from p6ri.application.engines.calculator import CalculatorEngine
from p6ri.composition import PROJECT_ROOT
from p6ri.domain.messages import Command

RULES = load_rules(PROJECT_ROOT)


def ask(rule="CAL-07", **inputs):
    payload = {"rule": rule, **{k: str(v) for k, v in inputs.items()}}
    return CalculatorEngine(RULES).handle(Command("calculator.compute", payload, role="trial"))


def amounts(reply):
    return {key: D(value) for key, value in reply.data["result"].items()}


def test_a_non_member_with_half_a_year_over_is_paid_for_the_next_whole_year():
    """Act of 1951, section 29: 32 years 6 months counts as 33 years."""
    got = amounts(ask(member="no", years="32.5", last_salary=40000))
    assert (got["gratuity"], got["pension"]) == (1320000, 26400)


def test_a_non_member_with_less_than_half_a_year_over_loses_the_fraction():
    """Section 29: 32 years 5 months counts as 32 years."""
    got = amounts(ask(member="no", years="32.42", last_salary=40000))
    assert (got["gratuity"], got["pension"]) == (1280000, 25600)


def test_a_member_with_nine_and_a_half_years_has_the_right_to_a_pension():
    """GPF Act, section 66: ten years for the right, but the money is figured on the exact time."""
    reply = ask(member="yes", years="9.5", last_salary=30000, average_salary=30000)
    got = amounts(reply)
    assert reply.data["extra"]["eligible"] and (got["pension"], got["gratuity"]) == (5700, 285000)
    under = ask(member="yes", years="9.4", last_salary=30000, average_salary=30000)
    assert not under.data["extra"]["eligible"] and "pension" not in amounts(under)


def test_service_before_the_age_of_eighteen_is_not_counted():
    """Act of 1951, section 23: the count starts on the day the person turns 18."""
    got = amounts(ask("CAL-01", birth="1980-05-10", start="1997-05-10", end="2020-05-09"))
    assert (got["years"], got["months"], got["days"]) == (22, 0, 0)  # from 10 May 1998, not 10 May 1997
    assert any("18" in step for step in ask("CAL-01", birth="1980-05-10", start="1997-05-10", end="2020-05-09").data["steps"])
    grown = amounts(ask("CAL-01", birth="1970-01-01", start="1997-05-10", end="2020-05-09"))
    assert grown["years"] == 23  # already 18 when appointed: nothing changes
    assert ask("CAL-01", birth="2000-01-01", start="1997-05-10", end="2020-05-09").code == "invalid_input"  # born after starting
