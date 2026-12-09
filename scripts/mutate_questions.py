"""Make noisy versions of the questions people already phrase right: typing slips, missing tone marks, filler, slang, Latin spellings.

  mutate_questions.py OUT.jsonl [--count 150] [--seed 20261210]

Takes FAQs that have an answer, writes a case per FAQ with its own question mutated 1 to 3 ways, and "expect_faq": the bot
should still find that FAQ. The mutations are deterministic for a seed, so a run can be repeated exactly.
Used to measure how well the search survives the way people really type (set B of the simulation).
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TONE_MARKS = "่้๊๋"  # mai ek, tho, tri, chattawa
FILLER_BEFORE = ["ขอถามหน่อยนะคะ ", "รบกวนสอบถามครับ ", "สอบถามหน่อยค่ะ ", "คือว่า ", "ถามหน่อยครับ ", "เรียนถามว่า ", "แอดมินคะ ", "ช่วยตอบหน่อยครับ "]
FILLER_AFTER = [" ค่ะ", " ครับ", " คะ", " นะคะ", " นะครับ", " หรอ", " เหรอครับ", " ด้วยค่ะ", " รบกวนด้วยครับ", " ขอบคุณค่ะ"]
SLANG = {"หรือไม่": "ป่ะ", "ได้หรือไม่": "ได้ป่ะ", "อย่างไร": "ยังไง", "เท่าใด": "เท่าไหร่", "ที่ใด": "ที่ไหน", "ใช่หรือไม่": "ใช่ไหม", "บำเหน็จบำนาญ": "บำเหน็จ บำนาญ",
         "สวัสดิการ": "สวัสดิการ", "หรือ": "รึ", "อะไร": "อะไรบ้าง"}
LATIN = {"กบข.": "GPF", "กบข": "gpf", "ช.ค.บ.": "ชคบ", "ตำรวจ": "ตร."}


def drop_tone_marks(text: str, rng: random.Random) -> str:
    return "".join(ch for ch in text if ch not in TONE_MARKS or rng.random() < 0.2)


def swap_neighbours(text: str, rng: random.Random) -> str:
    letters = [i for i in range(len(text) - 1) if "ก" <= text[i] <= "ฮ" and "ก" <= text[i + 1] <= "ฮ"]
    if not letters:
        return text
    i = rng.choice(letters)
    return text[:i] + text[i + 1] + text[i] + text[i + 2:]


def double_letter(text: str, rng: random.Random) -> str:
    letters = [i for i, ch in enumerate(text) if "ก" <= ch <= "ฮ"]
    if not letters:
        return text
    i = rng.choice(letters)
    return text[:i] + text[i] * 2 + text[i + 1:]


def delete_letter(text: str, rng: random.Random) -> str:
    letters = [i for i, ch in enumerate(text) if "ก" <= ch <= "ฮ" and 2 < i < len(text) - 2]
    if not letters:
        return text
    i = rng.choice(letters)
    return text[:i] + text[i + 1:]


def filler(text: str, rng: random.Random) -> str:
    return (rng.choice(FILLER_BEFORE) if rng.random() < 0.5 else "") + text + (rng.choice(FILLER_AFTER) if rng.random() < 0.7 else "")


def slang(text: str, rng: random.Random) -> str:
    for formal, casual in sorted(SLANG.items(), key=lambda kv: -len(kv[0])):
        if formal in text and rng.random() < 0.8:
            return text.replace(formal, casual, 1)
    return text


def latin(text: str, rng: random.Random) -> str:
    for thai, other in LATIN.items():
        if thai in text:
            return text.replace(thai, other, 1)
    return text


def spacing(text: str, rng: random.Random) -> str:
    return re.sub(r"\s+", "", text) if rng.random() < 0.5 else text.replace(" ", "  ")


def lazy(text: str, rng: random.Random) -> str:
    return text.rstrip("?ฯ ") + rng.choice(["", "?", "??", " ?", "..."])


MUTATIONS = [drop_tone_marks, swap_neighbours, double_letter, delete_letter, filler, slang, latin, spacing, lazy]


def mutate(text: str, rng: random.Random) -> tuple[str, list[str]]:
    """The question with 1 to 3 mutations that really change it; which ones were used."""
    for _ in range(20):
        chosen = rng.sample(MUTATIONS, rng.randint(1, 3))
        result = text
        for m in chosen:
            result = m(result, rng)
        if result.strip() and result != text:
            return result, [m.__name__ for m in chosen]
    return text + " ค่ะ", ["filler"]


def cases(served: list[tuple[str, str]], count: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    pool = list(served)
    rng.shuffle(pool)
    found = []
    for n, (faq_id, question) in enumerate(pool[:count], 1):
        said, used = mutate(question, rng)
        found.append({"id": f"B-{n:03d}", "expect_faq": faq_id, "persona": "mutated", "style": "+".join(used), "topic": question,
                      "turns": [said], "likely_covered": "yes", "original": question})
    return found


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv:
        print(__doc__)
        return 2
    from p6ri.adapters.knowledge_db import KnowledgeBase
    from p6ri.composition import KNOWLEDGE_FILE

    count = int(argv[argv.index("--count") + 1]) if "--count" in argv[:-1] else 150
    seed = int(argv[argv.index("--seed") + 1]) if "--seed" in argv[:-1] else 20261210
    served = [(r["faq_id"], r["question"]) for r in KnowledgeBase(ROOT / KNOWLEDGE_FILE).listing() if r["stage"] in ("test_draft", "ai_draft")]
    made = cases(served, count, seed)
    Path(argv[0]).write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in made) + "\n", encoding="utf-8")
    print(f"{len(made)} mutated questions -> {argv[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
