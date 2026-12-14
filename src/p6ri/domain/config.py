"""Schema of every runtime setting (ADR-019). Secrets and safety gates are not settings.

Bounds keep a setting from switching off a quality gate or exceeding the approved budget.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass

from p6ri.domain.ai_policy import HARD_CAP_USD
from p6ri.domain.daily import parse_time
from p6ri.domain.theme import customise

from p6ri.domain.voices import DEFAULT_VOICE, VOICES

SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class Setting:
    key: str
    group: str  # CFG-xx of docs/ARCHITECTURE.md
    label: str
    default: object
    parse: Callable[[object], object]
    change: str = "hot"  # applies to the next request


def _number(low: float, high: float, kind=float) -> Callable[[object], object]:
    def parse(value: object):
        number = kind(value)
        if not low <= number <= high:
            raise ValueError(f"must be between {low} and {high}")
        return number

    return parse


def _flag(value: object) -> bool:
    if value in (True, "true"):
        return True
    if value in (False, "false"):
        return False
    raise ValueError("must be true or false")


def _text(limit: int, empty: bool = False) -> Callable[[object], str]:
    def parse(value: object) -> str:
        text = str(value).strip()
        if len(text) > limit or (not text and not empty):
            raise ValueError(f"text of at most {limit} characters")
        return text

    return parse


def _voice(value: object) -> str:
    if value not in VOICES:
        raise ValueError(f"one of: {', '.join(f'{k} = {v[0]}' for k, v in VOICES.items())}")
    return str(value)


def _models(value: object) -> list[str]:
    items = value.split(",") if isinstance(value, str) else list(value)
    items = [str(i).strip() for i in items if str(i).strip()]
    if not 1 <= len(items) <= 2 or len(set(items)) != len(items):
        raise ValueError("one model, or two different models")
    return items


SCHEMA = {s.key: s for s in (
    Setting("theme.name", "CFG-02", "ธีม", "plain", _text(20)),
    Setting("theme.title", "CFG-02", "หัวการ์ด (ว่าง = ตามธีม)", "", _text(40, empty=True)),
    Setting("theme.primary", "CFG-02", "สีหลัก (ว่าง = ตามธีม)", "", _text(7, empty=True)),
    Setting("studio.port", "CFG-02", "พอร์ตหน้าจัดการ FAQ (มีผลเมื่อเปิดใหม่)", 8765,
            _number(1024, 65535, int), change="restart"),
    Setting("studio.title", "CFG-02", "ชื่อหัวหน้าจัดการ FAQ", "จัดการ FAQ", _text(40)),
    Setting("line.open_to_all", "CFG-02", "ใครเพิ่มบอทก็ใช้ได้ (ปิด = เฉพาะรายชื่อผู้ทดสอบหรือมีรหัสเชิญ)", False, _flag),
    Setting("voice.enabled", "CFG-02", "ส่งเสียงประกอบคำตอบ", False, _flag),
    Setting("voice.test_drafts", "CFG-02", "อ่านร่างทดสอบข้อสั้น (ยังไม่ได้ตรวจ) ออกเสียง", False, _flag),
    Setting("voice.live", "CFG-02", "สร้างเสียงสดตอนตอบ (ไม่มีคนฟังตรวจก่อน)", False, _flag),
    Setting("voice.name", "CFG-02", "เสียงที่ใช้ (" + ", ".join(f"{k} {v[0]}" for k, v in VOICES.items()) + ")",
            DEFAULT_VOICE, _voice),
    Setting("communication.contact", "CFG-02", "ข้อความติดต่อเจ้าหน้าที่",
            "กรุณาติดต่อเจ้าหน้าที่ของหน่วยงานต้นสังกัด (ยังไม่ได้กำหนดช่องทางที่รับรอง)", _text(300)),
    Setting("privacy.consent_flow", "CFG-07",
            "ต้องกดยินยอมก่อนจึงใช้งานได้", True, _flag),
    Setting("questions.keep", "CFG-07", "บันทึกประวัติการสนทนาเพื่อวิเคราะห์และปรับปรุงระบบ", True, _flag),
    Setting("questions.notice", "CFG-07", "ข้อความขอความยินยอม ({days} = จำนวนวันเก็บ)",
            "ก่อนใช้งาน: ระบบจะบันทึกการสนทนา เพื่อใช้ในการปรับปรุงพัฒนาระบบ "
            "และเก็บ LINE user ID ของท่านเพื่อใช้อ้างอิง เก็บไว้ไม่เกิน {days} วัน "
            "หากยินยอม กด ยินยอม (หากไม่ยินยอมจะใช้งานระบบนี้ไม่ได้)", _text(500)),
    Setting("questions.retention_days", "CFG-07", "วันเก็บประวัติ", 365, _number(1, 365, int)),
    Setting("context.retention_days", "CFG-07", "วันเก็บบทสนทนา", 30, _number(1, 30, int)),
    Setting("retrieval.meaning", "CFG-08", "ค้นตามความหมายเพิ่ม (ช่วยเฉพาะเมื่อเปิด AI ผู้เลือก)", False, _flag),
    Setting("retrieval.min_score", "CFG-08", "คะแนนค้นขั้นต่ำ", 0.30, _number(0.2, 0.9)),
    Setting("retrieval.margin", "CFG-08", "ระยะห่างที่ถือว่ากำกวม", 0.05, _number(0.02, 0.3)),
    Setting("retrieval.sure_score", "CFG-08", "คะแนนที่ตอบเลยได้เมื่อไม่มี AI ยืนยัน", 0.6, _number(0.3, 1.0, float)),
    # Offered in doubt when no AI helper chose. 3 and 0.30 (= min_score) bring back the replies of before 2026-12-14.
    Setting("retrieval.offers", "CFG-08", "จำนวนข้อสูงสุดที่ให้เลือกเมื่อไม่แน่ใจ (ค่าเดิม 3)", 5, _number(1, 5, int)),
    Setting("retrieval.offer_score", "CFG-08",
            "คะแนนต่ำสุดของข้อที่นำมาให้เลือก (เท่ากับคะแนนค้นขั้นต่ำ = ไม่เติมข้อใกล้เคียง แบบเดิม)", 0.20,
            _number(0.2, 0.9)),
    Setting("retrieval.ai_sure_score", "CFG-08", "คะแนนที่ตอบเลยได้เมื่อ AI เลือกให้ (ต่ำกว่านี้ถามยืนยันก่อน, 0 = เชื่อ AI)", 0.40,
            _number(0.0, 1.0, float)),
    Setting("ai.enabled", "CFG-05", "ใช้ AI ภายนอกช่วยเลือกข้อ", False, _flag),
    Setting("ai.models", "CFG-05", "โมเดลที่ใช้ (1-2 ตัว)",
            ["deepseek/deepseek-v4.1-flash", "qwen/qwen3.8-flash"], _models),
    Setting("ai.monthly_budget_usd", "CFG-11", "งบ AI ต่อเดือน (USD)", 9.0,
            _number(0, HARD_CAP_USD)),
    Setting("daily.enabled", "CFG-12", "ตั้งเวลารอบประจำวัน (รวมคำถามที่ตอบไม่ได้ เตรียมชุดให้ AI ร่าง)", False, _flag),
    Setting("daily.time", "CFG-12", "เวลาเริ่มรอบประจำวัน (HH:MM เวลาไทย)", "06:00", parse_time),
    Setting("daily.limit", "CFG-12", "จำนวนคำถามที่เตรียมให้ AI ร่างต่อรอบ", 40, _number(1, 200, int)),
    Setting("daily.days", "CFG-12", "รวมคำถามที่ตอบไม่ได้ย้อนหลังกี่วัน", 1, _number(1, 14, int)),
)}
DEFAULTS = {key: s.default for key, s in SCHEMA.items()}


def validate(changes: Mapping[str, object], current: Mapping[str, object],
             approved_models: Collection[str]) -> dict[str, object]:
    """Parsed changes, or ValueError naming the setting that was refused."""
    parsed = {}
    for key, value in changes.items():
        if key not in SCHEMA:
            raise ValueError(f"{key}: unknown setting")
        try:
            parsed[key] = SCHEMA[key].parse(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{key}: {error}") from None
    merged = {**current, **parsed}
    unknown = [m for m in merged["ai.models"] if m not in approved_models]
    if unknown:
        raise ValueError(f"ai.models: not in the approved registry: {', '.join(unknown)}")
    effective_theme(merged)
    return parsed


def effective_theme(values: Mapping[str, object]):
    """The theme in force; raises ValueError for an unreadable or unknown one."""
    changes = {name: values[f"theme.{name}"] for name in ("title", "primary")
               if values[f"theme.{name}"]}
    return customise(values["theme.name"], changes)
