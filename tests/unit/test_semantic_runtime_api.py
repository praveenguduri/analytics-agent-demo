"""Read-only semantic runtime API helpers."""

import pytest

from northwind_agent.api.semantic_runtime import (
    list_entities,
    list_metrics,
    ontology_summary,
)
from tests.unit.test_agent import CATEGORY, NET_REVENUE
from tests.unit.test_sql import build_registry


class FakeRepository:
    async def get_node(self, iri: str) -> dict[str, object] | None:
        nodes = {
            NET_REVENUE: {
                "name": "Net revenue",
                "description": "Revenue after discounts.",
                "aliases": ["Revenue", "Sales"],
            },
            CATEGORY: {
                "name": "Category",
                "node_type": "Dimension",
                "aliases": ["Product category"],
            },
        }
        return nodes.get(iri)


@pytest.mark.asyncio
async def test_list_metrics_enriches_registry_with_ontology_nodes() -> None:
    metrics = await list_metrics(
        build_registry(),
        FakeRepository(),  # type: ignore[arg-type]
    )

    revenue = next(metric for metric in metrics if metric.iri == NET_REVENUE)
    assert revenue.name == "Net revenue"
    assert revenue.aliases == ["Revenue", "Sales"]
    assert revenue.expression_id == "net_revenue_expression"
    assert revenue.required_tables == ["orders", "order_details"]


@pytest.mark.asyncio
async def test_list_entities_returns_governed_dimension_mappings() -> None:
    entities = await list_entities(
        build_registry(),
        FakeRepository(),  # type: ignore[arg-type]
    )

    category = next(entity for entity in entities if entity.iri == CATEGORY)
    assert category.name == "Category"
    assert category.field == "categories.category_name"
    assert category.joins == ["products_to_categories"]


def test_ontology_summary_returns_authored_model_sections() -> None:
    ontology = ontology_summary()

    assert any(term.name == "Net revenue" for term in ontology.vocabulary)
    assert any(class_.name == "Metric" for class_ in ontology.classes)
    assert any(property_.name == "usesMetric" for property_ in ontology.properties)
    assert any(rule.name == "Net revenue calculation" for rule in ontology.reasoning_rules)
    assert any(shape.name == "MetricShape" for shape in ontology.shapes)
