"""The simulated-user checks classify outcomes as they should. All content is made up."""

from collections import Counter

import simulate_users as sim


def result(code="ok", answered=(), listed=(), text="ข้อความ"):
    return sim.Result("คำถาม", code, tuple(answered), tuple(listed), text, 0.001)


def test_an_outcome_is_a_hit_asked_back_listed_other_or_miss():
    assert sim.classify_phrasing(result(answered=["A"]), "A") == "hit"
    assert sim.classify_phrasing(result(answered=["B"]), "A") == "other"  # answering another FAQ is the dangerous one
    assert sim.classify_phrasing(result(code="missing:gpf_member"), "A") == "asked_back"
    assert sim.classify_phrasing(result(code="which_topic", listed=["B", "A"]), "A") == "listed"
    assert sim.classify_phrasing(result(code="which_topic", listed=["B"]), "A") == "miss"


def test_declining_means_no_answer_whatever_the_reason_and_the_percentile_is_plain():
    assert sim.declined(result(code="out_of_scope")) and sim.declined(result(code="no_advice"))
    assert not sim.declined(result(answered=["A"]))
    assert sim.percentile([1, 2, 3, 4, 100], 0.5) == 3 and sim.percentile([], 0.95) == 0.0


def test_one_wrong_answer_fails_the_group_and_a_clean_run_passes_every_group():
    clean = {"A": Counter(hit=9, listed=1), "C": Counter(declined=3), "D": Counter(declined=2), "p50": 0.001, "p95": 0.002, "max": 0.01}
    assert [ok for _, ok, _ in sim.verdicts(clean)] == [True, True, True, True]
    wrong = clean | {"A": Counter(hit=9, other=1), "C": Counter(answered_wrongly=1), "p95": 3.0}
    assert [(g, ok) for g, ok, _ in sim.verdicts(wrong)] == [("A", False), ("C", False), ("D", True), ("เวลา", False)]
    text = sim.markdown({**wrong, "asked": 10, "served": 5, "A_bad": [("other", "C01-001", "คำถาม", ("C01-002",))], "B": Counter(), "B_answered": [],
                         "C_bad": [], "D_bad": [], "E": Counter(), "E_rows": []}, "2026-12-10")
    assert "FAIL" in text and "C01-001" in text and "ที่การทดสอบนี้บอกไม่ได้" in text
