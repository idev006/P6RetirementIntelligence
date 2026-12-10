"""Read scanned PDF files with the OpenThai OCR model (iApp, Apache-2.0), page by page, on the CPU.

  .venv-ocr\\Scripts\\python.exe scripts\\openthai_ocr.py OUTPUT_DIR FILE.pdf [FILE.pdf ...] [--dpi 200]

Needs the model in models/openthai-ocr (repository iapp/OpenThai2.2-OCR-Text-20261127) and numpy,
opencv-python-headless, pyclipper, onnxruntime, pillow, pypdfium2. Writes OUTPUT_DIR/<name>.txt with a mark before
each page, in the same layout as ocr_pdf.py. Recognised text can be wrong: a person must compare it with the page.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models" / "openthai-ocr"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    dpi = 200
    if "--dpi" in argv:
        at = argv.index("--dpi")
        dpi = int(argv[at + 1])
        argv = argv[:at] + argv[at + 2:]
    if len(argv) < 2:
        print(__doc__)
        return 2
    if not (MODEL / "rec.onnx").is_file():
        raise SystemExit(f"model not found in {MODEL}")
    import pypdfium2 as pdfium

    sys.path.insert(0, str(MODEL))
    from runtime.line_engine import LineOCR

    reader = LineOCR(MODEL, threads=2)
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    for name in argv[1:]:
        document = pdfium.PdfDocument(name)
        pages, started = [], time.perf_counter()
        for number in range(len(document)):
            image = document[number].render(scale=dpi / 72).to_pil().convert("RGB")
            pages.append(f"[หน้า {number + 1}]\n{reader.read(image)['text'].strip()}")
        (out / (Path(name).stem + ".txt")).write_text("\n\n".join(pages) + "\n", encoding="utf-8")
        each = (time.perf_counter() - started) / max(len(pages), 1)
        print(f"{Path(name).name}: {len(pages)} pages, {each:.1f} s a page", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
