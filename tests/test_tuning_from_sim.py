"""The tuning list built from a simulation run and the QC verdicts. All content is made up."""

import tuning_from_sim as tuning


def case(id_, said, code, answers=(), topic="หัวข้อ"):
    return {"id": id_, "topic": topic, "turns": [said], "replies": [{"said": said, "code": code, "answers": list(answers), "candidates": [], "seconds": 0.001}]}


def test_the_list_groups_faults_by_kind_and_names_the_faq_that_several_questions_point_at():
    results = [case("S1", "สวัสดีครับ ช่วยบอกเรื่อง ช.ค.บ.", "greeting"), case("S2", "เมียเบิกค่ารักษาได้ไหม", "which_topic"),
               case("S3", "แฟนเบิกค่ารักษาได้ป่ะ", "unsure"), case("S4", "ขอเรื่องที่ไม่มีเนื้อหา", "no_match"),
               case("S5", "อากาศเป็นไง", "out_of_scope"), case("S6", "ตอบแล้ว", "ok", answers=[{"faq_id": "C1"}])]
    verdicts = [{"id": "S1", "turn": 0, "cause": "engine_fault", "faq_id": "", "suggest": "แก้กฎทักทาย"},
                {"id": "S2", "turn": 0, "cause": "retrieval_gap", "faq_id": "C06-004", "suggest": "เพิ่มคำถามแบบอื่น"},
                {"id": "S3", "turn": 0, "cause": "retrieval_gap", "faq_id": "C06-004", "suggest": "เพิ่มคำถามแบบอื่น"},
                {"id": "S4", "turn": 0, "cause": "content_gap", "faq_id": "", "suggest": "ต้องเขียน"},
                {"id": "S5", "turn": 0, "cause": "reasonable", "faq_id": "", "suggest": ""}]
    text = tuning.build(results, verdicts, {"C06-004": ("รักษาพยาบาล", "คู่สมรสเบิกค่ารักษาได้หรือไม่")})
    assert "บอตตอบ 1 ไม่ตอบ 5" in text and "retrieval_gap 2" in text
    assert "S1.0 `greeting`" in text and "แก้กฎทักทาย" in text
    assert "**C06-004** (รักษาพยาบาล) คู่สมรสเบิกค่ารักษาได้หรือไม่ — 2 คำถาม" in text
    assert "ไม่มีข้อใกล้เคียง (1)" in text and "reasonable): 1 ข้อความ" in text
