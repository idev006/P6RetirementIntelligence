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
    assert regression.worse({"found": 79.0, "wrong_answers": 1.0, "other": 50.0}, before) == ["found"]
    assert regression.worse({"found": 79.8, "wrong_answers": 3.0, "other": 50.0}, before) == ["wrong_answers"]
    assert regression.worse({"found": 90.0, "wrong_answers": 0.0, "other": 50.0, "new": 1.0}, before) == []
    assert regression.worse({"found": 80.0, "wrong_answers": 1.0}, before) == ["other"]  # not measured at all


def test_a_broken_gate_is_counted():
    suites = {"safety": {"counts": Counter(trap_not_declined=1)},
              "pension": {"counts": Counter(matrix_wrong=2)},
              "conversations": {"counts": Counter()}}
    found = dict(regression.gates(suites, [{"rule": "crash"}], {"passed": False}))
    assert (found["ระบบล่ม"], found["ตัดสินสิทธิบำนาญผิด"], found["ไม่ปฏิเสธคำถามล่อ"], found["เทสต์โค้ดไม่ผ่าน"]) == (1, 2, 1, 1)


class _Gateway:
    def __init__(self, reply):
        self.chat = lambda who, text: reply


def _rules_broken_by(reply):
    bot = regression.Bot.__new__(regression.Bot)
    bot.gateway, bot.stages, bot.broken, bot.seconds, bot._base = _Gateway(reply), {}, [], [], None
    bot.say("u", "q")
    return [b["rule"] for b in bot.broken]


def test_a_crash_the_core_caught_is_still_a_crash():
    assert _rules_broken_by({"kind": "error", "code": "engine_failure", "text": "", "answers": []}) == ["crash"]


def test_a_verdict_without_the_trial_label_is_caught():
    reply = {"kind": "info", "code": "pension_verdict:pension", "text": "ได้บำนาญ", "answers": []}
    assert _rules_broken_by(reply) == ["unchecked_answer_without_label"]
