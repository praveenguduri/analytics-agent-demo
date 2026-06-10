# PostgreSQL

Northwind tables live in `public`. Session and audit tables live in
`agent_runtime`.

`migrations/003_analytical_role.sql` creates `northwind_agent_readonly`.
Analytical statements switch to this role inside read-only transactions.

Verify locally:

```bash
python scripts/apply_migrations.py
RUN_INTEGRATION=1 pytest tests/integration/test_postgres.py
```
