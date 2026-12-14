"""Choices offered by the engine must work exactly like typing them."""

from datetime import date

import pytest

from p6ri.adapters.memory import FixedClock
from p6ri.composition import build_gateway
from p6ri.presentation import line, view
from uc_fixture import repository


def chat():
    gateway = build_gateway(repository(), FixedClock(date(2026, 12, 8)))
    return lambda text: gateway.chat("u", text)


@pytest.mark.parametrize(("opening", "labels"), [
    ("สมาชิกกู้เงินจากกองทุนได้ไหม", ["เป็น", "ไม่เป็น", "ไม่แน่ใจ"]),
    ("บำนาญ", None),
    ("สวัสดี", None),
    ("เงินตอนออกจากงานมีอะไรมั่ง", ["ข้อ 1", "ข้อ 2"]),
    ("ผมจะได้บำนาญเท่าไร", ["ใช่", "ไม่ใช่"]),
])
def test_every_button_leads_somewhere_useful(opening, labels):
    first = chat()(opening)
    offered = view.choices(first)
    assert offered and (labels is None or [label for label, _ in offered] == labels)
    for _, value in offered:
        send = chat()
        send(opening)
        result = send(value)
        assert result["code"] not in ("out_of_scope", "no_match", "invalid_question"), (value, result)


def test_answer_has_no_buttons_and_component_order_is_fixed():
    result = chat()("บำนาญคืออะไร")
    assert [type(c).__name__ for c in view.components(result)] == ["Answer", "References"]
    assert "quickReply" not in line.messages(result)[-1]


def test_line_buttons_are_message_actions_on_the_last_message():
    built = line.messages(chat()("สมาชิกกู้เงินจากกองทุนได้ไหม"))
    assert [(i["action"]["type"], i["action"]["text"]) for i in built[-1]["quickReply"]["items"]] == [
        ("message", "เป็น"), ("message", "ไม่เป็น"), ("message", "ไม่แน่ใจ")]


def test_line_buttons_respect_limits():
    built = line.quick_reply([("ก" * 40, str(i)) for i in range(20)])
    assert len(built["items"]) == 13
    assert all(len(i["action"]["label"]) == 20 for i in built["items"])
