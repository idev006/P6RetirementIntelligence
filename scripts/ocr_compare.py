"""How well did an OCR engine read the pages, measured against a reference transcription.

  ocr_compare.py REFERENCE_DIR OCR_DIR [OCR_DIR ...] [--skip NAME:PAGE-PAGE]

Both sides are folders of .txt files with a "[หน้า N]" mark before each page. For each OCR folder prints the share of
the reference's figures (runs of digits, Thai or Arabic) found on the same page, the share of its years (25xx), and
the share of its characters found in the same order. Pages the reference marks as not transcribed are left out, and
so are pages named with --skip (for example forms that the reference only summarises).
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

PAGE = re.compile(r"^\[หน้า (\d+)\]$", re.MULTILINE)
FIGURE = re.compile(r"[0-9๐-๙]+")
NOT_TRANSCRIBED = "ไม่ถอด)"
ARABIC = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")


def pages(text: str) -> dict[int, str]:
    parts = PAGE.split(text)
    return {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts), 2)}


def figures(text: str) -> Counter:
    """Runs of digits, written the same way whether the page used Thai or Arabic ones."""
    return Counter(run.translate(ARABIC) for run in FIGURE.findall(text))


def years(counted: Counter) -> Counter:
    return Counter({k: v for k, v in counted.items() if len(k) == 4 and k.startswith("25")})


def found(expected: Counter, got: Counter) -> tuple[int, int]:
    """(how many of the expected were read, how many were expected)."""
    return sum((expected & got).values()), sum(expected.values())


def letters(expected: str, got: str) -> tuple[int, int]:
    a, b = "".join(expected.split()), "".join(got.split())
    return sum(m.size for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()), len(a)


def compare(reference: Path, candidate: Path, skip: dict[str, set[int]]) -> dict[str, tuple[int, int]]:
    total = {"figures": [0, 0], "years": [0, 0], "letters": [0, 0]}
    for path in sorted(reference.glob("*.txt")):
        other = pages((candidate / path.name).read_text(encoding="utf-8"))
        left_out = next((numbers for name, numbers in skip.items() if name in path.stem), set())
        for number, expected in pages(path.read_text(encoding="utf-8")).items():
            if number in left_out or expected.endswith(NOT_TRANSCRIBED):
                continue
            got = other.get(number, "")
            wanted, read = figures(expected), figures(got)
            for key, (hit, all_) in (("figures", found(wanted, read)), ("years", found(years(wanted), years(read))),
                                     ("letters", letters(expected, got))):
                total[key][0] += hit
                total[key][1] += all_
    return {key: (hit, all_) for key, (hit, all_) in total.items()}


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    skip: dict[str, set[int]] = {}
    while "--skip" in argv:
        at = argv.index("--skip")
        name, span = argv[at + 1].split(":")
        first, last = span.split("-")
        skip.setdefault(name, set()).update(range(int(first), int(last) + 1))
        argv = argv[:at] + argv[at + 2:]
    if len(argv) < 2:
        print(__doc__)
        return 2
    for folder in argv[1:]:
        result = compare(Path(argv[0]), Path(folder), skip)
        print(Path(folder).name + ": " + ", ".join(
            f"{key} {hit}/{all_} ({100 * hit / max(all_, 1):.1f}%)" for key, (hit, all_) in result.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
