import csv
import io

import build_question_list as build


def test_list_meets_the_approved_target():
    questions, problems = build.load()
    assert problems == [] and len(questions) >= 300


def test_spreadsheet_is_current_and_holds_no_answers():
    questions, _ = build.load()
    expected = build.spreadsheet(questions)
    assert build.OUTPUT.read_text(encoding="utf-8-sig") == expected
    rows = list(csv.reader(io.StringIO(expected)))
    answer_columns = slice(5, -1)
    assert all(set(row[answer_columns]) == {""} for row in rows[1:])
    assert {row[-1] for row in rows[1:]} == {"รอผู้เชี่ยวชาญ"}
