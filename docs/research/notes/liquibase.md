# Liquibase (Community) instead of Alembic: Python 3.12+ / SQLAlchemy 2 async / PostgreSQL (state as of 2026-12-23)

## 1. Latest release, license, drivers, Java

### Takeaway
Latest is Liquibase Community 5.0.5 (2026-12-09), licensed FSL-1.1-ALv2 (source-available, not OSI open source; each version becomes Apache 2.0 after 2 years). It is free for migrating your own application's database, but ships **no PostgreSQL JDBC driver**, so you must add one.

### Cited Findings
- 5.0.5 is the latest release, dated 9 Dec 2026. — [Download page](https://www.liquibase.com/download-community), [GitHub releases](https://github.com/liquibase/liquibase/releases)
- Docker tags `5.0.5`, `5.0`, `latest`, `5.0.5-alpine` were pushed 2026-12-09. — [Docker Hub tags API](https://hub.docker.com/v2/repositories/liquibase/liquibase/tags?page_size=20&ordering=last_updated)
- License of v5.0.5: "Functional Source License, Version 1.1, ALv2 Future License". Permitted purpose = anything except a "Competing Use" (offering the software, or a substitute/equivalent, in a commercial product or service). Internal use is listed as permitted. Apache 2.0 grant takes effect on the second anniversary of each release. — [LICENSE.txt @ v5.0.5](https://raw.githubusercontent.com/liquibase/liquibase/v5.0.5/LICENSE.txt)
- 4.x stays Apache 2.0. Last 4.x line is 4.33.0. — [liquibase/docker README](https://github.com/liquibase/docker), [Docker Hub tags](https://hub.docker.com/v2/repositories/liquibase/liquibase/tags?page_size=20&ordering=last_updated)
- 5.0 ships without drivers/extensions. Java 17 is the minimum. `liquibase lpm` is the integrated package manager. Commercial edition is distributed separately (`liquibase/liquibase-secure`). — [5.0 release notes](https://docs.liquibase.com/community/release-notes/5-0)
- Verified by downloading and listing `liquibase-5.0.5.tar.gz` (8.8 MB): `internal/lib` holds commons-*, liquibase-core, opencsv, snakeyaml, picocli, h2; `lib/` holds only a README and shell completion scripts. No postgresql jar. — [release asset](https://github.com/liquibase/liquibase/releases/download/v5.0.5/liquibase-5.0.5.tar.gz)
- Official Community image: add the driver with `RUN lpm add postgresql --global` (or mount jars into `/liquibase/lib`). — [liquibase/docker](https://github.com/liquibase/docker)
- The image is based on `eclipse-temurin:21-jre-noble`, runs as user `liquibase` (1001), and installs no JDBC drivers. — [Dockerfile (main)](https://raw.githubusercontent.com/liquibase/docker/main/Dockerfile)
- The entrypoint honours only `INSTALL_MYSQL`. `INSTALL_POSTGRESQL` does nothing in the official image (it is a Docker Hardened Images feature). — [docker-entrypoint.sh](https://raw.githubusercontent.com/liquibase/docker/main/docker-entrypoint.sh)
- The lpm registry's newest `postgresql` entry is 42.7.14. — [lpm packages.json](https://raw.githubusercontent.com/liquibase/liquibase-package-manager/master/internal/app/packages.json). Newest pgJDBC itself is 42.7.15. — [pgJDBC download](https://jdbc.postgresql.org/download/)
- 5.0.5 images include lpm 0.3.9. — [GitHub releases](https://github.com/liquibase/liquibase/releases)
- Anonymous analytics are ON by default for the open-source edition; disable with `LIQUIBASE_ANALYTICS_ENABLED=false`. — [analytics-enabled](https://docs.liquibase.com/parameters/analytics-enabled.html)
- 5.0.4 added lockdown flags, all default `true`: `liquibase.allowExecuteCommand`, `allowCustomChange`, `allowSqlPrecondition`, `allowIncludeAllClasses`, `allowExternalChangelogPaths`, `allowParentDirectoryReferences`. — [5.0.4 release notes](https://docs.liquibase.com/community/release-notes/liquibase-community-5-0-4-release-notes)

### Inferences
- Running migrations for a research-copilot app is not a Competing Use, so FSL is free here. If the project policy requires OSI-approved licenses only, the fallback is 4.33.0 (Apache 2.0), at the cost of no newer fixes.
- Keep `allowSqlPrecondition` at its default, because the baseline below relies on SQL-check preconditions.

### Gaps
- The `Dockerfile` on `main` still reads 5.0.2 / lpm 0.3.3, although 5.0.5 images exist; the build-time Dockerfile for 5.0.5 was not retrieved (tag `v5.0.5` returned 404). Java 21 inside the 5.0.5 image is therefore inferred from `main`.
- `lpm add postgresql@42.7.14` version-pin syntax was not verified against lpm docs.

## 2. Changelog layout, naming, and PostgreSQL specifics

### Takeaway
Use a thin YAML root changelog with explicit `include` entries, plus formatted-SQL change files (one object/change per changeset). Formatted SQL handles ENUM, JSONB and `CREATE INDEX CONCURRENTLY` natively.

### Cited Findings
- A root changelog should only include other files, not hold changesets; keep changesets to one change each. — [Best practices](https://docs.liquibase.com/concepts/bestpractices.html)
- `includeAll` runs files in alphabetical order (including subdirectories), needs a naming strategy, and fails by default on a missing/empty directory (`errorIfMissingOrEmpty`). — [includeAll](https://docs.liquibase.com/concepts/changelogs/attributes/includeall.html)
- File path is part of changeset identity; `logicalFilePath` keeps identity stable when files move. — [includeAll](https://docs.liquibase.com/concepts/changelogs/attributes/includeall.html)
- Formatted SQL: first line `--liquibase formatted sql`; `--changeset author:id attr:value`; `--rollback <sql>`; attributes include `runInTransaction`, `splitStatements`, `endDelimiter`, `labels`, `context`, `dbms`, `failOnError`, `runOnChange`; `--comment:`; preconditions `--preconditions onFail:HALT onError:HALT` with `--precondition-sql-check expectedResult:0 SELECT ...` (only SQL-check is supported in formatted SQL). — [SQL format](https://docs.liquibase.com/concepts/changelogs/sql-format.html) (page is the Secure 5.1 edition of the docs)
- With `runInTransaction:false`, a mid-changeset failure can leave DATABASECHANGELOG inconsistent. — [runInTransaction](https://docs.liquibase.com/reference-guide/changelog-attributes/runintransaction)
- The native `createIndex` change does not express CONCURRENTLY; use raw SQL. — [forum](https://forum.liquibase.org/t/postgres-create-concurrently-index/5751)
- PostgreSQL: a value added with `ALTER TYPE ... ADD VALUE` cannot be used until that transaction commits; `IF NOT EXISTS` is supported. — [ALTER TYPE](https://www.postgresql.org/docs/current/sql-altertype.html)

### Inferences
Recommended layout (`include` over `includeAll`: order is explicit and reviewable):
```
db/
  Dockerfile                      # liquibase image + JDBC driver
  changelog/
    db.changelog-master.yaml
    changes/
      0001-create-research-schema.sql
      0002-drop-alembic-version.sql
```
`db/changelog/db.changelog-master.yaml`:
```yaml
databaseChangeLog:
  - include:
      file: changes/0001-create-research-schema.sql
      relativeToChangelogFile: true
  - include:
      file: changes/0002-drop-alembic-version.sql
      relativeToChangelogFile: true
```
Conventions: file `NNNN-verb-object.sql`; changeset id `NNNN-<object>`; author = a stable team handle (`app` below), never a personal name/email; never edit an applied changeset; use `labels` for ticket/release tags and `context` only for environment-specific data (e.g. `context:dev` seed rows).

Later changes, patterns:
```sql
--changeset app:0003-status-add-cancelled
ALTER TYPE research_run_status ADD VALUE IF NOT EXISTS 'cancelled';
--rollback empty
--   (PostgreSQL has no DROP VALUE; a real revert needs a type swap)

--changeset app:0004-ix-claims-status runInTransaction:false
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_claims_status ON claims (status);
--rollback DROP INDEX CONCURRENTLY IF EXISTS ix_claims_status;
```
- One statement per non-transactional changeset. A failed concurrent build leaves an INVALID index, and `IF NOT EXISTS` would then skip it silently: drop it manually before retrying.
- JSONB is just the column type in SQL; a GIN index is `CREATE INDEX ... USING gin (col)`.
- For PL/pgSQL bodies (`DO $$ ... $$`) set `splitStatements:false`.

### Gaps
- `--rollback empty` and rollback of a `runInTransaction:false` changeset were not checked against docs (from prior knowledge).
- Liquibase issue [#3806](https://github.com/liquibase/liquibase/issues/3806) reports "CREATE INDEX CONCURRENTLY cannot be executed within a pipeline"; whether it affects 5.0.5 is unconfirmed. Run the changeset against a real PostgreSQL before relying on it.

## 3. Adopting Liquibase on an Alembic-migrated database

### Takeaway
Either run `changelog-sync` once per existing database, or (better here) give each baseline changeset a `MARK_RAN` precondition so the same `update` works on fresh and existing databases, then drop `alembic_version` in a follow-up changeset.

### Cited Findings
- `changelog-sync` records changesets as executed without running them; `changelog-sync-sql` previews the SQL. — [changelog-sync](https://docs.liquibase.com/commands/utility/changelog-sync.html), [changelog-sync-sql](https://docs.liquibase.com/commands/utility/changelog-sync-sql.html)
- `generate-changelog` then `changelog-sync` is the documented adoption path for an existing database. — [implementation guide](https://docs.liquibase.com/community/implementation-guide-5-0/generate-changelog-from-existing-database)

### Inferences
The project has a single Alembic revision `20260620_0001` (read from git HEAD), so there is no partial-history problem. `0001-create-research-schema.sql`, transcribed from it (constraint names left to PostgreSQL defaults, as Alembic did; no server defaults, as in the original):
```sql
--liquibase formatted sql

--changeset app:0001-type-research-run-status
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM pg_type WHERE typname = 'research_run_status'
CREATE TYPE research_run_status AS ENUM ('queued','running','awaiting_approval','completed','rejected','failed');
--rollback DROP TYPE research_run_status;

--changeset app:0001-type-source-type
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM pg_type WHERE typname = 'source_type'
CREATE TYPE source_type AS ENUM ('url','pdf','synthetic');
--rollback DROP TYPE source_type;

--changeset app:0001-type-claim-status
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM pg_type WHERE typname = 'claim_status'
CREATE TYPE claim_status AS ENUM ('supported','weakly_supported','unsupported');
--rollback DROP TYPE claim_status;

--changeset app:0001-table-research-runs
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'research_runs'
CREATE TABLE research_runs (
  id            varchar(64)  PRIMARY KEY,
  topic         varchar(500) NOT NULL,
  constraints   text,
  status        research_run_status NOT NULL,
  plan          jsonb        NOT NULL,
  draft_report  text,
  final_report  text,
  error_message text,
  created_at    timestamptz  NOT NULL,
  updated_at    timestamptz  NOT NULL
);
--rollback DROP TABLE research_runs;

--changeset app:0001-table-sources
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'sources'
CREATE TABLE sources (
  id          varchar(64)  PRIMARY KEY,
  run_id      varchar(64)  NOT NULL REFERENCES research_runs(id) ON DELETE CASCADE,
  source_type source_type  NOT NULL,
  title       varchar(500) NOT NULL,
  url         varchar(1000),
  checksum    varchar(128),
  metadata    jsonb        NOT NULL,
  created_at  timestamptz  NOT NULL
);
CREATE INDEX ix_sources_run_id ON sources (run_id);
--rollback DROP TABLE sources;

--changeset app:0001-table-claims
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'claims'
CREATE TABLE claims (
  id         varchar(64)  PRIMARY KEY,
  run_id     varchar(64)  NOT NULL REFERENCES research_runs(id) ON DELETE CASCADE,
  text       text         NOT NULL,
  status     claim_status NOT NULL,
  evidence   jsonb        NOT NULL,
  created_at timestamptz  NOT NULL
);
CREATE INDEX ix_claims_run_id ON claims (run_id);
--rollback DROP TABLE claims;

--changeset app:0001-table-approvals
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'approvals'
CREATE TABLE approvals (
  id         varchar(64)  PRIMARY KEY,
  run_id     varchar(64)  NOT NULL REFERENCES research_runs(id) ON DELETE CASCADE,
  approved   boolean      NOT NULL,
  reviewer   varchar(255) NOT NULL,
  notes      text,
  created_at timestamptz  NOT NULL
);
CREATE INDEX ix_approvals_run_id ON approvals (run_id);
--rollback DROP TABLE approvals;

--changeset app:0001-table-reports
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'reports'
CREATE TABLE reports (
  id          varchar(64)  PRIMARY KEY,
  run_id      varchar(64)  NOT NULL REFERENCES research_runs(id) ON DELETE CASCADE,
  markdown    text         NOT NULL,
  report_type varchar(100) NOT NULL,
  created_at  timestamptz  NOT NULL
);
CREATE INDEX ix_reports_run_id ON reports (run_id);
--rollback DROP TABLE reports;
```
`0002-drop-alembic-version.sql`:
```sql
--liquibase formatted sql

--changeset app:0002-drop-alembic-version
DROP TABLE IF EXISTS alembic_version;
--rollback empty
```
- `MARK_RAN` checks existence only, not column shape. Run the drift check (section 5) once after adoption.
- Rolling back an adopted database would drop real tables, because MARK_RAN rows are rollback-eligible: take a backup, and `liquibase tag baseline` after adoption so rollbacks stop there.
- Before first real run: `liquibase update-sql` to preview.

### Gaps
- The SQL above has not been executed.

## 4. Running it: config, Compose, GitHub Actions

### Takeaway
Run a one-shot `migrate` Compose service built from the official image plus the driver, gate the app on `service_completed_successfully`, and use `liquibase/setup-liquibase@v3` (v3.0.0) in CI.

### Cited Findings
- Command options map to env vars `LIQUIBASE_COMMAND_URL`, `_USERNAME`, `_PASSWORD`, `_CHANGELOG_FILE`; global search path is `LIQUIBASE_SEARCH_PATH`. — [liquibase/docker](https://github.com/liquibase/docker), [env vars](https://docs.liquibase.com/parameters/working-with-command-parameters.html)
- `liquibase.properties` keys: `url`, `username`, `password`, `changeLogFile`, `liquibase.searchPath`; command-line arguments override the file. — [properties file](https://docs.liquibase.com/concepts/connections/creating-config-properties.html)
- Search path is a comma-separated list of base locations used for reading files; setting it replaces the default. — [search-path](https://docs.liquibase.com/parameters/search-path.html), [liquibase/docker](https://github.com/liquibase/docker)
- Entrypoint: with no explicit search path and a relative `*_FILE` value, it `cd`s into `/liquibase/changelog` and adds `--search-path=.`. — [docker-entrypoint.sh](https://raw.githubusercontent.com/liquibase/docker/main/docker-entrypoint.sh)
- `service_completed_successfully` waits for a one-off dependency to exit successfully; `service_healthy` waits for the healthcheck. — [Compose startup order](https://docs.docker.com/compose/how-tos/startup-order/)
- setup-liquibase latest is v3.0.0 (git tags `v3`, `v3.0.0`). Inputs: `version` (>= 4.32.0), `edition` (`community`|`secure`), optional `download-url-base`. Community 5 needs `liquibase lpm add postgresql --global --skip-existing`. — [setup-liquibase](https://github.com/liquibase/setup-liquibase), [releases](https://github.com/liquibase/setup-liquibase/releases)

### Inferences
`db/Dockerfile`:
```dockerfile
FROM liquibase/liquibase:5.0.5
RUN lpm add postgresql --global
```
Compose fragment (existing services are `postgres` with a healthcheck, db/user/password `research`):
```yaml
  migrate:
    build: ./db
    command: ["update"]
    environment:
      LIQUIBASE_COMMAND_URL: jdbc:postgresql://postgres:5432/research
      LIQUIBASE_COMMAND_USERNAME: research
      LIQUIBASE_COMMAND_PASSWORD: research
      LIQUIBASE_COMMAND_CHANGELOG_FILE: db.changelog-master.yaml
      LIQUIBASE_ANALYTICS_ENABLED: "false"
    volumes:
      - ./db/changelog:/liquibase/changelog:ro
    depends_on:
      postgres:
        condition: service_healthy

  api:   # the app service
    depends_on:
      migrate:
        condition: service_completed_successfully
```
- The app keeps `postgresql+asyncpg://...`; Liquibase needs the separate `jdbc:postgresql://...` form.

GitHub Actions job:
```yaml
  migrations:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16-alpine
        env: { POSTGRES_DB: research, POSTGRES_USER: research, POSTGRES_PASSWORD: research }
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U research" --health-interval 5s --health-retries 10
    env:
      LIQUIBASE_COMMAND_URL: jdbc:postgresql://localhost:5432/research
      LIQUIBASE_COMMAND_USERNAME: research
      LIQUIBASE_COMMAND_PASSWORD: research
      LIQUIBASE_COMMAND_CHANGELOG_FILE: db.changelog-master.yaml
      LIQUIBASE_SEARCH_PATH: db/changelog
      LIQUIBASE_ANALYTICS_ENABLED: "false"
    steps:
      - uses: actions/checkout@v4
      - uses: liquibase/setup-liquibase@v3
        with: { version: "5.0.5", edition: community }
      - run: liquibase lpm add postgresql --global --skip-existing
      - run: liquibase validate
      - run: liquibase update-testing-rollback
      - run: liquibase status --verbose
```
(`update-testing-rollback` = update, rollback, update again; standard command, from prior knowledge. Check current major versions of `actions/checkout` separately.)

Day-to-day: `docker compose run --rm migrate status --verbose` / `update-sql` / `rollback-count 1` / `tag v1` / `changelog-sync`.

### Gaps
- PostgreSQL docs currently label 19 as current ([source](https://www.postgresql.org/docs/current/sql-altertype.html)); Liquibase 5.0.5's tested PostgreSQL versions were not confirmed. The project uses `postgres:16-alpine`; upgrading needs a data-volume migration (and, from prior knowledge, the PG18+ image changed its volume path).

## 5. Drift detection without Alembic

### Takeaway
Framework-first option: build a throwaway reference database from `Base.metadata.create_all`, migrate a second one with Liquibase, and compare them with `liquibase diff` / `diff-changelog`. Community diff will not fail CI by itself and does not compare enum types or check constraints.

### Cited Findings
- Community `diff` takes `--url` and `--reference-url` (plus credentials); default types: columns, foreignkeys, indexes, primarykeys, tables, uniqueconstraints, views. — [Community diff](https://docs.liquibase.com/commands/community/diff.html)
- checkconstraints, functions, triggers, stored procedures are Secure-only diff types; diff does not check datatype length. No documented flag makes `diff` exit non-zero on differences. — [diff reference](https://docs.liquibase.com/reference-guide/database-inspection-change-tracking-and-utility-commands/diff)
- Third-party pure-Python alternative `dbconform` compares SQLAlchemy models with a live PostgreSQL/SQLite database (surfaced via search only; maturity not assessed). — [listing](https://hnshowcase.com/post/48555287/dbconform-stateless-schema-drift-repair-no-migration-history)
- Atlas can load SQLAlchemy schemas and detect drift (separate Go tool; free-tier/licence terms not checked). — [Atlas v0.18](https://atlasgo.io/blog/2024/01/09/atlas-v0-18)

### Inferences
CI sketch:
```bash
createdb ref   # second database on the same CI server
python -c "import asyncio; from sqlalchemy.ext.asyncio import create_async_engine as e; from app.db.models import Base
async def m():
    g = e('postgresql+asyncpg://research:research@localhost:5432/ref')
    async with g.begin() as c: await c.run_sync(Base.metadata.create_all)
    await g.dispose()
asyncio.run(m())"
liquibase update
liquibase --search-path=. diff-changelog \
  --changelog-file=drift.postgresql.sql \
  --reference-url=jdbc:postgresql://localhost:5432/ref \
  --reference-username=research --reference-password=research \
  --diff-types=tables,columns,indexes,primarykeys,foreignkeys,uniqueconstraints
if [ -f drift.postgresql.sql ] && grep -q '^-- *changeset' drift.postgresql.sql; then cat drift.postgresql.sql; exit 1; fi
```
(Note: `--search-path` is a global option and goes before the command; Liquibase's own tracking tables are expected to be excluded from diff.)
- Enum drift needs one extra check: compare `SELECT enum_range(NULL::research_run_status)` (and the other two) with the Python `StrEnum` values.
- A ~40-line script using `sqlalchemy.inspect` against the migrated database is the custom-code alternative; prefer the diff route first.
- `diff-changelog` output is also a way to draft new changesets after editing models (review by hand; it is not a full autogenerate).

### Gaps
- The grep gate and the no-difference output of `diff-changelog` were not executed; verify once with a deliberately drifted model before trusting it.
- Diff behaviour for server defaults, FK `ON DELETE` actions and VARCHAR length on PostgreSQL was not confirmed.
 