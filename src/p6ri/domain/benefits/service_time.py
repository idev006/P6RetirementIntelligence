"""CAL-01: how long a person has served (GPF Act, section 66)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal

from .common import Calculation, InvalidInput, count, day

MONTHS = ("ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.")


def thai_date(value: date) -> str:
    return f"{value.day} {MONTHS[value.month - 1]} {value.year + 543}"


def _between(start: date, end: date) -> tuple[int, int, int]:
    """Whole years, months and days served from start to end, both days included."""
    stop = end + timedelta(days=1)
    years, months, days = stop.year - start.year, stop.month - start.month, stop.day - start.day
    if days < 0:
        months, days = months - 1, days + 30
    if months < 0:
        years, months = years - 1, months + 12
    return years, months, days


def calculate(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    start, end = day(data, "start", "วันบรรจุ"), day(data, "end", "วันออกจากราชการ")
    if end < start:
        raise InvalidInput("วันออกจากราชการต้องไม่ก่อนวันบรรจุ")
    extra = count(data, "extra_days", "วันทวีคูณ", "0")
    per_month, per_year = int(values["days_per_month"]), int(values["months_per_year"])
    years, months, days = _between(start, end)
    days += extra
    months, days = months + days // per_month, days % per_month
    years, months = years + months // per_year, months % per_year
    exact = Decimal(years) + Decimal(months) / per_year + Decimal(days) / (per_month * per_year)
    for_right = years + (1 if months >= int(values["half_year_months"]) else 0)
    steps = [f"ตั้งแต่ {thai_date(start)} ถึง {thai_date(end)}"]
    if extra:
        steps.append(f"รวมเวลาทวีคูณที่ท่านระบุ {extra} วัน")
    steps.append(f"เวลาราชการ {years} ปี {months} เดือน {days} วัน")
    steps.append(f"นับเพื่อคำนวณเงิน {exact:.4f} ปี · นับเพื่อให้เกิดสิทธิ {for_right} ปี")
    return Calculation({"years": Decimal(years), "months": Decimal(months), "days": Decimal(days),
                        "years_for_amount": exact, "years_for_right": Decimal(for_right)}, tuple(steps))
