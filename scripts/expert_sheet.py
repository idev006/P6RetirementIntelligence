"""The experts' spreadsheet: send the drafts out, take the reviewed ones back.

  expert_sheet.py export [--all]   write data/expert/faq_review_<time>.csv (--all adds questions
                                   that have no answer yet)
  expert_sheet.py export --list FILE   only the codes listed, in that order, with a note of what
                                   to check (lines "CODE | note"; # starts a comment)
  expert_sheet.py import [FILE]    take back FILE, or the newest sheet in data/expert

Open and save the file as "CSV UTF-8" in Excel. Only rows whose status you change are read.
Importing never publishes; publishing is `knowledge.py release --by NAME`.
Exit code of import: 0 something was taken in, 1 nothing or problems only.
"""

from __future__ import annotations

import csv
import io
import re
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import build_question_list as questions_list  # noqa: E402
from knowledge import APPROVED, DRAFTS, KEY_COLUMN, REMOVED, effective_date, import_csv  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402

FOLDER = ROOT / "data" / "expert"
HEADER = [*questions_list.HEADER, KEY_COLUMN]
UNTOUCHED = ("", "รอตรวจ", "รอผู้เชี่ยวชาญ")
NOTE_COLUMN = "ข้อควรตรวจ"  # for the reader; never imported
# what a reviewer reads and writes comes first
REVIEW_ORDER = ["รหัส", "คำถาม", NOTE_COLUMN, "คำตอบ (ผู้เชี่ยวชาญ)", KEY_COLUMN, "สถานะ", "ผู้เขียน", "ผู้ตรวจ",
                "ชื่อเอกสารอ้างอิง", "หน้า/มาตรา", "ข้อความอ้างอิงตรงตัว", "ใช้กับใคร", "วันมีผล",
                "ฉบับฟัง (ผู้เชี่ยวชาญ)", "คำพูดแบบอื่น (ร่าง)", "หมวด", "ความสำคัญ", "เอกสารที่อาจเกี่ยวข้อง"]
# what the reviewer should know about a source, by words of its title
SOURCE_NOTES = (("คู่มือปฏิบัติงาน งานสวัสดิการ", "จากคู่มือตำรวจปี 2557 ยอดและขั้นตอนอาจล้าสมัย"),
                ("แก้ไขถึงฉบับที่ 28", "พ.ร.บ.2494 ฉบับรวมถึง 2554 ยืนยันว่ายังใช้อยู่"),
                ("ถอดความ", "ข้อความถอดความ ยังไม่เทียบกับ PDF ต้นฉบับ"),
                ("คู่มือสวัสดิการค่ารักษาพยาบาล", "จากคู่มือ 2567 บางอัตราอ้างหนังสือเก่า"))
_FORMULA = re.compile(r"^[=+\-@]")  # Excel would read such a cell as a formula


def protect(value: str) -> str:
    return f" {value}" if _FORMULA.match(value) else value


def unprotect(value: str) -> str:
    value = value.replace("\r\n", "\n")
    return value[1:] if value.startswith(" ") and _FORMULA.match(value[1:]) else value


def audience(conditions) -> str:
    for condition in conditions:
        if condition.field == "gpf_member":
            return "สมาชิก กบข." if condition.allowed == ("yes",) else "ไม่เป็นสมาชิก กบข."
    return ""


def export_rows(base: KnowledgeBase, everything: bool) -> list[dict]:
    phrasings = base.phrasings()
    rows = []
    for item in base.listing():
        faq = base.current(item["faq_id"], preview=True) if item["version"] else None
        if item["stage"] in ("held", "withdrawn") or (faq is None and not everything):
            continue
        row = dict.fromkeys(HEADER, "")
        row.update({"รหัส": item["faq_id"], "หมวด": item["category"], "ความสำคัญ": item["priority"],
                    "คำถาม": item["question"], "สถานะ": "รอตรวจ",
                    "คำพูดแบบอื่น (ร่าง)": " / ".join(phrasings.get(item["faq_id"], []))})
        evidence = faq.evidence if faq else ()
        if faq:
            row.update({"คำตอบ (ผู้เชี่ยวชาญ)": faq.answer, "ฉบับฟัง (ผู้เชี่ยวชาญ)": faq.spoken,
                        KEY_COLUMN: faq.key, "ใช้กับใคร": audience(faq.conditions),
                        "วันมีผล": "" if faq.effective_from == date.min else faq.effective_from.isoformat()})
        for number, e in enumerate(evidence or (None,)):
            current = row if number == 0 else dict.fromkeys(HEADER, "") | {"รหัส": item["faq_id"]}
            if e:
                current.update({"ชื่อเอกสารอ้างอิง": e.document, "หน้า/มาตรา": e.locator,
                                "ข้อความอ้างอิงตรงตัว": e.quote})
            rows.append({k: protect(str(v)) for k, v in current.items()})
    return rows


