"""UI components: what every UI shows for a gateway result. Each UI only decides how it looks.

Rules that protect the user (labelling unreviewed content, keeping every reference with
its answer) live here once, so no UI can forget them.
"""

from __future__ import annotations

from dataclasses import dataclass

UNVERIFIED = "** ข้อความทดสอบ ยังไม่รับรองโดยผู้เชี่ยวชาญ ห้ามใช้อ้างอิง **"


@dataclass(frozen=True)
class Warning:
    text: str


@dataclass(frozen=True)
class Message:
    """Fixed system text."""

    text: str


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
    if any(a.get("unverified") for a in result["answers"]):
        shown.append(Warning(UNVERIFIED))
    if result["text"]:
        shown.append(Message(result["text"]))
    for answer in result["answers"]:
        if answer["text"]:
            shown.append(Answer(answer["text"]))
        if answer["references"]:
            shown.append(References(tuple(answer["references"])))
    if result.get("choices"):
        shown.append(Choices(tuple((c["label"], c["value"]) for c in result["choices"])))
    return shown


def blocks(result: dict) -> list[str]:
    """The textual components, in order."""
    return [c.text for c in components(result) if not isinstance(c, Choices)]


def choices(result: dict) -> tuple[tuple[str, str], ...]:
    return next((c.items for c in components(result) if isinstance(c, Choices)), ())
