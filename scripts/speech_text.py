"""Turn written Thai into what a voice should say, without changing meaning.

Deterministic rules only. Anything that cannot be read with certainty raises
Unspeakable, so that no audio is better than wrong audio. The readings of abbreviations
are drafts that a person must confirm by listening.
"""

from __future__ import annotations

import re

_DIGITS = ("ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า")
_PLACES = ("", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน")
_THAI_TO_ARABIC = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
ABBREVIATIONS = {
    "กบข.": "กอบอขอ", "พ.ศ.": "พุทธศักราช", "พ.ร.บ.": "พระราชบัญญัติ",
    "ภ.จว.": "ตำรวจภูธรจังหวัด", "ฝอ.": "ฝ่ายอำนวยการ",
    "ม.ค.": "มกราคม", "ก.พ.": "กุมภาพันธ์", "มี.ค.": "มีนาคม", "เม.ย.": "เมษายน",
    "พ.ค.": "พฤษภาคม", "มิ.ย.": "มิถุนายน", "ก.ค.": "กรกฎาคม", "ส.ค.": "สิงหาคม",
    "ก.ย.": "กันยายน", "ต.ค.": "ตุลาคม", "พ.ย.": "พฤศจิกายน", "ธ.ค.": "ธันวาคม",
}


class Unspeakable(ValueError):
    pass


def number_words(number: int) -> str:
    if number == 0:
        return _DIGITS[0]
    millions, rest = divmod(number, 1_000_000)
    words = number_words(millions) + "ล้าน" if millions else ""
    for place in range(5, -1, -1):
        digit = rest // 10**place % 10
        if not digit:
            continue
        if place == 1:
            words += ("" if digit == 1 else "ยี่" if digit == 2 else _DIGITS[digit]) + "สิบ"
        elif place == 0:
            words += "เอ็ด" if digit == 1 and number > 10 else _DIGITS[digit]
        else:
            words += _DIGITS[digit] + _PLACES[place]
    return words


def _one_by_one(text: str) -> str:
    return " ".join(_DIGITS[int(c)] for c in text if c.isdigit())


def _decimal(match: re.Match) -> str:
    whole, _, fraction = match[0].replace(",", "").partition(".")
    return number_words(int(whole)) + (
        "จุด" + "".join(_DIGITS[int(c)] for c in fraction) if fraction else "")


def speech_text(written: str) -> str:
    text = written.translate(_THAI_TO_ARABIC)
    for short in sorted(ABBREVIATIONS, key=len, reverse=True):
        text = text.replace(short, ABBREVIATIONS[short])
    text = re.sub(r"(?<!\d)0(?:-?\d){7,9}(?!\d)", lambda m: _one_by_one(m[0]), text)  # phone
    text = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " ถึง ", text)
    text = re.sub(r"(?<=\d)/(?=\d)", " ทับ ", text)
    text = re.sub(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", _decimal, text)
    text = text.replace("%", " เปอร์เซ็นต์")
    left = re.search(r"\d|[฀-๿]\.|[$฿#&=<>*/]", text)
    if left:
        raise Unspeakable(f"cannot read with certainty near: {text[max(0, left.start() - 10):left.end() + 5]}")
    return text
