--liquibase formatted sql

--changeset research-copilot:0005-run-status-plan-review-and-cancelled
ALTER TYPE research_run_status ADD VALUE IF NOT EXISTS 'awaiting_plan_review';
ALTER TYPE research_run_status ADD VALUE IF NOT EXISTS 'cancelled';
ALTER TYPE source_type ADD VALUE IF NOT EXISTS 'file';
--rollback empty

--changeset research-copilot:0005-research-runs-options-usage-evidence
ALTER TABLE research_runs
    ADD COLUMN options jsonb NOT NULL DEFAULT '{}',
    ADD COLUMN token_usage jsonb NOT NULL DEFAULT '{}',
    ADD COLUMN evidence jsonb NOT NULL DEFAULT '[]',
    ADD COLUMN share_token varchar(64) UNIQUE;
--rollback ALTER TABLE research_runs DROP COLUMN options, DROP COLUMN token_usage, DROP COLUMN evidence, DROP COLUMN share_token;

--changeset research-copilot:0005-approvals-decision
ALTER TABLE approvals ADD COLUMN decision varchar(16);
UPDATE approvals SET decision = CASE WHEN approved THEN 'approve' ELSE 'reject' END;
ALTER TABLE approvals
    ALTER COLUMN decision SET NOT NULL,
    ADD CONSTRAINT ck_approvals_decision CHECK (decision IN ('approve', 'reject', 'revise')),
    DROP COLUMN approved;
--rollback ALTER TABLE approvals ADD COLUMN approved boolean;
--rollback UPDATE approvals SET approved = (decision = 'approve');
--rollback ALTER TABLE approvals ALTER COLUMN approved SET NOT NULL, DROP COLUMN decision;

--changeset research-copilot:0005-table-uploaded-files
CREATE TABLE uploaded_files (
    id varchar(64) PRIMARY KEY,
    run_id varchar(64) REFERENCES research_runs (id) ON DELETE CASCADE,
    name varchar(255) NOT NULL,
    content_type varchar(100) NOT NULL,
    content bytea NOT NULL,
    created_at timestamptz NOT NULL
);
CREATE INDEX ix_uploaded_files_run_id ON uploaded_files (run_id);
--rollback DROP TABLE uploaded_files;

--changeset research-copilot:0005-table-follow-ups
CREATE TABLE follow_ups (
    id varchar(64) PRIMARY KEY,
    run_id varchar(64) NOT NULL REFERENCES research_runs (id) ON DELETE CASCADE,
    question text NOT NULL,
    answer text,
    evidence jsonb NOT NULL DEFAULT '[]',
    error_message text,
    created_at timestamptz NOT NULL
);
CREATE INDEX ix_follow_ups_run_id ON follow_ups (run_id);
--rollback DROP TABLE follow_ups;
