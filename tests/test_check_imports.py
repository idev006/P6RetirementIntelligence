import pytest

import check_imports


def make(tmp_path, relative, source):
    path = tmp_path / "p6ri" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    return check_imports.violations(tmp_path)


def test_repository_respects_boundaries():
    assert check_imports.violations() == []


def test_every_layer_package_exists():
    for layer in check_imports.ALLOWED:
        assert (check_imports.SRC / "p6ri" / layer / "__init__.py").is_file(), layer


@pytest.mark.parametrize(("relative", "source", "message"), [
    ("domain/a.py", "from p6ri.adapters import db", "must not import adapters"),
    ("domain/a.py", "from p6ri import application", "must not import application"),
    ("domain/a.py", "from ..adapters import db", "must not import adapters"),
    ("domain/a.py", "import sqlite3", "must not do I/O"),
    ("application/a.py", "import openai", "third-party openai"),
    ("orchestration/a.py", "import p6ri.intelligence", "must not import intelligence"),
    ("application/a.py", "from p6ri import composition", "must not import composition"),
    ("misc/a.py", "x = 1", "not inside a known layer"),
])
def test_detects_violation(tmp_path, relative, source, message):
    found = make(tmp_path, relative, source)
    assert len(found) == 1 and message in found[0], found


@pytest.mark.parametrize(("relative", "source"), [
    ("application/a.py", "from p6ri.domain import faq"),
    ("application/a.py", "from . import ports"),
    ("adapters/a.py", "import sqlite3\nfrom p6ri.application import ports"),
    ("composition.py", "from p6ri import adapters, gateway"),
])
def test_allows_inward_dependency(tmp_path, relative, source):
    assert make(tmp_path, relative, source) == []
