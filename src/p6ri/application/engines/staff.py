"""Staff accounts of the FAQ studio: first set-up, sign-in, and the head's account management.

staff.status                         is the first head account still to be made?
staff.setup name= password=          the very first account; becomes head; only while none exist
staff.login name= password=          reply data: name, role   (a wrong guess several times waits a minute)
staff.who name=                      the current role of an active account (asked on each request)
staff.list | add | role | reset | enable | disable | password
Everything but status, setup, login and who needs the role asked for in domain/staff.py.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from p6ri.application.ports import StaffDirectory
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.staff import LOCK_SECONDS, MAX_FAILURES, NEEDS, ROLES, allowed, password_problem


SECRETS = ("password", "old", "new")  # kept exactly as typed


def _ok(text: str = "", **data) -> Reply:
    return Reply(Kind.INFO, text, "ok", data=data)


def _no(text: str, code: str = "refused") -> Reply:
    return Reply(Kind.ERROR, text, code)


class StaffEngine:
    name = "staff"
    commands = ("staff.status", "staff.setup", "staff.login", "staff.who", "staff.list", "staff.add",
                "staff.role", "staff.reset", "staff.enable", "staff.disable", "staff.password")

    def __init__(self, directory: StaffDirectory, clock: Callable[[], float] = time.monotonic) -> None:
        self._staff = directory
        self._clock = clock
        self._failures: dict[str, tuple[int, float]] = {}

    def handle(self, command: Command) -> Reply:
        action = command.name.split(".")[1]
        p = {k: v if k in SECRETS else v.strip() for k, v in command.payload.items()}
        if action == "status":
            return _ok(setup="1" if self._staff.count() == 0 else "", roles=ROLES, needs=NEEDS)
        if action == "setup":
            return self._setup(p)
        if action == "login":
            return self._login(p)
        if action == "who":
            found = self._staff.role_of(p.get("name", ""))
            return _ok(name=found[0], role=found[1]) if found else _no("ไม่พบบัญชี", "unknown")
        if action == "password":
            return self._own_password(command, p)
        if not allowed(command.role, "users"):
            return _no("เฉพาะหัวหน้าผู้ตรวจจัดการบัญชีได้", "forbidden")
        if action == "list":
            return _ok(users=self._staff.listing(), roles=ROLES)
        return self._manage(action, p)

    def _setup(self, p: dict) -> Reply:
        if self._staff.count():
            return _no("ตั้งค่าครั้งแรกไปแล้ว", "already")
        return self._create(p, "head", "สร้างบัญชีหัวหน้าผู้ตรวจแล้ว")

    def _create(self, p: dict, role: str, done: str) -> Reply:
        name, password = p.get("name", ""), p.get("password", "")
        if not name or len(name) > 60:
            return _no("กรุณาใส่ชื่อ (ไม่เกิน 60 ตัวอักษร)")
        if role not in ROLES:
            return _no("ไม่รู้จักบทบาทนี้")
        if problem := password_problem(password):
            return _no(problem)
        try:
            self._staff.add(name, role, password)
        except ValueError as error:
            return _no(str(error))
        return _ok(done, name=name, role=role)

    def _login(self, p: dict) -> Reply:
        name = p.get("name", "")
        count, until = self._failures.get(name.casefold(), (0, 0.0))
        if count >= MAX_FAILURES and self._clock() < until:
            return _no(f"ใส่รหัสผ่านผิดหลายครั้ง กรุณารอ {LOCK_SECONDS} วินาทีแล้วลองใหม่", "locked")
        found = self._staff.check(name, p.get("password", ""))
        if not found:
            self._failures[name.casefold()] = (count + 1, self._clock() + LOCK_SECONDS)
            return _no("ชื่อหรือรหัสผ่านไม่ถูกต้อง (หรือบัญชีถูกปิด)", "bad_login")
        self._failures.pop(name.casefold(), None)
        return _ok(name=found[0], role=found[1])

    def _own_password(self, command: Command, p: dict) -> Reply:
        if command.role not in ROLES or not p.get("name"):
            return _no("กรุณาเข้าสู่ระบบก่อน", "forbidden")
        if not self._staff.check(p["name"], p.get("old", "")):
            return _no("รหัสผ่านเดิมไม่ถูกต้อง")
        if problem := password_problem(p.get("new", "")):
            return _no(problem)
        self._staff.set_password(p["name"], p["new"])
        return _ok("เปลี่ยนรหัสผ่านแล้ว")

    def _manage(self, action: str, p: dict) -> Reply:
        name = p.get("name", "")
        if action == "add":
            return self._create(p, p.get("role", ""), "เพิ่มบัญชีแล้ว")
        if not any(u["name"].casefold() == name.casefold() for u in self._staff.listing()):
            return _no("ไม่พบชื่อนี้", "unknown")
        last_head = [h.casefold() for h in self._staff.heads()] == [name.casefold()]
        try:
            if action == "role":
                if p.get("role") not in ROLES:
                    return _no("ไม่รู้จักบทบาทนี้")
                if last_head and p["role"] != "head":
                    return _no("ต้องมีหัวหน้าผู้ตรวจอย่างน้อย 1 คน")
                self._staff.set_role(name, p["role"])
                return _ok("เปลี่ยนบทบาทแล้ว")
            if action == "reset":
                if problem := password_problem(p.get("password", "")):
                    return _no(problem)
                self._staff.set_password(name, p["password"])
                return _ok("ตั้งรหัสผ่านใหม่แล้ว")
            if action == "disable":
                if last_head:
                    return _no("ต้องมีหัวหน้าผู้ตรวจอย่างน้อย 1 คน")
                self._staff.set_active(name, False)
                return _ok("ปิดบัญชีแล้ว")
            self._staff.set_active(name, True)
            return _ok("เปิดบัญชีแล้ว")
        except ValueError as error:
            return _no(str(error))
