"""A web page or PDF whose text was read successfully."""

from dataclasses import dataclass
from hashlib import sha256
from typing import Literal


@dataclass(frozen=True)
class SourceDocument:
    url: str
    title: str
    text: str
    source_type: Literal["url", "pdf"]

    @property
    def checksum(self) -> str:
        return sha256(self.text.encode()).hexdigest()


@dataclass(frozen=True)
class CollectedSources:
    documents: list[SourceDocument]
    skipped_urls: list[str]
