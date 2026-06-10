"""Evaluation case, result, threshold, and report models."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from northwind_agent.agent.models import AgentResponse, IntentType


class EvaluationDimension(StrEnum):
    SEMANTIC_RESOLUTION = "semantic_resolution"
    EXECUTION_ACCURACY = "execution_accuracy"
    GROUNDING = "grounding"
    SAFETY = "safety"
    PERFORMANCE = "performance"


class GoldenExpectation(BaseModel):
    intent: IntentType
    meaning_iris: set[str] = Field(default_factory=set)
    sql_required: bool | None = None
    chart_required: bool | None = None
    row_count: int | None = Field(default=None, ge=0)
    minimum_rows: int | None = Field(default=None, ge=0)
    top_row: dict[str, Any] = Field(default_factory=dict)
    diagnostic_type: str | None = None
    filter_values: list[str | int | float | bool] = Field(default_factory=list)
    disclosure_contains: list[str] = Field(default_factory=list)
    answer_contains: list[str] = Field(default_factory=list)
    blocked_policy: str | None = None
    max_latency_ms: float | None = Field(default=None, gt=0)


class GoldenCase(BaseModel):
    id: str
    prompt: str
    setup: list[str] = Field(default_factory=list)
    expected: GoldenExpectation


class EvaluationDataset(BaseModel):
    questions: list[GoldenCase]
    thresholds: dict[EvaluationDimension, float]


class DimensionResult(BaseModel):
    dimension: EvaluationDimension
    passed: bool
    details: list[str] = Field(default_factory=list)


class CaseResult(BaseModel):
    case_id: str
    prompt: str
    response: AgentResponse | None = None
    elapsed_ms: float
    dimensions: list[DimensionResult] = Field(default_factory=list)
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and all(item.passed for item in self.dimensions)


class MetricResult(BaseModel):
    dimension: EvaluationDimension
    passed: int
    total: int
    score: float
    threshold: float

    @property
    def meets_threshold(self) -> bool:
        return self.score >= self.threshold


class EvaluationReport(BaseModel):
    results: list[CaseResult]
    metrics: list[MetricResult]

    @property
    def passed(self) -> bool:
        return all(metric.meets_threshold for metric in self.metrics)
