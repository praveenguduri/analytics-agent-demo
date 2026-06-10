# Operator Guide

## Local processes

```bash
source .venv/bin/activate
python scripts/bootstrap.py
python scripts/run_demo.py
```

Endpoints:

- Application: `http://127.0.0.1:5173`
- API: `http://127.0.0.1:8000/api/v1`
- Readiness: `http://127.0.0.1:8000/api/v1/health/ready`
- Langfuse: configured by `LANGFUSE_HOST`

## Clean demo state

Clear sessions and audit records, then rebuild the ontology and catalog:

```bash
python scripts/reset_demo.py
```

Also reload all Northwind public tables:

```bash
python scripts/reset_demo.py --reload-data
```

## Release checks

```bash
ruff check .
mypy src
pytest
python scripts/run_evaluation.py
cd frontend && npm run build && npm audit --omit=dev
```

Service-backed tests:

```bash
RUN_INTEGRATION=1 pytest tests/integration
RUN_E2E=1 pytest tests/e2e
```

## Health interpretation

- `postgres` down with `PermissionError`: apply migrations and verify
  `northwind_agent_readonly` has no public-table writes.
- `neo4j` down: verify Bolt connectivity and credentials, then run
  `python scripts/compile_ontology.py`.
- `model` down: verify the OpenAI-compatible endpoint and model name.
- `langfuse` down: analysis remains possible, but readiness is degraded and
  external traces will not be delivered.

## Request failures

The frontend displays the sanitized message and trace ID. Use:

```text
GET /api/v1/traces/{trace_id}
```

`422` means the request needs clearer governed meaning. `503` is retryable.
`500` indicates a safe terminal failure that requires trace inspection.

## Recovery

1. Check `/health/ready`.
2. Restart the affected service.
3. Run `python scripts/bootstrap.py`.
4. Run the failing golden or stakeholder case again.
5. Use `reset_demo.py` only when session or dataset state must be cleared.
