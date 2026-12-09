"""Manage the knowledge database (data/knowledge/knowledge.db, ignored by Git).

  knowledge.py upgrade                     migrate with Alembic (backs up first)
  knowledge.py seed                        questions, phrasings, documents, trial text
  knowledge.py import FILE.csv             drafts and reviews from the expert sheet
  knowledge.py release --by NAME           publish everything approved and not yet released
  knowledge.py rollback --by NAME          release the previous set again
  knowledge.py document ID STATUS --by NAME   current | superseded | revoked
  knowledge.py hold ID --by NAME           stop answering one FAQ now (lift ID undoes)
  knowledge.py stages                      how many FAQ are at each stage, and a CSV list
  knowledge.py backup | status
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import replace
import sqlite3
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import build_question_list as questions_list  # noqa: E402
from p6ri.domain.publication import MACHINE_AUTHOR  # noqa: E402
from p6ri.adapters.knowledge_db import (KnowledgeBase, PublicationRefused,  # noqa: E402
                                       current_revision)
from p6ri.adapters.poc_file import PocFileRepository  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.infrastructure.migrate import upgrade  # noqa: E402
from p6ri.domain.faq import Condition, Evidence, FaqVersion, SearchEntry  # noqa: E402
from p6ri.domain.publication import STAGES  # noqa: E402

MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")
APPROVED, DRAFTS, REMOVED = "อนุมัติ", ("ร่างแล้ว", "ตรวจแล้ว"), "ตัดออก"
KEY_COLUMN = "ประโยคที่ตอบ"


def effective_date(text: str) -> date:
    """ISO, or day/month/year as Excel rewrites it (Buddhist years allowed)."""
    text = text.strip()
    if not text:
        return date.min
    parts = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if not parts:
        return date.fromisoformat(text)
    day, month, year = (int(x) for x in parts.groups())
    return date(year - 543 if year > 2400 else year, month, day)


def conditions_for(audience: str) -> tuple[Condition, ...]:
    if "สมาชิก กบข" not in audience:
        return ()
    return (replace(MEMBER, allowed=("no",)),) if "ไม่เป็น" in audience else (MEMBER,)


KEY_LIMIT = 300  # characters: a direct answer fits one glance
# Cutting just before one of these would drop the exception to what was just said.
_EXCEPTION_NEXT = re.compile(r"\s*(?:เว้นแต่|ยกเว้น|แต่)")


def key_of(answer: str, start: str, end: str) -> str:
    """The answer's own words from `start` to `end`; ValueError when that is not certain."""
    if answer.count(start) != 1:
        raise ValueError(f"start found {answer.count(start)} times")
    first = answer.index(start)
    last = answer.find(end, first)
    if last < 0:
        raise ValueError("end not found after start")
    key = answer[first:last + len(end)].strip()
    if len(key) > KEY_LIMIT or len(key) >= 0.8 * len(answer):
        raise ValueError(f"not much shorter than the answer ({len(key)} of {len(answer)})")
    if _EXCEPTION_NEXT.match(answer, last + len(end)):
        raise ValueError("an exception follows right after: it must be part of the key")
    return key


def add_keys(base: KnowledgeBase, places: list[dict]) -> tuple[int, list[str]]:
    """Add each key as a new version of the same content; a person still has to review it."""
    questions = {r["faq_id"]: r["question"] for r in base.listing()}
    done, refused = 0, []
    for place in places:
        faq = base.current(place["faq_id"], preview=True)
        try:
            if faq is None:
                raise ValueError("no answer to take it from")
            key = key_of(faq.answer, place["start"], place["end"])
            base.add_version(replace(faq, key=key), questions[faq.faq_id], MACHINE_AUTHOR)
            done += 1
        except ValueError as error:
            refused.append(f"{place['faq_id']}: {error}")
    return done, refused


def seed(base: KnowledgeBase, root: Path = ROOT) -> None:
    index = root / "data" / "documents" / "index.json"
    if index.is_file():
        for document_id, info in json.loads(index.read_text(encoding="utf-8")).items():
            base.add_document(document_id, info["title"], info["sha256"],
                              f"data/documents/{document_id}.pdf", info["retrieved"])
    questions, problems = questions_list.load()
    if problems:
        raise SystemExit("\n".join(problems))
    variants = questions_list.phrasings()
    for q in questions:  # backlog only: a question without an answer is not content
        base.register(SearchEntry(q.id, q.text, tuple(variants.get(q.id, []))), q.category,
                      q.priority)
    poc = root / "data" / "poc" / "faq.json"
    if poc.is_file():
        source = PocFileRepository(poc)
        base.set_topics(source.topics())
        for entry in source.entries():
            base.register(entry, "ทดลอง: พ.ร.บ.กบข. (ยังไม่รับรอง)", 3)
            if not base.has_versions(entry.faq_id):
                base.add_version(source.get_current(entry.faq_id), entry.question)


