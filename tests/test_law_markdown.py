"""Only provisions are read from a transcribed law. The text here is made up."""

from law_markdown import as_text, sections

DOC = """---
title: สมมติ
---
## 3. บท
### มาตรา 1

> แหล่งอ้างอิง: PDF หน้า 11; หมายเหตุ

ข้อความมาตราหนึ่ง

(1) ข้อย่อย

#### มาตรา 44 ทวิ

> แหล่งอ้างอิง: PDF หน้า 14–15

ข้อความเพิ่ม

**ผู้รับสนอง**

## 7. ฉบับเดิม
### มาตรา 1

ข้อความเก่าที่ห้ามใช้

## 9. กฎสังเคราะห์
สูตรสังเคราะห์ = ห้ามใช้
"""


def test_only_consolidated_provisions_with_their_pages():
    assert sections(DOC) == {"1": ("ข้อความมาตราหนึ่ง\n(1) ข้อย่อย", "11"),
                             "44 ทวิ": ("ข้อความเพิ่ม", "14–15")}
    text = as_text(DOC)
    assert text.startswith("มาตรา ๑ ข้อความมาตราหนึ่ง") and "เก่า" not in text and "สังเคราะห์" not in text


def test_a_file_that_calls_itself_a_summary_gives_no_evidence():
    body = "---\ncontent_type: {}\n---\n### มาตรา 1\nข้อความสมมติ\n"
    assert as_text(body.format("transcription")).startswith("มาตรา ๑")
    assert as_text(body.format("annotated_section_index_and_knowledge_summary")) == ""
    assert as_text(body.format("clause_summary")) == ""

