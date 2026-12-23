"""Read pages with Claude's own web_fetch tool.

Anthropic downloads the pages on its servers, as it does for Claude Code. The basic tool version
is used because it works with every Claude model and returns the full page text.
"""

from base64 import b64decode

import structlog
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage

from research_copilot.web.documents import CollectedSources, SourceDocument
from research_copilot.web.extraction import NoReadableTextError, extract_pdf

logger = structlog.get_logger(__name__)

_MAX_CONTINUATIONS = 5


async def fetch_pages_with_claude(chat_model: BaseChatModel, urls: list[str]) -> CollectedSources:
    fetching_model = chat_model.bind_tools(
        [
            {
                "type": "web_fetch_20250910",
                "name": "web_fetch",
                "max_uses": len(urls),
                "max_content_tokens": 20_000,
            }
        ]
    )
    # Claude may only fetch URLs that appear in the conversation, so they are listed here.
    messages: list[BaseMessage] = [
        HumanMessage(
            "Fetch every one of these pages:\n"
            + "\n".join(urls)
            + "\n\nReply with only the word Done when you have fetched them."
        )
    ]
    documents: dict[str, SourceDocument] = {}
    for _ in range(_MAX_CONTINUATIONS):
        reply = await fetching_model.ainvoke(messages)
        messages.append(reply)
        for document in _read_fetched_pages(reply):
            documents.setdefault(document.url, document)
        # Claude pauses long turns; sending the reply back unchanged continues them.
        if reply.response_metadata.get("stop_reason") != "pause_turn":
            break
    return CollectedSources(
        documents=list(documents.values()),
        skipped_urls=[url for url in urls if url not in documents],
    )


def _read_fetched_pages(message: BaseMessage) -> list[SourceDocument]:
    documents = []
    for block in message.content:
        if not isinstance(block, dict) or block.get("type") != "web_fetch_tool_result":
            continue
        result = block["content"]
        if result["type"] != "web_fetch_result":
            logger.warning("page_skipped", reason=result.get("error_code"))
            continue
        url, page = result["url"], result["content"]
        source = page["source"]
        if source["type"] == "base64":
            try:
                documents.append(extract_pdf(b64decode(source["data"]), url=url))
            except NoReadableTextError as error:
                logger.warning("page_skipped", url=url, reason=str(error))
        elif source["data"].strip():
            title = (page.get("title") or url)[:500]
            documents.append(SourceDocument(url, title, source["data"], "url"))
    return documents
