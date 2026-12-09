"""AI-drafted spoken versions ("ฉบับฟัง"): prepare the material, check what comes back, take in only what passes.

  ai_spoken.py prepare DIR [--stage ai_draft] [--limit N]   answers that have no spoken version yet
  ai_spoken.py check DIR                                    check DIR/result-*.json, change nothing
  ai_spoken.py import DIR                                   save what passes as a new version (author tag)

A spoken version is a short, plain way of saying an answer aloud (see docs/design/VOICE.md). The drafter
(spoken-drafter agent) writes the wording from the written answer only. This program never trusts it: every number
must be in the written answer, no new web address or phone number, nothing longer than MAX_SPOKEN, it must point
to the full text, and it must be something the voice can say. What passes is only a draft in the AI's name: the
answer, evidence and conditions stay exactly as they are, a person must read it against the answer and save it
before anyone may approve it, and nothing is published. Change the answer and this draft must be redone.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from ai_answers import numbers, pieces  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.adapters.speech_text import Unspeakable, speech_text  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.publication import AI_DRAFT_AUTHOR  # noqa: E402

MAX_SPOKEN = 400
MIN_SPOKEN = 40
MAX_NOVELTY = 0.45  # share of the spoken words that appear nowhere in the written answer
POINTER = "ฉบับเต็ม"  # the spoken version ends by sending the listener to the full text


def problems_of(spoken: str, answer: str) -> list[str]:
    """Why a spoken draft is refused; empty when it may be taken in."""
    spoken, found = spoken.strip(), []
    if len(spoken) < MIN_SPOKEN:
        return ["สั้นเกินไปหรือว่าง"]
    if len(spoken) > MAX_SPOKEN:
        found.append(f"ยาวเกิน {MAX_SPOKEN} ตัวอักษร")
    if loose := sorted(numbers(spoken) - numbers(answer)):
        found.append("ตัวเลขไม่อยู่ในคำตอบฉบับเขียน: " + ", ".join(loose))
    mine = pieces(spoken)
    if mine and len(mine - pieces(answer)) / len(mine) > MAX_NOVELTY:
        found.append("มีเนื้อหาส่วนใหญ่ที่ไม่มาจากคำตอบฉบับเขียน")
    if re.search(r"https?://|www\.|\b0\d{1,2}-?\d{3}-?\d{4}\b", spoken):
        found.append("มีลิงก์หรือเบอร์โทร (อ่านออกเสียงไม่ได้)")
    if POINTER not in spoken[-80:]:
        found.append(f"ต้องจบด้วยการชี้ให้ดู{POINTER}")
    try:
        speech_text(spoken)
    except Unspeakable as reason:
        found.append(f"เสียงอ่านไม่ได้: {reason}")
    return found


def prepare(folder: Path, stage: str, limit: int, base: KnowledgeBase | None = None) -> int:
    base = base or KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    chosen = []
    for row in base.listing():
        faq = base.current(row["faq_id"], preview=True) if row["stage"] == stage else None
        if faq and faq.answer.strip() and not faq.spoken.strip():
            chosen.append({"faq_id": row["faq_id"], "question": row["question"], "answer": faq.answer})
    chosen = chosen[:limit]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "batch-1.json").write_text(json.dumps(chosen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"เตรียม {len(chosen)} ข้อ (ขั้น {stage}) ที่ {folder / 'batch-1.json'}")
    return 0


def read_results(folder: Path) -> list[dict]:
    items = []
    for file in sorted(folder.glob("result-*.json")):
        items += json.loads(file.read_text(encoding="utf-8"))
    return items


def check(folder: Path, apply: bool, base: KnowledgeBase | None = None) -> int:
    base = base or KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    taken, refused, absent = [], {}, []
    for item in read_results(folder):
        code = item.get("faq_id", "")
        faq = base.current(code, preview=True) if code else None
        if faq is None or not faq.answer.strip():
            refused[code] = ["ไม่มีคำตอบฉบับเขียนของข้อนี้"]
        elif faq.spoken.strip():
            refused[code] = ["ข้อนี้มีฉบับฟังอยู่แล้ว (อาจมีคนเขียนไปแล้ว) ไม่เขียนทับ"]
        elif not item.get("found", True) or not (item.get("spoken") or "").strip():
            absent.append(code)
        elif problems := problems_of(item["spoken"], faq.answer):
            refused[code] = problems
        else:
            taken.append((code, faq, item["spoken"].strip()))
    if apply:
        questions = {r["faq_id"]: r["question"] for r in base.listing()}
        for code, faq, spoken in taken:
            base.add_version(replace(faq, version=0, status="draft", content_hash="", spoken=spoken), questions[code], AI_DRAFT_AUTHOR)
    print(f"{'นำเข้าเป็นร่าง AI' if apply else 'ผ่านการตรวจ'} {len(taken)} ข้อ · AI ไม่เขียนให้ {len(absent)} · โปรแกรมปฏิเสธ {len(refused)}")
    for code, why in sorted(refused.items()):
        print(f"  ✗ {code}: {'; '.join(why)}")
    return 0


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    command, rest = (argv[0] if argv else ""), argv[1:]
    value = lambda name, default: rest[rest.index(name) + 1] if name in rest[:-1] else default  # noqa: E731
    if command == "prepare" and rest:
        return prepare(Path(rest[0]), value("--stage", "ai_draft"), int(value("--limit", "30")))
    if command in ("check", "import") and rest:
        return check(Path(rest[0]), command == "import")
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
