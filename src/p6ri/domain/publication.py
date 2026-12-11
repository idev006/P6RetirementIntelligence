"""What a FAQ version needs before it may be published (blueprint §7)."""

from __future__ import annotations

from dataclasses import dataclass

from p6ri.domain.faq import FaqVersion

STATUSES = ("question", "draft", "poc_draft", "published", "withdrawn", "suspended", "disputed")


# Authors that are programs: their drafts are test material until a person works on them.
MACHINE_AUTHOR = "AI-คัดตัวบท"
AI_DRAFT_AUTHOR = "AI-ร่างคำตอบ (Fable 5.2)"  # wrote the wording itself (D-18): a person must rewrite and save
# Brought in from an AI outside the project, whose quotes nobody has checked: not even test mode shows it.
EXTERNAL_AI_AUTHOR = "AI ภายนอก (ยังไม่ตรวจ)"
HIDDEN_AUTHORS = (EXTERNAL_AI_AUTHOR,)
MACHINE_AUTHORS = ("", MACHINE_AUTHOR, AI_DRAFT_AUTHOR, EXTERNAL_AI_AUTHOR)

STAGES = {  # code: what an owner reads
    "question": "1 คำถาม ยังไม่มีหลักฐาน",
    "no_source": "1 ไม่พบเอกสารต้นทาง ต้องขอเอกสาร",
    "damaged_source": "1 พบเอกสาร แต่ข้อความเสียหาย ต้องคัดจากหน้าจริง",
    "test_draft": "2 ร่างทดสอบจากตัวบท ยังไม่ตรวจ",
    "ai_draft": "2 ร่างคำตอบโดย AI ยังไม่มีคนตรวจ",
    "external_draft": "2 ร่างจาก AI ภายนอก ซ่อนจากผู้ใช้ รอเจ้าหน้าที่ตรวจ",
    "returned": "3 ผู้ตรวจตีกลับ",
    "expert_draft": "3 ผู้เชี่ยวชาญร่างแล้ว รอตรวจ",
    "reviewed": "4 ตรวจผ่าน รอเผยแพร่",
    "published": "5 เผยแพร่แล้ว",
    "held": "พักใช้",
    "withdrawn": "ถอนแล้ว",
}


def stage(*, has_version: bool, author: str = "", decision: str = "", released: bool = False,
          released_before: bool = False, held: bool = False, backlog_status: str = "open") -> str:
    """Where one FAQ is in its life, from what is recorded about it."""
    if held:
        return "held"
    if released:
        return "published"
    if released_before:
        return "withdrawn"
    if not has_version:
        return backlog_status if backlog_status in ("no_source", "damaged_source") else "question"
    if decision == "approve":
        return "reviewed"
    if decision == "return":
        return "returned"
    if author == AI_DRAFT_AUTHOR:
        return "ai_draft"
    if author in HIDDEN_AUTHORS:
        return "external_draft"
    return "test_draft" if author in MACHINE_AUTHORS else "expert_draft"


@dataclass(frozen=True)
class Authorship:
    author: str = ""
    reviewer: str = ""


def publication_problems(faq: FaqVersion, who: Authorship) -> list[str]:
    problems = []
    if not faq.answer.strip():
        problems.append("no answer")
    if not faq.evidence:
        problems.append("no evidence")
    elif not all(e.document and e.locator and e.quote for e in faq.evidence):
        problems.append("evidence needs document, locator and exact quote")
    elif not all(e.verified for e in faq.evidence):
        problems.append("evidence not verified by a person")
    if not who.author or not who.reviewer:
        problems.append("author and reviewer are required")
    elif who.author.strip().casefold() == who.reviewer.strip().casefold():
        problems.append("the reviewer must be a different person")
    return problems
