ALTER TABLE agent_runtime.request_audit
    ADD COLUMN IF NOT EXISTS technical_flow jsonb;
