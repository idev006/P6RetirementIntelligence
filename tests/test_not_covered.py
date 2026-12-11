"""A subject without rules is said to be so, and sent to staff, instead of being answered with something close."""

import pytest

from p6ri.composition import PROJECT_ROOT, build_gateway, not_covered_topics


@pytest.mark.parametrize("question", [
    "ตำรวจที่ไปราชการชายแดนใต้ 3 ปี นับทวีคูณได้เท่าไหร่",
    "ปฏิบัติหน้าที่ 3 จังหวัดชายแดน อายุราชการนับเพิ่มไหม",
    "อยู่ชายแดนภาคใต้ได้เวลาทวีคูณยังไง",
])
def test_it_says_so_and_offers_staff(question):
    reply = build_gateway().chat("u1", question)
    assert (reply["kind"], reply["code"]) == ("abstain", "not_covered")
    assert "ยังตอบให้ไม่ได้" in reply["text"] and "{p}" not in reply["text"]
    assert reply["choices"][0]["value"] == "ติดต่อเจ้าหน้าที่"


@pytest.mark.parametrize("question", ["เวลาราชการทวีคูณคืออะไร", "ย้ายไปอยู่ชายแดนใต้ได้เบี้ยอะไรบ้าง"])
def test_other_questions_go_on_as_usual(question):
    assert build_gateway().chat("u1", question)["code"] != "not_covered"


def test_the_list_is_read_from_the_configuration():
    assert [t["id"] for t in not_covered_topics(PROJECT_ROOT)] == ["southern_double_time"]
    assert not_covered_topics(PROJECT_ROOT / "nowhere") == []
