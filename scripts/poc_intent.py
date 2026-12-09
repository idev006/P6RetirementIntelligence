"""Does the bot understand colloquial questions? Real knowledge base and bot settings.

  poc_intent.py [--no-ai]      with AI this spends a little OpenRouter credit

Each case starts a new conversation by a GPF member. Writes evidence/POC-INTENT/REPORT*.md.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.config_store import SqliteConfigStore  # noqa: E402
from p6ri.adapters.sqlite_store import Database  # noqa: E402
from p6ri.composition import (DATABASE_FILE, KNOWLEDGE_FILE, budget_ledger,  # noqa: E402
                              build_gateway, configured_choosers, open_knowledge)

LABELS = {"right": "ตอบตรงเจตนา", "offered": "ถามกลับ มีข้อที่ถูกให้เลือก",
          "missed": "บอกว่าไม่มีคำตอบ ทั้งที่มี", "wrong": "**ตอบผิดเรื่อง**",
          "bad_options": "ถามกลับ ไม่มีข้อที่ถูก", "refused": "ไม่ตอบ (ถูกต้อง)",
          "offered_unrelated": "ถามกลับด้วยข้อที่ไม่เกี่ยว (ควรบอกว่าไม่มี)",
          "invented": "**ตอบเรื่องที่ไม่ควรตอบ**"}


def judge(reply: dict, accept: list[str]) -> str:
    answered = [a["faq_id"] for a in reply["answers"] if a["text"]]
    offered = [c["faq_id"] for c in reply["candidates"]] if reply["kind"] == "clarify" else []
    if not accept:
        return "invented" if answered else "offered_unrelated" if offered else "refused"
    if answered:
        return "right" if set(answered) & set(accept) else "wrong"
    if offered:
        return "offered" if set(offered) & set(accept) else "bad_options"
    return "missed"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    use_ai = "--no-ai" not in argv
    database = Database(ROOT / DATABASE_FILE)
    ledger = budget_ledger(database)
    gateway = build_gateway(
        open_knowledge(str(ROOT / KNOWLEDGE_FILE), preview=True), preview=True,
        config_store=SqliteConfigStore(database),
        chooser_for=configured_choosers(ROOT, ledger) if use_ai else None)
    cases = json.loads((ROOT / "docs/project/intent_questions.json").read_text(encoding="utf-8"))["cases"]
    spent_before, counts, rows = ledger.used(), Counter(), []
    for number, case in enumerate(cases):
        user = f"intent-{number}"
        gateway.chat(user, "ผมเป็นสมาชิก กบข")
        reply = gateway.chat(user, case["q"])
        outcome = judge(reply, case["accept"])
        counts[outcome] += 1
        got = ",".join(a["faq_id"] for a in reply["answers"] if a["text"]) or reply["code"]
        rows.append(f"| {number + 1} | {case['q']} | {got} | {LABELS[outcome]} |")
    inside = sum(bool(c["accept"]) for c in cases)
    summary = "\n".join(f"| {LABELS[k]} | {counts[k]} |" for k in LABELS if counts[k])
    report = "\n".join([
        f"# POC ความเข้าใจเจตนา ({'เปิด AI' if use_ai else 'ปิด AI'})", "",
        f"- เวลา: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"- คำถาม {len(cases)} ข้อ: มีคำตอบในคลัง {inside}, ไม่ควรตอบ {len(cases) - inside}",
        f"- ค่า AI รอบนี้: USD {ledger.used() - spent_before:.6f}",
        "- ผู้ตั้งคำถามและเฉลยคือผู้พัฒนา ไม่ใช่ผู้ใช้จริง; วัดเรื่องเลือกข้อ ไม่ได้วัดว่าเนื้อหาถูกกฎหมาย", "",
        "| ผล | จำนวน |", "|---|---|", summary, "",
        "| # | คำถาม | ได้ | ผล |", "|---|---|---|---|", *rows, ""])
    target = ROOT / "evidence" / "POC-INTENT" / ("REPORT.md" if use_ai else "REPORT_NO_AI.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report, encoding="utf-8", newline="\n")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
