"""Where the text of a document is kept: one UTF-8 file per document, on this computer only."""

from __future__ import annotations

import os
from pathlib import Path


class DocumentFiles:
    def __init__(self, folder: Path) -> None:
        self._folder = Path(folder)

    def save(self, document_id: str, text: str) -> str:
        """Write the text (never over an existing file) and return the key to register."""
        self._folder.mkdir(parents=True, exist_ok=True)
        target = self._folder / f"{document_id}.txt"
        if target.exists():
            raise ValueError("มีไฟล์เอกสารนี้อยู่แล้ว")
        partial = target.with_suffix(".part")
        partial.write_text(text, encoding="utf-8", newline="\n")
        os.replace(partial, target)  # a half-written file is never taken for the document
        return f"data/documents/{document_id}.txt"
