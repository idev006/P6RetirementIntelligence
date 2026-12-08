"""CoreEngine (ORC-00): registers engines and dispatches commands. No business rules."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace

from p6ri.application.ports import Engine
from p6ri.domain.messages import Command, Kind, Reply

log = logging.getLogger(__name__)


class CoreEngine:
    def __init__(self, engines: Iterable[Engine],
                 settings: Callable[[], tuple[int, Mapping]] | None = None) -> None:
        self._settings = settings
        self._routes: dict[str, Engine] = {}
        for engine in engines:
            for name in engine.commands:
                if name in self._routes or name == "core.commands":
                    raise ValueError(f"command registered twice: {name}")
                self._routes[name] = engine

    def dispatch(self, command: Command) -> Reply:
        if command.name == "core.commands":
            return Reply(Kind.INFO, "\n".join(sorted(self._routes)))
        engine = self._routes.get(command.name)
        if engine is None:
            return Reply(Kind.ERROR, code="unknown_command")
        started = time.perf_counter()
        try:
            if self._settings:  # pin one configuration version for the whole request
                command = replace(command, config=self._settings()[1])
            reply = engine.handle(command)
            log.info("request=%s command=%s kind=%s code=%s ms=%d", command.request_id,
                     command.name, reply.kind.value, reply.code,
                     (time.perf_counter() - started) * 1000)
            return reply
        except Exception as exc:
            # Log the type only: messages may contain personal data.
            log.error("request=%s engine %s failed: %s", command.request_id, engine.name,
                      type(exc).__name__)
            return Reply(Kind.ERROR, code="engine_failure")
