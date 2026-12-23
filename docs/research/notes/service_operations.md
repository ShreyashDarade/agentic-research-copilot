# Service operations: structure, jobs, observability, API, frontend, CI (as of 2026-12-23)

Version numbers marked "PyPI/GitHub/npm API" were queried directly from the registry on 2026-12-23. Snippets marked **[doc]** come from official docs or package sources; snippets marked **[adapted]** are composed from them and have NOT been executed.

## 1. Folder and file naming; recommended layout

### Takeaway
Use a `src/<package>/` packaged uv project organised by feature (domain), with a small fixed vocabulary of role files inside each feature. The role names come from zhanymkanov/fastapi-best-practices; FastAPI's own guide shows a router-oriented layout and does not mandate domains.

### Cited Findings
- zhanymkanov's guide puts domain packages under `src/`, each with `router.py`, `schemas.py`, `models.py`, `service.py`, `dependencies.py`, `constants.py`, `config.py`, `utils.py`, `exceptions.py`; shared `config.py`, `models.py`, `exceptions.py`, `pagination.py`, `database.py` sit at top; cross-domain imports use explicit module aliases — [fastapi-best-practices](https://github.com/zhanymkanov/fastapi-best-practices)
- Same guide, DB naming: lower_snake_case, singular table names, module prefix for related tables, `_at` suffix for datetimes, `_date` for dates — [fastapi-best-practices](https://github.com/zhanymkanov/fastapi-best-practices)
- FastAPI "Bigger Applications" shows `app/{main.py, dependencies.py, routers/, internal/}` with one `APIRouter` per module, and recommends `[tool.fastapi] entrypoint = "app.main:app"` in pyproject — [FastAPI docs](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- `uv init` packaged apps use `src/<name>/`, a `[build-system]` with `uv_build` by default, and `[project.scripts]` entry points — [uv docs](https://docs.astral.sh/uv/concepts/projects/init/)
- src layout prevents accidentally importing the in-development copy and enforces accurate editable installs; cost: the project must be installed to run — [Packaging guide](https://packaging.python.org/en/latest/discussions/src-layout-vs-flat-layout/)

### Inferences
Proposed layout **[adapted]** (package name `research_copilot` is a placeholder; features inferred from the task description, so map to the real code):

```
src/research_copilot/
  main.py                  # create_app(), lifespan, router registration only
  settings.py              # pydantic-settings
  research/                # the feature: a research run
    api_routes.py          # JSON API (/api/v1/research)
    progress_stream.py     # SSE endpoint
    api_schemas.py         # request/response models
    db_models.py           # SQLAlchemy models
    repository.py          # queries
    service.py             # use cases (submit, get, cancel)
    jobs.py                # Procrastinate tasks (thin; call the workflow)
    workflow/              # graph.py, state.py, planning_step.py, retrieval_step.py, synthesis_step.py ...
  knowledge/               # RAG: ingestion.py, chunking.py, embeddings.py, vector_store.py (Qdrant), retrieval.py
  llm/                     # client.py, prompts.py
  dashboard/               # page_routes.py (HTML), markdown_rendering.py, templates/, static/
  platform/                # database.py, job_queue.py, logging.py, telemetry.py, metrics.py,
                           # health_routes.py, auth.py, rate_limit.py
```
- Replace `nodes.py` with one file per step named for what it does; split `routes.py` into `api_routes.py` vs `page_routes.py`; avoid two ambiguous `schemas.py`/`models.py` by naming `api_schemas.py`, `db_models.py`. These longer names deviate from zhanymkanov's `schemas.py`/`models.py`, a deliberate choice given the owner's complaint about vague names.
- `platform` shadows the stdlib module name only if imported as a top-level module; inside a package with absolute imports it is safe, but `infrastructure/` or `shared/` avoids any confusion.
- Only create a role file when it has content; ~1,500 lines does not need all nine roles per domain.

### Gaps
- No official guide prescribes names for LLM-agent step modules; the workflow naming above is judgement.

## 2. Durable background jobs

### Takeaway
**Procrastinate 3.12.0** is the best fit: PostgreSQL-only (no new broker), async, retries, stalled-job recovery, and plain-SQL schema files that an external tool can apply. PgQueuer 2.4.0 is a credible second; DBOS is the option if step-level workflow checkpointing is wanted.

### Cited Findings
Versions (PyPI API, version / upload date / Python):
- procrastinate 3.12.0 / 2026-11-19 / >=3.11, MIT, "Production/Stable" — [PyPI](https://pypi.org/pypi/procrastinate/json)
- pgqueuer 2.4.0 / 2026-12-22 / >=3.11 — [PyPI](https://pypi.org/pypi/pgqueuer/json)
- taskiq 0.13.0 / 2026-09-26 — [PyPI](https://pypi.org/pypi/taskiq/json)
- arq 0.28.0 / 2026-04-16 — [PyPI](https://pypi.org/pypi/arq/json); reported maintenance-only, needs Redis-family broker — [encore.dev](https://encore.dev/articles/celery-alternatives) (secondary)
- celery 5.7.0 / 2026-11-05 — [PyPI](https://pypi.org/pypi/celery/json); dramatiq 2.2.1 / 2026-09-02 — [PyPI](https://pypi.org/pypi/dramatiq/json)
- dbos 3.9.0 / 2026-12-18 — [PyPI](https://pypi.org/pypi/dbos/json); temporalio 1.38.0 / 2026-12-09 — [PyPI](https://pypi.org/pypi/temporalio/json)

Procrastinate:
- Schema: `procrastinate schema --apply`; upgrades are "pure-SQL scripts" runnable by any client; `procrastinate schema --migrations-path` prints their folder; names are `{xx.yy.zz}_{nn}_{pre|post}_description.sql` (pre = before code upgrade, post = after). Alembic revisions also ship (`procrastinate[alembic]`) — [migrations docs](https://procrastinate.readthedocs.io/en/stable/howto/production/migrations.html)
- The 3.12.0 wheel contains `procrastinate/sql/schema.sql` (640 lines, with many `$$`-quoted function bodies, a `DO $$` block) and `sql/migrations/` including five `03.12.00_*` scripts — [wheel on PyPI](https://pypi.org/project/procrastinate/3.12.0/) (inspected locally)
- Retry **[doc]** — [retry docs](https://procrastinate.readthedocs.io/en/stable/howto/advanced/retry.html):
```python
from procrastinate import RetryStrategy
@app.task(retry=RetryStrategy(max_attempts=10, wait=5, retry_exceptions={ConnectionError, IOError}))
def my_task(): ...
```
  also `linear_wait`, `exponential_wait`.
- Stalled jobs (dead worker heartbeat, default 30 s) **[doc]** — [stalled jobs](https://procrastinate.readthedocs.io/en/stable/howto/production/retry_stalled_jobs.html):
```python
@app.periodic(cron="*/10 * * * *")
@app.task(queueing_lock="retry_stalled_jobs", pass_context=True)
async def retry_stalled_jobs(context, timestamp):
    for job in await app.job_manager.get_stalled_jobs():
        await app.job_manager.retry_job(job)
```
- Open/close: `await app.open_async()` / `await app.close_async()` or `async with app.open_async():`; an external pool can be passed — [connection docs](https://procrastinate.readthedocs.io/en/stable/howto/basics/open_connection.html)
- From 3.12.0 source: `run_worker_async` options include `queues`, `concurrency`, `install_signal_handlers`, `shutdown_graceful_timeout`, `update_heartbeat_interval`, `stalled_worker_timeout`; `PsycopgConnector` forwards extra kwargs to `psycopg_pool.AsyncConnectionPool`; `app.check_connection_async()` queries the main Procrastinate table — [wheel](https://pypi.org/project/procrastinate/3.12.0/)
- Windows: tested and works, but no graceful SIGINT/SIGTERM shutdown, no automated Windows tests; "Windows should primarily be used for development purposes only" — [Windows docs](https://procrastinate.readthedocs.io/en/stable/howto/basics/windows.html)
- psycopg async is incompatible with Windows' default ProactorEventLoop; use a SelectorEventLoop — [psycopg docs](https://www.psycopg.org/psycopg3/docs/advanced/async.html)

PgQueuer:
- `pgq sql install` / `pgq sql upgrade` / `pgq sql uninstall` print deterministic, semicolon-terminated SQL without connecting, explicitly suitable for "saving as a migration file" (from 2.4.0 `adapters/cli/sql_cmd.py`) — [PyPI wheel](https://pypi.org/project/pgqueuer/)

Liquibase (relevant because the external migration tool is Liquibase):
- Current Community is 5.0.5 (2026-12-09) — [GitHub](https://github.com/liquibase/liquibase/releases); Docker tags `liquibase/liquibase:5.0.5`, `5.0.5-alpine` — [Docker Hub](https://hub.docker.com/r/liquibase/liquibase/tags)
- **License caveat:** 5.0+ is FSL-1.1-ALv2 (source-available, not OSI open source; each version becomes Apache 2.0 after two years) — [LICENSE](https://raw.githubusercontent.com/liquibase/liquibase/master/LICENSE.txt). The vendor states dev, test and production use is allowed; competing commercial use is not — [Liquibase blog](https://www.liquibase.com/blog/liquibase-community-for-the-future-fsl). Last Apache-2.0 line is 4.33 (tag exists on Docker Hub).
- 5.0 images no longer bundle drivers; add with `lpm add postgresql --global` — [5.0 release notes](https://docs.liquibase.com/community/release-notes/5-0) (via search summary; confirm)

### Inferences
- Comparison for this app: Celery/Dramatiq/ARQ/Taskiq normally add Redis or RabbitMQ (Celery and Dramatiq are not async-native); Temporal needs a separate server; DBOS is Postgres-backed but manages its own system tables and imposes a workflow programming model. Procrastinate adds only tables.
- Liquibase wiring: copy (vendor) `schema.sql` of the pinned version into the changelog rather than referencing site-packages, then add each later `pre`/`post` script as a new changeSet. Use a plain `sqlFile` changeSet with `splitStatements="false"` (and `stripComments="false"`) so `$$` bodies are not split at semicolons. Verify live.
- Keep the Procrastinate version pinned exactly (`procrastinate==3.12.0`) so schema and code cannot drift.
- Tasks should be idempotent: stalled-job retry gives at-least-once execution.
- A long job does not survive mid-way; retry restarts it unless the app checkpoints steps itself.
- **[adapted]** integration (API defers, separate worker process runs):
```python
# platform/job_queue.py
from procrastinate import App, PsycopgConnector
job_queue = App(connector=PsycopgConnector(conninfo=settings.psycopg_dsn),
                import_paths=["research_copilot.research.jobs"])
# psycopg DSN is postgresql://..., not SQLAlchemy's postgresql+asyncpg://

# research/jobs.py
@job_queue.task(name="run_research", queue="research",
                retry=RetryStrategy(max_attempts=3, exponential_wait=5))
async def run_research(run_id: str) -> None: ...

# main.py
@asynccontextmanager
async def lifespan(app: FastAPI):
    async with job_queue.open_async():
        yield

# route: return 202
await run_research.defer_async(run_id=str(run.id))
```
```
procrastinate --app=research_copilot.platform.job_queue.job_queue worker --queues=research --concurrency=4
```
- Windows dev worker: `asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)` where `main()` opens the app and calls `run_worker_async(install_signal_handlers=False)`. Event-loop *policies* are deprecated in Python 3.14, so prefer `loop_factory` (from background knowledge, unverified here). Running the app and worker in Docker sidesteps the issue.

### Gaps
- PgQueuer retry semantics and docs not reviewed in detail. DBOS schema externalisation not checked.
- No official Procrastinate FastAPI guide found.

## 3. Observability and health

### Takeaway
OpenTelemetry SDK 1.46.2 with contrib instrumentations 0.67b2 (still beta-versioned), prometheus-fastapi-instrumentator 8.1.1 for `/metrics`, and separate `/health/live` and `/health/ready`.

### Cited Findings
- PyPI (2026-12-17): `opentelemetry-sdk` and `opentelemetry-exporter-otlp` 1.46.2; `opentelemetry-instrumentation-{fastapi,sqlalchemy,httpx}` 0.67b2 — [PyPI](https://pypi.org/pypi/opentelemetry-sdk/json), [PyPI](https://pypi.org/pypi/opentelemetry-instrumentation-fastapi/json)
- prometheus-fastapi-instrumentator 8.1.1 (2026-12-09), prometheus-client 0.27.0, structlog 26.1.0 — [PyPI](https://pypi.org/pypi/prometheus-fastapi-instrumentator/json)
- Async SQLAlchemy: `SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)` — [OTel SQLAlchemy docs](https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/sqlalchemy/sqlalchemy.html)
- `FastAPIInstrumentor.instrument_app(app, excluded_urls=...)` takes comma-separated patterns — [OTel FastAPI docs](https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/fastapi/fastapi.html)
- OTLP/HTTP exporter **[doc]**: `TracerProvider(resource=Resource.create({SERVICE_NAME: ...}))`, `add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:4318/v1/traces")))`, `trace.set_tracer_provider(...)`; gRPC uses port 4317 — [OTel Python exporters](https://opentelemetry.io/docs/languages/python/exporters/)
- Instrumentator **[doc]**: `Instrumentator().instrument(app).expose(app)` (default endpoint `/metrics`) — [PyPI](https://pypi.org/project/prometheus-fastapi-instrumentator/)
- Liveness failure restarts the container; readiness failure only removes it from traffic. Liveness should be cheap and used cautiously to avoid cascading restarts; readiness is where dependency/startup checks belong — [Kubernetes probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/)

### Inferences
**[adapted]**
```python
FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")
SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)
HTTPXClientInstrumentor().instrument()
Instrumentator(excluded_handlers=["/metrics", "/health/.*"]).instrument(app).expose(app, include_in_schema=False)

@router.get("/health/live")
async def live(): return {"status": "ok"}          # no dependencies

@router.get("/health/ready")
async def ready():   # SELECT 1, qdrant get_collections(), job_queue.check_connection_async(); short timeouts; 503 on failure
    ...
```
- Make OTLP export opt-in (enabled only when an endpoint env var is set) so local runs need no collector. Add trace/span ids to structlog with a processor. The worker process needs its own telemetry initialisation; its custom job metrics are not exposed by the API's `/metrics`.

## 4. Auth, rate limiting, SSE

### Takeaway
SSE is built into FastAPI (>=0.135.0), so `sse-starlette` is unnecessary. API-key auth needs only `APIKeyHeader`; rate limiting can use slowapi or `limits` directly.

### Cited Findings
- FastAPI latest 0.168.4 (2026-12-21), Python >=3.11; Starlette 1.11.2 — [PyPI](https://pypi.org/pypi/fastapi/json), [releases](https://github.com/fastapi/fastapi/releases)
- Native SSE added in 0.135.0: `fastapi.sse.EventSourceResponse` and `ServerSentEvent`; automatic keep-alive ping every 15 s; sets `Cache-Control: no-cache` and `X-Accel-Buffering: no`; resume via `Last-Event-ID` header — [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/)
- **[doc]**
```python
from fastapi.sse import EventSourceResponse, ServerSentEvent
@app.get("/items/stream", response_class=EventSourceResponse)
async def stream(last_event_id: Annotated[int | None, Header()] = None) -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data=item, event="item_update", id="1", retry=5000)
```
- sse-starlette is at 4.0.1 (2026-12-15) if ever needed — [PyPI](https://pypi.org/pypi/sse-starlette/json)
- `APIKeyHeader(name=..., auto_error=True)` returns 401 "Not authenticated" with `WWW-Authenticate: APIKey` when missing — [FastAPI security reference](https://fastapi.tiangolo.com/reference/security/)
- Rate-limit libs (PyPI): slowapi 0.1.10 (2026-06-13), limits 5.8.0 (2026-02-05), fastapi-limiter 0.2.0 (2026-02-06, now built on `pyrate_limiter.Limiter`), pyrate-limiter 4.6.0 (2026-11-26) — [slowapi](https://pypi.org/project/slowapi/), [fastapi-limiter](https://pypi.org/project/fastapi-limiter/), [limits](https://pypi.org/project/limits/), [pyrate-limiter](https://pypi.org/project/pyrate-limiter/)
- slowapi usage: `@limiter.limit("5/minute")` with a `request: Request` parameter on the endpoint — [slowapi](https://pypi.org/project/slowapi/)

### Inferences
**[adapted]**
```python
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
async def require_api_key(key: Annotated[str | None, Security(api_key_header)]) -> None:
    if key is None or not secrets.compare_digest(key.encode(), settings.api_key.get_secret_value().encode()):
        raise HTTPException(401, "Invalid API key", headers={"WWW-Authenticate": "APIKey"})
```
- slowapi is the simplest (in-memory, single process). Multiple replicas need shared storage; `limits` has no PostgreSQL backend as far as I know (unverified). A per-caller "max N queued/running jobs" DB check is a useful Postgres-native quota for the expensive endpoint.
- Browser `EventSource` cannot send custom headers, so dashboard SSE needs cookie auth or a fetch-based client (htmx 4's hx-sse is fetch-based, see §5).
- Cross-process progress: the worker writes progress rows; the SSE route polls them (or uses LISTEN/NOTIFY) and uses the row id as the event id for resume.

## 5. Server-rendered frontend and safe Markdown

### Takeaway
Keep Jinja and add HTMX. npm `latest` is still 2.0.11; htmx 4.0.2 is stable but tagged `next` until about early 2027. Render Markdown with markdown-it-py, then sanitise with nh3.

### Cited Findings
- npm dist-tags: `latest` 2.0.11, `next` 4.0.2 — [npm registry](https://registry.npmjs.org/htmx.org)
- htmx 4.0.0 released 2026-08-28: fetch() replaces XHR; attribute inheritance explicit (`:inherited`); events renamed `htmx:phase:action`; `hx-disable` -> `hx-ignore`; `hx-sse` extension for `text/event-stream`; 2.x supported indefinitely — [announcement](https://four.htmx.org/announcements/2026-08-28-htmx-4.0.0-is-released)
- 4.0.2 ships `dist/ext/hx-sse.min.js` — [jsDelivr file list](https://data.jsdelivr.com/v1/packages/npm/htmx.org@4.0.2?structure=flat)
- Versions: Jinja2 3.1.6, markdown-it-py 4.4.0 (2026-12-16), nh3 0.3.8 (2026-11-17) — [PyPI](https://pypi.org/pypi/markdown-it-py/json), [PyPI](https://pypi.org/pypi/nh3/json)
- `nh3.clean(html, tags=None, attributes=None, url_schemes=None, link_rel='noopener noreferrer', ...)` — [nh3 docs](https://nh3.readthedocs.io/en/latest/)

### Inferences
- For a new dashboard with no htmx 2 legacy, pin **htmx 4.0.2 exactly** (vendored into `static/` or CDN with SRI); choose 2.0.11 if "npm latest" is a requirement. Recommendation: 4.0.2.
- **[adapted]**
```python
_markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
def render_markdown(text: str) -> Markup:
    return Markup(nh3.clean(_markdown.render(text)))
```
Sanitising matters because LLM and web-derived content is untrusted. The hx-sse attribute syntax was not verified; read the extension docs before writing templates.

## 6. Tooling, CI, containers

### Takeaway
uv 0.14.0, Ruff 0.17.8, Python 3.14.11 (3.15.3 exists), PostgreSQL 19.0 or 18.7. ty, Pyrefly and mypy are all stable lines; keeping mypy (2.5.0) is defensible, ty 1.x is the fast alternative.

### Cited Findings
- uv 0.14.0 (2026-12-17) — [releases](https://github.com/astral-sh/uv/releases); ruff 0.17.8 — [releases](https://github.com/astral-sh/ruff/releases)
- mypy 2.5.0 (2026-12-16); ty 1.5.0 (2026-12-17, classifier "Production/Stable"); pyrefly 1.5.3 (2026-12-08) — [PyPI mypy](https://pypi.org/pypi/mypy/json), [ty](https://pypi.org/pypi/ty/json), [pyrefly](https://pypi.org/pypi/pyrefly/json)
- ty 1.0 declared first stable on 2026-12-01 (secondary) — [newreleases](https://newreleases.io/project/pypi/ty/release/1.0.0); Pyrefly 1.0 on 2026-05-12 — [pyrefly blog](https://pyrefly.org/blog/v1.0/)
- App libs (PyPI): SQLAlchemy 2.1.10 (2026-12-04, Python >=3.11; note the app is on the "2.0" style), psycopg 3.3.11, asyncpg 0.32.0, qdrant-client 1.21.0 — [SQLAlchemy](https://pypi.org/pypi/SQLAlchemy/json), [psycopg](https://pypi.org/pypi/psycopg/json)
- actions/checkout v7.0.1 — [releases](https://github.com/actions/checkout/releases); actions/setup-python v7.1.0 — [releases](https://github.com/actions/setup-python/releases); astral-sh/setup-uv v10.4.2 (2026-12-03) — [releases](https://github.com/astral-sh/setup-uv/releases)
- setup-uv reportedly publishes no moving major tag since v8 (`@v10` does not resolve): pin `@v10.4.2` or a commit SHA — [marketplace](https://github.com/marketplace/actions/setup-uv); only full `v10.x.y` refs seen in the tags API
- docker/build-push-action v7.4.0 — [releases](https://github.com/docker/build-push-action/releases)
- Python: 3.15.3 and 3.14.11 (both 2026-12-08), 3.13.18 — [endoflife.date](https://endoflife.date/python); image tags `python:3.14.11-slim-trixie`, `3.14-slim-trixie` — [Docker Hub](https://hub.docker.com/_/python/tags)
- PostgreSQL tags: `19.0-trixie`/`19`, `18.7-trixie`/`18`, plus alpine variants — [Docker Hub](https://hub.docker.com/_/postgres/tags)
- PostgreSQL 18+ images: PGDATA is `/var/lib/postgresql/18/docker` and the volume must be mounted at `/var/lib/postgresql` (17 and below: `/var/lib/postgresql/data`) — [image docs](https://github.com/docker-library/docs/blob/master/postgres/content.md)
- Official multi-stage, non-root Dockerfile **[doc]** (here with 3.12; bump both stages together) — [uv-docker-example](https://github.com/astral-sh/uv-docker-example/blob/main/multistage.Dockerfile):
```dockerfile
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0
WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked

FROM python:3.12-slim-trixie
RUN groupadd --system --gid 999 nonroot \
 && useradd --system --gid 999 --uid 999 --create-home nonroot
COPY --from=builder --chown=nonroot:nonroot /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER nonroot
WORKDIR /app
CMD ["fastapi", "run", "--host", "0.0.0.0", "src/uv_docker_example"]
```
- uv docs also show `--no-editable` so only `.venv` is copied to the final stage — [uv Docker guide](https://docs.astral.sh/uv/guides/integration/docker/)

### Inferences
- Target Python 3.14 (mature patch level) rather than 3.15 until all native wheels are confirmed; PostgreSQL 18.7 is the conservative choice, 19 the newest (Procrastinate compatibility with 19 not verified).
- The same image can run API and worker with different `command`s; Liquibase runs as a one-shot compose service before both.
- CI steps **[adapted]**: checkout@v7 -> setup-uv@v10.4.2 (cache) -> `uv sync --locked` -> `ruff check` -> `ruff format --check` -> `mypy src` -> `docker build`. setup-python is optional because uv can install Python.

### Gaps
- No primary-source PostgreSQL 19 release note read; 19.0 inferred from official image tags. ruff 0.17 default-rule changes not reviewed.

## 7. GitHub Actions scheduled workflows

### Takeaway
Schedules are best-effort and run from the default branch only; keep state in a committed file, serialise with `concurrency`, and grant `contents: write`.

### Cited Findings
- Scheduled runs can be delayed at high load (especially start of the hour) and some may be dropped; minimum interval 5 minutes; UTC by default, IANA `timezone` supported; run on latest commit of default branch; in public repos disabled after 60 days without repository activity — [events docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- `GITHUB_TOKEN`-triggered events (e.g. push) do not create new workflow runs, except `workflow_dispatch`/`repository_dispatch`, and approval-gated `pull_request` runs; use a GitHub App token or PAT if downstream runs are needed — [GITHUB_TOKEN](https://docs.github.com/en/actions/concepts/security/github_token)
- `concurrency.group`; default `queue: single` keeps one pending run (newer replaces it); `queue: max` allows up to 100 and cannot combine with `cancel-in-progress: true` — [concurrency docs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
- Actions caches unused for 7 days are evicted, so cache is not a reliable state store — [caching docs](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching)

### Inferences
For the "add one space to 10-20 random files one day, remove it the next" job:
- State = a committed manifest (e.g. `.github/refresh-state.json`) listing the exact paths and byte offsets/line endings changed. If the manifest is non-empty: revert exactly those and empty it; else pick files and record them. This is self-healing when a run is dropped or delayed; do not derive add/remove from date parity.
- Before removing, verify the space is still there (a human may have edited the file); skip that file if not.
- Only pick from a safe allowlist (e.g. end-of-file in `.md`/`.txt`). Never edit Liquibase changelog SQL (changes checksums for some formats), lockfiles, Markdown two-space line breaks, or whitespace-sensitive YAML; a trailing space in `.py` will fail `ruff format --check`/W291, so either exclude source files or accept red CI on manual runs.
- **[adapted]**
```yaml
on:
  schedule: [{cron: "17 3 * * *"}]
  workflow_dispatch:
permissions: {contents: write}
concurrency: {group: daily-refresh, cancel-in-progress: false}
```
- The current repo already has daily "Daily repository refresh" commits, so the 60-day inactivity rule is unlikely to trigger while the job commits.

### Gaps
- Whether bot commits count as "repository activity" for the 60-day rule is not stated in the docs read.
- GitHub's policy stance on automated commits made to inflate contribution graphs was not researched.
