"""Approved FAQ versions are immutable and are delivered exactly as stored."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Evidence:
    document: str
    locator: str
    quote: str
    verified: bool
    url: str = ""  # approved link to the exact document version, never generated


@dataclass(frozen=True)
class Condition:
    """Applicability rule written and approved by a human, with its clarifying question."""

    field: str
    allowed: tuple[str, ...]
    question: str


@dataclass(frozen=True)
class FaqVersion:
    faq_id: str
    version: int
    answer: str
    evidence: tuple[Evidence, ...]
    status: str
    effective_from: date
    effective_to: date | None
    conditions: tuple[Condition, ...] = ()
    content_hash: str = ""  # recorded when the version was approved
    spoken: str = ""  # short version written by the expert for listening; optional
    key: str = ""  # the sentences of the answer that reply to the question, verbatim; optional


@dataclass(frozen=True)
class SearchEntry:
    """Search metadata, kept apart from the approved content."""

    faq_id: str
    question: str
    aliases: tuple[str, ...] = ()
    topic: str = ""  # Topic.id; "a+b" (sorted) for a comparison of two topics
    aspect: str = ""  # definition, eligibility, amount, procedure, documents, form, ...
    subject: str = "self"  # self, spouse, parent, child, third_party


@dataclass(frozen=True)
class Topic:
    id: str
    label: str
    keywords: tuple[str, ...]


PREVIEW_STATUS = "poc_draft"  # unreviewed content, deliverable only in preview mode


def content_hash(faq: FaqVersion) -> str:
    """Hash of everything an approver signs off, so later edits are detected."""
    parts = [faq.faq_id, str(faq.version), faq.answer,
             faq.effective_from.isoformat(), str(faq.effective_to),
             str(len(faq.evidence))]
    parts += [v for e in faq.evidence for v in (e.document, e.locator, e.quote, e.url)]
    for c in faq.conditions:
        parts += [c.field, str(len(c.allowed)), *c.allowed, c.question]
    if faq.spoken:  # added later: versions without one keep their hash
        parts += ["spoken", faq.spoken]
    if faq.key:
        parts += ["key", faq.key]
    # Length prefixes keep field boundaries unambiguous.
    data = "".join(f"{len(p)}:{p}" for p in parts)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def refusal_reason(faq: FaqVersion, today: date, preview: bool = False) -> str:
    """Return why this version must not be delivered, or an empty string.

    preview is for reviewers only: it also admits drafts whose evidence is unverified.
    """
    if faq.status == "disputed":  # sources conflict: block and escalate
        return "disputed"
    if faq.status != "published" and not (preview and faq.status == PREVIEW_STATUS):
        return "not_published"
    if today < faq.effective_from or (faq.effective_to and today > faq.effective_to):
        return "not_effective"
    if not faq.evidence or not (preview or all(e.verified for e in faq.evidence)):
        return "evidence_unverified"
    if content_hash(faq) != faq.content_hash:
        return "content_changed"
    return ""


def unmet_conditions(faq: FaqVersion, facts: Mapping[str, str]) -> tuple[bool, Condition | None]:
    """Return (not_applicable, first condition whose fact is still unknown)."""
    if any(c.field in facts and facts[c.field] not in c.allowed for c in faq.conditions):
        return True, None
    return False, next((c for c in faq.conditions if c.field not in facts), None)
