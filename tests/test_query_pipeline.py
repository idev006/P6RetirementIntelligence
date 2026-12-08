import io
import json
from datetime import date

import pytest

from p6ri.adapters.memory import FixedClock, InMemoryFaqRepository, synthetic_faq
from p6ri.adapters.poc_file import PocFileRepository
from p6ri.composition import build_gateway
from p6ri.domain.faq import (PREVIEW_STATUS, Evidence, FaqVersion, SearchEntry, content_hash)
from p6ri.domain.thai_text import normalize
from p6ri.presentation import shell

TODAY = FixedClock(date(2026, 12, 8))


@pytest.mark.parametrize(("raw", "expected"), [
    ("บำนานคือไรครับ", "บำนาญคืออะไร"),
    ("บําเหน็จ  ๒๕๖๒", "บำเหน็จ 2562"),
    ("ทีนี​่", "ที่นี่"),
    ("ไม่ได้เป็นสมาชิก กบข.", "ไม่ได้เป็นสมาชิกกบข"),
])
def test_normalize(raw, expected):
    assert normalize(raw) == expected


def test_ambiguous_question_offers_choices_instead_of_guessing():
    repository = InMemoryFaqRepository(
        [synthetic_faq("A"), synthetic_faq("B")],
        [SearchEntry("A", "จองห้องประชุมเล็ก"), SearchEntry("B", "จองห้องประชุมใหญ่")])
    result = build_gateway(repository, TODAY).execute("ask", {"q": "จองห้องประชุม"})
    assert (result["kind"], result["code"], result["answers"]) == ("clarify", "ambiguous", [])
    assert {c["faq_id"] for c in result["candidates"]} == {"A", "B"}


def test_compound_term_is_not_answered_by_its_shorter_part():
    repository = InMemoryFaqRepository(
        [synthetic_faq("SHORT")], [SearchEntry("SHORT", "บำเหน็จหมายถึงอะไร")])
    result = build_gateway(repository, TODAY).execute("ask", {"q": "บำเหน็จดำรงชีพหมายถึงอะไร"})
    assert (result["kind"], result["code"], result["answers"]) == ("abstain", "no_match", [])


def draft_file(tmp_path, answer="ข้อความร่าง"):
    evidence = (Evidence("doc", "มาตรา 1", "q", False),)
    faq = FaqVersion("D", 1, "ข้อความร่าง", evidence, PREVIEW_STATUS, date.min, None)
    path = tmp_path / "faq.json"
    path.write_text(json.dumps({"document": "doc", "entries": [{
        "faq_id": "D", "question": "ทดสอบร่างเอกสาร", "aliases": [], "locator": "มาตรา 1",
        "quote": "q", "answer": answer, "content_hash": content_hash(faq)}]}), encoding="utf-8")
    return PocFileRepository(path)


def test_unreviewed_content_needs_preview_mode(tmp_path):
    repository = draft_file(tmp_path)
    normal = build_gateway(repository, TODAY).execute("ask", {"q": "ทดสอบร่างเอกสาร"})
    assert (normal["kind"], normal["code"], normal["answers"]) == ("abstain", "not_published", [])
    preview = build_gateway(repository, TODAY, preview=True)
    assert preview.execute("ask", {"q": "ทดสอบร่างเอกสาร"})["code"] == "unverified_preview"
    out = io.StringIO()
    shell.run(preview, ["ask ทดสอบร่างเอกสาร"], out)
    assert "ยังไม่รับรอง" in out.getvalue()


def test_preview_still_detects_changed_content(tmp_path):
    repository = draft_file(tmp_path, answer="ถูกแก้ภายหลัง")
    result = build_gateway(repository, TODAY, preview=True).execute("answer.get", {"faq_ids": "D"})
    assert result["code"] == "content_changed"
