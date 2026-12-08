"""Read, change and roll back the central configuration. Every change is a new version."""

from __future__ import annotations

from collections.abc import Collection, Mapping

from p6ri.application.ports import ConfigStore
from p6ri.domain.config import DEFAULTS, validate


class ConfigService:
    def __init__(self, store: ConfigStore, approved_models: Collection[str]) -> None:
        self._store = store
        self.approved_models = tuple(approved_models)

    def snapshot(self) -> tuple[int, dict]:
        """One consistent version; a request uses it from start to end."""
        history = self._store.history()
        values = history[-1]["values"] if history else {}
        return len(history), {**DEFAULTS, **{k: v for k, v in values.items() if k in DEFAULTS}}

    def preview(self, changes: Mapping[str, object]) -> dict[str, tuple[object, object]]:
        _, current = self.snapshot()
        parsed = validate(changes, current, self.approved_models)
        return {k: (current[k], v) for k, v in parsed.items() if current[k] != v}

    def publish(self, changes: Mapping[str, object], actor: str) -> int:
        version, current = self.snapshot()
        parsed = validate(changes, current, self.approved_models)
        return self._store.append(version, {**current, **parsed}, actor, "publish")

    def rollback(self, actor: str, prefix: str = "") -> bool:
        """Undo the last change among settings that start with prefix."""
        def part(values: Mapping) -> dict:
            return {k: v for k, v in values.items() if k.startswith(prefix)}

        stack = [part(DEFAULTS)]
        for entry in self._store.history():
            state = part({**DEFAULTS, **entry["values"]})
            if entry["action"] == "rollback" and len(stack) > 1 and state == stack[-2]:
                stack.pop()
            elif state != stack[-1]:
                stack.append(state)
        if len(stack) < 2:
            return False
        version, current = self.snapshot()
        self._store.append(version, {**current, **stack[-2]}, actor, "rollback")
        return True
