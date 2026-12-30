# Research Copilot

Research Copilot turns a topic into a cited report. A team of AI agents finds and reads web sources. The app then extracts claims, checks each one against the passages it cites, and waits for a person to approve the report.

- **Your model, your key.** Add an Anthropic, OpenAI or Google API key, see the models that key can use, and choose one.
- **Deep research agent.** A LangChain deep agent plans the search, sends one researcher per question, looks for gaps and follows up. You can watch every search and page on the run page.
- **Built-in web tools.** Claude models use Anthropic's web search and web fetch tools. OpenAI and Google models use their own built-in web search, and the app reads the pages they find.
- **Traceable claims.** Every claim links to the exact source passages behind it.
- **You stay in control.** Edit the research questions before the search starts. Then approve the draft, reject it or ask for changes.
- **Search filters.** Choose the depth, academic or news sources, a date range, a country, and sites to use or avoid. You can also upload files.
- **Useful afterwards.** Ask follow-up questions, download PDF, Word or Markdown, and share a read-only link.
- **Survives failures.** Two copies of the API and the worker run by default. A run that is interrupted continues from its last saved step.

## Start with Docker

You need Docker with Compose, and an API key from one provider.

1. Copy the example settings: `cp .env.example .env`
2. Put an encryption key in `.env` as `ENCRYPTION_KEY`. This command prints one:

   ```bash
   python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
   ```

3. Start everything: `docker compose up --build --detach`
4. Open <http://localhost:8000/models>, add your API key and choose a model.
5. Open <http://localhost:8000> and start a run. Most runs take one to three minutes.

