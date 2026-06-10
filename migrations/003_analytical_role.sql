DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_roles WHERE rolname = 'northwind_agent_readonly'
    ) THEN
        CREATE ROLE northwind_agent_readonly
            NOLOGIN
            NOSUPERUSER
            NOCREATEDB
            NOCREATEROLE
            NOINHERIT
            NOREPLICATION;
    END IF;
END
$$;

REVOKE ALL ON SCHEMA public FROM northwind_agent_readonly;
GRANT USAGE ON SCHEMA public TO northwind_agent_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO northwind_agent_readonly;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER
    ON ALL TABLES IN SCHEMA public
    FROM northwind_agent_readonly;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT ON TABLES TO northwind_agent_readonly;
