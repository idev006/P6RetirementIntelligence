"""Adding a legal document to the system (SU22): what a text must be before it is kept. Pure rules."""

from __future__ import annotations

import hashlib

MIN_CHARS = 50
MAX_BYTES = 2_000_000
MAX_TITLE = 200
DAMAGED_RATIO = 0.005  # share of private-use characters that means a copy of a PDF went wrong


def clean(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def document_id(text: str) -> str:
    """The same text always gets the same id, so it cannot be added twice under two names."""
    return f"u-{sha256(text)[:10]}"


def problems(title: str, text: str) -> list[str]:
    """Why this document is refused, in Thai. Empty when it can be kept."""
    found = []
    if not title.strip():
        found.append("ยังไม่ได้ใส่ชื่อเอกสาร")
    elif len(title.strip()) > MAX_TITLE:
        found.append(f"ชื่อเอกสารยาวเกิน {MAX_TITLE} ตัวอักษร")
    if "\x00" in text:
        found.append("ไฟล์นี้ไม่ใช่ข้อความ (เช่น PDF หรือรูปภาพ) ให้ใช้ไฟล์ข้อความ .txt หรือคัดลอกข้อความมาวาง")
    elif "�" in text:
        found.append("อ่านภาษาไทยในไฟล์ไม่ได้ (ไฟล์ไม่ใช่ UTF-8) ให้บันทึกเป็น UTF-8 ก่อน")
    elif sum("" <= ch <= "" for ch in text) > DAMAGED_RATIO * max(len(text), 1):
        found.append("ข้อความเสียหายจากการคัดลอก (มีอักขระแปลกปลอม) ให้คัดลอกจากต้นฉบับใหม่ หรือใช้ไฟล์ข้อความที่ถูกต้อง")
    if len(text.strip()) < MIN_CHARS:
        found.append(f"ข้อความสั้นเกินไป (อย่างน้อย {MIN_CHARS} ตัวอักษร)")
    if len(text.encode("utf-8")) > MAX_BYTES:
        found.append(f"ข้อความใหญ่เกิน {MAX_BYTES // 1_000_000} MB")
    return found
