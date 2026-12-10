"""CAL-02: the lump sum on leaving (section 62)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from .common import IF_ENTITLED, Calculation, baht, positive

def calculate(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    salary, years = positive(data, "last_salary", "เงินเดือนเดือนสุดท้าย"), positive(data, "years", "เวลาราชการ")
    amount = salary * years
    return Calculation({"amount": amount},
                       (f"เงินเดือนเดือนสุดท้าย {baht(salary)} × เวลาราชการ {years} ปี = {baht(amount)} บาท",),
                       (IF_ENTITLED,))
