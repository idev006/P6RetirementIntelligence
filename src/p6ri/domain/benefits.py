"""Benefit formulas of ADR-022 phase 1: pure functions on Decimal, no AI, no I/O.

Every figure that a law sets (the divisor, the cap, the shares) comes in as `values` from the approved rule,
never written into a formula, so that a change of law changes data and is approved like any other rule.
Nothing here says whether a person is entitled to the money; it only works out an amount from what they give.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

DISCLAIMER = "เป็นประมาณการจากตัวเลขที่ท่านให้ ยอดจริงต้องยืนยันกับต้นสังกัดหรือกรมบัญชีกลาง"
IF_ENTITLED = "ตัวเลขนี้ใช้ได้เมื่อท่านมีสิทธิรับเงินประเภทนี้"


class InvalidInput(ValueError):
    """What was given cannot be used; the message says why, in Thai."""


class NoRuleForCase(ValueError):
    """The approved rule does not cover this case, so no number is given."""


@dataclass(frozen=True)
class Rule:
    code: str
    name: str
    reference: str
    values: Mapping[str, object]
    approved_by: str = ""
    approved_on: str = ""
    valid_until: str = ""  # YYYY-MM-DD; after this day the rule must be reviewed again

    def usable(self, today: date) -> bool:
        if not (self.approved_by and self.approved_on and self.valid_until):
            return False
        try:
            return today <= date.fromisoformat(self.valid_until)
        except ValueError:
            return False


@dataclass(frozen=True)
class Calculation:
    result: Mapping[str, Decimal]
    steps: tuple[str, ...]
    notes: tuple[str, ...] = ()


def baht(amount: Decimal) -> str:
    return f"{amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,}"


def _number(data: Mapping[str, str], key: str, label: str, default: str | None = None) -> Decimal:
    raw = str(data.get(key, "") or "").replace(",", "").strip()
    if not raw:
        if default is None:
            raise InvalidInput(f"ยังไม่ได้ระบุ{label}")
        raw = default
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise InvalidInput(f"{label}ต้องเป็นตัวเลข") from None
    if not value.is_finite() or value < 0:
        raise InvalidInput(f"{label}ต้องไม่ติดลบ")
    return value


def _count(data: Mapping[str, str], key: str, label: str, default: str | None = None) -> int:
    value = _number(data, key, label, default)
    if value != value.to_integral_value():
        raise InvalidInput(f"{label}ต้องเป็นจำนวนเต็ม")
    return int(value)


def _positive(data: Mapping[str, str], key: str, label: str) -> Decimal:
    value = _number(data, key, label)
    if value == 0:
        raise InvalidInput(f"{label}ต้องมากกว่าศูนย์")
    return value


def _day(data: Mapping[str, str], key: str, label: str) -> date:
    try:
        return date.fromisoformat(str(data.get(key, "")).strip())
    except ValueError:
        raise InvalidInput(f"{label}ต้องเป็นวันที่แบบ ปี-เดือน-วัน (ค.ศ.)") from None


def _between(start: date, end: date) -> tuple[int, int, int]:
    """Whole years, months and days served from start to end, both days included."""
    stop = end + timedelta(days=1)
    years, months, days = stop.year - start.year, stop.month - start.month, stop.day - start.day
    if days < 0:
        months, days = months - 1, days + 30
    if months < 0:
        years, months = years - 1, months + 12
    return years, months, days


def service_time(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    start, end = _day(data, "start", "วันบรรจุ"), _day(data, "end", "วันออกจากราชการ")
    if end < start:
        raise InvalidInput("วันออกจากราชการต้องไม่ก่อนวันบรรจุ")
    extra = _count(data, "extra_days", "วันทวีคูณ", "0")
    per_month, per_year = int(values["days_per_month"]), int(values["months_per_year"])
    years, months, days = _between(start, end)
    days += extra
    months, days = months + days // per_month, days % per_month
    years, months = years + months // per_year, months % per_year
    exact = Decimal(years) + Decimal(months) / per_year + Decimal(days) / (per_month * per_year)
    for_right = years + (1 if months >= int(values["half_year_months"]) else 0)
    steps = [f"ตั้งแต่ {start.isoformat()} ถึง {end.isoformat()}"]
    if extra:
        steps.append(f"รวมเวลาทวีคูณที่ท่านระบุ {extra} วัน")
    steps.append(f"เวลาราชการ {years} ปี {months} เดือน {days} วัน")
    steps.append(f"นับเพื่อคำนวณเงิน {exact:.4f} ปี · นับเพื่อให้เกิดสิทธิ {for_right} ปี")
    return Calculation({"years": Decimal(years), "months": Decimal(months), "days": Decimal(days),
                        "years_for_amount": exact, "years_for_right": Decimal(for_right)}, tuple(steps))


def gratuity(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    salary, years = _positive(data, "last_salary", "เงินเดือนเดือนสุดท้าย"), _positive(data, "years", "เวลาราชการ")
    amount = salary * years
    return Calculation({"amount": amount},
                       (f"เงินเดือนเดือนสุดท้าย {baht(salary)} × เวลาราชการ {years} ปี = {baht(amount)} บาท",),
                       (IF_ENTITLED,))


def pension_gpf(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    average, years = _positive(data, "average_salary", "เงินเดือนเฉลี่ย 60 เดือนสุดท้าย"), _positive(data, "years", "เวลาราชการ")
    divisor, share = Decimal(str(values["divisor"])), Decimal(str(values["cap_share"]))
    raw, cap = average * years / divisor, average * share
    amount = min(raw, cap)
    steps = [f"เงินเดือนเฉลี่ย {baht(average)} × เวลาราชการ {years} ปี ÷ {divisor} = {baht(raw)} บาท",
             f"เพดานร้อยละ {share * 100:.0f} ของเงินเดือนเฉลี่ย = {baht(cap)} บาท",
             f"บำนาญเดือนละ {baht(amount)} บาท" + (" (ตามเพดาน)" if raw > cap else "")]
    return Calculation({"amount": amount}, tuple(steps), (IF_ENTITLED, "ใช้กับสมาชิก กบข. เท่านั้น"))


def living_lumpsum(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    pension = _positive(data, "monthly_pension", "บำนาญรายเดือน")
    age = _count(data, "age", "อายุ")
    received = _number(data, "received", "ยอดบำเหน็จดำรงชีพที่เคยรับ", "0")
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
        left = _number(data, "collateral_left", "สิทธิบำเหน็จตกทอดที่เหลือจากการค้ำประกัน")
        amount = min(amount, left)
        steps.append(f"ไม่เกินสิทธิที่เหลือจากการค้ำประกันเงินกู้ {baht(left)} บาท")
    steps.append(f"ขอรับได้ครั้งนี้ {baht(amount)} บาท")
    return Calculation({"amount": amount}, tuple(steps), (IF_ENTITLED,))


def death_lumpsum_pensioner(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    pension = _positive(data, "monthly_pension", "บำนาญรายเดือนของผู้ตาย")
    living = _number(data, "living_received", "ยอดบำเหน็จดำรงชีพที่ผู้ตายรับไปแล้ว", "0")
    loan = _number(data, "collateral_paid", "เงินที่หักจ่ายสถาบันการเงิน", "0")
    times = Decimal(str(values["times"]))
    full = pension * times
    amount = max(Decimal(0), full - living - loan)
    steps = (f"{times} เท่าของบำนาญ {baht(pension)} = {baht(full)} บาท",
             f"หักบำเหน็จดำรงชีพที่รับไปแล้ว {baht(living)} บาท",
             f"หักเงินที่จ่ายสถาบันการเงินจากการค้ำประกัน {baht(loan)} บาท",
             f"บำเหน็จตกทอด {baht(amount)} บาท")
    return Calculation({"amount": amount}, steps)


def heir_shares(data: Mapping[str, str], values: Mapping[str, object]) -> Calculation:
    amount = _positive(data, "amount", "จำนวนบำเหน็จตกทอด")
    children = _count(data, "children", "จำนวนบุตร", "0")
    spouse = _count(data, "spouse", "จำนวนคู่สมรส", "0")
    parents = _count(data, "parents", "จำนวนบิดามารดาที่มีชีวิตอยู่", "0")
    if spouse > 1 or parents > 2:
        raise InvalidInput("ระบุคู่สมรสได้ 0 หรือ 1 คน และบิดามารดาได้ไม่เกิน 2 คน")
    weights = {}
    if children:
        many = children >= int(values["many_children_from"])
        weights["children"] = Decimal(str(values["many_children_parts"] if many else values["children_parts"]))
    if spouse:
        weights["spouse"] = Decimal(str(values["spouse_parts"]))
    if parents:
        weights["parents"] = Decimal(str(values["parents_parts"]))
    if not weights:
        raise NoRuleForCase("ไม่มีบุตร คู่สมรส หรือบิดามารดา กฎหมายให้จ่ายตามหนังสือแสดงเจตนา กรุณาติดต่อต้นสังกัด")
    total = sum(weights.values())
    labels = {"children": ("บุตร", children), "spouse": ("คู่สมรส", spouse), "parents": ("บิดามารดา", parents)}
    result, steps = {}, [f"บำเหน็จตกทอด {baht(amount)} บาท แบ่งเป็น {total} ส่วน"]
    for group, parts in weights.items():
        label, people = labels[group]
        share = amount * parts / total
        result[group], result[f"each_{group}"] = share, share / people
        steps.append(f"{label} {people} คน ได้ {parts} ส่วน = {baht(share)} บาท (คนละ {baht(share / people)} บาท)")
    return Calculation(result, tuple(steps))


FORMULAS = {"CAL-01": service_time, "CAL-02": gratuity, "CAL-03": pension_gpf,
            "CAL-04": living_lumpsum, "CAL-05": death_lumpsum_pensioner, "CAL-06": heir_shares}


MIN_EXAMPLES = 10  # examples with known answers, given by a person, before a formula may be used


def oracle_problems(rule: Rule, examples: list[Mapping]) -> list[str]:
    """Why this rule may not be used: too few examples, an example without its author, or any result that differs."""
    mine = [e for e in examples if e.get("rule") == rule.code]
    problems = [f"{rule.code}: มีตัวอย่าง {len(mine)} ข้อ ต้องมีอย่างน้อย {MIN_EXAMPLES}"] if len(mine) < MIN_EXAMPLES else []
    for number, example in enumerate(mine, 1):
        if not str(example.get("given_by", "")).strip():
            problems.append(f"{rule.code} ตัวอย่าง {number}: ไม่ระบุผู้ให้เฉลย")
        try:
            result = FORMULAS[rule.code](example.get("inputs", {}), rule.values).result
            wrong = [key for key, value in example["expected"].items()
                     if key not in result or abs(result[key] - Decimal(str(value))) >= Decimal("0.005")]
        except (ValueError, KeyError, ArithmeticError, AttributeError) as exc:
            wrong = [type(exc).__name__]
        if wrong or not example.get("expected"):
            problems.append(f"{rule.code} ตัวอย่าง {number}: ผลไม่ตรงเฉลย ({', '.join(wrong) or 'ไม่มีเฉลย'})")
    return problems
