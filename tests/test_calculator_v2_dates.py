"""Phase 2 of docs/design/CALCULATOR_V2.md: from the dates of birth and appointment to the day of leaving and the
length of service, and the helper for the 60-month average. Figures are made up; no expert has checked them."""

from decimal import Decimal as D

from p6ri.adapters.benefit_rules import load_rules
from p6ri.application.engines.calculator import CalculatorEngine
from p6ri.composition import PROJECT_ROOT
from p6ri.domain.messages import Command

RULES = load_rules(PROJECT_ROOT)
EXAMPLE = {"birth": "1968-05-15", "start": "1990-05-01", "last_salary": 47000}  # section 4 of the design


def ask(**inputs):
    payload = {"rule": "CAL-07", **{k: str(v) for k, v in inputs.items()}}
    return CalculatorEngine(RULES).handle(Command("calculator.compute", payload, role="trial"))


def amounts(reply):
    return {key: D(value).quantize(D("0.01")) for key, value in reply.data["result"].items()}


def test_the_worked_example_of_the_design_for_a_member():
    reply = ask(**EXAMPLE, member="yes", average_salary=45000)
    got, extra = amounts(reply), reply.data["extra"]
    assert (got["pension"], got["gratuity"]) == (D("31500.00"), D("1805583.33"))
    leaving = extra["leaving"]
    assert (leaving["date"], leaving["text"], leaving["year"], leaving["computed"]) == ("2028-09-30", "30 ก.ย. 2571", 2571, True)
    assert (leaving["age"], leaving["service"]) == (60, {"years": 38, "months": 5, "days": 0})
    assert (extra["years_for_amount"], extra["years_for_right"]) == ("38.4167", "38")
    assert not extra["member_by_law"] and extra["member"] == "yes"
    steps = "\n".join(reply.data["steps"])
    assert "34,575.00" in steps and "ตามเพดาน" in steps  # before the ceiling of 70%
    assert "มาตรา 19" in steps and "30 ก.ย. 2571" in steps


def test_the_worked_example_of_the_design_for_a_non_member():
    reply = ask(**EXAMPLE, member="no")
    got, extra = amounts(reply), reply.data["extra"]
    assert (got["pension"], got["gratuity"]) == (D("35720.00"), D("1786000.00"))
    assert (extra["years_for_amount"], extra["years_for_right"]) == ("38", "38")
    assert extra["leaving"]["service"] == {"years": 38, "months": 5, "days": 0}


def test_retirement_is_the_end_of_the_fiscal_year_in_which_the_person_turns_sixty():
    """Act of 1951, section 19, with the two cases of design section 3.1."""
    first = ask(birth="1966-10-01", start="1990-10-01", member="no", last_salary=40000).data["extra"]["leaving"]
    assert (first["date"], first["text"], first["age"]) == ("2026-09-30", "30 ก.ย. 2569", 60)
    second = ask(birth="1966-10-02", start="1990-10-01", member="no", last_salary=40000).data["extra"]["leaving"]
    assert (second["date"], second["text"], second["age"]) == ("2027-09-30", "30 ก.ย. 2570", 60)


def test_service_before_the_age_of_eighteen_is_left_out_of_the_derived_time():
    reply = ask(birth="1968-05-15", start="1985-05-01", member="no", last_salary=47000)
    leaving = reply.data["extra"]["leaving"]
    assert leaving["service"] == {"years": 42, "months": 4, "days": 16}  # from 15 May 2529, not 1 May 2528
    assert leaving["counted_from"] == "1986-05-15" and amounts(reply)["gratuity"] == 47000 * 42
    assert any("18" in step and "มาตรา 23" in step for step in reply.data["steps"])


def test_a_person_appointed_from_the_day_the_fund_began_is_a_member_whatever_was_chosen():
    """The cut-off day is rule data and still unconfirmed (question 4 of the design)."""
    after = ask(birth="1975-01-01", start="1997-03-27", last_salary=40000, average_salary=38000)
    assert after.code == "calculated" and after.data["extra"]["member"] == "yes" and after.data["extra"]["member_by_law"]
    assert any("มาตรา 35" in step and "27 มี.ค. 2540" in step for step in after.data["steps"])
    forced = ask(birth="1975-01-01", start="1997-03-27", member="no", last_salary=40000, average_salary=38000)
    assert forced.data["extra"]["member"] == "yes"
    assert ask(birth="1975-01-01", start="1997-03-27", member="no", last_salary=40000).code == "invalid_input"  # no average
    before = ask(birth="1975-01-01", start="1997-03-26", member="no", last_salary=40000)
    assert before.data["extra"]["member"] == "no" and not before.data["extra"]["member_by_law"]
    assert ask(birth="1975-01-01", start="1997-03-26", last_salary=40000).code == "invalid_input"  # must choose


