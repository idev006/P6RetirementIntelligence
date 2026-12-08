"""Synthetic page layout imitating the printed law copy."""

import build_poc_faq

RAW = """06/03/2024, 10:58 สำนักงานคณะกรรมการกฤษฎีกา
มาตรา ๑ ข้อความแรกอ้างถึง
มาตรา ๓ ซึ่งเป็นการอ้างอิงกลางประโยค[2]
about:blank 1/2
เศษข้อความท้ายหน้าที่ยาว
06/03/2024, 10:58 สำนักงานคณะกรรมการกฤษฎีกา
ต่อจากหน้าก่อน
มาตรา ๒ ข้อความที่สอง
[3]
ที่ นั้
"""


def test_page_debris_is_removed_and_references_do_not_split_sections():
    sections = build_poc_faq.split_sections(build_poc_faq.clean_pages(RAW))
    assert list(sections) == ["1", "2"]
    assert "about:blank" not in sections["1"]
    assert "[2]" not in sections["1"]
    assert "อ้างอิงกลางประโยค" in sections["1"] and "ต่อจากหน้าก่อน" in sections["1"]
    assert sections["2"] == "มาตรา ๒ ข้อความที่สอง"
