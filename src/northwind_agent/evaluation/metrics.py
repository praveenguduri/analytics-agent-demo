"""Semantic, execution, grounding, safety, and performance metrics."""

from northwind_agent.evaluation.models import (
    CaseResult,
    EvaluationDimension,
    MetricResult,
)


def calculate_metrics(
    results: list[CaseResult],
    thresholds: dict[EvaluationDimension, float],
) -> list[MetricResult]:
    """Aggregate case-level dimensions into release metrics."""

    metrics: list[MetricResult] = []
    for dimension in EvaluationDimension:
        dimension_results = [
            item
            for result in results
            for item in result.dimensions
            if item.dimension is dimension
        ]
        total = len(dimension_results)
        passed = sum(item.passed for item in dimension_results)
        metrics.append(
            MetricResult(
                dimension=dimension,
                passed=passed,
                total=total,
                score=passed / total if total else 0,
                threshold=thresholds.get(dimension, 1),
            )
        )
    return metrics
