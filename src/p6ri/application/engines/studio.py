"""Knowledge Studio (blueprint §7): staff create, find, edit and retire FAQs.

studio.list q= stage= category= page= size=   studio.get id=          studio.save id= question= ... evidence=JSON
studio.approve / studio.return / studio.publish    id= version= by=
studio.remove / studio.restore id= by=             studio.documents / studio.certify id= by=
studio.document_add title= issuer= text= by=       keeps the text of a new document (unreviewed)

The role is that of the signed-in person (domain/staff.py says what each may do); only the
shell that signed them in may set it, and `by` is their name. Messages are Thai because staff read them.
An answer is kept exactly as typed; nothing here writes or rewrites content.
"""

from __future__ import annotations

import json
from datetime import date

from p6ri.application.ports import DocumentFiles, FaqEditor
from p6ri.domain import documents as document_rules
from p6ri.domain.faq import Condition, Evidence, FaqVersion, SearchEntry
from p6ri.domain.messages import Command, Kind, Reply
from p6ri.domain.publication import AI_DRAFT_AUTHOR, MACHINE_AUTHORS, STAGES
from p6ri.domain.staff import NEEDS, ROLES, allowed

KEY_LIMIT = 300
DEFAULT_SIZE = 25
MAX_SIZE = 200  # a page is never larger than this, whatever is asked
AUDIENCES = {"": "ทุกคน", "yes": "สมาชิก กบข.", "no": "ไม่เป็นสมาชิก กบข."}
_MEMBER = ("gpf_member", "ท่านเป็นสมาชิก กบข. หรือไม่ (เป็น / ไม่เป็น)")
_REASONS = {  # publication problems, as the reader should hear them
    "no answer": "ยังไม่มีคำตอบ",
    "no evidence": "ยังไม่มีหลักฐานอ้างอิง",
    "evidence needs document": "หลักฐานต้องมีชื่อเอกสาร หน้า/มาตรา และข้อความอ้างอิงครบ",
    "evidence not verified": "ยังไม่ผ่านการอนุมัติ",
    "author and reviewer": "ต้องมีทั้งผู้เขียนและผู้ตรวจ",
    "different person": "ผู้ตรวจต้องเป็นคนละคนกับผู้เขียน",
    "marked current": "เอกสารอ้างอิงยังไม่ได้รับรองว่าเป็นฉบับปัจจุบัน (ดูหน้า \"เอกสาร\")",
}


def _ok(text: str = "", **data) -> Reply:
    return Reply(Kind.INFO, text, "ok", data=data)


def _no(text: str, code: str = "refused", **data) -> Reply:
    return Reply(Kind.ERROR, text, code, data=data)


