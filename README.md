# Northwind AI-on-BI Agent

Governed AI-on-BI agent and stakeholder demo for the Northwind domain.

## Backend

```bash
source .venv/bin/activate
pip install -e '.[dev]'
python -m northwind_agent
```

Health endpoints:

- `GET /api/v1/health/live`
- `GET /api/v1/health/ready`

Agent endpoints:

- `POST /api/v1/chat`
- `GET /api/v1/traces/{trace_id}`
- `GET /api/v1/traces/{trace_id}/policies`
- `GET /api/v1/sessions/{session_id}`

Load or reset the Northwind PostgreSQL dataset:

```bash
python scripts/load_northwind.py
```

Apply application-owned session and audit migrations:

```bash
python scripts/apply_migrations.py
```

This also creates the non-login `northwind_agent_readonly` role used for every
analytical SQL transaction.

Validate, compile, publish, and verify the current ontology release:

```bash
python scripts/compile_ontology.py
```

Refresh PostgreSQL physical metadata in Neo4j:

```bash
python scripts/enrich_catalog.py
```

Run the executable golden-question evaluation:

```bash
python scripts/run_evaluation.py
```

Run the governed MCP server over stdio:

```bash
python scripts/run_mcp_server.py
```

Run backend checks:

```bash
ruff check .
mypy src tests
pytest
```

## Frontend

```bash
cd frontend
npm install
npm run dev
```

The analysis workspace is available at `http://127.0.0.1:5173` and proxies API
requests to the backend on port 8000.

Build and audit the production bundle:

```bash
cd frontend
npm run build
npm audit --omit=dev
```

## Stakeholder demo

Prepare governed runtime state:

```bash
python scripts/bootstrap.py
```

Reset sessions, traces, ontology, and catalog enrichment:

```bash
python scripts/reset_demo.py
```

Start the backend and frontend together:

```bash
python scripts/run_demo.py
```

The walkthrough and recovery notes are in
[`docs/demo-operator-guide.md`](docs/demo-operator-guide.md).

## Container deployment

```bash
docker compose -f infrastructure/docker-compose.yaml up --build
```

See [`docs/deployment.md`](docs/deployment.md), [`docs/architecture.md`](docs/architecture.md),
and [`docs/operator-guide.md`](docs/operator-guide.md).
