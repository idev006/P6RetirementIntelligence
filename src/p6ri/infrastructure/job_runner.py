"""Runs the daily round (scripts/daily_gaps.py) in the background and says how it ended.

The script collects the questions the bot could not answer (text only, no identity), writes the report and prepares the
drafters' batches. It changes no FAQ and sends nothing outside. A round that does not end in `timeout` seconds is stopped.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path


class DailyScript:
    def __init__(self, root: Path, timeout: float = 900.0) -> None:
        self._root, self._timeout = Path(root), timeout

    def start(self, days: int, limit: int, done: Callable[[bool, str], None]) -> None:
        threading.Thread(target=self._run, args=(days, limit, done), daemon=True).start()

    def _run(self, days: int, limit: int, done: Callable[[bool, str], None]) -> None:
        # P6RI_DAILY_ROUND: the script records how it ended itself, so the record is right even if this process is gone
        env = {**os.environ, "PYTHONPATH": str(self._root / "src"), "PYTHONIOENCODING": "utf-8", "P6RI_DAILY_ROUND": "1"}
        try:
            result = subprocess.run([sys.executable, "-X", "utf8", str(self._root / "scripts" / "daily_gaps.py"),
                                     "--days", str(days), "--limit", str(limit)], cwd=self._root, env=env,
                                    capture_output=True, text=True, encoding="utf-8", timeout=self._timeout)
        except subprocess.TimeoutExpired:
            return done(False, f"เกินเวลา {int(self._timeout)} วินาที จึงหยุดรอบนี้")
        except OSError as error:
            return done(False, f"เริ่มงานไม่ได้: {type(error).__name__}")
        lines = [line for line in result.stdout.splitlines() if line.strip()]
        if result.returncode != 0:
            tail = (result.stderr.strip().splitlines() or ["ไม่ทราบสาเหตุ"])[-1]
            return done(False, f"ไม่สำเร็จ: {tail[:200]}")
        done(True, lines[-1] if lines else "เสร็จ")
