"""UI components: what every UI shows for a gateway result. Each UI only decides how it looks.

Rules that protect the user (labelling unreviewed content, keeping every reference with
its answer) live here once, so no UI can forget them.
"""

from __future__ import annotations

from dataclasses import dataclass

UNVERIFIED = "** ข้อความทดสอบ ยังไม่รับรองโดยผู้เชี่ยวชาญ ห้ามใช้อ้างอิง **"
UNVERIFIED_SPOKEN = "ข้อความทดสอบ ยังไม่รับรองโดยผู้เชี่ยวชาญ"


@dataclass(frozen=True)
class Warning:
    text: str


@dataclass(frozen=True)
class Message:
    """Fixed system text."""

    text: str


@dataclass(frozen=True)
class Notice(Message):
    """What the user must know about their data, shown once per conversation."""


@dataclass(frozen=True)
class Related(Message):
    """Other questions worth asking; named in the text because buttons show on phones only."""


@dataclass(frozen=True)
class Answer:
    """Approved text, shown exactly and never shortened."""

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


def components(result: dict) -> list[Component]:
    shown: list[Component] = []
    if result.get("data", {}).get("notice"):
        shown.append(Notice(result["data"]["notice"]))
    if any(a.get("unverified") for a in result["answers"]):
        shown.append(Warning(UNVERIFIED))
    if result["text"]:
        shown.append(Message(result["text"]))
    if result.get("data", {}).get("why"):
        shown.append(Message(result["data"]["why"]))
    for answer in result["answers"]:
        if answer["text"]:
            shown.append(Answer(answer["text"]))
        if answer["references"]:
            shown.append(References(tuple(answer["references"])))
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


def listening_text(result: dict) -> str:
    """What the audio of this reply must say; empty when the reply has none.

    An answer is only ever heard through the expert's spoken version, never read from the
    full text. Without an answer, the system's own message may be heard.
    """
    if result.get("data", {}).get("muted"):
        return ""
    answers = result["answers"]
    if not answers:
        return result["text"]
    if len(answers) == 1 and answers[0].get("spoken") and answers[0]["text"]:
        return spoken_of(answers[0]["spoken"], bool(answers[0].get("unverified")))
    return ""


def blocks(result: dict) -> list[str]:
    """The textual components, in order."""
    return [c.text for c in components(result) if not isinstance(c, Choices)]


def choices(result: dict) -> tuple[tuple[str, str], ...]:
    return next((c.items for c in components(result) if isinstance(c, Choices)), ())
