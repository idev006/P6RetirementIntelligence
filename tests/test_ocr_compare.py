"""The scoring used to compare OCR engines against a checked transcription."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ocr_compare as score  # noqa: E402


def test_figures_are_the_same_in_thai_and_arabic_digits():
    assert score.figures("พ.ศ. ๒๕๖๕ ว ๑๑๑") == score.figures("พ.ศ. 2565 ว 111")


def test_a_wrong_figure_is_not_counted_as_read():
    assert score.found(score.figures("๒๕๖๕ ๒๘"), score.figures("๒๕๒๕ ๒๘")) == (1, 2)


def test_only_years_are_taken_as_years():
    assert dict(score.years(score.figures("๒๕๖๕ ๒๕๐ ๔๐๐๐"))) == {"2565": 1}


def test_pages_left_out_are_not_scored(tmp_path):
    for folder, second in (("ref", "๙๙"), ("ocr", "")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "a.txt").write_text(
            f"[หน้า 1]\nข้อ ๑\n\n[หน้า 2]\n{second}\n\n[หน้า 3]\n(บันทึกภายใน ไม่ถอด)\n", encoding="utf-8")
    result = score.compare(tmp_path / "ref", tmp_path / "ocr", {"a": {2}})
    assert result["figures"] == (1, 1)
