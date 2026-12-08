"""Scope decision, independent of FAQ content (found through the LINE trial)."""

import json
from pathlib import Path

import pytest

from p6ri.domain.dialogue import read
from uc_fixture import TOPICS

PROBES = json.loads((Path(__file__).resolve().parents[1] / "docs" / "project" / "scope_probes.json")
                    .read_text(encoding="utf-8"))


@pytest.mark.parametrize("text", PROBES["in"])
def test_retirement_question_is_recognised_as_in_scope(text):
    assert read(text, TOPICS).in_domain


@pytest.mark.parametrize("text", PROBES["out"])
def test_unrelated_message_is_out_of_scope(text):
    assert not read(text, TOPICS).in_domain