def test_leaving_in_another_year_is_the_thirtieth_of_september_of_that_buddhist_year():
    reply = ask(**EXAMPLE, member="no", leave_year=2569)
    leaving = reply.data["extra"]["leaving"]
    assert (leaving["date"], leaving["computed"], leaving["age"]) == ("2026-09-30", False, 58)
    assert (leaving["retirement_date"], leaving["retirement_text"]) == ("2028-09-30", "30 ก.ย. 2571")
    assert leaving["service"] == {"years": 36, "months": 5, "days": 0} and amounts(reply)["gratuity"] == 47000 * 36
    assert not any("เกษียณเมื่ออายุครบ 60" in note for note in reply.data["notes"])
    assert any("ยังไม่ตรวจ" in note for note in reply.data["notes"])  # the right on leaving early is not judged
    same = ask(**EXAMPLE, member="no", leave_year=2571).data["extra"]["leaving"]
    assert same["computed"] and same["date"] == "2028-09-30"


def test_only_the_dates_gives_the_day_of_leaving_before_any_salary_is_known():
    reply = ask(birth="1968-05-15", start="1990-05-01", preview=1)
    assert reply.code == "calculated" and reply.data["extra"]["leaving"]["text"] == "30 ก.ย. 2571"
    assert amounts(reply) == {"years": 38, "months": 5, "days": 0, "age": 60}
    assert not reply.data["extra"]["member_by_law"]
    assert ask(birth="1975-01-01", start="1997-03-27", preview=1).data["extra"]["member_by_law"]


def test_five_yearly_salaries_stand_in_for_the_average_as_an_estimate():
    years = {f"salary_{n}": amount for n, amount in enumerate((43000, 44000, 45000, 46000, 47000), 1)}
    reply = ask(**EXAMPLE, member="yes", **years)
    assert amounts(reply)["pension"] == D("31500.00")
    assert reply.data["extra"]["average_estimated"] and D(reply.data["extra"]["average_salary"]) == 45000
    assert any("ค่าประมาณ" in note for note in reply.data["notes"])
    uneven = ask(member="yes", years=20, last_salary=30000, **{**years, "salary_5": 47001})
    assert amounts(uneven)["pension"] == D("18000.08")  # 45,000.20 x 20 / 50: the mean, not the last salary
    assert ask(**EXAMPLE, member="yes", salary_1=43000, salary_5=47000).code == "invalid_input"  # all five or none
    assert ask(**EXAMPLE, member="yes", average_salary=45000, **years).code == "invalid_input"  # one way or the other
    assert ask(**EXAMPLE, member="yes").code == "invalid_input"  # the last salary never takes the average's place
    plain = ask(**EXAMPLE, member="yes", average_salary=45000)
    assert not plain.data["extra"]["average_estimated"]


def test_dates_that_cannot_be_right_are_refused():
    def code(**inputs):
        return ask(member="no", last_salary=40000, **inputs).code

    assert code(birth="1991-01-01", start="1990-05-01") == "invalid_input"  # born after starting
    assert code(birth="1990-05-01", start="1990-05-01") == "invalid_input"
    assert code(birth="1968-05-15", start="1990-05-01", leave_year=2530) == "invalid_input"  # leaves before starting
    assert code(birth="1968-05-15", start="1990-05-01", leave_year=2028) == "invalid_input"  # a year of the other era
    for impossible in ("0", "99999", "25x1", "2571.5", "2600"):
        assert code(birth="1968-05-15", start="1990-05-01", leave_year=impossible) == "invalid_input", impossible
    assert code(birth="1968-05-15", start="1985-05-01", leave_year=2528) == "invalid_input"  # not yet 18 on leaving
    assert code(birth="1900-01-01", start="1990-05-01") == "invalid_input"  # appointed after the retirement day
    assert code(birth="1968-05-15") == "invalid_input" and code(start="1990-05-01") == "invalid_input"
    assert code(birth="15/05/2511", start="1990-05-01") == "invalid_input"
    assert code(birth="1968-05-15", start="1990-05-01", years=38) == "invalid_input"  # dates or years, not both
    assert code(leave_year=2571, years=38) == "invalid_input"  # a year of leaving needs the dates


def test_years_alone_still_work_as_before():
    reply = ask(member="yes", years=32, last_salary=47000, average_salary=45000)
    assert amounts(reply)["pension"] == 28800 and "leaving" not in reply.data["extra"]
    assert reply.data["extra"]["years_for_amount"] == "32"
