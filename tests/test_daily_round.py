"""The daily round: schedule, run now, once a day, who may. All content is made up."""

from datetime import datetime

import pytest

from p6ri.adapters.sqlite_store import Database, SqliteJobRuns
from p6ri.application.engines.daily import DailyEngine
from p6ri.composition import build_gateway
from p6ri.domain import daily
from p6ri.domain.theme import SYSTEM_ADMIN
from p6ri.domain.config import DEFAULTS, validate


class FakeRunner:
    def __init__(self, ok=True, summary="เตรียม 3 ข้อ", finish=True):
        self.calls, self.ok, self.summary, self.finish = [], ok, summary, finish
        self.pending = None

    def start(self, days, limit, done):
        self.calls.append((days, limit))
        if self.finish:
            done(self.ok, self.summary)
        else:
            self.pending = done


class Clock:
    def __init__(self, at):
        self.at = datetime.fromisoformat(at)

    def __call__(self):
        return self.at


@pytest.fixture
def rig(tmp_path):
    jobs = SqliteJobRuns(Database(tmp_path / "state.db"))
    runner, clock = FakeRunner(), Clock("2026-12-10T05:00:00")
    gateway = build_gateway(daily=(jobs, runner))
    # a gateway pins the settings of each request: the engine is also driven directly with the settings it would be given
    return jobs, runner, clock, DailyEngine(jobs, runner, clock)


def command(name, role=SYSTEM_ADMIN, **config):
    from p6ri.domain.messages import Command
    return Command(name, {"by": "หัวหน้า"}, role=role, config=config)


def test_times_are_taken_as_hh_mm_and_the_timer_is_due_once_a_day_from_the_set_time():
    assert daily.parse_time("6:5") == "06:05" and daily.parse_time("23:59") == "23:59"
    for bad in ("24:00", "6", "ab:cd", "12:60", ""):
        with pytest.raises(ValueError):
            daily.parse_time(bad)
    at = datetime(2026, 12, 10, 6, 0)
    assert daily.due(at, True, "06:00", "2026-12-09") and not daily.due(at, False, "06:00", "2026-12-09")
    assert not daily.due(datetime(2026, 12, 10, 5, 59), True, "06:00", "2026-12-09")
    assert not daily.due(at, True, "06:00", "2026-12-10")  # already started today, whatever its outcome
    assert "06:00" in daily.next_run(datetime(2026, 12, 10, 5, 0), True, "06:00", "2026-12-09")
    assert "พรุ่งนี้" in daily.next_run(at, True, "06:00", "2026-12-10") and "ปิด" in daily.next_run(at, False, "06:00", "")


def test_the_settings_of_the_round_are_checked_and_change_only_through_the_administrator(rig):
    assert validate({"daily.time": "7:30", "daily.enabled": "true", "daily.limit": "25"}, DEFAULTS, DEFAULTS["ai.models"]) == {"daily.time": "07:30", "daily.enabled": True, "daily.limit": 25}
    for bad in ({"daily.time": "25:00"}, {"daily.limit": "0"}, {"daily.days": "30"}):
        with pytest.raises(ValueError):
            validate(bad, DEFAULTS, DEFAULTS["ai.models"])


def test_run_now_starts_a_round_with_the_settings_and_records_how_it_ended(rig):
    jobs, runner, _, engine = rig
    reply = engine.handle(command("daily.run", **{"daily.limit": 25, "daily.days": 3}))
    assert reply.code == "ok" and runner.calls == [(3, 25)]
    last = jobs.recent("daily", 1)[0]
    assert (last["trigger"], last["by"], last["status"], last["summary"]) == ("manual", "หัวหน้า", "ok", "เตรียม 3 ข้อ")
    status = engine.handle(command("daily.status")).data
    assert status["runs"][0]["status"] == "ok" and status["next"]


