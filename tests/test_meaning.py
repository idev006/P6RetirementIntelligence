"""Search by meaning: an extra that widens the chooser's shortlist and can never take the bot down."""

import sys

from p6ri.adapters.meaning_worker import RETRY_AFTER, WorkerMeaning
from p6ri.application.engines.retrieval import RetrievalEngine
from p6ri.domain.faq import SearchEntry
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.orchestration.ask import AskPipeline

ENTRIES = [SearchEntry("A", "ยืมเก้าอี้สมมติได้กี่วัน", ()), SearchEntry("B", "คืนร่มสมมติที่ไหน", ()),
           SearchEntry("C", "zzzz qqqq", ())]


class Catalog:
    def entries(self):
        return ENTRIES


class Meaning:
    def __init__(self, ids):
        self.ids, self.asked = ids, []

    def rank(self, question, limit):
        self.asked.append(question)
        return self.ids


def search(engine, **payload):
    return engine.handle(Command("retrieval.search", {"q": "ยืมเก้าอี้ได้กี่วัน", **payload})).candidates


def test_one_found_only_by_meaning_joins_the_shortlist_with_no_score_of_its_own():
    engine = RetrievalEngine(Catalog(), limit=3, meaning=Meaning(["C", "A"]))
    plain, wider = search(engine), search(engine, meaning="1")
    assert "C" not in [c.faq_id for c in plain]
    assert [c.faq_id for c in wider][0] == "A" and {c.faq_id: c.score for c in wider}["C"] == 0.0
    assert wider[0].score == plain[0].score  # the rules see the same figures as before


def test_nothing_changes_when_it_is_not_asked_for_or_gives_nothing():
    asked = Meaning([])
    engine = RetrievalEngine(Catalog(), limit=3, meaning=asked)
    assert search(engine) == search(engine, meaning="1") and len(asked.asked) == 1


class Search:
    def __init__(self):
        self.payloads = []

    def handle(self, command):
        self.payloads.append(command.payload)
        return Reply(Kind.INFO)


class Chooser:
    def choose(self, question, candidates):
        return None


def test_the_pipeline_asks_for_it_only_with_a_chooser_and_the_switch_on():
    for chooser, config, wanted in ((Chooser(), {"retrieval.meaning": True}, True), (Chooser(), {}, False),
                                    (None, {"retrieval.meaning": True}, False)):
        found = Search()
        AskPipeline(found, None, chooser=chooser).handle(Command("ask", {"q": "ทดสอบการค้น"}, config=config))
        assert ("meaning" in found.payloads[0]) is wanted


FAKE = """
import json, sys
for line in sys.stdin:
    request = json.loads(line)
    if "index" in request:
        print(json.dumps({"indexed": len(request["index"])}), flush=True)
    elif request["query"] == "die":
        sys.exit(1)
    else:
        print(json.dumps({"ids": ["C", "A"][:request["limit"]]}), flush=True)
"""


def test_the_worker_indexes_in_the_background_answers_and_survives_its_death(tmp_path):
    script = tmp_path / "fake.py"
    script.write_text(FAKE, encoding="utf-8")
    worker = WorkerMeaning([sys.executable, str(script)], Catalog())
    try:
        assert worker.rank("ก่อนพร้อม", 2) == []  # nobody waits for the index
        assert worker.wait(30) and worker.rank("x", 2) == ["C", "A"]
        assert worker.rank("die", 2) == []
        assert all(worker.rank("x", 2) == [] for _ in range(RETRY_AFTER))  # left alone for a while
        worker.rank("x", 2)
        assert worker.wait(30) and worker.rank("x", 2) == ["C", "A"]
    finally:
        worker.close()


def test_a_command_that_cannot_start_only_means_no_help():
    worker = WorkerMeaning(["no-such-program-p6ri"], Catalog())
    assert worker.rank("x", 2) == [] and not worker.wait(30) and worker.rank("x", 2) == []
