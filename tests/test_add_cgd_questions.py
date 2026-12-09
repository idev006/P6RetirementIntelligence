"""Adding an outside FAQ's chosen questions to the catalog. All content is made up."""

import add_cgd_questions as add

from p6ri.domain.faq import SearchEntry
from test_knowledge_db import base  # noqa: F401


def row(code, text, source_id="900001"):
    return {"หมวดของเรา": code, "ระดับ": "สูง", "แหล่ง": "faq-x", "รหัสในเว็บ": source_id, "คำถาม (ฉบับเต็ม)": text}


def test_a_new_question_becomes_an_unanswered_item_and_a_close_one_becomes_a_way_of_asking(base):  # noqa: F811
    base.register(SearchEntry("C99-001", "ยืมเก้าอี้สมมติได้กี่วัน", ()), "หมวดทดสอบ", 1)
    done = add.add([row("C99", "ขอยืมเก้าอี้สมมติได้กี่วัน", "900001"), row("C99", "ซื้อสลากกินแบ่งที่ไหน", "900002")], base, "ทดสอบ")
    merged, added = done
    assert merged["action"] == "merged" and merged["faq"] == "C99-001"
    assert "ขอยืมเก้าอี้สมมติได้กี่วัน" in base.phrasings()["C99-001"]
    assert added["action"] == "added" and added["faq"] == "C99-901"
    item = next(r for r in base.listing() if r["faq_id"] == "C99-901")
    assert item["stage"] == "question" and item["priority"] == 1 and base.current("C99-901", preview=True) is None  # no answer came in


def test_two_questions_alike_in_one_batch_do_not_become_two_items_and_a_dry_run_changes_nothing(base):  # noqa: F811
    base.register(SearchEntry("C99-001", "คำถามเดิมของหมวดทดสอบ", ()), "หมวดทดสอบ", 1)
    before = len(base.listing())
    assert [d["action"] for d in add.add([row("C99", "ซื้อสลากกินแบ่งที่ไหน"), row("C99", "ซื้อสลากกินแบ่งได้ที่ไหน", "900002")], base, "ทดสอบ", dry=True)] == ["added", "added"]
    assert len(base.listing()) == before  # dry run
    done = add.add([row("C99", "ซื้อสลากกินแบ่งที่ไหน"), row("C99", "ซื้อสลากกินแบ่งได้ที่ไหน", "900002")], base, "ทดสอบ")
    assert [d["action"] for d in done] == ["added", "merged"] and len(base.listing()) == before + 1


def test_everything_skips_what_was_added_and_defaults_the_category_by_source(tmp_path):
    import csv
    head = ["ลำดับ", "รหัสในเว็บ", "คำถาม", "คำตอบ"]
    for name, rows in {"faq-pension": [("1", "111111", "ก"), ("2", "222222", "ข")], "faq-egp": [("1", "333333", "ค")]}.items():
        with open(tmp_path / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as h:
            w = csv.writer(h)
            w.writerow(head)
            w.writerows([(a, b, c, "x") for a, b, c in rows])
    sel = tmp_path / "selected.csv"
    with open(sel, "w", encoding="utf-8-sig", newline="") as h:
        w = csv.writer(h)
        w.writerow(["หมวดของเรา", "ระดับ", "แหล่ง", "รหัสในเว็บ"])
        w.writerows([("C05", "สูง", "faq-pension", "111111"), ("C09", "กลาง", "faq-pension", "222222")])
    got = {r["รหัสในเว็บ"]: r["หมวดของเรา"] for r in add.everything(tmp_path, sel)}
    assert got == {"222222": "C09", "333333": "C21"}  # the added one is skipped; chosen category kept; default by source


def test_an_unknown_category_is_skipped_and_a_rewritten_question_is_marked(base, monkeypatch):  # noqa: F811
    base.register(SearchEntry("C99-001", "คำถามเดิมของหมวดทดสอบ", ()), "หมวดทดสอบ", 1)
    monkeypatch.setitem(add.REWRITES, "900003", "คำถามทั่วไปที่ผู้เขียนปรับแล้ว")
    done = add.add([row("C77", "คำถามหมวดที่ไม่มี"), row("C99", "ข้อความเดิมที่เป็นกรณีเฉพาะมีตัวเลข 23 ปี 9 เดือน", "900003")], base, "ทดสอบ")
    assert done[0]["action"] == "skipped" and "C77" in done[0]["why"]
    assert done[1]["rewritten"] and done[1]["text"] == "คำถามทั่วไปที่ผู้เขียนปรับแล้ว"
