"""Usability trial of the FAQ screen (POC P03): a safe sandbox, and the result summary.

  trial.py prepare     make data/trial: a COPY of the knowledge base, its own state database,
                       the practice document and items, a head account and five trial accounts
                       (passwords in data/trial/accounts.txt, local only), observations.csv
  trial.py report [F]  summarise the observation sheet against the targets

The real knowledge base and accounts are never touched. Run the sandbox with trial.cmd.
"""

from __future__ import annotations

import csv
import io
import secrets
import shutil
import statistics
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.config_store import SqliteConfigStore  # noqa: E402
from p6ri.adapters.knowledge_db import KnowledgeBase  # noqa: E402
from p6ri.adapters.sqlite_store import Database  # noqa: E402
from p6ri.adapters.staff_store import SqliteStaff  # noqa: E402
from p6ri.application.config_service import ConfigService  # noqa: E402
from p6ri.composition import DATABASE_FILE, KNOWLEDGE_FILE, ai_policy  # noqa: E402
from p6ri.domain.faq import Evidence, FaqVersion, SearchEntry  # noqa: E402

TARGET_FOLDER = ROOT / "data" / "trial"
PORT = 8766  # not the real screen's, so the two cannot be mixed up
FACILITATOR = "ผู้ดำเนินการ"
PARTICIPANTS = 5
DOCUMENT = "เอกสารฝึกหัด (ข้อความสมมติ)"
TASKS = {  # code: (what the person does, counted in the independent-completion target)
    "T0": "เข้าสู่ระบบด้วยชื่อและรหัสผ่านที่ได้รับ",
    "T1": "ค้นหาคำถามเรื่องบัตรจอดรถ แล้วเปิดดู",
    "T2": "เพิ่มคำถามใหม่ตามบัตรงาน (คำตอบพร้อมแล้ว) พร้อมหลักฐาน และบันทึก",
    "T3": "แก้คำตอบของข้อที่เพิ่ง เพิ่ม แล้วบันทึก",
    "T4": "อนุมัติข้อที่ผู้ดำเนินการเขียนไว้ให้",
    "T5": "เลิกใช้ข้อที่เพิ่งเพิ่ม แล้วนำกลับมาใช้",
}
HEADER = ["ผู้เข้าร่วม", "งาน", "วินาที", "ทำเองสำเร็จ (Y/N)", "ขอความช่วยเหลือ (ครั้ง)", "ข้อผิดพลาด (ครั้ง)", "หมายเหตุ"]
MIN_COMPLETION = 0.90  # POC P03: at least 90% finish the sample on their own
MAX_MEDIAN_ADD = 180  # median at most 3 minutes for adding, once the answer is prepared
ADD_TASK = "T2"


def seed(base: KnowledgeBase) -> None:
    """Practice material in category C99: one item to find, five to approve (one each)."""
    base.add_document("practice", DOCUMENT, "0" * 64, "none")
    base.set_document_status("practice", "current", FACILITATOR)
    quote = "ข้อความสมมติสำหรับฝึกใช้งาน"
    items = [("C99-010", "ขอบัตรจอดรถสมมติได้ที่ไหน", "ขอบัตรจอดรถสมมติได้ที่ห้องธุรการ ชั้น 1 (ข้อความสมมติ)")]
    items += [(f"C99-00{n}", f"คำถามฝึกอนุมัติข้อที่ {n}", f"คำตอบฝึกหัดข้อที่ {n} (ข้อความสมมติ)")
              for n in range(1, PARTICIPANTS + 1)]
    for code, question, answer in items:
        base.register(SearchEntry(code, question, ()), "ฝึกหัด", 2)
        faq = FaqVersion(code, 0, answer, (Evidence(DOCUMENT, "ข้อ 1", quote, False),), "draft", date.min, None)
        base.add_version(faq, question, FACILITATOR)


