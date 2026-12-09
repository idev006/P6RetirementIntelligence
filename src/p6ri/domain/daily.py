"""When the daily round of unanswered questions is due. Pure rules, no clock and no database.

The round collects what users asked that the bot could not answer, reports it and prepares the drafters' batches
(scripts/daily_gaps.py). The system administrator sets the time and can start it at any moment.
A round that was started today (whatever its outcome) is not started again by the timer: no retry loops.
"""

from __future__ import annotations

from datetime import datetime, timedelta

STALE_MINUTES = 30  # a round "running" for longer than this is taken as lost, so that it cannot block the next one


def parse_time(value: object) -> str:
    """'6:5' and '06:05' are accepted, '06:05' is kept; anything else is refused."""
    text = str(value).strip()
    hours, sep, minutes = text.partition(":")
    if not sep or not hours.isdigit() or not minutes.isdigit() or not (0 <= int(hours) <= 23 and 0 <= int(minutes) <= 59):
        raise ValueError("time as HH:MM, 00:00 to 23:59")
    return f"{int(hours):02d}:{int(minutes):02d}"


def due(now: datetime, enabled: bool, at: str, last_started_day: str) -> bool:
    """True once a day, from the set time on, if the timer is on and no round has started today."""
    if not enabled or last_started_day == now.date().isoformat():
        return False
    return now.strftime("%H:%M") >= parse_time(at)


def next_run(now: datetime, enabled: bool, at: str, last_started_day: str) -> str:
    """Words for the screen: when the timer will start the next round."""
    if not enabled:
        return "ปิดการตั้งเวลา (เริ่มได้ด้วยปุ่ม \"รันตอนนี้\")"
    today = now.date().isoformat()
    if last_started_day != today and now.strftime("%H:%M") <= parse_time(at):
        return f"วันนี้ {at}"
    if last_started_day != today:
        return "เร็วๆ นี้ (เลยเวลาที่ตั้งแล้วและวันนี้ยังไม่ได้รัน)"
    return f"พรุ่งนี้ {at} ({(now + timedelta(days=1)).date().isoformat()})"
