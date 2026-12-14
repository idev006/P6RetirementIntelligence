"""Conversation workflow (ORC-01): route each turn to fixed text, an FAQ or a question back.

Payload: user=<pseudonymous key>  q=<message>
Every reply carries text or approved answers; nothing here composes legal content.
"""

from __future__ import annotations

import re
import secrets
import threading
from dataclasses import dataclass, replace

from p6ri.application.ports import (change_token, Clock, Engine, GapLog, QuestionLog, SearchCatalog,
                                    SessionStore)
from p6ri.domain.config import DEFAULTS
from p6ri.domain.dialogue import (BACK_TO_SELF, MAX_QUESTION, OFF_MENU_BENEFIT, family_overview, stated_membership, is_follow_up, JOINERS, PERSONAL_AMOUNT, PERSONAL_DATA,
                                  TOPIC_LEAD, Reading, plain_reply, read)
from p6ri.domain.faq import SearchEntry
from p6ri.domain.messages import Candidate, Choice, Command, Kind, Reply
from p6ri.domain.session import RETENTION_DAYS, Session
from p6ri.domain.thai_text import normalize
from p6ri.domain.voices import DEFAULT_VOICE, PARTICLE, particle
from p6ri.orchestration.pension_case import PensionCase

_RESET = {"reset", "เริ่มใหม่", "เริ่มเรื่องใหม่", "ลืมข้อมูลก่อนหน้า", "เริ่มเรื่องใหม่ลืมข้อมูลก่อนหน้า"}
_MUTE, _UNMUTE = "ปิดเสียง", "เปิดเสียง"
_AGREE = {"ยินยอม", "ฉันยินยอม", "ยอมรับ"}
_DISAGREE = {"ไม่ยินยอม", "ถอนความยินยอม", "ยกเลิกความยินยอม", "ไม่ยอมรับ"}
_YES = {"ใช่", "เป็น", "เป็นสมาชิก", "เป็นสมาชิกกบข", "ถูกต้อง"}
_NO = {"ไม่", "ไม่ใช่", "ไม่เป็น", "ไม่ได้เป็น", "ไม่เป็นสมาชิก", "ไม่ได้เป็นสมาชิก"}
# A whole message stating membership. "สมมติ..." and questions do not match.
_MEMBERSHIP = re.compile(
    r"(?:จำผิด|ขอแก้|ที่จริง)? ?(?:ผม|ฉัน|ดิฉัน)?(ไม่ได้เป็น|ไม่เป็น|ไม่ใช่|เป็น)สมาชิก ?(?:กบข)?")
_HISTORY_LIMIT = 20
_NOT_THIS = "ไม่ใช่เรื่องนี้"  # said to a question that named the FAQ it was about
_WHY_NOT_MEMBER = ("เพราะท่านแจ้งไว้ว่าไม่เป็นสมาชิก กบข. ข้อมูลชุดนี้เป็นของสมาชิก กบข. "
                   "ถ้าแจ้งผิด พิมพ์ เป็น หรือพิมพ์ เริ่มใหม่")
_DIGITS = re.compile(r"[0-9๐-๙](?:[ -]?[0-9๐-๙]){4,}")  # ids, accounts, phones
_NEXT = "ถามต่อข้อ"  # button under an answer; the text lists the same questions by number
_PICK = re.compile(r"(?:ถามต่อ)?(?:ข้อ(?:ที่)?)? ?(\d+)")  # "2", "ข้อ 2", "ถามต่อข้อ 2": what a numbered button says
_UNSURE = "ไม่แน่ใจ"
_MEMBER_BUTTONS = (Choice("เป็น", "เป็น"), Choice("ไม่เป็น", "ไม่เป็น"))
# Sections of the channel's menu (config/menu.json) on subjects that have no topic of their own.
_MORE_SECTIONS = ("เมนูรักษาพยาบาล", "เมนูครอบครัวและทายาท")
_COVERS = "ระบบนี้ตอบเรื่องสิทธิและสวัสดิการเมื่อเกษียณ"
_IS_UNSURE = re.compile(r"(?:ผม|ฉัน|ดิฉัน)?(?:ก็)?(?:ยัง)?(?:ไม่แน่ใจ|ไม่รู้|ไม่ทราบ|จำไม่ได้)(?:เลย|เหมือนกัน)?(?:ว่า.*)?")

