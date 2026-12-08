from thai_pdf import repair


def test_legacy_font_marks_become_thai_without_moving_text():
    # U+F70B is a positioned mai tho and U+F70A a positioned mai ek
    damaged = "ให\uf70bจ\uf70aายที่ ๖"
    assert repair(damaged) == "ให้จ่ายที่ ๖" and len(repair(damaged)) == len(damaged)
    assert repair("ข้อความปกติ abc 123") == "ข้อความปกติ abc 123"