def wanted_list(text: str) -> dict[str, str]:
    """code -> note, in the order written."""
    found = {}
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            code, _, note = line.partition("|")
            found[code.strip()] = note.strip()
    return found


def review_rows(base: KnowledgeBase, wanted: dict[str, str]) -> tuple[list[dict], list[str]]:
    """The listed FAQs in the listed order, each with what to check. Also returns unknown codes."""
    by_code: dict[str, list[dict]] = {}
    for row in export_rows(base, everything=True):
        by_code.setdefault(row["รหัส"], []).append(row)
    rows = []
    for code, note in wanted.items():
        group = by_code.get(code)
        if not group:
            continue
        notes = [note] if note else []
        titles = " ".join(r["ชื่อเอกสารอ้างอิง"] for r in group)
        notes += [text for words, text in SOURCE_NOTES if words in titles]
        if group[0][KEY_COLUMN]:
            notes.append("ตรวจว่าประโยคที่ตอบไม่ตัดเงื่อนไขสำคัญ")
        group[0][NOTE_COLUMN] = protect(" / ".join(notes))
        rows += group
    return rows, [code for code in wanted if code not in by_code]


def to_csv(rows: list[dict], header: list[str] = HEADER) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, header, extrasaction="ignore", restval="")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def problems_of(rows: list[dict]) -> tuple[list[str], list[str]]:
    """(what stops this FAQ from being taken in, what to know although it is taken in)"""
    first, errors = rows[0], []
    state = first["สถานะ"].strip()
    if state == REMOVED:
        return ([] if first["ผู้ตรวจ"].strip() else ["ตัดออกต้องใส่ชื่อผู้ตรวจ"]), []
    answer = first["คำตอบ (ผู้เชี่ยวชาญ)"].strip()
    author, reviewer = first["ผู้เขียน"].strip(), first["ผู้ตรวจ"].strip()
    complete = [r for r in rows if r["ชื่อเอกสารอ้างอิง"].strip() and r["หน้า/มาตรา"].strip()
                and r["ข้อความอ้างอิงตรงตัว"].strip()]
    if not answer:
        errors.append("ยังไม่มีคำตอบ")
    if not author:
        errors.append("ยังไม่ได้ใส่ชื่อผู้เขียน")
    if first.get(KEY_COLUMN, "").strip() and first[KEY_COLUMN].strip() not in first["คำตอบ (ผู้เชี่ยวชาญ)"]:
        errors.append("ประโยคที่ตอบ ต้องคัดมาจากช่องคำตอบตรงตัว (ถ้าแก้คำตอบ ต้องแก้ช่องนี้ด้วย)")
    try:
        effective_date(first["วันมีผล"])
    except ValueError:
        errors.append(f"วันมีผลอ่านไม่ได้: {first['วันมีผล']} (ใช้แบบ 2026-10-01 หรือ 1/10/2569)")
    if state == APPROVED:
        if not complete:
            errors.append("อนุมัติต้องมีหลักฐานครบ: ชื่อเอกสาร หน้า/มาตรา และข้อความอ้างอิง")
        if not reviewer:
            errors.append("อนุมัติต้องใส่ชื่อผู้ตรวจ")
        elif reviewer.casefold() == author.casefold():
            errors.append("ผู้ตรวจต้องเป็นคนละคนกับผู้เขียน")
    return errors, []


