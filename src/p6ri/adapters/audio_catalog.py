"""Audio files and what each one says (table audio_assets of the knowledge store).

A file is heard after a person approved it, or, when made while answering (D-14), marked as
heard by nobody.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path

from p6ri.adapters.speech_text import Unspeakable, speech_text
from p6ri.adapters.sqlite_store import Transactions
from p6ri.domain.messages import AudioClip


UNHEARD = "LIVE (ไม่มีคนฟัง)"
log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AudioCatalog:
    def __init__(self, database: Path, folder: Path, speech=None) -> None:
        self._db = Transactions(Path(database))
        self.folder = Path(folder)
        self._speech = speech  # makes audio while answering; None = prepared files only

    def key(self, text: str, voice: str) -> str:
        """Depends on the voice and on what would be said; raises Unspeakable."""
        return hashlib.sha256(f"{voice}\0{speech_text(text)}".encode("utf-8")).hexdigest()[:32]

    def find(self, text: str, voice: str, unheard: bool = False) -> AudioClip | None:
        try:
            key = self.key(text, voice)
        except Unspeakable:
            return None
        with self._db.transaction() as c:
            row = c.execute("SELECT file, duration_ms FROM audio_assets WHERE key=? AND "
                            "approved_by<>'' AND (? OR approved_by<>?)",
                            (key, unheard, UNHEARD)).fetchone()
        return AudioClip(*row) if row and (self.folder / row[0]).is_file() else None

    def read(self, file: str) -> bytes | None:
        """The bytes of an approved file. Only names recorded in the catalog are served."""
        with self._db.transaction() as c:
            known = c.execute("SELECT sha256 FROM audio_assets WHERE file=? AND approved_by<>''",
                              (file,)).fetchone()
        path = self.folder / file
        if not known or not path.is_file():
            return None
        data = path.read_bytes()
        return data if hashlib.sha256(data).hexdigest() == known[0] else None

    def exists(self, key: str) -> bool:
        with self._db.transaction() as c:
            row = c.execute("SELECT file FROM audio_assets WHERE key=?", (key,)).fetchone()
        return row is not None and (self.folder / row[0]).is_file()

    def add(self, text: str, voice: str, duration_ms: int) -> None:
        """Register the file just generated at path_for(); it waits for a listener."""
        key = self.key(text, voice)
        digest = hashlib.sha256(self.path_for(text, voice).read_bytes()).hexdigest()
        with self._db.transaction() as c:
            c.execute("INSERT OR REPLACE INTO audio_assets(key,text,voice,file,duration_ms,sha256,"
                      "created) VALUES(?,?,?,?,?,?,?)",
                      (key, text, voice, f"{key}.m4a", duration_ms, digest, _now()))

    def path_for(self, text: str, voice: str) -> Path:
        return self.folder / f"{self.key(text, voice)}.m4a"

    def approved_count(self, voice: str) -> int:
        with self._db.transaction() as c:
            return c.execute("SELECT COUNT(*) FROM audio_assets WHERE voice=? AND approved_by<>''",
                             (voice,)).fetchone()[0]

    def pending(self, voice: str) -> list[tuple[str, str]]:
        """(key, text) of files nobody has approved yet, oldest first."""
        with self._db.transaction() as c:
            return c.execute("SELECT key, text FROM audio_assets WHERE approved_by='' AND voice=? "
                             "ORDER BY created, rowid", (voice,)).fetchall()

    def approve(self, keys: list[str], by: str) -> int:
        if not by.strip():
            raise ValueError("approval needs the name of the person who listened")
        with self._db.transaction() as c:
            count = 0
            for key in keys:
                count += c.execute("UPDATE audio_assets SET approved_by=?, approved_at=? WHERE key=? "
                                   "AND approved_by=''", (by, _now(), key)).rowcount
                c.execute("INSERT INTO audit_events(at,actor,action,entity,entity_id) "
                          "VALUES(?,?,?,?,?)", (_now(), by, "approve", "audio", key))
        return count

    def make(self, text: str, voice: str) -> AudioClip | None:
        """Create the audio now. None when it cannot be made; the answer then stays text only."""
        if self._speech is None:
            return None
        try:
            key = self.key(text, voice)
            self.folder.mkdir(parents=True, exist_ok=True)
            if not self.exists(key):
                self.add(text, voice, self._speech.synthesize(text, voice, self.path_for(text, voice)))
            self.approve([key], UNHEARD)
        except (Unspeakable, RuntimeError, OSError) as reason:
            log.warning("no live audio: %s", reason)
            return None
        return self.find(text, voice, unheard=True)

    def reject(self, key: str, by: str) -> None:
        with self._db.transaction() as c:
            row = c.execute("SELECT file FROM audio_assets WHERE key=?", (key,)).fetchone()
            if not row:
                return
            c.execute("DELETE FROM audio_assets WHERE key=?", (key,))
            c.execute("INSERT INTO audit_events(at,actor,action,entity,entity_id) VALUES(?,?,?,?,?)",
                      (_now(), by, "reject", "audio", key))
        (self.folder / row[0]).unlink(missing_ok=True)
