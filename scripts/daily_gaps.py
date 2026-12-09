"""The daily round of unanswered questions: collect, report, and prepare what the drafters need. Changes no FAQ.

  daily_gaps.py [--days 1] [--limit 40] [--out DIR]

1. Collects the questions users asked in the last --days days that the bot could not answer (no FAQ, or it had to
   ask which one was meant), grouped by likeness, with the closest existing FAQ. The text only: nothing that says
   who asked is read (the same rule as the staff screen SU25).
2. Counts the questions of the catalog that still have no answer, by category.
3. Prepares a batch (the same material as scripts/ai_answers.py prepare) of unanswered questions that were not
   tried before, so that the answer-drafter agents can work on them, and writes REPORT.md for the staff.

What happens next is the drafters' job and every step stays inside the rules: they may only quote documents the
system holds, the program checks every quote and number, what passes is an unapproved AI draft, nothing is
published, nothing is downloaded (a missing source is only listed for the Owner to approve).
Output (ignored by Git): data/daily/<date>/REPORT.md and unmet.json; data/ai_drafts/daily-<date>/batch-N.json for the drafters.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import ai_answers  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.adapters.sqlite_store import Database, SqliteJobRuns, SqliteQuestions  # noqa: E402
from p6ri.application.engines.insight import InsightEngine  # noqa: E402
from p6ri.composition import BANGKOK, DATABASE_FILE, KNOWLEDGE_FILE, BangkokClock  # noqa: E402
from p6ri.domain.messages import Command  # noqa: E402


def collect_unmet(base: KnowledgeBase, questions: SqliteQuestions, days: int) -> dict:
    """Groups of questions the bot could not answer, from the same engine as the staff screen."""
    engine = InsightEngine(questions, base)
    found = {}
    for kind in ("no_faq", "unsure"):
        reply = engine.handle(Command("studio.unmet", {"days": str(days), "kind": kind}, role="writer"))
        found[kind] = reply.data if reply.data else {"groups": [], "total": 0}
    return found


def open_by_category(base: KnowledgeBase) -> Counter:
    return Counter(r["faq_id"].split("-")[0] for r in base.listing()
                   if r["stage"] == "question" and not r["faq_id"].startswith(ai_answers.OUT_OF_SCOPE))


def report(day: str, unmet: dict, open_counts: Counter, prepared: int, skipped: list[str]) -> str:
    lines = [f"# รายงานคำถามที่ยังไม่มีคำตอบ ประจำวันที่ {day}", "",
             "ข้อความของคำถามเท่านั้น ไม่มีข้อมูลที่บอกว่าใครถาม คำตอบทุกข้อเป็นร่างที่ยังไม่รับรอง ไม่มีอะไรเผยแพร่เอง", ""]
    for kind, title in (("no_faq", "บอตไม่พบ FAQ ที่ตรง"), ("unsure", "บอตต้องถามกลับว่าหมายถึงข้อไหน")):
        data = unmet[kind]
        lines += [f"## {title}: {data['total']} ครั้ง ({len(data['groups'])} กลุ่ม)", ""]
        for g in data["groups"][:20]:
            near = g.get("match")
            hint = f" → ใกล้ {near['faq_id']} ({near['stage']}, {near['score']})" if near else " → ไม่มีข้อใกล้เคียง ควรเพิ่มเป็นข้อใหม่"
            lines.append(f"- {g['text']} ×{g['count']}{hint}" if "count" in g else f"- {g['text']}{hint}")
        lines.append("")
    lines += ["## คำถามในแคตตาล็อกที่ยังไม่มีคำตอบ (ไม่รวมหมวดนอกขอบเขต)", "",
              "| หมวด | จำนวน |", "|---|---|", *[f"| {c} | {n} |" for c, n in sorted(open_counts.items())],
              f"| **รวม** | **{sum(open_counts.values())}** |", "",
              f"## เตรียมให้ AI ร่าง: {prepared} ข้อ (ข้ามเพราะเคยลองแล้วหรือไม่มีเอกสารใกล้เคียง: {len(skipped)})", ""]
    return "\n".join(lines) + "\n"


def record_end(ok: bool, summary: str) -> None:
    """When the system started this round (P6RI_DAILY_ROUND), say how it ended in the record of rounds."""
    if os.environ.get("P6RI_DAILY_ROUND"):
        SqliteJobRuns(Database(ROOT / DATABASE_FILE)).finish_latest(
            "daily", ok, summary, datetime.now(BANGKOK).replace(microsecond=0, tzinfo=None).isoformat())


def main(argv: list[str]) -> int:
    try:
        return run(argv)
    except Exception as error:
        record_end(False, f"ไม่สำเร็จ: {type(error).__name__}: {str(error)[:150]}")
        raise


def run(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    value = lambda name, default: argv[argv.index(name) + 1] if name in argv[:-1] else default  # noqa: E731
    days, limit = int(value("--days", "1")), int(value("--limit", "40"))
    day = date.today().isoformat()
    out = Path(value("--out", str(ROOT / "data" / "daily" / day)))
    out.mkdir(parents=True, exist_ok=True)
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    unmet = collect_unmet(base, SqliteQuestions(Database(ROOT / DATABASE_FILE), BangkokClock()), days)
    (out / "unmet.json").write_text(json.dumps(unmet, ensure_ascii=False, indent=1), encoding="utf-8")
    # With the other rounds, so that tried_before sees its results. The time is in the name: two rounds in a day do not share files.
    folder = ROOT / "data" / "ai_drafts" / f"daily-{datetime.now(BANGKOK).strftime('%Y%m%d-%H%M')}"
    ai_answers.prepare(folder, limit, 2)  # batch-1.json, batch-2.json: questions not tried in an earlier round
    batches = sorted(folder.glob("batch-*.json"))
    prepared = sum(len(json.loads(p.read_text(encoding="utf-8"))) for p in batches)
    (out / "REPORT.md").write_text(report(day, unmet, open_by_category(base), prepared, []), encoding="utf-8")
    summary = (f"คำถามที่ตอบไม่ได้ {unmet['no_faq']['total']} ครั้ง ต้องถามกลับ {unmet['unsure']['total']} ครั้ง · "
               f"เตรียมให้ AI ร่าง {prepared} ข้อ ({len(batches)} ชุด)")
    print(f"{summary} | รายงาน {out / 'REPORT.md'}")
    record_end(True, summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
