"""What the staff can learn from what users asked (SU25): unanswered questions, and lessons.

studio.unmet [days=30] [kind=no_faq|unsure]
studio.lessons                        ways of asking users pointed at a FAQ, and possibly wrong answers
studio.lesson key= decision=accept|reject by=
Accepting adds the wording to that FAQ, so the bot knows it next time; it can be deleted again on the
FAQ's own page. Nothing is learnt without a person accepting it.
Nothing that says who asked is read or returned: only the text, how often, and when.
Each group says which existing FAQ is closest, so that staff first look whether to add a way of
asking to it, and only otherwise write a new one. The answer is always the staff's to write.
"""

from __future__ import annotations

from p6ri.application.ports import FaqEditor, QuestionInsight
from p6ri.domain.insight import KINDS, MATCH_AT, group, similarity
from p6ri.domain.lessons import doubtful, lessons
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.publication import STAGES
from p6ri.domain.staff import allowed
from p6ri.domain.thai_text import normalize

DEFAULT_DAYS = 30
MAX_DAYS = 365


class InsightEngine:
    name = "insight"
    commands = ("studio.unmet", "studio.lessons", "studio.lesson")

    def __init__(self, questions: QuestionInsight, editor: FaqEditor) -> None:
        self._questions = questions
        self._editor = editor

    def handle(self, command: Command) -> Reply:
        if command.name == "studio.lessons":
            return self._lessons(command)
        if command.name == "studio.lesson":
            return self._decide(command)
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

    def _open_lessons(self) -> tuple[list[dict], dict[str, dict]]:
        listing = {item["faq_id"]: item for item in self._editor.listing()}
        phrasings = self._editor.phrasings()
        known = {faq_id: {normalize(t) for t in (item["question"], *phrasings.get(faq_id, ()))}
                 for faq_id, item in listing.items()}
        turned_down = self._questions.dismissed()
        found = [{**x, "question": listing[x["faq_id"]]["question"]}
                 for x in lessons(self._questions.rows(), known)
                 if x["faq_id"] in listing and x["key"] not in turned_down]
        return found, listing

    def _lessons(self, command: Command) -> Reply:
        if not allowed(command.role, "unmet"):
            return Reply(Kind.ERROR, "ไม่มีสิทธิ์ดูรายการนี้", "forbidden")
        found, listing = self._open_lessons()
        wrong = [{**x, "question": listing[x["faq_id"]]["question"]}
                 for x in doubtful(self._questions.rows()) if x["faq_id"] in listing]
        return Reply(Kind.INFO, "", "ok", data={"lessons": found, "doubtful": wrong})

    def _decide(self, command: Command) -> Reply:
        if not allowed(command.role, "lesson"):
            return Reply(Kind.ERROR, "ต้องเป็นผู้ตรวจจึงตัดสินบทเรียนได้", "forbidden")
        key, decision, by = (command.payload.get(k, "") for k in ("key", "decision", "by"))
        if decision not in ("accept", "reject") or not by:
            return Reply(Kind.ERROR, "คำสั่งไม่ครบ", "bad_request")
        lesson = next((x for x in self._open_lessons()[0] if x["key"] == key), None)
        if lesson is None:
            return Reply(Kind.ERROR, "ไม่พบรายการนี้ อาจมีคนตัดสินไปแล้ว กรุณาเปิดหน้าใหม่", "unknown")
        if decision == "reject":
            self._questions.dismiss(key, by)
            return Reply(Kind.INFO, "ไม่ใช้ข้อนี้แล้ว", "ok")
        have = self._editor.phrasings().get(lesson["faq_id"], [])
        self._editor.set_phrasings(lesson["faq_id"], (*have, lesson["text"]), by)
        return Reply(Kind.INFO, "บอทจำแล้ว ครั้งหน้าถามแบบนี้จะเจอข้อนี้", "ok")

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
