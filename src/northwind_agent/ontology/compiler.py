"""Deterministic ontology-to-runtime-graph compilation."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml
from rdflib import Graph, Literal, Namespace, RDF, SKOS, URIRef

from northwind_agent.ontology.models import (
    CompiledGraph,
    DimensionMapping,
    JoinMapping,
    MappingBundle,
    MetricMapping,
    RuntimeEdge,
    RuntimeNode,
    SensitiveFieldMapping,
    TimePolicyMapping,
)

NW = Namespace("https://example.com/northwind/")

CLASS_LABELS = {
    NW.AnalyticalConcept: "Concept",
    NW.Metric: "Metric",
    NW.Entity: "Entity",
    NW.Dimension: "Dimension",
    NW.Rule: "Rule",
    NW.Policy: "Policy",
    NW.TimePolicy: "TimePolicy",
    NW.Owner: "Owner",
    NW.Example: "Example",
}

RELATIONSHIPS = {
    NW.usesMetric: "USES_METRIC",
    NW.measuredAt: "MEASURED_AT",
    NW.usesRule: "USES_RULE",
    NW.hasAmbiguityPolicy: "HAS_AMBIGUITY_POLICY",
    NW.usesTimePolicy: "USES_TIME_POLICY",
    NW.owner: "OWNED_BY",
    NW.resolvesTo: "RESOLVES_TO",
}

LITERAL_PROPERTIES = {
    NW.description: "description",
    NW.version: "version",
    NW.status: "status",
    NW.defaultTimeField: "default_time_field",
    NW.policyAction: "policy_action",
}


def normalize_term(value: str) -> str:
    """Normalize a business term for exact matching."""

    return " ".join(re.sub(r"[^\w]+", " ", value.casefold()).split())


def load_mapping_bundle(mapping_directory: str | Path) -> MappingBundle:
    """Load the versioned SQL and policy mappings."""

    root = Path(mapping_directory)
    metrics = yaml.safe_load((root / "metrics.yaml").read_text()) or {}
    dimensions = yaml.safe_load((root / "dimensions.yaml").read_text()) or {}
    joins = yaml.safe_load((root / "joins.yaml").read_text()) or {}
    sensitivity = yaml.safe_load((root / "sensitivity.yaml").read_text()) or {}
    time_policies = yaml.safe_load((root / "time_policies.yaml").read_text()) or {}
    return MappingBundle(
        metrics=[MetricMapping.model_validate(item) for item in metrics.get("metrics", [])],
        dimensions=[
            DimensionMapping.model_validate(item) for item in dimensions.get("dimensions", [])
        ],
        joins=[JoinMapping.model_validate(item) for item in joins.get("joins", [])],
        sensitive_fields=[
            SensitiveFieldMapping.model_validate(item) for item in sensitivity.get("fields", [])
        ],
        time_policies=[
            TimePolicyMapping.model_validate(item)
            for item in time_policies.get("time_policies", [])
        ],
    )


def _graph_hash(dataset: Graph, mappings: MappingBundle) -> str:
    triples = sorted(
        f"{subject.n3()} {predicate.n3()} {obj.n3()} ." for subject, predicate, obj in dataset
    )
    payload = "\n".join(triples) + mappings.model_dump_json()
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _literal_values(dataset: Graph, subject: URIRef, predicate: URIRef) -> list[str]:
    return [str(value) for value in dataset.objects(subject, predicate) if isinstance(value, Literal)]


def _ontology_nodes(dataset: Graph, release_id: str, source_hash: str) -> list[RuntimeNode]:
    nodes: list[RuntimeNode] = []
    for rdf_type, label in CLASS_LABELS.items():
        for subject in sorted(dataset.subjects(RDF.type, rdf_type), key=str):
            if not isinstance(subject, URIRef):
                continue
            pref_labels = _literal_values(dataset, subject, SKOS.prefLabel)
            alt_labels = sorted(_literal_values(dataset, subject, SKOS.altLabel))
            properties: dict[str, Any] = {
                "iri": str(subject),
                "node_type": label,
                "name": pref_labels[0] if pref_labels else str(subject).rsplit("/", 1)[-1],
                "aliases": alt_labels,
                "ontology_release": release_id,
                "source_hash": source_hash,
                "authority": "ontology",
            }
            for predicate, property_name in LITERAL_PROPERTIES.items():
                values = _literal_values(dataset, subject, predicate)
                if values:
                    properties[property_name] = values[0] if len(values) == 1 else sorted(values)
            nodes.append(RuntimeNode(key=str(subject), labels=(label,), properties=properties))
    return nodes


def _term_nodes(dataset: Graph, nodes: list[RuntimeNode], release_id: str) -> tuple[list[RuntimeNode], list[RuntimeEdge]]:
    term_nodes: dict[str, RuntimeNode] = {}
    edges: list[RuntimeEdge] = []
    for node in nodes:
        subject = URIRef(node.key)
        terms = _literal_values(dataset, subject, SKOS.prefLabel)
        terms.extend(_literal_values(dataset, subject, SKOS.altLabel))
        for term in sorted(set(terms)):
            normalized = normalize_term(term)
            term_key = f"term:{hashlib.sha256(normalized.encode()).hexdigest()}"
            term_nodes[term_key] = RuntimeNode(
                key=term_key,
                labels=("Term",),
                properties={
                    "node_type": "Term",
                    "value": term,
                    "normalized_value": normalized,
                    "ontology_release": release_id,
                    "authority": "ontology",
                },
            )
            edges.append(
                RuntimeEdge(
                    source_key=term_key,
                    target_key=node.key,
                    relationship="REFERS_TO",
                    properties={"preferred": term in _literal_values(dataset, subject, SKOS.prefLabel)},
                )
            )
    return list(term_nodes.values()), edges


def _ontology_edges(dataset: Graph) -> list[RuntimeEdge]:
    edges: list[RuntimeEdge] = []
    for predicate, relationship in RELATIONSHIPS.items():
        for subject, target in dataset.subject_objects(predicate):
            if isinstance(subject, URIRef) and isinstance(target, URIRef):
                edges.append(
                    RuntimeEdge(
                        source_key=str(subject),
                        target_key=str(target),
                        relationship=relationship,
                    )
                )
    return edges


def _mapping_projection(
    mappings: MappingBundle,
    release_id: str,
    source_hash: str,
) -> tuple[list[RuntimeNode], list[RuntimeEdge]]:
    nodes: dict[str, RuntimeNode] = {}
    edges: list[RuntimeEdge] = []

    def add_node(key: str, label: str, properties: dict[str, Any]) -> None:
        nodes[key] = RuntimeNode(
            key=key,
            labels=(label,),
            properties={
                **properties,
                "node_type": label,
                "ontology_release": release_id,
                "source_hash": source_hash,
                "authority": "mapping",
            },
        )

    for metric in mappings.metrics:
        expression_key = f"sql-expression:{metric.expression_id}"
        add_node(expression_key, "SqlExpression", metric.model_dump())
        edges.append(
            RuntimeEdge(
                source_key=metric.iri,
                target_key=expression_key,
                relationship="MAPS_TO_EXPRESSION",
            )
        )
        for table in metric.required_tables:
            table_key = f"table:{metric.source_schema}.{table}"
            add_node(table_key, "Table", {"schema": metric.source_schema, "name": table})
            edges.append(
                RuntimeEdge(
                    source_key=expression_key,
                    target_key=table_key,
                    relationship="REQUIRES_TABLE",
                )
            )

    for dimension in mappings.dimensions:
        field_key = f"column:{dimension.source_schema}.{dimension.field}"
        table, column = dimension.field.split(".", maxsplit=1)
        add_node(
            field_key,
            "Column",
            {
                **dimension.model_dump(),
                "schema": dimension.source_schema,
                "table": table,
                "name": column,
            },
        )
        edges.append(
            RuntimeEdge(
                source_key=dimension.iri,
                target_key=field_key,
                relationship="MAPS_TO_COLUMN",
            )
        )
        for required_table in dimension.required_tables:
            table_key = f"table:{dimension.source_schema}.{required_table}"
            add_node(
                table_key,
                "Table",
                {"schema": dimension.source_schema, "name": required_table},
            )
            edges.append(
                RuntimeEdge(
                    source_key=field_key,
                    target_key=table_key,
                    relationship="REQUIRES_TABLE",
                )
            )

    schema = mappings.metrics[0].source_schema if mappings.metrics else "public"
    for join in mappings.joins:
        left_key = f"table:{schema}.{join.left_table}"
        right_key = f"table:{schema}.{join.right_table}"
        add_node(left_key, "Table", {"schema": schema, "name": join.left_table})
        add_node(right_key, "Table", {"schema": schema, "name": join.right_table})
        edges.append(
            RuntimeEdge(
                source_key=left_key,
                target_key=right_key,
                relationship="JOINABLE_TO",
                properties=join.model_dump(),
            )
        )

    for field in mappings.sensitive_fields:
        field_key = f"column:{schema}.{field.field}"
        table, column = field.field.split(".", maxsplit=1)
        add_node(
            field_key,
            "Column",
            {
                "schema": schema,
                "table": table,
                "name": column,
                "classification": field.classification,
            },
        )

    for policy in mappings.time_policies:
        policy_key = f"time-policy:{policy.id}"
        add_node(policy_key, "TimePolicy", policy.model_dump())

    return list(nodes.values()), edges


def compile_ontology(
    dataset: Graph,
    mappings: MappingBundle,
    catalog: dict[str, Any] | None = None,
) -> CompiledGraph:
    """Compile governed RDF and mappings into a deterministic runtime graph."""

    del catalog  # Catalog enrichment is introduced after the governed projection.
    source_hash = _graph_hash(dataset, mappings)
    release_id = source_hash[:16]
    ontology_nodes = _ontology_nodes(dataset, release_id, source_hash)
    term_nodes, term_edges = _term_nodes(dataset, ontology_nodes, release_id)
    mapping_nodes, mapping_edges = _mapping_projection(mappings, release_id, source_hash)
    nodes = sorted(
        {node.key: node for node in [*ontology_nodes, *term_nodes, *mapping_nodes]}.values(),
        key=lambda node: node.key,
    )
    edges = sorted(
        [*_ontology_edges(dataset), *term_edges, *mapping_edges],
        key=lambda edge: (
            edge.source_key,
            edge.relationship,
            edge.target_key,
            json.dumps(edge.properties, sort_keys=True),
        ),
    )
    return CompiledGraph(
        release_id=release_id,
        source_hash=source_hash,
        nodes=nodes,
        edges=edges,
    )
