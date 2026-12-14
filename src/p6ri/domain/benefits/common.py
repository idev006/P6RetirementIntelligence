"""What every calculator shares: the rule, the result, reading the inputs, and showing money."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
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
    quote: str = ""  # the words of the law the formula comes from
    url: str = ""  # where the whole document can be read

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
    extra: Mapping[str, object] = field(default_factory=dict)  # for a screen that shows more than the working


def baht(amount: Decimal) -> str:
    return f"{amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,}"


def years_text(years: Decimal) -> str:
    """A length of service for showing: as given, but never more than four decimal places."""
    text = f"{years:f}"
    return f"{years:.4f}" if len(text.partition(".")[2]) > 4 else text


def number(data: Mapping[str, str], key: str, label: str, default: str | None = None) -> Decimal:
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


def count(data: Mapping[str, str], key: str, label: str, default: str | None = None) -> int:
    value = number(data, key, label, default)
    if value != value.to_integral_value():
        raise InvalidInput(f"{label}ต้องเป็นจำนวนเต็ม")
    return int(value)


def positive(data: Mapping[str, str], key: str, label: str) -> Decimal:
    value = number(data, key, label)
    if value == 0:
        raise InvalidInput(f"{label}ต้องมากกว่าศูนย์")
    return value


def day(data: Mapping[str, str], key: str, label: str) -> date:
    try:
        return date.fromisoformat(str(data.get(key, "")).strip())
    except ValueError:
        raise InvalidInput(f"{label}ต้องเป็นวันที่แบบ ปี-เดือน-วัน (ค.ศ.)") from None
