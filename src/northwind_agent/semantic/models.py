"""Semantic candidate and resolution models."""

from enum import StrEnum

from pydantic import BaseModel, Field


class MatchType(StrEnum):
    EXACT = "exact"
    FULL_TEXT = "full_text"


class SemanticCandidate(BaseModel):
    iri: str
    node_type: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    version: str | None = None
    score: float = Field(ge=0)
    match_type: MatchType
    matched_term: str


class SemanticResolution(BaseModel):
    phrase: str
    selected: SemanticCandidate | None
    candidates: list[SemanticCandidate]
    requires_clarification: bool = False
    ambiguity_policy: str | None = None
