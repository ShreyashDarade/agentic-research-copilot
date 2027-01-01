"""Download a page safely: public addresses only, with size, type and time limits."""

import asyncio
from hashlib import sha256

import httpx
import structlog
from cashews import cache
from httpx_secure import httpx_ssrf_protection

from app.core.config import Settings
from app.web.documents import CollectedSources, SourceDocument
from app.web.extraction import NoReadableTextError, extract_document

logger = structlog.get_logger(__name__)

_READABLE_TYPES = {"text/html", "application/xhtml+xml", "text/plain", "application/pdf"}


class PageRejectedError(Exception):
    """The response is too large or is not a readable type."""


async def fetch_pages(urls: list[str], settings: Settings) -> CollectedSources:
    """Read every URL. Pages that cannot be read are reported, never replaced."""
    client = httpx_ssrf_protection(
        httpx.AsyncClient(
            trust_env=False,
            follow_redirects=True,
            max_redirects=5,
            timeout=settings.page_fetch_timeout_seconds,
            headers={"User-Agent": "Mozilla/5.0 (compatible; ResearchCopilot/0.2)"},
        ),
        custom_validator=lambda _host, _ip, port: port in (80, 443),
    )
    async with client:
        results = await asyncio.gather(*(_fetch_page(client, url, settings) for url in urls))
    return CollectedSources(
        documents=[document for document in results if document is not None],
        skipped_urls=[url for url, document in zip(urls, results, strict=True) if document is None],
    )


async def _fetch_page(
    client: httpx.AsyncClient, url: str, settings: Settings
) -> SourceDocument | None:
    key = f"page:{sha256(url.encode()).hexdigest()}"
    document: SourceDocument | None = await cache.get(key)
    if document is None:
        document = await _download_page(client, url, settings)
        if document is not None:
            await cache.set(key, document, expire="6h")
    return document


async def _download_page(
    client: httpx.AsyncClient, url: str, settings: Settings
) -> SourceDocument | None:
    try:
        async with asyncio.timeout(settings.page_fetch_timeout_seconds * 2):
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";")[0].lower()
                if content_type not in _READABLE_TYPES:
                    raise PageRejectedError(f"unsupported content type {content_type!r}")
                content = bytearray()
                async for chunk in response.aiter_bytes():
                    content += chunk
                    if len(content) > settings.page_fetch_max_bytes:
                        raise PageRejectedError("page is too large")
            return await asyncio.to_thread(
                extract_document, bytes(content), content_type=content_type, url=str(response.url)
            )
    # Pages come from the open web: any malformed one must be skipped, not fail the run.
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError) as error:
        reason = type(error).__name__
    except (PageRejectedError, NoReadableTextError) as error:
        reason = str(error)
    except Exception as error:
        logger.exception("page_extraction_failed", url=url)
        reason = type(error).__name__
    logger.warning("page_skipped", url=url, reason=reason)
    return None
 