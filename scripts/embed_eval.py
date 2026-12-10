"""Does searching by meaning find the right FAQ more often than searching by letters? Measure only; changes nothing.

  .venv-embed\\Scripts\\python.exe scripts\\embed_eval.py QUESTIONS.jsonl [more.jsonl ...] [--out FILE.json]

Every case in the files must say which FAQ it means (expect_faq). Three searches over the same FAQs the bot serves:
letters (what the bot does now), meaning (multilingual-e5-small, run on this computer), and both together
(reciprocal rank fusion). Reports how often the right FAQ is first, in the first 5, and in the first 15
(the AI chooser sees 15). Reads a copy of nothing outside this computer; no network.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from p6ri.adapters.knowledge_db import KnowledgeBase, KnowledgeRepository  # noqa: E402
from p6ri.application.engines.retrieval import RetrievalEngine  # noqa: E402
from p6ri.composition import KNOWLEDGE_FILE  # noqa: E402
from p6ri.domain.messages import Command  # noqa: E402

MODEL = ROOT / "models" / "multilingual-e5-small"
DEPTH = 15


class Embedder:
    def __init__(self) -> None:
        self.tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
        self.tokenizer.enable_truncation(256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(str(MODEL / "model_qint8_avx512_vnni.onnx"), options,
                                            providers=["CPUExecutionProvider"])
        self.wanted = {i.name for i in self.session.get_inputs()}

    def one(self, text: str) -> np.ndarray:
        """One text at a time: no padding, so the quantised model gives the same vector every time."""
        found = self.tokenizer.encode(text)
        ids = np.array([found.ids], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": np.ones_like(ids), "token_type_ids": np.zeros_like(ids)}
        hidden = self.session.run(None, {k: v for k, v in feed.items() if k in self.wanted})[0][0]
        vector = hidden.mean(axis=0)
        return vector / (np.linalg.norm(vector) or 1.0)


def rank_by_meaning(question: str, embedder: Embedder, matrix: np.ndarray, owners: list[str]) -> list[str]:
    scores = matrix @ embedder.one("query: " + question)
    ranked: list[str] = []
    for i in np.argsort(-scores):
        if owners[i] not in ranked:
            ranked.append(owners[i])
            if len(ranked) == DEPTH:
                break
    return ranked


def fuse(*lists: list[str]) -> list[str]:
    score: dict[str, float] = {}
    for ranked in lists:
        for place, faq_id in enumerate(ranked):
            score[faq_id] = score.get(faq_id, 0.0) + 1 / (60 + place)
    return sorted(score, key=lambda k: -score[k])[:DEPTH]


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = argv[argv.index("--out") + 1] if "--out" in argv[:-1] else ""
    files = [a for a in argv if a.endswith(".jsonl")]
    if not files:
        print(__doc__)
        return 2
    repository = KnowledgeRepository(KnowledgeBase(ROOT / KNOWLEDGE_FILE), True)
    entries = repository.entries()
    served = {e.faq_id for e in entries}
    letters = RetrievalEngine(repository, limit=DEPTH)

    embedder = Embedder()
    started = time.perf_counter()
    owners, vectors = [], []
    for entry in entries:
        for text in (entry.question, *entry.aliases):
            owners.append(entry.faq_id)
            vectors.append(embedder.one("passage: " + text))
    matrix = np.vstack(vectors)
    built = time.perf_counter() - started

    report: dict = {"faqs": len(served), "texts_indexed": len(owners), "index_seconds": round(built, 1), "sets": {}}
    for path in files:
        cases = [json.loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        cases = [c for c in cases if c.get("expect_faq") in served]
        found = {name: [] for name in ("letters", "meaning", "both")}
        times = []
        for case in cases:
            question = case["turns"][0]
            a = [c.faq_id for c in letters.handle(Command("retrieval.search", {"q": question})).candidates]
            t = time.perf_counter()
            b = rank_by_meaning(question, embedder, matrix, owners)
            times.append(time.perf_counter() - t)
            for name, ranked in (("letters", a), ("meaning", b), ("both", fuse(a, b))):
                found[name].append(ranked.index(case["expect_faq"]) if case["expect_faq"] in ranked else DEPTH)
        report["sets"][Path(path).stem] = {
            "cases": len(cases), "ms_per_question": round(1000 * sum(times) / max(len(times), 1), 1),
            **{name: {f"top{k}": sum(p < k for p in places) for k in (1, 5, DEPTH)} for name, places in found.items()}}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    print(text)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
