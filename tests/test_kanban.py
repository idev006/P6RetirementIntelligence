import json

import kanban

REFS = {"P00", "R01"}


def card(card_id, column="ready", **extra):
    return {"id": card_id, "title": card_id, "milestone": "M0", "column": column,
            "owner": "claude", "priority": "P1", "refs": ["P00"], **extra}


def make_board(*cards):
    return {
        "version": "1.0.0",
        "columns": [{"id": "backlog", "name": "Backlog"}, {"id": "ready", "name": "Ready"},
                    {"id": "in_progress", "name": "In Progress", "wip": 2},
                    {"id": "blocked", "name": "Blocked"}, {"id": "done", "name": "Done"}],
        "milestones": [{"id": "M0", "name": "G0", "target": "2026-12-18"}],
        "cards": list(cards),
    }


def errors_after(board, card_id, column, **kwargs):
    kanban.move(board, card_id, column, "2026-12-08", **kwargs)
    return "\n".join(kanban.check(board, REFS))


def test_repository_board_is_valid():
    assert kanban.check(kanban.load(), kanban.known_refs()) == []


def test_rendered_board_is_current():
    board = kanban.load()
    for name, render in (("KANBAN.md", kanban.render_markdown), ("board.html", kanban.render_html)):
        assert (kanban.OUT_DIR / name).read_text(encoding="utf-8") == render(board), name


def test_wip_limit():
    board = make_board(card("A"), card("B"), card("C"))
    assert errors_after(board, "A", "in_progress") == ""
    assert errors_after(board, "B", "in_progress") == ""
    assert "WIP 3 exceeds" in errors_after(board, "C", "in_progress")


def test_unfinished_dependency():
    board = make_board(card("A"), card("B", "backlog", depends_on=["A"]))
    assert "A is not done" in errors_after(board, "B", "ready")


def test_done_needs_evidence():
    assert "done without evidence" in errors_after(make_board(card("A")), "A", "done")
    assert errors_after(make_board(card("A")), "A", "done", evidence="log") == ""


def test_blocked_needs_reason():
    assert "without blocked_reason" in errors_after(make_board(card("A")), "A", "blocked")


def test_uncovered_poc():
    assert "P00: no card" in "\n".join(kanban.check(make_board(card("A", refs=[])), REFS))


def test_save_round_trip(tmp_path):
    board = kanban.load()
    kanban.save(board, tmp_path / "kanban.json")
    assert json.loads((tmp_path / "kanban.json").read_text(encoding="utf-8")) == board


def test_html_escapes_titles():
    assert "<script>" not in kanban.render_html(make_board(card("A", title="<script>")))
