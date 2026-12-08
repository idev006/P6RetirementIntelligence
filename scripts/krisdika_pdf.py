"""Text of a consolidated act published by the Office of the Council of State. Run with the PDF
environment:

  .venv-pdf/Scripts/python.exe scripts/krisdika_pdf.py IN.pdf OUT.txt

Writes one paragraph per line, so that an excerpt never stops in the middle of a sentence.
Keeps only the body type: the grey watermark, the small footnote marks glued to section numbers,
the footnotes themselves and the page headers are not the law. Stops at the signature of the
main act: the amending acts printed after it reuse its section numbers.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

BODY_SIZE = 15.5  # body type is 16 pt; footnotes 14 pt, footnote marks 9 to 10.5 pt
INDENT = 130  # the margin is at 90 points; an indented line starts a paragraph or a heading
PAGE_HEADER = re.compile(r"-\s*[๐-๙0-9]+\s*-")
SIGNATURE = "ผู้รับสนองพระบรมราชโองการ"  # the main act ends here
WATERMARK = re.compile("ส\u0e4d?[\u0e33\u0e32]นักงานคณะกรรมการกฤษฎีกา")  # alone on its line


def is_body(item: dict) -> bool:
    if item.get("object_type") != "char":
        return True
    colour = item.get("non_stroking_color") or (0,)
    return item["size"] >= BODY_SIZE and max(colour) < 0.5


def paragraphs(lines: list[tuple[float, str]]) -> list[str]:
    """(left edge, text) of each printed line -> paragraphs up to the signature.

    A wrapped line is joined without a space: Thai is written without spaces between words.
    """
    found: list[str] = []
    for left, text in lines:
        text = text.strip()
        if SIGNATURE in text:
            break
        if not text or PAGE_HEADER.search(text) or WATERMARK.fullmatch(text):
            continue
        if left >= INDENT or not found:
            found.append(text)
        else:
            found[-1] += text
    # the file writes sara am as two signs; joining them looks the same and can be searched
    return [re.sub("\u0e4d([\u0e48-\u0e4b]?)\u0e32", "\\1\u0e33", p) for p in found]


def main(argv: list[str]) -> int:
    import pdfplumber

    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) != 2:
        print(__doc__)
        return 2
    with pdfplumber.open(argv[0]) as pdf:
        # the order of the file keeps vowels and tone marks where they belong
        lines = [(line["x0"], line["text"]) for page in pdf.pages
                 for line in page.filter(is_body).extract_text_lines(use_text_flow=True)]
    found = paragraphs(lines)
    Path(argv[1]).write_text("\n".join(found) + "\n", encoding="utf-8")
    print(f"{len(found)} paragraphs -> {argv[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
