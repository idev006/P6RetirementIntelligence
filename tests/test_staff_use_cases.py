"""docs/design/USE_CASES_STAFF.md stays true: what it calls done has tests, and the tests exist."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs" / "design" / "USE_CASES_STAFF.md").read_text(encoding="utf-8")
STATUSES = ("ทำแล้ว", "ยังไม่ทำ")


def cases():
    """id -> (status line, referenced tests) for each '### SUnn' block."""
    found = {}
    for block in re.split(r"(?m)^### ", DOC)[1:]:
        match = re.match(r"(SU\d+)", block)
        if match:
            status = re.search(r"\*\*สถานะ:\*\*\s*(.+)", block)
            tests = re.search(r"\*\*ทดสอบ:\*\*(.*)", block)
            refs = re.findall(r"`([^`]+::[^`]+)`", tests.group(1) if tests else "")
            found[match.group(1)] = (status.group(1) if status else "", refs)
    return found


def exists(ref: str) -> bool:
    path, _, name = ref.partition("::")
    file = ROOT / path
    if not file.is_file():
        return False
    text = file.read_text(encoding="utf-8")
    if path.endswith(".py"):
        return re.search(rf"def {re.escape(name)}\(", text) is not None
    return re.search(rf"it\((['\"`]){re.escape(name)}\1", text) is not None  # a Vitest title


def test_every_staff_use_case_has_a_status_and_the_numbering_has_no_gaps():
    found = cases()
    assert list(found) == [f"SU{n:02d}" for n in range(1, len(found) + 1)]
    for code, (status, _) in found.items():
        assert status.startswith(STATUSES), f"{code}: status must start with one of {STATUSES}"


def test_what_is_called_done_has_tests_and_every_test_named_exists():
    for code, (status, refs) in cases().items():
        if status.startswith("ทำแล้ว") and code not in ("SU05",):  # SU05 is a command-line recovery, said so in the text
            assert refs, f"{code} is called done but names no test"
        for ref in refs:
            assert exists(ref), f"{code}: no such test {ref}"


def test_what_is_called_not_done_names_no_test():
    for code, (status, refs) in cases().items():
        if status.startswith("ยังไม่ทำ"):
            assert not refs, f"{code}: not done, yet it lists tests"
