"""Idempotent runtime graph projection."""

import re
from collections import defaultdict

from neo4j import AsyncManagedTransaction

from northwind_agent.graph.client import GraphClient
from northwind_agent.ontology.models import CompiledGraph, RuntimeEdge, RuntimeNode

IDENTIFIER = re.compile(r"^[A-Z][A-Za-z0-9_]*$")


def _safe_identifier(value: str) -> str:
    if not IDENTIFIER.fullmatch(value):
        raise ValueError(f"Unsafe Neo4j identifier: {value}")
    return value


async def _project_transaction(
    transaction: AsyncManagedTransaction,
    compiled_graph: CompiledGraph,
) -> None:
    await transaction.run(
        "MATCH (n:RuntimeNode {ontology_release: $release_id}) DETACH DELETE n",
        release_id=compiled_graph.release_id,
    )

    node_groups: dict[tuple[str, ...], list[RuntimeNode]] = defaultdict(list)
    for node in compiled_graph.nodes:
        node_groups[node.labels].append(node)
    for labels, nodes in node_groups.items():
        label_clause = ":".join(_safe_identifier(label) for label in labels)
        query = (
            f"UNWIND $rows AS row "
            f"MERGE (n:RuntimeNode:{label_clause} {{key: row.key}}) "
            "SET n += row.properties"
        )
        await transaction.run(
            query,
            rows=[
                {
                    "key": f"{compiled_graph.release_id}:{node.key}",
                    "properties": {**node.properties, "source_key": node.key},
                }
                for node in nodes
            ],
        )

    edge_groups: dict[str, list[RuntimeEdge]] = defaultdict(list)
    for edge in compiled_graph.edges:
        edge_groups[edge.relationship].append(edge)
    for relationship, edges in edge_groups.items():
        safe_relationship = _safe_identifier(relationship)
        query = (
            "UNWIND $rows AS row "
            "MATCH (source:RuntimeNode {key: row.source_key}) "
            "MATCH (target:RuntimeNode {key: row.target_key}) "
            f"MERGE (source)-[relationship:{safe_relationship}]->(target) "
            "SET relationship += row.properties"
        )
        await transaction.run(
            query,
            rows=[
                {
                    **edge.model_dump(),
                    "source_key": f"{compiled_graph.release_id}:{edge.source_key}",
                    "target_key": f"{compiled_graph.release_id}:{edge.target_key}",
                }
                for edge in edges
            ],
        )

    await transaction.run(
        "MERGE (release:OntologyRelease {singleton: true}) "
        "SET release.release_id = $release_id, "
        "release.source_hash = $source_hash, "
        "release.activated_at = datetime()",
        release_id=compiled_graph.release_id,
        source_hash=compiled_graph.source_hash,
    )


async def project_graph(client: GraphClient, compiled_graph: CompiledGraph) -> None:
    """Project and atomically activate a compiled ontology release."""

    async with client.driver.session() as session:
        constraint = await session.run(
            "CREATE CONSTRAINT runtime_node_key IF NOT EXISTS "
            "FOR (n:RuntimeNode) REQUIRE n.key IS UNIQUE"
        )
        await constraint.consume()
        index = await session.run(
            "CREATE FULLTEXT INDEX term_lookup IF NOT EXISTS "
            "FOR (n:Term) ON EACH [n.value, n.normalized_value]"
        )
        await index.consume()
        await session.execute_write(_project_transaction, compiled_graph)
