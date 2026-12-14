"""CAL-03: the monthly pension of a GPF member (section 63)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from .common import IF_ENTITLED, Calculation, baht, positive, years_text

def calculate(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    average, years = positive(data, "average_salary", "เงินเดือนเฉลี่ย 60 เดือนสุดท้าย"), positive(data, "years", "เวลาราชการ")
    divisor, share = Decimal(str(values["divisor"])), Decimal(str(values["cap_share"]))
    raw, cap = average * years / divisor, average * share
    amount = min(raw, cap)
    steps = [f"เงินเดือนเฉลี่ย {baht(average)} × เวลาราชการ {years_text(years)} ปี ÷ {divisor} = {baht(raw)} บาท",
             f"เพดานร้อยละ {share * 100:.0f} ของเงินเดือนเฉลี่ย = {baht(cap)} บาท",
             f"บำนาญเดือนละ {baht(amount)} บาท" + (" (ตามเพดาน)" if raw > cap else "")]
    return Calculation({"amount": amount}, tuple(steps), (IF_ENTITLED, "ใช้กับสมาชิก กบข. เท่านั้น"))
