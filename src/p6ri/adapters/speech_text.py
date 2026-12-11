"""Turn written Thai into what a voice should say, without changing meaning.

Deterministic rules only. Anything that cannot be read with certainty raises
Unspeakable, so that no audio is better than wrong audio. The readings of abbreviations
are drafts that a person must confirm by listening.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import NamedTuple

_DIGITS = ("ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า")
_PLACES = ("", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน")
_THAI_TO_ARABIC = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
# How abbreviations are read is data (config/reading_dictionary.json), in three kinds:
#   spell  - said as letter names, e.g. กบข. is "กอ บอ ขอ"
#   full   - said as the words they stand for, e.g. ranks and places
#   months - a month in a date; some also mean something else outside a date (ก.พ.)
# An abbreviation that is not listed is refused, never guessed.
READINGS = json.loads(
    (Path(__file__).resolve().parents[3] / "config" / "reading_dictionary.json")
    .read_text(encoding="utf-8"))


# The model accepts 510 sound units; Thai gives about 1.5 per character.
CHUNK_CHARACTERS = 220


# The voice model cannot say letter names reliably ("กอ บอ ขอ"): a person records them.
_LETTER = "\u2063"  # invisible mark around a letter name
LETTER_PAUSE, EDGE_PAUSE, PHRASE_PAUSE = 0.06, 0.1, 0.25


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


def letter_names(abbreviation: str) -> str:
    """The name of each consonant is the consonant followed by อ."""
    return " ".join(f"{_LETTER}{c}อ{_LETTER}" for c in abbreviation if "ก" <= c <= "ฮ")


def _abbreviations(text: str) -> str:
    for short in READINGS["spell_when_not_a_date"]:
        # not after a day number and not before a year: it is not the month
        text = re.sub(rf"(?<!\d)(?<!\d ){re.escape(short)}(?!\s*\d{{4}})",
                      f" {letter_names(short)} ", text)
    words = {**READINGS["full"], **READINGS["months"]}
    for short in sorted({*words, *READINGS["spell"]}, key=len, reverse=True):
        if short in words:
            text = text.replace(short, words[short])
        else:  # also written without the final dot
            text = re.sub(re.escape(short.rstrip(".")) + r"\.?", f" {letter_names(short)} ", text)
    return re.sub(r" {2,}", " ", text).strip()


def _decimal(match: re.Match) -> str:
    whole, _, fraction = match[0].replace(",", "").partition(".")
    return number_words(int(whole)) + (
        "จุด" + "".join(_DIGITS[int(c)] for c in fraction) if fraction else "")


def speech_text(written: str) -> str:
    """The words to be said."""
    return _prepare(written).replace(_LETTER, "")


class Part(NamedTuple):
    text: str
    pause: float  # silence after it, in seconds
    letters: bool = False  # letter names: use a recording, the voice cannot say them well


def clip_name(part: Part) -> str:
    """File name (without extension) of the recording for a run of letter names."""
    return part.text.replace(" ", "")


def speech_parts(written: str) -> list[Part]:
    """What to produce one piece at a time."""
    run = f"((?:{_LETTER}[^{_LETTER} ]+{_LETTER} ?)+)"
    pieces = re.split(run, _prepare(written))
    parts: list[Part] = []
    for number, piece in enumerate(pieces):
        after = EDGE_PAUSE if number + 1 < len(pieces) else PHRASE_PAUSE
        if number % 2:
            parts.append(Part(" ".join(piece.replace(_LETTER, "").split()), after, True))
        elif piece.strip():
            texts = chunks(piece)
            parts += [Part(t, PHRASE_PAUSE) for t in texts[:-1]] + [Part(texts[-1], after)]
    return parts


# A line that starts like this begins something new; any other line break comes from the page of the
# printed law, often in the middle of a word ("...เฉลี่ยหก / สิบเดือน"), and must not be heard.
_NEW_LINE = re.compile(r"\(|-|•|\d|มาตรา|ข้อ\s|ในกรณี|เมื่อ|ถ้า|สำหรับ|ทั้งนี้|เว้นแต่")
_THAI = re.compile(r"[ก-๎]")


def unwrap(text: str) -> str:
    """Join the lines of a sentence that was cut by the width of a page. Real breaks stay."""
    out = ""
    for line in (part.strip() for part in text.split("\n")):
        if not line:
            continue
        if not out:
            out = line
        elif _NEW_LINE.match(line) or out.endswith(":"):
            out += "\n" + line
        else:
            gap = "" if _THAI.match(out[-1]) and _THAI.match(line[0]) else " "
            out += gap + line
    return out


def _prepare(written: str) -> str:
    # "ํ" + "า" (as copied from a PDF) is the one letter "ำ"; a voice reads the pair wrongly
    text = unwrap(written.replace("\u0e4d\u0e32", "\u0e33").translate(_THAI_TO_ARABIC))
    text = re.sub(r"(?<!\d)\*|\*(?!\d)", " ", text)  # footnote marks of the law texts, not words
    text = re.sub(r"ภ\.\s*(?=\d)", "ตำรวจภูธรภาค ", text)
    text = _abbreviations(text)
    text = re.sub(r"(?<!\d)0(?:-?\d){7,9}(?!\d)", lambda m: _one_by_one(m[0]), text)  # phone
    text = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " ถึง ", text)
    text = re.sub(r"(?<=\d)/(?=\d)", " ทับ ", text)
    text = re.sub(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", _decimal, text)
    text = text.replace("%", " เปอร์เซ็นต์")
    text = re.sub(r"(?m)^\s*-\s+", "", text)  # list bullets are not words
    text = text.replace(" / ", " หรือ ")  # "เป็น / ไม่เป็น"
    # Written together, the voice model gives the second word the tone of "ใหม่" (new).
    text = text.replace("หรือไม่", "หรือ ไม่")
    left = re.search(r"\d|[฀-๿]\.|[$฿#&=<>*/]", text)
    if left:
        raise Unspeakable(f"cannot read with certainty near: {text[max(0, left.start() - 10):left.end() + 5]}")
    return text


def chunks(spoken: str, limit: int = CHUNK_CHARACTERS) -> list[str]:
    """Split at spaces, where Thai phrases end, so that long text can be synthesised."""
    parts: list[str] = []
    for phrase in spoken.split():
        if len(phrase) > limit:
            raise Unspeakable(f"a phrase of {len(phrase)} characters has no place to pause")
        if parts and len(parts[-1]) + 1 + len(phrase) <= limit:
            parts[-1] += " " + phrase
        else:
            parts.append(phrase)
    return parts


def negation_kept(spoken: str, phonemes: str) -> bool:
    """Every written "ไม่" must be pronounced with a falling tone, or the meaning may flip."""
    # MakHam writes the falling tone as "maj↘", Vachana as "mâj".
    heard = re.findall(r"(?<![a-zʰɔɛɤɯʔʨŋː])maj↘|ma\u0302j", unicodedata.normalize("NFD", phonemes))
    return len(heard) >= spoken.count("ไม่")
