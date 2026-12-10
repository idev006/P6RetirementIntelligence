"""Interfaces the core needs from the outside world. Tests substitute fakes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from typing import Protocol

from p6ri.domain.faq import FaqVersion, SearchEntry, Topic
from p6ri.domain.resources import Measure
from p6ri.domain.messages import AudioClip, Candidate, Command, InboundMessage, Reply
from p6ri.domain.session import Session


class Clock(Protocol):
    def today(self) -> date:
        """Current date in Asia/Bangkok."""


class FaqRepository(Protocol):
    def get_current(self, faq_id: str) -> FaqVersion | None: ...


class SearchCatalog(Protocol):
    def entries(self) -> list[SearchEntry]:
        """Search metadata of the FAQ versions that may be offered."""

    def topics(self) -> list[Topic]: ...

    def related(self, faq_id: str) -> list[str]:
        """Ids of other FAQ worth suggesting after this one."""


class MeaningSearch(Protocol):
    """Finds FAQs that mean the same thing in other words. An extra: it may give nothing."""

    def rank(self, question: str, limit: int) -> list[str]:
        """FAQ ids, closest first; empty when it cannot help right now."""


def change_token(catalog) -> object:
    """A catalog that can change while the service runs says so; others never change."""
    token = getattr(catalog, "change_token", None)
    return token() if token else None


class StaffDirectory(Protocol):
    """Accounts of the people who manage content."""

    def count(self) -> int: ...
    def add(self, name: str, role: str, password: str) -> None: ...
    def check(self, name: str, password: str) -> tuple[str, str] | None: ...
    def role_of(self, name: str) -> tuple[str, str] | None: ...
    def listing(self) -> list[dict]: ...
    def heads(self) -> list[str]: ...
    def set_role(self, name: str, role: str) -> None: ...
    def set_active(self, name: str, active: bool) -> None: ...
    def set_password(self, name: str, password: str) -> None: ...


class QuestionInsight(Protocol):
    def unmet(self, codes: tuple[str, ...], days: int) -> list[tuple[str, str]]:
        """(day, text) of questions that ended with one of these codes; never who asked."""

    def rows(self) -> list[tuple[str, str, str, str, str]]:
        """(day, conversation, text, code, faq ids) in the order they happened; never who asked."""

    def dismissed(self) -> set[str]:
        """Keys of the lessons staff turned down."""

    def dismiss(self, key: str, by: str) -> None: ...


class DocumentFiles(Protocol):
    def save(self, document_id: str, text: str) -> str:
        """Keep the text of a document; returns the key to register it with."""


class JobRuns(Protocol):
    """The record of rounds of a scheduled job (one row per start)."""

    def start(self, job: str, trigger: str, by: str, at: str) -> int | None: ...  # None: one is already running
    def finish(self, run_id: int, ok: bool, summary: str, at: str) -> None: ...
    def recent(self, job: str, count: int) -> list[dict]: ...
    def last_started_day(self, job: str) -> str: ...


class JobRunner(Protocol):
    """Starts the work of a round and returns at once; `done(ok, summary)` is called when it ends."""

    def start(self, days: int, limit: int, done: Callable[[bool, str], None]) -> None: ...


class FaqEditor(Protocol):
    """What the studio engine needs from the knowledge store."""

    def listing(self) -> list[dict]: ...
    def page(self, q: str, stage: str, category: str, number: int, size: int) -> dict: ...
    def detail(self, faq_id: str) -> dict | None: ...
    def findings(self, faq_id: str, version: int) -> list[dict]: ...
    def resolve_finding(self, finding_id: int, by: str, resolution: str) -> bool: ...
    def open_evidence(self, faq_id: str, version: int, viewer: str) -> None: ...
    def evidence_opened(self, faq_id: str, version: int, viewer: str) -> bool: ...
    def unresolved_high(self, faq_id: str, version: int) -> int: ...
    def queue(self, number: int, size: int) -> dict: ...
    def categories(self) -> list[tuple[str, str]]: ...
    def documents(self) -> list[tuple[str, str]]: ...
    def document_list(self) -> list[dict]: ...
    def add_document(self, document_id: str, title: str, sha256: str, object_key: str,
                     retrieved: str = "", issuer: str = "", actor: str = "") -> None: ...
    def phrasings(self) -> dict[str, list[str]]: ...
    def tags(self, faq_id: str) -> tuple[str, str, str]: ...
    def new_code(self, category: str) -> str: ...
    def register(self, entry: SearchEntry, category: str, priority: int) -> None: ...
    def set_phrasings(self, faq_id: str, texts: tuple[str, ...], by: str) -> None: ...
    def add_version(self, faq: FaqVersion, question: str, author: str = "") -> int: ...
    def review(self, faq_id: str, version: int, reviewer: str, decision: str) -> None: ...
    def release(self, versions: list[tuple[str, int]], by: str) -> int: ...
    def hold(self, faq_id: str, reason: str, by: str) -> None: ...
    def lift(self, faq_id: str, by: str) -> None: ...
    def set_document_status(self, document_id: str, status: str, actor: str) -> list[str]: ...


class QuestionLog(Protocol):
    def record(self, conversation: str, text: str, code: str, faq_ids: str, keep_days: int,
               user_key: str = "", reply: str = "") -> None:
        """Keep one turn (message and reply), for at most keep_days.

        user_key is given when the user may be identified."""

    def has_consent(self, user_key: str) -> bool:
        """The user agreed before; this outlives the conversation state."""


class GapLog(Protocol):
    """Unanswered situations for FAQ authors. Never receives the user's text."""

    def record(self, code: str, topic: str) -> None: ...


