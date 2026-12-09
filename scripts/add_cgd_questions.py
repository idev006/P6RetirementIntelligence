"""Add the questions chosen from an outside FAQ to our catalog as questions waiting for an answer.

  add_cgd_questions.py SELECTED.csv [--level สูง] [--dry-run] [--by NAME]

SELECTED.csv is selected_for_review.csv (หมวดของเรา, ระดับ, แหล่ง, รหัสในเว็บ, คำถาม (ฉบับเต็ม), ...).
Only the question is taken. No answer, no evidence and no outside wording of an answer ever comes in:
the new item has the stage "คำถาม ยังไม่มีหลักฐาน" and staff write the answer.
  - A question with a close one already in the catalog (same measure the studio uses) is NOT added as a
    second FAQ: its wording is added to the closest FAQ as another way of asking, marked as a draft.
  - A question that is too specific to be a catalog question is rewritten by a person: see REWRITES
    (each is listed in the report so that the change is visible).
A backup of the knowledge database is made first, and the result is written to docs/knowledge/CGD_QUESTIONS_ADDED.md.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from compare_faq_sources import known  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.faq import SearchEntry  # noqa: E402
from p6ri.domain.insight import MATCH_AT, similarity  # noqa: E402

REPORT = ROOT / "docs" / "knowledge" / "CGD_QUESTIONS_ADDED.md"
# Where a question of each source goes when nobody chose a category for it; categories that do not exist yet are created.
SOURCE_CATEGORY = {"faq-pension": "C01", "faq-welfare": "C06", "faq-tuition": "C07", "faq-rental": "C08", "faq-egp": "C21", "faq-general": "C21"}
NEW_CATEGORIES = {"C21": "คำถามอื่นจากกรมบัญชีกลาง (e-GP และทั่วไป)"}
# Questions that are a case with numbers or a typo, made general by a person. Key: the last six digits of the source id.
REWRITES = {
    "544182": "ข้าราชการที่เป็นสมาชิก กบข. ลาออกก่อนครบ 25 ปีราชการ จะได้รับบำนาญหรือไม่",
    "533878": "อัตราค่าห้องและค่าอาหาร กรณีพักรักษาพยาบาลเป็นผู้ป่วยในโรงพยาบาลรัฐ เบิกจ่ายอย่างไร",
}


def tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def add(rows: list[dict], base: KnowledgeBase, by: str, dry: bool = False) -> list[dict]:
    """rows: dicts with หมวดของเรา, แหล่ง, รหัสในเว็บ, คำถาม (ฉบับเต็ม). Returns what was done for each."""
    names = {**NEW_CATEGORIES, **dict(base.categories())}
    ours = known(base)
    done = []
    for r in rows:
        source_id = r["รหัสในเว็บ"]
        text = REWRITES.get(source_id[-6:], tidy(r["คำถาม (ฉบับเต็ม)"]))
        code = r["หมวดของเรา"]
        score, near = max(((similarity(text, asked), faq_id) for faq_id, asked in ours), default=(0.0, ""))
        note = {"source": r["แหล่ง"], "source_id": source_id, "text": text, "rewritten": source_id[-6:] in REWRITES, "score": round(score, 2)}
        if score >= 0.99 and near:
            note |= {"action": "exists", "faq": near}
        elif score >= MATCH_AT and near:
            note |= {"action": "merged", "faq": near}
            if not dry:
                have = base.phrasings().get(near, [])
                if text not in have:
                    base.set_phrasings(near, tuple([*have, text]), by)
        elif code not in names:
            note |= {"action": "skipped", "faq": "", "why": f"ไม่มีหมวด {code}"}
        else:
            new = base.new_code(code) if not dry else f"{code}-(ใหม่)"
            note |= {"action": "added", "faq": new}
            if not dry:
                base.register(SearchEntry(new, text, ()), names[code], 1, source="ai_draft")
                ours.append((new, text))
        done.append(note)
    return done


def everything(run: Path, selected: Path) -> list[dict]:
    """Every question of the run's faq-*.csv files except those already added (level สูง of the selection).
    A question picked in the selection keeps the category chosen there; the others take their source's default."""
    with open(selected, encoding="utf-8-sig", newline="") as handle:
        picked = {r["รหัสในเว็บ"]: r for r in csv.DictReader(handle)}
    rows = []
    for path in sorted(run.glob("faq-*.csv")):
        with open(path, encoding="utf-8-sig", newline="") as handle:
            for r in csv.DictReader(handle):
                chosen = picked.get(r["รหัสในเว็บ"])
                if chosen and chosen["ระดับ"] == "สูง":
                    continue  # already added in the first round
                rows.append({"หมวดของเรา": chosen["หมวดของเรา"] if chosen else SOURCE_CATEGORY[path.stem],
                             "แหล่ง": path.stem, "รหัสในเว็บ": r["รหัสในเว็บ"], "คำถาม (ฉบับเต็ม)": r["คำถาม"]})
    return rows


def write_report(done: list[dict], level: str, report: Path = REPORT) -> None:
    lines = [f"# คำถามจาก FAQ กรมบัญชีกลางที่เพิ่มเข้าแคตตาล็อก ({level})", "",
             "เพิ่มเฉพาะคำถาม ไม่มีคำตอบหรือหลักฐานจากแหล่งนั้นเข้ามา ข้อใหม่อยู่ในสถานะ \"คำถาม ยังไม่มีหลักฐาน\" ให้เจ้าหน้าที่เขียนคำตอบ",
             "คำถามที่มีข้อใกล้เคียงอยู่แล้วไม่ถูกเพิ่มซ้ำ แต่ถูกเพิ่มเป็น \"คำถามแบบอื่น\" ของข้อนั้น", "",
             "| ผล | รหัสของเรา | คำถาม | แหล่ง | รหัสในเว็บ | ความคล้ายกับข้อเดิม | หมายเหตุ |", "|---|---|---|---|---|---|---|"]
    label = {"added": "เพิ่มเป็นข้อใหม่", "merged": "รวมเป็นคำถามแบบอื่น", "skipped": "ข้าม", "exists": "มีอยู่แล้ว"}
    for d in done:
        extra = "ผู้เขียนปรับถ้อยคำให้เป็นคำถามทั่วไป" if d["rewritten"] else d.get("why", "")
        lines.append(f"| {label[d['action']]} | {d['faq']} | {d['text']} | {d['source']} | …{d['source_id'][-6:]} | {d['score']} | {extra} |")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    files = [a for a in argv if a.endswith(".csv")]
    if not files:
        print(__doc__)
        return 2
    level = argv[argv.index("--level") + 1] if "--level" in argv else "สูง"
    by = argv[argv.index("--by") + 1] if "--by" in argv else "นำเข้าจากแหล่งภายนอก"
    dry = "--dry-run" in argv
    report, label = REPORT, f"ระดับ \"{level}\""
    if "--everything" in argv:
        rows = everything(Path(files[0]).parent, Path(files[0]))
        report, label = REPORT.with_name("CGD_QUESTIONS_ADDED_REST.md"), "ที่เหลือทั้งหมด"
    else:
        with open(files[0], encoding="utf-8-sig", newline="") as handle:
            rows = [r for r in csv.DictReader(handle) if r["ระดับ"] == level]
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    if not dry:
        print("สำรองฐานความรู้:", base.backup("before-outside-questions"))
    done = add(rows, base, by, dry)
    for d in done:
        print(f"{d['action']:8} {d['faq']:12} {d['score']:>5}  {d['text'][:80]}")
    if not dry:
        write_report(done, label, report)
        print("รายงาน:", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
