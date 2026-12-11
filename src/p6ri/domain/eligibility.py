"""Whether someone leaving the service gets a pension: reading the facts from Thai, then fixed rules.

No AI and no guessing: a fact that was not said is asked for. The numbers and the sections they come
from are data (config/eligibility_rules.json). All functions take normalised text.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

_ABOUT_PENSION = re.compile(r"บำนาญ|บำเหน็จ|เงินรายเดือน")
_YES_NO = re.compile(r"ไหม|มั้ย|ไม๊|หรือเปล่า|หรือไม่|หรือยัง|รึเปล่า|ได้ป่าว|ได้อะไร")
# Something else is being asked about, even though a pension is mentioned.
_OTHER_MATTER = re.compile(
    r"ตกทอด|ดำรงชีพ|พิเศษ|เท่าไร|กี่บาท|กี่เท่า|กู้|ค้ำ|ภาษี|เบิก|ยื่น|เอกสาร|สวัสดิการ|รักษา|ลดหย่อน|"
    r"ปฏิบัติหน้าที่|ทายาท|ตาย|เสียชีวิต|พร้อมกัน|ควบ|วิธี|คืออะไร|ทวีคูณ|กลับเข้า")
_DO_I_GET = re.compile(r"ได้(?:รับ)?(?:เงิน)?(?:บำนาญ|บำเหน็จ|เงินรายเดือน)(?:ไหม|มั้ย|ไม๊|หรือ|รึ)")
_SELF = re.compile(r"ผม|ฉัน|หนู")

_AGE = re.compile(r"อายุ(?:ตัว|ผม|ฉัน|ได้|ครบ|แล้ว|ตอนนี้)* ?(\d{2})(?!\d)")
_SERVICE = re.compile(
    r"(?:อายุราชการ|อายุงาน|เวลาราชการ|ราชการ|เป็นตำรวจ|ทำงาน)(?:มา|ได้|ครบ|แล้ว|อยู่|ประมาณ|ผม|ตอนนี้)* ?"
    r"(\d{1,2})(?!\d)(?: ?ปี)?(?: ?(\d{1,2}) ?เดือน)?")
_BARE_NUMBER = re.compile(r"^(?:ประมาณ ?)?(\d{1,2})(?: ?ปี)?(?: ?(\d{1,2}) ?เดือน)?(?:แล้ว)?$")
_WAIT = re.compile(r"อีก ?(\d{1,2}) ?ปี")
# "ลาออกก่อนอายุ 50": the age is below this, not equal to it.
_BELOW_AGE = re.compile(r"(?:ก่อน(?:จะ)?(?:ครบ)?(?:อายุ)?|อายุ(?:ผม|ฉัน)?(?:ยัง)?ไม่(?:ถึง|ครบ)) ?(\d{2})(?!\d)(?: ?ปี)?")
# "อีก 2 ปีเกษียณ": the service goes on that much longer before the retirement asked about.
_UNTIL_RETIREMENT = re.compile(r"อีก ?(\d{1,2}) ?ปี(?:ก็|จะ|ผม|ฉัน|ถึง|ข้างหน้า)*เกษียณ|เกษียณ(?:ใน)?อีก ?(\d{1,2}) ?ปี")
# "ยังไม่อยากลาออก" is not a resignation.
_NOT_RESIGNING = re.compile(r"(?:ยัง)?ไม่(?:ได้|อยาก|คิด|ต้องการ|คิดจะ|อยากจะ|จะ)?ลาออก")
# Circumstances these rules do not cover: no verdict may be given, only a person can say.
_UNSETTLED = re.compile(
    r"สอบวินัย|ทางวินัย|กรรมการสอบ|คดี|ปลดออก|พักราชการ|กลับ(?:เข้า)?(?:มา)?(?:รับ)?ราชการ|สองช่วง|หลายช่วง")
_UNITS = {"หนึ่ง": 1, "เอ็ด": 1, "สอง": 2, "สาม": 3, "สี่": 4, "ห้า": 5, "หก": 6, "เจ็ด": 7, "แปด": 8, "เก้า": 9}
_WORD_NUMBER = re.compile(
    r"(?:(?P<tens>ยี่|สาม|สี่|ห้า|หก)?(?P<ten>สิบ)(?P<one>เอ็ด|สอง|สาม|สี่|ห้า|หก|เจ็ด|แปด|เก้า)?"
    r"|(?P<single>หนึ่ง|สอง|สาม|สี่|ห้า|หก|เจ็ด|แปด|เก้า))(?= ?ปี|$)")
# First match wins: "ลาออกก่อนเกษียณ" is a resignation, not a retirement.
_REASONS = (
    ("dismissed", r"ไล่ออก"),
    ("abolished", r"ยุบตำแหน่ง|ยุบหน่วย|เลิกตำแหน่ง|ให้ออกโดยไม่"),
    ("disability", r"ทุพพลภาพ|ป่วย"),
    ("resign", r"ลาออก|ก่อนเกษียณ|ก่อนกำหนด|เออร์ลี่|ออกเอง"),
    ("retire", r"เกษียณ"),
)


@dataclass(frozen=True)
class Case:
    age: int | None = None
    years: int | None = None  # of service
    reason: str = ""
    under: int | None = None  # the age is only known to be below this
    ahead: int = 0  # years still to serve before the retirement asked about


@dataclass(frozen=True)
class Verdict:
    outcome: str  # pension, gratuity or none
    path: str  # which ground applies
    case: Case  # the figures the verdict is about
    wait: int = 0  # more years of service until a resignation would bring a pension


def digits(text: str) -> str:
    """Numbers of years written as words ("ยี่สิบห้าปี") as figures."""
    def figure(found: re.Match) -> str:
        if found["single"]:
            return str(_UNITS[found["single"]])
        tens = 2 if found["tens"] == "ยี่" else _UNITS.get(found["tens"] or "", 1)
        return str(10 * tens + _UNITS.get(found["one"] or "", 0))
    return _WORD_NUMBER.sub(figure, text)


def reason_in(text: str) -> str:
    text = _NOT_RESIGNING.sub("", text)
    return next((name for name, pattern in _REASONS if re.search(pattern, text)), "")


def unsettled(text: str) -> bool:
    return bool(_UNSETTLED.search(text))


def _years(found: re.Match | None) -> int | None:
    if not found:
        return None
    # Half a year or more counts as a year towards the right (GPF Act section 66).
    return int(found[1]) + (1 if int(found[2] or 0) >= 6 else 0)


def facts_in(text: str) -> Case:
    text = digits(text)
    reason = reason_in(text)
    ahead = _UNTIL_RETIREMENT.search(text)
    if ahead:
        text = _UNTIL_RETIREMENT.sub(" ", text)
    below = _BELOW_AGE.search(text)
    rest = _BELOW_AGE.sub(" ", text)
    age = _AGE.search(rest)
    return Case(int(age[1]) if age else None, _years(_SERVICE.search(rest)), reason,
                int(below[1]) if below and not age else None,
                int(ahead[1] or ahead[2]) if ahead and reason == "retire" else 0)


def asks_whether_pension(text: str) -> bool:
    """"Will I get a pension?" about one's own case, not a question about the rules in general."""
    if not (_ABOUT_PENSION.search(text) and _YES_NO.search(text)) or _OTHER_MATTER.search(text):
        return False
    facts = facts_in(text)
    if facts.age is not None or facts.years is not None:
        return True
    return bool(_DO_I_GET.search(text) and (_SELF.search(text) or facts.reason == "resign"))


