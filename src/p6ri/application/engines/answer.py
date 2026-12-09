"""Deterministic answer gate: exact approved text with all references, ask, or abstain.

Payload: faq_ids=A,B (candidates) and fact.<field>=<value> (facts the user asserted).
All candidates must be deliverable; otherwise nothing is delivered.
"""

from __future__ import annotations

from datetime import date

from p6ri.application.ports import Clock, FaqRepository
from p6ri.domain.faq import FaqVersion, refusal_reason, unmet_conditions
from p6ri.domain.messages import Answer, Command, Kind, Reply


def _answer(faq: FaqVersion, preview: bool) -> Answer:
    references = tuple(f"{e.document} | {e.locator} | {e.quote}" for e in faq.evidence)
    links = tuple(dict.fromkeys(e.url for e in faq.evidence if e.url))
    since = "" if faq.effective_from == date.min else faq.effective_from.isoformat()
    return Answer(faq.faq_id, faq.version, faq.answer, references, links, since, preview,
                  faq.spoken, faq.key)


class AnswerEngine:
    name = "answer"
    commands = ("answer.get",)

    def __init__(self, faqs: FaqRepository, clock: Clock, preview: bool = False) -> None:
        self._faqs = faqs
        self._clock = clock
        self._preview = preview

    def handle(self, command: Command) -> Reply:
        ids = dict.fromkeys(i.strip() for i in command.payload.get("faq_ids", "").split(","))
        ids.pop("", None)
        facts = {k.removeprefix("fact."): v for k, v in command.payload.items()
                 if k.startswith("fact.")}
        if not ids:
            return Reply(Kind.ABSTAIN, code="not_found")

        today = self._clock.today()
        selected: list[FaqVersion] = []
        for faq_id in ids:
            faq = self._faqs.get_current(faq_id)
            reason = "not_found" if faq is None else refusal_reason(faq, today, self._preview)
            if reason:
                return Reply(Kind.ABSTAIN, code=reason)
            selected.append(faq)

        checks = [unmet_conditions(faq, facts) for faq in selected]
        if any(not_applicable for not_applicable, _ in checks):
            return Reply(Kind.ABSTAIN, code="not_applicable")
        for _, missing in checks:
            if missing:
                return Reply(Kind.CLARIFY, missing.question, code=f"missing:{missing.field}")
        code = "unverified_preview" if self._preview else ""
        answers = tuple(_answer(faq, self._preview) for faq in selected)
        return Reply(Kind.ANSWER, code=code, answers=answers)
