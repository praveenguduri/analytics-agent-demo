"""Metric grain compatibility checks."""

from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.semantic.query import SemanticQuery


class GrainValidationError(ValueError):
    """Raised when a semantic query has incompatible grains."""


def validate_grain(query: SemanticQuery, registry: SchemaRegistry) -> None:
    """Validate that all requested dimensions have governed mappings."""

    if query.metric_iri not in registry.metrics:
        raise GrainValidationError(f"Unknown metric: {query.metric_iri}")
    unknown_dimensions = set(query.dimension_iris) - registry.dimensions.keys()
    unknown_dimensions.update(
        filter_.dimension_iri
        for filter_ in query.filters
        if filter_.dimension_iri not in registry.dimensions
    )
    if unknown_dimensions:
        raise GrainValidationError(
            f"Unknown dimensions: {sorted(unknown_dimensions)}"
        )
