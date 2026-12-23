"""Search the web with the search tool that each provider's models have built in."""

from dataclasses import dataclass

import httpx
from langchain_core.language_models import BaseChatModel

from research_copilot.llm.providers import ProviderName

_SEARCH_TOOLS: dict[ProviderName, dict[str, object]] = {
    ProviderName.anthropic: {
        "type": "web_search_20250305",
        "name": "web_search",
        "max_uses": 2,
    },
    ProviderName.openai: {"type": "web_search"},
    ProviderName.google: {"google_search": {}},
}


@dataclass(frozen=True)
class SearchResult:
    summary: str
    title_by_url: dict[str, str]


async def search_web(chat_model: BaseChatModel, provider: ProviderName, query: str) -> SearchResult:
    searching_model = chat_model.bind_tools([_SEARCH_TOOLS[provider]])
    message = await searching_model.ainvoke(
        f"Search the web for: {query}\n\nSummarise the findings in a few sentences and cite 3 to "
        "5 different pages. Prefer primary sources such as official documentation and papers."
    )
    # LangChain gives citations the same shape for every provider.
    title_by_url: dict[str, str] = {}
    for block in message.content_blocks:
        if block["type"] != "text":
            continue
        for annotation in block.get("annotations", []):
            if annotation["type"] == "citation" and annotation.get("url"):
                url = _without_tracking(annotation["url"])
                title_by_url.setdefault(url, annotation.get("title") or url)
    return SearchResult(summary=message.text, title_by_url=title_by_url)


def _without_tracking(url: str) -> str:
    # OpenAI adds utm_source to cited links. Fragments point into the same page.
    return str(httpx.URL(url).copy_remove_param("utm_source").copy_with(fragment=None))
