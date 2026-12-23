"""Read pages with the best method for the run's provider."""

from langchain_core.language_models import BaseChatModel

from research_copilot.core.config import Settings
from research_copilot.llm.providers import ProviderName
from research_copilot.web.claude_fetcher import fetch_pages_with_claude
from research_copilot.web.documents import CollectedSources
from research_copilot.web.page_fetcher import fetch_pages


async def read_pages(
    chat_model: BaseChatModel, provider: ProviderName, urls: list[str], settings: Settings
) -> CollectedSources:
    if provider is ProviderName.anthropic:
        return await fetch_pages_with_claude(chat_model, urls)
    return await fetch_pages(urls, settings)
