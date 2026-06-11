"""Semantic SQL compiler and validator tests."""

from datetime import date
from pathlib import Path

import pytest

from northwind_agent.data.models import CatalogColumn, DatabaseCatalog
from northwind_agent.data.schema_registry import SchemaRegistry, load_schema_registry
from northwind_agent.ontology.compiler import load_mapping_bundle
from northwind_agent.semantic.query import (
    SemanticFilter,
    SemanticSort,
    SortDirection,
    TimeRange,
    build_semantic_query,
)
from northwind_agent.sql.compiler import (
    SqlCompilationError,
    compile_dimension_values,
    compile_sql,
)
from northwind_agent.sql.diagnostics import (
    compile_declining_engagement,
    compile_product_restock_risk,
)
from northwind_agent.sql.models import SqlPolicy
from northwind_agent.sql.validator import SqlValidationError, validate_sql

ROOT = Path(__file__).resolve().parents[2]
NET_REVENUE = "https://example.com/northwind/NetRevenue"
CATEGORY = "https://example.com/northwind/Category"
PRODUCT_CATEGORY_COUNT = (
    "https://example.com/northwind/ProductCategoryCount"
)
PRODUCT_COUNT = "https://example.com/northwind/ProductCount"
UNITS_ON_ORDER = "https://example.com/northwind/UnitsOnOrder"
UNITS_IN_STOCK = "https://example.com/northwind/UnitsInStock"


def column(table: str, name: str, data_type: str = "integer") -> CatalogColumn:
    return CatalogColumn(
        schema_name="public",
        table_name=table,
        column_name=name,
        data_type=data_type,
        nullable=False,
        ordinal_position=1,
    )


def build_registry() -> SchemaRegistry:
    columns = [
        column("orders", "order_id"),
        column("orders", "customer_id", "character varying"),
        column("orders", "employee_id"),
        column("orders", "ship_via"),
        column("orders", "freight", "real"),
        column("orders", "order_date", "date"),
        column("order_details", "order_id"),
        column("order_details", "product_id"),
        column("order_details", "unit_price", "real"),
        column("order_details", "quantity", "smallint"),
        column("order_details", "discount", "real"),
        column("products", "product_id"),
        column("products", "category_id"),
        column("products", "supplier_id"),
        column("products", "product_name", "character varying"),
        column("products", "units_in_stock", "smallint"),
        column("products", "units_on_order", "smallint"),
        column("products", "reorder_level", "smallint"),
        column("products", "discontinued"),
        column("categories", "category_id"),
        column("categories", "category_name", "character varying"),
        column("customers", "customer_id", "character varying"),
        column("customers", "company_name", "character varying"),
        column("customers", "country", "character varying"),
        column("suppliers", "supplier_id"),
        column("suppliers", "company_name", "character varying"),
        column("employees", "employee_id"),
        column("employees", "last_name", "character varying"),
        column("employees", "address", "character varying"),
        column("employees", "home_phone", "character varying"),
        column("shippers", "shipper_id"),
        column("shippers", "company_name", "character varying"),
    ]
    return load_schema_registry(
        DatabaseCatalog(database_name="northwind", columns=columns),
        load_mapping_bundle(ROOT / "mappings"),
    )


def test_compile_revenue_by_category_for_1997() -> None:
    registry = build_registry()
    query = build_semantic_query(
        NET_REVENUE,
        [CATEGORY],
        time_range=TimeRange(start=date(1997, 1, 1), end=date(1998, 1, 1)),
        sort=[
            SemanticSort(
                field="net_revenue",
                direction=SortDirection.DESC,
            )
        ],
    )

    compiled = compile_sql(query, registry)
    validation = validate_sql(
        compiled.statement,
        SqlPolicy(
            allowed_tables=registry.catalog.table_names(),
            restricted_columns=registry.restricted_fields,
        ),
    )

    assert compiled.parameters == [date(1997, 1, 1), date(1998, 1, 1)]
    assert compiled.output_columns == ["category", "net_revenue"]
    assert "JOIN public.order_details" in compiled.statement
    assert "JOIN public.products" in compiled.statement
    assert "JOIN public.categories" in compiled.statement
    assert validation.valid is True
    assert validation.row_limit == 200


def test_compile_dimensionless_product_category_count() -> None:
    registry = build_registry()
    query = build_semantic_query(PRODUCT_CATEGORY_COUNT, [])

    compiled = compile_sql(query, registry)
    validation = validate_sql(
        compiled.statement,
        SqlPolicy(
            allowed_tables=registry.catalog.table_names(),
            restricted_columns=registry.restricted_fields,
        ),
    )

    assert compiled.output_columns == ["product_category_count"]
    assert "COUNT(DISTINCT categories.category_id)" in compiled.statement
    assert "GROUP BY" not in compiled.statement
    assert validation.valid is True


