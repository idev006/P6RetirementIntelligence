"""Readable text of the police welfare manual, whose old font stores Thai signs as private codes.

  police_manual_text.py IN.pdf OUT.txt

The table was inferred by trying every sign and counting dictionary words (2026-12-09), then read
by eye. A code used for two different signs (U+F00F) and rare codes are left as they are, so
that evidence.excerpt() refuses any passage containing them.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from review_packet import clean_pages, find_pdftotext  # noqa: E402
from thai_pdf import repair  # noqa: E402

SIGNS = {
    "่": "",  # mai ek
    "้": "",  # mai tho
    "๊": "",
    "์": "",
    "็": "",
    "ั": "",
    "ิ": "",
    "ี": "",
    "ึ": "",
    "ื": "",
    "": "",  # ornaments and bullets
}
TABLE = str.maketrans({code: sign for sign, codes in SIGNS.items() for code in codes})


def readable(raw: str) -> str:
    return repair(raw).translate(TABLE)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) != 2:
        print(__doc__)
        return 2
    raw = subprocess.run([find_pdftotext(), "-enc", "UTF-8", "-raw", argv[0], "-"],
                         capture_output=True, check=True).stdout.decode("utf-8", "replace")
    text = "\n".join(clean_pages(readable(raw)))
    left = sum("" <= c <= "" for c in text)
    Path(argv[1]).write_text(text, encoding="utf-8")
    print(f"{len(text)} characters, {left} codes left unread, {text.count(chr(0xfffd))} lost glyphs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
