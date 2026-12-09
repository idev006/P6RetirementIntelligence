"""Questions users asked that the bot could not answer, for the staff who write FAQs (SU25).

studio.unmet [days=30] [kind=no_faq|unsure]
Nothing that says who asked is read or returned: only the text, how often, and when.
Each group says which existing FAQ is closest, so that staff first look whether to add a way of
asking to it, and only otherwise write a new one. The answer is always the staff's to write.
"""

from __future__ import annotations

from p6ri.application.ports import FaqEditor, QuestionInsight
from p6ri.domain.insight import KINDS, MATCH_AT, group, similarity
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.publication import STAGES
from p6ri.domain.staff import allowed

DEFAULT_DAYS = 30
MAX_DAYS = 365


class InsightEngine:
    name = "insight"
    commands = ("studio.unmet",)

    def __init__(self, questions: QuestionInsight, editor: FaqEditor) -> None:
        self._questions = questions
        self._editor = editor

    def handle(self, command: Command) -> Reply:
        if not allowed(command.role, "unmet"):
            return Reply(Kind.ERROR, "ไม่มีสิทธิ์ดูรายการนี้", "forbidden")
        kind = command.payload.get("kind") or "no_faq"
        try:
            days = int(command.payload.get("days") or DEFAULT_DAYS)
        except ValueError:
            days = 0
        if kind not in KINDS or not 1 <= days <= MAX_DAYS:
            return Reply(Kind.ERROR, "เลือกช่วงวันที่ 1–365 และประเภทที่รู้จัก", "bad_request")
        rows = self._questions.unmet(KINDS[kind], days)
        groups = group([(day, text) for day, text in rows])
        known = self._known()
        for found in groups:
            found["match"] = self._closest(found["text"], known)
        return Reply(Kind.INFO, "", "ok", data={"groups": groups, "total": len(rows), "days": days,
                                                 "kind": kind, "stages": STAGES})

    def _known(self) -> list[tuple[str, str]]:
        """(faq id, a way of asking it) for every FAQ in any stage."""
        phrasings = self._editor.phrasings()
        return [(item["faq_id"], text) for item in self._editor.listing()
                for text in (item["question"], *phrasings.get(item["faq_id"], ()))]

    def _closest(self, text: str, known: list[tuple[str, str]]) -> dict | None:
        best = max(((similarity(text, asked), faq_id) for faq_id, asked in known), default=(0.0, ""))
        if best[0] < MATCH_AT:
            return None
        row = next(r for r in self._editor.listing() if r["faq_id"] == best[1])
        return {"faq_id": row["faq_id"], "question": row["question"], "stage": row["stage"],
                "score": round(best[0], 2)}
