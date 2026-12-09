"""Turn the results of ask_core.py (and the QC verdicts, when they exist) into a report for tuning the system.

  analyze_sim.py RESULTS.jsonl [QC.jsonl ...] [--out REPORT.md]

Reads only. Groups what happened to each question, by the kind of person and the way of asking, and lists the cases that
point at something to tune:
  answered     the bot gave an answer (which FAQ, at what stage)
  asked_back   it asked one thing it needs first, or offered a short list to choose from
  declined     it said it does not know, or that this is outside its subject, or refused a trap
and, from the person who wrote the question, whether a decent FAQ should have covered it ("likely_covered").
The QC verdicts (one JSON per line: {"id", "turn", "relevant": yes|partly|no, "correct": yes|partly|no|unverified, "sources": [...], "note"})
add whether an answer fitted the question and whether it is true by outside sources.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def outcome(reply: dict) -> str:
    if reply["answers"]:
        return "answered"
    if reply["code"] in ("out_of_scope", "no_match", "personal_data", "no_advice", "calculator_not_approved", "no_match_for_subject"):
        return "declined"
    return "asked_back"


def load(path: str) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def summarise(cases: list[dict], verdicts: list[dict]) -> dict:
    by_person, by_style, covered = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    tune = defaultdict(list)
    seconds = []
    for case in cases:
        for number, reply in enumerate(case["replies"]):
            kind = outcome(reply)
            by_person[case.get("persona", "?")][kind] += 1
            by_style[case.get("style", "?")][kind] += 1
            covered[case.get("likely_covered", "?")][kind] += 1
            seconds.append(reply["seconds"])
            where = {"id": case["id"], "turn": number, "person": case.get("persona", ""), "topic": case.get("topic", ""), "said": reply["said"]}
            if kind != "answered" and case.get("likely_covered") == "yes":
                tune["missed_but_should_be_covered"].append(where | {"code": reply["code"], "found": [c["faq_id"] for c in reply["candidates"][:3]]})
            if kind == "answered" and case.get("likely_covered") == "no":
                tune["answered_but_should_not_be"].append(where | {"answered": [a["faq_id"] for a in reply["answers"]]})
            if kind == "answered" and reply["answers"][0]["stage"] not in ("published", "reviewed"):
                tune["answered_from_unapproved_draft"].append(where | {"answered": reply["answers"][0]["faq_id"]})
            if reply["candidates"] and kind != "answered" and reply["candidates"][0]["score"] >= 0.45:
                tune["strong_candidate_but_no_answer"].append(where | {"best": reply["candidates"][0]})
    quality = Counter()
    for v in verdicts:
        quality[f"relevant:{v.get('relevant', '?')}"] += 1
        quality[f"correct:{v.get('correct', '?')}"] += 1
    ordered = sorted(seconds)
    return {"cases": len(cases), "messages": len(seconds), "by_person": by_person, "by_style": by_style, "by_covered": covered,
            "tune": tune, "quality": quality, "p95": ordered[int(0.95 * len(ordered))] if ordered else 0.0}


def table(groups: dict, title: str) -> list[str]:
    lines = [f"### {title}", "", "| กลุ่ม | ตอบ | ถามกลับ/ให้เลือก | ปฏิเสธหรือไม่รู้ | รวม |", "|---|---|---|---|---|"]
    for name, c in sorted(groups.items()):
        total = sum(c.values())
        lines.append(f"| {name} | {c['answered']} ({c['answered'] * 100 // max(total, 1)}%) | {c['asked_back']} | {c['declined']} | {total} |")
    return lines + [""]


def markdown(s: dict, verdicts: list[dict]) -> str:
    lines = ["# ผลผู้ใช้จำลอง (AI เขียนคำถาม ถามผ่าน CoreEngine) เพื่อปรับปรุงระบบ", "",
             f"{s['cases']} บทสนทนา {s['messages']} ข้อความ เวลาตอบ p95 {s['p95'] * 1000:.0f} ms (ไม่มี AI ภายนอก)", ""]
    lines += table(s["by_person"], "ตามตัวละคร") + table(s["by_style"], "ตามลักษณะการถาม") + table(s["by_covered"], "ตามที่ผู้เขียนคาดว่า FAQ ควรมีคำตอบ (likely_covered)")
    names = {"missed_but_should_be_covered": "ผู้เขียนคาดว่าควรมีคำตอบ แต่บอตไม่ตอบ (เพิ่มคำถามแบบอื่น หรือขาดคำตอบ)",
             "strong_candidate_but_no_answer": "ค้นเจอข้อที่คะแนน 0.45 ขึ้นไป แต่บอตไม่ตอบ (ดูเกณฑ์ตอบหรือถามกลับ)",
             "answered_but_should_not_be": "ผู้เขียนคาดว่าไม่ควรมีคำตอบ แต่บอตตอบ (เสี่ยงตอบผิดเรื่อง ตรวจก่อน)",
             "answered_from_unapproved_draft": "ตอบจากร่างที่ยังไม่รับรอง (ข้อมูลประกอบ)"}
    for key, title in names.items():
        rows = s["tune"].get(key, [])
        lines += [f"### {title}: {len(rows)}", ""]
        lines += [f"- {r['id']}.{r['turn']} [{r['person']}] \"{r['said'][:90]}\" → {r.get('code') or r.get('answered') or r.get('best')}"
                  + (f" (ใกล้ {', '.join(r['found'])})" if r.get("found") else "") for r in rows[:40]]
        lines.append("")
    if verdicts:
        lines += ["### ผลตรวจของทีม QC", "", f"{dict(s['quality'])}", ""]
        lines += [f"- {v['id']}.{v['turn']}: ตรงคำถาม {v.get('relevant')}, ถูกต้อง {v.get('correct')} — {v.get('note', '')[:160]}"
                  for v in verdicts if v.get("relevant") != "yes" or v.get("correct") not in ("yes",)][:60]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    files = [a for i, a in enumerate(argv) if a.endswith(".jsonl") and (i == 0 or argv[i - 1] != "--out")]
    if not files:
        print(__doc__)
        return 2
    cases = load(files[0])
    verdicts = [v for f in files[1:] for v in load(f)]
    text = markdown(summarise(cases, verdicts), verdicts)
    if "--out" in argv:
        out = Path(argv[argv.index("--out") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
