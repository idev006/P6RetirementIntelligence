"""The short conversation behind "will I get a pension?": ask what is missing, decide, answer "what if".

The wording here frames a verdict of fixed rules and quotes the sections behind it. While no expert
has approved those rules, every result says it is a trial.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, replace

from p6ri.domain.dialogue import Reading, stated_membership
from p6ri.domain.eligibility import (Case, Verdict, answered, asks_whether_pension, decide, facts_in, missing,
                                     unsettled, what_if)
from p6ri.domain.messages import Choice, Kind, Reply
from p6ri.domain.session import Session
from p6ri.domain.thai_text import normalize

TRIAL = "⚠️ ผลทดลอง ผู้เชี่ยวชาญยังไม่ได้ตรวจกฎนี้ อย่าใช้ตัดสินใจ"
_NEEDS_A_PERSON = ("กรณีนี้มีเงื่อนไขที่ระบบตัดสินไม่ได้ เช่น เรื่องวินัยหรือคดี หรือรับราชการหลายช่วง{p}\n"
                   "กรุณาสอบถามฝ่ายกำลังพลต้นสังกัดก่อนตัดสินใจ")
_ASK = {
    "reason": "จะออกจากราชการด้วยเหตุใด{p}",
    "years": "มีอายุราชการกี่ปี{p} (พิมพ์ตัวเลข)",
    "age": "ตอนนี้อายุกี่ปี{p} (พิมพ์ตัวเลข)",
}
_REASON_BUTTONS = (
    Choice("ลาออก", "ลาออก"), Choice("เกษียณอายุ 60", "เกษียณ"),
    Choice("ป่วยจนทุพพลภาพ", "ทุพพลภาพ"), Choice("ถูกยุบตำแหน่ง", "ยุบตำแหน่ง"))
_REASON_NAMES = {"resign": "ลาออก", "retire": "เกษียณอายุ", "disability": "ออกเพราะทุพพลภาพ",
                 "abolished": "ออกเพราะยุบตำแหน่งหรือให้ออกโดยไม่มีความผิด", "dismissed": "ถูกไล่ออก"}
_OUTCOMES = {
    "pension": "✅ เข้าเกณฑ์ได้บำนาญ (รายเดือน) หรือจะเลือกรับบำเหน็จแทนก็ได้",
    "gratuity": "❌ ยังไม่เข้าเกณฑ์บำนาญ แต่มีสิทธิได้บำเหน็จ (เงินก้อนครั้งเดียว)",
    "none": "❌ ไม่เข้าเกณฑ์ทั้งบำเหน็จและบำนาญ",
}
_GROUNDS = {"aged": "เหตุสูงอายุ", "disability": "เหตุทุพพลภาพ", "abolished": "เหตุทดแทน"}


def _why(verdict: Verdict, values: Mapping[str, int]) -> str:
    resign_age, long_service = values["resign_age"], values["long_service_years"]
    minimum = values["pension_min_years"]
    if verdict.path == "dismissed":
        return "ผู้ถูกไล่ออกจากราชการไม่มีสิทธิได้รับบำเหน็จบำนาญ"
    if verdict.path == "short":
        return f"อายุราชการยังไม่ครบ {values['gratuity_min_years']} ปี"
    if verdict.path == "long_service":
        return f"มีอายุราชการครบ {long_service} ปีแล้ว ลาออกโดยรับบำนาญได้"
    if verdict.path == "early":
        why = f"ลาออกก่อนอายุ {resign_age} ปี และอายุราชการยังไม่ถึง {long_service} ปี"
        return why if verdict.outcome == "gratuity" else f"{why} ทั้งยังไม่ครบ {minimum} ปีที่จะได้บำเหน็จ"
    return f"เข้า{_GROUNDS[verdict.path]} ซึ่งต้องมีอายุราชการ {minimum} ปีขึ้นไปจึงได้บำนาญ"


class PensionCase:
    def __init__(self, rules: Mapping, approved: bool = False) -> None:
        self._values = rules["values"]
        self._paths = rules["paths"]
        self._sections = rules["sections"]
        self._approved = approved

    def handle(self, question: str, reading: Reading, session: Session) -> tuple[Reply, Session] | None:
        """None when the message is not part of such a conversation."""
        text = normalize(question)
        if reading.subject != "self":
            return None
        stored = dict(session.case)
        waiting = stored.pop("waiting", "")
        case = Case(**stored) if stored or waiting else None  # nothing may be known yet
        member = stated_membership(text) or session.facts.get("gpf_member", "")
        waited = 0
        asked = asks_whether_pension(text)
        said = facts_in(text)
        # With the person's own figures it looks like their case; without them the library may explain the rule.
        if unsettled(text) and (case or (asked and (said.years is not None or said.age is not None))):
            return (Reply(Kind.ABSTAIN, _NEEDS_A_PERSON, "pension_staff",
                          choices=(Choice("ติดต่อเจ้าหน้าที่", "ติดต่อเจ้าหน้าที่"), Choice("เริ่มใหม่", "เริ่มใหม่"))),
                    replace(session, case={}, topic="", last=(), in_scope=True))
        if asked:
            case = said
        elif case and waiting:
            case = answered(case, waiting, reading.text)
        elif case and (changed := what_if(case, reading.text)):
            case, waited = changed
        else:
            return None
        if case is None:
            return None
        facts = {**session.facts, "gpf_member": member} if member else session.facts
        needed = missing(case, self._values)
        state = {k: v for k, v in asdict(case).items() if v not in (None, "", 0) or k == "years" and v == 0}
        session = replace(session, facts=facts, case={**state, "waiting": needed} if needed else state,
                          topic="", last=(), in_scope=True)
        if needed:
            buttons = _REASON_BUTTONS if needed == "reason" else ()
            return Reply(Kind.CLARIFY, _ASK[needed], f"pension_ask:{needed}",
                         choices=buttons or (Choice("เริ่มใหม่", "เริ่มใหม่"),)), session
        verdict = decide(case, self._values)
        return self._result(verdict, member, waited), session

    def _result(self, verdict: Verdict, member: str, waited: int) -> Reply:
        case = verdict.case
        service = "อายุราชการเมื่อเกษียณ" if case.reason == "retire" else "อายุราชการ"
        told = [f"อายุ {case.age} ปี" if case.age is not None else f"อายุไม่ถึง {case.under} ปี" if case.under else "",
                f"{service} {case.years} ปี" if case.years is not None else "",
                _REASON_NAMES[case.reason]]
        lines = [] if self._approved else [TRIAL, ""]
        if waited:
            lines.append(f"ถ้ารออีก {waited} ปี")
        lines += ["กรณี: " + " · ".join(t for t in told if t), "", _OUTCOMES[verdict.outcome],
                  f"เพราะ{_why(verdict, self._values)}"]
        choices = []
        if verdict.wait > 0:
            lines += ["", f"👉 ถ้ารับราชการต่ออีก {verdict.wait} ปีแล้วลาออก จะเข้าเกณฑ์บำนาญ"]
            choices.append(Choice(f"ถ้ารออีก {verdict.wait} ปี", f"ถ้ารออีก {verdict.wait} ปีล่ะ"))
        lines += ["", "อ้างอิง" + ("" if member else " (กรณีเป็นสมาชิก กบข.)")]
        for key in self._paths[verdict.path]["non_member" if member == "no" else "member"]:
            section = self._sections[key]
            lines.append(f"• {section['law']}: \"{section['quote']}\"")
        if not member:
            others = ", ".join(self._sections[k]["law"].split("มาตรา ")[1]
                               for k in self._paths[verdict.path]["non_member"])
            lines.append(f"ถ้าไม่เป็นสมาชิก กบข. ใช้ พ.ร.บ.บำเหน็จบำนาญ 2494 มาตรา {others}")
        lines += ["", "ยังไม่ได้คิดเวลาราชการทวีคูณ ยืนยันสิทธิจริงกับฝ่ายกำลังพลต้นสังกัด"]
        choices += [Choice("ติดต่อเจ้าหน้าที่", "ติดต่อเจ้าหน้าที่"), Choice("เริ่มใหม่", "เริ่มใหม่")]
        return Reply(Kind.INFO, "\n".join(lines), f"pension_verdict:{verdict.outcome}", choices=tuple(choices))
