# Architecture

Audience: engineers who maintain or extend Research Copilot.

## Requirements

**Functional:** connect an LLM provider by API key and choose a model; research a topic from files, URLs or a filtered web search; let a person edit the plan; verify every claim against its evidence; pause for approval or changes; answer follow-up questions; list, cancel, retry, delete, download and share runs.

**Non-functional (assumed targets for one team):**

| Target | Value |
| --- | --- |
| Users | 100 a day, 5 runs each |
| API response | Under 300 ms, except calls that ask a provider for its models |
| Run duration | Under 3 minutes |
| Availability | 99.9% on Kubernetes, about 9 hours of downtime a year |
| Data loss when one machine fails | None: every commit is on two machines |
| Data loss when the whole cluster is lost | Up to 24 hours, from the daily backup |

## Capacity estimate

- **Runs:** 100 × 5 = 500 a day. If 20% arrive in the busiest hour, that is 100 runs an hour.
- **Workers:** a run takes about 1 minute, so the peak needs 100 ÷ 60 ≈ 2 runs at once. One worker with `WORKER_CONCURRENCY=2` just covers it, so two workers cover it even when one fails.
- **PostgreSQL:** about 200 KB a run including checkpoints, so 500 × 365 × 200 KB ≈ 37 GB a year.
- **Qdrant:** about 100 passages a run at 4 KB each, so 500 × 365 × 400 KB ≈ 73 GB a year. Deleting old runs frees this space.
- **Dashboard polling:** 20 open run pages polling every 2 seconds is 10 requests a second.

The LLM provider's rate limit is reached long before any of these.

## Architecture

```mermaid
flowchart LR
    Browser --> LB[Load balancer]
    LB --> API1[API]
    LB --> API2[API]
    API1 & API2 -->|run and job in one transaction| PG[(PostgreSQL: 1 primary, 2 standbys)]
    API1 & API2 --> Cache[(Cache)]
    PG -->|job queue| W1[Worker]
    PG -->|job queue| W2[Worker]
    W1 & W2 -->|checkpoints and results| PG
    W1 & W2 --> Qdrant[(Qdrant: 3 nodes, 2 copies)]
    W1 & W2 --> LLM[LLM provider and its web tools]
    W1 & W2 --> Cache
    Prometheus -->|scrapes| API1 & API2 & W1 & W2
    Prometheus --> Alertmanager --> Chat[Slack, Discord or Status page]
```

Docker Compose runs the same parts on one machine, with single copies of PostgreSQL and Qdrant.

```mermaid
flowchart LR
    plan_questions --> review_plan --> collect_sources --> retrieve_evidence --> extract_claims
    extract_claims --> verify_claims --> write_report --> review_report
    review_report -->|changes requested| retrieve_evidence
    review_report -->|approved| Final[Final report]
    review_report -->|rejected| Rejected
```

### How sources are found

When a run has files or source URLs, `collect_sources` reads exactly those. Without any, or when the run also asks for a web search, it starts a LangChain deep agent:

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
- Site filters are always checked in code, because not every provider can filter searches.
- The agent does not save its own checkpoints. After a crash this step starts again, and every completed step before it is kept.

Every page that was read contributes at least its best passage to the evidence. Without this rule, long pages crowd out short ones and a comparison can lose one side.

## Decisions and trade-offs