def take_back(base: KnowledgeBase, text: str) -> tuple[dict[str, int], list[str]]:
    """Check every changed FAQ, take in the sound ones, and say in Thai what happened."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    missing = [h for h in questions_list.HEADER if h not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"ไฟล์ไม่ใช่แบบฟอร์มนี้ หัวตารางหาย: {', '.join(missing[:4])}")
    grouped: dict[str, list[dict]] = {}
    for row in reader:
        clean = {k: unprotect(v or "") for k, v in row.items() if k}
        if clean["รหัส"].strip():
            grouped.setdefault(clean["รหัส"].strip(), []).append(clean)
    good, report, unchanged = [], [], 0
    for code, rows in grouped.items():
        state = rows[0]["สถานะ"].strip()
        if state in UNTOUCHED:
            unchanged += 1
            continue
        if state not in (APPROVED, REMOVED, *DRAFTS):
            report.append(f"✗ {code}: สถานะ \"{state}\" ไม่รู้จัก ใช้ {APPROVED} / {DRAFTS[0]} / {REMOVED}")
            continue
        errors, _ = problems_of(rows)
        if errors:
            report.append(f"✗ {code}: " + "; ".join(errors))
        else:
            good.append((code, rows))
    counts = {"approved": 0, "draft": 0, "held": 0, "skipped": unchanged}
    if good:
        done, refused = import_csv(base, to_csv([r for _, rows in good for r in rows]))
        counts = {k: done[k] + (unchanged if k == "skipped" else 0) for k in counts}
        report += [f"✗ {line}" for line in refused]
        current = base.current_documents()
        for code, rows in good:
            if rows[0]["สถานะ"].strip() == APPROVED:
                waiting = sorted({r["ชื่อเอกสารอ้างอิง"].strip() for r in rows
                                  if r["ชื่อเอกสารอ้างอิง"].strip() not in current
                                  and r["ชื่อเอกสารอ้างอิง"].strip()})
                if waiting:
                    report.append(f"! {code}: อนุมัติแล้ว แต่ยังเผยแพร่ไม่ได้ เพราะเอกสารยังไม่ได้รับรองว่าเป็นฉบับปัจจุบัน: "
                                  + "; ".join(waiting))
    return counts, report


def newest() -> Path | None:
    files = sorted(FOLDER.glob("*.csv"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    command = argv[0] if argv else ""
    base = KnowledgeBase(ROOT / KNOWLEDGE_FILE)
    if command == "export":
        listed = Path(argv[argv.index("--list") + 1]) if "--list" in argv[:-1] else None
        header, unknown = HEADER, []
        if listed:
            rows, unknown = review_rows(base, wanted_list(listed.read_text(encoding="utf-8-sig")))
            header = REVIEW_ORDER
        else:
            rows = export_rows(base, "--all" in argv)
        FOLDER.mkdir(parents=True, exist_ok=True)
        name = listed.stem if listed else "faq_review"
        target = FOLDER / f"{name}_{datetime.now():%Y%m%d-%H%M}.csv"
        target.write_text(to_csv(rows, header), encoding="utf-8-sig", newline="")
        if unknown:
            print("ไม่พบรหัส:", ", ".join(unknown))
        print(f"ส่งออก {len({r['รหัส'] for r in rows})} ข้อ ({len(rows)} แถว) ที่\n{target}")
        return 0
    if command == "import":
        source = Path(argv[1]) if len(argv) > 1 else newest()
        if not source or not source.is_file():
            print("ไม่พบไฟล์ ให้กด export_faq.cmd ก่อน หรือลากไฟล์มาวางบน import_faq.cmd")
            return 1
        print(f"อ่านไฟล์ {source.name}")
        try:
            text = source.read_bytes().decode("utf-8-sig")
        except PermissionError:
            print("เปิดไฟล์ไม่ได้ กรุณาปิดไฟล์ใน Excel ก่อน")
            return 1
        except UnicodeDecodeError:
            print("ภาษาในไฟล์อ่านไม่ได้ ใน Excel ให้ บันทึกเป็น > CSV UTF-8 (คั่นด้วยจุลภาค) แล้วลองใหม่")
            return 1
        base.backup("before-expert-import")
        try:
            counts, report = take_back(base, text)
        except ValueError as error:
            print(error)
            return 1
        print(f"อนุมัติ {counts['approved']} ร่าง {counts['draft']} ตัดออก {counts['held']} "
              f"ไม่ได้แก้ {counts['skipped']}")
        print(*report, sep="\n")
        if counts["approved"]:
            print("\nข้อที่อนุมัติยังไม่ถึงผู้ใช้จริง หัวหน้าผู้ตรวจต้องสั่ง: knowledge.py release --by ชื่อ")
        return 0 if counts["approved"] + counts["draft"] + counts["held"] else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
