"""What the conversation log teaches: ways of asking that users themselves pointed at a FAQ. Pure rules.

When the bot had to ask "which one do you mean" and the person picked one, that is a candidate lesson:
"this wording means that FAQ". People pick wrong too, so a lesson changes nothing until staff accept it.
A question asked again in other words right after an answer is listed as a possibly wrong answer.
Nothing that says who asked is used.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from p6ri.domain.dialogue import PERSONAL_DATA
from p6ri.domain.insight import GROUP_AT, MAX_TEXT, similarity
from p6ri.domain.thai_text import normalize

ASKED_BACK = ("confirm", "ambiguous", "unsure", "negation")
ANSWERED = ("unverified_preview", "answered")
YES = "ใช่"
MEMBERSHIP = ("เป็น", "ไม่เป็น")  # a follow-up question between picking and the answer
MIN_TEXT = 6
MAX_DOUBTFUL = 30
LEAD_INS = ("คำถามต่อไป", "คำคำถามต่อไป", "สอบถามครับ", "สอบถามค่ะ")


def _is_pick(text: str) -> bool:
    text = text.strip()
    return text == YES or (len(text) == 1 and text.isdigit())


def _is_reply(text: str) -> bool:
    return _is_pick(text) or text.strip() in MEMBERSHIP


def question_of(text: str) -> str:
    """The question in a message: its longest line, without a lead-in such as "next question"."""
    line = max((part.strip() for part in text.splitlines()), key=len, default="")
    for lead in LEAD_INS:
        line = line.removeprefix(lead).strip()
    return line


def key_of(text: str, faq_id: str) -> str:
    return hashlib.sha256(f"{normalize(text)}|{faq_id}".encode()).hexdigest()[:16]


def _conversations(rows: Iterable[tuple]) -> list[list[tuple]]:
    """rows are (day, conversation, text, code, faq_ids) in the order they happened."""
    found: dict[str, list[tuple]] = {}
    for row in rows:
        found.setdefault(row[1], []).append(row)
    return list(found.values())


def _picked(turns: list[tuple]) -> str:
    """The one FAQ the person ended up with after picking; empty when they did not get that far."""
    if not turns or not _is_pick(turns[0][2]):
        return ""
    for _, _, text, code, faq_ids in turns[:3]:
        if not _is_reply(text) or code in ASKED_BACK:
            return ""
        if faq_ids and "," not in faq_ids and not code.startswith("missing"):
            return faq_ids
    return ""


def lessons(rows: Iterable[tuple], known: dict[str, set[str]]) -> list[dict]:
    """New ways of asking, the most often picked first. known: faq id -> the normalised wordings it has."""
    found: dict[str, dict] = {}
    for turns in _conversations(rows):
        for place, (day, _, text, code, _) in enumerate(turns):
            if code not in ASKED_BACK or _is_reply(text):
                continue
            faq_id = _picked(turns[place + 1:])
            asked = question_of(text)
            if (not faq_id or not MIN_TEXT <= len(asked) <= MAX_TEXT or PERSONAL_DATA.search(asked)
                    or normalize(asked) in known.get(faq_id, set())):
                continue
            key = key_of(asked, faq_id)
            lesson = found.setdefault(key, {"key": key, "text": asked, "faq_id": faq_id, "times": 0, "last": day})
            lesson["times"] += 1
            lesson["last"] = max(lesson["last"], day)
    return sorted(sorted(found.values(), key=lambda x: x["last"], reverse=True), key=lambda x: -x["times"])


def doubtful(rows: Iterable[tuple]) -> list[dict]:
    """Answers followed at once by much the same question: the newest first."""
    found = []
    for turns in _conversations(rows):
        for (day, _, text, code, faq_ids), (_, _, again, _, _) in zip(turns, turns[1:]):
            first, second = question_of(text), question_of(again)
            if code in ANSWERED and faq_ids and not _is_reply(second) and similarity(first, second) >= GROUP_AT \
                    and not PERSONAL_DATA.search(first + " " + second):
                found.append({"text": first, "again": second, "faq_id": faq_ids.split(",")[0], "day": day})
    return sorted(found, key=lambda x: x["day"], reverse=True)[:MAX_DOUBTFUL]