This starts two API copies behind a load balancer, two workers, PostgreSQL, Qdrant, a cache, Prometheus (<http://localhost:9090>) and Alertmanager (<http://localhost:9093>). It needs about 5 GB of memory.

**Alerts** appear on the Status page. To get them in Slack or Discord as well, set `ALERT_CHANNEL` and `ALERT_WEBHOOK_URL` in `.env`.

**HTTPS:** set `SITE_ADDRESS` to your domain, `HTTP_PORT=80` and `HTTPS_PORT=443`. The load balancer gets a certificate by itself.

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
├── app/
│   ├── main.py           Starts the web server
│   ├── api/              JSON endpoints: runs, files, providers, health
│   ├── dashboard/        HTML pages, templates and styles
│   ├── services/         Use cases: runs, files, providers, exports, alerts, health
│   ├── schemas/          Request and response bodies
│   ├── agents/
│   │   ├── workflow/     LangGraph workflow, with one file per step in nodes/
│   │   └── researcher/   LangChain deep agent: agent, prompts, tools, budgets
│   ├── llm/              Providers, chat model factory, API key encryption
│   ├── web/              Web search, page fetching, text extraction
│   ├── retrieval/        Local embeddings and Qdrant search
│   ├── database/         Session, and tables in models/
│   ├── worker/           Background process: main, queue, jobs, metrics
│   └── core/             Settings, logging, sign-in, cache, rate limits, metrics
├── migrations/           Liquibase changelog
├── deploy/               Load balancer, monitoring, Helm chart and failover tests
├── docs/                 Architecture and research
├── compose.yaml          Everything on one machine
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
| `POST /api/files` | Upload a file to use as a source |
| `POST /api/research-runs` | Start a run |
| `GET /api/research-runs?status=&search=&limit=&offset=` | List runs |
| `GET /api/research-runs/{id}` | Get a run with its claims and sources |
| `PUT /api/research-runs/{id}/plan` | Continue with the questions you send |
| `POST /api/research-runs/{id}/review` | Decide on the draft: `approve`, `reject` or `revise` |
| `POST /api/research-runs/{id}/follow-ups` | Ask a question about the report |
| `POST /api/research-runs/{id}/cancel` | Stop a run |
| `POST /api/research-runs/{id}/retry` | Continue a failed run |
| `GET /api/research-runs/{id}/report.{md,docx,pdf}` | Download the report |
| `POST`, `DELETE /api/research-runs/{id}/share` | Create or remove the public link |
| `DELETE /api/research-runs/{id}` | Delete a run and its data |
| `GET /health/live`, `GET /health/ready`, `GET /metrics` | Monitoring |

```bash
curl -X POST http://localhost:8000/api/research-runs -H "Content-Type: application/json" -d '{
  "topic": "PostgreSQL 18 asynchronous I/O",
  "options": {"depth": "quick", "review_plan": true, "allowed_domains": ["postgresql.org"]}
}'
```

## Settings

| Variable | Default | Purpose |
| --- | --- | --- |
| `ENCRYPTION_KEY` | required | Encrypts stored provider API keys |
| `ENVIRONMENT` | `local` | `production` requires sign-in |
| `AUTH_USERNAME`, `AUTH_PASSWORD` | empty | HTTP Basic sign-in. Set both to turn it on |
| `DATABASE_URL` | required | `postgresql://` address. Docker Compose sets it for you |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant server |
| `REDIS_URL` | empty | Cache and rate limits shared by all API copies. The app also works without it |
| `ALERTMANAGER_URL` | empty | Shows active alerts on the Status page |
| `QDRANT_REPLICATION_FACTOR` | `1` | Copies of each passage. Use `2` on a Qdrant cluster |
| `CREATE_RUN_RATE_LIMIT` | `10/minute` | New runs per client |
| `WORKER_CONCURRENCY` | `2` | Runs each worker processes at once |

Each depth has a fixed budget: quick reads up to 4 pages, standard 8 and deep 20. They are defined in `app/agents/researcher/budgets.py`.

Before you expose the app to a network, set `ENVIRONMENT=production`, a username and a password, and serve it over HTTPS.

To trace model calls in LangSmith, set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in the worker's environment. LangChain reads them directly.

## Run on several machines

One machine is still a single point of failure. The Helm chart in `deploy/helm` spreads the app over a Kubernetes cluster with at least three worker machines.

1. Publish the images: run the `Publish Images` workflow on GitHub. If the packages are private, make them public or add an image pull secret.
2. Install the [CloudNativePG operator](https://cloudnative-pg.io) 1.31, then the database and the backup volume: `kubectl apply -f deploy/kubernetes/postgres.yaml -f deploy/kubernetes/backup-volume.yaml`
3. Install Qdrant:

   ```bash
   helm repo add qdrant https://qdrant.github.io/qdrant-helm
   helm install qdrant qdrant/qdrant --version 1.15.5 --values deploy/kubernetes/qdrant-values.yaml
   ```

4. Create a secret named `research-copilot` with `ENCRYPTION_KEY`, `AUTH_USERNAME` and `AUTH_PASSWORD`.
5. Install or upgrade the app. If the new version does not start, Helm returns to the old one:

   ```bash
   helm upgrade --install app deploy/helm/research-copilot \
     --rollback-on-failure --wait --timeout 10m --set ingress.host=research.example.com
   ```

`deploy/tests/kubernetes-failover.sh` shows every step in full.

## Change the database schema

Add a numbered file to `migrations/changes/` and list it in `root-changelog.yaml`. Never edit a changeset that has already been applied. Databases created from this project's earlier SQLAlchemy models upgrade with the same `liquibase update` command and keep their rows.

LangGraph creates and upgrades its own `checkpoint*` tables when the worker starts. Liquibase manages every other table.

## Development

```bash
uv run ruff check .
uv run mypy app
```

CI runs both and applies and rolls back every migration. It also starts the app with Docker Compose and on a four-machine Kubernetes cluster, then kills parts of each to check that the app survives.

The `Daily Commit` workflow adds one trailing space to 10 to 20 random files, and the next run removes it. `.github/daily-commit-state.json` records which files currently have the space.
 