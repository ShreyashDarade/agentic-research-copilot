"""Prometheus metrics about research runs. The API adds its own request metrics."""

from prometheus_client import Counter, Gauge, Histogram

RUN_OUTCOMES = Counter(
    "research_run_outcomes_total", "Times a run stopped, by the status it reached", ["status"]
)
RUN_WORK_SECONDS = Histogram(
    "research_run_work_seconds",
    "Time a worker spent on a run before it paused or ended",
    buckets=(5, 15, 30, 60, 120, 180, 300, 600, 900),
)
LLM_TOKENS = Counter("research_llm_tokens_total", "Tokens used by models", ["direction"])
QUEUED_JOBS = Gauge("research_queued_jobs", "Jobs waiting for a worker")
OLDEST_QUEUED_JOB_SECONDS = Gauge(
    "research_oldest_queued_job_seconds", "How long the oldest waiting job has waited"
)
DEPENDENCY_UP = Gauge("research_dependency_up", "1 when the dependency answers", ["name"])
