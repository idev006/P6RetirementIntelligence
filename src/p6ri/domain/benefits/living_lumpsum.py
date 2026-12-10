"""CAL-04: the living lump sum a pensioner may ask for (ministerial regulation 2562)."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from .common import IF_ENTITLED, Calculation, NoRuleForCase, baht, count, number, positive

def calculate(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    pension = positive(data, "monthly_pension", "บำนาญรายเดือน")
    age = count(data, "age", "อายุ")
    received = number(data, "received", "ยอดบำเหน็จดำรงชีพที่เคยรับ", "0")
    times, ceiling = Decimal(str(values["times"])), Decimal(str(values["ceiling"]))
    # "tiers": [[first age NOT in the tier or null, the most payable up to this tier or null if not yet confirmed]]
    tier = next((cap for below, cap in values["tiers"] if below is None or age < below), None)
    if tier is None:
        raise NoRuleForCase("ช่วงอายุนี้ยังไม่มีเพดานที่ได้รับการยืนยัน")
    right = min(pension * times, ceiling)
    up_to_now = min(right, Decimal(str(tier)))
    amount = max(Decimal(0), up_to_now - received)
    steps = [f"{times} เท่าของบำนาญ {baht(pension)} = {baht(pension * times)} บาท ไม่เกิน {baht(ceiling)} บาท",
             f"อายุ {age} ปี รับรวมได้ไม่เกิน {baht(up_to_now)} บาท",
             f"หักที่เคยรับ {baht(received)} บาท"]
    if str(data.get("collateral_left", "")).strip():
        left = number(data, "collateral_left", "สิทธิบำเหน็จตกทอดที่เหลือจากการค้ำประกัน")
        amount = min(amount, left)
        steps.append(f"ไม่เกินสิทธิที่เหลือจากการค้ำประกันเงินกู้ {baht(left)} บาท")
    steps.append(f"ขอรับได้ครั้งนี้ {baht(amount)} บาท")
    return Calculation({"amount": amount}, tuple(steps), (IF_ENTITLED,))