def test_compile_product_count_with_zero_units_on_order_filter() -> None:
    registry = build_registry()
    query = build_semantic_query(
        PRODUCT_COUNT,
        [],
        filters=[
            SemanticFilter(
                dimension_iri=UNITS_ON_ORDER,
                value=0,
            )
        ],
    )

    compiled = compile_sql(query, registry)
    validation = validate_sql(
        compiled.statement,
        SqlPolicy(
            allowed_tables=registry.catalog.table_names(),
            restricted_columns=registry.restricted_fields,
        ),
    )

    assert compiled.parameters == [0]
    assert compiled.output_columns == ["product_count"]
    assert "COUNT(DISTINCT products.product_id)" in compiled.statement
    assert "WHERE products.units_on_order = $1" in compiled.statement
    assert "GROUP BY" not in compiled.statement
    assert validation.valid is True


def test_timeless_metric_rejects_time_filter_with_compilation_error() -> None:
    registry = build_registry()
    query = build_semantic_query(
        PRODUCT_CATEGORY_COUNT,
        [],
        time_range=TimeRange(
            start=date(1997, 1, 1),
            end=date(1998, 1, 1),
        ),
    )

    with pytest.raises(
        SqlCompilationError,
        match="does not support time filtering",
    ):
        compile_sql(query, registry)


def test_compile_category_value_enumeration() -> None:
    registry = build_registry()

    compiled = compile_dimension_values(CATEGORY, registry)
    validation = validate_sql(
        compiled.statement,
        SqlPolicy(
            allowed_tables=registry.catalog.table_names(),
            restricted_columns=registry.restricted_fields,
        ),
    )

    assert compiled.output_columns == ["category"]
    assert "SELECT DISTINCT categories.category_name AS category" in (
        compiled.statement
    )
    assert "FROM public.categories" in compiled.statement
    assert validation.valid is True


def test_compile_units_in_stock_by_product() -> None:
    registry = build_registry()
    query = build_semantic_query(
        UNITS_IN_STOCK,
        ["https://example.com/northwind/Product"],
        sort=[
            SemanticSort(
                field="units_in_stock",
                direction=SortDirection.DESC,
            )
        ],
    )

    compiled = compile_sql(query, registry)
    validation = validate_sql(
        compiled.statement,
        SqlPolicy(
            allowed_tables=registry.catalog.table_names(),
            restricted_columns=registry.restricted_fields,
        ),
    )

    assert compiled.output_columns == ["product", "units_in_stock"]
    assert "MAX(products.units_in_stock)" in compiled.statement
    assert "ORDER BY units_in_stock DESC" in compiled.statement
    assert validation.valid is True


@pytest.mark.parametrize(
    "statement",
    [
        "DROP TABLE public.orders",
        "DELETE FROM public.orders",
        "SELECT pg_sleep(10) FROM public.orders LIMIT 1",
        "SELECT * FROM public.orders LIMIT 1",
        "SELECT order_id FROM public.orders LIMIT 1",
        "SELECT current_user LIMIT 1",
        "SELECT order_id FROM public.orders; SELECT order_id FROM public.orders",
    ],
)
def test_validator_blocks_unsafe_sql(statement: str) -> None:
    with pytest.raises(SqlValidationError):
        validate_sql(
            statement,
            SqlPolicy(allowed_tables={"public.orders"}),
        )


def test_validator_blocks_restricted_columns() -> None:
    with pytest.raises(SqlValidationError, match="Restricted column"):
        validate_sql(
            "SELECT employees.address FROM public.employees LIMIT 10",
            SqlPolicy(
                allowed_tables={"public.employees"},
                restricted_columns={"public.employees.address"},
            ),
        )


def test_declining_engagement_diagnostic_is_policy_valid() -> None:
    registry = build_registry()
    compiled = compile_declining_engagement()

    validation = validate_sql(
        compiled.statement,
        SqlPolicy(
            allowed_tables=registry.catalog.table_names(),
            restricted_columns=registry.restricted_fields,
        ),
    )

    assert validation.valid is True
    assert validation.tables == {
        "public.customers",
        "public.orders",
        "public.order_details",
    }
    assert compiled.output_columns[:4] == [
        "customer",
        "prior_order_count",
        "current_order_count",
        "order_count_change",
    ]


def test_product_restock_diagnostic_is_policy_valid() -> None:
    registry = build_registry()
    compiled = compile_product_restock_risk()

    validation = validate_sql(
        compiled.statement,
        SqlPolicy(
            allowed_tables=registry.catalog.table_names(),
            restricted_columns=registry.restricted_fields,
        ),
    )

    assert validation.valid is True
    assert validation.tables == {"public.products", "public.suppliers"}
    assert compiled.output_columns[-1] == "stock_shortfall"
