"""Use several free speech services in turn, so that each one stays inside its free monthly allowance.

For every text the service with the largest share of its limit still unused is tried first. A service that has
reached its limit, or whose call fails, is skipped and the next one is tried. When none can speak, QuotaReached
is raised and the job stops: it never goes on to anything that would be billed.
The sound made for a text is kept by the audio catalog, so the same text is not made (or counted) twice.
"""

from __future__ import annotations

from pathlib import Path

from p6ri.adapters.speech_common import QuotaReached


class RotatingSpeech:
    def __init__(self, engines: list, failures: tuple[type[Exception], ...] = (OSError,)) -> None:
        self._engines, self._failures = list(engines), failures
        self.log: list[tuple[str, str]] = []  # (service, outcome) of every attempt, for the job's report

    def _order(self) -> list:
        return sorted(self._engines, key=lambda e: e.usage.left() / max(e.usage.limit, 1), reverse=True)

    def synthesize(self, text: str, target: Path) -> int:
        for engine in self._order():
            try:
                milliseconds = engine.synthesize(text, target)
            except QuotaReached:
                self.log.append((engine.name, "limit reached"))
            except self._failures as error:
                self.log.append((engine.name, f"failed: {type(error).__name__}"))
            else:
                self.log.append((engine.name, "ok"))
                return milliseconds
        raise QuotaReached("every service has reached its free limit or failed; nothing was sent to a paid tier")
