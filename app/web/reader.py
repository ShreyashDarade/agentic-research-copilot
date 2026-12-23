"""Read pages with the best method for the run's provider."""

from langchain_core.language_models import BaseChatModel

from app.core.config import Settings
from app.llm.providers import ProviderName
from app.web.claude_fetcher import fetch_pages_with_claude
from app.web.documents import CollectedSources
from app.web.page_fetcher import fetch_pages


async def read_pages(
    chat_model: BaseChatModel, provider: ProviderName, urls: list[str], settings: Settings
) -> CollectedSources:
    if provider is ProviderName.anthropic:
        return await fetch_pages_with_claude(chat_model, urls)
    return await fetch_pages(urls, settings)
