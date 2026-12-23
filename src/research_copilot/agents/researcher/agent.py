"""A LangChain deep agent that finds the sources for a run.

A lead agent plans the work and gives each question to a researcher subagent. It then looks for
gaps in what they report and sends follow-up tasks. Only pages that a researcher actually read
become sources; what the agents write is never used as evidence.
"""

import asyncio
from typing import Any

import structlog
from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    SubAgent,
    create_deep_agent,
    register_harness_profile,
)
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    TodoListMiddleware,
)

from research_copilot.agents.researcher.prompts import LEAD_PROMPT, RESEARCHER_PROMPT
from research_copilot.agents.researcher.tools import ResearchSession
from research_copilot.core.config import Settings
from research_copilot.llm.providers import PROVIDERS
from research_copilot.web.documents import CollectedSources

logger = structlog.get_logger(__name__)

_FILE_TOOLS_NOT_NEEDED = frozenset(
    {"ls", "write_file", "edit_file", "delete", "glob", "grep", "execute"}
)

for _provider in PROVIDERS.values():
    register_harness_profile(
        _provider.langchain_name,
        HarnessProfile(
            excluded_tools=_FILE_TOOLS_NOT_NEEDED,
            general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
        ),
    )


async def research_sources(
    session: ResearchSession,
    settings: Settings,
    *,
    topic: str,
    questions: list[str],
    constraints: str | None,
) -> CollectedSources:
    researcher_limits: list[AgentMiddleware[Any, Any, Any]] = [
        ModelCallLimitMiddleware(run_limit=8)
    ]
    lead_middleware: list[AgentMiddleware[Any, Any, Any]] = [
        TodoListMiddleware(),
        ModelCallLimitMiddleware(run_limit=10),
    ]
    researcher: SubAgent = {
        "name": "question-researcher",
        "description": "Searches the web and reads pages to answer one research question.",
        "system_prompt": RESEARCHER_PROMPT,
        "tools": session.create_tools(),
        "middleware": researcher_limits,
    }
    lead_agent = create_deep_agent(
        model=session.chat_model,
        system_prompt=LEAD_PROMPT,
        subagents=[researcher],
        middleware=lead_middleware,
        # The workflow saves progress after this step. A crash restarts the step cleanly.
        checkpointer=False,
        name="source-research-lead",
    )
    question_list = "\n".join(f"- {question}" for question in questions)
    task = f"Topic: {topic}\nConstraints: {constraints or 'none'}\n\nQuestions:\n{question_list}"
    try:
        async with asyncio.timeout(settings.source_research_timeout_seconds):
            await lead_agent.ainvoke({"messages": [{"role": "user", "content": task}]})
    except TimeoutError:
        logger.warning("source_research_timed_out", pages_read=len(session.sources.documents))
    return session.sources
