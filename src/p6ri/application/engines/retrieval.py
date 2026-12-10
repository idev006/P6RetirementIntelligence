"""Lexical retrieval baseline: character n-gram TF-IDF cosine over question variants.

Similarity is a candidate signal only. It is not proof of the user's intent.
An inverted index (n-gram -> the variants holding it) is used so that only variants sharing
something with the question are touched; the scores are those of comparing with every variant.
"""

from __future__ import annotations

import math
from collections import Counter

from p6ri.application.ports import MeaningSearch, SearchCatalog, change_token
from p6ri.domain.messages import Candidate, Command, Kind, Reply
from p6ri.domain.thai_text import normalize

NGRAM_SIZES = (2, 3, 4)
FUSION = 60  # reciprocal rank fusion: how little the exact place matters near the top


def _ngrams(text: str) -> Counter:
    return Counter(text[i:i + n] for n in NGRAM_SIZES for i in range(len(text) - n + 1))


class RetrievalEngine:
    name = "retrieval"
    commands = ("retrieval.search",)

    def __init__(self, catalog: SearchCatalog, limit: int = 5, meaning: MeaningSearch | None = None) -> None:
        self._meaning = meaning
        self._limit = limit
        self._catalog = catalog
        self._build()

    def _build(self) -> None:
        catalog = self._catalog
        self._token = change_token(catalog)
        documents = [(entry, _ngrams(normalize(text)))
                     for entry in catalog.entries() for text in (entry.question, *entry.aliases)]
        frequency = Counter(g for _, grams in documents for g in grams)
        total = len(documents)
        self._idf = {g: math.log((1 + total) / (1 + n)) + 1 for g, n in frequency.items()}
        self._unseen_idf = math.log(1 + total) + 1
        self._entries = [entry for entry, _ in documents]
        self._index: dict[str, list[tuple[int, float]]] = {}
        for number, (_, grams) in enumerate(documents):
            for gram, weight in self._vector(grams).items():
                self._index.setdefault(gram, []).append((number, weight))

    def _vector(self, grams: Counter) -> dict[str, float]:
        weights = {g: (1 + math.log(n)) * self._idf.get(g, self._unseen_idf)
                   for g, n in grams.items()}
        length = math.sqrt(sum(w * w for w in weights.values())) or 1.0
        return {g: w / length for g, w in weights.items()}

    def handle(self, command: Command) -> Reply:
        if change_token(self._catalog) != self._token:  # someone edited the content
            self._build()
        query = self._vector(_ngrams(normalize(command.payload.get("q", ""))))
        scores: dict[int, float] = {}
        for gram, weight in query.items():
            for number, other in self._index.get(gram, ()):
                scores[number] = scores.get(number, 0) + weight * other
        best: dict[str, Candidate] = {}
        for number, total in scores.items():
            entry, score = self._entries[number], round(total, 4)
            if score > 0 and (entry.faq_id not in best or score > best[entry.faq_id].score):
                best[entry.faq_id] = Candidate(entry.faq_id, entry.question, score)
        ranked = sorted(best.values(), key=lambda c: (-c.score, c.faq_id))
        if self._meaning and command.payload.get("meaning"):
            ranked = self._with_meaning(command.payload.get("q", ""), ranked)
        return Reply(Kind.INFO, candidates=tuple(ranked[: self._limit]))

    def _with_meaning(self, question: str, letters: list[Candidate]) -> list[Candidate]:
        """The shortlist that both searches together rank highest. The scores stay those of the letters
        (the decision rules are tuned to them); one found by meaning alone scores 0 and so is never
        answered unless whoever chooses picks it."""
        meaning = self._meaning.rank(question, self._limit)
        if not meaning:
            return letters
        place: dict[str, float] = {}
        for ids in ([c.faq_id for c in letters[: self._limit]], meaning):
            for rank, faq_id in enumerate(ids):
                place[faq_id] = place.get(faq_id, 0.0) + 1 / (FUSION + rank)
        wanted = sorted(place, key=lambda i: -place[i])[: self._limit]
        known = {c.faq_id: c for c in letters}
        questions = {e.faq_id: e.question for e in self._entries}
        chosen = [known.get(i) or Candidate(i, questions[i], 0.0) for i in wanted if i in known or i in questions]
        return sorted(chosen, key=lambda c: -c.score)
