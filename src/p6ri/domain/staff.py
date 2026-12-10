"""Who may do what in the FAQ studio. One list, used by the engines and sent to the screen.

Three roles, each able to do what the one before it can. Keeping it this small is deliberate:
staff are few and not technical (blueprint §7 separates author, reviewer and head).
"""

from __future__ import annotations

ROLES = {"writer": "เจ้าหน้าที่", "reviewer": "ผู้ตรวจ", "head": "หัวหน้าผู้ตรวจ"}
RANK = {role: n for n, role in enumerate(ROLES, 1)}
NEEDS = {  # action -> the lowest role allowed. Anything not listed is open to every signed-in person.
    "save": "writer", "document_add": "writer",
    "approve": "reviewer", "return": "reviewer", "remove": "reviewer", "restore": "reviewer",
    "open_evidence": "reviewer", "resolve": "reviewer", "lesson": "reviewer", "daily_run": "head",
    "publish": "head", "certify": "head", "users": "head",
}
MIN_PASSWORD = 8
MAX_FAILURES = 5  # wrong passwords for one name before it waits
LOCK_SECONDS = 60


def allowed(role: str, action: str) -> bool:
    return role in RANK and RANK[role] >= RANK[NEEDS.get(action, "writer")]


def password_problem(password: str) -> str:
    """Why a password is refused, in Thai; empty when it is fine."""
    if len(password) < MIN_PASSWORD:
        return f"รหัสผ่านต้องยาวอย่างน้อย {MIN_PASSWORD} ตัวอักษร"
    if password.strip() != password:
        return "รหัสผ่านต้องไม่ขึ้นต้นหรือลงท้ายด้วยช่องว่าง"
    return ""
