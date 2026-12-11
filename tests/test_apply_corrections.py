"""The corrections kept in the repository still pass the checks every AI draft must pass."""

import json
from pathlib import Path

import pytest

import apply_corrections

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "docs" / "knowledge" / "corrections-2026-12-11.json").read_text(encoding="utf-8"))


def test_every_correction_cites_quotes_that_exist():
    for item in DATA["corrections"]:
        assert item["why"] and item["answer"] and item["quotes"]
        assert set(item["quotes"]) <= set(DATA["quotes"])


@pytest.mark.skipif(not (ROOT / "data" / "documents").is_dir(), reason="the documents are not on this computer")
def test_the_quotes_match_the_documents():
    texts = apply_corrections.document_texts(ROOT / "data" / "documents")
    assert {k: v for k, v in apply_corrections.check(DATA, texts).items() if v} == {}
