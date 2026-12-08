"""The reviewer's packet and the exact-text checks. All content here is made up."""

import json

from review_packet import exact_text_problems, write_packet


def item(faq_id="A", answer="ข้อหนึ่ง ข้อความ\nสมมติ", quote="ข้อหนึ่ง ข้อความ", document="d"):
    return {"faq_id": faq_id, "answer": answer,
            "evidence": [{"document_id": document, "locator": "1", "quote": quote}]}


TEXTS = {"d": "ข้อหนึ่ง ข้อ[2]ความสมมติ\nข้อสอง"}


def test_wrapping_and_footnote_marks_are_ignored():
    assert exact_text_problems([item()], TEXTS) == []


def test_altered_or_unsupported_content_is_reported():
    assert exact_text_problems([item(answer="ข้อหนึ่ง อื่น")], TEXTS) == [
        "A: answer is not verbatim from a cited document"]
    assert len(exact_text_problems([item(document="x")], TEXTS)) == 2
    assert exact_text_problems([{**item(), "evidence": []}], TEXTS) == ["A: no evidence"]


def test_packet_holds_items_and_document_text(tmp_path):
    write_packet(tmp_path, [item()], TEXTS, {"d": "เอกสารสมมติ"})
    packet = json.loads((tmp_path / "packet.json").read_text(encoding="utf-8"))
    assert packet["items"][0]["faq_id"] == "A"
    assert packet["documents"]["d"]["title"] == "เอกสารสมมติ"
    assert (tmp_path / "documents" / "d.txt").read_text(encoding="utf-8") == TEXTS["d"]
