"""Semantic-query-to-SQL compiler."""

import re

from northwind_agent.data.schema_registry import SchemaRegistry
from northwind_agent.semantic.query import FilterOperator, SemanticQuery
from northwind_agent.sql.grain import validate_grain
from northwind_agent.sql.joins import select_join_path
from northwind_agent.sql.models import CompiledQuery

IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")


class SqlCompilationError(ValueError):
    """Raised when a semantic query cannot be compiled safely."""


def _identifier(value: str) -> str:
    if not IDENTIFIER.fullmatch(value):
        raise SqlCompilationError(f"Unsafe SQL identifier: {value}")
    return value


def _qualified_field(schema: str, field: str) -> str:
    del schema
    if field.count(".") != 1:
        raise SqlCompilationError(
            f"Governed field must use table.column form: {field}"
        )
    table, column = field.split(".", maxsplit=1)
    return f"{_identifier(table)}.{_identifier(column)}"


def compile_sql(query: SemanticQuery, registry: SchemaRegistry) -> CompiledQuery:
    """Compile only governed semantic identifiers into parameterized SQL."""

    validate_grain(query, registry)
    metric = registry.metrics[query.metric_iri]
    dimensions = [registry.dimensions[iri] for iri in query.dimension_iris]
    filter_dimensions = [
        registry.dimensions[filter_.dimension_iri] for filter_ in query.filters
    ]

    required_tables = set(metric.required_tables)
    for dimension in [*dimensions, *filter_dimensions]:
        required_tables.update(dimension.required_tables)

    root_table = metric.required_tables[0]
    join_path = select_join_path(root_table, required_tables, registry.joins)
    schema = _identifier(metric.source_schema)

    select_parts: list[str] = []
    group_parts: list[str] = []
    output_columns: list[str] = []
    for dimension in dimensions:
        expression = _qualified_field(dimension.source_schema, dimension.field)
        alias = _identifier(dimension.grain)
        select_parts.append(f"{expression} AS {alias}")
        group_parts.append(expression)
        output_columns.append(alias)

    metric_alias = _identifier(metric.expression_id.removesuffix("_expression"))
    select_parts.append(f"{metric.expression} AS {metric_alias}")
    output_columns.append(metric_alias)

    statement = [
        f"SELECT {', '.join(select_parts)}",
        f"FROM {schema}.{_identifier(root_table)}",
    ]
    joined_tables = {root_table}
    pending = list(join_path)
    while pending:
        progress = False
        for join in pending[:]:
            if join.left_table in joined_tables and join.right_table not in joined_tables:
                source, target = join.left_table, join.right_table
                source_columns, target_columns = join.left_columns, join.right_columns
            elif join.right_table in joined_tables and join.left_table not in joined_tables:
                source, target = join.right_table, join.left_table
                source_columns, target_columns = join.right_columns, join.left_columns
            else:
                continue
            conditions = " AND ".join(
                f"{_identifier(source)}.{_identifier(source_column)} = "
                f"{_identifier(target)}.{_identifier(target_column)}"
                for source_column, target_column in zip(
                    source_columns, target_columns, strict=True
                )
            )
            statement.append(
                f"{join.join_type.upper()} JOIN {schema}.{_identifier(target)} ON {conditions}"
            )
            joined_tables.add(target)
            pending.remove(join)
            progress = True
        if not progress:
            raise SqlCompilationError("Could not order the governed join path")

    parameters: list[object] = []
    where_parts: list[str] = []
    if query.time_range is not None:
        if metric.default_time_field == "none":
            raise SqlCompilationError(
                f"Metric does not support time filtering: {metric.iri}"
            )
        time_field = _qualified_field(metric.source_schema, metric.default_time_field)
        parameters.extend([query.time_range.start, query.time_range.end])
        where_parts.extend(
            [
                f"{time_field} >= $1",
                f"{time_field} < $2",
            ]
        )
    for filter_ in query.filters:
        if filter_.operator is not FilterOperator.EQUALS:
            raise SqlCompilationError(f"Unsupported filter operator: {filter_.operator}")
        dimension = registry.dimensions[filter_.dimension_iri]
        parameters.append(filter_.value)
        where_parts.append(
            f"{_qualified_field(dimension.source_schema, dimension.field)} = "
            f"${len(parameters)}"
        )
    if where_parts:
        statement.append(f"WHERE {' AND '.join(where_parts)}")
    if group_parts:
        statement.append(f"GROUP BY {', '.join(group_parts)}")

    sort_parts: list[str] = []
    for sort in query.sort:
        if sort.field not in output_columns:
            raise SqlCompilationError(f"Unknown sort field: {sort.field}")
        sort_parts.append(f"{_identifier(sort.field)} {sort.direction.value.upper()}")
    if not sort_parts:
        sort_parts.append(f"{metric_alias} DESC")
    statement.append(f"ORDER BY {', '.join(sort_parts)}")
    statement.append(f"LIMIT {query.limit}")

    return CompiledQuery(
        statement="\n".join(statement),
        parameters=parameters,
        required_tables={f"{schema}.{table}" for table in required_tables},
        output_columns=output_columns,
    )


def compile_dimension_values(
    dimension_iri: str,
    registry: SchemaRegistry,
    *,
    limit: int = 200,
) -> CompiledQuery:
    """Compile a bounded distinct-value query for one governed dimension."""

    if dimension_iri not in registry.dimensions:
        raise SqlCompilationError(
            f"Unknown governed dimension: {dimension_iri}"
        )
    dimension = registry.dimensions[dimension_iri]
    table, _column = dimension.field.split(".", maxsplit=1)
    schema = _identifier(dimension.source_schema)
    field = _qualified_field(dimension.source_schema, dimension.field)
    alias = _identifier(dimension.grain)
    statement = "\n".join(
        [
            f"SELECT DISTINCT {field} AS {alias}",
            f"FROM {schema}.{_identifier(table)}",
            f"WHERE {field} IS NOT NULL",
            f"ORDER BY {alias} ASC",
            f"LIMIT {limit}",
        ]
    )
    return CompiledQuery(
        statement=statement,
        required_tables={f"{schema}.{table}"},
        output_columns=[alias],
    )
