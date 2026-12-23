"""Turn evidence and lists into prompt text."""

from collections.abc import Iterable

from research_copilot.agents.workflow.state import Evidence


def format_evidence(evidence: Iterable[Evidence]) -> str:
    return "\n\n".join(
        f"[{item['evidence_id']}] {item['source_title']}\n{item['text']}" for item in evidence
    )


def format_list(items: Iterable[str]) -> str:
    return "\n".join(f"- {item}" for item in items)
