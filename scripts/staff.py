"""Staff accounts of the FAQ studio, from the server's command line (for when the head forgot a password).

  staff.py list                 who has an account and which role
  staff.py reset NAME           ask for a new password for NAME and open the account again
  staff.py head NAME            make NAME a head (the account must exist)

Whoever can run this on the computer holds the data already, so it asks for nothing more.
Passwords are typed at a hidden prompt, never given on the command line.
"""

from __future__ import annotations

import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.sqlite_store import Database  # noqa: E402
from p6ri.adapters.staff_store import SqliteStaff  # noqa: E402
from p6ri.composition import DATABASE_FILE  # noqa: E402
from p6ri.domain.staff import ROLES, password_problem  # noqa: E402


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    staff = SqliteStaff(Database(ROOT / DATABASE_FILE))
    command, name = (argv + ["", ""])[:2]
    if command == "list":
        for user in staff.listing():
            print(f"{user['name']}  {ROLES[user['role']]}  {'' if user['active'] else '(ปิดบัญชี)'}")
        return 0
    if command in ("reset", "head") and name:
        if not any(u["name"].casefold() == name.casefold() for u in staff.listing()):
            print("ไม่พบชื่อนี้ (ดูรายชื่อด้วย staff.py list)")
            return 1
        if command == "head":
            staff.set_role(name, "head")
            print("เปลี่ยนเป็นหัวหน้าผู้ตรวจแล้ว")
            return 0
        password = getpass.getpass("รหัสผ่านใหม่: ")
        if problem := password_problem(password):
            print(problem)
            return 1
        if getpass.getpass("พิมพ์อีกครั้ง: ") != password:
            print("รหัสผ่านสองครั้งไม่ตรงกัน")
            return 1
        staff.set_password(name, password)
        staff.set_active(name, True)
        print("ตั้งรหัสผ่านใหม่แล้ว")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
