CREATE TABLE IF NOT EXISTS agent_runtime.request_audit (
    trace_id text PRIMARY KEY,
    session_id text,
    request_message text NOT NULL,
    status text NOT NULL,
    intent text,
    plan jsonb,
    sql_statement text,
    row_count integer,
    duration_ms double precision NOT NULL,
    error_type text,
    error_message text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS request_audit_session_created_idx
    ON agent_runtime.request_audit (session_id, created_at DESC);
