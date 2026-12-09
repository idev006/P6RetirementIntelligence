"""The paid trial stops at its cap and picks only what the local rules could not answer."""

import json

import ai_trial


def test_the_cap_stops_calls_and_a_real_cost_replaces_the_worst_case():
    ledger = ai_trial.CapLedger(0.01)
    first = ledger.reserve(0.004)
    second = ledger.reserve(0.004)
    assert first and second and ledger.reserve(0.004) is None  # the third would pass the cap
    ledger.settle(first, 0.0001)  # the real cost is far below the worst case
    assert ledger.reserve(0.004) and abs(ledger.settled - 0.0001) < 1e-12
    ledger.release(second)
    assert ledger.reserved < 0.01


def case(i, answered=False, turns=1, expect=""):
    return {"id": i, "persona": "p", "topic": "t", "turns": ["ข"] * turns, "likely_covered": "yes", **({"expect_faq": expect} if expect else {}),
            "replies": [{"answers": [{"faq_id": "X"}] if answered else [], "code": "no_match"}]}


def test_only_unanswered_single_message_cases_of_users_are_picked_and_traps_never(tmp_path):
    rows = [case(f"C3-{n:03d}", expect=f"C01-{n:03d}") for n in range(40)] + [case(f"A5-{n:03d}") for n in range(40)]
    rows += [case("C3-900", answered=True, expect="Z"), case("D2-900", turns=2), case("E2-001"), case("F-001")]
    path = tmp_path / "r.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    chosen = ai_trial.pick([str(path)], 50, 1)
    ids = [c["id"] for c in chosen]
    assert len(ids) == 50 and "C3-900" not in ids and "D2-900" not in ids and not any(i[0] in "EF" for i in ids)
    assert sum(i.startswith("C") for i in ids) == 30 and ids == [c["id"] for c in ai_trial.pick([str(path)], 50, 1)]
