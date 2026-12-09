"""Adding text files as reference documents from a script. All content is made up."""

import add_document_files as adding

from p6ri.adapters.document_files import DocumentFiles
from test_knowledge_db import base  # noqa: F401


def test_a_file_is_kept_once_uncertified_and_a_repeat_or_a_bad_file_is_not(base, tmp_path):  # noqa: F811
    good, bad = tmp_path / "faq-egp.txt", tmp_path / "faq-rental.txt"
    good.write_text("คำถาม: ทดสอบ\nคำตอบ: ข้อความสมมติที่ยาวพอให้ผ่านเกณฑ์ขั้นต่ำของเอกสารที่เก็บได้ในระบบ\n", encoding="utf-8")
    bad.write_text("ข้อความ\x00เสีย", encoding="utf-8")
    files = DocumentFiles(tmp_path / "docs")
    first = adding.add([good, bad], base, files, "หน่วยสมมติ", "FAQ ทดสอบ", "ทดสอบ")
    assert [r[0][:7] for r in first] == ["added", "refused"]
    kept = [d for d in base.document_list() if d["title"] == "FAQ ทดสอบ จัดซื้อจัดจ้าง e-GP"]
    assert len(kept) == 1
    assert adding.add([good], base, files, "หน่วยสมมติ", "FAQ ทดสอบ", "ทดสอบ")[0][0] == "duplicate"
    assert adding.add([good], base, files, "หน่วยสมมติ", "FAQ อื่น", "ทดสอบ", dry=True)[0][0] == "duplicate"  # same text under another title
