"""CAL-05: the death lump sum when a pensioner dies (section 65)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from .common import Calculation, baht, number, positive

def calculate(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    pension = positive(data, "monthly_pension", "บำนาญรายเดือนของผู้ตาย")
    living = number(data, "living_received", "ยอดบำเหน็จดำรงชีพที่ผู้ตายรับไปแล้ว", "0")
    loan = number(data, "collateral_paid", "เงินที่หักจ่ายสถาบันการเงิน", "0")
    times = Decimal(str(values["times"]))
    full = pension * times
    amount = max(Decimal(0), full - living - loan)
    steps = (f"{times} เท่าของบำนาญ {baht(pension)} = {baht(full)} บาท",
             f"หักบำเหน็จดำรงชีพที่รับไปแล้ว {baht(living)} บาท",
             f"หักเงินที่จ่ายสถาบันการเงินจากการค้ำประกัน {baht(loan)} บาท",
             f"บำเหน็จตกทอด {baht(amount)} บาท")
    return Calculation({"amount": amount}, steps)
