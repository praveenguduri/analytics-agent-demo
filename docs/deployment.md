# Container Deployment

## Cloud Run from source

Cloud Run source deployment detects the repository `Dockerfile`, builds it with
Cloud Build, stores the image in Artifact Registry, and deploys the resulting
revision. The Docker build compiles the Vite frontend and packages it into the
same FastAPI container.

The runtime container does not run migrations or publish the ontology during
cold starts. Prepare cloud data once from the repository after PostgreSQL and
Neo4j Aura credentials are present in `.env`:

```bash
.venv/bin/python scripts/bootstrap.py
```

Create the Cloud Run environment file:

```bash
cp deploy/cloud-run.env.yaml.example deploy/cloud-run.env.yaml
```

Use the Supabase **session pooler** URL on port `5432` for `POSTGRES_DSN`.
Supabase's direct free-tier endpoint is IPv6, while the shared session pooler
provides IPv4 and supports the persistent connections used by `asyncpg`.
Include `sslmode=require`.

Fill in Supabase, Neo4j Aura, OpenRouter, and Langfuse values, then deploy:

```bash
GCP_PROJECT_ID=your-project-id \
GCP_REGION=us-central1 \
./scripts/deploy_cloud_run.sh
```

The script enables Cloud Run, Cloud Build, and Artifact Registry APIs and
deploys a public service from the repository source. It uses one vCPU, 1 GiB
memory, zero minimum instances, two maximum instances, and a five-minute
request timeout.

`deploy/cloud-run.env.yaml` contains credentials and is excluded from Git and
the Docker build context. Cloud Run injects `PORT`; the API binds to that port
on `0.0.0.0`.

The deployed service has one public origin:

- `/` serves the stakeholder UI.
- `/api/v1/*` serves the FastAPI API.
- Opening the UI wakes a cold instance and its readiness request checks the
  backend dependencies.

## Start

From the repository root:

```bash
docker compose -f infrastructure/docker-compose.yaml up --build
```

The first start initializes Northwind, creates the analytical role, applies
application migrations, publishes the ontology, enriches the graph, and starts
the API.

Endpoints:

- Application: `http://127.0.0.1:5173`
- API: `http://127.0.0.1:8000`
- Langfuse: `http://127.0.0.1:3000`
- Neo4j Browser: `http://127.0.0.1:7474`

## Model endpoint

The default container setting expects an OpenAI-compatible server on the host:

```text
MODEL_BASE_URL=http://host.docker.internal:8080/v1
```

Override `MODEL_BASE_URL`, `MODEL_API_KEY`, and `MODEL_NAME` in the shell or a
Compose environment file when needed.

`LLM_PLANNER_ENABLED=true` keeps deterministic planning as the primary path and
enables the constrained LLM planner only when deterministic planning cannot
form one governed plan.

## Stop and reset

Stop containers while retaining data:

```bash
docker compose -f infrastructure/docker-compose.yaml down
```

Delete all container data and rebuild from source:

```bash
docker compose -f infrastructure/docker-compose.yaml down -v
docker compose -f infrastructure/docker-compose.yaml up --build
```

The volume-removal command deletes Northwind, Neo4j, and Langfuse container
data. It does not affect a separately running local installation.

## Capacity

The complete stack is intended for a development workstation or single demo VM.
Langfuse recommends at least four CPU cores and 16 GiB memory for its Compose
deployment. This topology does not provide high availability or backups.
