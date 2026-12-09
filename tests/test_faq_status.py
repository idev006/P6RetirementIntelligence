"""The FAQ list read model: always equal to what the content says, and a page costs a page."""

import sqlite3

import pytest

from p6ri.adapters import faq_status
from p6ri.adapters.knowledge_db import KnowledgeRepository
from p6ri.composition import build_gateway
from p6ri.domain.faq import Evidence, FaqVersion, SearchEntry
from p6ri.domain.publication import stage
from test_knowledge_db import base  # noqa: F401
from datetime import date


def reference(base):
    """The list computed the slow, obvious way: one FAQ at a time, straight from the content tables.
    The read model must agree with it after every kind of change."""
    c = sqlite3.connect(base.path)
    released = dict(c.execute("SELECT v.faq_id, v.id FROM release_items i JOIN faq_versions v ON v.id=i.faq_version_id "
                              "WHERE i.release_id=(SELECT MAX(id) FROM releases)"))
    ever = {r[0] for r in c.execute("SELECT DISTINCT v.faq_id FROM release_items i JOIN faq_versions v "
                                    "ON v.id=i.faq_version_id")}
    held = {r[0] for r in c.execute("SELECT faq_id FROM holds WHERE lifted_at=''")}
    rows = []
    for faq_id, name, code, priority, draft, backlog in c.execute(
            "SELECT i.id,g.name,i.category_code,i.priority,i.question_draft,i.backlog_status FROM faq_items i "
            "JOIN categories g ON g.code=i.category_code ORDER BY i.id").fetchall():
        latest = c.execute("SELECT id,version,question,author FROM faq_versions WHERE faq_id=? ORDER BY version DESC "
                           "LIMIT 1", (faq_id,)).fetchone()
        decision = c.execute("SELECT decision FROM reviews WHERE faq_version_id=? ORDER BY id DESC LIMIT 1",
                             (latest[0],)).fetchone() if latest else None
        rows.append({"faq_id": faq_id, "category": name, "category_code": code, "priority": priority,
                     "question": latest[2] if latest else draft, "version": latest[1] if latest else 0,
                     "stage": stage(has_version=latest is not None, author=latest[3] if latest else "",
                                    decision=decision[0] if decision else "",
                                    released=latest is not None and released.get(faq_id) == latest[0],
                                    released_before=faq_id in ever and faq_id not in released,
                                    held=faq_id in held, backlog_status=backlog),
                     "serving": faq_id in released and faq_id not in held})
    c.close()
    return rows


def same(base):
    assert base.listing() == reference(base)


def faq(code, answer="คำตอบสมมติ"):
    return FaqVersion(code, 0, answer, (Evidence("เอกสารสมมติ", "ข้อ 1", "ข้อความสมมติ", False),), "draft",
                      date.min, None)


@pytest.fixture
def desk(base):  # noqa: F811
    base.add_document("d1", "เอกสารสมมติ", "0" * 64, "none")
    base.set_document_status("d1", "current", "หัวหน้า")
    for n in range(1, 31):
        base.register(SearchEntry(f"C0{1 + n % 3}-{n:03d}", f"คำถามสมมติที่ {n} เรื่องเรื่อง{n % 5}", (f"วิธีถามอื่น {n}",)),
                      f"หมวด {1 + n % 3}", 2)
    return base


def test_the_read_model_equals_the_slow_computation_after_every_kind_of_change(desk):
    base = desk
    same(base)
    base.add_version(faq("C02-001"), "คำถามสมมติที่ 1 เรื่องเรื่อง1", "ก")
    same(base)
    base.review("C02-001", 1, "ข", "approve")
    same(base)
    base.release([("C02-001", 1)], "หัวหน้า")
    same(base)
    base.add_version(faq("C02-001", "คำตอบแก้ไข"), "คำถามที่แก้แล้ว", "ก")  # a newer draft beside the released one
    same(base)
    base.hold("C02-001", "suspended", "ข")
    same(base)
    base.lift("C02-001", "ข")
    base.set_phrasings("C02-001", ("วิธีถามใหม่",), "ก")
    same(base)
    base.release([], "หัวหน้า", remove=("C02-001",))
    same(base)
    base.add_version(faq("C03-002"), "ข้อสอง", "ก")
    base.review("C03-002", 1, "ข", "return")
    base.set_backlog_status("C01-003", "no_source")
    same(base)
    base.release([("C02-001", 1)], "หัวหน้า")
    base.rollback_release("หัวหน้า")
    same(base)
    base.set_document_status("d1", "revoked", "หัวหน้า")  # holds whatever cites it
    same(base)