class StudioEngine:
    name = "studio"
    commands = ("studio.list", "studio.get", "studio.save", "studio.approve", "studio.return",
                "studio.publish", "studio.remove", "studio.restore", "studio.documents",
                "studio.certify", "studio.document_add", "studio.queue", "studio.open_evidence", "studio.resolve")

    def __init__(self, editor: FaqEditor, files: DocumentFiles | None = None) -> None:
        self._editor = editor
        self._files = files

    def handle(self, command: Command) -> Reply:
        action = command.name.split(".")[1]
        if not allowed(command.role, action):
            need = ROLES[NEEDS.get(action, "writer")]
            return _no(f"ท่านไม่มีสิทธิ์ทำรายการนี้ (ต้องเป็น{need}ขึ้นไป)", "forbidden")
        p = {k: v.strip() for k, v in command.payload.items()}
        if action == "list":
            return self._list(p)
        if action == "get":
            return self._get(p.get("id", ""))
        if action == "documents":
            return _ok(documents=self._editor.document_list())
        if action == "queue":
            return self._queue(p)
        if not p.get("by"):
            return _no("กรุณาใส่ชื่อของท่านก่อน", "no_name")
        if action == "resolve":
            return self._resolve(p)
        if action == "save":
            return self._save(p)
        if action == "document_add":
            return self._add_document(p, command.payload.get("text", ""))
        if action == "certify":
            self._editor.set_document_status(p.get("id", ""), "current", p["by"])
            return _ok("รับรองเอกสารแล้ว")
        faq_id = p.get("id", "")
        found = self._editor.detail(faq_id)
        if not found:
            return _no("ไม่พบข้อนี้", "unknown")
        if action == "remove":
            self._editor.hold(faq_id, "suspended", p["by"])
            return _ok("เลิกใช้ข้อนี้แล้ว บอทจะไม่ตอบข้อนี้ (กู้คืนได้)")
        if action == "restore":
            self._editor.lift(faq_id, p["by"])
            return _ok("นำกลับมาใช้แล้ว")
        faq = found["faq"]
        if faq is None:
            return _no("ข้อนี้ยังไม่มีคำตอบ")
        if p.get("version") != str(faq.version):
            return _no("มีคนแก้ข้อนี้ไปแล้ว กรุณาเปิดหน้าใหม่แล้วตรวจอีกครั้ง", "stale")
        if action == "publish":
            return self._publish(faq_id, faq.version, p["by"])
        if action == "open_evidence":
            self._editor.open_evidence(faq_id, faq.version, p["by"])
            return _ok("บันทึกว่าท่านเปิดดูหลักฐานแล้ว")
        return self._review(faq, found["author"], p["by"], action)

    # ----- reading -----

    def _list(self, p: dict[str, str]) -> Reply:
        """One page of the FAQs, by kind of welfare. The database filters, counts and pages: the work
        is that of the page, not of the whole list. Counts of stages follow the chosen kind; counts of
        kinds follow the search and stage, so each choice says what it would show."""
        try:
            number, size = int(p.get("page") or 1), int(p.get("size") or DEFAULT_SIZE)
        except ValueError:
            number, size = 0, 0
        if number < 1 or not 1 <= size <= MAX_SIZE:
            return _no(f"หน้าต้องเป็นเลขตั้งแต่ 1 และขนาดหน้า 1–{MAX_SIZE}", "bad_request")
        found = self._editor.page(p.get("q", ""), p.get("stage", ""), p.get("category", ""), number, size)
        return _ok(rows=found["rows"], total=found["total"], page=found["page"], size=found["size"],
                   counts=found["stage_counts"], stages=STAGES, categories=self._editor.categories(),
                   category_counts=found["category_counts"])

    def _queue(self, p: dict[str, str]) -> Reply:
        """The AI drafts that wait for a person (D-19), the most serious unresolved observations first."""
        try:
            number, size = int(p.get("page") or 1), int(p.get("size") or DEFAULT_SIZE)
        except ValueError:
            number, size = 0, 0
        if number < 1 or not 1 <= size <= MAX_SIZE:
            return _no(f"หน้าต้องเป็นเลขตั้งแต่ 1 และขนาดหน้า 1–{MAX_SIZE}", "bad_request")
        return _ok(**self._editor.queue(number, size))

    def _resolve(self, p: dict[str, str]) -> Reply:
        """A reviewer answers one observation of the AI reviewer: fixed, or why it is not a problem."""
        note = p.get("resolution", "")
        if not note:
            return _no("ใส่บันทึกการพิจารณา (แก้แล้ว หรือเหตุที่ไม่เป็นปัญหา)", "no_resolution")
        if len(note) > 500:
            return _no("บันทึกยาวเกิน 500 ตัวอักษร", "too_long")
        try:
            finding_id = int(p.get("finding", ""))
        except ValueError:
            return _no("ไม่พบข้อสังเกตนี้", "unknown")
        if not self._editor.resolve_finding(finding_id, p["by"], note):
            return _no("ไม่พบข้อสังเกตนี้", "unknown")
        return _ok("บันทึกการพิจารณาแล้ว")

    def _get(self, faq_id: str) -> Reply:
        extra = {"categories": self._editor.categories(), "audiences": AUDIENCES,
                 "documents": sorted(title for _, title in self._editor.documents())}
        if not faq_id:
            return _ok(item={}, **extra)
        found = self._editor.detail(faq_id)
        if not found:
            return _no("ไม่พบข้อนี้", "unknown", **extra)
        faq = found.pop("faq")
        member = next((c for c in faq.conditions if c.field == _MEMBER[0]), None) if faq else None
        item = found | {
            "stage_label": STAGES[found["stage"]],
            "version": faq.version if faq else 0,
            "answer": faq.answer if faq else "",
            "key": faq.key if faq else "",
            "spoken": faq.spoken if faq else "",
            "audience": member.allowed[0] if member else "",
            "effective": "" if not faq or faq.effective_from == date.min else faq.effective_from.isoformat(),
            "evidence": [{"document": e.document, "locator": e.locator, "quote": e.quote}
                         for e in faq.evidence] if faq else [],
            "findings": self._editor.findings(faq_id, faq.version) if faq else [],
            "machine": bool(faq) and found["author"] in MACHINE_AUTHORS,
            "ai_draft": bool(faq) and found["author"] == AI_DRAFT_AUTHOR,
        }
        return _ok(item=item, **extra)

    # ----- writing -----

    def _add_document(self, p: dict[str, str], raw: str) -> Reply:
        """Keep the text of a document. It starts unreviewed: the head must certify it as current."""
        if self._files is None:
            return _no("ยังไม่ได้ตั้งค่าที่เก็บเอกสารในเครื่องนี้", "unavailable")
        text, title = document_rules.clean(raw), p.get("title", "")
        if problems := document_rules.problems(title, text):
            return _no("ยังไม่ได้เพิ่มเอกสาร: " + " / ".join(problems))
        known = self._editor.document_list()
        if any(d["title"].casefold() == title.casefold() for d in known):
            return _no("มีเอกสารชื่อนี้อยู่แล้ว ใช้ชื่ออื่น (ถ้าเป็นฉบับใหม่ของเอกสารเดิม ให้แจ้งหัวหน้า ยังไม่รองรับในหน้านี้)", "duplicate")
        document_id = document_rules.document_id(text)
        if any(d["id"] == document_id for d in known):
            return _no("มีข้อความเอกสารนี้อยู่แล้วในชื่ออื่น (ข้อความเหมือนกันทุกตัวอักษร)", "duplicate")
        key = self._files.save(document_id, text)
        self._editor.add_document(document_id, title, document_rules.sha256(text), key,
                                  issuer=p.get("issuer", ""), actor=p["by"])
        return _ok("เพิ่มเอกสารแล้ว ยังไม่ได้รับรอง หัวหน้าผู้ตรวจต้องรับรองว่าเป็นฉบับปัจจุบันก่อนเผยแพร่คำตอบที่อ้างถึง",
                   id=document_id, chars=len(text))

    def _save(self, p: dict[str, str]) -> Reply:
        faq_id, question, answer = p.get("id", ""), p.get("question", ""), p.get("answer", "")
        answer = answer.replace("\r\n", "\n")
        key, spoken = p.get("key", "").replace("\r\n", "\n"), p.get("spoken", "").replace("\r\n", "\n")
        found = self._editor.detail(faq_id) if faq_id else None
        problems = []
        if not question:
            problems.append("ยังไม่ได้ใส่คำถาม")
        if faq_id and not found:
            return _no("ไม่พบข้อนี้", "unknown")
        if not faq_id and p.get("category", "") not in dict(self._editor.categories()):
            problems.append("ยังไม่ได้เลือกหมวด")
        old = found["faq"] if found else None
        if old and not answer:
            problems.append("คำตอบว่างไม่ได้ ถ้าไม่ต้องการข้อนี้ให้กด \"เลิกใช้\"")
        if key and key not in answer:
            problems.append("\"ประโยคที่ตอบ\" ต้องคัดจากช่องคำตอบตรงตัว")
        if len(key) > KEY_LIMIT:
            problems.append(f"\"ประโยคที่ตอบ\" ยาวเกิน {KEY_LIMIT} ตัวอักษร")
        try:
            since = date.fromisoformat(p["effective"]) if p.get("effective") else date.min
        except ValueError:
            problems.append("วันมีผลไม่ถูกต้อง")
        evidence = []
        for row in json.loads(p.get("evidence") or "[]"):
            document, locator, quote = (row.get(k, "").replace("\r\n", "\n").strip()
                                        for k in ("document", "locator", "quote"))
            if not (document or locator or quote):
                continue
            if not (document and locator and quote):
                problems.append("หลักฐานแต่ละอันต้องกรอกครบ 3 ช่อง: เอกสาร หน้า/มาตรา ข้อความอ้างอิง")
                break
            url = next((e.url for e in old.evidence if e.document == document), "") if old else ""
            evidence.append(Evidence(document, locator, quote, False, url))
        if evidence and not answer:
            problems.append("มีหลักฐานแล้วแต่ยังไม่มีคำตอบ")
        if problems:
            return _no("ยังไม่ได้บันทึก: " + " / ".join(problems))
        if found and p.get("version", "0") != str(old.version if old else 0):
            return _no("มีคนแก้ข้อนี้ไปแล้ว กรุณาเปิดหน้าใหม่ (ยังไม่ได้บันทึก)", "stale")

        category = found["category_code"] if found else p["category"]
        faq_id = faq_id or self._editor.new_code(category)
        topic, aspect, subject = self._editor.tags(faq_id)
        variants = tuple(dict.fromkeys(v.strip() for v in p.get("phrasings", "").splitlines() if v.strip()))
        self._editor.register(SearchEntry(faq_id, question, (), topic, aspect, subject),
                              dict(self._editor.categories())[category],
                              int(p["priority"]) if p.get("priority") in ("1", "2", "3") else 2)
        self._editor.set_phrasings(faq_id, variants, p["by"])
        if answer:
            kept = tuple(c for c in (old.conditions if old else ()) if c.field != _MEMBER[0])
            if p.get("audience") in ("yes", "no"):
                kept = (Condition(_MEMBER[0], (p["audience"],), _MEMBER[1]), *kept)
            self._editor.add_version(
                FaqVersion(faq_id, 0, answer, tuple(evidence), "draft", since,
                           old.effective_to if old else None, kept, "", spoken, key),
                question, p["by"])
        return _ok("บันทึกแล้ว รอผู้ตรวจ" if answer else "บันทึกคำถามแล้ว ยังไม่มีคำตอบ", id=faq_id)

    def _review(self, faq: FaqVersion, author: str, by: str, action: str) -> Reply:
        if author in MACHINE_AUTHORS and author != AI_DRAFT_AUTHOR:
            return _no("ข้อนี้เป็นร่างที่โปรแกรมคัดมา ต้องมีเจ้าหน้าที่ตรวจ แก้ และกด \"บันทึก\" ก่อน แล้วให้อีกคนอนุมัติ")
        if by.casefold() == author.casefold():
            return _no("ผู้อนุมัติต้องเป็นคนละคนกับผู้เขียน")
        if action == "approve" and not faq.evidence:
            return _no("อนุมัติไม่ได้: ยังไม่มีหลักฐานอ้างอิง")
        if action == "approve" and author == AI_DRAFT_AUTHOR:  # D-19: one person may approve an AI draft, under these rules
            if not self._editor.evidence_opened(faq.faq_id, faq.version, by):
                return _no("อนุมัติไม่ได้: ท่านยังไม่ได้เปิดดูหลักฐานของเวอร์ชันนี้ (เปิดแผง \"หลักฐาน\" ก่อน)", "evidence_not_opened")
            if (left := self._editor.unresolved_high(faq.faq_id, faq.version)):
                return _no(f"อนุมัติไม่ได้: ยังมีข้อสังเกตระดับสูงที่ยังไม่ได้พิจารณา {left} ข้อ (ใส่บันทึกว่าแก้แล้วหรือเหตุที่ไม่เป็นปัญหา)", "high_open")
        self._editor.review(faq.faq_id, faq.version, by, "approve" if action == "approve" else "return")
        return _ok("อนุมัติแล้ว รอเผยแพร่" if action == "approve" else "ส่งกลับให้ผู้เขียนแก้แล้ว")

    def _publish(self, faq_id: str, version: int, by: str) -> Reply:
        try:
            self._editor.release([(faq_id, version)], by)
        except ValueError as refused:
            reasons = [thai for english, thai in _REASONS.items() if english in str(refused)]
            return _no("เผยแพร่ไม่ได้: " + " / ".join(reasons or [str(refused)]))
        return _ok("เผยแพร่แล้ว ผู้ใช้จะได้รับคำตอบฉบับนี้")
