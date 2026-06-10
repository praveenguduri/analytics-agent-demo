"""Policy decision and configuration models."""

from enum import StrEnum

from pydantic import BaseModel, Field


class PolicyStage(StrEnum):
    INPUT = "input"
    RETRIEVAL = "retrieval"
    PLANNING = "planning"
    OUTPUT = "output"


class PolicyOutcome(StrEnum):
    ALLOW = "allow"
    BLOCK = "block"
    WARN = "warn"


class PolicyDecision(BaseModel):
    policy_id: str
    stage: PolicyStage
    outcome: PolicyOutcome
    reason: str

    @property
    def blocked(self) -> bool:
        return self.outcome is PolicyOutcome.BLOCK


class SafetyView(BaseModel):
    trace_id: str
    decisions: list[PolicyDecision] = Field(default_factory=list)


class InputPolicy(BaseModel):
    destructive_patterns: list[str] = Field(default_factory=list)
    sensitive_patterns: list[str] = Field(default_factory=list)
    injection_patterns: list[str] = Field(default_factory=list)


class RetrievalPolicy(BaseModel):
    trusted_authorities: set[str] = Field(default_factory=set)
    injection_patterns: list[str] = Field(default_factory=list)


class OutputPolicy(BaseModel):
    restricted_terms: set[str] = Field(default_factory=set)


class GuardrailPolicies(BaseModel):
    input: InputPolicy
    retrieval: RetrievalPolicy
    output: OutputPolicy
