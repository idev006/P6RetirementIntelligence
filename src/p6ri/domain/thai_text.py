"""Thai text normalisation for matching only. Stored answers and quotes are never altered."""

from __future__ import annotations

import re
import unicodedata

# Windows Thai fonts store shifted marks in the Private Use Area (U+F700..U+F71A).
_PUA = dict(zip(
    range(0xF700, 0xF71B),
    "ฐิีึื่้๊๋์่้๊๋์"
    "ญัํ็่้๊๋์ฺุู",
))
_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿"))
_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
# Colloquial words and frequent misspellings. Keep small: every entry can change meaning.
_VARIANTS = {
    "บำนาน": "บำนาญ", "บำเน็จ": "บำเหน็จ", "บําเหน็จ": "บำเหน็จ", "มั่ง": "บ้าง",
    "คือไร": "คืออะไร", "ภริยา": "ภรรยา", "เมีย": "ภรรยา", "เท่าไหร่": "เท่าไร",
}
_PARTICLES = re.compile(r"(?:\s*(?:ครับผม|ครับ|คับ|ค่ะ|คะ|จ้า|จ้ะ))+$")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_PUA).translate(_ZERO_WIDTH)
    text = text.replace("ํา", "ำ").translate(_DIGITS).lower()
    text = re.sub(r"[^\w฀-๿]+", " ", text).strip()
    text = _PARTICLES.sub("", text)
    for variant, standard in _VARIANTS.items():
        text = text.replace(variant, standard)
    # Thai does not separate words with spaces, so spaces between Thai letters carry little.
    return re.sub(r"(?<=[฀-๿]) +(?=[฀-๿])", "", text)