def test_a_second_round_cannot_start_while_one_runs_and_a_lost_one_does_not_block_forever(rig, tmp_path):
    jobs, _, clock, engine = rig
    slow = FakeRunner(finish=False)
    engine = DailyEngine(jobs, slow, clock)
    assert engine.handle(command("daily.run")).code == "ok"
    assert engine.handle(command("daily.run")).code == "running"  # still running
    clock.at = datetime.fromisoformat("2026-12-10T06:00:00")  # 60 minutes later: it was lost
    assert engine.handle(command("daily.run")).code == "ok"
    assert [r["status"] for r in jobs.recent("daily", 2)] == ["running", "failed"]
    slow.pending(True, "จบช้า")  # the late answer of the lost round does not rewrite the finished record
    assert jobs.recent("daily", 2)[1]["status"] == "failed"


def test_the_timer_starts_one_round_a_day_only_when_on_and_a_failure_is_not_retried(rig):
    jobs, runner, clock, engine = rig
    on = {"daily.enabled": True, "daily.time": "06:00"}
    assert engine.handle(command("daily.tick", **on)).code == "not_due"  # 05:00, before the time
    clock.at = datetime.fromisoformat("2026-12-10T06:00:30")
    assert engine.handle(command("daily.tick", **{"daily.enabled": False, "daily.time": "06:00"})).code == "not_due"
    runner.ok, runner.summary = False, "ไม่สำเร็จ: ตัวอย่าง"
    assert engine.handle(command("daily.tick", **on)).code == "ok" and len(runner.calls) == 1
    assert jobs.recent("daily", 1)[0]["trigger"] == "schedule" and jobs.recent("daily", 1)[0]["status"] == "failed"
    clock.at = datetime.fromisoformat("2026-12-10T09:00:00")
    assert engine.handle(command("daily.tick", **on)).code == "not_due" and len(runner.calls) == 1  # no retry loop
    clock.at = datetime.fromisoformat("2026-12-11T06:01:00")
    assert engine.handle(command("daily.tick", **on)).code == "ok" and len(runner.calls) == 2  # the next day, again


def test_who_may_see_run_and_tick(rig):
    _, runner, _, engine = rig
    for role in ("writer", "reviewer", "head", SYSTEM_ADMIN):
        assert engine.handle(command("daily.status", role=role)).code == "ok"
    for role in ("", "writer", "reviewer", "stranger"):
        assert engine.handle(command("daily.run", role=role)).code == "forbidden"
    assert engine.handle(command("daily.tick", role="head", **{"daily.enabled": True})).code == "forbidden"
    assert not runner.calls
    assert engine.handle(command("daily.run", role="head")).code == "ok"  # the head presses the button in the studio


def test_a_runner_that_cannot_start_is_recorded_not_left_running(rig):
    jobs, _, clock, _ = rig

    class Broken:
        def start(self, *args):
            raise OSError("no python")

    engine = DailyEngine(jobs, Broken(), clock)
    assert engine.handle(command("daily.run")).code == "failed"
    assert jobs.recent("daily", 1)[0]["status"] == "failed"
    assert engine.handle(command("daily.run")).code == "failed"  # not blocked by a round stuck as running


def test_the_job_can_say_how_it_ended_itself_when_the_process_that_started_it_is_gone(rig):
    jobs, _, clock, _ = rig
    slow = DailyEngine(jobs, FakeRunner(finish=False), clock)
    slow.handle(command("daily.run"))
    jobs.finish_latest("daily", True, "เตรียม 5 ข้อ", "2026-12-10T05:03:00")
    last = jobs.recent("daily", 1)[0]
    assert (last["status"], last["summary"], last["finished"]) == ("ok", "เตรียม 5 ข้อ", "2026-12-10T05:03:00")
    jobs.finish_latest("daily", False, "อีกครั้ง", "2026-12-10T05:04:00")  # nothing is running: nothing is rewritten
    assert jobs.recent("daily", 1)[0]["status"] == "ok"
    status = slow.handle(command("daily.status")).text
    assert "ตัวตั้งเวลา" in status and "เตรียม 5 ข้อ" in status  # the admin shell shows words, not data
