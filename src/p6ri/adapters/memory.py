"""In-memory adapters with synthetic data, for development and tests (DEV-01).

Not a system of record: nothing here survives a restart.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from p6ri.domain.faq import Evidence, FaqVersion, SearchEntry, Topic, content_hash
from p6ri.domain.messages import InboundMessage
from p6ri.domain.session import Session


def synthetic_faq(faq_id: str, **overrides) -> FaqVersion:
    """A made-up record. It states no real benefit or legal fact."""
    fields = {
        "faq_id": faq_id,
        "version": 1,
        "answer": "ข้อความตัวอย่างสำหรับทดสอบระบบ ไม่ใช่ข้อมูลสิทธิจริง",
        "evidence": (
            Evidence("เอกสารสมมติ ก", "หน้า 1", "ข้อความอ้างอิงสมมติหนึ่ง", True),
            Evidence("เอกสารสมมติ ข", "หน้า 2", "ข้อความอ้างอิงสมมติสอง", True),
        ),
        "status": "published",
        "effective_from": date(2020, 1, 1),
        "effective_to": None,
        **overrides,
    }
    faq = FaqVersion(**fields)
    return faq if faq.content_hash else replace(faq, content_hash=content_hash(faq))


class InMemoryFaqRepository:
    def __init__(self, faqs: list[FaqVersion], entries: list[SearchEntry] | None = None,
                 topics: list[Topic] | None = None) -> None:
        self._faqs = {f.faq_id: f for f in faqs}
        self._entries = entries or []
        self._topics = topics or []

    def topics(self) -> list[Topic]:
        return list(self._topics)

    def related(self, faq_id: str) -> list[str]:
        return []

    def get_current(self, faq_id: str) -> FaqVersion | None:
        return self._faqs.get(faq_id)

    def entries(self) -> list[SearchEntry]:
        return list(self._entries)


class InMemorySessions:
    """No expiry or concurrency control yet; a durable store must add both."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def get(self, user: str) -> Session:
        return self._sessions.get(user, Session())

    def save(self, user: str, session: Session) -> None:
        self._sessions[user] = session

    def delete(self, user: str) -> None:
        self._sessions.pop(user, None)


class InMemoryGaps:
    def __init__(self) -> None:
        self.records: list[tuple[str, str]] = []

    def record(self, code: str, topic: str) -> None:
        self.records.append((code, topic))


class InMemoryInbox:
    def __init__(self) -> None:
        self.messages: dict[str, InboundMessage] = {}

    def add(self, message: InboundMessage) -> bool:
        if message.event_id in self.messages:
            return False
        self.messages[message.event_id] = message
        return True


class FixedClock:
    def __init__(self, day: date) -> None:
        self._day = day

    def today(self) -> date:
        return self._day
