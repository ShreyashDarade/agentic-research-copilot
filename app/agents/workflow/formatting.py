"""Turn evidence and lists into prompt text."""

from collections.abc import Iterable

from app.agents.workflow.state import Evidence


def format_evidence(evidence: Iterable[Evidence]) -> str:
    return "\n\n".join(
        f"[{item['evidence_id']}] {item['source_title']}\n{item['text']}" for item in evidence
    )


def format_list(items: Iterable[str]) -> str:
    return "\n".join(f"- {item}" for item in items)


def format_references(evidence: Iterable[Evidence]) -> str:
    """List each source once, with the IDs of its passages."""
    evidence_ids_by_source: dict[tuple[str, str], list[str]] = {}
    for item in evidence:
        source = (item["source_title"], item["source_url"])
        evidence_ids_by_source.setdefault(source, []).append(item["evidence_id"])
    return format_list(
        f"{title}: {f'<{url}>' if url.startswith('http') else 'uploaded file'} "
        f"[{', '.join(evidence_ids)}]"
        for (title, url), evidence_ids in evidence_ids_by_source.items()
    )
 