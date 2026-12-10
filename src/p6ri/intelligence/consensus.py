"""Answer only when two independent choosers agree; otherwise ask the user."""

from __future__ import annotations

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

from p6ri.application.ports import Chooser
from p6ri.domain.messages import NONE, UNCLEAR, Candidate


class ConsensusChooser:
    def __init__(self, first: Chooser, second: Chooser, parallel: bool = True) -> None:
        self.members = (first, second)
        self._parallel = parallel  # False where the host allows no threads: slower, same answer

    def choose(self, question: str, candidates: Sequence[Candidate]) -> str | tuple[str, ...] | None:
        def ask(member: Chooser):
            return member.choose(question, candidates)

        if self._parallel:
            with ThreadPoolExecutor(max_workers=2) as pool:  # parallel: reply time matters
                first, second = pool.map(ask, self.members)
        else:
            first, second = map(ask, self.members)
        if first == second:
            return first  # includes both unavailable (None): the pipeline falls back
        # They differ, or one is unavailable: never answer, offer what was proposed.
        proposed = tuple(c for c in (first, second) if c not in (None, NONE, UNCLEAR))
        return proposed or UNCLEAR
