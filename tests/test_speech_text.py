"""What a voice is asked to say must keep the meaning of what is written."""

import pytest

from p6ri.adapters.speech_text import (Part, Unspeakable, chunks, clip_name, negation_kept, number_words,
                         speech_parts, speech_text)


@pytest.mark.parametrize(("number", "words"), [
    (0, "ศูนย์"), (1, "หนึ่ง"), (10, "สิบ"), (11, "สิบเอ็ด"), (20, "ยี่สิบ"), (21, "ยี่สิบเอ็ด"),
    (101, "หนึ่งร้อยเอ็ด"), (2569, "สองพันห้าร้อยหกสิบเก้า"), (200_000, "สองแสน"),
    (500_000, "ห้าแสน"), (1_000_000, "หนึ่งล้าน"), (12_500_000, "สิบสองล้านห้าแสน"),
])
def test_number_words(number, words):
    assert number_words(number) == words


@pytest.mark.parametrize(("written", "spoken"), [
    ("ไม่เกิน 200,000 บาท", "ไม่เกิน สองแสน บาท"),
    ("รวม ๕๐๐,๐๐๐ บาท", "รวม ห้าแสน บาท"),
    ("10-24 ปี", "สิบ ถึง ยี่สิบสี่ ปี"),
    ("มาตรา ๕๗/๑", "มาตรา ห้าสิบเจ็ด ทับ หนึ่ง"),
    ("12.5%", "สิบสองจุดห้า เปอร์เซ็นต์"),
    ("1 ต.ค. 2569", "หนึ่ง ตุลาคม สองพันห้าร้อยหกสิบเก้า"),
    ("โทร 0-5600-0000", "โทร ศูนย์ ห้า หก ศูนย์ ศูนย์ ศูนย์ ศูนย์ ศูนย์ ศูนย์"),
    ("สมาชิก กบข. หรือไม่", "สมาชิก กอ บอ ขอ หรือ ไม่"),
    ("ตอบ (เป็น / ไม่เป็น)", "ตอบ (เป็น หรือ ไม่เป็น)"),
    ("กองทุน กบข คืออะไร", "กองทุน กอ บอ ขอ คืออะไร"),
    ("พ.ต.อ. ก สังกัด สภ.เมือง", "พันตำรวจเอก ก สังกัด สถานีตำรวจภูธรเมือง"),
    ("ระเบียบ ก.พ. กำหนด", "ระเบียบ กอ พอ กำหนด"),
    ("ภายใน 5 ก.พ. 2570", "ภายใน ห้า กุมภาพันธ์ สองพันห้าร้อยเจ็ดสิบ"),
    ("ขอ ช.ค.บ. ใน ภ.6", "ขอ ชอ คอ บอ ใน ตำรวจภูธรภาค หก"),
])
def test_written_to_spoken(written, spoken):
    assert speech_text(written) == spoken


@pytest.mark.parametrize("written", ["ติดต่อ จ.ต. ก", "ราคา $5", "ก/ข", "จบประโยค."])
def test_uncertain_text_is_refused(written):
    with pytest.raises(Unspeakable):
        speech_text(written)


def test_long_text_is_split_at_pauses_without_losing_anything():
    text = " ".join(["คำสมมติ"] * 100)
    parts = chunks(text)
    assert len(parts) > 1 and max(map(len, parts)) <= 220 and " ".join(parts) == text
    with pytest.raises(Unspeakable):
        chunks("ก" * 300)


def test_a_negation_read_with_another_tone_is_detected():
    assert negation_kept("ได้หรือ ไม่", "daːj↘ rɯː↗ maj↘")
    assert not negation_kept("ได้หรือไม่", "daːj↘ rɯː↗.maj↓")
    assert negation_kept("หรือไม่", "rɯ̌ːmâj") and not negation_kept("ไม่", "màj")


def test_a_run_of_letter_names_is_one_part_with_its_recording_name():
    parts = speech_parts("ท่านเป็นสมาชิก กบข. หรือไม่")
    assert [(p.text, p.letters) for p in parts] == [
        ("ท่านเป็นสมาชิก", False), ("กอ บอ ขอ", True), ("หรือ ไม่", False)]
    assert clip_name(parts[1]) == "กอบอขอ"
    assert [p.letters for p in speech_parts("กบข. ช.ค.บ.")] == [True]
    assert speech_parts("ขอ ข้อมูล") == [Part("ขอ ข้อมูล", 0.25)]  # the word is not a letter name
