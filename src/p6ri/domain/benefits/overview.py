"""CAL-07: everything one person gets, for three kinds of reader (input "status").

working (the default): retiring at 60, side by side for the two choices, pension or gratuity.
retired: what a pensioner still has coming. family: what the family gets when a pensioner dies.

The formulas of the other rules are used, not copied: `values` carries their figures under their codes.
Which rights go with which choice is data (the "rights" list of the rule), so an expert can correct it.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_FLOOR, Decimal

from . import death_lumpsum, heir_shares, living_lumpsum, pension_gpf
from .common import Calculation, InvalidInput, NoRuleForCase, baht, count, number, positive

NOTES = ("คิดกรณีเกษียณเมื่ออายุครบ 60 ปี",
         "ยังไม่รวมเงินช่วยค่าครองชีพ (ช.ค.บ.) ภาษี และเวลาราชการทวีคูณที่ยังไม่ได้ใส่ในเวลาราชการ")
MEMBER_NOTE = "เงินในบัญชี กบข. ของแต่ละคนไม่เท่ากัน ดูยอดจริงจาก กบข."


def calculate(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    status = str(data.get("status", "") or "working")
    if status == "retired":
        return _retired(data, values)
    if status == "family":
        return _family(data, values)
    if status != "working":
        raise InvalidInput("ยังไม่ได้เลือกว่าท่านเป็นใคร")
    return _working(data, values)


def _continuing(values: Mapping[str, object]) -> list[dict]:
    """Rights that go on with a pension, whoever the pensioner is."""
    return [{"label": r["label"], "reference": r["reference"]} for r in values["rights"] if not r.get("members_only")]


def _after_death(pension: Decimal, received: Decimal, values: Mapping[str, object]) -> tuple[dict, list[str]]:
    asked = {"monthly_pension": str(pension), "living_received": str(received)}
    death = death_lumpsum.calculate(asked, values["CAL-05"])
    aid = pension * Decimal(str(values["special_aid_months"]))
    steps = [*death.steps, f"เงินช่วยพิเศษ: บำนาญ {values['special_aid_months']} เดือน = {baht(aid)} บาท"]
    return {"death": death.result["amount"], "special_aid": aid}, steps


def _retired(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    pension = positive(data, "monthly_pension", "บำนาญรายเดือน")
    age = count(data, "age", "อายุ")
    received = number(data, "living_received", "ยอดบำเหน็จดำรงชีพที่เคยรับ", "0")

    def living(at: int) -> Decimal:  # what could still be asked for at this age
        asked = {"monthly_pension": str(pension), "age": str(at), "received": str(received)}
        return living_lumpsum.calculate(asked, values["CAL-04"]).result["amount"]

    now = living(age)
    result, steps = {"pension": pension, "living_now": now}, [f"อายุ {age} ปี ขอบำเหน็จดำรงชีพได้อีก {baht(now)} บาท"]
    later = []
    so_far = now
    for at in (65, 70):
        if age < at and (more := living(at) - so_far) > 0:
            later.append({"age": at, "amount": f"{more:f}", "years": at - age})
            so_far += more
    after, more_steps = _after_death(pension, received, values)
    return Calculation(result | after, tuple(steps + more_steps), (NOTES[1],),
                       extra={"status": "retired", "age": age, "later": later, "rights": _continuing(values)})


def _family(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    pension = positive(data, "monthly_pension", "บำนาญรายเดือนของผู้เสียชีวิต")
    received = number(data, "living_received", "ยอดบำเหน็จดำรงชีพที่ผู้เสียชีวิตเคยรับ", "0")
    result, steps = _after_death(pension, received, values)
    shares = []
    heirs = {key: str(data.get(key, "") or "0") for key in ("children", "spouse", "parents")}
    if result["death"] > 0 and any(number(heirs, key, "จำนวนทายาท", "0") for key in heirs):
        divided = heir_shares.calculate({"amount": str(result["death"]), **heirs}, values["CAL-06"])
        steps += divided.steps
        labels = {"children": "บุตร", "spouse": "คู่สมรส", "parents": "บิดามารดา"}
        shares = [{"label": labels[key], "people": int(heirs[key]), "each": f"{divided.result[f'each_{key}']:f}"}
                  for key in labels if f"each_{key}" in divided.result]
    return Calculation(result, tuple(steps), ("คิดกรณีผู้เสียชีวิตรับบำนาญอยู่ กรณีเสียชีวิตขณะรับราชการยังคำนวณไม่ได้",),
                       extra={"status": "family", "shares": shares})


def _working(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    member = str(data.get("member", ""))
    if member not in ("yes", "no"):
        raise InvalidInput("ยังไม่ได้เลือกว่าเป็นสมาชิก กบข. หรือไม่")
    served = positive(data, "years", "เวลาราชการ")
    last = positive(data, "last_salary", "เงินเดือนเดือนสุดท้าย")
    # Half a year or more counts as a year towards the right, for both groups. For the money a member's
    # fraction counts as it is (GPF Act s.66); a non-member is paid on whole years (Act of 1951 s.29).
    counting, clock = values["counting"][member], values["CAL-01"]
    half = Decimal(clock["half_year_months"]) / Decimal(clock["months_per_year"])
    whole = served.to_integral_value(rounding=ROUND_FLOOR)
    for_right = whole + (1 if served - whole >= half else 0)
    if for_right < Decimal(str(values["min_years_for_gratuity"])):
        raise NoRuleForCase("เวลาราชการยังไม่ครบ 1 ปี ยังไม่มีสิทธิรับบำเหน็จหรือบำนาญ")
    years = for_right if counting["whole_years_for_amount"] else served
    steps = []
    if for_right != served:
        use = "ทั้งเพื่อให้เกิดสิทธิและเพื่อคิดเงิน" if counting["whole_years_for_amount"] else "เพื่อให้เกิดสิทธิ ส่วนการคิดเงินนับเศษของปีด้วย"
        steps.append(f"เวลาราชการ {served} ปี นับเป็น {for_right} ปี{use} ({counting['reference']})")
    gratuity = last * years
    steps.append(f"บำเหน็จ: เงินเดือนเดือนสุดท้าย {baht(last)} × {years} ปี = {baht(gratuity)} บาท")
    result = {"gratuity": gratuity}
    eligible = for_right >= Decimal(str(values["min_years_for_pension"]))
    # A member who does not know the 60-month average still sees the rest. The last salary is never put in its place.
    unknown = eligible and member == "yes" and str(data.get("average_unknown", "")) == "1"
    if eligible and not unknown:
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
    return Calculation(result, tuple(steps), notes, extra={
        "status": "working", "member": member, "eligible": eligible, "pension_unknown": unknown, "rights": rights})
