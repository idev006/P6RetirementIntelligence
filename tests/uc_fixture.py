"""Synthetic catalog for the use-case suite. Topic names are real; every answer is made up."""

from datetime import date

from p6ri.adapters.memory import InMemoryFaqRepository, synthetic_faq
from p6ri.domain.faq import Condition, Evidence, SearchEntry, Topic

MEMBER = Condition("gpf_member", ("yes",), "ท่านเป็นสมาชิก กบข. หรือไม่")
TOPICS = [
    Topic("pension", "บำนาญ", ("บำนาญ",)),
    Topic("gratuity", "บำเหน็จ", ("บำเหน็จ",)),
    Topic("medical", "รักษาพยาบาล", ("ค่ารักษา", "รักษาพยาบาล")),
    Topic("gpf", "กบข.", ("กบข", "กองทุนกบข")),
    Topic("retirement", "เกษียณอายุ", ("เกษียณ",)),
]
# id: (question, topic, aspect, subject)
ROWS = {
    "PEN-DEF": ("บำนาญคืออะไร", "pension", "definition", "self"),
    "PEN-ELIG": ("ใครมีสิทธิรับบำนาญ", "pension", "eligibility", "self"),
    "PEN-AMT": ("วิธีคำนวณบำนาญ", "pension", "amount", "self"),
    "PEN-PROC": ("ยื่นเรื่องบำนาญอย่างไร", "pension", "procedure", "self"),
    "PEN-DOCS": ("ขอบำนาญต้องใช้เอกสารอะไร", "pension", "documents", "self"),
    "PEN-FORM": ("แบบฟอร์มขอบำนาญ", "pension", "form", "self"),
    "PEN-CONTACT": ("เรื่องบำนาญติดต่อที่ไหน", "pension", "contact", "self"),
    "PEN-PLAIN": ("บำนาญแบบเข้าใจง่าย", "pension", "plain", "self"),
    "GRA-DEF": ("บำเหน็จคืออะไร", "gratuity", "definition", "self"),
    "CMP": ("บำเหน็จกับบำนาญต่างกันอย่างไร", "gratuity+pension", "comparison", "self"),
    "MED-ELIG": ("ใครใช้สิทธิค่ารักษาได้", "medical", "eligibility", "self"),
    "MED-SPOUSE": ("คู่สมรสใช้สิทธิค่ารักษาได้ไหม", "medical", "eligibility", "spouse"),
    "MED-PARENT": ("บิดามารดาใช้สิทธิค่ารักษาได้ไหม", "medical", "eligibility", "parent"),
    "GPF-DEF": ("กบข. คืออะไร", "gpf", "definition", "self"),
    "GPF-LOAN": ("สมาชิกกู้เงินจากกองทุนได้ไหม", "gpf", "loan", "self"),
    "RET-OVERVIEW": ("เกษียณมีสิทธิอะไรบ้าง", "retirement", "overview", "self"),
    "RES-OVERVIEW": ("ลาออกมีสิทธิอะไรบ้าง", "resignation", "overview", "self"),
    "DISPUTED": ("เอกสารสองฉบับเรื่องเงินเพิ่มพิเศษ", "pension", "extra", "self"),
}


def repository() -> InMemoryFaqRepository:
    faqs, entries = [], []
    for faq_id, (question, topic, aspect, subject) in ROWS.items():
        evidence = (Evidence(f"เอกสารสมมติ {faq_id}", "หน้า 1", f"ข้อความอ้างอิงสมมติ {faq_id}", True,
                             f"https://example.test/{faq_id}.pdf" if faq_id == "PEN-DEF" else ""),)
        faqs.append(synthetic_faq(
            faq_id, answer=f"[สมมติ] {faq_id}", evidence=evidence, effective_from=date(2020, 1, 1),
            status="disputed" if faq_id == "DISPUTED" else "published",
            conditions=(MEMBER,) if faq_id == "GPF-LOAN" else ()))
        entries.append(SearchEntry(faq_id, question, (), topic, aspect, subject))
    return InMemoryFaqRepository(faqs, entries, TOPICS)
