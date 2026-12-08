"""The one contract every shell and every automated scenario uses: plain data in and out."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from uuid import uuid4

from p6ri.domain.messages import Command
from p6ri.orchestration.core import CoreEngine


class Gateway:
    def __init__(self, core: CoreEngine) -> None:
        self._core = core

    def chat(self, user: str, message: str, request_id: str = "") -> dict:
        """What a user-facing UI needs: who is speaking and what they said."""
        return self.execute("chat", {"user": user, "q": message}, request_id=request_id)

    def theme(self) -> dict:
        """The appearance in force. A UI reads it once per reply."""
        return self.execute("theme.show")["data"]

    def execute(self, name: str, payload: Mapping[str, str] | None = None,
                role: str = "", request_id: str = "") -> dict:
        request_id = request_id or uuid4().hex[:12]
        reply = self._core.dispatch(Command(name, dict(payload or {}), role,
                                            request_id=request_id))
        return {
            "request_id": request_id,
            "kind": reply.kind.value,
            "text": reply.text,
            "code": reply.code,
            "answers": [{**asdict(a), "references": list(a.references), "links": list(a.links)}
                        for a in reply.answers],
            "candidates": [asdict(c) for c in reply.candidates],
            "trace": list(reply.trace),
            "choices": [asdict(c) for c in reply.choices],
            "data": dict(reply.data),
        }
