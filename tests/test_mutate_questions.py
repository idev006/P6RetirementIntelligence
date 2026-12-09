"""Mutated questions: noisy but never identical, repeatable, and carrying what the bot should still find."""

import random

import mutate_questions as mq

QUESTION = "เกษียณแล้วเบิกค่ารักษาพยาบาลของคู่สมรสได้หรือไม่ อย่างไร"


def test_every_mutation_changes_the_text_and_a_mutated_question_is_never_the_original():
    for seed in range(40):
        said, used = mq.mutate(QUESTION, random.Random(seed))
        assert said != QUESTION and said.strip() and 1 <= len(used) <= 3


def test_the_same_seed_gives_the_same_cases_and_a_case_says_which_faq_is_expected():
    served = [(f"C99-{n:03d}", f"{QUESTION} ข้อ {n}") for n in range(1, 30)]
    first, again, other = mq.cases(served, 10, 1), mq.cases(served, 10, 1), mq.cases(served, 10, 2)
    assert first == again and first != other
    assert len({c["expect_faq"] for c in first}) == 10 and first[0]["id"] == "B-001"
    assert all(c["turns"][0] != c["original"] and c["likely_covered"] == "yes" for c in first)


def test_single_mutations_do_what_they_say():
    rng = random.Random(3)
    marked = "ที่นี่ค่ะ ไม่ได้ ใช่ไหม เท่าไหร่ อย่างไร ที่ไหน"
    assert sum(ch in mq.TONE_MARKS for ch in mq.drop_tone_marks(marked, random.Random(0))) < sum(ch in mq.TONE_MARKS for ch in marked)
    assert mq.latin("เป็นสมาชิก กบข. ไหม", rng) == "เป็นสมาชิก GPF ไหม"
    assert mq.spacing("ก ข ค", random.Random(0)) in ("กขค", "ก  ข  ค")
    assert mq.slang("เบิกได้หรือไม่", random.Random(0)) != "เบิกได้หรือไม่"
