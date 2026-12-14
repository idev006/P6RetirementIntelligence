"""Query pipeline: intake, privacy, normalise, calculation, retrieve, decide, answer gate.

Each stage may stop the pipeline. The trace records stages, never the user's text.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace

from p6ri.application.ports import Chooser, Engine
from p6ri.domain.dialogue import MAX_QUESTION, NOT_A_MEMBER, PERSONAL_AMOUNT, PERSONAL_DATA
from p6ri.domain.messages import NONE, UNCLEAR, Candidate, Command, Kind, Reply
from p6ri.domain.thai_text import normalize

# "หรือไม่" is a yes/no question marker, not a negation.
_NEGATION = re.compile(r"(?<!หรือ)ไม่(?!เกิน|ทราบ|รู้|แน่ใจ)|มิได้")


@dataclass(frozen=True)
class Policy:
    """Decision thresholds. Tuned on the development question set only."""

    min_score: float = 0.30
    margin: float = 0.05
    max_options: int = 3
    # Without an external verdict, only a match at least this similar is answered outright.
    sure: float = 0.60
    # With an external verdict, a match less similar than this is still confirmed with the user
    # first: the models agreeing is not enough to answer. 0 trusts the verdict alone.
    ai_sure: float = 0.40
    # Below this similarity a question is not worth offering when nothing was chosen.
    min_offer: float = 0.20
    # When an external helper is in doubt, this many questions are offered to tap: its own picks
    # first, then the closest others down to fill_score. More buttons, fewer dead ends.
    choices: int = 5
    fill_score: float = 0.10
    # Without a helper, a doubtful match is offered as up to this many questions, filled with the next
    # closest down to offer_score. Inside the bot's subject that also replaces "no answer" when the
    # closest is under min_score. An offer_score not under min_score fills nothing and offers nothing
    # more: with offers=3 that is the behaviour of before 2026-12-14. What is answered outright is
    # decided by sure alone.
    offers: int = 5
    offer_score: float = 0.20
    # Compound terms that name a different right than their shorter parts. A question
    # that mentions one may only be answered by an FAQ whose question mentions it too.
    key_terms: tuple[str, ...] = ("บำเหน็จดำรงชีพ", "บำเหน็จตกทอด", "เงินช่วยพิเศษ")
    # A message that is only one of these names a topic, not a question.
    bare_terms: tuple[str, ...] = (
        "บำนาญ", "บำเหน็จ", "บำเหน็จดำรงชีพ", "บำเหน็จตกทอด", "ดำรงชีพ", "ตกทอด",
        "เงินตกทอด", "กองทุน", "กบข")


class AskPipeline:
    name = "ask"
    commands = ("ask",)

    def __init__(self, search: Engine, answer: Engine, policy: Policy = Policy(),
                 chooser: Chooser | None = None,
                 chooser_for: Callable[[tuple[str, ...]], Chooser] | None = None) -> None:
        self._search = search
        self._answer = answer
        self._policy = policy
        self._chooser = chooser  # fixed by the caller (tests, benchmarks)
        self._chooser_for = chooser_for  # built from the configured models

    def _configured(self, config) -> tuple[Policy, Chooser | None]:
        policy = replace(self._policy,
                         min_score=config.get("retrieval.min_score", self._policy.min_score),
                         margin=config.get("retrieval.margin", self._policy.margin),
                         sure=config.get("retrieval.sure_score", self._policy.sure),
                         ai_sure=config.get("retrieval.ai_sure_score", self._policy.ai_sure),
                         offers=config.get("retrieval.offers", self._policy.offers),
                         offer_score=config.get("retrieval.offer_score", self._policy.offer_score))
        chooser = self._chooser
        if not chooser and self._chooser_for and config.get("ai.enabled"):
            chooser = self._chooser_for(tuple(config["ai.models"]))
        return policy, chooser

    def _ask_fact(self, command: Command, top: Candidate, offered: list[Candidate], trace: list[str],
                  why: str) -> Reply | None:
        """When the FAQ that needs confirming also needs a fact about the user, one question does
        both: it names the FAQ and asks for the fact. Nothing is answered until the user replies."""
        if not self._answer:
            return None
        facts = {k: v for k, v in command.payload.items() if k.startswith("fact.")}
        gate = self._answer.handle(Command("answer.get", {"faq_ids": top.faq_id, **facts}))
        if not gate.code.startswith("missing:"):
            return None
        text = f"เรื่อง: {top.question}\n{gate.text}"
        if len(offered) > 1:  # numbered from 1: what the numbers pick is the list after the first
            others = "\n".join(f"{i}) {c.question}" for i, c in enumerate(offered[1:], 1))
            text += f"\n\nถ้าไม่ใช่เรื่องนี้ เลือกเลขข้อ:\n{others}"
        return replace(gate, text=text, candidates=tuple(offered),
                       data={**gate.data, "confirming": "1"}, trace=(*trace, why, gate.code))

    @staticmethod
    def _filled(first: list[Candidate], relevant: list[Candidate], policy: Policy) -> list[Candidate]:
        have = {c.faq_id for c in first}
        others = [c for c in relevant if c.faq_id not in have and c.score >= policy.fill_score]
        return [*first, *others][: max(policy.choices, len(first))]

    @staticmethod
    def _offered(first: list[Candidate], relevant: list[Candidate], policy: Policy, helper: bool) -> list[Candidate]:
        """What is shown to tap when nothing was chosen: with a helper as before, without one wider."""
        if helper:
            return first[: policy.max_options]
        low = policy.offer_score < policy.min_score
        others = [c for c in relevant if low and c not in first and c.score >= policy.offer_score]
        return [*first, *others][: policy.offers]

    def handle(self, command: Command) -> Reply:
        policy, chooser = self._configured(command.config)
        trace: list[str] = []

        def stop(kind: Kind, code: str, text: str = "", candidates=()) -> Reply:
            return Reply(kind, text, code, candidates=tuple(candidates), trace=(*trace, code))

        question = command.payload.get("q", "").strip()
        if not question or len(question) > MAX_QUESTION:
            return stop(Kind.ABSTAIN, "invalid_question")
        trace.append("intake")

        text = normalize(question)
        if PERSONAL_DATA.search(text) or PERSONAL_DATA.search(question):
            return stop(Kind.ABSTAIN, "personal_data",
                        "กรุณาอย่าส่งเลขบัตร เลขบัญชี หรือเบอร์โทรในแชต")
        trace.append("privacy")

        if PERSONAL_AMOUNT.search(text):
            return stop(Kind.ABSTAIN, "calculator_not_approved",
                        "ระบบยังไม่คำนวณจำนวนเงินรายบุคคล กรุณาติดต่อเจ้าหน้าที่")
        trace.append("calculation")

        # Meaning search only widens what the chooser is shown; without a chooser nothing changes.
        wider = {"meaning": "1"} if chooser and command.config.get("retrieval.meaning") else {}
        found = self._search.handle(Command("retrieval.search", {"q": question, **wider})).candidates
        trace.append("retrieve")
        named = [term for term in policy.key_terms if term in text]
        relevant = [c for c in found if all(term in normalize(c.question) for term in named)]
        # A member is never offered what is written for non-members (another formula, another amount),
        # unless that is what they ask about.
        if command.payload.get("fact.gpf_member") == "yes" and not NOT_A_MEMBER.search(text):
            relevant = [c for c in relevant if not NOT_A_MEMBER.search(normalize(c.question))]
            found = [c for c in found if not NOT_A_MEMBER.search(normalize(c.question))]
        choice = None
        if text in policy.bare_terms:
            offered = [c for c in relevant if text in normalize(c.question)] or relevant
            if offered:
                choice = tuple(c.faq_id for c in offered[: policy.max_options])
                trace.append("bare_term")
        # An exact question match needs no external help.
        elif chooser and relevant and relevant[0].score < 0.999:
            choice = chooser.choose(question, relevant)
            trace.append("choose" if choice else "choose:unavailable")
        if isinstance(choice, tuple):
            proposed = [c for c in relevant if c.faq_id in choice]
            if "bare_term" not in trace:
                proposed = self._filled(proposed, relevant, policy)
            options = "\n".join(f"{i}) {c.question}" for i, c in enumerate(proposed, 1))
            lead = "ต้องการถามข้อนี้ใช่หรือไม่" if len(proposed) == 1 else "หมายถึงข้อใด (พิมพ์เลขข้อ)"
            return stop(Kind.CLARIFY, "confirm", f"{lead}\n{options}", proposed)
        if choice == NONE:
            return stop(Kind.ABSTAIN, "no_match", "ยังไม่มีคำตอบที่ตรงกับคำถามนี้")
        if choice == UNCLEAR:
            close = [c for c in relevant if c.score >= policy.min_offer][: policy.max_options]
            if not close:  # saying "not yet" beats asking the user to pick unrelated questions
                return stop(Kind.ABSTAIN, "no_match", "ยังไม่มีคำตอบที่ตรงกับคำถามนี้", found[:1])
            close = self._filled(close, relevant, policy)
            options = "\n".join(f"{i}) {c.question}" for i, c in enumerate(close, 1))
            return stop(Kind.CLARIFY, "ambiguous", f"หมายถึงข้อใด\n{options}", close)
        if choice:
            strong = [c for c in relevant if c.faq_id == choice]
        else:
            strong = [c for c in relevant if c.score >= policy.min_score]
        if not strong:
            # Nothing is close enough to answer with. Inside the bot's subject (the caller says so) the
            # closest questions are still worth a tap; anything else is declined as before.
            low = [] if chooser or not command.payload.get("in_domain") else self._offered([], relevant, policy, False)
            if low:
                options = "\n".join(f"{i}) {c.question}" for i, c in enumerate(low, 1))
                lead = "ต้องการถามข้อนี้ใช่หรือไม่" if len(low) == 1 else "หมายถึงข้อใด (พิมพ์เลขข้อ)"
                return stop(Kind.CLARIFY, "unsure", f"{lead}\n{options}", low)
            return stop(Kind.ABSTAIN, "no_match", "ยังไม่มีคำตอบที่ตรงกับคำถามนี้", found[:1])
        top: Candidate = strong[0]
        close = [c for c in strong if top.score - c.score < policy.margin]
        if len(close) > 1:
            close = self._offered(close, relevant, policy, bool(chooser))
            options = "\n".join(f"{i}) {c.question}" for i, c in enumerate(close, 1))
            return stop(Kind.CLARIFY, "ambiguous", f"หมายถึงข้อใด\n{options}", close)
        if _NEGATION.search(text) and not _NEGATION.search(normalize(top.question)):
            if asked := self._ask_fact(command, top, [top], trace, "negation"):
                return asked
            return stop(Kind.CLARIFY, "negation",
                        f"คำถามมีคำปฏิเสธ ต้องการถามว่า \"{top.question}\" ใช่หรือไม่", [top])
        # Similar letters are not the same meaning. With nobody to confirm a weak match, ask the
        # user, unless they named the topic this FAQ is filed under.
        same_topic = top.faq_id in command.payload.get("on_topic", "").split(",")
        if not choice and top.score < policy.sure and not same_topic:
            offered = self._offered(strong, relevant, policy, bool(chooser))
            options = "\n".join(f"{i}) {c.question}" for i, c in enumerate(offered, 1))
            lead = "ต้องการถามข้อนี้ใช่หรือไม่" if len(offered) == 1 else "หมายถึงข้อใด (พิมพ์เลขข้อ)"
            return stop(Kind.CLARIFY, "unsure", f"{lead}\n{options}", offered)
        if choice and top.score < policy.ai_sure:
            offered = self._filled([top], relevant, policy)
            if asked := self._ask_fact(command, top, offered, trace, "unsure"):
                return asked
            options = "\n".join(f"{i}) {c.question}" for i, c in enumerate(offered, 1))
            lead = "ต้องการถามข้อนี้ใช่หรือไม่" if len(offered) == 1 else "หมายถึงข้อใด (พิมพ์เลขข้อ)"
            return stop(Kind.CLARIFY, "unsure", f"{lead}\n{options}", offered)
        trace.append("decide")

        facts = {k: v for k, v in command.payload.items() if k.startswith("fact.")}
        reply = self._answer.handle(Command("answer.get", {"faq_ids": top.faq_id, **facts}))
        return replace(reply, candidates=(top,), trace=(*trace, f"gate:{reply.kind.value}"))
