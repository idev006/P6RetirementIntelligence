"""Printed lines become paragraphs; headers and what follows the signature are left out."""

from krisdika_pdf import paragraphs


def test_wrapped_lines_join_and_page_headers_and_appendices_are_dropped():
    lines = [(160, "มาตรา ๑ ข้อความสมมติที่ยาว"), (279, "หัวกระดาษ - ๒ -"), (90, "จนต้องตัดบรรทัด"),
             (162, "(๑) ข้อย่อยทําได้"), (200, "ผู้รับสนองพระบรมราชโองการ"),
             (160, "มาตรา ๑ ของกฎหมายแก้ไข")]
    assert paragraphs(lines) == ["มาตรา ๑ ข้อความสมมติที่ยาวจนต้องตัดบรรทัด", "(๑) ข้อย่อยทำได้"]
