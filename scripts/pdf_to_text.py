"""Text of a PDF, written to a file. Runs in the PDF environment (.venv-pdf), isolated: python -I.

  pdf_to_text.py IN.pdf OUT.txt

It only reads the PDF with pdfplumber. Nothing in the file is executed.
"""

import sys

import pdfplumber


def main(source: str, target: str) -> int:
    with pdfplumber.open(source) as pdf:
        text = "\n".join((page.extract_text() or "") for page in pdf.pages)
    with open(target, "w", encoding="utf-8", newline="\n") as out:
        out.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
