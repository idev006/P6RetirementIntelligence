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


def test_a_pensioner_sees_what_is_still_coming():
    reply = ask(status="retired", monthly_pension=28800, age=62, living_received=200000)
    assert amounts(reply) == {k: Decimal(v) for k, v in {
        "pension": 28800, "living_now": 0, "death": 664000, "special_aid": 86400}.items()}
    assert [(x["age"], Decimal(x["amount"]), x["years"]) for x in reply.data["extra"]["later"]] == [
        (65, 200000, 3), (70, 32000, 8)]


def test_a_family_sees_the_lump_sum_and_each_share():
    reply = ask(status="family", monthly_pension=28800, living_received=432000, children=2, spouse=1, parents=1)
    assert amounts(reply) == {"death": Decimal(432000), "special_aid": Decimal(86400)}
    assert {s["label"]: Decimal(s["each"]) for s in reply.data["extra"]["shares"]} == {
        "บุตร": 108000, "คู่สมรส": 108000, "บิดามารดา": 108000}
    assert ask(status="family", monthly_pension=28800).data["extra"]["shares"] == []


def test_a_member_without_the_average_still_sees_the_gratuity():
    reply = ask(member="yes", years=32, last_salary=47000, average_unknown=1)
    assert amounts(reply) == {"gratuity": 1504000} and reply.data["extra"]["pension_unknown"]


def test_under_a_year_there_is_nothing_to_show():
    assert ask(member="no", years="0.4", last_salary=30000).code == "no_rule_for_case"
    # Half a year counts as a year towards the right (GPF Act s.66, Act of 1951 s.29), as the chat already answers.
    assert amounts(ask(member="no", years="0.5", last_salary=30000)) == {"gratuity": 30000}


# ----- a number that looks mistyped is warned about in the result, never refused -----

SANITY = RULES["CAL-07"].values["input_sanity"]
LOWEST, OVER = Decimal(SANITY["lowest_plausible_salary"]), Decimal(SANITY["highest_average_over_last"])


def warned(**inputs):
    return ask(**inputs).data["extra"]["input_warnings"]


def test_the_limits_are_marked_as_the_developers_own_and_not_law():
    assert "NOT law" in SANITY["_comment"] and LOWEST > 0 and OVER >= 1


def test_a_last_salary_under_the_limit_is_warned_about_and_the_figures_stay():
    assert warned(member="no", years=30, last_salary=LOWEST) == []
    low = ask(member="no", years=30, last_salary=LOWEST - 1)
    assert len(warned(member="no", years=30, last_salary=LOWEST - 1)) == 1
    assert "เงินเดือนเดือนสุดท้าย" in low.data["extra"]["input_warnings"][0]
    assert amounts(low)["pension"] == (LOWEST - 1) * 30 / 50 and low.code == "calculated"
    typo = ask(member="no", years=30, last_salary=7)
    assert amounts(typo)["pension"] == Decimal("4.2") and len(typo.data["extra"]["input_warnings"]) == 1


def test_an_average_far_above_the_last_salary_is_warned_about_and_the_figures_stay():
    assert warned(member="yes", years=35, last_salary=50000, average_salary=50000 * OVER) == []
    assert warned(member="yes", years=35, last_salary=50000, average_salary=45000) == []
    over = ask(member="yes", years=35, last_salary=50000, average_salary=50000 * OVER + 1)
    assert len(over.data["extra"]["input_warnings"]) == 1 and "เงินเดือนเฉลี่ย" in over.data["extra"]["input_warnings"][0]
    typo = ask(member="yes", years=35, last_salary=50000, average_salary=700000)
    assert amounts(typo)["pension"] == 490000 and len(typo.data["extra"]["input_warnings"]) == 1


def test_the_average_worked_out_from_five_salaries_is_checked_the_same_way_and_no_average_means_no_check():
    yearly = {f"salary_{n}": 700000 for n in range(1, 6)}
    assert len(warned(member="yes", years=35, last_salary=50000, **yearly)) == 1
    assert warned(member="yes", years=35, last_salary=50000, average_unknown=1) == []
    assert len(warned(member="yes", years=35, last_salary=7, average_salary=700000)) == 2  # each is said
