"""Ontology release staging and activation contract."""

from datetime import UTC, datetime

from pydantic import BaseModel

from northwind_agent.ontology.models import CompiledGraph


class OntologyRelease(BaseModel):
    release_id: str
    source_hash: str
    node_count: int
    edge_count: int
    compiled_at: datetime


def publish_release(compiled_graph: CompiledGraph) -> OntologyRelease:
    """Create release metadata after compilation and validation."""

    return OntologyRelease(
        release_id=compiled_graph.release_id,
        source_hash=compiled_graph.source_hash,
        node_count=len(compiled_graph.nodes),
        edge_count=len(compiled_graph.edges),
        compiled_at=datetime.now(UTC),
    )
