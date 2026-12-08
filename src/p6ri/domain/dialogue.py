"""Deterministic reading of a Thai message: dialogue act, aspect, topics and subject.

Rules cover known phrasings only. They route the conversation; they never produce facts.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from p6ri.domain.faq import Topic
from p6ri.domain.thai_text import normalize

# Long digit runs: citizen id, bank account or phone numbers.
PERSONAL_DATA = re.compile(r"(?:\d[ -]?){9,}\d")

# Stored instead of a message that held such data. It still matches PERSONAL_DATA,
# so the user receives the same warning while the data itself is never written down.
REDACTED = "0000000000"

# A personal amount, not a question about the calculation method.
PERSONAL_AMOUNT = re.compile(
    r"(?:ผม|ฉัน|หนู|ดิฉัน|กระผม).*(?:เท่าไร|กี่บาท)|(?:เท่าไร|กี่บาท).*(?:ผม|ฉัน)|คำนวณ.*ให้")

JOINERS = re.compile(r"และ|แล้วก็|พร้อมทั้ง")  # more than one thing is being asked

# First match wins, so the order is part of the rule.
_ACTS = (
    ("greeting", r"^(?:สวัสดี|หวัดดี|ดีครับ$|ดีค่ะ$|hello|hi$)"),
    ("thanks", r"^(?:ขอบคุณ|ขอบใจ)"),
    ("help", r"ทำอะไรได้บ้าง|ช่วยอะไรได้|วิธีใช้|^เมนู$|^help$"),
    ("handoff", r"คุย(?:กับ)?เจ้าหน้าที่|ขอเจ้าหน้าที่|ติดต่อคนจริง|ขอสายเจ้าหน้าที่"),
    ("original", r"ต้นฉบับ|ขอไฟล์|pdf"),
    ("quote", r"ข้อความในระเบียบ|ตัวบท|ระเบียบว่า(?:อย่างไร|ยังไง|ไง)"),
    ("source", r"อ้าง(?:อิง)?(?:จาก)?(?:ระเบียบ|กฎหมาย|อะไร)|ระเบียบอะไร|กฎหมายอะไร|ที่มาจากไหน"),
    ("plain", r"ง่าย|ภาษาชาวบ้าน|^ไม่เข้าใจ"),
    ("temporal", r"ยังใช้(?:อยู่)?(?:ได้)?ไหม|ยังมีผล|มีผลถึง|มีผลเมื่อ"),
    ("resume", r"กลับ(?:ไป|มา)(?:ที่)?(?:เรื่อง|ข้อ)?(?:แรก|เดิม|ก่อน)"),
    ("switch", r"เปลี่ยน(?:ไป)?(?:ถาม|เรื่อง|หัวข้อ)"),
    ("decide", r"เลือก(?:อะไร|แบบไหน|อันไหน)ดี|เอา(?:อะไร|แบบไหน|อันไหน)ดี|ควรเลือก"),
    ("rumor", r"เขาว่า|เค้าว่า|ได้ยินว่า|ข่าวว่า|ลือว่า"),
    ("compare", r"ต่างกัน|เปรียบเทียบ|แตกต่าง"),
    ("lost", r"ไม่รู้(?:จะ)?เริ่ม|เริ่มตรงไหน|ต้องรู้อะไรบ้าง"),
    ("overview", r"(?:เกษียณ|ลาออก).*(?:สิทธิอะไร|ได้อะไร)|มีสิทธิอะไรบ้าง"),
    ("leaving", r"เงิน.*ออกจาก(?:งาน|ราชการ).*(?:อะไร|บ้าง)"),
    ("exception", r"เหตุอื่น|กรณีพิเศษ|กรณีอื่น"),
    ("vague_money", r"เงิน(?:หลัก)?(?:\d|หนึ่ง|สอง|สาม|สี่|ห้า|หก|เจ็ด|แปด|เก้า)?(?:แสน|ล้าน|หมื่น)|^เงิน\d+|"
                    r"^(?:จะ)?ได้เงิน(?:บ้าง)?(?:ไหม|มั้ย|หรือเปล่า)?$"),
)
_ASPECTS = (
    ("contact", r"ติดต่อ"),
    ("form", r"แบบฟอร์ม|ฟอร์ม"),
    ("documents", r"เอกสาร|เตรียมอะไร|หลักฐานอะไร"),
    ("procedure", r"ขั้นตอน|ยื่น|ทำอะไรต่อ|ทำยังไง|ทำอย่างไร"),
    ("amount", r"เท่าไร|กี่บาท|กี่เท่า|สูตร|คำนวณ|คิด"),
    ("eligibility", r"สิทธิ|ได้ไหม|ได้หรือ|เบิกได้"),
    ("definition", r"คืออะไร|หมายถึง|ความหมาย|แปลว่า"),
)
_SUBJECTS = (
    ("third_party", r"เพื่อน|คนรู้จัก|ลูกน้อง|รุ่นน้อง|ญาติ"),
    ("spouse", r"ภรรยา|สามี|คู่สมรส|แฟน"),
    ("parent", r"พ่อ|แม่|บิดา|มารดา"),
    ("child", r"ลูก|บุตร"),
)
# Words that carry no topic: what is left of a pure follow-up after removing them.
_FILLERS = re.compile(
    r"แล้ว|ล่ะ|ละ|ผม|ฉัน|ดิฉัน|หนู|เรา|ของ|ต้อง|บ้าง|ไหม|หรือ|อะไร|ยังไง|อย่างไร|ที่ไหน|ใคร|ขอ|ใช้|"
    r"ได้|มี|ต่อ|ทำ|เตรียม|ไป|จะ|ที่|ๆ| ")
_HYPOTHETICAL = re.compile(r"^(?:สมมติ|สมมุติ)(?:ว่า)?")
# Deliberately broad: wrongly telling a retiree "not our subject" is worse than "no answer yet".
_DOMAIN_CUE = re.compile(
    r"เกษียณ|รีไทร์|ราชการ|บำ|สิทธิ|สวัสดิการ|กบข|กองทุน|ลาออก|เบิก|ระเบียบ|เงิน|กู้|ค้ำ|ออม|ถอน|ยื่น|"
    r"ทายาท|ตกทอด|ทุพพลภาพ|รักษา|พยาบาล|สมาชิก|ครองชีพ|ช ?ค ?บ|เอกสาร|แบบฟอร์ม|เจ้าหน้าที่")


@dataclass(frozen=True)
class Reading:
    text: str
    act: str = "question"
    aspect: str = ""
    topics: tuple[str, ...] = ()
    subject: str = "self"
    hypothetical: bool = False
    contextual: bool = False  # understandable only together with the previous turns
    in_domain: bool = False
    plain: bool = False  # nothing but one topic and what is asked about it


def find_topics(text: str, topics: Sequence[Topic]) -> tuple[str, ...]:
    """Longest keyword first, so a compound term is not also read as its shorter part."""
    found: list[tuple[int, str]] = []
    for keyword, topic_id in sorted(((normalize(k), t.id) for t in topics for k in t.keywords),
                                    key=lambda pair: -len(pair[0])):
        position = text.find(keyword)
        if position >= 0:
            found.append((position, topic_id))
            text = text.replace(keyword, "_" * len(keyword))
    return tuple(dict.fromkeys(topic_id for _, topic_id in sorted(found)))


def _first(rules: tuple, text: str, default: str = "") -> str:
    return next((name for name, pattern in rules if re.search(pattern, text)), default)


def read(message: str, topics: Sequence[Topic]) -> Reading:
    text = normalize(message)
    hypothetical = bool(_HYPOTHETICAL.match(text))
    text = _HYPOTHETICAL.sub("", text).strip()
    found = find_topics(text, topics)
    aspect = _first(_ASPECTS, text)
    subject = _first(_SUBJECTS, text, "self")
    residue = text
    for _, pattern in (*_ASPECTS, *_SUBJECTS):
        residue = re.sub(pattern, "", residue)
    contextual = not found and bool(aspect or subject != "self") and len(_FILLERS.sub("", residue)) <= 2
    for topic in topics:
        for keyword in sorted(map(normalize, topic.keywords), key=len, reverse=True):
            if topic.id in found:
                residue = residue.replace(keyword, "")
    plain = (len(found) == 1 and bool(aspect) and not JOINERS.search(text)
             and len(_FILLERS.sub("", residue)) <= 2)
    return Reading(
        text, _first(_ACTS, text, "question"), aspect, found, subject, hypothetical,
        contextual, bool(found or _DOMAIN_CUE.search(text)), plain)