def test_a_table_that_was_thrown_away_or_is_behind_is_made_again_on_start(desk):
    base = desk
    base.add_version(faq("C02-001"), "คำถาม", "ก")
    c = sqlite3.connect(base.path)
    c.execute("DELETE FROM faq_status WHERE faq_id LIKE 'C03%'")
    c.commit()
    c.close()
    assert len(base.listing()) < len(reference(base))
    from p6ri.adapters.knowledge_db import KnowledgeBase
    again = KnowledgeBase(base.path)  # starting finds it out of step
    assert again.listing() == reference(again)
    assert base.rebuild_status() == len(reference(base))


def test_a_page_is_filtered_counted_and_clamped_by_the_database(desk):
    base = desk
    for code in ("C02-001", "C02-004"):
        base.add_version(faq(code), "ข้อที่มีคำตอบ " + code, "ก")
    n = len(reference(base))  # the thirty above and the one the fixture has
    whole = base.page(size=7)
    assert whole["total"] == n == 31 and len(whole["rows"]) == 7 and whole["page"] == 1
    assert [r["faq_id"] for r in whole["rows"]] == sorted(r["faq_id"] for r in whole["rows"])
    last = base.page(number=99, size=7)  # past the end is the last page, not an empty one
    assert last["page"] == 5 and len(last["rows"]) == 3
    seen = [r["faq_id"] for n in range(1, 6) for r in base.page(number=n, size=7)["rows"]]
    assert seen == sorted(seen) and len(set(seen)) == n  # every FAQ exactly once across pages

    kind = base.page(category="C02", size=100)
    assert {r["category_code"] for r in kind["rows"]} == {"C02"} and kind["total"] == 10
    assert sum(kind["stage_counts"].values()) == 10 and kind["stage_counts"]["expert_draft"] == 2
    assert kind["category_counts"] == base.page()["category_counts"]  # a kind's own choice still shows all kinds
    drafts = base.page(stage="expert_draft", size=100)
    assert {r["faq_id"] for r in drafts["rows"]} == {"C02-001", "C02-004"}
    assert drafts["category_counts"] == {"C02": 2}  # kinds follow the stage
    assert base.page(q="เรื่อง3 วิธีถามอื่น 13", size=100)["total"] == 1  # every word must match
    assert base.page(q="100%_")["total"] == 0  # % and _ are not wildcards from a user
    assert base.page(q="")["total"] == base.page(q="   ")["total"] == 31


def test_the_studio_asks_for_pages_and_refuses_what_it_will_not_give(desk):
    base = desk
    gateway = build_gateway(KnowledgeRepository(base, True), preview=True, editor=base)
    ask = lambda **p: gateway.execute("studio.list", {k: str(v) for k, v in p.items()}, role="writer")  # noqa: E731
    reply = ask(page=2, size=10)["data"]
    assert (reply["page"], reply["size"], reply["total"], len(reply["rows"])) == (2, 10, 31, 10)
    for bad in ({"page": 0}, {"page": "x"}, {"size": 0}, {"size": 201}, {"size": "ล้าน"}):
        assert ask(**bad)["code"] == "bad_request", bad
    assert len(ask()["data"]["rows"]) == 25  # the default page
    assert len(ask(size=200)["data"]["rows"]) == 31


