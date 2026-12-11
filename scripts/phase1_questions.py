"""Phase 1 of docs/knowledge/QUESTION_AUDIT.md (approved by the Owner, 2026-12-12). Safe to run again.

  phase1_questions.py [KNOWLEDGE.db]

1. C01-008 and C01-009 say "for non-members" in their title: tag them so, as a new version with the same text.
2. Suspend one of each pair of copies. Its ways of asking go to the one that stays, so nothing stops being found.
A suspended question is brought back in the studio ("นำกลับมาใช้").
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.domain.faq import Condition  # noqa: E402

NON_MEMBERS = ("C01-008", "C01-009")
ASK = "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)"
# (stays, suspended). For the death allowance the one that stays is open to everybody and states the amount.
COPIES = (("GPF-SAVING-RATE", "C02-015"), ("GPF-MEMBERSHIP-END", "C02-020"), ("C04-019", "GPF-SPECIAL-AID"),
          ("C04-015", "C04-102"), ("C01-025", "C01-102"))
BY = "Claude (Owner อนุมัติ)"


def run(base: KnowledgeBase) -> list[str]:
    done = []
    for faq_id in NON_MEMBERS:
        found = base.detail(faq_id)
        faq = found and found["faq"]
        if faq and not any(c.field == "gpf_member" for c in faq.conditions):
            tagged = replace(faq, conditions=(Condition("gpf_member", ("no",), ASK), *faq.conditions))
            base.add_version(tagged, found["question"], found["author"])
            done.append(f"tagged {faq_id}")
    phrasings = base.phrasings()
    for stays, goes in COPIES:
        found = base.detail(goes)
        if not found or found["stage"] == "held" or not base.detail(stays):
            continue
        base.add_drafted_phrasings([(stays, text) for text in (found["question"], *phrasings.get(goes, []))])
        base.hold(goes, "suspended", f"{BY}: ซ้ำกับ {stays}")
        done.append(f"suspended {goes} (stays: {stays})")
    return done


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "knowledge" / "knowledge.db"
    base = KnowledgeBase(path)
    if len(sys.argv) <= 1:
        base.backup("before-phase1")
    print("\n".join(run(base)) or "nothing to do")
