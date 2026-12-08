"""Lexical retrieval baseline: character n-gram TF-IDF cosine over question variants.

Similarity is a candidate signal only. It is not proof of the user's intent.
"""

from __future__ import annotations

import math
from collections import Counter

from p6ri.application.ports import SearchCatalog
from p6ri.domain.messages import Candidate, Command, Kind, Reply
from p6ri.domain.thai_text import normalize

NGRAM_SIZES = (2, 3, 4)


def _ngrams(text: str) -> Counter:
    return Counter(text[i:i + n] for n in NGRAM_SIZES for i in range(len(text) - n + 1))


class RetrievalEngine:
    name = "retrieval"
    commands = ("retrieval.search",)

    def __init__(self, catalog: SearchCatalog, limit: int = 5) -> None:
        self._limit = limit
        documents = [(entry, _ngrams(normalize(text)))
                     for entry in catalog.entries() for text in (entry.question, *entry.aliases)]
        frequency = Counter(g for _, grams in documents for g in grams)
        total = len(documents)
        self._idf = {g: math.log((1 + total) / (1 + n)) + 1 for g, n in frequency.items()}
        self._unseen_idf = math.log(1 + total) + 1
        self._documents = [(entry, self._vector(grams)) for entry, grams in documents]

    def _vector(self, grams: Counter) -> dict[str, float]:
        weights = {g: (1 + math.log(n)) * self._idf.get(g, self._unseen_idf)
                   for g, n in grams.items()}
        length = math.sqrt(sum(w * w for w in weights.values())) or 1.0
        return {g: w / length for g, w in weights.items()}

    def handle(self, command: Command) -> Reply:
        query = self._vector(_ngrams(normalize(command.payload.get("q", ""))))
        best: dict[str, Candidate] = {}
        for entry, vector in self._documents:
            score = round(sum(w * vector.get(g, 0.0) for g, w in query.items()), 4)
            if score > 0 and (entry.faq_id not in best or score > best[entry.faq_id].score):
                best[entry.faq_id] = Candidate(entry.faq_id, entry.question, score)
        ranked = sorted(best.values(), key=lambda c: (-c.score, c.faq_id))[: self._limit]
        return Reply(Kind.INFO, candidates=tuple(ranked))
