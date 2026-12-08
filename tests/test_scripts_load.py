"""Every script must at least parse: the quality gate does not run most of them."""

import ast
from pathlib import Path

import pytest

SCRIPTS = sorted((Path(__file__).resolve().parents[1] / "scripts").glob("*.py"))


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_script_parses(script):
    ast.parse(script.read_text(encoding="utf-8"), filename=str(script))
