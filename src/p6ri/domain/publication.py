"""What a FAQ version needs before it may be published (blueprint §7)."""

from __future__ import annotations

from dataclasses import dataclass

from p6ri.domain.faq import FaqVersion

STATUSES = ("question", "draft", "poc_draft", "published", "withdrawn", "suspended", "disputed")


@dataclass(frozen=True)
class Authorship:
    author: str = ""
    reviewer: str = ""


def publication_problems(faq: FaqVersion, who: Authorship) -> list[str]:
    problems = []
    if not faq.answer.strip():
        problems.append("no answer")
    if not faq.evidence:
        problems.append("no evidence")
    elif not all(e.document and e.locator and e.quote for e in faq.evidence):
        problems.append("evidence needs document, locator and exact quote")
    elif not all(e.verified for e in faq.evidence):
        problems.append("evidence not verified by a person")
    if not who.author or not who.reviewer:
        problems.append("author and reviewer are required")
    elif who.author.strip().casefold() == who.reviewer.strip().casefold():
        problems.append("the reviewer must be a different person")
    return problems
