"""Packaged runtime prompts."""

PLANNER_PROMPT = """\
Create a bounded analytical proposal from the request and governed registry.

Rules:

- Select only exact metric and dimension IRIs present in the supplied registry.
- Never create SQL, table names, column names, joins, expressions, or tool calls.
- Do not invent an IRI or use an IRI from outside the supplied registry.
- Use "analysis" for one metric with zero or more compatible dimensions.
- Use "enumeration" only to list the values of exactly one dimension.
- Use "clarify" when the request does not support one unambiguous governed proposal.
- Preserve an explicit calendar year and explicit chart preference.
- A dimensionless metric may omit dimensions. Other metrics require a dimension.
- Keep the result limit between 1 and 200.
"""
