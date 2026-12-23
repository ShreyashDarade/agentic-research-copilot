--liquibase formatted sql

--changeset research-copilot:0003-table-llm-connections
CREATE TABLE llm_connections (
    provider varchar(32) PRIMARY KEY CHECK (provider IN ('anthropic', 'openai', 'google')),
    encrypted_api_key text NOT NULL,
    api_key_hint varchar(8) NOT NULL,
    selected_model varchar(200),
    is_default boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);
CREATE UNIQUE INDEX uq_llm_connections_default ON llm_connections (is_default) WHERE is_default;
--rollback DROP TABLE llm_connections;

--changeset research-copilot:0003-research-runs-model-and-progress
ALTER TABLE research_runs
    ADD COLUMN llm_provider varchar(32),
    ADD COLUMN llm_model varchar(200),
    ADD COLUMN current_step varchar(100);
CREATE INDEX ix_research_runs_created_at ON research_runs (created_at DESC);
--rollback DROP INDEX ix_research_runs_created_at;
--rollback ALTER TABLE research_runs DROP COLUMN llm_provider, DROP COLUMN llm_model, DROP COLUMN current_step;
