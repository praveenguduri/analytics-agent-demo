"""Ontology parser, validator, and compiler tests."""

from pathlib import Path

import pytest
from rdflib import Graph, Namespace

from northwind_agent.ontology.compiler import compile_ontology, load_mapping_bundle
from northwind_agent.ontology.parser import parse_ontology
from northwind_agent.ontology.validator import OntologyValidationError, validate_ontology

ROOT = Path(__file__).resolve().parents[2]
NW = Namespace("https://example.com/northwind/")


def load_source_graphs() -> tuple[Graph, Graph]:
    data = parse_ontology(
        [
            ROOT / "ontology/vocabulary/northwind.ttl",
            ROOT / "ontology/examples/canonical_questions.ttl",
        ]
    )
    shapes = parse_ontology(ROOT / "ontology/shapes/northwind.shacl.ttl")
    return data, shapes


def test_ontology_conforms_and_compiles_deterministically() -> None:
    data, shapes = load_source_graphs()
    mappings = load_mapping_bundle(ROOT / "mappings")

    assert validate_ontology(data, shapes).conforms is True
    first = compile_ontology(data, mappings)
    second = compile_ontology(data, mappings)

    assert first == second
    assert first.release_id == first.source_hash[:16]
    assert any(node.key == str(NW.NetRevenue) for node in first.nodes)
    assert any(node.key == str(NW.ProductCount) for node in first.nodes)
    assert any(node.key == str(NW.UnitsOnOrder) for node in first.nodes)
    assert any(edge.relationship == "MAPS_TO_EXPRESSION" for edge in first.edges)


def test_ontology_validation_rejects_missing_version() -> None:
    data, shapes = load_source_graphs()
    data.remove((NW.NetRevenue, NW.version, None))

    with pytest.raises(OntologyValidationError, match="Less than 1 values"):
        validate_ontology(data, shapes)


def test_compiler_projects_governed_terms_and_mappings() -> None:
    data, _ = load_source_graphs()
    compiled = compile_ontology(data, load_mapping_bundle(ROOT / "mappings"))

    terms = {
        node.properties["normalized_value"]: node
        for node in compiled.nodes
        if "Term" in node.labels
    }
    sales_edges = [
        edge
        for edge in compiled.edges
        if edge.source_key == terms["sales"].key and edge.relationship == "REFERS_TO"
    ]

    assert sales_edges[0].target_key == str(NW.NetRevenue)
    assert any(
        node.labels == ("SqlExpression",)
        and node.properties["expression_id"] == "net_revenue_expression"
        for node in compiled.nodes
    )
