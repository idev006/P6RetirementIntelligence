"""No network: the transport is a fake. Keys here are placeholders."""

import json
from datetime import date

import pytest

from p6ri.adapters.memory import FixedClock, InMemoryFaqRepository, synthetic_faq
from p6ri.adapters.openrouter import OpenRouterChooser, load_api_key
from p6ri.composition import build_gateway
from p6ri.domain.ai_policy import ModelSpec
from p6ri.domain.faq import SearchEntry
from p6ri.domain.messages import NONE, UNCLEAR, Candidate
from p6ri.intelligence.consensus import ConsensusChooser

CANDIDATES = [Candidate("A", "จองห้องประชุมเล็ก", 0.5), Candidate("B", "จองห้องประชุมใหญ่", 0.4)]


SPEC = ModelSpec("test/model", 0.1, 0.5)


class FakeLedger:
    def reserve(self, usd):
        return "r"

    def settle(self, reservation, usd):
        pass

    def release(self, reservation):
        pass


def chooser_returning(content=None, error=None, seen=None):
    def transport(url, headers, body, timeout):
        if seen is not None:
            seen.append(json.loads(body))
        if error:
            raise error
        return {"choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2, "cost": 0.001}}

    return OpenRouterChooser("placeholder", SPEC, FakeLedger(), transport)


def test_request_limits_choices_and_denies_data_collection():
    body = chooser_returning().request_body("q", CANDIDATES)
    schema = body["response_format"]["json_schema"]["schema"]
    assert schema["properties"]["choice"]["enum"] == ["A", "B", UNCLEAR, NONE]
    assert body["provider"]["data_collection"] == "deny"
    assert "answer" not in schema["properties"]


@pytest.mark.parametrize(("content", "expected"), [
    ('{"choice": "B"}', "B"),
    ('{"choice": "NONE"}', NONE),
    ('{"choice": "INVENTED"}', None),
    ("the answer is B", None),
    ("{}", None),
    (None, None),
])
def test_only_valid_choices_are_trusted(content, expected):
    assert chooser_returning(content).choose("q", CANDIDATES) == expected


def test_network_failure_returns_none_after_one_attempt():
    seen = []
    chooser = chooser_returning(error=TimeoutError(), seen=seen)
    assert chooser.choose("q", CANDIDATES) is None and len(seen) == 1


def test_key_is_not_in_repr_and_has_a_single_source(tmp_path):
    assert "placeholder" not in repr(chooser_returning())
    (tmp_path / "ai key.txt").write_text("loose-file\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match=".env"):
        load_api_key(tmp_path, {})
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=from-env-file\n", encoding="utf-8")
    assert load_api_key(tmp_path, {}) == "from-env-file"
    assert load_api_key(tmp_path, {"OPENROUTER_API_KEY": "from-env"}) == "from-env"


def ask(chooser, question):
    repository = InMemoryFaqRepository(
        [synthetic_faq("A"), synthetic_faq("B")],
        [SearchEntry("A", "จองห้องประชุมเล็ก"), SearchEntry("B", "จองห้องประชุมใหญ่")])
    gateway = build_gateway(repository, FixedClock(date(2026, 12, 8)), chooser=chooser)
    return gateway.execute("ask", {"q": question})


@pytest.mark.parametrize(("content", "kind", "code"), [
    ('{"choice": "B"}', "answer", ""),
    ('{"choice": "UNCLEAR"}', "clarify", "ambiguous"),
    ('{"choice": "NONE"}', "abstain", "no_match"),
])
def test_pipeline_follows_the_choice(content, kind, code):
    result = ask(chooser_returning(content), "จองห้องประชุม")
    assert (result["kind"], result["code"]) == (kind, code)


def test_pipeline_falls_back_to_lexical_when_ai_fails():
    result = ask(chooser_returning(error=OSError()), "จองห้องประชุม")
    assert (result["kind"], result["code"]) == ("clarify", "ambiguous")
    assert "choose:unavailable" in result["trace"]


@pytest.mark.parametrize("question", ["จองห้องประชุมเล็ก", "เบอร์ผม 081-234-5678 จองห้อง"])
def test_ai_is_not_called_for_exact_match_or_personal_data(question):
    seen = []
    ask(chooser_returning('{"choice": "A"}', seen=seen), question)
    assert seen == []


class Fixed:
    def __init__(self, value):
        self.value = value

    def choose(self, question, candidates):
        return self.value


@pytest.mark.parametrize(("first", "second", "expected"), [
    ("A", "A", "A"),
    (NONE, NONE, NONE),
    (None, None, None),
    ("A", "B", ("A", "B")),
    ("A", NONE, ("A",)),
    ("A", None, ("A",)),
    (NONE, UNCLEAR, UNCLEAR),
    (None, NONE, UNCLEAR),
])
def test_consensus(first, second, expected):
    assert ConsensusChooser(Fixed(first), Fixed(second)).choose("q", CANDIDATES) == expected


def test_disagreement_asks_instead_of_answering():
    result = ask(ConsensusChooser(Fixed("B"), Fixed(NONE)), "จองห้องประชุม")
    assert (result["kind"], result["code"], result["answers"]) == ("clarify", "confirm", [])
    # The model's pick comes first; other close questions are offered after it to tap.
    assert [c["faq_id"] for c in result["candidates"]] == ["B", "A"]


def test_either_or_question_marker_is_not_negation():
    assert ask(None, "จองห้องประชุมเล็กได้หรือไม่")["code"] != "negation"
