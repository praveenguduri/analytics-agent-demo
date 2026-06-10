"""Typed ontology, mapping, and runtime projection contracts."""

from typing import Any

from pydantic import BaseModel, Field


class MetricMapping(BaseModel):
    iri: str
    expression_id: str
    expression: str
    result_type: str
    grain: str
    source_schema: str
    required_tables: list[str]
    required_columns: list[str]
    default_time_field: str
    supports_dimensionless: bool = False


class DimensionMapping(BaseModel):
    iri: str
    field: str
    grain: str
    source_schema: str
    required_tables: list[str]
    joins: list[str] = Field(default_factory=list)


class JoinMapping(BaseModel):
    id: str
    left_table: str
    right_table: str
    left_columns: list[str]
    right_columns: list[str]
    join_type: str
    cardinality: str
    approved: bool


class SensitiveFieldMapping(BaseModel):
    field: str
    classification: str


class TimePolicyMapping(BaseModel):
    id: str
    field: str
    timezone: str
    comparison: str


class MappingBundle(BaseModel):
    metrics: list[MetricMapping] = Field(default_factory=list)
    dimensions: list[DimensionMapping] = Field(default_factory=list)
    joins: list[JoinMapping] = Field(default_factory=list)
    sensitive_fields: list[SensitiveFieldMapping] = Field(default_factory=list)
    time_policies: list[TimePolicyMapping] = Field(default_factory=list)


class RuntimeNode(BaseModel):
    key: str
    labels: tuple[str, ...]
    properties: dict[str, Any]


class RuntimeEdge(BaseModel):
    source_key: str
    target_key: str
    relationship: str
    properties: dict[str, Any] = Field(default_factory=dict)


class CompiledGraph(BaseModel):
    release_id: str
    source_hash: str
    nodes: list[RuntimeNode]
    edges: list[RuntimeEdge]


class ValidationReport(BaseModel):
    conforms: bool
    report_text: str
