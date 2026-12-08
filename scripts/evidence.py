"""Test drafts copied verbatim from source documents at places an assistant pointed to.

  evidence.py prepare DIR [--priority 1] [--batches 3]
  evidence.py import DIR            reads DIR/result-*.json

The assistant (.claude/agents/document-engineer.md) names where; this program copies the
words. A place that cannot be found exactly is rejected. Drafts are test material: only the
preview bot uses them, and a person must still review and release.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.faq import Condition, Evidence, FaqVersion  # noqa: E402
from p6ri.domain.publication import MACHINE_AUTHOR  # noqa: E402
from review_packet import document_texts  # noqa: E402
from thai_pdf import repair  # noqa: E402

LIMIT = 1800  # a draft longer than this is not an answer to one question
MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")
# Spacing, footnote marks and legacy font glyphs are skipped when locating a place; the
# words copied out are the document's own, with those glyphs repaired.
_IGNORED = re.compile(r"\[\d+\]|[\s\uf000-\uf8ff]+")
# Some files lose the vowel ำ completely; such words cannot be repaired, only retyped.
# Another family of legacy glyphs has no known mapping, so the words cannot be trusted.
_UNKNOWN_GLYPH = re.compile("[\uf000-\uf8ff]")
_LOST_TONE = re.compile("เปน|แลว|ตอง|ไดรับ|ใหแก|ขาราชการ")
_LOST_VOWEL = re.compile("บาเหน|บานาญ|กาหนด|สาหรับ|จานวน|ดาเนิน|คาขอ|ดารง|สานัก")


def _squash(text: str) -> tuple[str, list[int]]:
    """Text without spacing and footnote marks, with the original position of each character."""
    kept, positions, last = [], [], 0
    for gap in [*_IGNORED.finditer(text), None]:
        end = gap.start() if gap else len(text)
        kept.append(text[last:end])
        positions.extend(range(last, end))
        last = gap.end() if gap else end
    return "".join(kept), positions


def excerpt(document: str, start: str, end: str) -> str:
    """The document's own words from `start` to `end`; ValueError if not certain."""
    flat, positions = _squash(document)
    first, last = _squash(start)[0], _squash(end)[0]
    if len(first) < 12 or len(last) < 8:
        raise ValueError("anchor too short")
    if flat.count(first) != 1:
        raise ValueError(f"start found {flat.count(first)} times")
    begin = flat.index(first)
    found = flat.find(last, begin)
    if found < 0:
        raise ValueError("end not found after start")
    text = document[positions[begin]:positions[found + len(last) - 1] + 1]
    text = repair(re.sub(r"\[\d+\]", "", text)).strip()
    text = text.replace("\uf0b7", "").replace("\uf0d8", "")  # bullet signs of symbol fonts
    if _LOST_VOWEL.search(text) or _UNKNOWN_GLYPH.search(text) or _LOST_TONE.search(text):
        raise ValueError("text damaged: vowels or tone marks are missing")
    text = re.sub("\u0e4d([\u0e48-\u0e4b]?)\u0e32", "\\1\u0e33", text)  # split sara am, same look
    if len(text) > 40 and text.count("\u0e33") > text.count("\u0e32"):
        raise ValueError("text damaged: the font of the file turned sara aa into sara am")
    if len(text) > LIMIT:
        raise ValueError(f"excerpt of {len(text)} characters is too long")
    return text


def prepare(folder: Path, priority: int, batches: int) -> None:
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    wanted = [{"faq_id": r["faq_id"], "category": r["category"], "question": r["question"]}
              for r in base.listing() if r["priority"] == priority and r["stage"] == "question"]
    (folder / "documents").mkdir(parents=True, exist_ok=True)
    texts = document_texts(ROOT / "data" / "documents")
    for name, text in texts.items():
        (folder / "documents" / f"{name}.txt").write_text(text, encoding="utf-8")
    index = json.loads((ROOT / "data" / "documents" / "index.json").read_text(encoding="utf-8"))
    (folder / "documents.json").write_text(json.dumps(
        {k: {"title": v["title"], "characters": len(texts.get(k, ""))} for k, v in index.items()},
        ensure_ascii=False, indent=1), encoding="utf-8")
    size = -(-len(wanted) // batches)  # keep categories together: split in order
    for number in range(batches):
        (folder / f"batch-{number + 1}.json").write_text(
            json.dumps(wanted[number * size:(number + 1) * size], ensure_ascii=False, indent=1),
            encoding="utf-8")
    print(f"{len(wanted)} questions in {batches} batches -> {folder}")


def load(folder: Path) -> tuple[dict[str, int], list[str]]:
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    index = json.loads((ROOT / "data" / "documents" / "index.json").read_text(encoding="utf-8"))
    questions = {r["faq_id"]: r for r in base.listing()}
    counts, problems = {"added": 0, "not_found": 0, "rejected": 0, "low_confidence": 0}, []
    base.backup("before-evidence-drafts")
    for result in sorted(folder.glob("result-*.json")):
        for item in json.loads(result.read_text(encoding="utf-8")):
            faq_id = item.get("faq_id", "")
            row = questions.get(faq_id)
            if not row or row["stage"] not in ("question", "no_source", "damaged_source"):
                continue  # unknown, or a person has already worked on it
            if not item.get("found"):
                base.set_backlog_status(faq_id, "no_source")
                counts["not_found"] += 1
                continue
            if item.get("confidence") == "low":  # left for an expert, not tried on users
                counts["low_confidence"] += 1
                continue
            try:
                name = item["document_id"]
                document = (folder / "documents" / f"{Path(name).name}.txt").read_text(encoding="utf-8")
                text = excerpt(document, item["start"], item["end"])
                conditions = (MEMBER,) if item.get("gpf_members_only") else ()
                base.add_version(
                    FaqVersion(faq_id, 1, text,
                               (Evidence(index[name]["title"], str(item["locator"]),
                                         text.splitlines()[0], False),),
                               "draft", date.min, None, conditions),
                    row["question"], MACHINE_AUTHOR)
                counts["added"] += 1
            except (KeyError, OSError, ValueError) as error:
                counts["rejected"] += 1
                problems.append(f"{faq_id}: {error}")
                if "damaged" in str(error):
                    base.set_backlog_status(faq_id, "damaged_source")
    return counts, problems


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) < 2 or argv[0] not in ("prepare", "import"):
        print(__doc__)
        return 2
    folder = Path(argv[1]).resolve()
    if argv[0] == "prepare":
        option = lambda name, default: int(argv[argv.index(name) + 1]) if name in argv else default
        prepare(folder, option("--priority", 1), option("--batches", 3))
    else:
        counts, problems = load(folder)
        print(counts, *problems, sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
