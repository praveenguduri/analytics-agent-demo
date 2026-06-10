# Container Deployment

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
