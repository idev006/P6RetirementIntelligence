"""For CAL-07, a person still serving: from the dates of birth and appointment to the day of leaving and the time served.

Retirement is the end of the fiscal year in which the person turns 60 (Act of 1951, section 19); the age and the
last day of the fiscal year are rule data. The time served is CAL-01's, used and not copied, with its rule of age 18.
`leave_year` is the fiscal year in the Buddhist era (2571, not 2028): leaving is then on its last day instead.
Whether leaving before retirement gives a right to a pension is not judged here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from . import service_time
from .common import InvalidInput, count, day
from .service_time import _between, _turns, thai_date

BUDDHIST_ERA = 543
KEYS = ("birth", "start", "leave_year")


def _filled(data: Mapping[str, str], key: str) -> bool:
    return bool(str(data.get(key, "") or "").strip())


def given(data: Mapping[str, str]) -> bool:
    return any(_filled(data, key) for key in KEYS)


@dataclass(frozen=True)
class Leaving:
    served: Decimal  # years with the fraction, as CAL-01 counts for the amount
    result: Mapping[str, Decimal]
    steps: tuple[str, ...]
    notes: tuple[str, ...]
    extra: Mapping[str, object]  # what the page shows
    computed: bool  # False when the person chose another year than retirement
    member_by_law: bool


def retirement_day(birth: date, rule: Mapping[str, object]) -> date:
    # The age is complete on the day before the birthday, so that a person born on 1 October leaves on the
    # 30 September before it and one born on 2 October a year later (docs/design/CALCULATOR_V2.md, 3.1).
    reached = _turns(birth, int(rule["age"])) - timedelta(days=1)
    end = date(reached.year, int(rule["fiscal_year_end_month"]), int(rule["fiscal_year_end_day"]))
    return end if reached <= end else end.replace(year=end.year + 1)


def derive(data: Mapping[str, str], values: Mapping[str, object]) -> Leaving:
    for key, label in (("birth", "วันเกิด"), ("start", "วันบรรจุ")):
        if not _filled(data, key):
            raise InvalidInput(f"ยังไม่ได้ระบุ{label}")
    if _filled(data, "years"):
        raise InvalidInput("ใส่วันเกิดและวันบรรจุ หรือใส่อายุราชการเป็นปี อย่างใดอย่างหนึ่ง")
    birth, start = day(data, "birth", "วันเกิด"), day(data, "start", "วันบรรจุ")
    if birth >= start:
        raise InvalidInput("วันเกิดต้องก่อนวันบรรจุ")
    rule = values["retirement"]
    retirement = leave = retirement_day(birth, rule)
    if _filled(data, "leave_year"):
        year = count(data, "leave_year", "ปีที่จะออก") - BUDDHIST_ERA
        if not date.min.year <= year <= date.max.year:
            raise InvalidInput("ปีที่จะออกต้องเป็นปี พ.ศ. สี่หลัก เช่น 2571")
        leave = retirement.replace(year=year)
        if leave < start:
            raise InvalidInput(f"ปีที่จะออก (พ.ศ. {year + BUDDHIST_ERA}) อยู่ก่อนวันบรรจุ กรุณาใส่ปีเป็น พ.ศ.")
    elif retirement < start:
        raise InvalidInput("วันบรรจุอยู่หลังวันเกษียณที่คิดจากวันเกิด กรุณาตรวจวันเกิดและวันบรรจุ")
    age = _between(birth, leave)[0]
    if age > int(rule["oldest_age_on_leaving"]):
        raise InvalidInput(f"ปีที่จะออกทำให้อายุเกิน {rule['oldest_age_on_leaving']} ปี กรุณาตรวจปี พ.ศ.")
    computed = leave == retirement
    served = service_time.calculate({"start": start.isoformat(), "end": leave.isoformat(), "birth": birth.isoformat()},
                                    values["CAL-01"])
    steps = [f"เกิด {thai_date(birth)} อายุครบ {rule['age']} ปีในปีงบประมาณ {retirement.year + BUDDHIST_ERA} "
             f"จึงเกษียณเมื่อสิ้นปีงบประมาณนั้น คือ {thai_date(retirement)} ({rule['reference']})"]
    notes = []
    if not computed:
        steps.append(f"ท่านเลือกออกปี {leave.year + BUDDHIST_ERA} จึงคิดถึง {thai_date(leave)} ขณะอายุ {age} ปี")
        notes.append(f"คิดตามปีที่ท่านเลือกออก ({thai_date(leave)}) ไม่ใช่วันเกษียณ "
                     "ระบบยังไม่ตรวจว่าการออกในปีนั้นมีสิทธิรับบำนาญหรือไม่ ควรถามเจ้าหน้าที่")
    steps += served.steps[:-1]  # its last line is how the time counts, which differs for the two groups
    fund = values["gpf_member_by_law"]
    by_law = bool(fund["from_unconfirmed"]) and start >= date.fromisoformat(fund["from_unconfirmed"])
    if by_law:
        since = thai_date(date.fromisoformat(fund["from_unconfirmed"]))
        steps.append(f"บรรจุ {thai_date(start)} ผู้บรรจุตั้งแต่ {since} เป็นสมาชิก กบข. โดยกฎหมาย ({fund['reference']})")
        notes.append(f"วันที่ใช้แบ่งว่าเป็นสมาชิก กบข. โดยกฎหมาย ({since}) ยังรอผู้เชี่ยวชาญยืนยัน")
    counted_from = date.fromisoformat(served.extra["counted_from"])
    extra = {"date": leave.isoformat(), "text": thai_date(leave), "year": leave.year + BUDDHIST_ERA, "computed": computed,
             "retirement_date": retirement.isoformat(), "retirement_text": thai_date(retirement),
             "retirement_year": retirement.year + BUDDHIST_ERA, "age": age,
             "service": {key: int(served.result[key]) for key in ("years", "months", "days")},
             "counted_from": counted_from.isoformat(), "counted_from_text": thai_date(counted_from)}
    return Leaving(served.result["years_for_amount"], served.result, tuple(steps), tuple(notes), extra, computed, by_law)
