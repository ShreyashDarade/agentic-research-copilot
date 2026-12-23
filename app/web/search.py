"""Search the web with the search tool that each provider's models have built in."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any

import httpx
from cashews import cache
from langchain_core.language_models import BaseChatModel

from app.llm.providers import ProviderName
from app.schemas.runs import Focus, Recency, RunOptions

_MAX_AGE = {
    Recency.day: timedelta(days=1),
    Recency.week: timedelta(weeks=1),
    Recency.month: timedelta(days=31),
    Recency.year: timedelta(days=365),
}
_PREFERRED_SOURCES = {
    Focus.web: "Prefer primary sources such as official documentation, standards and papers.",
    Focus.academic: "Use scholarly sources: peer-reviewed papers, preprints and university sites.",
    Focus.news: "Use reporting from established news organisations and official statements.",
}


@dataclass(frozen=True)
class SearchResult:
    summary: str
    title_by_url: dict[str, str]


async def search_web(
    chat_model: BaseChatModel, provider: ProviderName, query: str, options: RunOptions
) -> SearchResult:
    # Searches cost money, so the same search is reused for a few hours.
    filters = options.model_dump_json(exclude={"depth", "review_plan", "search_web"})
    key = f"search:{sha256(f'{provider}|{query}|{filters}'.encode()).hexdigest()}"
    result: SearchResult | None = await cache.get(key)
    if result is None:
        result = await _search_web(chat_model, provider, query, options)
        if result.title_by_url:
            await cache.set(key, result, expire="6h")
    return result


async def _search_web(
    chat_model: BaseChatModel, provider: ProviderName, query: str, options: RunOptions
) -> SearchResult:
    searching_model = chat_model.bind_tools([_search_tool(provider, options)])
    message = await searching_model.ainvoke(
        f"Search the web for: {query}\n\nSummarise the findings in a few sentences and cite 3 to "
        f"5 different pages. {_describe_limits(options)}"
    )
    # LangChain gives citations the same shape for every provider.
    title_by_url: dict[str, str] = {}
    for block in message.content_blocks:
        if block["type"] != "text":
            continue
        for annotation in block.get("annotations", []):
            if annotation["type"] == "citation" and annotation.get("url"):
                url = _without_tracking(annotation["url"])
                # Not every provider can filter by site, so the result is always checked here.
                if is_allowed_domain(url, options):
                    title_by_url.setdefault(url, annotation.get("title") or url)
    return SearchResult(summary=message.text, title_by_url=title_by_url)


def is_allowed_domain(url: str, options: RunOptions) -> bool:
    host = httpx.URL(url).host.lower()

    def matches(domain: str) -> bool:
        return host == domain or host.endswith(f".{domain}")

    if any(matches(domain) for domain in options.blocked_domains):
        return False
    return not options.allowed_domains or any(map(matches, options.allowed_domains))


def _search_tool(provider: ProviderName, options: RunOptions) -> dict[str, Any]:
    location = {"type": "approximate", "country": options.country} if options.country else None
    if provider is ProviderName.google:
        return {"google_search": {}}
    if provider is ProviderName.openai:
        tool: dict[str, Any] = {"type": "web_search"}
        if options.allowed_domains:
            tool["filters"] = {"allowed_domains": options.allowed_domains}
    else:
        tool = {"type": "web_search_20250305", "name": "web_search", "max_uses": 2}
        # Anthropic accepts either list, not both.
        if options.allowed_domains:
            tool["allowed_domains"] = options.allowed_domains
        elif options.blocked_domains:
            tool["blocked_domains"] = options.blocked_domains
    if location:
        tool["user_location"] = location
    return tool


def _describe_limits(options: RunOptions) -> str:
    limits = [_PREFERRED_SOURCES[options.focus]]
    if options.recency:
        oldest = (datetime.now(UTC) - _MAX_AGE[options.recency]).date()
        limits.append(f"Use only pages published or updated on or after {oldest}.")
    if options.allowed_domains:
        limits.append(f"Use only these sites: {', '.join(options.allowed_domains)}.")
    if options.blocked_domains:
        limits.append(f"Never use these sites: {', '.join(options.blocked_domains)}.")
    if options.country:
        limits.append(f"Prefer results relevant to the country {options.country}.")
    return " ".join(limits)


def _without_tracking(url: str) -> str:
    # OpenAI adds utm_source to cited links. Fragments point into the same page.
    return str(httpx.URL(url).copy_remove_param("utm_source").copy_with(fragment=None))
