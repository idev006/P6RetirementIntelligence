"""CAL-07: everything one person gets on retiring at 60, side by side for the two choices, pension or gratuity.

The formulas of the other rules are used, not copied: `values` carries their figures under their codes.
Which rights go with which choice is data (the "rights" list of the rule), so an expert can correct it.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from . import living_lumpsum, pension_gpf
from .common import Calculation, InvalidInput, baht, positive

NOTES = ("คิดกรณีเกษียณเมื่ออายุครบ 60 ปี",
         "ยังไม่รวมเงินช่วยค่าครองชีพ (ช.ค.บ.) ภาษี และเวลาราชการทวีคูณที่ยังไม่ได้ใส่ในเวลาราชการ")
MEMBER_NOTE = "เงินในบัญชี กบข. ของแต่ละคนไม่เท่ากัน ดูยอดจริงจาก กบข."


def calculate(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    member = str(data.get("member", ""))
    if member not in ("yes", "no"):
        raise InvalidInput("ยังไม่ได้เลือกว่าเป็นสมาชิก กบข. หรือไม่")
    years = positive(data, "years", "เวลาราชการ")
    last = positive(data, "last_salary", "เงินเดือนเดือนสุดท้าย")
    gratuity = last * years
    steps = [f"บำเหน็จ: เงินเดือนเดือนสุดท้าย {baht(last)} × {years} ปี = {baht(gratuity)} บาท"]
    result = {"gratuity": gratuity}
    eligible = years >= Decimal(str(values["min_years_for_pension"]))
    if eligible:
        if member == "yes":
            pension = pension_gpf.calculate(data, values["CAL-03"]).result["amount"]
            steps.append(f"บำนาญ: เงินเดือนเฉลี่ย 60 เดือน × {years} ปี ÷ {values['CAL-03']['divisor']} "
                         f"(มีเพดาน) = เดือนละ {baht(pension)} บาท")
        else:
            divisor = Decimal(str(values["non_member_divisor"]))
            pension = last * years / divisor
            steps.append(f"บำนาญ: เงินเดือนเดือนสุดท้าย {baht(last)} × {years} ปี ÷ {divisor} = เดือนละ {baht(pension)} บาท")

        def living(age: int) -> Decimal:  # the most that may have been received by this age
            asked = {"monthly_pension": str(pension), "age": str(age)}
            return living_lumpsum.calculate(asked, values["CAL-04"]).result["amount"]

        at60, by65, by70 = living(60), living(65), living(70)
        death = pension * Decimal(str(values["CAL-05"]["times"]))
        result |= {"pension": pension, "living_60": at60, "living_65": by65 - at60, "living_70": by70 - by65,
                   "living_total": by70, "death": max(Decimal(0), death - by70), "death_no_living": death,
                   "special_aid": pension * Decimal(str(values["special_aid_months"]))}
    rights = [{"label": r["label"], "pension": eligible, "gratuity": bool(r["with_gratuity"]), "reference": r["reference"]}
              for r in values["rights"] if member == "yes" or not r.get("members_only")]
    notes = NOTES + ((MEMBER_NOTE,) if member == "yes" else ())
    if not eligible:
        notes = (f"เวลาราชการไม่ถึง {values['min_years_for_pension']} ปี ได้บำเหน็จเท่านั้น ไม่มีสิทธิบำนาญ", *notes)
    return Calculation(result, tuple(steps), notes, extra={"member": member, "eligible": eligible, "rights": rights})