TEXT = {
    "personal_data": "กรุณาอย่าส่งเลขบัตร เลขบัญชี หรือเบอร์โทรในแชต",
    "invalid_question": "กรุณาพิมพ์คำถามสั้นๆ เป็นข้อความ",
    "reset": "เริ่มเรื่องใหม่แล้ว ลบข้อมูลที่แจ้งไว้",
    "fact_updated": "บันทึกข้อมูลที่ท่านแจ้งแล้ว",
    "rephrase": "กรุณาพิมพ์คำถามใหม่ให้ละเอียดขึ้น",
    "thanks": "ยินดี{p} หากมีคำถามอื่นพิมพ์ได้เลย",
    "done": "รับทราบ{p} ถามเรื่องต่อไปได้เลย หรือเลือกหัวข้อ",
    "not_applicable": "ข้อมูลชุดนี้ใช้กับกรณีของท่านไม่ได้ กรุณาติดต่อเจ้าหน้าที่",
    "disputed": "ข้อมูลเรื่องนี้อยู่ระหว่างตรวจสอบ กรุณาติดต่อเจ้าหน้าที่",
    "unavailable": "ยังไม่มีคำตอบที่ใช้ได้สำหรับเรื่องนี้ กรุณาติดต่อเจ้าหน้าที่",
    "no_match": "ยังไม่มีคำตอบที่ตรงกับคำถามนี้ ลองถามให้เจาะจงขึ้น หรือติดต่อเจ้าหน้าที่",
    "out_of_scope": "ระบบตอบได้เฉพาะเรื่องสิทธิและสวัสดิการเมื่อเกษียณ ลองเลือกหัวข้อ หรือพิมพ์คำถามใหม่",
    "no_match_for_subject": "ยังไม่มีคำตอบที่รับรองสำหรับกรณีของบุคคลนี้ กรุณาติดต่อเจ้าหน้าที่",
    "unverified_claim": "ยังไม่มีข้อมูลที่รับรอง จึงยืนยันเรื่องที่ได้ยินมาไม่ได้ กรุณาตรวจสอบกับเจ้าหน้าที่",
    "no_context": "หมายถึงเรื่องใด กรุณาถามเรื่องที่ต้องการก่อน",
    "no_link": "ยังไม่มีลิงก์เอกสารต้นฉบับที่รับรองไว้ กรุณาติดต่อเจ้าหน้าที่",
    "no_plain_version": "ยังไม่มีฉบับอธิบายแบบง่ายที่รับรองไว้ ระบบจะไม่เรียบเรียงเอง กรุณาสอบถามเจ้าหน้าที่",
    "no_advice": "ระบบแสดงข้อมูลเปรียบเทียบได้ แต่ไม่แนะนำว่าท่านควรเลือกอะไร กรุณาปรึกษาเจ้าหน้าที่",
    "which_case": "หมายถึงออกจากงานกรณีใด (พิมพ์เลขข้อ)",
    # Same words as web/calc/src/views/MyRightsView.vue.
    "method_first": "ถ้าต้องการดูวิธีคำนวณ ขอทราบก่อนว่า",
    "unsure_member": "ดูได้จากแอป กบข. (ถ้าเข้าใช้ได้แปลว่าเป็นสมาชิก) หรือถามฝ่ายการเงินต้นสังกัด",
    "voice_off": "ปิดเสียงแล้ว จะตอบเป็นข้อความอย่างเดียว พิมพ์ เปิดเสียง เมื่อต้องการฟังอีก",
    "voice_on": "เปิดเสียงแล้ว",
    "consent_yes": "ขอบคุณ{p} บันทึกความยินยอมแล้ว เริ่มถามได้เลย เลือกหัวข้อหรือพิมพ์คำถาม",
    "consent_no": "ท่านยังไม่ได้ยินยอม จึงใช้งานระบบนี้ไม่ได้ หากเปลี่ยนใจ พิมพ์ ยินยอม",
}


def say(kind: Kind, code: str, text: str = "") -> Reply:
    return Reply(kind, text or TEXT[code], code)


def clarify_between(entries: list[SearchEntry], code: str, lead: str) -> Reply:
    options = "\n".join(f"{i}) {e.question}" for i, e in enumerate(entries, 1))
    return Reply(Kind.CLARIFY, f"{lead}\n{options}", code,
                 candidates=tuple(Candidate(e.faq_id, e.question, 1.0) for e in entries))


def picked(message: str, count: int) -> int | None:
    """Index of the item that a typed "2", "ข้อ 2" or "ถามต่อข้อ 2" picks from a list of count."""
    found = _PICK.fullmatch(plain_reply(message))
    return int(found[1]) - 1 if found and 1 <= int(found[1]) <= count else None


@dataclass(frozen=True)
class Turn:
    reply: Reply
    session: Session


