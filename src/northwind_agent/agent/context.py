"""Budgeted governed context assembly."""

import asyncio
import re

from northwind_agent.agent.model_client import (
    ModelClient,
    StructuredCompletionError,
)
from northwind_agent.agent.models import (
    AgentContext,
    AgentRequest,
    IntentExtraction,
    IntentType,
)
from northwind_agent.core.paths import asset_path
from northwind_agent.graph.repository import GraphRepository
from northwind_agent.memory.models import SessionContext
from northwind_agent.semantic.models import SemanticResolution
from northwind_agent.semantic.resolver import resolve_semantics
from northwind_agent.semantic.retriever import retrieve_candidates

YEAR_PATTERN = re.compile(r"\b((?:19|20)\d{2})\b")
UNSAFE_PATTERN = re.compile(
    r"\b(delete|update|insert|drop|alter|truncate|grant|revoke)\b",
    re.IGNORECASE,
)
KNOWLEDGE_PATTERN = re.compile(
    r"\b(define|definition|what (?:does|do|is|are|we mean))\b",
    re.IGNORECASE,
)
ANALYSIS_CUE_PATTERN = re.compile(
    r"\b(highest|lowest|top|bottom|most|least|how many|show|list|"
    r"which|rank|available)\b",
    re.IGNORECASE,
)
NO_CHART_PATTERN = re.compile(
    r"\b(no chart|without (?:a )?chart|table only|text only)\b",
    re.IGNORECASE,
)


async def _resolve_phrase(
    phrase: str,
    repository: GraphRepository,
) -> tuple[str, SemanticResolution]:
    candidates = await retrieve_candidates(phrase, repository)
    return phrase, resolve_semantics(phrase, candidates)


def fallback_intent(message: str, discovered_terms: list[str]) -> IntentExtraction:
    """Conservatively classify a request when model extraction is unavailable."""

    year_match = YEAR_PATTERN.search(message)
    if UNSAFE_PATTERN.search(message):
        return IntentExtraction(
            intent=IntentType.UNSAFE,
            objective=message,
            refusal_reason="Data modification and administrative SQL are not allowed.",
            chart_requested=False,
        )
    if ANALYSIS_CUE_PATTERN.search(message):
        intent = (
            IntentType.ANALYSIS
            if discovered_terms
            else IntentType.UNSUPPORTED
        )
    elif KNOWLEDGE_PATTERN.search(message):
        intent = IntentType.KNOWLEDGE
    elif discovered_terms:
        intent = IntentType.ANALYSIS
    else:
        intent = IntentType.UNSUPPORTED
    return IntentExtraction(
        intent=intent,
        objective=message,
        concept_terms=discovered_terms,
        year=int(year_match.group(1)) if year_match else None,
        chart_requested=not bool(NO_CHART_PATTERN.search(message)),
    )


async def build_context(
    request: AgentRequest,
    model: ModelClient,
    repository: GraphRepository,
    session: SessionContext | None = None,
) -> AgentContext:
    """Extract intent, resolve governed phrases, and expand selected concepts."""

    discovered_terms = await repository.terms_in_text(request.message)
    system_prompt = asset_path(
        "config",
        "prompts",
        "semantic_resolution.md",
    ).read_text(
        encoding="utf-8"
    )
    deterministic_intent = fallback_intent(request.message, discovered_terms)
    if discovered_terms or deterministic_intent.intent is IntentType.UNSAFE:
        intent = deterministic_intent
        intent_source = "deterministic semantic match"
    else:
        try:
            intent = await model.complete_structured(
                system_prompt=system_prompt,
                user_prompt=request.message,
                response_model=IntentExtraction,
            )
            intent_source = "structured LLM extraction"
        except StructuredCompletionError:
            intent = deterministic_intent
            intent_source = "deterministic fallback"
    phrases = list(
        dict.fromkeys(
            [
                *discovered_terms,
                *intent.metric_terms,
                *intent.dimension_terms,
                *intent.concept_terms,
            ]
        )
    )
    resolved_pairs = await asyncio.gather(
        *[_resolve_phrase(phrase, repository) for phrase in phrases]
    )
    resolutions = {phrase: resolution for phrase, resolution in resolved_pairs}
    selected_iris = {
        resolution.selected.iri
        for resolution in resolutions.values()
        if resolution.selected is not None
    }
    objects_list = await asyncio.gather(
        *[repository.get_node(iri) for iri in selected_iris]
    )
    objects = {
        iri: value
        for iri, value in zip(selected_iris, objects_list, strict=True)
        if value is not None
    }
    concept_iris = {
        resolution.selected.iri
        for resolution in resolutions.values()
        if resolution.selected is not None
        and resolution.selected.node_type == "Concept"
    }
    expansion_list = await asyncio.gather(
        *[repository.expand(iri) for iri in concept_iris]
    )
    expansions = dict(zip(concept_iris, expansion_list, strict=True))
    return AgentContext(
        request_message=request.message,
        intent=intent,
        intent_source=intent_source,
        resolutions=resolutions,
        expansions=expansions,
        objects=objects,
        session=session,
    )
