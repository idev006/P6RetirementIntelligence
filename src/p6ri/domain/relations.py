"""Rules that connect FAQ and law sections. Deterministic and reproducible."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

MAX_RELATED = 3
_THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_NUMBER = r"[๐-๙0-9]+(?:/[๐-๙0-9]+)?"
_REFERENCE = re.compile(rf"(?:มาตรา|ม\.)\s*({_NUMBER})((?:\s*(?:,|และ|หรือ)\s*(?:มาตรา\s*)?{_NUMBER})*)")
# What people usually need to know next, and what they should know first.
_NEXT = {"definition": ("eligibility", "amount"), "eligibility": ("amount", "procedure", "exception"),
         "amount": ("eligibility", "procedure"), "procedure": ("documents", "time"),
         "exception": ("eligibility", "amount"), "welfare": ("eligibility",), "loan": ("amount",)}
# A document higher in this list prevails over a lower one when they disagree.
_KINDS = (("act", "พ.ร.บ|พระราชบัญญัติ"), ("decree", "พ.ร.ฎ|พระราชกฤษฎีกา"),
          ("ministerial", "กฎกระทรวง"), ("circular", "หนังสือเวียน"), ("manual", "คู่มือ|ขั้นตอน"))


def document_kind(title: str) -> str:
    return next((kind for kind, pattern in _KINDS if re.match(pattern, title)), "other")


def section_numbers(text: str) -> list[str]:
    """Section numbers named in a text, as Arabic digits, in order, without repeats."""
    found: list[str] = []
    for match in _REFERENCE.finditer(text):
        found += re.findall(_NUMBER, match[1] + match[2])
    return list(dict.fromkeys(n.translate(_THAI_DIGITS) for n in found))


@dataclass(frozen=True)
class Item:
    faq_id: str
    topic: str = ""
    aspect: str = ""
    subject: str = "self"
    sections: tuple[str, ...] = ()  # "<document>:<number>" cited by its evidence


def related(items: Sequence[Item], refers: Mapping[str, Sequence[str]]) -> dict[str, list[str]]:
    """For each FAQ, up to three others: next questions of its topic, then linked sections."""
    result = {}
    for item in items:
        chosen: list[str] = []
        for aspect in _NEXT.get(item.aspect, ()):
            chosen += [o.faq_id for o in items if item.topic and
                       (o.topic, o.aspect, o.subject) == (item.topic, aspect, item.subject)]
        linked = {t for s in item.sections for t in refers.get(s, ())}
        chosen += [o.faq_id for o in items if linked & set(o.sections)]
        chosen += [o.faq_id for o in items if set(item.sections) & set(o.sections)]
        result[item.faq_id] = [f for f in dict.fromkeys(chosen) if f != item.faq_id][:MAX_RELATED]
    return result
