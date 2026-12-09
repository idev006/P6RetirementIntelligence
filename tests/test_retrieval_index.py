"""The index must give exactly what comparing the question with every variant gives."""

from p6ri.application.engines.retrieval import RetrievalEngine, _ngrams
from p6ri.domain.faq import SearchEntry
from p6ri.domain.messages import Command
from p6ri.domain.thai_text import normalize


class Catalog:
    def __init__(self, entries):
        self._entries = entries

    def entries(self):
        return self._entries


ENTRIES = [SearchEntry("A", "จองห้องประชุมอย่างไร", aliases=("ขอใช้ห้องทำยังไง",)),
           SearchEntry("B", "ยกเลิกการจองห้องได้ไหม"),
           SearchEntry("C", "ยืมอุปกรณ์สำนักงาน", aliases=("ขอยืมของ", "ยืมโปรเจกเตอร์")),
           SearchEntry("D", "คืนอุปกรณ์ที่ไหน")]


def brute_force(engine, text):
    query = engine._vector(_ngrams(normalize(text)))
    best = {}
    for entry in ENTRIES:
        for variant in (entry.question, *entry.aliases):
            vector = engine._vector(_ngrams(normalize(variant)))
            score = round(sum(w * vector.get(g, 0.0) for g, w in query.items()), 4)
            if score > best.get(entry.faq_id, 0):
                best[entry.faq_id] = score
    return sorted(best.items(), key=lambda item: (-item[1], item[0]))


def test_ranking_and_scores_equal_comparing_with_every_variant():
    engine = RetrievalEngine(Catalog(ENTRIES))
    for text in ("จองห้อง", "ขอยืมโปรเจกเตอร์หน่อย", "คืนของ", "อุปกรณ์", "ไม่เกี่ยวกันเลย xyz", ""):
        found = engine.handle(Command("retrieval.search", {"q": text})).candidates
        assert [(c.faq_id, c.score) for c in found] == brute_force(engine, text)[:5], text
