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


def test_each_labelled_passage_is_checked_against_its_own_document():
    texts = {"d": TEXTS["d"], "e": "เรื่องที่สองที่ทํ\u0e32ได้"}
    two = {"faq_id": "B", "answer": "[ก 1]\nข้อหนึ่ง ข้อความสมมติ\n\n[ข 2]\nเรื่องที่สองที่ทำได้", "evidence": [
        {"document_id": "d", "locator": "1", "quote": "ข้อหนึ่ง"},
        {"document_id": "e", "locator": "2", "quote": "เรื่องที่สอง"}]}
    assert exact_text_problems([two], texts) == []
    two["answer"] = two["answer"].replace("ทำได้", "ทำไม่ได้")
    assert exact_text_problems([two], texts) == ["B: answer is not verbatim from a cited document"]
    swapped = {**two, "answer": "[ก 1]\nเรื่องที่สองที่ทำได้\n\n[ข 2]\nข้อหนึ่ง ข้อความสมมติ"}
    assert len(exact_text_problems([swapped], texts)) == 1

