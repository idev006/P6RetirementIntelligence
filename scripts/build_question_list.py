"""Turn docs/knowledge/questions.txt into the spreadsheet experts fill in.

Answers and evidence columns are always empty: people write and approve them.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "knowledge" / "questions.txt"
OUTPUT = ROOT / "docs" / "knowledge" / "FAQ_QUESTIONS.csv"
DOCUMENTS = ROOT / "docs" / "project" / "documents.json"
MINIMUM, CATEGORIES = 300, 20
HEADER = ["รหัส", "หมวด", "ความสำคัญ", "คำถาม", "เอกสารที่อาจเกี่ยวข้อง", "คำตอบ (ผู้เชี่ยวชาญ)",
          "ชื่อเอกสารอ้างอิง", "หน้า/มาตรา", "ข้อความอ้างอิงตรงตัว", "ใช้กับใคร", "วันมีผล",
          "ผู้เขียน", "ผู้ตรวจ", "สถานะ"]


@dataclass(frozen=True)
class Question:
    id: str
    category: str
    priority: int
    text: str
    documents: str


def parse(text: str) -> list[Question]:
    questions: list[Question] = []
    code = name = documents = ""
    number = 0
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("## "):
            code, name, documents = (part.strip() for part in line[3:].split("|"))
            number = 0
        elif line and not line.startswith("#"):
            priority, question = line.split(" ", 1)
            number += 1
            questions.append(Question(f"{code}-{number:03d}", name, int(priority), question.strip(),
                                      "" if documents == "-" else documents))
    return questions


def problems(questions: list[Question], known_documents: set[str]) -> list[str]:
    found = []
    if len(questions) < MINIMUM:
        found.append(f"only {len(questions)} questions, need {MINIMUM}")
    if len({q.category for q in questions}) != CATEGORIES:
        found.append("category count differs from 20")
    found += [f"duplicate question: {t}" for t, n in Counter(q.text for q in questions).items()
              if n > 1]
    found += [f"{q.id}: priority must be 1-3" for q in questions if q.priority not in (1, 2, 3)]
    found += [f"{q.id}: unknown document {d}" for q in questions
              for d in filter(None, (p.strip() for p in q.documents.split(",")))
              if d not in known_documents]
    return found


def spreadsheet(questions: list[Question]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    for q in questions:
        row = [q.id, q.category, q.priority, q.text, q.documents]
        writer.writerow(row + [""] * (len(HEADER) - len(row) - 1) + ["รอผู้เชี่ยวชาญ"])
    return buffer.getvalue()


def load() -> tuple[list[Question], list[str]]:
    questions = parse(SOURCE.read_text(encoding="utf-8"))
    known = {d["id"] for d in json.loads(DOCUMENTS.read_text(encoding="utf-8"))}
    return questions, problems(questions, known)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    questions, found = load()
    if found:
        print("\n".join(found))
        return 1
    OUTPUT.write_text(spreadsheet(questions), encoding="utf-8-sig", newline="\n")  # Excel: BOM
    priorities = Counter(q.priority for q in questions)
    with_source = sum(bool(q.documents) for q in questions)
    print(f"{len(questions)} questions in {len({q.category for q in questions})} categories; "
          f"priority {dict(sorted(priorities.items()))}; with a source document: {with_source}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
