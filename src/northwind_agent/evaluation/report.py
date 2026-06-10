"""Evaluation report generation."""

from northwind_agent.evaluation.metrics import calculate_metrics
from northwind_agent.evaluation.models import (
    CaseResult,
    EvaluationDataset,
    EvaluationReport,
)


def build_report(
    dataset: EvaluationDataset,
    results: list[CaseResult],
) -> EvaluationReport:
    """Build a threshold-aware evaluation report."""

    return EvaluationReport(
        results=results,
        metrics=calculate_metrics(results, dataset.thresholds),
    )


def render_report(report: EvaluationReport) -> str:
    """Render a compact human-readable report."""

    lines = [
        f"Evaluation: {'PASS' if report.passed else 'FAIL'}",
        "",
        "Metrics:",
    ]
    for metric in report.metrics:
        lines.append(
            f"- {metric.dimension.value}: {metric.score:.1%} "
            f"({metric.passed}/{metric.total}), "
            f"threshold {metric.threshold:.1%}"
        )
    failures = [result for result in report.results if not result.passed]
    if failures:
        lines.extend(["", "Failures:"])
        for result in failures:
            details = [
                detail
                for dimension in result.dimensions
                if not dimension.passed
                for detail in dimension.details
            ]
            if result.error:
                details.append(result.error)
            lines.append(f"- {result.case_id}: {'; '.join(details)}")
    return "\n".join(lines)
