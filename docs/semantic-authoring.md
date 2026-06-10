# Semantic Authoring

## Source layout

- `ontology/vocabulary/*.ttl`: RDF/SKOS business vocabulary
- `ontology/shapes/*.ttl`: SHACL validation rules
- `ontology/policies/*.ttl`: ambiguity and governance policies
- `ontology/examples/*.ttl`: canonical question examples
- `mappings/metrics.yaml`: governed metric expressions
- `mappings/dimensions.yaml`: dimensions and physical fields
- `mappings/joins.yaml`: approved join graph
- `mappings/sensitive_fields.yaml`: restricted columns

## Adding a metric

1. Add the metric and calculation rule to the vocabulary.
2. Give it a preferred label, useful aliases, owner, version, status, definition,
   default time field, and rule relationship.
3. Add a metric mapping with required tables and columns.
4. Add canonical questions and golden evaluation cases.
5. Compile and publish:

```bash
python scripts/compile_ontology.py
```

## Adding a dimension

1. Add the entity or dimension to RDF/SKOS.
2. Add its governed physical field, grain, required tables, and approved join
   references to `mappings/dimensions.yaml`.
3. Add any new joins to `mappings/joins.yaml`.
4. Add SQL compilation and end-to-end assertions.

## Adding a diagnostic concept

Diagnostics require:

- A governed concept and rules in RDF
- A deterministic compiler in `sql/diagnostics.py`
- A planner branch
- Chart and response behavior
- Golden and adversarial cases

The model must not generate diagnostic SQL.

## Validation rules

Compilation fails when:

- SHACL validation fails
- A governed mapping references a missing table, field, or join
- Runtime identifiers are unsafe
- Conflicting exact terms cannot be resolved

PostgreSQL catalog nodes are advisory and must use `authority: catalog`. They
must never override ontology or mapping nodes.

## Versioning

Every publish creates a content-derived release identifier. Neo4j lookups use
only nodes linked to the singleton active release. Re-publishing identical
content is idempotent.
