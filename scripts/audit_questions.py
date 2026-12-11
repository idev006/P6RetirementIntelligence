"""Look for questions in the library that mislead the search. Reads only; writes a list for a person to decide.

  audit_questions.py [OUT.csv]

Finds: near-identical questions, different questions with the very same answer, answers that apply to one side
(fund member or not) without saying so, and questions too long to be offered as a choice on a phone.
"""

from __future__ import annotations

import csv
import itertools
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.domain.dialogue import NOT_A_MEMBER  # noqa: E402
from p6ri.domain.thai_text import normalize  # noqa: E402

SERVED = ("test_draft", "ai_draft")  # what the bot can answer with today
SIDES = {"gpf-act-2539-revised": "yes", "gpf-act-2539-coj": "yes", "pension-act-2494": "no"}
MONEY = ("บำเหน็จ", "บำนาญ")
SIMILAR = 0.72  # share of three-letter pieces two questions have in common
LONG = 110  # characters; five choices of this length fill a phone screen


def pieces(text: str) -> set[str]:
    flat = re.sub(r"\s", "", normalize(text))
    return {flat[i:i + 3] for i in range(max(1, len(flat) - 2))}


def alike(first: str, second: str) -> float:
    a, b = pieces(first), pieces(second)
    return len(a & b) / len(a | b)


def audit(rows: list[dict]) -> list[dict]:
    """rows: id, question, stage, answer, audience ("yes", "no" or ""), documents (set of ids)."""
    found = []

    def note(kind: str, row: dict, detail: str, other: str = "") -> None:
        found.append({"kind": kind, "faq_id": row["id"], "stage": row["stage"], "question": row["question"],
                      "other": other, "detail": detail})

    live = [r for r in rows if r["stage"] != "held"]
    for a, b in itertools.combinations(live, 2):
        # "member" and "non-member" read almost alike and are opposites, not copies
        if bool(NOT_A_MEMBER.search(normalize(a["question"]))) != bool(NOT_A_MEMBER.search(normalize(b["question"]))):
            continue
        score = alike(a["question"], b["question"])
        if score >= SIMILAR:
            note("similar_question", a, f"คล้ายกัน {score:.0%}: {b['question']}", b["id"])
    answers: dict[str, dict] = {}
    for row in (r for r in rows if r["stage"] in SERVED and r["answer"]):
        key = re.sub(r"\s", "", row["answer"])
        if key in answers:
            note("same_answer", row, f"คำตอบเหมือนกันทุกตัวอักษรกับ: {answers[key]['question']}", answers[key]["id"])
        else:
            answers[key] = row
    for row in (r for r in rows if r["stage"] in SERVED):
        text = normalize(row["question"])
        sides = {SIDES.get(d, "both") for d in row["documents"]}
        about_money = any(word in row["question"] for word in MONEY)
        if not row["audience"] and "กบข" not in text and about_money and sides in ({"yes"}, {"no"}):
            who = "สมาชิก กบข." if sides == {"yes"} else "ผู้ไม่เป็นสมาชิก กบข."
            note("audience_not_said", row, f"อ้างกฎหมายของ{who} แต่คำถามและป้ายไม่บอก")
        elif NOT_A_MEMBER.search(text) and row["audience"] != "no":
            note("audience_untagged", row, "คำถามบอกว่าสำหรับผู้ไม่เป็นสมาชิก แต่ไม่ได้ติดป้าย")
    for row in (r for r in rows if r["stage"] in SERVED and len(r["question"]) > LONG):
        note("too_long", row, f"ยาว {len(row['question'])} ตัวอักษร")
    return found


def load(path: Path) -> list[dict]:
    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        rows = []
        for faq_id, question, stage in db.execute("SELECT faq_id, question, stage FROM faq_status").fetchall():
            version = db.execute("SELECT id, answer_exact FROM faq_versions WHERE faq_id=? ORDER BY version DESC",
                                 (faq_id,)).fetchone()
            audience, documents = "", set()
            if version:
                condition = db.execute("SELECT allowed FROM faq_conditions WHERE faq_version_id=? AND "
                                       "field='gpf_member'", (version[0],)).fetchone()
                audience = ("yes" if "yes" in condition[0] else "no") if condition else ""
                documents = {d for (d,) in db.execute(
                    "SELECT dv.document_id FROM faq_references r JOIN evidence e ON e.id=r.evidence_id "
                    "JOIN document_versions dv ON dv.id=e.document_version_id WHERE r.faq_version_id=?",
                    (version[0],))}
            rows.append({"id": faq_id, "question": question, "stage": stage, "audience": audience,
                         "answer": version[1] if version else "", "documents": documents})
        return rows
    finally:
        db.close()


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = Path(argv[0]) if argv else ROOT / "docs" / "knowledge" / "QUESTION_AUDIT.csv"
    found = audit(load(ROOT / "data" / "knowledge" / "knowledge.db"))
    with out.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, ["kind", "faq_id", "stage", "question", "other", "detail"])
        writer.writeheader()
        writer.writerows(found)
    for kind in dict.fromkeys(f["kind"] for f in found):
        group = [f for f in found if f["kind"] == kind]
        print(f"== {kind}: {len(group)}")
        for f in group[:8]:
            print(f"  {f['faq_id']} [{f['stage']}] {f['question'][:80]} | {f['detail'][:90]} {f['other']}")
    print("written", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