class Chooser(Protocol):
    """External or local intelligence that picks a candidate. It never writes answers."""

    def choose(self, question: str, candidates: Sequence[Candidate]) -> str | tuple[str, ...] | None:
        """A candidate id, UNCLEAR, NONE, or None when unavailable or invalid.

        A tuple of ids means "ask the user to confirm one of these".
        """


class SessionStore(Protocol):
    def get(self, user: str) -> Session:
        """The user's state, or an empty one. Users never see each other's state."""

    def save(self, user: str, session: Session) -> None: ...

    def delete(self, user: str) -> None: ...


class ConfigStore(Protocol):
    """Append-only versions of the configuration, with who changed it and when."""

    def history(self) -> list[dict]:
        """Oldest first; each has values, actor, action and at."""

    def append(self, expected_version: int, values: dict, actor: str, action: str) -> int:
        """Publish atomically; refuse if another version was published meanwhile."""


class BudgetLedger(Protocol):
    """Every paid call reserves its worst-case cost first. Reservations are atomic."""

    def reserve(self, usd: float) -> str | None:
        """Return a reservation id, or None when the month's budget cannot cover it."""

    def settle(self, reservation: str, usd: float) -> None: ...

    def release(self, reservation: str) -> None:
        """Only when the request was certainly not billed."""


class Inbox(Protocol):
    """Durable store of received messages, written before the channel is acknowledged."""

    def add(self, message: InboundMessage) -> bool:
        """Store atomically. Return False if this event_id was already stored."""


class Engine(Protocol):
    """One capability, plugged into the CoreEngine."""

    name: str
    commands: tuple[str, ...]

    def handle(self, command: Command) -> Reply: ...


class ResourceCollector(Protocol):
    group: str  # RES-xx
    name: str

    def collect(self) -> list[Measure]:
        """Current readings; raises when the source cannot be read."""


class AudioLibrary(Protocol):
    def find(self, text: str, voice: str, unheard: bool = False) -> AudioClip | None:
        """Audio of this voice saying exactly this text, or None. Approved by a person unless
        `unheard` also admits files made while answering."""

    def make(self, text: str, voice: str) -> AudioClip | None:
        """Create that audio now, or None when it cannot be done."""
