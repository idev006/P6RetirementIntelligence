"""Command-line shell: parse a line, call the gateway, print. No business rules.

Commands contain a dot: <command> [key=value ...]   e.g.  answer.get faq_ids=DEMO-001
Any other line is a chat message.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterable
from typing import TextIO

from p6ri.gateway.api import Gateway
from p6ri.presentation.view import blocks, choices


def render(result: dict) -> str:
    """The developer UI also shows the result kind and code."""
    head = f"[{result['kind']}]" + (f" {result['code']}" if result["code"] else "")
    buttons = choices(result)
    shown = ["[ปุ่ม] " + " | ".join(label for label, _ in buttons)] if buttons else []
    return "\n".join([head, *blocks(result), *shown])


def run_line(gateway: Gateway, line: str, role: str = "") -> str:
    if "." not in line.split()[0]:  # a chat message, no quoting needed
        message = line.removeprefix("ask ").strip()
        return render(gateway.chat("shell", message))
    try:
        name, *args = shlex.split(line)
        payload = dict(arg.split("=", 1) for arg in args)
    except ValueError:
        return "usage: <command> [key=value ...]"
    return render(gateway.execute(name, payload, role))


def run(gateway: Gateway, source: Iterable[str], out: TextIO, role: str = "") -> None:
    for raw in source:
        line = raw.lstrip("﻿").strip()  # Windows pipes may prefix a BOM
        if line in {"exit", "quit"}:
            break
        if line:
            print(run_line(gateway, line, role), file=out, flush=True)
