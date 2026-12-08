"""FAQ proposed from the documents themselves, with one or several verbatim passages.

  faq_from_documents.py prepare DIR       documents and existing questions for the assistant
  faq_from_documents.py import DIR        reads DIR/proposal-*.json

The assistant proposes the question, search words, places and related questions. This program
copies the passages; it writes no sentence of its own beyond the label naming each source.
Test drafts only: a person must still review and release.
"""

from __future__ import annotations

import csv
import difflib
import json
import re
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from evidence import MEMBER, excerpt  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.faq import Evidence, FaqVersion, SearchEntry  # noqa: E402
from p6ri.domain.publication import MACHINE_AUTHOR  # noqa: E402
from review_packet import document_texts  # noqa: E402

TOTAL_LIMIT = 3500  # all passages together still fit a chat reply
SAME = 0.82  # questions at least this alike are the same question
# Old copies and files with damaged text are not offered to the assistant.
EXCLUDED = ("gpf-act-2539-coj", "cgd-epension-manual", "medical-manual-cgd", "medical-decree-2553",
            "living-lumpsum-attachment-scan", "cola-decree-no17-2567",
            "living-lumpsum-regulation-2562", "living-lumpsum-regulation-gpf-2562")
_FILLER = re.compile(r"หรือไม่|ได้ไหม|ได้หรือเปล่า|อย่างไร|ยังไง|คืออะไร|บ้าง|[\s?.]")


def likeness(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _FILLER.sub("", a), _FILLER.sub("", b)).ratio()


def short_title(title: str) -> str:
    return re.sub(r"\s*\(.*\)\s*$", "", title)


def answer_of(passages: list[tuple[str, str, str]]) -> str:
    """(title, locator, text). Several passages are labelled so that sources never blur."""
    if len(passages) == 1:
        return passages[0][2]
    return "\n\n".join(f"[{short_title(t)} {loc}]\n{text}" for t, loc, text in passages)


def proposals_of(data) -> list[dict]:
    """A list, or an object keyed by proposal key; both spellings of the field names."""
    items = [dict(v, key=k) for k, v in data.items()] if isinstance(data, dict) else data
    return [dict(i, key=i.get("key", ""), passages=i.get("passages") or i.get("evidence") or [],
                 related=i.get("related") or i.get("related_faq") or []) for i in items]


def prepare(folder: Path) -> None:
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    rows = base.listing()
    index = json.loads((ROOT / "data/documents/index.json").read_text(encoding="utf-8"))
    (folder / "documents").mkdir(parents=True, exist_ok=True)
    texts = {k: v for k, v in document_texts(ROOT / "data/documents").items()
             if k not in EXCLUDED and v}
    for name, text in texts.items():
        (folder / "documents" / f"{name}.txt").write_text(text, encoding="utf-8")
    write = lambda name, data: (folder / name).write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    write("documents.json", {k: index[k]["title"] for k in texts if k in index})
    write("answered.json", {r["faq_id"]: r["question"] for r in rows if r["version"]})
    write("open_questions.json", {r["faq_id"]: r["question"] for r in rows if not r["version"]})
    write("categories.json", dict(sorted({(r["faq_id"][:3], r["category"]) for r in rows
                                          if r["faq_id"].startswith("C")})))
    print(f"{len(texts)} documents -> {folder}")


def load(folder: Path) -> tuple[dict[str, int], list[str]]:
    """Counts and the reasons for what was not imported."""
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    index = json.loads((ROOT / "data/documents/index.json").read_text(encoding="utf-8"))
    rows = {r["faq_id"]: r for r in base.listing()}
    categories = json.loads((folder / "categories.json").read_text(encoding="utf-8"))
    counts = {"filled_open": 0, "new": 0, "duplicate": 0, "rejected": 0, "unsure": 0,
              "multi_source": 0, "links": 0}
    problems, ids, links = [], {}, []
    base.backup("before-document-faq")
    proposals = [p for f in sorted(folder.glob("proposal-*.json"))
                 for p in proposals_of(json.loads(f.read_text(encoding="utf-8")))]
    flags = [(p["key"], p.get("question", ""), p.get("flag", "")) for p in proposals if p.get("flag")]
    for item in proposals:
        question = item.get("question", "").strip()
        if item.get("confidence") == "low":
            counts["unsure"] += 1
            continue
        try:
            passages = []
            for place in item["passages"]:
                name = Path(place["document_id"]).name
                text = (folder / "documents" / f"{name}.txt").read_text(encoding="utf-8")
                passages.append((index[name]["title"], str(place["locator"]),
                                 excerpt(text, place["start"], place["end"])))
            if not question or not passages or sum(len(p[2]) for p in passages) > TOTAL_LIMIT:
                raise ValueError("no question, no passage, or too long altogether")
            named = rows.get(item.get("open_question_id", ""))
            same = named or max(rows.values(), key=lambda r: likeness(question, r["question"]))
            if named or likeness(question, same["question"]) >= SAME:
                if same["version"] or same["stage"] == "held":
                    ids[item.get("key", "")] = same["faq_id"]
                    counts["duplicate"] += 1
                    continue
                faq_id, category, priority = same["faq_id"], same["category"], same["priority"]
                question = same["question"]
                counts["filled_open"] += 1
            else:
                code = item.get("category", "")
                if code not in categories:
                    raise ValueError(f"unknown category {code!r}")
                number = 1 + max([int(i[4:]) for i in rows if i.startswith(f"{code}-")] + [100])
                faq_id, category, priority = f"{code}-{number:03d}", categories[code], 2
                counts["new"] += 1
            base.register(SearchEntry(faq_id, question, tuple(item.get("search_words", []))),
                          category, priority)
            conditions = ((MEMBER,) if item.get("gpf_members_only") else
                          (replace(MEMBER, allowed=("no",)),) if item.get("non_members_only") else ())
            base.add_version(
                FaqVersion(faq_id, 1, answer_of(passages),
                           tuple(Evidence(t, loc, text.splitlines()[0], False)
                                 for t, loc, text in passages),
                           "draft", date.min, None, conditions), question, MACHINE_AUTHOR)
            rows[faq_id] = {"faq_id": faq_id, "question": question, "version": 1, "stage": "test_draft",
                            "category": category, "priority": priority}
            ids[item.get("key", "")] = faq_id
            counts["multi_source"] += len(passages) > 1
            links += [(faq_id, other) for other in item.get("related", [])]
        except (KeyError, OSError, ValueError) as error:
            counts["rejected"] += 1
            problems.append(f"{question[:50]}: {error}")
    pairs = [(a, ids.get(b, b)) for a, b in links]
    pairs = [(a, b) for a, b in pairs if b in rows and a != b]
    base.add_edges("faq", "related", "faq", pairs, "ai_draft")
    counts["links"] = len(pairs)
    with (folder / "flags.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(("faq_id", "คำถาม", "ข้อสังเกตสำหรับผู้เชี่ยวชาญ"))
        writer.writerows((ids.get(key, f"(ไม่นำเข้า {key})"), q, flag) for key, q, flag in flags)
    return counts, problems


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) != 2 or argv[0] not in ("prepare", "import"):
        print(__doc__)
        return 2
    folder = Path(argv[1]).resolve()
    if argv[0] == "prepare":
        prepare(folder)
    else:
        counts, problems = load(folder)
        print(counts, *problems[:12], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
