"""Turn downloaded HTML and PDF bytes into plain text."""

from io import BytesIO
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

import trafilatura
from pypdf import PdfReader

from research_copilot.web.documents import SourceDocument


class NoReadableTextError(Exception):
    """The page has no text to use, for example a scanned PDF or a script-only page."""


def extract_document(content: bytes, *, content_type: str, url: str) -> SourceDocument:
    if content_type == "application/pdf":
        return extract_pdf(content, url=url)
    if content_type == "text/plain":
        return _document(url, url, content.decode("utf-8", errors="replace"), is_pdf=False)
    text = trafilatura.extract(content, url=url, output_format="markdown", include_tables=True)
    metadata = trafilatura.extract_metadata(content, default_url=url)
    return _document(url, (metadata and metadata.title) or url, text or "", is_pdf=False)


def extract_pdf(content: bytes, *, url: str) -> SourceDocument:
    reader = PdfReader(BytesIO(content))
    text = "\n\n".join(page.extract_text() for page in reader.pages)
    file_name = unquote(PurePosixPath(urlsplit(url).path).name)
    title = (reader.metadata and reader.metadata.title) or file_name
    return _document(url, title, text, is_pdf=True)


def _document(url: str, title: str, text: str, *, is_pdf: bool) -> SourceDocument:
    # PostgreSQL text columns cannot hold NUL characters, which some PDFs contain.
    text = text.replace("\0", "").strip()
    if not text:
        raise NoReadableTextError(f"No readable text at {url}")
    # Documentation sites end headings with a pilcrow link.
    title = title.replace("\0", "").rstrip("¶ ").strip()[:500]
    return SourceDocument(url, title or url, text, "pdf" if is_pdf else "url")
