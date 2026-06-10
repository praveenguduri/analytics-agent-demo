# Architecture

## Runtime flow

1. FastAPI accepts a bounded chat request and creates a trace identifier.
2. Input policy blocks destructive, restricted-data, and injection requests.
3. Session context is loaded from `agent_runtime.session_context`.
4. Follow-up extraction uses deterministic fast paths for unambiguous commands
   and structured model output for richer references.
5. A typed operation validator checks every proposed metric and dimension
   against the runtime registry, then deterministically edits the prior query.
6. New requests resolve RDF/SKOS terms through the active Neo4j projection.
7. The planner creates a typed plan and semantic query from governed identifiers.
8. The SQL compiler selects approved mappings and join paths.
9. SQLGlot validates one bounded `SELECT` statement.
10. PostgreSQL executes inside a read-only transaction after switching to
   `northwind_agent_readonly`.
11. The response composer uses query rows, definitions, and disclosures.
12. Langfuse receives spans while PostgreSQL stores a durable terminal audit row.

## Authority model

| Source | Authority | Purpose |
|---|---|---|
| RDF/SKOS/SHACL | Governed | Business terminology, definitions, policies |
| YAML mappings | Governed | Metrics, dimensions, joins, sensitive fields |
| Neo4j ontology projection | Governed runtime | Fast resolution and expansion |
| PostgreSQL catalog projection | Advisory | Row estimates, indexes, partitions |
| Session context | Request-scoped | Prior query, filters, presentation |
| Model output | Untrusted proposal | Intent and typed follow-up operation extraction |

Catalog hints may adjust execution timeouts. They cannot change metrics, filters,
definitions, joins, or business meaning.

## PostgreSQL boundary

The configured connection identity owns application lifecycle work, session
context, and audit records. Analytical SQL always executes with:

```sql
BEGIN READ ONLY;
SET LOCAL ROLE northwind_agent_readonly;
```

The role is non-login, non-superuser, and has `SELECT` on `public` tables with
write privileges explicitly revoked. Readiness reports PostgreSQL as down when
this role is missing or write-capable.

## Error boundary

Agent failures return a stable envelope:

```json
{
  "error": {
    "code": "unsupported_or_ambiguous_request",
    "message": "I could not form one governed analysis from that request.",
    "trace_id": "…",
    "retryable": false
  }
}
```

Planning failures return `422`, dependency failures return retryable `503`, and
unexpected failures return a sanitized `500`. The detailed failure remains in
the durable audit record.

## Deployment topology

The Compose deployment includes:

- Nginx-hosted React frontend
- FastAPI backend
- Northwind PostgreSQL
- Neo4j
- Langfuse v3 web and worker
- Langfuse PostgreSQL, ClickHouse, Redis, and MinIO

The model endpoint remains external and defaults to
`http://host.docker.internal:8080/v1`.

## Current boundaries

- Northwind is an architecture demonstration dataset.
- The ontology supports the governed priority set, not arbitrary BI.
- Follow-up merging supports typed filter, period, metric, grouping, result-limit,
  and presentation operations. Ambiguous references return a clarification
  question and invented semantic identifiers are rejected.
- The deployment is single-host and has no high-availability guarantees.
- Authentication and user authorization are outside the agreed current scope.
