"""Compare ways of reading the downloaded PDFs.

  .venv-pdf/Scripts/python.exe scripts/pdf_compare.py

No tool is trusted by these numbers: they show where text is missing or damaged, and a
person must still compare excerpts with the page images.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ROOT / "data" / "documents"
# Words every Thai legal or welfare document is expected to contain in quantity. Each carries a
# tone mark or vowel that damaged extraction loses.
WORDS = ("ให้", "ได้", "ที่", "ผู้", "ข้า", "เพื่อ", "ตั้ง", "จ่าย")


def pdftotext(path: Path) -> str:
    tool = shutil.which("pdftotext") or str(Path(shutil.which("git")).parents[1] / "mingw64/bin/pdftotext.exe")
    done = subprocess.run([tool, "-enc", "UTF-8", "-raw", str(path), "-"], capture_output=True)
    return done.stdout.decode("utf-8", "replace")


def pdfium(path: Path) -> str:
    import pypdfium2

    document = pypdfium2.PdfDocument(path)
    return "\n".join(page.get_textpage().get_text_range() for page in document)


def plumber(path: Path) -> str:
    import pdfplumber

    with pdfplumber.open(path) as document:
        return "\n".join(page.extract_text() or "" for page in document.pages)


def measure(text: str) -> dict:
    thai = sum("ก" <= c <= "๛" for c in text)
    private = sum(unicodedata.category(c) == "Co" for c in text)  # font glyphs, not Thai
    broken = sum(c in "�\x00" for c in text)
    joined = re.sub(r"\s+", "", text)
    return {"thai": thai, "private": private, "broken": broken,
            "words": sum(joined.count(w) for w in WORDS)}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    readers = {"pdftotext": pdftotext, "pypdfium2": pdfium, "pdfplumber": plumber}
    out = ROOT / "data" / "review" / "pdf"
    print("document | tool | thai characters | private glyphs | broken | expected words")
    for pdf in sorted(DOCUMENTS.glob("*.pdf")):
        for name, read in readers.items():
            try:
                text = read(pdf)
            except Exception as error:  # report, continue with the next tool
                print(f"{pdf.stem} | {name} | failed: {type(error).__name__}")
                continue
            (out / name).mkdir(parents=True, exist_ok=True)
            (out / name / f"{pdf.stem}.txt").write_text(text, encoding="utf-8", errors="replace")
            m = measure(text)
            print(f"{pdf.stem} | {name} | {m['thai']} | {m['private']} | {m['broken']} | {m['words']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
