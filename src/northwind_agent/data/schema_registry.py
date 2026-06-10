"""Governed schema, column, sensitivity, and join registry."""

from pydantic import BaseModel

from northwind_agent.data.models import DatabaseCatalog
from northwind_agent.ontology.models import (
    DimensionMapping,
    JoinMapping,
    MappingBundle,
    MetricMapping,
)


class SchemaRegistryError(ValueError):
    """Raised when governed mappings do not match the live database."""


class SchemaRegistry(BaseModel):
    catalog: DatabaseCatalog
    metrics: dict[str, MetricMapping]
    dimensions: dict[str, DimensionMapping]
    joins: dict[str, JoinMapping]
    restricted_fields: set[str]


def _mapping_fields(mappings: MappingBundle) -> set[str]:
    fields = {
        f"{mapping.source_schema}.{mapping.field}"
        for mapping in mappings.dimensions
    }
    fields.update(
        f"{metric.source_schema}.{column}"
        for metric in mappings.metrics
        for column in metric.required_columns
    )
    schema = mappings.metrics[0].source_schema if mappings.metrics else "public"
    fields.update(
        f"{schema}.{join.left_table}.{column}"
        for join in mappings.joins
        for column in join.left_columns
    )
    fields.update(
        f"{schema}.{join.right_table}.{column}"
        for join in mappings.joins
        for column in join.right_columns
    )
    fields.update(
        f"{schema}.{field.field}"
        for field in mappings.sensitive_fields
    )
    return fields


def load_schema_registry(
    catalog: DatabaseCatalog,
    mappings: MappingBundle,
) -> SchemaRegistry:
    """Validate governed mappings against the live catalog."""

    tables = catalog.table_names()
    columns = catalog.column_names()
    missing_tables: set[str] = set()
    for metric in mappings.metrics:
        missing_tables.update(
            f"{metric.source_schema}.{table}"
            for table in metric.required_tables
            if f"{metric.source_schema}.{table}" not in tables
        )
    for dimension in mappings.dimensions:
        missing_tables.update(
            f"{dimension.source_schema}.{table}"
            for table in dimension.required_tables
            if f"{dimension.source_schema}.{table}" not in tables
        )
    missing_columns = _mapping_fields(mappings) - columns
    if missing_tables or missing_columns:
        raise SchemaRegistryError(
            f"Mappings do not match catalog; missing tables={sorted(missing_tables)}, "
            f"missing columns={sorted(missing_columns)}"
        )

    join_ids = {join.id for join in mappings.joins}
    missing_join_refs = {
        join_id
        for dimension in mappings.dimensions
        for join_id in dimension.joins
        if join_id not in join_ids
    }
    if missing_join_refs:
        raise SchemaRegistryError(
            f"Unknown governed join references: {sorted(missing_join_refs)}"
        )

    schema = mappings.metrics[0].source_schema if mappings.metrics else "public"
    return SchemaRegistry(
        catalog=catalog,
        metrics={metric.iri: metric for metric in mappings.metrics},
        dimensions={dimension.iri: dimension for dimension in mappings.dimensions},
        joins={join.id: join for join in mappings.joins if join.approved},
        restricted_fields={
            f"{schema}.{field.field}"
            for field in mappings.sensitive_fields
            if field.classification == "restricted"
        },
    )
