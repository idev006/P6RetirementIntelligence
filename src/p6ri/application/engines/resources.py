"""Control centre (ADR-020): ask every collector, keep the last reading, say what needs attention.

resource.show [group=RES-03]     system admin only. A collector that fails never hides the others;
its previous reading is shown as STALE with its old time.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime

from p6ri.application.ports import ResourceCollector
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.resources import CRITICAL, GROUPS, OK, STALE, UNKNOWN, WARN, Measure, unknown
from p6ri.domain.theme import SYSTEM_ADMIN


class ResourceEngine:
    name = "resources"
    commands = ("resource.show",)

    def __init__(self, collectors: Sequence[ResourceCollector] = (),
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._collectors = tuple(collectors)
        self._now = now
        self._last: dict[int, list[Measure]] = {}

    def measures(self) -> list[Measure]:
        found: list[Measure] = []
        for number, collector in enumerate(self._collectors):
            try:
                at = self._now().isoformat(timespec="seconds")
                self._last[number] = [replace(m, at=at) for m in collector.collect()]
                found += self._last[number]
            except Exception as error:  # a broken source must not take the screen with it
                reason = f"เก็บค่าไม่ได้ ({type(error).__name__})"
                previous = self._last.get(number)
                found += ([replace(m, status=STALE, note=reason) for m in previous] if previous
                          else [unknown(collector.group, collector.name, reason)])
        return found

    def handle(self, command: Command) -> Reply:
        if command.role != SYSTEM_ADMIN:
            return Reply(Kind.ERROR, "เฉพาะ system admin เท่านั้นที่ดูทรัพยากรได้", "forbidden")
        wanted = command.payload.get("group", "")
        if wanted and wanted not in GROUPS:
            return Reply(Kind.ERROR, f"ไม่มีกลุ่ม {wanted}", "unknown_group")
        found = self.measures()
        counts = {s: sum(m.status == s for m in found) for s in (CRITICAL, WARN, STALE, UNKNOWN, OK)}
        lines = ["สรุป " + "  ".join(f"{s} {n}" for s, n in counts.items())]
        alerts = [m for m in found if m.status in (CRITICAL, WARN, STALE)]
        lines += ["ต้องดูแล:"] + [f"  ! {_line(m)}" for m in alerts] if alerts else ["ไม่มีเรื่องเตือน"]
        for group, label in GROUPS.items():
            if wanted and group != wanted:
                continue
            rows = [m for m in found if m.group == group]
            lines.append(f"{group} {label}")
            lines += [f"  {_line(m)}  @{m.at[11:]}" if m.at else f"  {_line(m)}" for m in rows] \
                or ["  UNKNOWN  ยังไม่มีตัวเก็บค่า"]
        return Reply(Kind.INFO, "\n".join(lines), "resources",
                     data={k: str(v) for k, v in counts.items()})


def _line(m: Measure) -> str:
    value = "-" if m.value is None else f"{m.value:g}" if isinstance(m.value, float) else str(m.value)
    return f"{m.status:8} {m.name}: {value} {m.unit}".rstrip() + (f" ({m.note})" if m.note else "")