def test_the_queries_use_their_indexes_and_never_sort_or_scan_for_a_page(desk):
    """The plan is part of the design: a page, a kind, a stage and every count are index reads."""
    c = sqlite3.connect(desk.path)

    def plan(name, **given):
        sql, params = faq_status.queries(given.get("q", ""), given.get("stage", ""), given.get("category", ""), 25, 100)[name]
        return " | ".join(r[3] for r in c.execute("EXPLAIN QUERY PLAN " + sql, params))

    assert "USE TEMP B-TREE" not in plan("page") and "SCAN faq_status" in plan("page")  # primary-key order, stops at LIMIT
    for given in ({"category": "C02"}, {"stage": "test_draft"}, {"category": "C02", "stage": "test_draft"}):
        assert "SEARCH faq_status USING" in plan("page", **given), given
        assert "TEMP B-TREE" not in plan("page", **given), given
        assert "COVERING INDEX" in plan("total", **given), given
    assert "COVERING INDEX" in plan("stages") and "TEMP B-TREE" not in plan("stages")
    assert "COVERING INDEX" in plan("stages", category="C02") and "TEMP B-TREE" not in plan("stages", category="C02")
    for given in ({}, {"stage": "test_draft"}):
        assert "COVERING INDEX" in plan("kinds", **given) and "TEMP B-TREE" not in plan("kinds", **given), given
    c.close()


def test_search_is_answered_from_the_search_index_when_this_sqlite_has_one(desk):
    c = sqlite3.connect(desk.path)
    if "fts5" not in c.execute("SELECT sql FROM sqlite_master WHERE name='faq_search'").fetchone()[0].lower():
        pytest.skip("this SQLite has no FTS5 trigram: the same queries run as a scan")
    sql, params = faq_status.queries("สวัสดิการ", "", "", 25, 0, True)["page"]
    plan = " | ".join(r[3] for r in c.execute("EXPLAIN QUERY PLAN " + sql, params))
    assert "faq_search" in plan and "SCAN faq_status" not in plan
    assert "MATCH" in sql and "ESCAPE" not in sql  # LIKE ... ESCAPE would scan the index away
    assert "ESCAPE" in faq_status.queries("กบ", "", "", 25, 0, True)["page"][0]  # two characters: no trigram to use
    c.close()
    # words shorter than three characters still find (by scan), and a hit moves with its FAQ
    assert desk.page(q="ที่ 1")["total"] >= 1
    desk.add_version(faq("C02-001"), "คำถามที่เปลี่ยนไปแล้วเป็นคำใหม่ล้วนๆ", "ก")
    assert desk.page(q="เปลี่ยนไปแล้วเป็นคำใหม่")["total"] == 1
    desk.set_phrasings("C02-001", ("ถ้อยคำเฉพาะตัวมากๆ",), "ก")
    assert [r["faq_id"] for r in desk.page(q="ถ้อยคำเฉพาะตัวมากๆ")["rows"]] == ["C02-001"]
    assert desk.page(q="วิธีถามอื่น 1")["total"] >= 1  # the old wording of that FAQ is gone from its row only


def test_the_index_path_and_the_scan_path_find_exactly_the_same_FAQs(desk):
    """MATCH (trigram) and LIKE are two ways to the same answer: they must never disagree."""
    base = desk
    base.add_version(faq("C02-001"), 'คำถามมี "เครื่องหมายคำพูด" และ 100% และ a_b', "ก")
    base.set_phrasings("C03-002", ("ถ้อยคำ \\ ทับ",), "ก")
    c = sqlite3.connect(base.path)
    if not faq_status.has_fts(c):
        pytest.skip("this SQLite has no FTS5 trigram")

    def found(q, fts):
        sql, params = faq_status.queries(q, "", "", 1000, 0, fts)["page"]
        return [r[0] for r in c.execute(sql.replace(faq_status.COLUMNS, "faq_id", 1), params)]

    for q in ("สมมติ", "เรื่องเรื่อง1", "วิธีถามอื่น 1", '"เครื่องหมาย', "100%", "a_b", "ที่ 1", "กบ",
              "ไม่มีคำนี้เลย", "ถ้อยคำ \\", "  สมมติ   ที่  "):
        assert found(q, True) == found(q, False), q
    assert found('"เครื่องหมาย', True) == ["C02-001"] and found("100%", True) == ["C02-001"]
    c.close()