| Decision | Why | Cost |
| --- | --- | --- |
| Procrastinate queue in PostgreSQL | No extra broker. The run and its job commit together, so neither can exist alone | PostgreSQL carries the queue load |
| Deep agent for finding sources only | It follows up on gaps that one round of searches misses | More model calls, and results vary between runs |
| Fixed LangGraph steps for everything else | Verification and approval can never be skipped | Less flexible for open-ended tasks |
| `interrupt()` with a PostgreSQL checkpointer | Approval can come days later, after restarts | LangGraph owns its checkpoint tables |
| Valkey for cache and rate limits | Open source, speaks the Redis protocol. The app works without it | Rate limits count per API copy while it is down |
| CloudNativePG | Automatic failover with no lost commits, and free | Needs Kubernetes |
| Provider web tools | Current results with no search service to run | Quality depends on the provider |
| Local embeddings | Free, and the same for every LLM provider | The worker needs about 1 GB of memory |
| Liquibase 5 | Checksums, rollbacks and plain SQL | Needs Java or Docker. Its FSL licence allows this use but is not OSI open source |
| `qdrant-client` 1.15 | `langchain-qdrant` 1.2 requires it | The Qdrant server is pinned to 1.15 |

## Security

- Provider API keys are encrypted with Fernet. API responses contain only the last four characters.
- The page fetcher connects only to public addresses on ports 80 and 443, checks every redirect, and limits size, type and time.
- Web text is marked as untrusted in prompts, and report HTML is sanitised before display.
- Browser requests that come from another site cannot change data.

## Caching

| Cached | For | Why |
| --- | --- | --- |
| A key's model list | 10 minutes | The provider takes about a second to answer |
| Web searches and fetched pages | 6 hours | Similar runs and retries repeat them, and searches cost money |
| Shared reports | 10 minutes, removed when sharing stops | Public pages can get the most readers |

Everything in the cache can be fetched again. Entries are signed, so nothing else can put data into the app through the cache.

## Failure handling

CI causes every failure marked "tested" on each pull request. See `deploy/tests`.

| Failure | Result | |
| --- | --- | --- |
| An API copy crashes | The load balancer uses the other one. No request fails | tested |
| A worker crashes | Another worker continues the run from its last saved step within about 90 seconds | tested |
| The cache is down | The app runs, with fewer cached results | tested |
| A Qdrant node crashes | The other nodes answer with the same passages | tested |
| A machine with the primary PostgreSQL dies | A standby takes over. No saved data is lost | tested |
| A release does not start | The old version keeps serving, and Helm rolls back | tested |
| Provider rate limit or network error | The provider's client retries up to 3 times, then the run fails with the reason and can be retried | |
| Model output does not match the schema | The step runs again, up to 3 attempts | |
| A page cannot be read | It is listed as skipped. The run fails only when nothing can be read | |

## Scaling path

1. **API:** Kubernetes adds copies when CPU use passes 70%, up to 6.
2. **Workers:** raise `worker.replicas` when the `RunsWaitTooLong` alert fires. The queue gives each run to exactly one worker.
3. **PostgreSQL:** move to larger machines first. Then send the run list to the standbys, which already exist. Splitting the database by run ID comes last.
4. **Qdrant:** add nodes. Passages are indexed by run.

## Monitoring

Prometheus collects request, run, token and queue metrics. The rules are in `deploy/helm/research-copilot/files/alerts.yml`:

| Alert | Fires when |
| --- | --- |
| `ApiDown`, `WorkersDown` | No copy has answered for 30 seconds |
| `ApiCopyMissing`, `WorkerCopyMissing` | Fewer than two copies have answered for a minute |
| `DependencyDown` | PostgreSQL, Qdrant or the cache cannot be reached for a minute |
| `ApiErrors` | More than 1% of requests fail for 5 minutes |
| `ApiSlow` | 5% of requests take over 2 seconds for 10 minutes |
| `RunsWaitTooLong` | A job has waited over 5 minutes |
| `RunsFailing` | More than 10% of runs fail in an hour |

Logs are JSON on standard output. LangSmith can trace every model call.

## Deployment

Helm applies the migrations, then replaces one copy at a time. A copy receives requests only once it is ready, and a release that does not become ready is rolled back. Migrations must stay compatible with the previous version, because both run side by side during a release.

A job backs up PostgreSQL every night, checks that the file can be read, and keeps 14 days. The backups are on a volume in the same cluster: copy them elsewhere to survive the loss of the whole site.

## Design score

SCORE_PLACEHOLDER
