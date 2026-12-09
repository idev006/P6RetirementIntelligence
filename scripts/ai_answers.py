"""AI-drafted answers (D-18): prepare the material, check what comes back, take in only what passes.

  ai_answers.py prepare DIR [--limit N] [--batches K] [--retry] [--only C15,C20]
                                                       questions without an answer + the paragraphs of the
                                                       documents closest to each, for the drafter. Questions
                                                       tried in an earlier round are skipped unless --retry
                                                       (use it after new documents were added)
  ai_answers.py check DIR                              check DIR/result-*.json, change nothing
  ai_answers.py import DIR                             take in what passes as AI drafts (author tag)

The drafter (answer-drafter agent) writes the wording. This program never trusts it: every quote
must be an exact passage of the document, every number in an answer must appear in its quotes,
and an answer must be made of the words of its quotes. What passes is only a draft, tagged as AI's:
a person must rewrite or confirm it and save it before anyone may approve it. Nothing is published.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from faq_from_documents import EXCLUDED  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.application.engines.retrieval import RetrievalEngine  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.faq import Condition, Evidence, FaqVersion, SearchEntry  # noqa: E402
from p6ri.domain.messages import Command  # noqa: E402
from p6ri.domain.publication import AI_DRAFT_AUTHOR  # noqa: E402
from review_packet import document_texts  # noqa: E402

PARAGRAPHS_PER_QUESTION = 6
MIN_PARAGRAPH = 30
MAX_PARAGRAPH = 1500
WINDOW = 900  # characters of consecutive lines offered together, so a passage has its context
MAX_ANSWER = 900
MAX_QUOTE = 700
MIN_SCORE = 0.03  # below this the documents have nothing near the question: not offered (windows score low)
MAX_NOVELTY = 0.55  # share of an answer's word-pieces that appear nowhere in its quotes
MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")
_THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_SPACE = re.compile(r"\s+")


def squash(text: str) -> str:
    """Whitespace-free, Thai digits as Arabic: for comparing, never for storing."""
    return _SPACE.sub("", text).translate(_THAI_DIGITS)


def numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(text.translate(_THAI_DIGITS))}


def pieces(text: str) -> set[str]:
    clean = squash(text)
    return {clean[i:i + 3] for i in range(len(clean) - 2)}


def problems_of(item: dict, texts: dict[str, str]) -> list[str]:
    """Why a result is refused; empty when it may be taken in as a draft."""
    answer, found = (item.get("answer") or "").strip(), []
    quotes = item.get("passages") or []
    if not answer:
        return ["ไม่มีคำตอบ"]
    if len(answer) > MAX_ANSWER:
        found.append(f"คำตอบยาวเกิน {MAX_ANSWER} ตัวอักษร")
    if not quotes:
        return found + ["ไม่มีหลักฐาน"]
    used = ""
    for number, passage in enumerate(quotes, 1):
        document, quote = passage.get("document_id", ""), (passage.get("quote") or "").strip()
        if document not in texts:
            found.append(f"หลักฐานที่ {number}: ไม่รู้จักเอกสาร {document!r}")
        elif not quote or len(quote) > MAX_QUOTE:
            found.append(f"หลักฐานที่ {number}: ข้อความว่างหรือยาวเกิน {MAX_QUOTE} ตัวอักษร")
        elif squash(quote) not in squash(texts[document]):
            found.append(f"หลักฐานที่ {number}: ข้อความไม่ตรงกับเอกสารตัวอักษรต่อตัวอักษร")
        used += quote
    if found:
        return found
    loose = sorted(numbers(answer) - numbers(used))
    if loose:
        found.append("ตัวเลขในคำตอบไม่อยู่ในหลักฐาน: " + ", ".join(loose))
    mine = pieces(answer)
    if mine and len(mine - pieces(used)) / len(mine) > MAX_NOVELTY:
        found.append("คำตอบมีเนื้อหาส่วนใหญ่ที่ไม่มาจากหลักฐาน")
    if re.search(r"https?://|www\.|\b0\d{1,2}-?\d{3}-?\d{4}\b", answer):
        found.append("คำตอบมีลิงก์หรือเบอร์โทร")
    return found


def windows(text: str) -> list[tuple[int, int, str]]:
    """(first line, last line, text): consecutive lines up to WINDOW characters, each overlapping the last by half.

    The documents are wrapped text, so one line is rarely a whole thought."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    starts = [n for n, line in enumerate(lines) if line.startswith("คำถาม:")]
    if len(starts) >= 3:  # a question-and-answer page: one question with its answer is one passage, never cut apart
        found = []
        for first, last in zip(starts, starts[1:] + [len(lines)]):
            chunk = "\n".join(lines[first:last])
            if len(chunk) <= MAX_PARAGRAPH:
                found.append((first, last, chunk))
            else:  # too long for one passage: its lines in windows, each led by the question so it is never lost
                found += [(a, b, lines[first] + "\n" + c) for a, b, c in windows("\n".join(lines[first + 1:last]))]
        return found
    found, start = [], 0
    while start < len(lines):
        end, size = start, 0
        while end < len(lines) and (end == start or size + len(lines[end]) <= WINDOW):
            size += len(lines[end]) + 1
            end += 1
        chunk = "\n".join(lines[start:end])[:MAX_PARAGRAPH]
        if len(chunk) >= MIN_PARAGRAPH:
            found.append((start, end, chunk))
        start = end if end - start == 1 else start + max(1, (end - start) // 2)
    return found


OUT_OF_SCOPE = ("C21-",)  # procurement (e-GP) and other questions that are not about retirement


def tried_before(folder: Path) -> set[str]:
    """Questions the drafter already looked at in an earlier round (answered or not), so that a round does not repeat them."""
    done: set[str] = set()
    for file in (ROOT / "data" / "ai_drafts").glob("*/result-*.json"):
        if file.parent.resolve() != folder.resolve():
            done |= {item.get("faq_id", "") for item in json.loads(file.read_text(encoding="utf-8"))}
    return done


def candidates(base: KnowledgeBase, limit: int, skip: set[str] = frozenset(), only: tuple[str, ...] = ()) -> list[dict]:
    """Questions with no answer yet, the pilot pack's first, then the most important."""
    pilot = [line.split("|")[0].strip() for line in
             (ROOT / "docs/knowledge/pilot50.txt").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("#")]
    open_items = {r["faq_id"]: r for r in base.listing()
                  if r["stage"] == "question" and r["faq_id"] not in skip and not r["faq_id"].startswith(OUT_OF_SCOPE)
                  and (not only or r["faq_id"].startswith(only))}
    order = [c for c in pilot if c in open_items]
    order += sorted((c for c in open_items if c not in order), key=lambda c: (open_items[c]["priority"], c))
    phrasings = base.phrasings()
    return [{"faq_id": c, "question": open_items[c]["question"], "phrasings": phrasings.get(c, [])[:4]}
            for c in order[:limit]]


def prepare(folder: Path, limit: int, batches: int, retry: bool = False, only: tuple[str, ...] = ()) -> int:
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    titles = dict(base.documents())
    texts = {k: v for k, v in document_texts(ROOT / "data/documents").items() if k not in EXCLUDED and v}
    entries, where = [], {}
    for document, text in texts.items():
        for first, last, chunk in windows(text):
            key = f"{document}#{first}"
            where[key] = (document, chunk, first, last)
            entries.append(SearchEntry(key, chunk, ()))
    engine = RetrievalEngine(type("Catalog", (), {"entries": lambda self: entries})(), limit=PARAGRAPHS_PER_QUESTION * 3)
    chosen, skipped = [], []
    for item in candidates(base, limit, set() if retry else tried_before(folder), only):
        found = engine.handle(Command("retrieval.search", {"q": " ".join([item["question"], *item["phrasings"]])})).candidates
        if not found or found[0].score < MIN_SCORE:
            skipped.append(item["faq_id"])
            continue
        taken: list[tuple[str, int, int]] = []
        item["paragraphs"] = []
        for c in found:  # the best windows that do not repeat each other's lines
            document, chunk, first, last = where[c.faq_id]
            if len(taken) < PARAGRAPHS_PER_QUESTION and not any(
                    d == document and first < b and a < last for d, a, b in taken):
                taken.append((document, first, last))
                item["paragraphs"].append({"document_id": document, "title": titles.get(document, ""), "text": chunk})
        chosen.append(item)
    folder.mkdir(parents=True, exist_ok=True)
    size = -(-len(chosen) // batches) if chosen else 0
    for number in range(batches):
        part = chosen[number * size:(number + 1) * size]
        if part:
            (folder / f"batch-{number + 1}.json").write_text(json.dumps(part, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"เตรียม {len(chosen)} ข้อ ใน {min(batches, -(-len(chosen) // max(size, 1)))} ไฟล์ที่ {folder}"
          f"\nข้ามเพราะไม่มีเอกสารใกล้เคียง: {len(skipped)} ข้อ {skipped[:10]}")
    return 0


def read_results(folder: Path) -> list[dict]:
    items = []
    for file in sorted(folder.glob("result-*.json")):
        items += json.loads(file.read_text(encoding="utf-8"))
    return items


def check(folder: Path, apply: bool, base: KnowledgeBase | None = None, texts: dict[str, str] | None = None) -> int:
    base = base or KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    titles = dict(base.documents())
    texts = texts if texts is not None else {k: v for k, v in document_texts(ROOT / "data/documents").items()
                                              if k not in EXCLUDED and v}
    questions = {r["faq_id"]: r["question"] for r in base.listing() if r["stage"] == "question"}
    taken, refused, absent, flagged = [], {}, [], []
    for item in read_results(folder):
        code = item.get("faq_id", "")
        if code not in questions:
            refused[code] = ["ไม่ใช่ข้อที่ยังไม่มีคำตอบ (อาจมีคนเขียนไปแล้ว)"]
        elif not item.get("found"):
            absent.append(code)
        elif problems := problems_of(item, texts):
            refused[code] = problems
        else:
            taken.append(item)
            if item.get("flag"):
                flagged.append(code)
    if apply:
        for item in taken:
            evidence = tuple(Evidence(titles[p["document_id"]], p.get("locator", "").strip(), p["quote"].strip(), False)
                             for p in item["passages"])
            faq = FaqVersion(item["faq_id"], 0, item["answer"].strip(), evidence, "draft", date.min, None,
                             (MEMBER,) if item.get("gpf_members_only") else ())
            base.add_version(faq, questions[item["faq_id"]], AI_DRAFT_AUTHOR)
    print(f"{'นำเข้าเป็นร่าง AI' if apply else 'ผ่านการตรวจ'} {len(taken)} ข้อ (มีข้อสังเกตจาก AI {len(flagged)}) · "
          f"AI ตอบว่าไม่พบหลักฐาน {len(absent)} · โปรแกรมปฏิเสธ {len(refused)}")
    for code, why in sorted(refused.items()):
        print(f"  ✗ {code}: {'; '.join(why)}")
    return 0


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    command, rest = (argv[0] if argv else ""), argv[1:]
    if command == "prepare" and rest:
        limit = int(rest[rest.index("--limit") + 1]) if "--limit" in rest else 30
        batches = int(rest[rest.index("--batches") + 1]) if "--batches" in rest else 3
        only = tuple(rest[rest.index("--only") + 1].split(",")) if "--only" in rest[:-1] else ()
        return prepare(Path(rest[0]), limit, batches, "--retry" in rest, only)
    if command in ("check", "import") and rest:
        return check(Path(rest[0]), command == "import")
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
