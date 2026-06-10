"""Governed semantic lookup tool."""

from pydantic import BaseModel, Field

from northwind_agent.graph.repository import GraphRepository
from northwind_agent.semantic.models import SemanticCandidate
from northwind_agent.semantic.retriever import retrieve_candidates


class SemanticLookupRequest(BaseModel):
    phrase: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=10, ge=1, le=20)


class SemanticLookupResult(BaseModel):
    phrase: str
    candidates: list[SemanticCandidate]


async def semantic_lookup(
    request: SemanticLookupRequest,
    repository: GraphRepository,
) -> SemanticLookupResult:
    """Return bounded governed candidates for a business phrase."""

    candidates = await retrieve_candidates(request.phrase, repository)
    return SemanticLookupResult(
        phrase=request.phrase,
        candidates=candidates[: request.limit],
    )
