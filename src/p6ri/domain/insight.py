"""What users asked that no FAQ answered: grouping of similar questions (SU25). Pure rules.

The texts come from the conversation log with digits already masked and without who asked.
"""

from __future__ import annotations

from collections import Counter

from p6ri.domain.thai_text import normalize

NO_FAQ = ("no_match", "no_match_for_subject")  # the bot found nothing to answer with
UNSURE = ("ambiguous", "unsure", "confirm")  # the bot had to ask which one was meant
KINDS = {"no_faq": NO_FAQ, "unsure": UNSURE}
GROUP_AT = 0.55  # two questions this alike count as one
MATCH_AT = 0.45  # a FAQ this alike to a group is shown as the place to look first
MAX_EXAMPLES = 4
MAX_TEXT = 200
MAX_GROUPS = 50


def _grams(text: str) -> set[str]:
    clean = normalize(text)
    return {clean[i:i + n] for n in (2, 3) for i in range(len(clean) - n + 1)}


def similarity(a: str, b: str) -> float:
    """Dice overlap of character 2- and 3-grams, 0..1. Both texts are compared without spacing marks."""
    x, y = _grams(a), _grams(b)
    return 2 * len(x & y) / (len(x) + len(y)) if x and y else 0.0


def group(rows: list[tuple[str, str]]) -> list[dict]:
    """rows are (day, text). Similar questions become one group, the most asked first."""
    asked: Counter[str] = Counter()
    last: dict[str, str] = {}
    for day, text in rows:
        # A message of several lines is often a control word ("next question") and the question:
        # the longest line is the question.
        text = max((line.strip() for line in text.splitlines()), key=len, default="")[:MAX_TEXT]
        if text:
            asked[text] += 1
            last[text] = max(day, last.get(text, ""))
    groups: list[dict] = []
    for text, count in sorted(asked.items(), key=lambda item: (-item[1], item[0])):
        home = next((g for g in groups if similarity(g["text"], text) >= GROUP_AT), None)
        if home is None:
            groups.append({"text": text, "count": count, "last": last[text], "examples": [text]})
            continue
        home["count"] += count
        home["last"] = max(home["last"], last[text])
        if len(home["examples"]) < MAX_EXAMPLES:
            home["examples"].append(text)
    return sorted(groups, key=lambda g: (-g["count"], g["last"], g["text"]))[:MAX_GROUPS]
