--liquibase formatted sql

--changeset research-copilot:0002-drop-alembic-version
DROP TABLE IF EXISTS alembic_version;
--rollback empty

-- `reports` duplicated research_runs.draft_report and final_report and was never written to.
-- It is kept if it unexpectedly holds rows.
--changeset research-copilot:0002-drop-unused-reports
--preconditions onFail:MARK_RAN onError:HALT
--precondition-sql-check expectedResult:0 SELECT count(*) FROM reports
DROP TABLE reports;
--rollback CREATE TABLE reports (id varchar(64) PRIMARY KEY, run_id varchar(64) NOT NULL REFERENCES research_runs (id) ON DELETE CASCADE, markdown text NOT NULL, report_type varchar(100) NOT NULL, created_at timestamptz NOT NULL);
--rollback CREATE INDEX ix_reports_run_id ON reports (run_id);
