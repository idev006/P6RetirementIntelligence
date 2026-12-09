"""Many people at once: the copy, the markers, the leak check, and the repeat check. All content is made up."""

from datetime import date

import load_core

from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository
from p6ri.composition import build_gateway
from p6ri.domain.faq import Evidence, FaqVersion, SearchEntry
from test_knowledge_db import base  # noqa: F401


def cases(n=12):
    return [{"id": f"L{k:02d}", "turns": ["ยืมเก้าอี้สมมติได้กี่วัน", "แล้วต้องคืนที่ไหน"] if k % 3 == 0 else ["วันนี้อากาศเป็นยังไง"]} for k in range(n)]


def gateway_for(base):  # noqa: F811
    base.register(SearchEntry("C99-001", "ยืมเก้าอี้สมมติได้กี่วัน", ("ขอยืมเก้าอี้",)), "หมวดทดสอบ", 1)
    base.add_version(FaqVersion("C99-001", 0, "ยืมได้ครั้งละ 7 วัน", (Evidence("เอกสารสมมติ", "ข้อ 1", "ยืมได้ครั้งละ 7 วัน", False),), "draft", date.min, None),
                     "ยืมเก้าอี้สมมติได้กี่วัน", "AI-ร่างคำตอบ (Fable 5.2)")
    return build_gateway(KnowledgeRepository(base, True), preview=True), {r["faq_id"]: r["stage"] for r in base.listing()}


def test_a_parallel_run_gives_each_person_their_own_conversation_and_the_same_result_twice(base):  # noqa: F811
    gateway, stages = gateway_for(base)
    work = cases()
    first, seconds = load_core.run_parallel(work, gateway, stages, workers=8)
    again, _ = load_core.run_parallel(work, gateway, stages, workers=8)
    assert [c["id"] for c in first] == [c["id"] for c in work] and seconds >= 0  # the order of the cases is kept
    assert first[0]["replies"][0]["answers"][0]["faq_id"] == "C99-001" and len(first[0]["replies"]) == 2
    assert first[1]["replies"][0]["code"] == "out_of_scope"
    assert load_core.differences(first, again) == []


def test_markers_are_added_to_the_first_message_and_an_echo_or_a_cross_over_is_caught():
    work = cases(4)
    marks = load_core.add_markers(work, 3)
    assert marks == {"L00": "ZQ001X", "L01": "ZQ002X", "L02": "ZQ003X"} and "ZQ001X" in work[0]["turns"][0] and "ZQ004X" not in str(work)
    clean = [{"id": "L00", "replies": [{"text": "ตอบ", "answers": [], "candidates": []}]},
             {"id": "L01", "replies": [{"text": "ตอบ", "answers": [], "candidates": []}]}]
    assert load_core.leaks(clean, marks) == []
    echoed = [{"id": "L00", "replies": [{"text": "รหัสของท่านคือ ZQ001X", "answers": [], "candidates": []}]},
              {"id": "L01", "replies": [{"text": "ตอบ", "answers": [{"text": "มี ZQ001X อยู่"}], "candidates": []}]}]
    found = load_core.leaks(echoed, marks)
    assert any("L00" in f and "echoed" in f for f in found) and any("L01" in f and "another person's" in f for f in found)


def test_a_difference_between_two_runs_is_named_and_the_copy_is_a_whole_readable_database(base, tmp_path):  # noqa: F811
    a = [{"id": "L1", "replies": [{"code": "ok", "answers": [{"faq_id": "A"}]}]}]
    b = [{"id": "L1", "replies": [{"code": "ok", "answers": [{"faq_id": "B"}]}]}]
    assert load_core.differences(a, b) == ["L1.0: ok vs ok"] and load_core.differences(a, a) == []
    base.register(SearchEntry("C99-009", "คำถามสมมติ", ()), "หมวดทดสอบ", 1)
    copy = KnowledgeBase(load_core.copy_database(base.path, tmp_path / "x" / "copy.db"))
    assert any(r["faq_id"] == "C99-009" for r in copy.listing())
    assert load_core.percentile([1, 2, 3, 4, 100], 0.5) == 3
