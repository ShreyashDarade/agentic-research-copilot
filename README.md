# Research Copilot

Research Copilot turns a topic into a cited report. A team of AI agents finds and reads web sources. The app then extracts claims, checks each one against the passages it cites, and waits for a person to approve the report.

- **Your model, your key.** Add an Anthropic, OpenAI or Google API key, see the models that key can use, and choose one.
- **Deep research agent.** A LangChain deep agent plans the search, sends one researcher per question, looks for gaps and follows up. You can watch every search and page on the run page.
- **Built-in web tools.** Claude models use Anthropic's web search and web fetch tools. OpenAI and Google models use their own built-in web search, and the app reads the pages they find.
- **Traceable claims.** Every claim links to the exact source passages behind it.
- **Human approval.** A run pauses until someone approves or rejects the draft.
- **Runs survive restarts.** Progress is saved after every step, so a crashed run continues where it stopped.

## Start with Docker

You need Docker with Compose, and an API key from one provider.

1. Copy the example settings: `cp .env.example .env`
2. Put an encryption key in `.env` as `ENCRYPTION_KEY`. This command prints one:

   ```bash
   python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```

3. Start everything: `docker compose up --build`
4. Open <http://localhost:8000/models>, add your API key and choose a model.
5. Open <http://localhost:8000> and start a run. Most runs take one to three minutes.

## Start without Docker

You need [uv](https://docs.astral.sh/uv/), PostgreSQL 16 or later, Qdrant 1.15 and [Liquibase 5](https://www.liquibase.com/download-community) with Java 17 or later. Set `DATABASE_URL`, `QDRANT_URL` and `ENCRYPTION_KEY` in `.env`.

```bash
uv sync
liquibase lpm add postgresql --global
export LIQUIBASE_COMMAND_USERNAME=research
read -rs LIQUIBASE_COMMAND_PASSWORD && export LIQUIBASE_COMMAND_PASSWORD   # type the database password
liquibase update --search-path=migrations --changelog-file=root-changelog.yaml \
  --url=jdbc:postgresql://localhost:5432/research

uv run research-api      # terminal 1: API and dashboard
uv run research-worker   # terminal 2: runs the research
```

## Project layout

The folder says what kind of code it is. The file says what it is about, so everything about runs is in a `runs.py`: `api/`, `services/`, `schemas/` and `database/models/`.

```text
├── src/research_copilot/
│   ├── api/              Web server and JSON endpoints: server, runs, providers, health
│   ├── dashboard/        HTML pages, templates and styles
│   ├── services/         Use cases: runs, providers
│   ├── schemas/          Request and response bodies: runs, providers
│   ├── agents/
│   │   ├── workflow/     LangGraph workflow, with one file per step in nodes/
│   │   └── researcher/   LangChain deep agent: agent, prompts, tools
│   ├── llm/              Providers, chat model factory, API key encryption
│   ├── web/              Web search, page fetching, text extraction
│   ├── retrieval/        Local embeddings and Qdrant search
│   ├── database/         Session, and tables in models/
│   ├── worker/           Background process: main, queue, jobs
│   └── core/             Settings, logging, sign-in, rate limits
├── migrations/           Liquibase changelog
├── docs/                 Architecture and research
├── compose.yaml          Every service for local use
└── Dockerfile            One image for the API and the worker
```

## API

Interactive reference: <http://localhost:8000/docs>

| Request | Purpose |
| --- | --- |
| `GET /api/llm-providers` | List providers and what is connected |
| `PUT /api/llm-providers/{provider}/api-key` | Check and store a key, return its models |
| `GET /api/llm-providers/{provider}/models` | List the stored key's models |
| `PUT /api/llm-providers/{provider}/model` | Choose the provider's model |
| `PUT /api/llm-providers/{provider}/default` | Use this provider for new runs |
| `DELETE /api/llm-providers/{provider}/api-key` | Remove a key |
| `POST /api/research-runs` | Start a run |
| `GET /api/research-runs?status=&limit=&offset=` | List runs |
| `GET /api/research-runs/{id}` | Get a run with its claims and sources |
| `POST /api/research-runs/{id}/review` | Approve or reject the draft |
| `POST /api/research-runs/{id}/retry` | Continue a failed run |
| `GET /api/research-runs/{id}/report.md` | Download the report |
| `DELETE /api/research-runs/{id}` | Delete a run and its data |
| `GET /health/live`, `GET /health/ready`, `GET /metrics` | Monitoring |

```bash
curl -X POST http://localhost:8000/api/research-runs -H "Content-Type: application/json" \
  -d '{"topic": "Retrieval-augmented generation", "source_urls": ["https://arxiv.org/pdf/2005.11401"]}'
```

## Settings

| Variable | Default | Purpose |
| --- | --- | --- |
| `ENCRYPTION_KEY` | required | Encrypts stored provider API keys |
| `ENVIRONMENT` | `local` | `production` requires sign-in |
| `AUTH_USERNAME`, `AUTH_PASSWORD` | empty | HTTP Basic sign-in. Set both to turn it on |
| `DATABASE_URL` | required | `postgresql://` address. Docker Compose sets it for you |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant server |
| `MAX_SEARCHES_PER_RUN` | `10` | Web searches the agents of one run share |
| `MAX_SOURCES_PER_RUN` | `8` | Pages the agents of one run share |
| `SOURCE_RESEARCH_TIMEOUT_SECONDS` | `240` | Time limit for the agents. The run continues with the pages read so far |
| `CREATE_RUN_RATE_LIMIT` | `10/minute` | New runs per client |
| `WORKER_CONCURRENCY` | `2` | Runs each worker processes at once |

Before you expose the app to a network, set `ENVIRONMENT=production`, a username and a password, and serve it over HTTPS.

To trace model calls in LangSmith, set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in the worker's environment. LangChain reads them directly.

## Change the database schema

Add a numbered file to `migrations/changes/` and list it in `root-changelog.yaml`. Never edit a changeset that has already been applied. Databases created from this project's earlier SQLAlchemy models upgrade with the same `liquibase update` command and keep their rows.

LangGraph creates and upgrades its own `checkpoint*` tables when the worker starts. Liquibase manages every other table.

## Development

```bash
uv run ruff check .
uv run mypy src
```

CI runs both, applies and rolls back every migration, and starts the full stack with Docker Compose.

The `Daily Commit` workflow adds one trailing space to 10 to 20 random files, and the next run removes it. `.github/daily-commit-state.json` records which files currently have the space.
