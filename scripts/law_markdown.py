"""Read a law transcribed into Markdown (data/documents/*-ai-knowledge.md).

Only the transcribed provisions are used: headings "มาตรา N" before the part that repeats the
original wording or gives summaries and rules, which are not the law and are never evidence.
"""

from __future__ import annotations

import re

_SECTION = re.compile(r"^#{3,4} มาตรา (\d+(?: ทวิ)?)\s*$")
_STOP = re.compile(r"^## (?:7|8|9|10)\.")  # original wording, index, synthetic rules
_PAGE = re.compile(r"^> แหล่งอ้างอิง: PDF หน้า ([\d–-]+)")
_THAI = str.maketrans("0123456789", "๐๑๒๓๔๕๖๗๘๙")


def sections(markdown: str) -> dict[str, tuple[str, str]]:
    """number -> (provision text, pages of the source PDF as the file states them)."""
    found: dict[str, list] = {}
    current = None
    for line in markdown.splitlines():
        if _STOP.match(line):
            break
        heading = _SECTION.match(line)
        if heading:
            current = heading[1]
            found[current] = [[], ""]
        elif current and line.startswith("#"):
            current = None
        elif current and (page := _PAGE.match(line)):
            found[current][1] = page[1]
        elif current and not line.startswith(">") and not line.startswith("**"):
            found[current][0].append(line.rstrip())
    return {k: ("\n".join(x for x in lines if x), page) for k, (lines, page) in found.items()}


def as_text(markdown: str) -> str:
    """The provisions in the same shape as text taken from the law PDFs."""
    return "\n".join(f"มาตรา {number.translate(_THAI)} {text}"
                     for number, (text, _) in sections(markdown).items())
