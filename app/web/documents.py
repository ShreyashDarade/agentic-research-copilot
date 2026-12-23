"""A web page or PDF whose text was read successfully."""

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal


@dataclass(frozen=True)
class SourceDocument:
    url: str
    title: str
    text: str
    source_type: Literal["url", "pdf", "file"]

    @property
    def checksum(self) -> str:
        return sha256(self.text.encode()).hexdigest()


@dataclass(frozen=True)
class CollectedSources:
    documents: list[SourceDocument]
    skipped_urls: list[str]

    def __add__(self, other: "CollectedSources") -> "CollectedSources":
        return CollectedSources(
            self.documents + other.documents, self.skipped_urls + other.skipped_urls
        )
