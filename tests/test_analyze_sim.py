"""The report that points at what to tune. All content is made up."""

import analyze_sim as an


def reply(code="ok", answers=(), candidates=(), said="คำถาม"):
    return {"said": said, "code": code, "kind": "x", "text": "", "answers": list(answers), "candidates": list(candidates), "choices": [], "seconds": 0.002}


def test_each_reply_is_answered_asked_back_or_declined():
    assert an.outcome(reply(answers=[{"faq_id": "A", "stage": "ai_draft", "text": ""}])) == "answered"
    assert an.outcome(reply(code="out_of_scope")) == "declined" and an.outcome(reply(code="calculator_not_approved")) == "declined"
    assert an.outcome(reply(code="which_topic")) == "asked_back" and an.outcome(reply(code="missing:gpf_member")) == "asked_back"


def test_the_cases_that_point_at_tuning_are_found_and_the_quality_of_answers_is_counted():
    cases = [
        {"id": "S1", "persona": "ก", "style": "สั้น", "likely_covered": "yes", "topic": "t", "replies": [reply(code="no_match", candidates=[{"faq_id": "C1", "score": 0.5}])]},
        {"id": "S2", "persona": "ก", "style": "ยาว", "likely_covered": "no", "topic": "t", "replies": [reply(answers=[{"faq_id": "C2", "stage": "test_draft", "text": ""}])]},
        {"id": "S3", "persona": "ข", "style": "ยาว", "likely_covered": "yes", "topic": "t", "replies": [reply(answers=[{"faq_id": "C3", "stage": "published", "text": ""}])]},
    ]
    s = an.summarise(cases, [{"id": "S2", "turn": 0, "relevant": "no", "correct": "unverified"}, {"id": "S3", "turn": 0, "relevant": "yes", "correct": "yes"}])
    assert [r["id"] for r in s["tune"]["missed_but_should_be_covered"]] == ["S1"]
    assert [r["id"] for r in s["tune"]["strong_candidate_but_no_answer"]] == ["S1"]
    assert [r["id"] for r in s["tune"]["answered_but_should_not_be"]] == ["S2"]
    assert [r["id"] for r in s["tune"]["answered_from_unapproved_draft"]] == ["S2"]  # a published answer is not listed
    assert s["quality"]["relevant:no"] == 1 and s["by_person"]["ก"]["declined"] == 1
    text = an.markdown(s, [{"id": "S2", "turn": 0, "relevant": "no", "correct": "unverified", "note": "คนละเรื่อง"}])
    assert "S1.0" in text and "คนละเรื่อง" in text and "ผลตรวจของทีม QC" in text
