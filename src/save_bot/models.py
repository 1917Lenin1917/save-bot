from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ParsedInput:
    original: str
    title: str
    url: str | None = None
    type_label: str | None = None
    priority_label: str = "medium"
    source_label: str | None = None
    source_episode: int | None = None
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Enrichment:
    suggested_title: str | None = None
    type_label: str | None = None
    confidence: str | None = None
    evidence_urls: list[str] = field(default_factory=list)
    failure: str | None = None

    @property
    def is_high_confidence(self) -> bool:
        return (self.confidence or "").casefold() == "high"


@dataclass(frozen=True)
class SaveRecord:
    title: str
    status_label: str = "inbox"
    priority_label: str = "medium"
    type_label: str | None = None
    source_label: str | None = None
    episode: int | None = None


@dataclass(frozen=True)
class SaveResult:
    row_id: str
    record: SaveRecord
    enrichment: Enrichment | None = None
    fallback_document: bool = False
