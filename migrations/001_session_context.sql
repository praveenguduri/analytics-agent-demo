CREATE SCHEMA IF NOT EXISTS agent_runtime;

CREATE TABLE IF NOT EXISTS agent_runtime.session_context (
    session_id text PRIMARY KEY,
    last_semantic_query jsonb,
    last_diagnostic_type text,
    last_objective text NOT NULL,
    presentation jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS session_context_expires_at_idx
    ON agent_runtime.session_context (expires_at);
