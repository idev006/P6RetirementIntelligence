"""Typed messages exchanged between the gateway, the CoreEngine and engines."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum


class Kind(StrEnum):
    ANSWER = "answer"
    CLARIFY = "clarify"
    ABSTAIN = "abstain"
    INFO = "info"
    ERROR = "error"


@dataclass(frozen=True)
class Command:
    name: str
    payload: Mapping[str, str] = field(default_factory=dict)
    role: str = ""  # set by a trusted entry point only, never from user input
    config: Mapping = field(default_factory=dict)  # one version, pinned by the CoreEngine
    request_id: str = ""  # correlates logs of one request; never user data


@dataclass(frozen=True)
class Answer:
    """One approved FAQ version. Its references stay attached to it."""

    faq_id: str
    version: int
    text: str
    references: tuple[str, ...]
    links: tuple[str, ...] = ()
    effective_from: str = ""  # empty when not recorded
    unverified: bool = False  # preview content: every shell must label it
    spoken: str = ""  # the expert's version for listening
    key: str = ""  # verbatim part of text that answers directly; shown first


@dataclass(frozen=True)
class AudioClip:
    file: str
    duration_ms: int


NONE = "NONE"  # a chooser found no matching candidate
UNCLEAR = "UNCLEAR"  # a chooser could not tell which candidate is meant


@dataclass(frozen=True)
class Candidate:
    faq_id: str
    question: str
    score: float


@dataclass(frozen=True)
class Choice:
    """A reply the user may tap. "value" is exactly what they could have typed."""

    label: str
    value: str


@dataclass(frozen=True)
class Reply:
    kind: Kind
    text: str = ""
    code: str = ""  # machine-readable reason, asserted by tests
    answers: tuple[Answer, ...] = ()
    candidates: tuple[Candidate, ...] = ()
    trace: tuple[str, ...] = ()  # pipeline stages passed, never user text
    choices: tuple[Choice, ...] = ()
    data: Mapping[str, str] = field(default_factory=dict)  # structured settings output


@dataclass(frozen=True)
class InboundMessage:
    """A user's text from a channel. Sensitive values are kept out of repr and logs."""

    event_id: str
    user_key: str  # pseudonym, never the channel's user id
    timestamp_ms: int
    redelivery: bool
    text: str = field(repr=False)
    reply_token: str = field(repr=False)
