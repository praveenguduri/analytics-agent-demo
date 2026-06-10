"""Semantic query contract between resolution and SQL compilation."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class FilterOperator(StrEnum):
    EQUALS = "equals"


class SortDirection(StrEnum):
    ASC = "asc"
    DESC = "desc"


class TimeRange(BaseModel):
    start: date
    end: date

    @model_validator(mode="after")
    def validate_range(self) -> "TimeRange":
        if self.end <= self.start:
            raise ValueError("Time range end must be after start")
        return self


class SemanticFilter(BaseModel):
    dimension_iri: str
    operator: FilterOperator = FilterOperator.EQUALS
    value: str | int | float | bool


class SemanticSort(BaseModel):
    field: str
    direction: SortDirection = SortDirection.DESC


class SemanticQuery(BaseModel):
    metric_iri: str
    dimension_iris: list[str] = Field(default_factory=list)
    filters: list[SemanticFilter] = Field(default_factory=list)
    time_range: TimeRange | None = None
    sort: list[SemanticSort] = Field(default_factory=list)
    limit: int = Field(default=200, ge=1, le=200)


def build_semantic_query(
    metric_iri: str,
    dimension_iris: list[str],
    *,
    time_range: TimeRange | None = None,
    filters: list[SemanticFilter] | None = None,
    sort: list[SemanticSort] | None = None,
    limit: int = 200,
) -> SemanticQuery:
    """Build a validated semantic query from resolved governed identifiers."""

    return SemanticQuery(
        metric_iri=metric_iri,
        dimension_iris=dimension_iris,
        time_range=time_range,
        filters=filters or [],
        sort=sort or [],
        limit=limit,
    )
