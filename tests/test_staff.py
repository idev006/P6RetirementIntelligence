"""Staff accounts: first set-up, sign-in, the head's management, and what is never stored."""

import pytest

from p6ri.adapters.sqlite_store import Database
from p6ri.adapters.staff_store import SqliteStaff
from p6ri.application.engines.staff import StaffEngine
from p6ri.domain.messages import Command

GOOD = "รหัสผ่านทดสอบ-1"


class Time:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def desk(tmp_path):
    store = SqliteStaff(Database(tmp_path / "state.db"))
    clock = Time()
    engine = StaffEngine(store, clock)

    def call(action, auth="", /, **payload):
        return engine.handle(Command(f"staff.{action}", payload, auth))

    return store, call, clock, tmp_path


def test_the_first_account_is_the_head_and_set_up_works_only_once(desk):
    _, call, _, _ = desk
    assert call("status").data["setup"] == "1"
    assert call("setup", name="สมหญิง", password="short").kind == "error"
    assert call("setup", name="สมหญิง", password=GOOD).data["role"] == "head"
    assert call("status").data["setup"] == ""
    assert call("setup", name="คนอื่น", password=GOOD).code == "already"


def test_sign_in_checks_the_password_and_waits_after_repeated_mistakes(desk):
    _, call, clock, _ = desk
    call("setup", name="สมหญิง", password=GOOD)
    assert call("login", name="สมหญิง", password="ผิด").code == "bad_login"
    assert call("login", name="ไม่มีชื่อนี้", password=GOOD).code == "bad_login"
    assert call("login", name="สมหญิง", password=GOOD).data == {"name": "สมหญิง", "role": "head"}
    assert call("login", name="สมหญิง".upper(), password=GOOD).code == "ok"  # case does not matter
    for _ in range(5):
        call("login", name="สมหญิง", password="ผิด")
    assert call("login", name="สมหญิง", password=GOOD).code == "locked"  # even the right one waits
    clock.now += 61
    assert call("login", name="สมหญิง", password=GOOD).code == "ok"


def test_only_the_head_manages_accounts(desk):
    _, call, _, _ = desk
    call("setup", name="หัวหน้า", password=GOOD)
    for role in ("", "writer", "reviewer"):
        assert call("list", role).code == "forbidden"
        assert call("add", role, name="x", role_="writer", password=GOOD).code == "forbidden"
    assert call("add", "head", name="ผู้ตรวจ", role="reviewer", password=GOOD).code == "ok"
    assert call("add", "head", name="ผู้ตรวจ", role="writer", password=GOOD).kind == "error"  # same name
    assert call("add", "head", name="x", role="boss", password=GOOD).kind == "error"
    assert [u["role"] for u in call("list", "head").data["users"]] == ["head", "reviewer"]


def test_there_is_always_a_head_and_a_closed_account_cannot_sign_in(desk):
    _, call, _, _ = desk
    call("setup", name="หัวหน้า", password=GOOD)
    call("add", "head", name="ผู้ตรวจ", role="reviewer", password=GOOD)
    assert "อย่างน้อย 1 คน" in call("disable", "head", name="หัวหน้า").text
    assert "อย่างน้อย 1 คน" in call("role", "head", name="หัวหน้า", role="writer").text
    call("disable", "head", name="ผู้ตรวจ")
    assert call("login", name="ผู้ตรวจ", password=GOOD).code == "bad_login"
    assert call("who", name="ผู้ตรวจ").code == "unknown"
    call("enable", "head", name="ผู้ตรวจ")
    call("role", "head", name="ผู้ตรวจ", role="head")
    assert call("disable", "head", name="หัวหน้า").code == "ok"  # now there is another head


def test_passwords_can_be_reset_by_the_head_and_changed_by_their_owner(desk):
    _, call, _, _ = desk
    call("setup", name="หัวหน้า", password=GOOD)
    call("add", "head", name="ผู้ตรวจ", role="reviewer", password=GOOD)
    assert call("reset", "head", name="ผู้ตรวจ", password="สั้น").kind == "error"
    call("reset", "head", name="ผู้ตรวจ", password="รหัสใหม่ยาวพอ-2")
    assert call("login", name="ผู้ตรวจ", password=GOOD).code == "bad_login"
    assert call("password", "reviewer", name="ผู้ตรวจ", old="ผิด", new="อีกรหัสยาวพอ-3").kind == "error"
    assert call("password", "reviewer", name="ผู้ตรวจ", old="รหัสใหม่ยาวพอ-2", new="อีกรหัสยาวพอ-3").code == "ok"
    assert call("login", name="ผู้ตรวจ", password="อีกรหัสยาวพอ-3").code == "ok"
    assert call("password", "", name="ผู้ตรวจ", old="x", new="y").code == "forbidden"


def test_a_password_is_never_stored_as_typed(desk):
    store, call, _, tmp_path = desk
    call("setup", name="หัวหน้า", password=GOOD)
    raw = (tmp_path / "state.db").read_bytes()
    assert GOOD.encode() not in raw
    assert store.check("หัวหน้า", GOOD) and not store.check("หัวหน้า", GOOD + " ")
