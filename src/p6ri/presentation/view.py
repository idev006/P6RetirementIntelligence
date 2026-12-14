"""UI components: what every UI shows for a gateway result. Each UI only decides how it looks.

Rules that protect the user (labelling unreviewed content, keeping every reference with
its answer) live here once, so no UI can forget them.
"""

from __future__ import annotations

from dataclasses import dataclass

UNVERIFIED = "** ข้อความทดสอบ ยังไม่รับรองโดยผู้เชี่ยวชาญ ห้ามใช้อ้างอิง **"
UNVERIFIED_SPOKEN = "ข้อความทดสอบ ยังไม่รับรองโดยผู้เชี่ยวชาญ"
KEY_LEAD = "คำตอบ (คัดบางส่วนจากตัวบท)"
KEY_TAIL = "อ่านเงื่อนไขทั้งหมด: กด หรือพิมพ์ ดูตัวบทเต็ม"


@dataclass(frozen=True)
class Warning:
    text: str


@dataclass(frozen=True)
class Message:
    """Fixed system text."""

    text: str


@dataclass(frozen=True)
class Related(Message):
    """Other questions worth asking; named in the text because buttons show on phones only."""


@dataclass(frozen=True)
class Answer:
    """Approved text, shown exactly. Where the version names the sentences that answer, those
    come first and the whole text is one tap away."""

    text: str


@dataclass(frozen=True)
class References:
    """Evidence of the answer shown just before."""

    items: tuple[str, ...]

    @property
    def text(self) -> str:
        return "\n".join(f"อ้างอิง {i}: {ref}" for i, ref in enumerate(self.items, 1))


@dataclass(frozen=True)
class Choices:
    """Shortcuts for what the user could also type: (label, value to send)."""

    items: tuple[tuple[str, str], ...]


Component = Warning | Message | Answer | References | Choices


def shown_text(answer: dict, full: bool) -> str:
    """The part of an answer this reply shows."""
    return answer["text"] if full or not answer.get("key") or not answer["text"] else answer["key"]


def _squeezed(text: str) -> str:
    return "".join(text.split())


def reference_under(reference: str, shown: str) -> str:
    """A quote the answer above already shows word for word is not printed again; document and place stay."""
    parts = reference.split(" | ", 2)
    quote = _squeezed(parts[-1]) if len(parts) == 3 else ""
    return " | ".join(parts[:2]) if quote and quote in _squeezed(shown) else reference


def components(result: dict) -> list[Component]:
    shown: list[Component] = []
    if any(a.get("unverified") for a in result["answers"]):
        shown.append(Warning(UNVERIFIED))
    if result["text"]:
        shown.append(Message(result["text"]))
    if result.get("data", {}).get("why"):
        shown.append(Message(result["data"]["why"]))
    full = bool(result.get("data", {}).get("full"))
    for answer in result["answers"]:
        text = ""
        if answer["text"]:
            text = shown_text(answer, full)
            if text != answer["text"]:
                shown += [Message(KEY_LEAD), Answer(text), Message(KEY_TAIL)]
            else:
                shown.append(Answer(text))
        if answer["references"]:
            shown.append(References(tuple(reference_under(r, text) for r in answer["references"])))
    suggested = [c for c in result.get("choices", ()) if c["label"].startswith("ถามต่อ")]
    if suggested:
        names = "\n".join(f"{i}) {c['value']}" for i, c in enumerate(suggested, 1))
        shown.append(Related(f"คำถามที่เกี่ยวข้อง\n{names}"))
    if result.get("choices"):
        shown.append(Choices(tuple((c["label"], c["value"]) for c in result["choices"])))
    return shown


def spoken_of(text: str, unverified: bool) -> str:
    """The warning is heard too, not only read."""
    return f"{UNVERIFIED_SPOKEN} {text}" if unverified else text


DRAFT_LIMIT = 600  # characters; longer unverified excerpts are only read on screen


def draft_reading(text: str) -> str:
    """Speech for an unverified test draft without a spoken version; empty when too long."""
    return spoken_of(text, True) if text and len(text) <= DRAFT_LIMIT else ""


def is_test_draft(result: dict) -> bool:
    """The audio would read an excerpt nobody has reviewed; the administrator must allow that."""
    answers = result["answers"]
    return len(answers) == 1 and not answers[0].get("spoken") and bool(answers[0].get("unverified"))


def is_released(result: dict) -> bool:
    """The reply carries an answer that was reviewed and published."""
    return any(not a.get("unverified") and a["text"] for a in result["answers"])


def listening_text(result: dict) -> str:
    """What the audio of this reply must say; empty when the reply has none.

    A released answer is only ever heard through the expert's spoken version, never read from
    the full text. A short unverified test draft may be read, warning first. Without an answer,
    the system's own message may be heard.
    """
    if result.get("data", {}).get("muted"):
        return ""
    answers = result["answers"]
    if not answers:
        return result["text"]
    if len(answers) == 1 and answers[0].get("spoken") and answers[0]["text"]:
        return spoken_of(answers[0]["spoken"], bool(answers[0].get("unverified")))
    if is_test_draft(result):
        full = bool(result.get("data", {}).get("full"))
        return draft_reading(shown_text(answers[0], full))
    return ""


def blocks(result: dict) -> list[str]:
    """The textual components, in order."""
    return [c.text for c in components(result) if not isinstance(c, Choices)]


def choices(result: dict) -> tuple[tuple[str, str], ...]:
    return next((c.items for c in components(result) if isinstance(c, Choices)), ())
