"""Conversation history, for analysis and for improving the FAQ. Data stays on this machine.

  questions.py            summary and a CSV (data/state/HISTORY.csv, ignored by Git)
  questions.py erase      remove every stored question
  questions.py forget ID  a person asks to be erased (their LINE user id)
"""

from __future__ import annotations

import collections
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.sqlite_store import Database, SqliteQuestions  # noqa: E402
from p6ri.composition import DATABASE_FILE, BangkokClock  # noqa: E402

ANSWERED = ("", "published", "unverified_preview", "references", "quote")


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    log = SqliteQuestions(Database(ROOT / DATABASE_FILE), BangkokClock())
    if argv[:1] == ["erase"]:
        print(f"erased {log.erase()}")
        return 0
    if argv[:1] == ["forget"] and len(argv) == 2:
        print(f"removed {log.forget_person(argv[1])} messages and the identity")
        return 0
    rows = log.history()
    target = ROOT / DATABASE_FILE.parent / "HISTORY.csv"
    with target.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["เวลา", "LINE user ID", "บทสนทนา", "ผู้ใช้พิมพ์", "ระบบตอบ", "ผลของระบบ", "FAQ"])
        for row in rows:  # a cell that a spreadsheet would run as a formula is kept as text
            writer.writerow([("'" + v) if v[:1] in "=+-@" else v for v in row])
    codes = collections.Counter(row[5] for row in rows)
    print(f"{len(rows)} turns, {len({r[1] for r in rows if r[1]})} identified users",
          dict(codes.most_common()))
    missed = [row[3] for row in rows if not row[6] and row[5].startswith("no_match")]
    for text, times in collections.Counter(missed).most_common(15):
        print(f"  ไม่มีคำตอบ {times}x: {text}")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
