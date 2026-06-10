"""Exact and full-text semantic retrieval."""

from typing import Protocol

from northwind_agent.semantic.models import SemanticCandidate


class SemanticRepository(Protocol):
    async def exact_term(self, phrase: str) -> list[SemanticCandidate]: ...

    async def full_text(self, phrase: str, limit: int = 10) -> list[SemanticCandidate]: ...


async def retrieve_candidates(
    phrase: str,
    repository: SemanticRepository,
    limit: int = 10,
) -> list[SemanticCandidate]:
    """Prefer deterministic alias matching before full-text retrieval."""

    exact = await repository.exact_term(phrase)
    if exact:
        return exact[:limit]
    return (await repository.full_text(phrase, limit=limit))[:limit]
