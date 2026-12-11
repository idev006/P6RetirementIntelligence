"""The question audit finds copies and unsaid audiences, and does not call opposites copies. Made-up rows."""

from audit_questions import audit


def row(faq_id, question, stage="test_draft", audience="", documents=(), answer=""):
    return {"id": faq_id, "question": question, "stage": stage, "audience": audience,
            "documents": set(documents), "answer": answer or faq_id}


def kinds(rows):
    return {(f["kind"], f["faq_id"]) for f in audit(rows)}


def test_copies_and_shared_answers():
    found = kinds([row("A", "สมาชิกภาพ กบข. สิ้นสุดเมื่อไร", answer="x"),
                   row("B", "สมาชิกภาพ กบข. สิ้นสุดเมื่อใด", answer="x")])
    assert found == {("similar_question", "A"), ("same_answer", "B")}


def test_member_and_non_member_are_not_copies():
    assert not kinds([row("A", "วิธีคำนวณบำนาญของสมาชิก กบข. ทำอย่างไร", audience="yes"),
                      row("B", "วิธีคำนวณบำนาญของผู้ไม่เป็นสมาชิก กบข. ทำอย่างไร", audience="no")])


def test_an_answer_from_one_sides_law_should_say_so():
    assert kinds([row("A", "บำนาญต้องรับราชการกี่ปี", documents=["pension-act-2494"])]) == {("audience_not_said", "A")}
    assert not kinds([row("A", "บำนาญต้องรับราชการกี่ปี", documents=["pension-act-2494"], audience="no")])
