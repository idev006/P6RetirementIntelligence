"""Load the local, unreviewed POC data file built by scripts/build_poc_faq.py."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from p6ri.domain.faq import (PREVIEW_STATUS, Condition, Evidence, FaqVersion, SearchEntry,
                             Topic)


class PocFileRepository:
    def __init__(self, path: Path) -> None:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self._entries: list[SearchEntry] = []
        self._faqs: dict[str, FaqVersion] = {}
        for item in data["entries"]:
            evidence = Evidence(data["document"], item["locator"], item["quote"], verified=False)
            self._faqs[item["faq_id"]] = FaqVersion(
                faq_id=item["faq_id"], version=1, answer=item["answer"], evidence=(evidence,),
                status=PREVIEW_STATUS, effective_from=date.min, effective_to=None,
                conditions=tuple(
                    Condition(c["field"], tuple(c["allowed"]), c["question"])
                    for c in item.get("conditions", [])),
                content_hash=item["content_hash"])
            self._entries.append(SearchEntry(
                item["faq_id"], item["question"], tuple(item["aliases"]),
                item.get("topic", ""), item.get("aspect", "")))
        self._topics = [Topic(t["id"], t["label"], tuple(t["keywords"]))
                        for t in data.get("topics", [])]

    def topics(self) -> list[Topic]:
        return list(self._topics)

    def related(self, faq_id: str) -> list[str]:
        return []

    def get_current(self, faq_id: str) -> FaqVersion | None:
        return self._faqs.get(faq_id)

    def entries(self) -> list[SearchEntry]:
        return list(self._entries)
