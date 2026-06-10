# Migrations

Apply migrations in lexical order with:

```bash
python scripts/apply_migrations.py
```

Application-owned tables live in the `agent_runtime` schema so analytical
Northwind tables can remain read-only to the agent.
