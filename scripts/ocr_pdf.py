"""Read scanned PDF files with Tesseract, page by page.

  .venv-pdf\\Scripts\\python.exe scripts\\ocr_pdf.py OUTPUT_DIR FILE.pdf [FILE.pdf ...]

Needs Tesseract and models/tessdata (tha, eng). For each file writes OUTPUT_DIR/<name>.txt with a mark before
each page, and prints how sure Tesseract was (average over words) so that poor pages can be checked by eye.
Recognised text can be wrong, above all in figures: a person must compare it with the page before relying on it.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[1]
DPI = 300
UNSURE = 70  # a page whose average is below this is listed


def find_tesseract() -> str:
    found = shutil.which("tesseract") or r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if not Path(found).is_file():
        raise SystemExit("tesseract not found")
    return found


def read_page(tool: str, image: Path) -> tuple[str, float]:
    base = image.with_suffix("")
    subprocess.run([tool, str(image), str(base), "-l", "tha+eng", "--tessdata-dir", str(ROOT / "models" / "tessdata"),
                    "-c", "tessedit_create_txt=1", "-c", "tessedit_create_tsv=1"], check=True, capture_output=True)
    text = base.with_suffix(".txt").read_text(encoding="utf-8")
    sure = []
    for row in base.with_suffix(".tsv").read_text(encoding="utf-8").splitlines()[1:]:
        cells = row.split("\t")
        if len(cells) >= 12 and cells[11].strip() and float(cells[10]) >= 0:
            sure.append(float(cells[10]))
    return text, sum(sure) / len(sure) if sure else 0.0


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) < 2:
        print(__doc__)
        return 2
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    tool = find_tesseract()
    for name in argv[1:]:
        document = pdfium.PdfDocument(name)
        pages, scores = [], []
        with tempfile.TemporaryDirectory() as folder:
            for number in range(len(document)):
                image = Path(folder) / f"p{number}.png"
                document[number].render(scale=DPI / 72, grayscale=True).to_pil().save(image)
                text, score = read_page(tool, image)
                pages.append(f"[หน้า {number + 1}]\n{text.strip()}")
                scores.append(score)
                image.unlink()
        (out / (Path(name).stem + ".txt")).write_text("\n\n".join(pages) + "\n", encoding="utf-8")
        poor = [i + 1 for i, s in enumerate(scores) if s < UNSURE]
        print(f"{Path(name).name}: {len(pages)} pages, average certainty {sum(scores) / len(scores):.0f}%, "
              f"unsure pages: {poor or 'none'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
