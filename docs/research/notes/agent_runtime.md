# Agent layer: LangGraph / LangChain / DeepAgents (checked 2026-12-23)

## 1. Latest versions and breaking changes since langgraph 1.2.6 / langchain 1.3.10 / deepagents 0.6.11

### Takeaway
Target langgraph 1.3.6, langchain 1.7.1, langchain-core 1.9.6, deepagents 0.7.56, langgraph-checkpoint-postgres 3.3.0. Python 3.11+ is now required. The main migration risk is deepagents 0.7.

### Cited Findings
Versions and upload dates from the PyPI JSON API:

| Package | Version | Date | Source |
|---|---|---|---|
| langgraph | 1.3.6 | 2026-12-22 | [PyPI](https://pypi.org/pypi/langgraph/json) |
| langchain | 1.7.1 | 2026-12-21 | [PyPI](https://pypi.org/pypi/langchain/json) |
| langchain-core | 1.9.6 | 2026-12-21 | [PyPI](https://pypi.org/pypi/langchain-core/json) |
| deepagents | 0.7.56 | 2026-12-23 | [PyPI](https://pypi.org/pypi/deepagents/json) |
| langgraph-checkpoint | 4.4.2 | 2026-12-22 | [PyPI](https://pypi.org/pypi/langgraph-checkpoint/json) |
| langgraph-checkpoint-postgres | 3.3.0 | 2026-12-10 | [PyPI](https://pypi.org/pypi/langgraph-checkpoint-postgres/json) |
| langchain-ollama | 1.2.0 | 2026-11-23 | [PyPI](https://pypi.org/pypi/langchain-ollama/json) |
| langchain-groq | 1.2.1 | 2026-11-18 | [PyPI](https://pypi.org/pypi/langchain-groq/json) |
| langchain-google-genai | 4.6.1 | 2026-12-21 | [PyPI](https://pypi.org/pypi/langchain-google-genai/json) |
| langchain-openrouter | 0.3.1 | 2026-12-21 | [PyPI](https://pypi.org/pypi/langchain-openrouter/json) |
| arize-phoenix | 23.2.0 | 2026-12-19 | [PyPI](https://pypi.org/pypi/arize-phoenix/json) |
| langfuse (SDK) | 5.3.0 | 2026-12-02 | [PyPI](https://pypi.org/pypi/langfuse/json) |
| openinference-instrumentation-langchain | 0.1.94 | 2026-12-17 | [PyPI](https://pypi.org/pypi/openinference-instrumentation-langchain/json) |

- Constraints: langchain 1.7.1 needs `langgraph>=1.3.2,<1.4.0` and `langchain-core>=1.9.4`. deepagents 0.7.56 needs `langchain>=1.7.1`, `langgraph>=1.3.5`, `langchain-core>=1.9.6`, and hard-depends on `langchain-anthropic` and `langchain-google-genai`. — [PyPI deepagents](https://pypi.org/pypi/deepagents/json), [PyPI langchain](https://pypi.org/pypi/langchain/json)
- langgraph 1.3.0 (Dec 8): drops Python 3.10; id-less input messages get deterministic ids when `configurable.run_id` is a UUID. — [Changelog](https://docs.langchain.com/oss/python/releases/changelog.md)
- langchain 1.5 / langchain-core 1.8: drop Python 3.10. 1.6 (Dec 10): `ToolSearchMiddleware`, `ModelFallbackMiddleware(fallback_on=...)`, `MCPAdapter` timeouts. 1.7 (Dec 15): v3 event streaming deprecated; use `get_stream_writer()` with `stream_mode="custom"`. — [Changelog](https://docs.langchain.com/oss/python/releases/changelog.md)
- langchain-core 1.6.13+: iterating streamed `message.tool_calls` yields only the new argument fragment (breaking); 1.7.0 adds `tool-call-delta` events. — [Changelog](https://docs.langchain.com/oss/python/releases/changelog.md)
- langchain 1.4.0: `langchain-mcp-adapters` `MultiServerMCPClient` replaced by `langchain.mcp.MCPAdapter`. — [Changelog](https://docs.langchain.com/oss/python/releases/changelog.md)
- deepagents 0.7.0 breaking: (1) `write_todos`/`TodoListMiddleware` is opt-in (`from langchain.agents.middleware import TodoListMiddleware`; `middleware=[TodoListMiddleware()]`); (2) backend factories, `BackendFactory`, `BACKEND_TYPES`, `FileFormat`, `Unset` removed, `StoreBackend` needs explicit `namespace`; (3) empty `ls`/`glob` returns `No files found`, `read_file` has no `cat -n` gutter. Also: `write_file` now overwrites; new `delete` tool; base system prompt now empty. — [Changelog](https://docs.langchain.com/oss/python/releases/changelog.md)
- deepagents 0.6.0 moved messages/files to `DeltaChannel`; checkpoints written this way cannot be read by older versions. — [Changelog](https://docs.langchain.com/oss/python/releases/changelog.md)

### Inferences
- The project's locks are already on deepagents 0.6.x checkpoint format, but its "harness" does not persist deepagents threads, so there is likely no data migration.
- Pin with `~=` ranges and commit a lock file; these packages release almost daily.

### Gaps
- I did not read per-patch GitHub release notes (1.2.7–1.3.6, 0.7.1–0.7.56).

## 2. Human-in-the-loop and Postgres persistence

### Takeaway
Replace "re-invoke the graph" with `interrupt()` + `Command(resume=...)` on a durable `AsyncPostgresSaver`, keyed by `thread_id = run_id`. The checkpoint schema is plain SQL, so Liquibase can own it.

### Cited Findings
- With `version="v2"`, `invoke` returns `GraphOutput` (`.value`, `.interrupts`). Without it, interrupts appear under `result["__interrupt__"]`. — [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts.md)
```python
from langgraph.types import interrupt, Command

def approval_node(state):
    decision = interrupt({"draft": state["draft"]})   # JSON-serializable
    return {"approved": decision["approved"]}

config = {"configurable": {"thread_id": run_id}}
out = await graph.ainvoke(inputs, config, version="v2")
out.interrupts      # (Interrupt(value=..., id=...),)
out = await graph.ainvoke(Command(resume={"approved": True}), config, version="v2")
```
- On resume the node restarts from its beginning; code before `interrupt()` runs again; side effects there must be idempotent. Do not wrap `interrupt` in try/except, do not reorder multiple interrupts in a node, avoid `while True` interrupt loops (route back with a conditional edge instead). — [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts.md)
- Multiple pending interrupts (parallel branches) are resumed with a map `{interrupt.id: answer}`. `interrupt` also supports a typed `response_schema` that rejects invalid answers before saving. — [Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts.md), [Changelog](https://docs.langchain.com/oss/python/releases/changelog.md)
- `interrupt()` bypasses retry policies and error handlers. — [Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance.md)
- Import: `from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver`. `from_conn_string` opens ONE connection with `autocommit=True, prepare_threshold=0, row_factory=dict_row`. The constructor also accepts an `AsyncConnectionPool` (pipeline not allowed with a pool). It captures the running loop in `__init__`, so construct it inside async code. — [aio.py](https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-postgres/langgraph/checkpoint/postgres/aio.py)
- Manual connections must set `autocommit=True` (for `setup()`) and `row_factory=dict_row` (otherwise `TypeError`). Set `LANGGRAPH_STRICT_MSGPACK=true` or `allowed_msgpack_modules` to restrict checkpoint deserialization. — [README](https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-postgres/README.md)

Recommended FastAPI lifespan (composed from the above; not executed):
```python
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

async with AsyncConnectionPool(
    DB_URI, open=False, max_size=10,
    kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0},
) as pool:
    saver = AsyncPostgresSaver(pool)
    # await saver.setup()   # only if Liquibase does not own the schema
    app.state.graph = builder.compile(checkpointer=saver)
    yield
```
- `pip install "psycopg[binary,pool]" langgraph-checkpoint-postgres`. — [Add memory](https://docs.langchain.com/oss/python/langgraph/add-memory.md)
- Windows: psycopg async is not compatible with the default `ProactorEventLoop`; use `SelectorEventLoop`. — [psycopg async docs](https://www.psycopg.org/psycopg3/docs/advanced/async.html)
- Schema: `setup()` runs the `MIGRATIONS` list (list index = version) and records each in `checkpoint_migrations(v INTEGER PRIMARY KEY)`. 3.x main has 10 entries (v 0–9): create `checkpoint_migrations`; `checkpoints` (PK thread_id, checkpoint_ns, checkpoint_id; `checkpoint`/`metadata` JSONB); `checkpoint_blobs` (PK thread_id, checkpoint_ns, channel, version); `checkpoint_writes` (PK thread_id, checkpoint_ns, checkpoint_id, task_id, idx); drop NOT NULL on blobs.blob; `SELECT 1` no-op; three `CREATE INDEX CONCURRENTLY ... (thread_id)`; `ALTER TABLE checkpoint_writes ADD COLUMN task_path TEXT NOT NULL DEFAULT ''`. — [base.py](https://github.com/langchain-ai/langgraph/blob/main/libs/checkpoint-postgres/langgraph/checkpoint/postgres/base.py)
- Docs describe `setup()` as the conventional way to run migrations and require calling it before first use. — [Add memory](https://docs.langchain.com/oss/python/langgraph/add-memory.md)

### Inferences
- Liquibase option: copy the SQL verbatim from the INSTALLED package's `base.py` into formatted-SQL changesets (`runInTransaction:false` for the CONCURRENTLY indexes), insert `v` = 0..9 into `checkpoint_migrations`, and do not call `setup()`. Then add new changesets whenever the package is upgraded. This is not an officially documented path.
- Simpler alternative: Liquibase owns app tables; call `setup()` once at startup for library-owned checkpoint tables (idempotent).
- Windows: `asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)`. Under uvicorn, set the loop through uvicorn's loop option rather than an event-loop policy (unverified; check installed uvicorn version). Linux containers are unaffected.
- Store the run record (status, question) in an app table and read pending approval from `await graph.aget_state(config)`; this replaces the in-memory dict.
- Keep approval in its own small node so the replay on resume costs nothing; return 409 if resume arrives with no pending interrupt.

### Gaps
- No official doc found on managing checkpoint tables with external migration tools.
- uvicorn loop selection on Windows not verified.

## 3. DeepAgents versus explicit StateGraph

### Takeaway
For a fixed plan → research → verify → write → approve pipeline, use an explicit `StateGraph` with LLM nodes; use `create_agent`/`create_deep_agent` only inside a node (e.g. the per-question researcher) if open-ended tool use is needed. Delete the fake harness.

### Cited Findings
- Signature (0.7.x): — [Customization](https://docs.langchain.com/oss/python/deepagents/customization.md)
```python
create_deep_agent(model=None, tools=None, *, system_prompt=None, middleware=(), subagents=None,
    skills=None, memory=None, permissions=None, backend=None, interrupt_on=None,
    response_format=None, state_schema=None, context_schema=None, checkpointer=None,
    store=None, debug=False, name=None, cache=None) -> CompiledStateGraph
```
- Default stack: filesystem tools, a `task` subagent tool with an auto-added general-purpose subagent, summarization, tool-call patching. Todos are opt-in. — [Customization](https://docs.langchain.com/oss/python/deepagents/customization.md)
- Subagents are dicts (`name`, `description`, `system_prompt`, optional `tools`, `model`, `response_format`, ...) or `CompiledSubAgent(name=, description=, runnable=graph)` (`from deepagents import CompiledSubAgent`). With `response_format`, the parent receives JSON. `task` calls run in parallel only if the model issues several in one turn; async subagents exist for background work. — [Subagents](https://docs.langchain.com/oss/python/deepagents/subagents.md)
- Backends from `deepagents.backends`: `StateBackend()` (default), `FilesystemBackend(root_dir=..., virtual_mode=True)`, `StoreBackend(namespace=lambda rt: (...,))`, `CompositeBackend`, `LocalShellBackend`, `ContextHubBackend`. `virtual_mode=False` (the default) gives no security even with `root_dir`; shell access defeats it. — [Backends](https://docs.langchain.com/oss/python/deepagents/backends.md)
- `interrupt_on={"tool": True | False | {"allowed_decisions": [...]}}` requires a checkpointer. Payload is `{"action_requests", "review_configs"}`; resume with `Command(resume={"decisions": [{"type": "approve"}]})` in order (approve/edit/reject/respond). `when` predicate enables conditional interrupts. — [HITL](https://docs.langchain.com/oss/python/deepagents/human-in-the-loop.md)
- `permissions=[FilesystemPermission(operations=["write"], paths=["/secrets/**"], mode="interrupt")]`; modes allow/deny/interrupt; first match wins. — [Permissions](https://docs.langchain.com/oss/python/deepagents/permissions.md)
- `response_format=Schema` → `result["structured_response"]`. — [Customization](https://docs.langchain.com/oss/python/deepagents/customization.md)
- Docs position: Deep Agents is for complex multi-step tasks needing planning and decomposition; LangGraph is the low-level orchestration runtime. — [Products](https://docs.langchain.com/oss/python/concepts/products.md)
- LangChain's `open_deep_research` reference repo is archived (last push 2026-08-10). — [GitHub API](https://api.github.com/repos/langchain-ai/open_deep_research)

### Inferences
- Explicit graph gives deterministic ordering, a guaranteed verification gate and testable states; a harness leaves that to the model, which is unreliable with small local models.
- Do not use `open_deep_research` as a current template.

### Gaps
- No official doc section specifically comparing the two for research pipelines was found.

## 4. Structured output, fault tolerance, Send, streaming

### Takeaway
Use `model.with_structured_output(PydanticModel)` in nodes (Ollama defaults to native JSON schema), guard with retry plus a deterministic fallback, fan out research with `Send`.

### Cited Findings
- `ChatOllama.with_structured_output(..., method="json_schema")` is the default; `function_calling` and `json_mode` also available. — [source](https://github.com/langchain-ai/langchain/blob/master/libs/partners/ollama/langchain_ollama/chat_models.py)
- `include_raw=True` returns `parsing_error` instead of raising; refusals raise `ModelRefusalError`. — [Models](https://docs.langchain.com/oss/python/langchain/models.md)
- Agents: `ProviderStrategy` / `ToolStrategy` from `langchain.agents.structured_output`; a bare schema auto-selects from the model profile; JSON-schema dicts must be wrapped. — [Structured output](https://docs.langchain.com/oss/python/langchain/structured-output.md)
- `RetryPolicy` (`from langgraph.types`): `max_attempts=3`, `initial_interval=0.5`, `backoff_factor=2.0`, jitter. Default `retry_on` does NOT retry `ValueError`, `TypeError`, `RuntimeError`, `OSError` etc.; for httpx/requests only 5xx. — [Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance.md)
- `add_node(..., timeout=60 | TimeoutPolicy(run_timeout=120, idle_timeout=30), error_handler=fn)`; timeouts are async-nodes only; `set_node_defaults(...)` needs langgraph>=1.2. — [Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance.md), [Changelog](https://docs.langchain.com/oss/python/releases/changelog.md)
- Cache: `from langgraph.cache.memory import InMemoryCache`, `from langgraph.types import CachePolicy`; `compile(cache=InMemoryCache())` + `add_node(..., cache_policy=CachePolicy(ttl=...))`; `SqliteCache` also exists. — [Node caching](https://docs.langchain.com/oss/python/langgraph/graph-api-nodes.md)
- Fan-out: — [Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api.md)
```python
from langgraph.types import Send
def fan_out(state): return [Send("research", {"question": q}) for q in state["questions"]]
builder.add_conditional_edges("plan", fan_out, ["research"])
# state: findings: Annotated[list, operator.add]
```
- `Send` accepts a per-task `timeout=`. — [Fault tolerance](https://docs.langchain.com/oss/python/langgraph/fault-tolerance.md)
- Streaming: `graph.astream(inputs, config, stream_mode=["updates","messages","custom"], version="v2")` yields `{type, ns, data}`; custom events via `from langgraph.config import get_stream_writer`; `values` parts carry `interrupts`. — [Streaming](https://docs.langchain.com/oss/python/langgraph/streaming.md)

Suggested nodes (composition, not executed):
```python
llm_retry = RetryPolicy(max_attempts=3)
planner = model.with_structured_output(Plan)
async def plan(state): return {"questions": (await planner.ainvoke(prompt(state))).questions}
builder.add_node("plan", plan, retry_policy=llm_retry, timeout=120)
```

### Inferences
- Schema-parse failures are typically `ValueError` subclasses, so the default retry skips them: pass `retry_on=` explicitly or use `.with_retry()` on the runnable.
- With small models keep schemas flat (few fields, no deep nesting) and validate citations in code.
- A `ChatOllama` on one GPU will largely serialize `Send` branches; set `max_concurrency` in the run config.

### Gaps
- No reliable 2026 benchmark of structured-output success rates for small local models.

## 5. Free LLM options and offline fallback

### Takeaway
Make the model a single `provider:model` setting for `init_chat_model`; default to Ollama (e.g. `qwen3.5:4b`/`9b` or `gemma4`), offer Groq/Gemini/OpenRouter by env var, and keep a no-LLM deterministic path when none is configured.

### Cited Findings
- `init_chat_model` providers include `ollama` (`langchain_ollama.ChatOllama`), `groq` (`ChatGroq`), `google_genai`, `openrouter` (`langchain_openrouter.ChatOpenRouter`). — [source](https://github.com/langchain-ai/langchain/blob/master/libs/langchain_v1/langchain/chat_models/base.py)
- `InMemoryRateLimiter` (`from langchain.rate_limiters`) can be passed as `rate_limiter=`. — [Models](https://docs.langchain.com/oss/python/langchain/models.md)
- Ollama sizes: `qwen3.5:2b` 2.7GB, `:4b` 3.3GB, `:9b` 6.6GB (tagged tools, thinking, vision) — [qwen3.5](https://ollama.com/library/qwen3.5/tags); `gemma4:e2b` 4.6GB, `:e4b` 6.6GB, `:12b` 7.7GB — [gemma4](https://ollama.com/library/gemma4/tags); `granite4.1:3b` 2.1GB, `:8b` 5.3GB — [granite4.1](https://ollama.com/library/granite4.1/tags); `gpt-oss:20b` 14GB — [gpt-oss](https://ollama.com/library/gpt-oss/tags); `qwen3.8:27b` 18GB — [qwen3.8](https://ollama.com/library/qwen3.8/tags); `qwen4` smallest tag 35b-a3b 37GB, too big for most laptops — [qwen4](https://ollama.com/library/qwen4/tags)
- LangChain's ChatOllama examples use `gpt-oss:20b` with `validate_model_on_init=True`. — [ChatOllama](https://docs.langchain.com/oss/python/integrations/chat/ollama.md)
- Groq published base limits (the page labels the table "Developer plan"; org-specific values are on the console): `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b` each 10 RPM, 100 requests/day, 8K TPM, 200K tokens/day. Older blogs citing 30 RPM / 1K–14.4K RPD are stale or conflicting. — [Groq rate limits](https://console.groq.com/docs/rate-limits)
- Gemini API has a free tier ("Free of charge") for models including Gemini 3.8 Flash, 3.6 Flash, 3.5 Flash-Lite, 3.1 Flash-Lite, and the "Gemini Helium"/"Gemini Hydrogen" Gemini 4 entries. — [Pricing](https://ai.google.dev/gemini-api/docs/pricing). RPM/TPM/RPD are per project and only shown in AI Studio. — [Rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
- OpenRouter `:free` models: 20 RPM; 50 requests/day with <10 credits purchased, 1000/day with ≥10. `openrouter/free` routes to a free model. — [Limits](https://openrouter.ai/docs/api/reference/limits), [FAQ](https://openrouter.ai/docs/faq)
- langchain-core ships fake chat models (`GenericFakeChatModel`, `FakeListChatModel`, ...). — [source](https://github.com/langchain-ai/langchain/blob/master/libs/core/langchain_core/language_models/fake_chat_models.py)

### Inferences
- Laptop default: 8 GB RAM → `qwen3.5:4b` or `granite4.1:3b`; 16 GB → `qwen3.5:9b` / `gemma4:e4b`. Verify live on the target machine; no independent benchmark was checked.
- A 100 request/day Groq cap is only a handful of fan-out research runs; Ollama should be the primary.
- Deterministic fallback: a `plan_fn/draft_fn` selection at startup (template implementation when no provider is configured or `LLM_PROVIDER=offline`), and label output as offline. Fake chat models are unsuited because the fake classes do not implement `bind_tools`/`with_structured_output` (no override found in that source file).
- Gemini free-tier data may be used by the provider for product improvement; check terms before sending private documents (not verified here).

### Gaps
- Exact Gemini free RPM/RPD: not published in public docs.
- Third-party Ollama "best model" rankings are SEO blogs and were disregarded.

## 6. Tracing

### Takeaway
For free local tracing use Arize Phoenix (one container/process, SQLite or Postgres, OpenTelemetry); make it opt-in by env var.

### Cited Findings
- Phoenix: `pip install arize-phoenix; phoenix serve` (or Docker); one container with SQLite or PostgreSQL; OpenTelemetry-based; all features free to self-host; license Elastic License 2.0 (source-available, not OSI open source). — [README](https://github.com/Arize-ai/phoenix)
- Setup: `pip install arize-phoenix-otel openinference-instrumentation-langchain`; `from phoenix.otel import register; register(auto_instrument=True)`; default endpoint `http://localhost:6006` (`PHOENIX_COLLECTOR_ENDPOINT`). — [Phoenix LangChain](https://arize.com/docs/phoenix/integrations/python/langchain)
- Langfuse self-host: open source (some add-ons need a license key); Docker Compose; requires web + worker plus Postgres, ClickHouse, Redis/Valkey, S3/blob. SDK: `from langfuse.langchain import CallbackHandler`, env `LANGFUSE_PUBLIC_KEY/SECRET_KEY/BASE_URL`. — [Self-hosting](https://langfuse.com/self-hosting), [LangChain integration](https://langfuse.com/integrations/frameworks/langchain)
- LangSmith Developer: $0/seat, 1 seat, up to 5k base traces/month then pay-as-you-go. — [Pricing](https://www.langchain.com/pricing)
- LangSmith supports OpenTelemetry export: `LANGSMITH_OTEL_ENABLED=true` (`LANGSMITH_OTEL_ONLY` to skip LangSmith). — [OTel](https://docs.langchain.com/langsmith/trace-with-opentelemetry)

### Inferences
- Langfuse's multi-service stack is heavy for a laptop project. Using OpenInference/OTel instrumentation keeps the backend swappable.
- LangSmith needs no code (env vars only) but sends data to a hosted service.

### Gaps
- LangSmith trace retention on the free tier not checked.
 