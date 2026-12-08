"""Resource measurements (ADR-020): a value is shown with when it was read, never invented."""

from __future__ import annotations

from dataclasses import dataclass

OK, WARN, CRITICAL, STALE, UNKNOWN = "OK", "WARN", "CRITICAL", "STALE", "UNKNOWN"

GROUPS = {
    "RES-01": "ประมวลผล", "RES-02": "หน่วยความจำ", "RES-03": "พื้นที่จัดเก็บ", "RES-04": "ฐานข้อมูล",
    "RES-05": "เครือข่าย", "RES-06": "AI ในเครื่อง", "RES-07": "AI ภายนอก", "RES-08": "การเงิน",
    "RES-09": "ระบบงาน", "RES-10": "บทสนทนา", "RES-11": "งานเบื้องหลัง", "RES-12": "ความทนทาน",
}


@dataclass(frozen=True)
class Measure:
    group: str  # RES-xx
    name: str
    value: float | str | None
    unit: str = ""
    status: str = OK
    note: str = ""
    at: str = ""  # set by the engine


def judged(value: float, warn: float, critical: float) -> str:
    """Higher is worse. The thresholds are engineering proposals until a POC settles them."""
    return CRITICAL if value >= critical else WARN if value >= warn else OK


def unknown(group: str, name: str, why: str) -> Measure:
    return Measure(group, name, None, status=UNKNOWN, note=why)
