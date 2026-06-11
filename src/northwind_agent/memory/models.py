"""Conversation-scoped context and provenance models."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from northwind_agent.semantic.query import SemanticQuery


class SessionContext(BaseModel):
    session_id: str
    last_semantic_query: SemanticQuery | None = None
    last_diagnostic_type: str | None = None
    last_objective: str
    presentation: dict[str, object] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    expires_at: datetime


class SessionUpdate(BaseModel):
    last_semantic_query: SemanticQuery | None = None
    last_diagnostic_type: str | None = None
    last_objective: str
    presentation: dict[str, object] = Field(default_factory=dict)


class FollowUpResolution(BaseModel):
    semantic_query: SemanticQuery
    chart_requested: bool
    chart_mark: str = "bar"
    presentation: dict[str, object] = Field(default_factory=dict)
    disclosures: list[str] = Field(default_factory=list)


class PeriodDirection(StrEnum):
    NEXT = "next"
    PREVIOUS = "previous"


class FollowUpOperationType(StrEnum):
    SET_FILTER = "set_filter"
    REMOVE_FILTER = "remove_filter"
    SET_PERIOD = "set_period"
    SHIFT_PERIOD = "shift_period"
    SET_CHART = "set_chart"
    SET_CHART_TYPE = "set_chart_type"
    SET_LIMIT = "set_limit"
    SET_METRIC = "set_metric"
    SET_GROUPING = "set_grouping"


class FollowUpOperation(BaseModel):
    """Flat wire contract validated into an operation-specific shape locally."""

    operation: FollowUpOperationType
    dimension_iri: str | None = None
    dimension_iris: list[str] | None = Field(default=None, max_length=3)
    metric_iri: str | None = None
    value: str | None = Field(default=None, min_length=1, max_length=200)
    start_year: int | None = Field(default=None, ge=1900, le=2100)
    end_year: int | None = Field(default=None, ge=1900, le=2100)
    direction: PeriodDirection | None = None
    years: int | None = Field(default=None, ge=1, le=20)
    enabled: bool | None = None
    chart_mark: str | None = None
    limit: int | None = Field(default=None, ge=1, le=200)

    @model_validator(mode="after")
    def validate_operation_fields(self) -> "FollowUpOperation":
        required = {
            FollowUpOperationType.SET_FILTER: ("dimension_iri", "value"),
            FollowUpOperationType.REMOVE_FILTER: ("dimension_iri",),
            FollowUpOperationType.SET_PERIOD: ("start_year", "end_year"),
            FollowUpOperationType.SHIFT_PERIOD: ("direction", "years"),
            FollowUpOperationType.SET_CHART: ("enabled",),
            FollowUpOperationType.SET_CHART_TYPE: ("chart_mark",),
            FollowUpOperationType.SET_LIMIT: ("limit",),
            FollowUpOperationType.SET_METRIC: ("metric_iri",),
            FollowUpOperationType.SET_GROUPING: ("dimension_iris",),
        }
        missing = [
            field
            for field in required[self.operation]
            if getattr(self, field) is None
        ]
        if missing:
            raise ValueError(
                f"{self.operation.value} requires fields: {', '.join(missing)}"
            )
        if (
            self.operation is FollowUpOperationType.SET_GROUPING
            and not self.dimension_iris
        ):
            raise ValueError("set_grouping requires at least one dimension")
        if (
            self.operation is FollowUpOperationType.SET_CHART_TYPE
            and self.chart_mark not in {"bar", "line"}
        ):
            raise ValueError("set_chart_type requires bar or line")
        return self


class FollowUpExtraction(BaseModel):
    """Structured proposal for editing the active semantic query."""

    is_follow_up: bool
    operations: list[FollowUpOperation] = Field(default_factory=list, max_length=10)
    clarification_needed: bool = False
    clarification_question: str | None = Field(default=None, max_length=300)


class FilterChangeAction(StrEnum):
    SET = "set"
    REMOVE = "remove"


class FollowUpFilterChange(BaseModel):
    action: FilterChangeAction
    dimension_iri: str
    value: str


class ChartChange(StrEnum):
    UNCHANGED = "unchanged"
    ENABLE = "enable"
    DISABLE = "disable"


class ChartTypeChange(StrEnum):
    UNCHANGED = "unchanged"
    BAR = "bar"
    LINE = "line"


class PeriodShiftDirection(StrEnum):
    NONE = "none"
    NEXT = "next"
    PREVIOUS = "previous"


class FollowUpExtractionProposal(BaseModel):
    """Constrained-decoding-friendly wire shape returned by the model."""

    is_follow_up: bool
    clarification_needed: bool
    clarification_question: str
    filter_changes: list[FollowUpFilterChange] = Field(max_length=4)
    period_start_year: int = Field(ge=0, le=2100)
    period_end_year: int = Field(ge=0, le=2100)
    period_shift_direction: PeriodShiftDirection
    period_shift_years: int = Field(ge=0, le=20)
    chart_change: ChartChange
    chart_type_change: ChartTypeChange = ChartTypeChange.UNCHANGED
    result_limit: int = Field(ge=0, le=200)
    metric_iri: str
    grouping_dimension_iris: list[str] = Field(max_length=3)

    @model_validator(mode="after")
    def validate_period_change(self) -> "FollowUpExtractionProposal":
        has_start = self.period_start_year != 0
        has_end = self.period_end_year != 0
        if has_start != has_end:
            raise ValueError("absolute period requires both years")
        has_shift = self.period_shift_direction is not PeriodShiftDirection.NONE
        if has_shift != (self.period_shift_years != 0):
            raise ValueError("relative period requires direction and years")
        if has_start and has_shift:
            raise ValueError("absolute and relative periods cannot be combined")
        return self

    def to_extraction(self) -> FollowUpExtraction:
        operations: list[FollowUpOperation] = []
        for change in self.filter_changes:
            if change.action is FilterChangeAction.SET:
                operations.append(
                    FollowUpOperation(
                        operation=FollowUpOperationType.SET_FILTER,
                        dimension_iri=change.dimension_iri,
                        value=change.value,
                    )
                )
            else:
                operations.append(
                    FollowUpOperation(
                        operation=FollowUpOperationType.REMOVE_FILTER,
                        dimension_iri=change.dimension_iri,
                    )
                )
        if self.period_start_year or self.period_end_year:
            operations.append(
                FollowUpOperation(
                    operation=FollowUpOperationType.SET_PERIOD,
                    start_year=self.period_start_year,
                    end_year=self.period_end_year,
                )
            )
        elif self.period_shift_direction is not PeriodShiftDirection.NONE:
            operations.append(
                FollowUpOperation(
                    operation=FollowUpOperationType.SHIFT_PERIOD,
                    direction=PeriodDirection(
                        self.period_shift_direction.value
                    ),
                    years=self.period_shift_years,
                )
            )
        if self.chart_change is not ChartChange.UNCHANGED:
            operations.append(
                FollowUpOperation(
                    operation=FollowUpOperationType.SET_CHART,
                    enabled=self.chart_change is ChartChange.ENABLE,
                )
            )
        if self.chart_type_change is not ChartTypeChange.UNCHANGED:
            operations.append(
                FollowUpOperation(
                    operation=FollowUpOperationType.SET_CHART_TYPE,
                    chart_mark=self.chart_type_change.value,
                )
            )
        if self.result_limit:
            operations.append(
                FollowUpOperation(
                    operation=FollowUpOperationType.SET_LIMIT,
                    limit=self.result_limit,
                )
            )
        if self.metric_iri:
            operations.append(
                FollowUpOperation(
                    operation=FollowUpOperationType.SET_METRIC,
                    metric_iri=self.metric_iri,
                )
            )
        if self.grouping_dimension_iris:
            operations.append(
                FollowUpOperation(
                    operation=FollowUpOperationType.SET_GROUPING,
                    dimension_iris=self.grouping_dimension_iris,
                )
            )
        return FollowUpExtraction(
            is_follow_up=self.is_follow_up,
            operations=operations,
            clarification_needed=self.clarification_needed,
            clarification_question=self.clarification_question or None,
        )
