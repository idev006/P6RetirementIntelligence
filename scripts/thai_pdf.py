"""Repair Thai text taken from PDFs made with legacy fonts.

Such fonts store positioned copies of vowels and tone marks in the private use area
(U+F700..U+F71A), so extracted text looks as if the marks were missing. The mapping is one
character to one character, so positions in the text do not move.
"""

from __future__ import annotations

_MARKS = {
    0xF700: "ฐ", 0xF70F: "ญ",
    **dict(zip(range(0xF701, 0xF705), "ิีึื")),
    **dict(zip(range(0xF705, 0xF70A), "่้๊๋์")),
    **dict(zip(range(0xF70A, 0xF70F), "่้๊๋์")),
    0xF710: "ั", 0xF711: "ํ", 0xF712: "็",
    **dict(zip(range(0xF713, 0xF718), "่้๊๋์")),
    **dict(zip(range(0xF718, 0xF71B), "ฺุู")),
}


def repair(text: str) -> str:
    return text.translate(_MARKS)
