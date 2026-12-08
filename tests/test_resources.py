"""Control centre (P17): honest about what it cannot read, loud about what is wrong."""

import json
import sys
from datetime import datetime

import pytest

from p6ri.adapters.openrouter import billed_this_month
from p6ri.adapters.resource_collectors import AiSpend, Backups, NotConnected, Stores, VoiceModels
from p6ri.adapters.speech_worker import WorkerSpeech
from p6ri.adapters.sqlite_store import Database
from p6ri.application.engines.resources import ResourceEngine
from p6ri.composition import build_gateway
from p6ri.domain.resources import CRITICAL, OK, STALE, UNKNOWN, WARN, Measure, judged
from p6ri.domain.theme import SYSTEM_ADMIN


class Source:
    group, name = "RES-03", "ที่เก็บสมมติ"

    def __init__(self, *values):
        self.values = list(values)

    def collect(self):
        value = self.values.pop(0)
        if value is None:
            raise OSError("gone")
        return [Measure(self.group, self.name, float(value), "%", judged(value, 80, 90))]


class Ledger:
    limit = 10.0

    def __init__(self, used):
        self._used = used

    def used(self):
        return self._used


def show(*collectors, role=SYSTEM_ADMIN, **payload):
    return build_gateway(resources=collectors).execute("resource.show", payload, role)


def test_only_the_administrator_sees_resources():
    assert show(Source(10), role="")["code"] == "forbidden"
    assert show(group="RES-99")["code"] == "unknown_group"


def test_exhaustion_is_raised_to_the_top():
    reply = show(Source(95))
    assert reply["data"][CRITICAL] == "1" and "! CRITICAL" in reply["text"]
    assert [judged(v, 80, 90) for v in (79, 80, 90)] == [OK, WARN, CRITICAL]


def test_a_failing_source_is_unknown_first_and_stale_with_its_old_time_afterwards():
    times = iter(datetime(2026, 1, 1, hour) for hour in (8, 9, 10))
    engine = ResourceEngine([Source(None, 50, None)], lambda: next(times))
    assert [m.status for m in engine.measures()] == [UNKNOWN]
    assert engine.measures()[0].status == OK
    stale = engine.measures()[0]
    assert stale.status == STALE and stale.value == 50 and stale.at.startswith("2026-01-01T09")


def test_a_source_can_be_replaced_without_touching_the_centre_and_gaps_are_named():
    reply = show(NotConnected("RES-07", "โควตาสมมติ", "ยังไม่เชื่อมต่อ"), group="RES-07")
    assert "UNKNOWN" in reply["text"] and "RES-03" not in reply["text"]
    assert "RES-05 เครือข่าย\n  UNKNOWN" in show()["text"]


def test_spend_is_compared_with_what_the_provider_billed():
    by_name = lambda found: {m.name: m for m in found}
    gap = by_name(AiSpend(Ledger(1.0), lambda: 1.5).collect())["ส่วนต่างจากบัญชีของเรา"]
    assert gap.value == 0.5 and gap.status == WARN
    assert AiSpend(Ledger(9.5)).collect()[0].status == CRITICAL
    assert AiSpend(Ledger(1.0), lambda: 1 / 0).collect()[1].status == UNKNOWN


def test_the_billed_amount_is_read_with_a_get_request_only():
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self):
            return json.dumps({"data": {"usage_monthly": 0.25}}).encode()

    seen = []
    opener = lambda request, timeout: seen.append(request) or Response()
    assert billed_this_month("not-a-real-key", opener=opener) == 0.25
    assert seen[0].get_method() == "GET" and seen[0].data is None


def test_stores_report_the_queue_without_changing_anything(tmp_path):
    state = tmp_path / "state.db"
    Database(state)
    before = state.read_bytes()
    found = {m.name: m for m in Stores(state, tmp_path / "missing.db").collect()}
    assert found["ข้อความรอประมวลผล"].value == 0 and found["ฐานความรู้"].status == UNKNOWN
    assert state.read_bytes() == before


def test_missing_voice_model_and_missing_backup_are_critical(tmp_path):
    assert VoiceModels(tmp_path, "th_m_1").collect()[0].status == CRITICAL
    assert Backups(tmp_path).collect()[0].status == CRITICAL
    (tmp_path / "a.db").write_bytes(b"x")
    later = (tmp_path / "a.db").stat().st_mtime + 3600 * 200
    assert Backups(tmp_path, lambda: later).collect()[0].status == CRITICAL


def test_the_model_can_be_unloaded_safely_and_loads_again(tmp_path):
    script = tmp_path / "fake.py"
    script.write_text("import sys, json\nfor line in sys.stdin:\n"
                      "    print(json.dumps({'ms': 1}), flush=True)\n", encoding="utf-8")
    worker = WorkerSpeech([sys.executable, str(script)], timeout=20)
    try:
        assert not worker.loaded()
        assert worker.synthesize("a", "v", tmp_path / "x") == 1 and worker.loaded()
        worker.unload()
        assert not worker.loaded()
        assert worker.synthesize("a", "v", tmp_path / "x") == 1 and worker.loaded()
    finally:
        worker.close()


def test_collecting_costs_little(tmp_path):
    state = tmp_path / "state.db"
    Database(state)
    engine = ResourceEngine([Stores(state, state), Backups(tmp_path)])
    started = datetime.now()
    for _ in range(20):
        engine.measures()
    assert (datetime.now() - started).total_seconds() / 20 < 0.5
