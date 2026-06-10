"""Read-only runtime graph repository."""

from northwind_agent.graph.client import GraphClient
from northwind_agent.ontology.compiler import normalize_term
from northwind_agent.semantic.models import MatchType, SemanticCandidate


class GraphRepository:
    """Expose governed semantic lookups without leaking Cypher to the agent."""

    def __init__(self, client: GraphClient) -> None:
        self._client = client

    async def exact_term(self, phrase: str) -> list[SemanticCandidate]:
        query = """
        MATCH (term:RuntimeNode:Term {normalized_value: $normalized})-[:REFERS_TO]->(target)
        MATCH (release:OntologyRelease {singleton: true})
        WHERE target.ontology_release = release.release_id
        RETURN target.iri AS iri,
               target.node_type AS node_type,
               target.name AS name,
               coalesce(target.aliases, []) AS aliases,
               target.version AS version,
               term.value AS matched_term
        ORDER BY target.iri
        """
        async with self._client.driver.session() as session:
            result = await session.run(query, normalized=normalize_term(phrase))
            records = [record async for record in result]
        return [
            SemanticCandidate(
                iri=record["iri"],
                node_type=record["node_type"],
                name=record["name"],
                aliases=list(record["aliases"]),
                version=record["version"],
                score=1.0,
                match_type=MatchType.EXACT,
                matched_term=record["matched_term"],
            )
            for record in records
        ]

    async def terms_in_text(self, text: str) -> list[str]:
        """Find governed labels and aliases contained in normalized user text."""

        query = """
        MATCH (term:RuntimeNode:Term)-[:REFERS_TO]->(target:RuntimeNode)
        MATCH (release:OntologyRelease {singleton: true})
        WHERE term.ontology_release = release.release_id
          AND target.ontology_release = release.release_id
          AND target.node_type IN ['Concept', 'Metric', 'Entity', 'Dimension', 'Rule', 'Policy']
          AND $normalized CONTAINS term.normalized_value
        RETURN DISTINCT term.normalized_value AS normalized_term
        ORDER BY size(normalized_term) DESC, normalized_term
        """
        async with self._client.driver.session() as session:
            result = await session.run(query, normalized=normalize_term(text))
            records = [record async for record in result]
        return [str(record["normalized_term"]) for record in records]

    async def full_text(self, phrase: str, limit: int = 10) -> list[SemanticCandidate]:
        query = """
        CALL db.index.fulltext.queryNodes("term_lookup", $phrase, {limit: $limit})
        YIELD node AS term, score
        MATCH (term)-[:REFERS_TO]->(target)
        MATCH (release:OntologyRelease {singleton: true})
        WHERE target.ontology_release = release.release_id
        RETURN target.iri AS iri,
               target.node_type AS node_type,
               target.name AS name,
               coalesce(target.aliases, []) AS aliases,
               target.version AS version,
               term.value AS matched_term,
               score
        ORDER BY score DESC, target.iri
        """
        async with self._client.driver.session() as session:
            result = await session.run(query, phrase=phrase, limit=limit)
            records = [record async for record in result]
        return [
            SemanticCandidate(
                iri=record["iri"],
                node_type=record["node_type"],
                name=record["name"],
                aliases=list(record["aliases"]),
                version=record["version"],
                score=float(record["score"]),
                match_type=MatchType.FULL_TEXT,
                matched_term=record["matched_term"],
            )
            for record in records
        ]

    async def expand(self, iri: str) -> dict[str, list[dict[str, object]]]:
        query = """
        MATCH (source:RuntimeNode {iri: $iri})-[relationship]->(target:RuntimeNode)
        MATCH (release:OntologyRelease {singleton: true})
        WHERE source.ontology_release = release.release_id
        RETURN type(relationship) AS relationship,
               collect({
                   key: target.key,
                   labels: labels(target),
                   properties: properties(target)
               }) AS targets
        ORDER BY relationship
        """
        async with self._client.driver.session() as session:
            result = await session.run(query, iri=iri)
            records = [record async for record in result]
        return {record["relationship"]: list(record["targets"]) for record in records}

    async def get_node(self, iri: str) -> dict[str, object] | None:
        query = """
        MATCH (node:RuntimeNode {iri: $iri})
        MATCH (release:OntologyRelease {singleton: true})
        WHERE node.ontology_release = release.release_id
        RETURN properties(node) AS properties
        ORDER BY CASE node.authority
            WHEN 'ontology' THEN 0
            WHEN 'mapping' THEN 1
            ELSE 2
        END
        LIMIT 1
        """
        async with self._client.driver.session() as session:
            result = await session.run(query, iri=iri)
            record = await result.single()
        return dict(record["properties"]) if record is not None else None

    async def table_hints(
        self,
        qualified_tables: set[str],
    ) -> dict[str, dict[str, object]]:
        """Return lower-authority physical hints linked to governed tables."""

        query = """
        MATCH (profile:RuntimeNode:CatalogTableProfile)
        WHERE profile.qualified_name IN $qualified_tables
        OPTIONAL MATCH (profile)-[:HAS_INDEX]->(index:RuntimeNode:CatalogIndex)
        OPTIONAL MATCH (profile)-[partition_edge]->(partition:RuntimeNode)
        WHERE type(partition_edge) = $partition_relationship
          AND partition.node_type = $partition_node_type
        RETURN profile.qualified_name AS qualified_name,
               profile.estimated_rows AS estimated_rows,
               profile.total_bytes AS total_bytes,
               profile.index_bytes AS index_bytes,
               collect(DISTINCT {
                   name: index.index_name,
                   columns: index.columns,
                   unique: index.unique,
                   primary: index.primary
               }) AS indexes,
               collect(DISTINCT {
                   strategy: partition[$strategy_property],
                   key_definition: partition[$key_definition_property]
               }) AS partitions
        ORDER BY qualified_name
        """
        async with self._client.driver.session() as session:
            result = await session.run(
                query,
                qualified_tables=sorted(qualified_tables),
                partition_relationship="HAS_PARTITION_POLICY",
                partition_node_type="CatalogPartition",
                strategy_property="strategy",
                key_definition_property="key_definition",
            )
            records = [record async for record in result]
        return {
            str(record["qualified_name"]): {
                "authority": "catalog",
                "estimated_rows": int(record["estimated_rows"]),
                "total_bytes": int(record["total_bytes"]),
                "index_bytes": int(record["index_bytes"]),
                "indexes": [
                    value
                    for value in record["indexes"]
                    if value.get("name") is not None
                ],
                "partitions": [
                    value
                    for value in record["partitions"]
                    if value.get("strategy") is not None
                ],
            }
            for record in records
        }


def create_graph_repository(client: GraphClient) -> GraphRepository:
    """Create the read-only semantic graph repository."""

    return GraphRepository(client)
