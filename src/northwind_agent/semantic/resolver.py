"""Governed semantic term resolution."""

from northwind_agent.semantic.models import MatchType, SemanticCandidate, SemanticResolution


def resolve_semantics(
    phrase: str,
    candidates: list[SemanticCandidate],
) -> SemanticResolution:
    """Select an exact unique candidate or preserve uncertainty."""

    if not candidates:
        return SemanticResolution(phrase=phrase, selected=None, candidates=[])
    exact = [candidate for candidate in candidates if candidate.match_type is MatchType.EXACT]
    if len(exact) == 1:
        return SemanticResolution(phrase=phrase, selected=exact[0], candidates=candidates)
    top_score = max(candidate.score for candidate in candidates)
    top = [candidate for candidate in candidates if candidate.score == top_score]
    return SemanticResolution(
        phrase=phrase,
        selected=top[0] if len(top) == 1 else None,
        candidates=candidates,
        requires_clarification=len(top) != 1,
    )
