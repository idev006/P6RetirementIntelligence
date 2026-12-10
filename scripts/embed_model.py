"""multilingual-e5-small on the CPU. Needs the search environment (.venv-embed); used by the worker and the measurement."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MODEL_FILE = "model_qint8_avx512_vnni.onnx"


class Embedder:
    def __init__(self, folder: Path, threads: int = 4) -> None:
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.enable_cpu_mem_arena = False  # this computer has little memory
        self.session = ort.InferenceSession(str(folder / MODEL_FILE), options, providers=["CPUExecutionProvider"])
        self.wanted = {i.name for i in self.session.get_inputs()}

    def one(self, text: str) -> np.ndarray:
        """One text at a time: no padding, so the quantised model gives the same vector every time."""
        ids = np.array([self.tokenizer.encode(text).ids], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": np.ones_like(ids), "token_type_ids": np.zeros_like(ids)}
        hidden = self.session.run(None, {k: v for k, v in feed.items() if k in self.wanted})[0][0]
        vector = hidden.mean(axis=0)
        return vector / (np.linalg.norm(vector) or 1.0)

    def rank(self, question: str, matrix: np.ndarray, owners: list[str], limit: int) -> list[str]:
        """FAQ ids, closest in meaning first; an FAQ counts by its closest wording."""
        scores = matrix @ self.one("query: " + question)
        ranked: list[str] = []
        for i in np.argsort(-scores):
            if owners[i] not in ranked:
                ranked.append(owners[i])
                if len(ranked) == limit:
                    break
        return ranked