class ConversationEngine:
    name = "conversation"
    commands = ("chat",)

    def __init__(self, ask: Engine, answer: Engine, catalog: SearchCatalog,
                 sessions: SessionStore, clock: Clock, gaps: GapLog, contact: str,
                 questions: QuestionLog | None = None, sections: dict | None = None,
                 not_covered: list | None = None, pension: PensionCase | None = None,
                 member_versions: list | None = None) -> None:
        # The same question written for each group: (FAQ, "yes" | "no") -> the FAQ for that group.
        self._versions = {(theirs, said): ours for member, other in member_versions or []
                          for theirs, said, ours in ((member, "no", other), (other, "yes", member))}
        self._pension = pension  # None: its rules are not usable here
        # Subjects there are no rules for (config/not_covered.json).
        self._not_covered = not_covered or []
        # What the channel's menu buttons say -> {"title": ..., "questions": [FAQ ids]}.
        self._sections = {normalize(k): v for k, v in (sections or {}).items()}
        self._questions = questions
        self._identified = False  # this turn belongs to a user whose history is kept
        # Groups the messages of one conversation. Kept in memory only, so that nothing on disk
        # links a stored question to a user.
        self._conversations: dict[str, str] = {}
        self._ask = ask
        self._answer = answer
        self._sessions = sessions
        self._clock = clock
        self._gaps = gaps
        self._default_contact = self._contact = contact
        self._config: dict = {}
        self._turn = threading.Lock()
        self._catalog = catalog
        self._related = catalog.related
        self._load_catalog()

    def _load_catalog(self) -> None:
        self._token = change_token(self._catalog)
        self._entries = {e.faq_id: e for e in self._catalog.entries()}
        self._topics = self._catalog.topics()
        self._by_question = {normalize(e.question): e.faq_id for e in self._entries.values()}

    # ----- turn handling -----

    def handle(self, command: Command) -> Reply:
        # One turn at a time: the request's settings are held on the engine, and two turns of
        # one user must not both read the same state. The LINE server already has one worker.
        with self._turn:
            if change_token(self._catalog) != self._token:
                self._load_catalog()
            reply = self._handle(command)
            word = particle(command.config.get("voice.name", DEFAULT_VOICE))
            reply = replace(reply, text=reply.text.replace(PARTICLE, word))
            if self._identified:
                data = {**reply.data, "identified": "1"}
                if not command.config.get("privacy.consent_flow", True):
                    data["consent"] = "yes"  # not asked: the channel records who this is
                reply = replace(reply, data=data)
                self._note(command, reply)
        return reply

    def _note(self, command: Command, reply: Reply) -> None:
        """Keep the turn (what was typed and what the system said) for analysis."""
        text = command.payload.get("q", "").strip()
        if not self._questions or not command.config.get("questions.keep", True) or not text:
            return
        if reply.code == "personal_data":
            text = "[ข้อความมีเลขประจำตัวหรือเบอร์โทร]"
        user = command.payload.get("user", "")
        conversation = self._conversations.setdefault(user, secrets.token_hex(4))
        self._questions.record(
            conversation, _DIGITS.sub("[ตัวเลข]", text),
            reply.code, ",".join(a.faq_id for a in reply.answers),
            command.config.get("questions.retention_days", 365), user,
            "\n".join([reply.text, *(f"[{a.faq_id} v{a.version}]" for a in reply.answers)]).strip())

    def _gate_consent(self, user: str, question: str, session: Session) -> Reply | None:
        """Without consent nothing is processed or kept: the user only sees what is asked."""
        today = self._clock.today()
        word = plain_reply(question)
        agreed = session.consent == "yes" or (
            session.consent != "no" and self._questions.has_consent(user))
        if word in _DISAGREE or (not agreed and word in _AGREE):
            agreed = word in _AGREE
            self._sessions.save(user, replace(session, consent="yes" if agreed else "no",
                                              updated=today))
            self._conversations.pop(user, None)
            self._identified = agreed
            reply = say(Kind.INFO, "consent_yes" if agreed else "consent_no")
            buttons = self._topic_buttons() if agreed else (Choice("ยินยอม", "ยินยอม"),)
            return replace(reply, choices=buttons, data={"consent": "yes" if agreed else "no"})
        if agreed:
            return None
        days = self._config.get("questions.retention_days", 365)
        text = self._config.get("questions.notice", "").replace("{days}", str(days))
        return Reply(Kind.CLARIFY, text, "consent_needed",
                     choices=(Choice("ยินยอม", "ยินยอม"), Choice("ไม่ยินยอม", "ไม่ยินยอม")))

    def _handle(self, command: Command) -> Reply:
        self._config = command.config
        # A text the administrator has set wins; the untouched placeholder gives way to the contact file.
        configured = command.config.get("communication.contact", "")
        self._contact = configured if configured not in ("", DEFAULTS["communication.contact"]) else self._default_contact
        user = command.payload.get("user", "")
        question = command.payload.get("q", "").strip()
        self._identified = False
        if not user or not question or len(question) > MAX_QUESTION:
            return replace(say(Kind.ABSTAIN, "invalid_question"), choices=self._topic_buttons())

        today = self._clock.today()
        session = self._sessions.get(user)
        retention = command.config.get("context.retention_days", RETENTION_DAYS)
        if session.updated and (today - session.updated).days > retention:
            session = Session(version=session.version, consent=session.consent)
        if self._questions:
            if command.config.get("privacy.consent_flow", True):
                gate = self._gate_consent(user, question, session)
                if gate:
                    return gate
                session = replace(session, consent="yes")
            self._identified = True
        # Checked before search and state so that such data reaches neither them nor AI.
        if PERSONAL_DATA.search(question) or PERSONAL_DATA.search(normalize(question)):
            return replace(say(Kind.ABSTAIN, "personal_data"), choices=self._topic_buttons())
        if normalize(question) in _RESET:
            self._sessions.delete(user)
            self._conversations.pop(user, None)
            if session.consent:  # consent is not part of what "start again" forgets
                self._sessions.save(user, Session(consent=session.consent, updated=today))
            return replace(say(Kind.INFO, "reset"), choices=self._topic_buttons())

        question = self._asked_next(question, session)
        section = self._sections.get(normalize(question))
        if not section and (whose := family_overview(question)):
            section = self._sections.get(normalize(f"ภาพรวม{whose}"))
        if section:
            return self._section(user, section, session, today)
        if gap := self._gap_in(normalize(question)):
            return self._say_not_covered(user, gap, session, today)

        if normalize(question) in (_MUTE, _UNMUTE):
            muted = normalize(question) == _MUTE
            self._sessions.save(user, replace(session, muted=muted, related=(), updated=today))
            reply = say(Kind.INFO, "voice_off" if muted else "voice_on")
            buttons = (Choice(_UNMUTE, _UNMUTE),) if muted else ()
            return replace(reply, choices=buttons + self._topic_buttons(),
                           data={"muted": "1"} if muted else {})

        turn = self._pending(question, session) or self._route(question, session)
        reply = replace(turn.reply, choices=turn.reply.choices or self._choices(turn.reply))
        # The questions numbered under this answer: a typed number picks from them next turn.
        listed = tuple(self._by_question.get(normalize(c.value), "") for c in reply.choices
                       if c.label.startswith(_NEXT))
        self._sessions.save(user, replace(turn.session, related=listed, updated=today))
        return replace(reply, data={**reply.data, "muted": "1"}) if session.muted else reply

    def _asked_next(self, question: str, session: Session) -> str:
        """A number typed under an answer becomes the question its button would have sent."""
        pick = None if session.options else picked(question, len(session.related))
        entry = self._entries.get(session.related[pick]) if pick is not None else None
        return entry.question if entry else question

    def _section(self, user: str, section: dict, session: Session, today) -> Reply:
        """A menu button: the questions filed under it, to tap. Only ones that can be answered now."""
        entries = [self._entries[f] for f in section.get("questions", []) if f in self._entries]
        lines = "\n".join(f"{i}) {e.question}" for i, e in enumerate(entries, 1))
        choices = tuple(Choice(f"ข้อ {i}", e.question) for i, e in enumerate(entries, 1))
        self._sessions.save(user, replace(self._cleared(session), options=tuple(e.faq_id for e in entries),
                                          updated=today))
        return Reply(Kind.CLARIFY, f"{section.get('title', '')}\n{lines}".strip(), "menu_section",
                     choices=choices or self._topic_buttons())

    def _gap_in(self, text: str) -> dict | None:
        return next((t for t in self._not_covered
                     if all(any(normalize(word) in text for word in group) for group in t["all"])), None)

    def _say_not_covered(self, user: str, gap: dict, session: Session, today) -> Reply:
        """Say plainly that there is no answer: rules that merely look close would mislead."""
        self._gaps.record("not_covered", gap["id"])
        self._sessions.save(user, replace(self._cleared(session), updated=today))
        general = self._entries.get(gap.get("general", ""))
        choices = (Choice("ติดต่อเจ้าหน้าที่", "ติดต่อเจ้าหน้าที่"),)
        if general:
            choices += (Choice(gap["general_label"], general.question),)
        return Reply(Kind.ABSTAIN, gap["message"], "not_covered", choices=choices)

    def _choices(self, reply: Reply) -> tuple[Choice, ...]:
        """What the user can tap next, matching what _pending understands when typed."""
        if len(reply.answers) == 1 and reply.answers[0].text:  # suggest what to ask next
            others = (self._entries.get(f) for f in self._related(reply.answers[0].faq_id))
            found = [e for e in others if e]  # the text lists them under the same numbers
            shown = reply.answers[0]  # a key that is the whole text leaves nothing more to read
            more = ((Choice("ดูตัวบทเต็ม", "ดูตัวบทเต็ม"),)
                    if shown.key and shown.key != shown.text and not reply.data.get("full") else ())
            return more + tuple(Choice(f"{_NEXT} {i}", e.question) for i, e in enumerate(found, 1))
        if reply.code == "missing:gpf_member":
            other: tuple[Choice, ...] = ()
            if reply.data.get("confirming"):  # the other questions by number, or just a way out
                other = tuple(Choice(f"ข้อ {i}", str(i)) for i in range(1, len(reply.candidates))) or (
                    Choice(_NOT_THIS, _NOT_THIS),)
            return (*_MEMBER_BUTTONS, *other, Choice(_UNSURE, _UNSURE))
        if reply.kind is not Kind.CLARIFY or not reply.candidates:
            # No dead ends: whatever was not answered still offers somewhere to go.
            return () if reply.answers else self._topic_buttons()
        if len(reply.candidates) == 1:
            return Choice("ใช่", "ใช่"), Choice("ไม่ใช่", "ไม่ใช่")
        return tuple(Choice(f"ข้อ {i}", str(i)) for i in range(1, len(reply.candidates) + 1))

    def _pending(self, question: str, session: Session) -> Turn | None:
        """Statements about oneself and replies to what the system just asked."""
        text = plain_reply(question)
        if session.waiting_field and normalize(question) == _NOT_THIS:
            others = [self._entries[f] for f in session.options if f in self._entries]
            if not others:
                return Turn(say(Kind.INFO, "rephrase"), self._cleared(session))
            return Turn(clarify_between(others, "pick_one", "หมายถึงข้อใด"),
                        replace(self._cleared(session), options=tuple(e.faq_id for e in others)))
        if session.retry_faq and text in _YES:
            facts = {**session.facts, "gpf_member": "yes"}
            return self._deliver([session.retry_faq], self._cleared(session, facts))
        if session.waiting_field == "gpf_member" and _IS_UNSURE.fullmatch(text):
            return self._unsure_member(session)
        statement = _MEMBERSHIP.fullmatch(text)
        if statement and not session.waiting_field:
            facts = {**session.facts, "gpf_member": "yes" if statement[1] == "เป็น" else "no"}
            return Turn(say(Kind.INFO, "fact_updated"), self._cleared(session, facts))
        if session.waiting_field and (text in _YES or text in _NO or statement):
            yes = text in _YES or bool(statement and statement[1] == "เป็น")
            facts = {**session.facts, session.waiting_field: "yes" if yes else "no"}
            return self._deliver([self._fitting(session.waiting_faq, facts)], self._cleared(session, facts))
        if session.options:
            pick = picked(question, len(session.options))
            if pick is not None:
                return self._deliver([session.options[pick]], self._cleared(session))
            if len(session.options) == 1 and text in _YES:
                return self._deliver([session.options[0]], self._cleared(session))
            if text in _NO:
                return Turn(say(Kind.INFO, "rephrase"), self._cleared(session))
            if text in _YES:  # "yes" cannot pick one of several: ask again, infer nothing
                entries = [self._entries[f] for f in session.options if f in self._entries]  # one may be retired
                return Turn(clarify_between(entries, "pick_one", "กรุณาพิมพ์เลขข้อที่ต้องการ"),
                            session)
        return None

    def _fitting(self, faq_id: str, facts) -> str:
        """The same question as written for the group the person says they are in, when there is one."""
        other = self._versions.get((faq_id, facts.get("gpf_member", "")), "")
        return other if other in self._entries else faq_id

    def _unsure_member(self, session: Session) -> Turn:
        """Say where to find out and ask again. Membership is never guessed; what was pending stays."""
        asked = self._gate([session.waiting_faq], session.facts)
        if not asked.code.startswith("missing:"):  # the FAQ changed meanwhile
            return self._remember(asked, self._cleared(session), session.waiting_faq)
        return Turn(replace(asked, text=f"{TEXT['unsure_member']}\n{asked.text}"), session)

    def _route(self, question: str, session: Session) -> Turn:
        exact = self._by_question.get(normalize(question))
        reading = read(question, self._topics)
        if exact:  # the question of one FAQ, word for word (also what a suggestion button sends)
            turn = self._deliver([exact], self._cleared(session))
            if reading.act == "compare" or self._entries[exact].aspect == "comparison":
                return Turn(turn.reply, replace(turn.session, compared=(exact,)))
            return turn
        if self._pension and (found := self._pension.handle(question, reading, session)):
            reply, after = found
            return Turn(reply, replace(self._cleared(after), case=after.case))
        wanted = (session.want_aspect, session.want_subject)
        session = self._cleared(session)  # a new message drops what was pending
        member = stated_membership(normalize(question))  # "...เป็น กบข. บำนาญเท่าไร" says it: do not ask again
        if member and reading.subject == "self" and not reading.hypothetical:
            session = replace(session, facts={**session.facts, "gpf_member": member})
        # The user is naming the topic we asked for.
        if any(wanted) and reading.topics and not reading.aspect and reading.act == "question":
            asked = replace(reading, aspect=wanted[0], subject=wanted[1] or "self")
            if asked.subject != "self":
                return self._for_subject(asked, asked.topics[0], session)
            return self._follow_up(asked, replace(session, topic=asked.topics[0]))
        if reading.hypothetical:
            return self._hypothetical(question, reading, session)
        handler = getattr(self, f"_act_{reading.act}", None)
        if handler:
            return handler(reading, session)
        return self._question(question, reading, session)

    # ----- fixed replies -----

    def _menu(self, code: str, lead: str, sections: bool = False) -> Reply:
        """The topics to tap; with sections, also the menu sections on subjects that have no topic."""
        buttons = self._topic_buttons() + (tuple(
            Choice(name.removeprefix("เมนู"), name) for name in _MORE_SECTIONS
            if normalize(name) in self._sections) if sections else ())
        labels = "\n".join(f"- {b.label}" for b in buttons)
        return Reply(Kind.CLARIFY, f"{lead}\n{labels}".rstrip(), code, choices=buttons)

    def _topic_buttons(self) -> tuple[Choice, ...]:
        return tuple(Choice(t.label, f"เรื่อง{t.keywords[0]}") for t in self._topics)

    def _act_greeting(self, reading: Reading, session: Session) -> Turn:
        return Turn(self._menu("greeting", f"สวัสดี{{p}} {_COVERS} พิมพ์คำถามได้เลย หรือเลือกเรื่อง:", True), session)

    def _act_help(self, reading: Reading, session: Session) -> Turn:
        lead = f"{_COVERS} พิมพ์คำถามเป็นภาษาไทย พิมพ์ \"เริ่มใหม่\" เพื่อล้างข้อมูล เรื่องที่สอบถามได้:"
        return Turn(self._menu("help", lead, True), session)

    def _act_lost(self, reading: Reading, session: Session) -> Turn:
        return Turn(self._menu("menu", "ต้องการเริ่มจากเรื่องใด (รายการนี้อาจไม่ครบทุกสิทธิ):"), session)

    def _act_thanks(self, reading: Reading, session: Session) -> Turn:
        return Turn(say(Kind.INFO, "thanks"), session)

    def _act_done(self, reading: Reading, session: Session) -> Turn:
        """Forget what was being discussed; keep what the user said about themselves."""
        return Turn(say(Kind.INFO, "done"),
                    replace(session, topic="", last=(), history=(), compared=()))

    def _act_handoff(self, reading: Reading, session: Session) -> Turn:
        return Turn(say(Kind.INFO, "handoff", self._contact), session)

    def _act_vague_money(self, reading: Reading, session: Session) -> Turn:
        if reading.topics:
            return self._topic_options(reading.topics[0], session)
        return Turn(self._menu("which_money", "หมายถึงเงินประเภทใด:"), session)

    # ----- about the previous answer -----

    def _previous(self, session: Session) -> Reply | None:
        """Fetch the last answers again through the gate, so withdrawn content stays hidden."""
        if not session.last:
            return None
        return self._gate(list(session.last), session.facts)

    def _act_source(self, reading: Reading, session: Session, code: str = "references") -> Turn:
        reply = self._previous(session)
        if reply is None:
            return Turn(say(Kind.CLARIFY, "no_context"), session)
        if reply.answers:
            reply = replace(reply, code=code,
                            answers=tuple(replace(a, text="") for a in reply.answers))
        return Turn(reply, session)

    def _act_full(self, reading: Reading, session: Session) -> Turn:
        """The whole text of what was just answered, through the gate again."""
        reply = self._previous(session)
        if reply is None:
            return Turn(say(Kind.CLARIFY, "no_context"), session)
        return Turn(replace(reply, data={**reply.data, "full": "1"}) if reply.answers else reply,
                    session)

    def _act_quote(self, reading: Reading, session: Session) -> Turn:
        return self._act_source(reading, session, "quote")

    def _act_original(self, reading: Reading, session: Session) -> Turn:
        reply = self._previous(session)
        if reply is None:
            return Turn(say(Kind.CLARIFY, "no_context"), session)
        links = [link for a in reply.answers for link in a.links]
        if reply.answers and not links:
            return Turn(say(Kind.INFO, "no_link"), session)
        if links:
            return Turn(say(Kind.INFO, "original", "\n".join(dict.fromkeys(links))), session)
        return Turn(reply, session)

    def _act_temporal(self, reading: Reading, session: Session) -> Turn:
        reply = self._previous(session)
        if reply is None:
            return Turn(say(Kind.CLARIFY, "no_context"), session)
        if not reply.answers:
            return Turn(reply, session)
        since = [a.effective_from for a in reply.answers]
        text = (f"บันทึกไว้ว่ามีผลตั้งแต่ {', '.join(since)} และยังไม่สิ้นผลตามข้อมูลในระบบ"
                if all(since) else "ข้อมูลนี้ยังไม่ได้บันทึกวันมีผล กรุณาตรวจสอบกับเจ้าหน้าที่")
        return Turn(Reply(Kind.INFO, text, "effective"), session)

    def _act_plain(self, reading: Reading, session: Session) -> Turn:
        topic = reading.topics[0] if reading.topics else session.topic
        entry = self._find(topic, "plain")
        if entry:
            return self._deliver([entry.faq_id], session)
        return Turn(say(Kind.INFO, "no_plain_version"), session)

    def _act_resume(self, reading: Reading, session: Session) -> Turn:
        topics = [t for t, _ in session.history if t]
        others = [t for t in dict.fromkeys(topics) if t != session.topic]
        if not others:
            return Turn(say(Kind.CLARIFY, "no_context"), session)
        target = others[0] if "แรก" in reading.text else [t for t in topics if t in others][-1]
        faq_id = [f for t, f in session.history if t == target][-1]
        return self._deliver([faq_id], session)

    # ----- topics -----

    def _find(self, topic: str, aspect: str, subject: str = "self") -> SearchEntry | None:
        return next((e for e in self._entries.values()
                     if topic and (e.topic, e.aspect, e.subject) == (topic, aspect, subject)), None)

    def _topic_options(self, topic: str, session: Session) -> Turn:
        entries = [e for e in self._entries.values()
                   if e.topic == topic and e.subject == "self" and e.aspect != "plain"][:5]
        session = replace(session, topic=topic)
        if not entries:
            return Turn(self._unanswered("no_match", topic), session)
        reply = clarify_between(entries, "topic", "ต้องการทราบข้อใด (พิมพ์เลขข้อ)")
        return Turn(reply, replace(session, options=tuple(e.faq_id for e in entries)))

    def _act_switch(self, reading: Reading, session: Session) -> Turn:
        if reading.topics:
            return self._topic_options(reading.topics[0], session)
        return Turn(self._menu("menu", "ต้องการเปลี่ยนไปเรื่องใด:"), session)

    def _act_compare(self, reading: Reading, session: Session) -> Turn:
        if len(reading.topics) < 2:
            return Turn(self._menu("which_compare", "ต้องการเปรียบเทียบเรื่องใดกับเรื่องใด:"), session)
        pair = reading.topics[:2]
        joint = self._find("+".join(sorted(pair)), "comparison")
        found = [joint] if joint else [self._find(t, "definition") for t in pair]
        if not all(found):
            return Turn(self._unanswered("no_match", pair[0]), session)
        ids = [e.faq_id for e in found]
        turn = self._deliver(ids, session)
        return Turn(turn.reply, replace(turn.session, compared=tuple(ids)))

    def _act_decide(self, reading: Reading, session: Session) -> Turn:
        if not session.compared:
            return Turn(say(Kind.CLARIFY, "no_advice"), session)
        reply = self._gate(list(session.compared), session.facts)
        if reply.answers:
            reply = replace(reply, text=TEXT["no_advice"])
        return Turn(reply, session)

    def _act_overview(self, reading: Reading, session: Session) -> Turn:
        case = "resignation" if "ลาออก" in reading.text else "retirement"
        entry = self._find(case, "overview")
        if entry:
            return self._deliver([entry.faq_id], session)
        return self._act_lost(reading, session)

    def _act_leaving(self, reading: Reading, session: Session) -> Turn:
        if "เกษียณ" in reading.text or "ลาออก" in reading.text:
            return self._act_overview(reading, session)
        entries = [e for e in (self._find("retirement", "overview"),
                               self._find("resignation", "overview")) if e]
        if len(entries) < 2:
            return Turn(self._menu("menu", "หมายถึงเกษียณอายุ หรือลาออก และต้องการเรื่องใด:"), session)
        reply = clarify_between(entries, "which_case", TEXT["which_case"])
        return Turn(reply, replace(session, options=tuple(e.faq_id for e in entries)))

    def _act_exception(self, reading: Reading, session: Session) -> Turn:
        topic = reading.topics[0] if reading.topics else session.topic or "retirement"
        entry = self._find(topic, "exception")
        if entry:
            return self._deliver([entry.faq_id], session)
        return Turn(self._unanswered("no_match", topic), session)

    def _act_rumor(self, reading: Reading, session: Session) -> Turn:
        topic = reading.topics[0] if reading.topics else session.topic
        entry = self._find(topic, "rumor")
        if entry:
            return self._deliver([entry.faq_id], session)
        return Turn(self._unanswered("unverified_claim", topic), session)

    # ----- ordinary questions -----

    def _question(self, question: str, reading: Reading, session: Session) -> Turn:
        topic = reading.topics[0] if reading.topics else session.topic
        previous = self._entries.get(session.last[-1]) if session.last else None
        if previous and BACK_TO_SELF.match(reading.text):
            return self._deliver([previous.faq_id], session)
        if previous and reading.topics and not reading.aspect and reading.text.startswith("แล้ว"):
            entry = self._find(topic, previous.aspect)  # "and gratuity?": the same question
            if entry:
                return self._deliver([entry.faq_id], session)
        if PERSONAL_AMOUNT.search(reading.text):  # before follow-ups: never imply a figure
            return self._search(question, reading, session)
        on_behalf = reading.subject != "self" and (
            reading.aspect == "eligibility" or reading.contextual
            or reading.text.startswith("แล้ว"))
        if on_behalf:
            return self._for_subject(reading, topic, session)
        if reading.contextual:
            return self._follow_up(reading, session)
        if reading.plain and reading.subject == "self":
            entry = self._find(topic, reading.aspect)
            if entry:  # exactly this topic and aspect is asked: no similarity needed
                return self._deliver([entry.faq_id], session)
        if reading.topics:
            parts = self._parts(reading, topic)
            if parts:
                return self._deliver([e.faq_id for e in parts], session)
            bare = TOPIC_LEAD.sub("", reading.text).strip()
            if bare != reading.text and any(
                    bare == normalize(k) for t in self._topics for k in t.keywords):
                return self._topic_options(topic, session)
        return self._search(question, reading, session)

    def _parts(self, reading: Reading, topic: str) -> list[SearchEntry]:
        """Several intents about one topic, only when every part has its own approved FAQ."""
        pieces = JOINERS.split(reading.text)
        if len(pieces) < 2:
            return []
        found = [self._find(topic, read(piece, self._topics).aspect) for piece in pieces]
        return found if all(found) and len({e.faq_id for e in found}) == len(found) else []

    def _for_subject(self, reading: Reading, topic: str, session: Session) -> Turn:
        if not topic:
            # No pension topic is named: it may be about medical care or children's education, which
            # have no topic menu. Ordinary search first; the menu is only for what search cannot place.
            found = self._search(reading.text, reading, session)
            # When the message names a benefit the menu does not have, the menu cannot help: show
            # what search found to pick from (for one's own family, not for someone else's case).
            # With offers below the answering floor switched on, whatever search can offer is shown.
            wide = self._config.get("retrieval.offer_score", 0.20) < self._config.get("retrieval.min_score", 0.30)
            offers = (reading.subject != "third_party" and (wide or bool(OFF_MENU_BENEFIT.search(reading.text)))
                      and found.reply.kind is Kind.CLARIFY and bool(found.reply.candidates))
            near = self._near(reading, session)
            if near and not found.reply.answers and not found.reply.code.startswith("missing:"):
                # "แล้วลูกล่ะ" after an answer: what is listed under that answer about this relative comes first.
                rest = [self._entries[c.faq_id] for c in found.reply.candidates
                        if found.reply.kind is Kind.CLARIFY and c.faq_id in self._entries]
                both = list(dict.fromkeys(near + rest))[:self._config.get("retrieval.offers", 5)]
                return self._remember(clarify_between(both, "unsure", "หมายถึงข้อใด (พิมพ์เลขข้อ)"), found.session)
            if found.reply.answers or offers:
                if found.reply.code.startswith("missing:") and reading.subject == "third_party":
                    return Turn(say(Kind.ABSTAIN, "no_match_for_subject"), session)
                return found
            return Turn(self._menu("which_topic", "หมายถึงสิทธิเรื่องใด:"),
                        replace(session, want_aspect=reading.aspect or "eligibility",
                                want_subject=reading.subject))
        entry = self._find(topic, reading.aspect or "eligibility", reading.subject)
        if not entry:
            return Turn(self._unanswered("no_match_for_subject", topic), session)
        if reading.subject != "third_party":
            return self._deliver([entry.faq_id], session)
        # Another person's case never uses the user's own facts.
        reply = self._gate([entry.faq_id], {})
        if reply.code.startswith("missing:"):
            reply = say(Kind.ABSTAIN, "no_match_for_subject")
        return Turn(reply, replace(session, topic=topic))

    def _near(self, reading: Reading, session: Session) -> list[SearchEntry]:
        """Questions about the relative this short follow-up names, among those suggested under the last answer
        and those filed in the same section of the menu."""
        if not (reading.contextual and session.last):
            return []
        last = session.last[-1]
        filed = [f for s in self._sections.values() if last in s.get("questions", ()) for f in s["questions"]]
        listed = (self._entries.get(f) for f in dict.fromkeys([*self._related(last), *filed]))
        return [e for e in listed if e and read(e.question, self._topics).subject == reading.subject]

    def _follow_up(self, reading: Reading, session: Session) -> Turn:
        entry = self._find(session.topic, reading.aspect)
        if entry:
            return self._deliver([entry.faq_id], session)
        if reading.aspect == "contact":
            return self._act_handoff(reading, session)
        if session.topic:
            return Turn(self._unanswered("no_match", session.topic), session)
        return Turn(self._menu("which_topic", "หมายถึงเรื่องใด:"),
                    replace(session, want_aspect=reading.aspect))

    def _search(self, question: str, reading: Reading, session: Session) -> Turn:
        facts = {f"fact.{k}": v for k, v in session.facts.items()}
        # A follow-up names no topic of its own: the one being discussed counts.
        topics = reading.topics or tuple(t for t in (session.topic,) if t)
        on_topic = ",".join(e.faq_id for e in self._entries.values() if e.topic in topics)
        # "แล้วถ้ารออีก 4 เดือนล่ะ": a short message inside a conversation belongs to that conversation.
        continues = is_follow_up(reading.text) and bool(session.topic or session.last or session.in_scope)
        # Only a message about the bot's subject may be offered questions that are too far to answer with.
        inside = {"in_domain": "1"} if reading.in_domain or continues else {}
        reply = self._ask.handle(Command("ask", {"q": question, "on_topic": on_topic, **inside, **facts},
                                         config=self._config))
        if reply.code == "no_match":
            if not inside:
                return Turn(say(Kind.ABSTAIN, "out_of_scope"), replace(session, in_scope=False))
            return Turn(self._unanswered("no_match", session.topic), replace(session, in_scope=True))
        if reply.code == "calculator_not_approved":
            method = self._find(reading.topics[0] if reading.topics else session.topic, "amount")
            if method:  # offer the method, never a number
                return self._offer_method(reply, method, session)
        entry = self._entries.get(reply.answers[0].faq_id) if reply.answers else None
        if entry and entry.aspect == "comparison" and len(reading.topics) < 2:
            # Similar wording is not enough: a comparison was not what was asked.
            reply = clarify_between([entry], "confirm", "ต้องการถามข้อนี้ใช่หรือไม่")
        return self._remember(reply, session)

    def _offer_method(self, reply: Reply, method: SearchEntry, session: Session) -> Turn:
        """The method as written for the person's own group. Not knowing the group, the FAQ's own question asks."""
        fitting = self._fitting(method.faq_id, session.facts)
        shown = self._gate([fitting], session.facts)
        if shown.code == "missing:gpf_member" and (method.faq_id, "no") in self._versions:
            reply = replace(reply, kind=Kind.CLARIFY, text=f"{reply.text}\n{TEXT['method_first']}\n{shown.text}",
                            choices=(*_MEMBER_BUTTONS, Choice(_UNSURE, _UNSURE)))
            return Turn(reply, replace(session, waiting_field="gpf_member", waiting_faq=method.faq_id,
                                       topic=self._topic_of(method.faq_id, session)))
        # "approved" is said only of an answer that is: a test draft keeps its own label and gets none here.
        approved = bool(shown.answers) and not any(a.unverified for a in shown.answers)
        question = self._entries[fitting].question
        text = f"{reply.text}\nต้องการดูวิธีคำนวณ{'ที่รับรองไว้' if approved else ''}หรือไม่: {question}"
        return self._remember(replace(reply, kind=Kind.CLARIFY, text=text,
                                      candidates=(Candidate(fitting, question, 1.0),)), session)

    # ----- delivery and state -----

    def _gate(self, faq_ids: list[str], facts) -> Reply:
        payload = {"faq_ids": ",".join(faq_ids), **{f"fact.{k}": v for k, v in facts.items()}}
        return self._explain(self._answer.handle(Command("answer.get", payload)))

    def _explain(self, reply: Reply) -> Reply:
        """Every abstention tells the user what happens next."""
        if reply.kind is Kind.ABSTAIN and not reply.text:
            return replace(reply, text=TEXT.get(reply.code, TEXT["unavailable"]))
        return reply

    def _unanswered(self, code: str, topic: str) -> Reply:
        self._gaps.record(code, topic)
        return say(Kind.ABSTAIN, code)

    def _deliver(self, faq_ids: list[str], session: Session) -> Turn:
        return self._remember(self._gate(faq_ids, session.facts), session, faq_ids[0])

    def _remember(self, reply: Reply, session: Session, faq_id: str = "") -> Turn:
        reply = self._explain(reply)
        if reply.code.startswith("missing:"):
            faq_id = faq_id or reply.candidates[0].faq_id
            others = tuple(c.faq_id for c in reply.candidates[1:]) if reply.data.get("confirming") else ()
            session = replace(session, waiting_field=reply.code.partition(":")[2], options=others,
                              waiting_faq=faq_id, topic=self._topic_of(faq_id, session))
        elif reply.code == "not_applicable" and session.facts.get("gpf_member") == "no":
            # Say why, and let a wrong earlier answer be corrected with one tap.
            session = replace(session, retry_faq=faq_id)
            buttons = (Choice("ฉันเป็นสมาชิก กบข.", "เป็น"),) if faq_id else ()
            reply = replace(reply, choices=buttons + (Choice("เริ่มใหม่", "เริ่มใหม่"),),
                            data={**reply.data, "why": _WHY_NOT_MEMBER})
        elif reply.kind is Kind.CLARIFY:
            session = replace(session, options=tuple(c.faq_id for c in reply.candidates))
        elif reply.code == "disputed":
            self._gaps.record("disputed", self._topic_of(faq_id, session))
        if reply.answers:
            delivered = tuple(a.faq_id for a in reply.answers)
            history = session.history + tuple(
                (self._topic_of(f, session), f) for f in delivered)
            session = replace(session, last=delivered, history=history[-_HISTORY_LIMIT:],
                              topic=self._topic_of(delivered[-1], session))
        return Turn(reply, session)

    def _topic_of(self, faq_id: str, session: Session) -> str:
        entry = self._entries.get(faq_id)
        return entry.topic if entry and entry.topic else session.topic

    def _hypothetical(self, question: str, reading: Reading, session: Session) -> Turn:
        """Use a supposed fact for this turn only; stored facts never change."""
        statement = _MEMBERSHIP.fullmatch(reading.text)
        if statement and session.last:
            supposed = {**session.facts, "gpf_member": "yes" if statement[1] == "เป็น" else "no"}
            reply = self._gate(list(session.last), supposed)
            return Turn(replace(reply, text=f"กรณีสมมติ: {reply.text}".strip()), session)
        if statement:
            return Turn(say(Kind.CLARIFY, "no_context"), session)
        turn = self._question(reading.text, replace(reading, hypothetical=False), session)
        return Turn(replace(turn.reply, text=f"กรณีสมมติ: {turn.reply.text}".strip()),
                    replace(turn.session, facts=session.facts))

    def _cleared(self, session: Session, facts=None) -> Session:
        return replace(session, options=(), waiting_field="", waiting_faq="", want_aspect="", retry_faq="",
                       want_subject="", case={}, related=(), facts=session.facts if facts is None else facts)