def import_csv(base: KnowledgeBase, text: str) -> tuple[dict[str, int], list[str]]:
    """Rows sharing a code add evidence to one answer. Import never publishes: the head
    expert orders a release. Removing is applied at once, as the safe direction."""
    grouped: dict[str, list[dict]] = {}
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        grouped.setdefault(row["รหัส"].strip(), []).append(row)
    counts, refused = {"approved": 0, "draft": 0, "held": 0, "skipped": 0}, []
    for code, rows in grouped.items():
        first = rows[0]
        state = first["สถานะ"].strip()
        if state not in (APPROVED, REMOVED, *DRAFTS):
            counts["skipped"] += 1
            continue
        evidence = tuple(
            Evidence(r["ชื่อเอกสารอ้างอิง"].strip(), r["หน้า/มาตรา"].strip(),
                     r["ข้อความอ้างอิงตรงตัว"], False)
            for r in rows if r["ข้อความอ้างอิงตรงตัว"].strip())
        try:
            topic, aspect, subject = base.tags(code)  # the sheet has no tags: keep what is there
            base.register(
                SearchEntry(code, first["คำถาม"].strip(), tuple(
                    v.strip() for v in first["คำพูดแบบอื่น (ร่าง)"].split("/") if v.strip()),
                    topic, aspect, subject),
                first["หมวด"], int(first["ความสำคัญ"]))
            if state == REMOVED:
                base.hold(code, "suspended", first["ผู้ตรวจ"].strip() or "import")
                counts["held"] += 1
                continue
            since = effective_date(first["วันมีผล"])
            applies = conditions_for(first["ใช้กับใคร"])
            version = base.add_version(
                FaqVersion(code, 1, first["คำตอบ (ผู้เชี่ยวชาญ)"], evidence, "draft", since, None,
                           applies, spoken=first.get("ฉบับฟัง (ผู้เชี่ยวชาญ)", "").strip(),
                           key=(first.get(KEY_COLUMN) or "").strip()),
                first["คำถาม"].strip(), first["ผู้เขียน"].strip())
            if state == APPROVED:
                base.review(code, version, first["ผู้ตรวจ"].strip(), "approve")
                counts["approved"] += 1
            else:
                counts["draft"] += 1
        except (ValueError, sqlite3.IntegrityError) as error:
            refused.append(str(error) if code in str(error) else f"{code}: {error}")
    return counts, refused


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    path = ROOT / KNOWLEDGE_FILE
    by = argv[argv.index("--by") + 1] if "--by" in argv[:-1] else ""
    command = argv[0] if argv else ""
    if command == "upgrade" or (command == "seed" and not path.is_file()):
        saved = upgrade(path)
        print(f"revision {current_revision(path)}" + (f"; backup {saved}" if saved else ""))
    base = KnowledgeBase(path)
    if command == "seed":
        base.backup("before-seed")
        seed(base)
    elif command == "import":
        base.backup("before-import")
        counts, refused = import_csv(base, Path(argv[1]).read_text(encoding="utf-8-sig"))
        print(counts, *refused, sep="\n")
    elif command == "release":
        base.backup("before-release")
        pending = base.pending_release()
        try:  # the whole set or nothing; the message names what blocks it
            print(f"release {base.release(pending, by)}: {len(pending)} FAQ" if pending
                  else "nothing to release")
        except PublicationRefused as error:
            print(error)
            return 1
    elif command == "rollback":
        base.backup("before-rollback")
        print(f"release {base.rollback_release(by)}")
    elif command == "document":
        print("held for review:", base.set_document_status(argv[1], argv[2], by or "unknown"))
    elif command in ("hold", "lift"):
        if not by:
            print("--by NAME is required")
            return 2
        base.hold(argv[1], "suspended", by) if command == "hold" else base.lift(argv[1], by)
    elif command == "stages":
        rows = base.listing()
        target = path.with_name("FAQ_STATUS.csv")
        with target.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["รหัส", "หมวด", "ความสำคัญ", "คำถาม", "เวอร์ชัน", "ขั้นตอน", "ใช้ตอบจริง"])
            for r in rows:
                writer.writerow([r["faq_id"], r["category"], r["priority"], r["question"],
                                 r["version"] or "", STAGES[r["stage"]], "ใช่" if r["serving"] else "ไม่"])
        for code, label in STAGES.items():
            print(f"{sum(r['stage'] == code for r in rows):4}  {label}")
        print(target)
    elif command == "keys":  # keys FILE: [{"faq_id","start","end"}] places inside each answer
        base.backup("before-key-sentences")
        done, refused = add_keys(base, json.loads(Path(argv[1]).read_text(encoding="utf-8")))
        print(f"key sentences added: {done}", *refused, sep="\n")
    elif command == "backup":
        print(base.backup("manual"))
    elif command not in ("upgrade", "status"):
        print(__doc__)
        return 2
    print(base.counts())
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
