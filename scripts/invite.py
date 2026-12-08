"""Let someone new use the test bot with a code they type once in the LINE chat.

  invite.py new [--uses N]    make a code (one person unless N is given) and show it once
  invite.py status            how many people were let in
  invite.py revoke            cancel open codes and remove everyone let in by a code

The running bot sees changes at once. Codes are kept only as hashes in the local database.
"""

from __future__ import annotations

import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.sqlite_store import Database, SqliteGuests  # noqa: E402
from p6ri.composition import DATABASE_FILE  # noqa: E402

LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # nothing that reads like another sign


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    guests = SqliteGuests(Database(ROOT / DATABASE_FILE))
    if argv[:1] == ["new"]:
        uses = int(argv[argv.index("--uses") + 1]) if "--uses" in argv[:-1] else 1
        code = "P6-" + "".join(secrets.choice(LETTERS) for _ in range(6))
        guests.invite(code, uses)
        print(f"รหัสเชิญ: {code}  (ใช้ได้ {uses} คน)")
    elif argv == ["status"]:
        print(f"เข้ามาด้วยรหัสเชิญแล้ว {guests.count()} คน")
    elif argv == ["revoke"]:
        print(f"ถอนรหัสทั้งหมด และนำออก {guests.revoke()} คน")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
