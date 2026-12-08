"""Build data/poc/faq.json by copying whole sections verbatim from a downloaded PDF.

Uses pdftotext -raw: the default mode moves wrapped words and can change the meaning.
Output is unreviewed. A person must compare every section with the original pages.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.domain.faq import (PREVIEW_STATUS, Condition, Evidence, FaqVersion,  # noqa: E402
                             content_hash)

SPEC = ROOT / "docs" / "project" / "poc_faq_spec.json"
OUTPUT = ROOT / "data" / "poc" / "faq.json"
_THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_HEADING = re.compile(r"^มาตรา ([๐-๙]+)(?:/([๐-๙]+))?")
_PAGE_HEADER = re.compile(r"^\d\d/\d\d/\d{4}, \d\d:\d\d")
_PAGE_TAIL = re.compile(r"^(?:about:blank.*|\d+/\d+|\[\d+\](?:\s*\[\d+\])*)$")


def find_pdftotext() -> str:
    found = shutil.which("pdftotext")
    if found:
        return found
    git = shutil.which("git")
    candidate = Path(git).parents[1] / "mingw64" / "bin" / "pdftotext.exe" if git else None
    if candidate and candidate.exists():
        return str(candidate)
    raise SystemExit("pdftotext not found")


def clean_pages(raw: str) -> list[str]:
    """Drop the print header and the footer debris of each page."""
    pages: list[list[str]] = [[]]
    for line in raw.replace("\f", "\n").splitlines():
        line = line.strip()
        if _PAGE_HEADER.match(line):
            pages.append([])
        elif line and line != "สำนักงานคณะกรรมการกฤษฎีกา" and not line.startswith("about:blank"):
            pages[-1].append(line)
    out: list[str] = []
    for page in pages:
        # The tail holds footnote marks and fragments of a few characters.
        while page and (_PAGE_TAIL.match(page[-1]) or all(len(t) <= 4 for t in page[-1].split())):
            page.pop()
        out += page
    return out


def split_sections(lines: list[str]) -> dict[str, str]:
    """Accept a heading only if it follows in sequence, so cross-references are not cuts."""
    sections: dict[str, list[str]] = {}
    major, minor, current = 0, 0, None
    for line in lines:
        match = _HEADING.match(line)
        if match:
            number = int(match[1].translate(_THAI_DIGITS))
            sub = int(match[2].translate(_THAI_DIGITS)) if match[2] else 0
            if (number == major + 1 and not sub) or (number == major and sub == minor + 1):
                major, minor = number, sub
                current = f"{number}/{sub}" if sub else str(number)
                sections[current] = []
        if line.startswith("หมวด "):
            current = None
        if current:
            sections[current].append(line)
    # Footnote marks are editorial annotations, not part of the law.
    return {k: re.sub(r"\[\d+\]", "", "\n".join(v)) for k, v in sections.items()}


def definition(section: str, term: str) -> str:
    match = re.search(rf"^“{re.escape(term)}” หมายความว่า.*?(?=\n“|\Z)", section, re.M | re.S)
    if not match:
        raise SystemExit(f"definition not found: {term}")
    return match[0]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    pdf = ROOT / "data" / "documents" / f"{spec['document_id']}.pdf"
    done = subprocess.run([find_pdftotext(), "-enc", "UTF-8", "-raw", str(pdf), "-"],
                          capture_output=True, check=True)
    sections = split_sections(clean_pages(done.stdout.decode("utf-8")))

    entries = []
    for item in spec["entries"]:
        number, term = item["section"], item.get("term")
        text = definition(sections[number], term) if term else sections[number]
        thai = number.translate(str.maketrans("0123456789", "๐๑๒๓๔๕๖๗๘๙"))
        locator, quote = f"มาตรา {thai}", text.splitlines()[0]
        member = spec["member_condition"]
        conditions = [] if item["faq_id"] in spec["general_ids"] else [member]
        faq = FaqVersion(item["faq_id"], 1, text,
                         (Evidence(spec["document"], locator, quote, False),),
                         PREVIEW_STATUS, date.min, None,
                         tuple(Condition(c["field"], tuple(c["allowed"]), c["question"])
                               for c in conditions))
        entries.append({**{k: item[k] for k in ("faq_id", "question", "aliases")},
                        "locator": locator, "quote": quote, "answer": text,
                        "topic": item["topic"], "aspect": item["aspect"],
                        "conditions": conditions, "content_hash": content_hash(faq)})
        print(f"{item['faq_id']:24} {locator:12} {len(text):5} chars")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps({"document": spec["document"], "topics": spec["topics"],
                                 "entries": entries},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"sections found: {len(sections)}; entries written: {len(entries)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
