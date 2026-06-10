"""Golden semantic-resolution tests."""

from pathlib import Path

from northwind_agent.ontology.compiler import compile_ontology, load_mapping_bundle
from northwind_agent.ontology.parser import parse_ontology

ROOT = Path(__file__).resolve().parents[2]


def test_initial_priority_terms_resolve_to_expected_iris() -> None:
    data = parse_ontology(
        [
            ROOT / "ontology/vocabulary/northwind.ttl",
            ROOT / "ontology/examples/canonical_questions.ttl",
        ]
    )
    compiled = compile_ontology(data, load_mapping_bundle(ROOT / "mappings"))
    node_by_key = {node.key: node for node in compiled.nodes}
    resolutions: dict[str, set[str]] = {}
    for edge in compiled.edges:
        source = node_by_key.get(edge.source_key)
        if source and "Term" in source.labels and edge.relationship == "REFERS_TO":
            term = str(source.properties["normalized_value"])
            resolutions.setdefault(term, set()).add(edge.target_key)

    assert resolutions["revenue"] == {"https://example.com/northwind/NetRevenue"}
    assert resolutions["sales"] == {"https://example.com/northwind/NetRevenue"}
    assert resolutions["best customers"] == {"https://example.com/northwind/BestCustomer"}
    assert resolutions["top clients"] == {"https://example.com/northwind/BestCustomer"}
    assert resolutions["units sold"] == {"https://example.com/northwind/UnitsSold"}
    assert resolutions["vendors"] == {"https://example.com/northwind/Supplier"}
    assert resolutions["shipping cost"] == {"https://example.com/northwind/FreightCost"}
    assert resolutions["how may product categories available"] == {
        "https://example.com/northwind/ProductCategoryCount"
    }
    assert resolutions["product categories"] == {
        "https://example.com/northwind/Category"
    }
    assert resolutions["stock available"] == {
        "https://example.com/northwind/UnitsInStock"
    }
