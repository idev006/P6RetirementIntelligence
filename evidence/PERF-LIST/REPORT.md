# FAQ list at 20,000 FAQs

Measured by `scripts/bench_list.py 20000` on Windows AMD64, Python 3.12.10, SQLite 3.49.1; database 28 MB; median of 7 runs after a warm-up.

## A page of the list (milliseconds)

| request | ms |
|---|---|
| page 1 | 5.04 |
| page 400 (deep) | 9.89 |
| last page (800) | 13.18 |
| one kind, page 1 | 2.09 |
| one kind + stage | 0.59 |
| one stage | 2.58 |
| search one word | 71.56 |
| search two words | 216.11 |
| search, nothing found | 0.80 |
| studio.list (page 1, whole engine call) | 6.76 |
| detail of one FAQ | 0.68 |

**Before the read model:** computing the whole list took **592 ms** (one FAQ at a time), and the screen then cut a page from it. Every request paid that.

## Writes (milliseconds each; the read model is refreshed in the same transaction)

| write | ms |
|---|---|
| an edit, read model refreshed (mean of 100) | 16.44 |
| the same edit with the refresh switched off (mean of 100) | 12.71 |

## SQLite's plan for each query

| request | query | plan |
|---|---|---|
| page 1 | page | SCAN faq_status |
| page 1 | total | SCAN faq_status USING COVERING INDEX faq_status_rid |
| page 1 | stages | SCAN faq_status USING COVERING INDEX faq_status_stage |
| page 1 | kinds | SCAN faq_status USING COVERING INDEX faq_status_cat_id |
| one kind + stage | page | SEARCH faq_status USING INDEX faq_status_stage_cat (stage=? AND category_code=?) |
| one kind + stage | total | SEARCH faq_status USING COVERING INDEX faq_status_stage_cat (stage=? AND category_code=?) |
| one kind + stage | stages | SEARCH faq_status USING COVERING INDEX faq_status_cat_stage (category_code=?) |
| one kind + stage | kinds | SEARCH faq_status USING COVERING INDEX faq_status_stage_cat (stage=?) |
| one stage | page | SEARCH faq_status USING INDEX faq_status_stage (stage=?) |
| one stage | total | SEARCH faq_status USING COVERING INDEX faq_status_stage (stage=?) |
| one stage | stages | SCAN faq_status USING COVERING INDEX faq_status_stage |
| one stage | kinds | SEARCH faq_status USING COVERING INDEX faq_status_stage_cat (stage=?) |
| search one word | page | SEARCH faq_status USING INDEX faq_status_rid (rid=?) | LIST SUBQUERY 1 | SCAN faq_search VIRTUAL TABLE INDEX 0:M1 | CREATE BLOOM FILTER | LIST SUBQUERY 2 | SCAN faq_search VIRTUAL TABLE INDEX 0:M1 | CREATE BLOOM FILTER | USE TEMP B-TREE FOR ORDER BY |
| search one word | total | SEARCH faq_status USING COVERING INDEX faq_status_rid (rid=?) | LIST SUBQUERY 1 | SCAN faq_search VIRTUAL TABLE INDEX 0:M1 | CREATE BLOOM FILTER | LIST SUBQUERY 2 | SCAN faq_search VIRTUAL TABLE INDEX 0:M1 | CREATE BLOOM FILTER |
| search one word | stages | SEARCH faq_status USING INDEX faq_status_rid (rid=?) | LIST SUBQUERY 1 | SCAN faq_search VIRTUAL TABLE INDEX 0:M1 | CREATE BLOOM FILTER | LIST SUBQUERY 2 | SCAN faq_search VIRTUAL TABLE INDEX 0:M1 | CREATE BLOOM FILTER | USE TEMP B-TREE FOR GROUP BY |
| search one word | kinds | SEARCH faq_status USING INDEX faq_status_rid (rid=?) | LIST SUBQUERY 1 | SCAN faq_search VIRTUAL TABLE INDEX 0:M1 | CREATE BLOOM FILTER | LIST SUBQUERY 2 | SCAN faq_search VIRTUAL TABLE INDEX 0:M1 | CREATE BLOOM FILTER | USE TEMP B-TREE FOR GROUP BY |

## Reading these numbers

- **Before** is one run of the old computation and varies with cache and load (0.6–2.1 s over three runs); it is always hundreds of times a page.
- **Counts** (total, per stage, per kind) are index scans, so they grow with the number of FAQs; at 20,000 they are a few milliseconds. Past about a million FAQs they would need maintained counters.
- **Deep pages** use OFFSET, which reads and drops the rows before the page; at 20,000 that is under 10 ms. Past about 200,000 FAQs a keyset ("after this code") page would be the next step.
- **Search** by a word of three or more characters uses the trigram index, so its cost follows how many FAQs contain the word: a word found nowhere costs well under a millisecond. The test data puts the word "ข้อ" in every FAQ and one search word is only two characters (no trigram to use, so a scan): both are deliberately the worst case. Real questions are more selective.
- **Writes** pay for keeping the read model current inside the same transaction. The two edit rows show that cost: compare them.

Commit measured from: 3c39458 (working tree, may include uncommitted changes).
