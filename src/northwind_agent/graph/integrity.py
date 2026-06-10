"""Runtime graph integrity checks."""

from pydantic import BaseModel

from northwind_agent.graph.client import GraphClient


class GraphIntegrityReport(BaseModel):
    release_id: str
    active: bool
    node_count: int
    term_count: int
    concept_count: int


async def verify_graph_integrity(
    client: GraphClient,
    release_id: str,
) -> GraphIntegrityReport:
    """Verify that a release is active and contains its required node classes."""

    query = """
    OPTIONAL MATCH (active:OntologyRelease {singleton: true})
    OPTIONAL MATCH (node:RuntimeNode {ontology_release: $release_id})
    WITH active, count(DISTINCT node) AS node_count
    OPTIONAL MATCH (term:RuntimeNode:Term {ontology_release: $release_id})
    WITH active, node_count, count(DISTINCT term) AS term_count
    OPTIONAL MATCH (concept:RuntimeNode:Concept {ontology_release: $release_id})
    RETURN active.release_id = $release_id AS active,
           node_count,
           term_count,
           count(DISTINCT concept) AS concept_count
    """
    async with client.driver.session() as session:
        result = await session.run(query, release_id=release_id)
        record = await result.single(strict=True)
    return GraphIntegrityReport(
        release_id=release_id,
        active=bool(record["active"]),
        node_count=int(record["node_count"]),
        term_count=int(record["term_count"]),
        concept_count=int(record["concept_count"]),
    )
