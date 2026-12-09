"""The daily round of unanswered questions: its schedule, "run now", and what happened last.

daily.status                 the settings (daily.*), when the timer will start the next round, the last rounds
daily.run                    start a round now (system administrator, or the head reviewer in the studio)
daily.tick                   called by the timer every half minute (system administrator only): starts a round if one is due

The time and the on/off switch are settings of the system administrator (config.set daily.time=06:00). The round itself
only collects, reports and prepares; it changes no FAQ. Writing answers is the drafters' work and goes on under D-18/D-19.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from p6ri.application.ports import JobRuns, JobRunner
from p6ri.domain.daily import due, next_run
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.staff import allowed
from p6ri.domain.theme import SYSTEM_ADMIN

JOB = "daily"
BANGKOK = timezone(timedelta(hours=7))


def _now() -> datetime:
    return datetime.now(BANGKOK).replace(microsecond=0, tzinfo=None)


class DailyEngine:
    name = "daily"
    commands = ("daily.status", "daily.run", "daily.tick")

    def __init__(self, jobs: JobRuns, runner: JobRunner, now: Callable[[], datetime] = _now) -> None:
        self._jobs, self._runner, self._now = jobs, runner, now

    def handle(self, command: Command) -> Reply:
        action = command.name.split(".")[1]
        if command.role != SYSTEM_ADMIN and not allowed(command.role, "daily_run" if action == "run" else "save"):
            return Reply(Kind.ERROR, "ไม่มีสิทธิ์ทำรายการนี้", "forbidden")
        config = command.config
        if action == "status":
            return self._status(config)
        if action == "tick":
            if command.role != SYSTEM_ADMIN:
                return Reply(Kind.ERROR, "ไม่มีสิทธิ์ทำรายการนี้", "forbidden")
            if not due(self._now(), bool(config.get("daily.enabled", False)), config.get("daily.time", "06:00"),
                       self._jobs.last_started_day(JOB)):
                return Reply(Kind.INFO, "", "not_due")
            return self._start(config, "schedule", "ตัวตั้งเวลา")
        return self._start(config, "manual", command.payload.get("by") or "ผู้ดูแลระบบ")

    def _start(self, config, trigger: str, by: str) -> Reply:
        run_id = self._jobs.start(JOB, trigger, by, self._now().isoformat())
        if run_id is None:
            return Reply(Kind.ERROR, "มีรอบที่กำลังทำงานอยู่ รอให้จบก่อน", "running")
        days, limit = int(config.get("daily.days", 1)), int(config.get("daily.limit", 40))

        def done(ok: bool, summary: str) -> None:
            self._jobs.finish(run_id, ok, summary, self._now().isoformat())

        try:
            self._runner.start(days, limit, done)
        except Exception as error:  # the round could not even start: say so, never leave it "running"
            self._jobs.finish(run_id, False, f"เริ่มไม่ได้: {type(error).__name__}", self._now().isoformat())
            return Reply(Kind.ERROR, "เริ่มรอบประจำวันไม่ได้", "failed")
        return Reply(Kind.INFO, "เริ่มรอบประจำวันแล้ว ดูผลที่ตารางด้านล่างอีกครู่", "ok", data={"id": run_id})

    def _status(self, config) -> Reply:
        enabled, at = bool(config.get("daily.enabled", False)), config.get("daily.time", "06:00")
        last = self._jobs.last_started_day(JOB)
        runs = self._jobs.recent(JOB, 10)
        now_text = next_run(self._now(), enabled, at, last)
        last_run = (f"{runs[0]['started'].replace('T', ' ')} {runs[0]['status']}: {runs[0]['summary']}" if runs else "ยังไม่เคยรัน")
        text = (f"ตัวตั้งเวลา: {'เปิด ' + at if enabled else 'ปิด'} | รอบถัดไป: {now_text} | "
                f"รวมย้อนหลัง {config.get('daily.days', 1)} วัน เตรียมไม่เกิน {config.get('daily.limit', 40)} ข้อ | รอบล่าสุด: {last_run}")
        return Reply(Kind.INFO, text, "ok", data={
            "enabled": enabled, "time": at, "limit": int(config.get("daily.limit", 40)), "days": int(config.get("daily.days", 1)),
            "next": now_text, "running": any(r["status"] == "running" for r in runs[:1]),
            "runs": runs})
