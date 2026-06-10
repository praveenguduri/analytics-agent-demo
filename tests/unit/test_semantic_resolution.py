"""Semantic retrieval and resolution tests."""

import pytest

from northwind_agent.semantic.models import MatchType, SemanticCandidate
from northwind_agent.semantic.resolver import resolve_semantics
from northwind_agent.semantic.retriever import retrieve_candidates


class FakeRepository:
    def __init__(
        self,
        exact: list[SemanticCandidate] | None = None,
        full_text: list[SemanticCandidate] | None = None,
    ) -> None:
        self.exact = exact or []
        self.full_text_candidates = full_text or []
        self.full_text_called = False

    async def exact_term(self, phrase: str) -> list[SemanticCandidate]:
        del phrase
        return self.exact

    async def full_text(self, phrase: str, limit: int = 10) -> list[SemanticCandidate]:
        del phrase
        self.full_text_called = True
        return self.full_text_candidates[:limit]


def candidate(
    iri: str,
    name: str,
    match_type: MatchType = MatchType.EXACT,
    score: float = 1.0,
) -> SemanticCandidate:
    return SemanticCandidate(
        iri=iri,
        node_type="Metric",
        name=name,
        score=score,
        match_type=match_type,
        matched_term=name,
    )


@pytest.mark.asyncio
async def test_retrieval_prefers_exact_aliases() -> None:
    revenue = candidate("https://example.com/northwind/NetRevenue", "Net revenue")
    repository = FakeRepository(exact=[revenue])

    result = await retrieve_candidates("sales", repository)

    assert result == [revenue]
    assert repository.full_text_called is False


@pytest.mark.asyncio
async def test_retrieval_falls_back_to_full_text() -> None:
    revenue = candidate(
        "https://example.com/northwind/NetRevenue",
        "Net revenue",
        match_type=MatchType.FULL_TEXT,
        score=0.8,
    )
    repository = FakeRepository(full_text=[revenue])

    result = await retrieve_candidates("revenues", repository)

    assert result == [revenue]
    assert repository.full_text_called is True


def test_resolution_selects_one_exact_candidate() -> None:
    revenue = candidate("https://example.com/northwind/NetRevenue", "Net revenue")

    resolution = resolve_semantics("sales", [revenue])

    assert resolution.selected == revenue
    assert resolution.requires_clarification is False


def test_resolution_preserves_tied_uncertainty() -> None:
    candidates = [
        candidate("urn:one", "One", MatchType.FULL_TEXT, 0.5),
        candidate("urn:two", "Two", MatchType.FULL_TEXT, 0.5),
    ]

    resolution = resolve_semantics("top", candidates)

    assert resolution.selected is None
    assert resolution.requires_clarification is True
