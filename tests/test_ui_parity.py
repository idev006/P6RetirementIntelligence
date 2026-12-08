"""Every UI shows the same content for the same conversation (ADR-021)."""

from datetime import date

import pytest

from p6ri.adapters.memory import FixedClock
from p6ri.composition import build_gateway
from p6ri.presentation import line, shell
from p6ri.presentation.view import blocks
from uc_fixture import repository

TURNS = ["สวัสดี", "บำนาญคืออะไร", "อ้างระเบียบอะไร", "เรื่องบำนาญ", "เพื่อนผมลาออกมีสิทธิไหม"]


@pytest.mark.parametrize("preview", [False, True])
def test_shell_and_line_show_the_same_blocks(preview):
    gateway = build_gateway(repository(), FixedClock(date(2026, 12, 8)), preview=preview)
    for turn in TURNS:
        result = gateway.chat("u", turn)
        shell_text = shell.render(result)
        line_text = "\n".join(line.render(result))
        for block in blocks(result):
            for row in filter(None, block.split("\n")):
                assert row in shell_text and row in line_text, (turn, row)
