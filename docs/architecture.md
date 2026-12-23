# Architecture

Audience: engineers who maintain or extend Research Copilot.

## Requirements

**Functional:** connect an LLM provider by API key and choose a model; research a topic from given URLs or a web search; verify every claim against its evidence; pause for human approval; list, retry, delete and download runs.

**Non-functional (assumed targets for one team):**

| Target | Value |
| --- | --- |
| Users | 100 a day, 5 runs each |
| API response | Under 300 ms, except calls that ask a provider for its models |
| Run duration | Under 3 minutes |
| Availability | 99.5%, about 44 hours of downtime a year |
| Data loss after a worker crash | None beyond the step in progress |

## Capacity estimate

- **Runs:** 100 × 5 = 500 a day. If 20% arrive in the busiest hour, that is 100 runs an hour.
- **Workers:** a run takes about 1 minute, so the peak needs 100 ÷ 60 ≈ 2 runs at once. One worker with `WORKER_CONCURRENCY=2` just covers it. Run two for headroom and redundancy.
- **PostgreSQL:** about 200 KB a run including checkpoints, so 500 × 365 × 200 KB ≈ 37 GB a year.
- **Qdrant:** about 100 passages a run at 4 KB each, so 500 × 365 × 400 KB ≈ 73 GB a year. Deleting old runs frees this space.
- **Dashboard polling:** 20 open run pages polling every 2 seconds is 10 requests a second.

The LLM provider's rate limit is reached long before any of these.

## Architecture

```mermaid
flowchart LR
    Browser --> API[API and dashboard]
    API -->|run and job in one transaction| PG[(PostgreSQL)]
    PG -->|job queue| Worker
    Worker -->|checkpoints and results| PG
    Worker --> Qdrant[(Qdrant)]
    Worker --> LLM[LLM provider and its web tools]
    Worker -->|OpenAI and Google runs| Web[Public web pages]
    API -->|list models| LLM
```

```mermaid
flowchart LR
    plan_questions --> collect_sources --> retrieve_evidence --> extract_claims
    extract_claims --> verify_claims --> write_report --> request_approval
    request_approval -->|approved| Final[Final report]
    request_approval -->|rejected| Rejected
```

### How sources are found

When a run has source URLs, `collect_sources` reads exactly those pages. Otherwise it starts a LangChain deep agent:

```mermaid
flowchart TD
    Lead[Lead agent with a to-do list] -->|one task per question, in parallel| R1[Researcher]
    Lead --> R2[Researcher]
    Lead -->|follow-up task for a gap| R3[Researcher]
    R1 & R2 & R3 --> Tools[search_web and read_page]
    Tools -->|pages actually read| Sources[Saved sources]
```

- Only pages that a researcher read become sources. What the agents write is never used as evidence.
- All agents of a run share one budget of searches and pages. Model calls and total time are limited too. The limits are enforced in code, so a prompt or a web page cannot change them.
- `read_page` accepts only URLs that `search_web` returned, so text in a page cannot send an agent elsewhere.
- The agent does not save its own checkpoints. After a crash this step starts again, and every completed step before it is kept.

Every page that was read contributes at least its best passage to the evidence. Without this rule, long pages crowd out short ones and a comparison can lose one side.

## Decisions and trade-offs

| Decision | Why | Cost |
| --- | --- | --- |
| Procrastinate queue in PostgreSQL | No extra broker. The run and its job commit together, so neither can exist alone | PostgreSQL carries the queue load |
| Deep agent for finding sources only | It follows up on gaps that one round of searches misses | More model calls, and results vary between runs |
| Fixed LangGraph steps for everything else | Verification and approval can never be skipped | Less flexible for open-ended tasks |
| `interrupt()` with a PostgreSQL checkpointer | Approval can come days later, after restarts | LangGraph owns its checkpoint tables |
| Provider web tools | Current results with no search service to run | Quality depends on the provider |
| Local embeddings | Free, and the same for every LLM provider | The worker needs about 1 GB of memory |
| Liquibase 5 | Checksums, rollbacks and plain SQL | Needs Java or Docker. Its FSL licence allows this use but is not OSI open source |
| `qdrant-client` 1.15 | `langchain-qdrant` 1.2 requires it | The Qdrant server is pinned to 1.15 |

## Security

- Provider API keys are encrypted with Fernet. API responses contain only the last four characters.
- The page fetcher connects only to public addresses on ports 80 and 443, checks every redirect, and limits size, type and time.
- Web text is marked as untrusted in prompts, and report HTML is sanitised before display.
- Browser requests that come from another site cannot change data.

## Failure handling

| Failure | Result |
| --- | --- |
| Worker crashes | Another worker requeues the job within about 90 seconds and continues from the last completed step |
| Provider rate limit or network error | The provider's client retries up to 3 times, then the run fails with the reason and can be retried |
| Model output does not match the schema | The step runs again, up to 3 attempts |
| A page cannot be read | It is listed as skipped. The run fails only when no page can be read |
| PostgreSQL or Qdrant is down | `/health/ready` returns 503 |

## Scaling path

1. Add workers: `docker compose up --scale worker=3`. The queue gives each run to exactly one worker.
2. Add API instances behind a load balancer. First move the rate limiter from memory to shared storage, because each instance currently counts on its own.
3. Move PostgreSQL to a managed service with a standby, then add read replicas for the run list.
4. Cluster Qdrant. Passages are already indexed by run, so they shard by run ID.

A cache is not needed yet: run pages are single-row lookups by primary key.

## Monitoring

| Signal | Source | Suggested alert |
| --- | --- | --- |
| API errors and latency | `/metrics` | 5xx rate above 1% for 5 minutes |
| Dependencies | `/health/ready` | 503 for 2 minutes |
| Worker alive | `worker` in `/health/ready` | `false` for 2 minutes |
| Failed runs | `research_run_failed` log event | More than 10% of runs in an hour |

## Deployment

Apply migrations first, then roll out the worker and API images. Changesets must stay compatible with the previous release, so rolling back means starting the previous image. Back up PostgreSQL daily: it holds everything except passages, which matter only while a run is being processed.

## Design score: 8 out of 10

Six of the eight checks in the design framework pass: requirements, estimates, database scaling, asynchronous work, monitoring and deployment. The cache check does not apply yet. One gap remains:

- **Redundancy.** The Compose setup runs one PostgreSQL, one Qdrant and one API instance. Steps 2 to 4 of the scaling path fix that.
