# Neo4j

Neo4j stores the active compiled ontology and lower-authority PostgreSQL catalog
hints.

```bash
python scripts/compile_ontology.py
python scripts/enrich_catalog.py
RUN_INTEGRATION=1 pytest tests/integration/test_neo4j.py
```

Ontology releases are immutable. A singleton release pointer selects the active
projection.
