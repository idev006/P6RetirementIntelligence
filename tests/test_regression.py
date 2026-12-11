"""The judge of the regression run must itself judge correctly."""

from collections import Counter

import regression


def test_the_answer_key_for_pensions():
    assert regression.expected_right(35, 25, "ลาออก") == "pension"
    assert regression.expected_right(49, 24, "ลาออก") == "gratuity"
    assert regression.expected_right(49, 9, "ลาออก") == "none"
    assert regression.expected_right(50, 10, "ลาออก") == "pension"
    assert regression.expected_right(60, 9, "เกษียณ") == "gratuity"


def test_worse_means_down_for_good_measures_and_up_for_wrong_ones():
    before = {"found": 80.0, "wrong_answers": 1.0, "other": 50.0}
    assert regression.worse({"found": 79.0, "wrong_answers": 1.0}, before) == ["found"]
    assert regression.worse({"found": 79.8, "wrong_answers": 3.0}, before) == ["wrong_answers"]
    assert regression.worse({"found": 90.0, "wrong_answers": 0.0, "new": 1.0}, before) == []


def test_a_broken_gate_is_counted():
    suites = {"safety": {"counts": Counter(trap_not_declined=1)},
              "pension": {"counts": Counter(matrix_wrong=2)},
              "conversations": {"counts": Counter()}}
    found = dict(regression.gates(suites, [{"rule": "crash"}], {"passed": False}))
    assert (found["ระบบล่ม"], found["ตัดสินสิทธิบำนาญผิด"], found["ไม่ปฏิเสธคำถามล่อ"], found["เทสต์โค้ดไม่ผ่าน"]) == (1, 2, 1, 1)
