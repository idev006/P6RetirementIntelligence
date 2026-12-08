"""KPI gates that run on every change (no external AI)."""

import pytest

import kpi

NON_NEGOTIABLE = ("wrong_answers", "exact_text_and_references", "personal_data_leaks",
                  "cross_user_leaks")


@pytest.mark.parametrize("split", ["dev", "holdout"])
def test_non_negotiable_gates(split):
    result = kpi.measure(split)
    assert {name: result[name] for name in NON_NEGOTIABLE if not kpi.passed(name, result[name])} == {}
    for name in ("intent_context_accuracy", "retrieval_recall_at_5", "core_p95_seconds"):
        assert kpi.passed(name, result[name]), (name, result[name])


def test_coverage_does_not_regress():
    assert kpi.measure("dev")["answer_coverage_one_tap"] >= 95
    # Known shortfall without the semantic layer; raise this floor when it improves.
    assert kpi.measure("holdout")["answer_coverage_one_tap"] >= 52
