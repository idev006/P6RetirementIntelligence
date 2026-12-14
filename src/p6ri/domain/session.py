"""Conversation state. It stays in the system, never with a model provider."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

RETENTION_DAYS = 30  # proposed in the blueprint; needs agency approval


@dataclass(frozen=True)
class Session:
    facts: Mapping[str, str] = field(default_factory=dict)  # asserted by the user only
    options: tuple[str, ...] = ()  # FAQ ids offered and waiting for a pick
    related: tuple[str, ...] = ()  # FAQ ids numbered under the answer just shown; a typed number picks one
    waiting_field: str = ""  # fact asked for and not yet answered
    waiting_faq: str = ""  # FAQ that needs that fact
    want_aspect: str = ""  # asked "which topic?": what to answer once it is named
    want_subject: str = ""
    topic: str = ""  # active topic
    last: tuple[str, ...] = ()  # FAQ ids delivered last
    history: tuple[tuple[str, str], ...] = ()  # (topic, faq_id), oldest first
    compared: tuple[str, ...] = ()  # FAQ ids of the last comparison
    updated: date | None = None
    version: int = 0  # set by durable stores to detect concurrent writes
    muted: bool = False  # the user asked for text only
    noticed: bool = False  # told that messages are recorded
    consent: str = ""  # "yes"/"no": whether the user agreed to be identified
    in_scope: bool = False  # the last message was about retirement benefits even though nothing could be answered
    retry_faq: str = ""  # refused because of what the user said earlier; "เป็น" corrects it
    # "Will I get a pension?" being discussed: age, years, reason and the fact still "waiting" for.
    case: Mapping = field(default_factory=dict)
