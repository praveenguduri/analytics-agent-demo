"""Agent request, intent, plan, execution, and response models."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from northwind_agent.memory.models import FollowUpResolution, SessionContext
from northwind_agent.guardrails.models import PolicyDecision
from northwind_agent.semantic.models import SemanticResolution
from northwind_agent.semantic.query import SemanticQuery
from northwind_agent.tools.chart import ChartSpec
from northwind_agent.tools.sql_analysis import SqlAnalysisResult


class IntentType(StrEnum):
    ANALYSIS = "analysis"
    KNOWLEDGE = "knowledge"
    UNSAFE = "unsafe"
    UNSUPPORTED = "unsupported"


class IntentExtraction(BaseModel):
    intent: IntentType
    objective: str
    metric_terms: list[str] = Field(default_factory=list)
    dimension_terms: list[str] = Field(default_factory=list)
    concept_terms: list[str] = Field(default_factory=list)
    year: int | None = Field(default=None, ge=1900, le=2100)
    chart_requested: bool = True
    refusal_reason: str | None = None


class AgentRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4_000)
    session_id: str | None = Field(default=None, min_length=1, max_length=128)


class PlanAction(StrEnum):
    ANSWER_KNOWLEDGE = "answer_knowledge"
    EXECUTE_QUERY = "execute_query"
    ENUMERATE_DIMENSION = "enumerate_dimension"
    EXECUTE_DIAGNOSTIC = "execute_diagnostic"
    GENERATE_CHART = "generate_chart"
    COMPOSE_RESPONSE = "compose_response"
    REFUSE = "refuse"


class PlanStep(BaseModel):
    id: str
    action: PlanAction
    depends_on: list[str] = Field(default_factory=list)


class AgentContext(BaseModel):
    request_message: str
    intent: IntentExtraction
    intent_source: str = "deterministic"
    resolutions: dict[str, SemanticResolution] = Field(default_factory=dict)
    expansions: dict[str, dict[str, list[dict[str, object]]]] = Field(
        default_factory=dict
    )
    objects: dict[str, dict[str, object]] = Field(default_factory=dict)
    session: SessionContext | None = None
    follow_up: FollowUpResolution | None = None


class AgentPlan(BaseModel):
    objective: str
    intent: IntentType
    steps: list[PlanStep]
    planner_source: str = "deterministic"
    semantic_query: SemanticQuery | None = None
    enumeration_dimension_iri: str | None = None
    diagnostic_type: str | None = None
    knowledge_iri: str | None = None
    chart_requested: bool = False
    chart_mark: str = "bar"
    disclosures: list[str] = Field(default_factory=list)
    refusal_reason: str | None = None
    policy_decisions: list[PolicyDecision] = Field(default_factory=list)
    execution_hints: dict[str, dict[str, object]] = Field(default_factory=dict)
    execution_timeout_ms: int = Field(default=5_000, ge=1_000, le=15_000)


class AgentExecution(BaseModel):
    analysis: SqlAnalysisResult | None = None
    chart: ChartSpec | None = None
    knowledge: dict[str, Any] | None = None


class MeaningReference(BaseModel):
    iri: str
    name: str
    node_type: str
    version: str | None = None
    matched_term: str


class TechnicalFlowStage(BaseModel):
    id: str
    title: str
    component: str
    status: str
    summary: str
    evidence: list[str] = Field(default_factory=list)


class TechnicalFlow(BaseModel):
    context_snapshot: dict[str, Any]
    stages: list[TechnicalFlowStage]


class AgentResponse(BaseModel):
    trace_id: str | None = None
    answer: str
    intent: IntentType
    meaning: list[MeaningReference] = Field(default_factory=list)
    plan: AgentPlan
    rows: list[dict[str, Any]] = Field(default_factory=list)
    chart: dict[str, Any] | None = None
    sql: str | None = None
    disclosures: list[str] = Field(default_factory=list)
    technical_flow: TechnicalFlow | None = None
