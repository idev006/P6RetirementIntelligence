"""Add text files as reference documents, the same way the studio's "เอกสาร" page does (same checks, same storage).

  add_document_files.py FILE.txt [FILE.txt ...] --issuer NAME [--title-prefix TEXT] [--by NAME] [--dry-run]

Each document starts UNCERTIFIED: the head reviewer must certify it before an answer citing it can be published.
A file whose text or title is already kept is reported and skipped.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.document_files import DocumentFiles  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain import documents as rules  # noqa: E402

LABELS = {"faq-pension": "บำเหน็จบำนาญ", "faq-welfare": "สวัสดิการรักษาพยาบาล", "faq-tuition": "เงินช่วยการศึกษาบุตร",
          "faq-rental": "ค่าเช่าบ้าน", "faq-egp": "จัดซื้อจัดจ้าง e-GP", "faq-general": "อื่นๆ"}


def add(paths: list[Path], base: KnowledgeBase, files: DocumentFiles, issuer: str, prefix: str, by: str, dry: bool = False,
        labels: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """Returns (result, title) for each file; result is added / duplicate / refused: why.

    The title is the prefix and the label of the file's name (labels, by default the CGD FAQ labels)."""
    labels = LABELS if labels is None else labels
    out = []
    known = base.document_list()
    for path in paths:
        text = rules.clean(path.read_text(encoding="utf-8"))
        title = f"{prefix} {labels.get(path.stem, path.stem)}".strip()
        if problems := rules.problems(title, text):
            out.append(("refused: " + " / ".join(problems), title))
        elif any(d["title"].casefold() == title.casefold() or d["id"] == rules.document_id(text) for d in known):
            out.append(("duplicate", title))
        else:
            if not dry:
                document_id = rules.document_id(text)
                base.add_document(document_id, title, rules.sha256(text), files.save(document_id, text), issuer=issuer, actor=by)
                known = base.document_list()
            out.append(("added", title))
    return out


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    flags = {"--issuer", "--title-prefix", "--by"}
    value = lambda name, default="": argv[argv.index(name) + 1] if name in argv else default  # noqa: E731
    paths = [Path(a) for i, a in enumerate(argv) if a.endswith(".txt") and (i == 0 or argv[i - 1] not in flags)]
    if not paths or not value("--issuer"):
        print(__doc__)
        return 2
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    dry = "--dry-run" in argv
    if not dry:
        print("สำรองฐานความรู้:", base.backup("before-add-documents"))
    for result, title in add(paths, base, DocumentFiles(ROOT / "data" / "documents"), value("--issuer"),
                             value("--title-prefix"), value("--by", "นำเข้าจากสคริปต์"), dry):
        print(f"{result:10} {title}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
