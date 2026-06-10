# Langfuse

The Compose file follows the Langfuse v3 single-host topology: web, worker,
PostgreSQL, ClickHouse, Redis, and MinIO.

The backend emits request and span telemetry through the Langfuse SDK. Durable
terminal audit records remain in Northwind PostgreSQL, so audit lookup does not
depend on Langfuse ingestion latency.

Open `http://127.0.0.1:3000` for the container deployment.