def prepare(target: Path, source: Path, models: list[str]) -> dict[str, str]:
    """Build the sandbox and return the account passwords (name -> password)."""
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    shutil.copy(source, target / "knowledge.db")
    seed(KnowledgeBase(target / "knowledge.db"))
    database = Database(target / DATABASE_FILE)  # where the screen looks, from its own folder
    ConfigService(SqliteConfigStore(database), models).publish(
        {"studio.port": PORT, "studio.title": "จัดการ FAQ — ทดลองใช้ (ข้อมูลสำเนา)"}, "trial")
    staff, passwords = SqliteStaff(database), {}
    for name, role in [(FACILITATOR, "head"), *((f"ผู้ทดลอง {n}", "reviewer") for n in range(1, PARTICIPANTS + 1))]:
        passwords[name] = secrets.token_urlsafe(9)
        staff.add(name, role, passwords[name])
    rows = [{"ผู้เข้าร่วม": f"ผู้ทดลอง {n}", "งาน": task, "วินาที": "", "ทำเองสำเร็จ (Y/N)": "",
             "ขอความช่วยเหลือ (ครั้ง)": "", "ข้อผิดพลาด (ครั้ง)": "", "หมายเหตุ": ""}
            for n in range(1, PARTICIPANTS + 1) for task in TASKS]
    with open(target / "observations.csv", "w", encoding="utf-8-sig", newline="") as sheet:
        writer = csv.DictWriter(sheet, HEADER)
        writer.writeheader()
        writer.writerows(rows)
    (target / "accounts.txt").write_text(
        "บัญชีทดลอง (ใช้ในสำเนาเท่านั้น ห้ามนำไปใช้ที่อื่น และห้ามส่งเข้า Git)\n"
        + "\n".join(f"{name}\t{password}" for name, password in passwords.items()) + "\n", encoding="utf-8")
    return passwords


def summarize(text: str) -> tuple[str, bool]:
    """(report in Thai, whether both targets are met). Rows without a result are ignored."""
    done = [r for r in csv.DictReader(io.StringIO(text.lstrip("﻿")))
            if (r.get("ทำเองสำเร็จ (Y/N)") or "").strip().upper() in ("Y", "N")]
    if not done:
        return "ยังไม่มีผลบันทึกในตาราง", False
    lines = ["งาน | คน | ทำเองสำเร็จ | เวลากลาง (วินาที) | ขอช่วย | ผิดพลาด"]
    for code, label in TASKS.items():
        rows = [r for r in done if r["งาน"] == code]
        if not rows:
            continue
        ok = sum(r["ทำเองสำเร็จ (Y/N)"].strip().upper() == "Y" for r in rows)
        times = [float(r["วินาที"]) for r in rows if (r["วินาที"] or "").strip()]
        lines.append(f"{code} {label} | {len(rows)} | {ok}/{len(rows)} | "
                     f"{statistics.median(times):.0f} | {sum(int(r['ขอความช่วยเหลือ (ครั้ง)'] or 0) for r in rows)} | "
                     f"{sum(int(r['ข้อผิดพลาด (ครั้ง)'] or 0) for r in rows)}" if times else
                     f"{code} {label} | {len(rows)} | {ok}/{len(rows)} | - | - | -")
    rate = sum(r["ทำเองสำเร็จ (Y/N)"].strip().upper() == "Y" for r in done) / len(done)
    add_times = [float(r["วินาที"]) for r in done if r["งาน"] == ADD_TASK and (r["วินาที"] or "").strip()]
    median = statistics.median(add_times) if add_times else None
    met_rate, met_time = rate >= MIN_COMPLETION, median is not None and median <= MAX_MEDIAN_ADD
    lines += ["", f"ทำเองสำเร็จรวม {rate:.0%} (เป้า ≥{MIN_COMPLETION:.0%}) : {'ผ่าน' if met_rate else 'ไม่ผ่าน'}",
              "เวลากลางของการเพิ่มคำถาม " + (f"{median:.0f} วินาที (เป้า ≤{MAX_MEDIAN_ADD}) : "
                                             f"{'ผ่าน' if met_time else 'ไม่ผ่าน'}" if median is not None else "ไม่มีข้อมูล"),
              f"ผู้เข้าร่วมที่มีผล {len({r['ผู้เข้าร่วม'] for r in done})} คน จากเป้า {PARTICIPANTS} คน",
              "ผลนี้เป็นของผู้เข้าร่วมกลุ่มนี้เท่านั้น ไม่ใช่การรับรองว่าใช้ง่ายสำหรับทุกคน"]
    return "\n".join(lines), met_rate and met_time and len({r["ผู้เข้าร่วม"] for r in done}) >= PARTICIPANTS


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["prepare"]:
        passwords = prepare(TARGET_FOLDER, ROOT / KNOWLEDGE_FILE, ai_policy().models)
        print(f"เตรียมสภาพแวดล้อมทดลองแล้วที่ {TARGET_FOLDER}\nบัญชีและรหัสผ่านอยู่ในไฟล์ accounts.txt ในโฟลเดอร์นั้น "
              f"({len(passwords)} บัญชี)\nเริ่มใช้ด้วย trial.cmd (พอร์ต {PORT})")
        return 0
    if argv[:1] == ["report"]:
        source = Path(argv[1]) if len(argv) > 1 else TARGET_FOLDER / "observations.csv"
        report, met = summarize(source.read_text(encoding="utf-8-sig"))
        print(report)
        return 0 if met else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
