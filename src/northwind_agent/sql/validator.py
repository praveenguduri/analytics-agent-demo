"""AST-based SQL policy validation."""

from sqlglot import exp, parse
from sqlglot.errors import ParseError

from northwind_agent.sql.models import SqlPolicy, SqlValidationResult


class SqlValidationError(ValueError):
    """Raised when SQL violates the read-only analytical policy."""


def _is_ordered_output_reference(
    column: exp.Column,
    root: exp.Select,
    output_aliases: set[str],
) -> bool:
    parent = column.parent
    while parent is not None and parent is not root:
        if isinstance(parent, exp.Order):
            return column.name in output_aliases
        parent = parent.parent
    return False


def validate_sql(statement: str, policy: SqlPolicy) -> SqlValidationResult:
    """Parse PostgreSQL SQL and enforce an explicit analytical allowlist."""

    try:
        expressions = parse(statement, read="postgres")
    except ParseError as exc:
        raise SqlValidationError(f"SQL parse failed: {exc}") from exc
    if len(expressions) != 1 or not isinstance(expressions[0], exp.Select):
        raise SqlValidationError("Exactly one SELECT statement is allowed")
    expression = expressions[0]
    cte_names = {cte.alias_or_name for cte in expression.find_all(exp.CTE)}

    if next(expression.find_all(exp.Star), None) is not None:
        raise SqlValidationError("Wildcard selection is not allowed")

    tables: set[str] = set()
    table_names: set[str] = set()
    for table in expression.find_all(exp.Table):
        schema = table.db
        if not schema:
            if table.name in cte_names:
                table_names.add(table.name)
                continue
            raise SqlValidationError(f"Table must be schema-qualified: {table.name}")
        qualified = f"{schema}.{table.name}"
        if schema not in policy.allowed_schemas or qualified not in policy.allowed_tables:
            raise SqlValidationError(f"Table is not allowed: {qualified}")
        tables.add(qualified)
        table_names.add(table.name)
    if not tables:
        raise SqlValidationError("At least one approved table is required")

    columns: set[str] = set()
    output_aliases = {
        select_expression.alias_or_name
        for select_expression in expression.expressions
        if select_expression.alias_or_name
    }
    restricted_short = {
        ".".join(column.split(".")[-2:])
        for column in policy.restricted_columns
    }
    for column in expression.find_all(exp.Column):
        if not column.table:
            if _is_ordered_output_reference(column, expression, output_aliases):
                continue
            raise SqlValidationError(
                f"Source column must be table-qualified: {column.name}"
            )
        qualified = f"{column.table}.{column.name}"
        if column.table not in table_names and column.table not in cte_names:
            raise SqlValidationError(f"Unknown column qualifier: {column.table}")
        if qualified in restricted_short:
            raise SqlValidationError(f"Restricted column requested: {qualified}")
        columns.add(qualified)

    for function in expression.find_all(exp.Anonymous):
        function_name = function.name.upper()
        if function_name not in policy.allowed_functions:
            raise SqlValidationError(f"Function is not allowed: {function_name}")

    limit_expression = expression.args.get("limit")
    if not isinstance(limit_expression, exp.Limit):
        raise SqlValidationError("A row limit is required")
    limit_value = limit_expression.expression
    if not isinstance(limit_value, exp.Literal) or not limit_value.is_int:
        raise SqlValidationError("Row limit must be an integer literal")
    row_limit = int(limit_value.this)
    if row_limit > policy.max_rows:
        raise SqlValidationError(
            f"Row limit {row_limit} exceeds policy maximum {policy.max_rows}"
        )

    return SqlValidationResult(
        valid=True,
        tables=tables,
        columns=columns,
        row_limit=row_limit,
    )
