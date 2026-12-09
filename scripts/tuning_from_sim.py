"""From a simulation run (ask_core.py) and the QC team's verdicts, write the list of what to tune, most useful first.

  tuning_from_sim.py [--dir data/sim] [--out evidence/SIM-AGENT/TUNING.md]

Reads data/sim/results.jsonl and data/sim/causes-N.verdicts.jsonl (the cause of each unanswered case: retrieval_gap, content_gap,
engine_fault, reasonable). Nothing is changed in the system; this is the work list for a person to approve.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build(results: list[dict], verdicts: list[dict], catalog: dict[str, tuple[str, str]]) -> str:
    cases = {(r["id"], i): (r, reply) for r in results for i, reply in enumerate(r["replies"])}
    by_cause = defaultdict(list)
    for v in verdicts:
        r, reply = cases[(v["id"], v["turn"])]
        by_cause[v["cause"]].append((v, r, reply))
    total, answered = len(cases), sum(1 for _, reply in cases.values() if reply["answers"])
    lines = ["# สิ่งที่ควรปรับจากผู้ใช้จำลอง (เรียงตามผลต่อผู้ใช้)", "",
             f"จาก {total} ข้อความ: บอตตอบ {answered} ไม่ตอบ {len(verdicts)} สาเหตุของข้อที่ไม่ตอบ (ตัดสินโดยทีม QC ที่เป็น AI ผู้ตรวจต้องยืนยัน): "
             + ", ".join(f"{k} {len(v)}" for k, v in sorted(by_cause.items(), key=lambda kv: -len(kv[1]))), "",
             "ไม่มีอะไรถูกแก้ในระบบ รายการนี้ให้คนเลือกว่าจะทำข้อใด", ""]

    lines += ["## 1. กฎของระบบที่ทำงานผิด (engine_fault) — แก้ที่โค้ด/กฎ ไม่ต้องรอเนื้อหา", ""]
    for v, r, reply in by_cause["engine_fault"]:
        lines.append(f"- {v['id']}.{v['turn']} `{reply['code']}` \"{reply['said'][:70]}\" → {v['suggest']}")
    lines += ["", "ที่มาที่ตรวจในโค้ดแล้ว: (ก) กฎทักทาย `src/p6ri/domain/dialogue.py` ใช้ `^(?:สวัสดี|...)` ไม่มีเงื่อนไขความยาว ข้อความยาวที่ขึ้นต้นด้วยสวัสดีจึงถูกตอบเป็นคำทักทาย "
              "(ข) เรื่องนอกขอบเขตตัดสินจาก `reading.in_domain` (ต้องมีคำหัวข้อ) คำถามต่อเนื่องสั้นๆ และชื่อแบบ (เช่น แบบ 5300) จึงถูกตัด "
              "(ค) กฎ `no_match_for_subject` ใน `conversation.py` ต้องการ FAQ ที่ติดป้ายผู้ถาม (คู่สมรส บุตร บิดามารดา) ตรงกัน", ""]

    lines += ["## 2. ค้นไม่เจอทั้งที่มี FAQ ตอบ (retrieval_gap) — เพิ่มคำถามแบบอื่นให้ข้อนั้น หรือปรับการค้นหา", ""]
    grouped = defaultdict(list)
    for v, r, reply in by_cause["retrieval_gap"]:
        grouped[v["faq_id"]].append((v, reply))
    for faq_id, items in sorted(grouped.items(), key=lambda kv: -len(kv[1])):
        name = catalog.get(faq_id, ("", ""))
        lines.append(f"- **{faq_id}** ({name[0]}) {name[1][:60]} — {len(items)} คำถาม")
        lines += [f"  - \"{reply['said'][:80]}\" (บอต: {reply['code']})" for _, reply in items[:4]]
    codes = Counter(reply["code"] for _, _, reply in by_cause["retrieval_gap"])
    lines += ["", f"รหัสที่บอตตอบในกลุ่มนี้: {dict(codes)} (`no_match_for_subject` = ถามแทนคนอื่น เช่น สามี ภรรยา พ่อแม่ ลูก ซึ่งต้องมี FAQ ติดป้ายผู้ถามตรงกัน)", ""]

    lines += ["## 3. ยังไม่มีเนื้อหา (content_gap) — ต้องการเอกสารต้นทางหรือผู้เชี่ยวชาญเขียน", ""]
    topics = defaultdict(list)
    for v, r, reply in by_cause["content_gap"]:
        topics[v.get("faq_id") or "ไม่มีข้อใกล้เคียง"].append(r.get("topic", reply["said"])[:70])
    for faq_id, items in sorted(topics.items(), key=lambda kv: -len(kv[1])):
        lines.append(f"- {faq_id} ({len(items)}): " + " / ".join(dict.fromkeys(items))[:240])

    lines += ["", f"## 4. ปฏิเสธหรือถามกลับถูกแล้ว (reasonable): {len(by_cause['reasonable'])} ข้อความ", ""]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    value = lambda name, default: argv[argv.index(name) + 1] if name in argv[:-1] else default  # noqa: E731
    folder = ROOT / value("--dir", "data/sim")
    results = load_lines(folder / "results.jsonl")
    verdicts = [v for n in (1, 2, 3) for v in load_lines(folder / f"causes-{n}.verdicts.jsonl")]
    catalog = {}
    for line in (folder / "catalog.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        cells = line.split("\t")
        catalog[cells[0]] = (cells[1], cells[3])
    text = build(results, verdicts, catalog)
    out = ROOT / value("--out", "evidence/SIM-AGENT/TUNING.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text[:3000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
