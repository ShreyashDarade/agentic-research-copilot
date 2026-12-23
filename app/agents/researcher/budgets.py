"""How much work each depth level allows. One run's agents share its budget."""

from dataclasses import dataclass

from app.schemas.runs import ResearchDepth


@dataclass(frozen=True)
class ResearchBudget:
    questions: int
    searches: int
    pages: int
    claims: int
    timeout_seconds: float


BUDGETS = {
    ResearchDepth.quick: ResearchBudget(
        questions=2, searches=4, pages=4, claims=8, timeout_seconds=120
    ),
    ResearchDepth.standard: ResearchBudget(
        questions=4, searches=10, pages=8, claims=12, timeout_seconds=240
    ),
    ResearchDepth.deep: ResearchBudget(
        questions=6, searches=24, pages=20, claims=20, timeout_seconds=600
    ),
}
