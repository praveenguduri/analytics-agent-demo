"""Vega-Lite chart generation from trusted query results."""

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel

from northwind_agent.data.models import QueryResult


class ChartRequest(BaseModel):
    title: str
    category_field: str
    value_field: str
    value_title: str
    mark: Literal["bar", "line"] = "bar"


class ChartSpec(BaseModel):
    specification: dict[str, Any]


def _chart_value(value: object) -> object:
    return float(value) if isinstance(value, Decimal) else value


def generate_chart(result: QueryResult, request: ChartRequest) -> ChartSpec:
    """Build a bounded Vega-Lite specification from normalized rows."""

    available = {column.name for column in result.columns}
    requested = {request.category_field, request.value_field}
    if not requested.issubset(available):
        raise ValueError(
            f"Chart fields are not present in the result: {sorted(requested - available)}"
        )
    values = [
        {
            request.category_field: _chart_value(row[request.category_field]),
            request.value_field: _chart_value(row[request.value_field]),
        }
        for row in result.rows
    ]
    return ChartSpec(
        specification={
            "$schema": "https://vega.github.io/schema/vega-lite/v6.json",
            "title": request.title,
            "data": {"values": values},
            "mark": {"type": request.mark, "tooltip": True},
            "encoding": {
                "x": {
                    "field": request.category_field,
                    "type": "nominal",
                    "sort": "-y",
                    "title": None,
                },
                "y": {
                    "field": request.value_field,
                    "type": "quantitative",
                    "title": request.value_title,
                },
                "tooltip": [
                    {
                        "field": request.category_field,
                        "type": "nominal",
                    },
                    {
                        "field": request.value_field,
                        "type": "quantitative",
                        "format": ",.2f",
                    },
                ],
            },
        }
    )