def answered(case: Case, waiting: str, text: str) -> Case | None:
    """The reply to the one thing that was asked; None when the message is about something else."""
    if _OTHER_MATTER.search(text):
        return None
    text = digits(text)
    said = facts_in(text)
    bare = _BARE_NUMBER.match(text)
    if bare and waiting == "years":
        said = Case(years=_years(bare))
    elif bare and waiting == "age":
        said = Case(age=int(bare[1]))
    if getattr(said, waiting) in (None, ""):
        return None
    return _updated(case, said)


def what_if(case: Case, text: str) -> tuple[Case, int] | None:
    """"What if I wait two more years?" / "what if I retire instead?" -> the new case and the years waited."""
    text = digits(text)
    if _OTHER_MATTER.search(text) or len(text) > 40:
        return None
    waited = _WAIT.search(text)
    if waited:
        n = int(waited[1])
        later = Case(None if case.age is None else case.age + n,
                     None if case.years is None else case.years + n, reason_in(text) or case.reason)
        return later, n
    if not re.match(r"แล้ว|ถ้า|งั้น|หาก", text):
        return None
    changed = _updated(case, facts_in(text))
    return (changed, 0) if changed != case else None


def _updated(case: Case, said: Case) -> Case:
    age = case.age if said.age is None else said.age
    return Case(age, case.years if said.years is None else said.years, said.reason or case.reason,
                None if age is not None else said.under or case.under, said.ahead or case.ahead)


def missing(case: Case, values: Mapping[str, int]) -> str:
    """The next fact needed to decide, or "" when there is enough."""
    if not case.reason:
        return "reason"
    if case.reason == "dismissed":
        return ""
    if case.years is None:
        return "years"
    known_young = case.under is not None and case.under <= values["resign_age"]
    if (case.reason == "resign" and case.years < values["long_service_years"] and case.age is None
            and not known_young):
        return "age"
    return ""


def decide(case: Case, values: Mapping[str, int]) -> Verdict:
    """Only for a case with nothing missing."""
    if case.reason == "dismissed":
        return Verdict("none", "dismissed", case)
    age, years = case.age, case.years
    old_enough = age is not None and age >= values["resign_age"]
    minimum = values["pension_min_years"]
    if case.reason == "retire":
        # The service goes on until then.
        more = case.ahead if age is None else max(values["retire_age"] - age, 0)
        if more:
            years += more
            case = Case(None if age is None else values["retire_age"], years, case.reason)
        path = "aged"
    elif case.reason != "resign":
        path = case.reason
    elif years >= values["long_service_years"]:
        return Verdict("pension", "long_service", case)
    elif old_enough:
        path = "aged"
    else:
        # Either old enough with enough service, or long service, whichever comes first.
        wait = 0 if age is None else min(max(values["resign_age"] - age, minimum - years),
                                         values["long_service_years"] - years)
        return Verdict("gratuity" if years >= minimum else "none", "early", case, wait)
    if years >= minimum:
        return Verdict("pension", path, case)
    if years < values["gratuity_min_years"]:
        return Verdict("none", "short", case)  # under a year: nothing, whatever the ground
    return Verdict("gratuity", path, case, minimum - years if case.reason == "resign" else 0)
