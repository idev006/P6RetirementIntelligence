"""Deterministic reading of a Thai message: dialogue act, aspect, topics and subject.

Rules cover known phrasings only. They route the conversation; they never produce facts.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from p6ri.domain.faq import Topic
from p6ri.domain.thai_text import normalize

# The longest message taken as a question. Long enough for a worried person telling the whole story.
MAX_QUESTION = 1000

# Long digit runs: citizen id, bank account or phone numbers.
PERSONAL_DATA = re.compile(r"(?:\d[ -]?){9,}\d")

# Stored instead of a message that held such data. It still matches PERSONAL_DATA,
# so the user receives the same warning while the data itself is never written down.
REDACTED = "0000000000"

# A personal amount, not a question about the calculation method.
# "How much" of money: a date, an age or a year asked the same way is not an amount.
_HOW_MUCH = r"(?:(?<!วันที่)(?<!วัน)(?<!อายุ)(?<!ปี)(?<!ปีที่)เท่าไร|กี่บาท)"
PERSONAL_AMOUNT = re.compile(
    rf"(?:ผม|ฉัน|หนู|ดิฉัน|กระผม).*{_HOW_MUCH}|{_HOW_MUCH}.*(?:ผม|ฉัน)|คำนวณ.*ให้")

JOINERS = re.compile(r"และ|แล้วก็|พร้อมทั้ง")  # more than one thing is being asked

# "I am (not) a member of the government pension fund", said inside a question. Normalised text.
NOT_A_MEMBER = re.compile(r"(?:ไม่|มิ)(?:ได้)?(?:เป็น|ใช่|เข้า|สมัคร)(?:สมาชิก)?(?:กองทุน)?กบข")
_A_MEMBER = re.compile(r"(?<!ไม่)(?<!ได้)เป็น(?:สมาชิก)?(?:กองทุน)?กบข")
# What comes before shows it is about people in general or a case supposed ...
_ABOUT_OTHERS = re.compile(r"(?:ผู้|คน|ใคร|ที่|กรณี|ถ้า|หาก|สมมติ|ต้อง|จะ|ราชการ)$")
_ASKED = re.compile(r"^(?:ไหม|มั้ย|หรือ|รึ|ใช่ไหม)")  # ... and what follows, that it is a question


def stated_membership(text: str) -> str:
    """"yes" or "no" when the speaker says whether they are a member, "" when they only ask or say nothing."""
    for pattern, answer in ((NOT_A_MEMBER, "no"), (_A_MEMBER, "yes")):
        found = pattern.search(text)
        if found:
            about_self = not _ABOUT_OTHERS.search(text[:found.start()])
            return answer if about_self and not _ASKED.search(text[found.end():]) else ""
    return ""


# "What does my family get?": broad, so no single FAQ answers it; a list to pick from does.
_BROAD = re.compile(r"สวัสดิการ.*(?:อะไร|บ้าง|หรือไม่|ไหม|มั้ย)|(?:สิทธิ|สิทธิประโยชน์)(?:อะไร|ใด)บ้าง|ได้(?:รับ)?อะไรบ้าง")
_NARROW = re.compile(r"รักษา|พยาบาล|หมอ|ค่าเทอม|เล่าเรียน|การศึกษา|ตกทอด|บำนาญ|บำเหน็จ|กบข|สหกรณ์|ฌาปนกิจ|บ้านพัก|เช่า")
_RELATIVES = (("บิดามารดา", re.compile(r"พ่อ|แม่|บิดา|มารดา")),
              ("คู่สมรส", re.compile(r"ภรรยา|สามี|คู่สมรส|เมีย")),
              ("บุตร", re.compile(r"ลูก(?!น้อง|จ้าง|หนี้|ค้า)|บุตร")))


def family_overview(text: str) -> str:
    """Whose benefits are asked about in general: one relative, "ครอบครัว" for several, else empty."""
    plain = normalize(text)
    if not _BROAD.search(plain) or _NARROW.search(plain):
        return ""
    named = [name for name, words in _RELATIVES if words.search(plain)]
    if len(named) == 1 and "ครอบครัว" not in plain:
        return named[0]
    return "ครอบครัว" if named or "ครอบครัว" in plain else ""


# Benefits that the topic menu (which is about pension money) does not list.
OFF_MENU_BENEFIT = re.compile(r"รักษา|พยาบาล|หาหมอ|ค่าหมอ|รพ|โรงบาล|เบิกจ่ายตรง|บัตรทอง|ประกันสังคม|"
                              r"ค่าเล่าเรียน|ค่าเทอม|การศึกษา")

# First match wins, so the order is part of the rule.
_ACTS = (
    ("greeting", r"^(?:สวัสดี|หวัดดี|ดีครับ$|ดีค่ะ$|hello|hi$)"),
    # Closing a subject or asking for the next one. The whole message, so that a real question
    # containing these words is never swallowed.
    ("done", r"^(?:โอเค|ok )?(?:"
             r"(?:ขอ)?(?:ถาม)?(?:คำถาม|ข้อ|เรื่อง)(?:ต่อไป|ถัดไป|อื่น|ใหม่)(?:ได้ไหม|หน่อย|ต่อ)?|"
             r"(?:ขอ)?ถามอย่างอื่น|"
             r"(?:คำถาม|ข้อ|เรื่อง)(?:นี้)?(?:จบ|พอ)(?:แล้ว)?|"
             r"(?:จบ|พอ)(?:คำถาม|ข้อ|เรื่อง)(?:นี้)?(?:แล้ว)?|"
             r"จบ(?:แล้ว)?|พอแล้ว|พอแค่นี้|แค่นี้(?:ก่อน|แหละ|พอ)?|"
             r"ไม่มี(?:คำถาม)?แล้ว|หมดคำถาม(?:แล้ว)?)$"),
    ("thanks", r"^(?:ขอบคุณ|ขอบใจ)"),
    ("help", r"ทำอะไรได้บ้าง|ช่วยอะไรได้|วิธีใช้|^เมนู$|^help$"),
    # Asking for a person or for a number to call. The phone forms are the whole message, so that a question
    # which only mentions a number ("ขอเบอร์ฌาปนกิจ", "เปลี่ยนเบอร์โทรใน...") is still searched.
    ("handoff", r"คุย(?:กับ)?เจ้าหน้าที่|ขอเจ้าหน้าที่|ติดต่อคนจริง|ขอสายเจ้าหน้าที่|^(?:ขอ)?ติดต่อ(?:กับ)?เจ้าหน้าที่$|"
                r"(?:คุย|พูด|ติดต่อ)กับคน(?:จริง)?(?:ได้ไหม|ได้มั้ย|หน่อย|ดีกว่า)?$|"
                r"^(?:ขอ|มี)?(?:ทราบ)?เบอร์(?:โทร(?:ศัพท์)?)?(?:ติดต่อ)?(?:เจ้าหน้าที่|ฝ่ายการเงิน)?"
                r"(?:หน่อย|ด้วย|ได้ไหม|มีไหม|ไหม|เท่าไร|เท่าไหร่|อะไร)?$"),
    ("original", r"ต้นฉบับ|ขอไฟล์|pdf"),
    ("full", r"^(?:ขอ)?(?:ดู|อ่าน)?(?:ตัวบท|ฉบับ|ข้อความ|คำตอบ)เต็ม$|^(?:ดู|อ่าน)เต็มๆ?$"),
    ("quote", r"ข้อความในระเบียบ|ตัวบท|ระเบียบว่า(?:อย่างไร|ยังไง|ไง)"),
    ("source", r"อ้าง(?:อิง)?(?:จาก)?(?:ระเบียบ|กฎหมาย|อะไร)|ระเบียบอะไร|กฎหมายอะไร|ที่มาจากไหน|"
               r"ขอ(?:ดู)?(?:หลักฐาน(?!อะไร)|อ้างอิง)|ดูอ้างอิง"),
    ("plain", r"ง่าย|ภาษาชาวบ้าน|^ไม่เข้าใจ"),
    ("temporal", r"ยังใช้(?:อยู่)?(?:ได้)?ไหม|ยังมีผล|มีผลถึง|มีผลเมื่อ"),
    ("resume", r"กลับ(?:ไป|มา)(?:ที่)?(?:เรื่อง|ข้อ)?(?:แรก|เดิม|ก่อน|เมื่อกี้|ที่แล้ว)"),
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
    ("amount", r"เท่าไร|เท่าไหร่|กี่บาท|กี่เท่า|สูตร|คำนวณ|คิด"),
    ("loan", r"กู้|ค้ำ"),
    ("welfare", r"สวัสดิการ"),
    ("eligibility", r"สิทธิ|ได้ไหม|ได้หรือ|เบิกได้|กี่ปี"),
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
    r"ได้|มี|ต่อ|ทำ|เตรียม|ไป|จะ|ที่|รับราชการ|ถึง|จึง|จ่าย|เอา|เงิน|อีก|โดย|ครับ|ค่ะ|คะ|ๆ| ")
# Politeness carries no meaning: "เป็นครับ" is the same reply as "เป็น".
_POLITE = re.compile(r"(?:\s*(?:ด้วย)?(?:ครับผม|ครับ|ค่ะ|คะ|ค้าบ|คับ|จ้า|จ๊ะ|นะ))+\s*$")
_AGREEING = re.compile(r"^(?:ใช่|ครับ|ค่ะ)[ ,]*(?=เป็น|ไม่)")
# "แล้วของผมเองล่ะ": back to the user's own case.
BACK_TO_SELF = re.compile(r"^(?:แล้ว)?(?:ของ)?(?:ผม|ฉัน|ดิฉัน|หนู|ตัว)เอง(?:ล่ะ|ละ)?$|"
                          r"^(?:แล้ว)?ของ(?:ผม|ฉัน|ดิฉัน|หนู)(?:ล่ะ|ละ)$")
# Words that only announce a topic: "อยากถามเรื่องบำนาญ".
TOPIC_LEAD = re.compile(r"^(?:ขอ|อยาก)?(?:สอบถาม|ถาม|รู้|ทราบ)?(?:เรื่อง|เกี่ยวกับ)")


def plain_reply(message: str) -> str:
    """A short reply without politeness, so that yes, no and numbers are recognised."""
    return _AGREEING.sub("", _POLITE.sub("", normalize(message))).strip()


_HYPOTHETICAL = re.compile(r"^(?:สมมติ|สมมุติ)(?:ว่า)?")
# Deliberately broad: wrongly telling a retiree "not our subject" is worse than "no answer yet".
_DOMAIN_CUE = re.compile(
    r"เกษียณ|รีไทร์|ราชการ|บำ|สิทธิ|สวัสดิการ|กบข|กองทุน|ลาออก|เบิก|ระเบียบ|เงิน|กู้|ค้ำ|ออม|ถอน|ยื่น|"
    r"ทายาท|ตกทอด|ทุพพลภาพ|รักษา|พยาบาล|สมาชิก|ครองชีพ|ช ?ค ?บ|เอกสาร|แบบฟอร์ม|เจ้าหน้าที่|"
    r"เครื่องราช|ฌาปนกิจ|สหกรณ์|บ้านพัก|ทุนการศึกษา|ค่าเล่าเรียน|การศึกษาบุตร|รพ\.?ตำรวจ|โรงพยาบาล|"
    r"ภรรยา|สามี|คู่สมรส|บุตร|ผู้รับบำนาญ|ข้าราชการ|ตำรวจ|ไม่เข้า|แบบ ?5300|ป\.? ?4|บัตรประจำตัว|หนังสือรับรอง")


SHORT_FOLLOW_UP = 24  # a message this short, in the middle of a conversation, may be part of it
_FOLLOW_UP_CUE = re.compile(r"^(?:แล้ว|ถ้า|งั้น|อีก|ต้อง|ใช่|ไม่ใช่|เมื่อไร|กี่|นาน)|(?:ล่ะ|ละ|ไหม|มั้ย|หรือเปล่า|เหรอ|ด้วย)$")


def is_follow_up(text: str) -> bool:
    """Short and shaped like a follow-up ("แล้วถ้า...", "...ล่ะ", "...ไหม"): it continues what was being discussed."""
    return len(text) <= SHORT_FOLLOW_UP and bool(_FOLLOW_UP_CUE.search(_POLITE.sub("", text).strip()))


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


_LEADING_GREETING = re.compile(
    r"^(?:สวัสดี|หวัดดี|hello|hi)(?:\s*(?:ครับผม|ครับ|ค่ะ|คะ|นะคะ|นะครับ|ค้าบ))*[\s,!.]*", re.I)
_MIN_AFTER_GREETING = 8  # what is left must be a real message, otherwise it was only a greeting


def without_greeting(text: str) -> str:
    """A question that opens with a greeting is read as the question, not as a greeting."""
    rest = _LEADING_GREETING.sub("", text, count=1).strip()
    return rest if len(rest) >= _MIN_AFTER_GREETING else text


def read(message: str, topics: Sequence[Topic]) -> Reading:
    text = without_greeting(normalize(message))
    hypothetical = bool(_HYPOTHETICAL.match(text))
    text = _HYPOTHETICAL.sub("", text).strip()
    text = _POLITE.sub("", text).strip() or text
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
