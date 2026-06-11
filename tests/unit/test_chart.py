"""Trusted-result chart generation tests."""

from decimal import Decimal

import pytest

from northwind_agent.data.models import QueryColumn, QueryResult
from northwind_agent.tools.chart import ChartRequest, generate_chart


def result() -> QueryResult:
    return QueryResult(
        columns=[
            QueryColumn(name="category"),
            QueryColumn(name="net_revenue"),
        ],
        rows=[
            {
                "category": "Dairy Products",
                "net_revenue": Decimal("115387.64"),
            }
        ],
        row_count=1,
        elapsed_ms=1.0,
    )


def test_generate_bar_chart_from_normalized_result() -> None:
    chart = generate_chart(
        result(),
        ChartRequest(
            title="Revenue by category, 1997",
            category_field="category",
            value_field="net_revenue",
            value_title="Net revenue",
        ),
    )

    assert chart.specification["mark"]["type"] == "bar"
    assert chart.specification["data"]["values"][0]["category"] == "Dairy Products"
    assert chart.specification["encoding"]["y"]["field"] == "net_revenue"


def test_generate_line_chart_from_normalized_result() -> None:
    chart = generate_chart(
        result(),
        ChartRequest(
            title="Revenue by category, 1997",
            category_field="category",
            value_field="net_revenue",
            value_title="Net revenue",
            mark="line",
        ),
    )

    assert chart.specification["mark"]["type"] == "line"


def test_chart_rejects_fields_not_present_in_result() -> None:
    with pytest.raises(ValueError, match="not present"):
        generate_chart(
            result(),
            ChartRequest(
                title="Invalid",
                category_field="country",
                value_field="net_revenue",
                value_title="Net revenue",
            ),
        )
