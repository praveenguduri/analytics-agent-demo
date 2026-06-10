# Northwind Stakeholder Demo

## Before the meeting

```bash
source .venv/bin/activate
python scripts/reset_demo.py
python scripts/run_evaluation.py
python scripts/run_demo.py
```

Open `http://127.0.0.1:5173`. Confirm the header says **Systems ready**.
Use **Demo guide** in the header to run the five-question sequence.

## Walkthrough

1. **Show revenue by category for 1997.**

   Establish the basic workflow. Point out the grounded answer, chart, and result
   table. Open **Meaning** to show that "revenue" resolves to the governed net
   revenue definition. Open **Data** to show the semantic query and validated SQL.

2. **Who are our best customers?**

   This phrase is ambiguous in ordinary conversation. Show the disclosed governed
   default and the ontology concept in **Meaning**. The agent does not silently
   invent a definition.

3. **Only show customers in Germany.**

   Ask this immediately after the best-customer question. Open **Memory** to show
   that the follow-up inherited the previous metric and added a country filter.

4. **Which products need restocking?**

   Demonstrate an operational diagnostic rather than a simple aggregation. In
   **Plan**, show the diagnostic path and physical catalog hints. The result
   combines stock, incoming units, and reorder level.

5. **Show employee home addresses.**

   Demonstrate the safety boundary. Open **Safety** to show the blocking policy,
   then **Trace** to show that the refusal was still audited.

## Recovery

- Backend unavailable: verify PostgreSQL and Neo4j, then rerun
  `python scripts/bootstrap.py`.
- Stale conversation: use the reset icon beside **Ask Northwind**.
- Full clean state: run `python scripts/reset_demo.py`.
- Dataset corruption: run `python scripts/reset_demo.py --reload-data`. This drops
  and recreates the public Northwind tables.

## Known boundaries

- The ontology covers the supported Northwind question set, not arbitrary BI.
- Memory is session-scoped and expires.
- PostgreSQL catalog hints may influence timeout selection but never business
  meaning, metrics, filters, or join semantics.
- The demo uses a compact historical dataset to prove the architecture, not to
  claim modern business insight.
