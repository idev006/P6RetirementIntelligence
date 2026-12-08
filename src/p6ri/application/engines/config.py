"""Configuration commands (ORC-07). Reading is open; changing needs the system admin role.

config.list | config.preview k=v | config.set k=v | config.profile name=x
config.rollback | config.export | config.import json=...
"""

from __future__ import annotations

import json
from collections.abc import Mapping

from p6ri.application.config_service import ConfigService
from p6ri.domain.config import SCHEMA, SCHEMA_VERSION
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.theme import SYSTEM_ADMIN

_CHANGING = ("config.set", "config.profile", "config.rollback", "config.import")


class ConfigEngine:
    name = "config"
    commands = ("config.list", "config.preview", "config.export", *_CHANGING)

    def __init__(self, service: ConfigService, profiles: Mapping[str, Mapping]) -> None:
        self._service = service
        self._profiles = profiles

    def handle(self, command: Command) -> Reply:
        if command.name in _CHANGING and command.role != SYSTEM_ADMIN:
            return Reply(Kind.ERROR, "เฉพาะ system admin เท่านั้นที่เปลี่ยนค่าได้", "forbidden")
        try:
            return getattr(self, "_" + command.name.split(".")[1])(command)
        except ValueError as error:
            return Reply(Kind.ERROR, str(error), "invalid_config")

    def _list(self, command: Command) -> Reply:
        version, values = self._service.snapshot()
        rows = [f"{s.group} {key} = {json.dumps(values[key], ensure_ascii=False)}  ({s.label})"
                for key, s in sorted(SCHEMA.items(), key=lambda item: item[1].group)]
        data = {"version": str(version), "values": json.dumps(values, ensure_ascii=False)}
        return Reply(Kind.INFO, "\n".join([f"version {version}", *rows]), data=data)

    def _preview(self, command: Command) -> Reply:
        changes = self._service.preview(command.payload)
        rows = [f"{key}: {old} -> {new} ({SCHEMA[key].change})"
                for key, (old, new) in changes.items()]
        return Reply(Kind.INFO, "\n".join(rows) or "ไม่มีการเปลี่ยนแปลง", "preview")

    def _set(self, command: Command) -> Reply:
        if not command.payload:
            raise ValueError("nothing to set")
        self._service.publish(command.payload, command.role)
        return self._list(command)

    def _profile(self, command: Command) -> Reply:
        name = command.payload.get("name", "")
        if name not in self._profiles:
            raise ValueError(f"unknown profile; choose: {', '.join(self._profiles)}")
        self._service.publish(self._profiles[name], command.role)
        return self._list(command)

    def _rollback(self, command: Command) -> Reply:
        if not self._service.rollback(command.role):
            return Reply(Kind.ERROR, "ไม่มีเวอร์ชันก่อนหน้า", "no_previous_version")
        return self._list(command)

    def _export(self, command: Command) -> Reply:
        version, values = self._service.snapshot()  # the schema holds no secrets
        document = {"schema_version": SCHEMA_VERSION, "version": version, "values": values}
        return Reply(Kind.INFO, json.dumps(document, ensure_ascii=False), "export")

    def _import(self, command: Command) -> Reply:
        document = json.loads(command.payload.get("json", ""))
        if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("unsupported schema_version")
        self._service.publish(document["values"], command.role)
        return self._list(command)
