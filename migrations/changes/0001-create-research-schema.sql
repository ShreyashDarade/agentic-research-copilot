--liquibase formatted sql

-- Baseline schema. The preconditions mark a changeset as already run when its object exists,
-- so the same `liquibase update` works on an empty database and on one built by Alembic.

--changeset research-copilot:0001-type-research-run-status
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE n.nspname = current_schema() AND t.typname = 'research_run_status'
CREATE TYPE research_run_status AS ENUM ('queued', 'running', 'awaiting_approval', 'completed', 'rejected', 'failed');
--rollback DROP TYPE research_run_status;

--changeset research-copilot:0001-type-source-type
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE n.nspname = current_schema() AND t.typname = 'source_type'
CREATE TYPE source_type AS ENUM ('url', 'pdf', 'synthetic');
--rollback DROP TYPE source_type;

--changeset research-copilot:0001-type-claim-status
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE n.nspname = current_schema() AND t.typname = 'claim_status'
CREATE TYPE claim_status AS ENUM ('supported', 'weakly_supported', 'unsupported');
--rollback DROP TYPE claim_status;

--changeset research-copilot:0001-table-research-runs
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'research_runs'
CREATE TABLE research_runs (
    id varchar(64) PRIMARY KEY,
    topic varchar(500) NOT NULL,
    constraints text,
    status research_run_status NOT NULL,
    plan jsonb NOT NULL,
    draft_report text,
    final_report text,
    error_message text,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);
--rollback DROP TABLE research_runs;

--changeset research-copilot:0001-table-sources
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'sources'
CREATE TABLE sources (
    id varchar(64) PRIMARY KEY,
    run_id varchar(64) NOT NULL REFERENCES research_runs (id) ON DELETE CASCADE,
    source_type source_type NOT NULL,
    title varchar(500) NOT NULL,
    url varchar(1000),
    checksum varchar(128),
    metadata jsonb NOT NULL,
    created_at timestamptz NOT NULL
);
CREATE INDEX ix_sources_run_id ON sources (run_id);
--rollback DROP TABLE sources;

--changeset research-copilot:0001-table-claims
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'claims'
CREATE TABLE claims (
    id varchar(64) PRIMARY KEY,
    run_id varchar(64) NOT NULL REFERENCES research_runs (id) ON DELETE CASCADE,
    text text NOT NULL,
    status claim_status NOT NULL,
    evidence jsonb NOT NULL,
    created_at timestamptz NOT NULL
);
CREATE INDEX ix_claims_run_id ON claims (run_id);
--rollback DROP TABLE claims;

--changeset research-copilot:0001-table-approvals
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'approvals'
CREATE TABLE approvals (
    id varchar(64) PRIMARY KEY,
    run_id varchar(64) NOT NULL REFERENCES research_runs (id) ON DELETE CASCADE,
    approved boolean NOT NULL,
    reviewer varchar(255) NOT NULL,
    notes text,
    created_at timestamptz NOT NULL
);
CREATE INDEX ix_approvals_run_id ON approvals (run_id);
--rollback DROP TABLE approvals;

--changeset research-copilot:0001-table-reports
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = 'reports'
CREATE TABLE reports (
    id varchar(64) PRIMARY KEY,
    run_id varchar(64) NOT NULL REFERENCES research_runs (id) ON DELETE CASCADE,
    markdown text NOT NULL,
    report_type varchar(100) NOT NULL,
    created_at timestamptz NOT NULL
);
CREATE INDEX ix_reports_run_id ON reports (run_id);
--rollback DROP TABLE reports;
