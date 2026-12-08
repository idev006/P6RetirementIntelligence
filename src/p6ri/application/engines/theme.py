"""Theme commands: a convenient front to the theme settings of the central configuration.

The role comes from the trusted entry point that built the command, never from its payload.
"""

from __future__ import annotations

from p6ri.application.config_service import ConfigService
from p6ri.domain.config import effective_theme
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.theme import PRESETS, SYSTEM_ADMIN, customise


class ThemeEngine:
    name = "theme"
    commands = ("theme.list", "theme.show", "theme.publish", "theme.rollback")

    def __init__(self, service: ConfigService) -> None:
        self._service = service

    def handle(self, command: Command) -> Reply:
        if command.name == "theme.list":
            return Reply(Kind.INFO, "\n".join(PRESETS))
        if command.name == "theme.show":
            return self._current()
        if command.role != SYSTEM_ADMIN:
            return Reply(Kind.ERROR, "เฉพาะ system admin เท่านั้นที่เปลี่ยนธีมได้", "forbidden")
        if command.name == "theme.rollback":
            if not self._service.rollback(command.role, "theme."):
                return Reply(Kind.ERROR, "ไม่มีเวอร์ชันก่อนหน้า", "no_previous_version")
            return self._current()
        changes = {k: v for k, v in command.payload.items() if k != "name"}
        name = command.payload.get("name", "")
        try:
            customise(name, changes)  # reason codes for the admin
        except ValueError as error:
            return Reply(Kind.ERROR, f"ธีมไม่ถูกต้อง: {error}", str(error))
        self._service.publish({"theme.name": name, "theme.title": changes.get("title", ""),
                               "theme.primary": changes.get("primary", "")}, command.role)
        return self._current()

    def _current(self) -> Reply:
        version, values = self._service.snapshot()
        data = {**effective_theme(values).as_dict(), "version": str(version)}
        return Reply(Kind.INFO, " ".join(f"{k}={v}" for k, v in data.items()), data=data)
