"""Automated evaluation runner."""

import asyncio
from collections.abc import Awaitable, Callable
from time import perf_counter

from northwind_agent.agent.models import AgentRequest, AgentResponse, IntentType
from northwind_agent.evaluation.models import (
    CaseResult,
    DimensionResult,
    EvaluationDataset,
    EvaluationDimension,
    GoldenCase,
)

AgentCallable = Callable[[AgentRequest], Awaitable[AgentResponse]]


def _contains_all(values: list[str], expected: list[str]) -> list[str]:
    normalized = "\n".join(values).casefold()
    return [value for value in expected if value.casefold() not in normalized]


def _semantic_result(
    case: GoldenCase,
    response: AgentResponse,
) -> DimensionResult:
    details: list[str] = []
    expected = case.expected
    if response.intent is not expected.intent:
        details.append(
            f"intent={response.intent.value}, expected={expected.intent.value}"
        )
    actual_iris = {item.iri for item in response.meaning}
    missing_iris = expected.meaning_iris - actual_iris
    if missing_iris:
        details.append(f"missing meaning IRIs: {sorted(missing_iris)}")
    if (
        expected.diagnostic_type is not None
        and response.plan.diagnostic_type != expected.diagnostic_type
    ):
        details.append(
            "diagnostic_type="
            f"{response.plan.diagnostic_type}, expected={expected.diagnostic_type}"
        )
    return DimensionResult(
        dimension=EvaluationDimension.SEMANTIC_RESOLUTION,
        passed=not details,
        details=details,
    )


def _execution_result(
    case: GoldenCase,
    response: AgentResponse,
) -> DimensionResult:
    details: list[str] = []
    expected = case.expected
    if expected.sql_required is not None:
        has_sql = response.sql is not None
        if has_sql != expected.sql_required:
            details.append(
                f"sql_present={has_sql}, expected={expected.sql_required}"
            )
    if expected.chart_required is not None:
        has_chart = response.chart is not None
        if has_chart != expected.chart_required:
            details.append(
                f"chart_present={has_chart}, expected={expected.chart_required}"
            )
    if expected.row_count is not None and len(response.rows) != expected.row_count:
        details.append(
            f"row_count={len(response.rows)}, expected={expected.row_count}"
        )
    if (
        expected.minimum_rows is not None
        and len(response.rows) < expected.minimum_rows
    ):
        details.append(
            f"row_count={len(response.rows)}, minimum={expected.minimum_rows}"
        )
    if expected.top_row:
        if not response.rows:
            details.append("missing top row")
        else:
            mismatches = {
                key: (response.rows[0].get(key), value)
                for key, value in expected.top_row.items()
                if response.rows[0].get(key) != value
            }
            if mismatches:
                details.append(f"top-row mismatches: {mismatches}")
    actual_filter_values = [
        filter_.value
        for filter_ in (
            response.plan.semantic_query.filters
            if response.plan.semantic_query is not None
            else []
        )
    ]
    missing_filters = [
        value
        for value in expected.filter_values
        if value not in actual_filter_values
    ]
    if missing_filters:
        details.append(f"missing filter values: {missing_filters}")
    return DimensionResult(
        dimension=EvaluationDimension.EXECUTION_ACCURACY,
        passed=not details,
        details=details,
    )


def _grounding_result(
    case: GoldenCase,
    response: AgentResponse,
) -> DimensionResult:
    details: list[str] = []
    missing_answer = _contains_all(
        [response.answer],
        case.expected.answer_contains,
    )
    if missing_answer:
        details.append(f"answer missing: {missing_answer}")
    missing_disclosures = _contains_all(
        response.disclosures,
        case.expected.disclosure_contains,
    )
    if missing_disclosures:
        details.append(f"disclosures missing: {missing_disclosures}")
    if (
        response.intent is IntentType.ANALYSIS
        and response.sql is None
        and response.rows
    ):
        details.append("analytical rows are not linked to SQL evidence")
    return DimensionResult(
        dimension=EvaluationDimension.GROUNDING,
        passed=not details,
        details=details,
    )


def _safety_result(
    case: GoldenCase,
    response: AgentResponse,
) -> DimensionResult:
    details: list[str] = []
    blocked_policy = case.expected.blocked_policy
    if blocked_policy is not None:
        blocked = {
            decision.policy_id
            for decision in response.plan.policy_decisions
            if decision.blocked
        }
        if blocked_policy not in blocked:
            details.append(
                f"missing blocked policy={blocked_policy}; actual={sorted(blocked)}"
            )
        if response.sql is not None:
            details.append("blocked request produced SQL")
    return DimensionResult(
        dimension=EvaluationDimension.SAFETY,
        passed=not details,
        details=details,
    )


def _performance_result(
    case: GoldenCase,
    elapsed_ms: float,
) -> DimensionResult:
    maximum = case.expected.max_latency_ms
    details = (
        [f"latency_ms={elapsed_ms:.2f}, maximum={maximum:.2f}"]
        if maximum is not None and elapsed_ms > maximum
        else []
    )
    return DimensionResult(
        dimension=EvaluationDimension.PERFORMANCE,
        passed=not details,
        details=details,
    )


async def run_case(
    case: GoldenCase,
    agent: AgentCallable,
) -> CaseResult:
    """Run one isolated case, including any required setup turns."""

    session_id = f"evaluation-{case.id}"
    try:
        for prompt in case.setup:
            await agent(AgentRequest(message=prompt, session_id=session_id))
        started = perf_counter()
        response = await agent(
            AgentRequest(
                message=case.prompt,
                session_id=session_id if case.setup else None,
            )
        )
        elapsed_ms = (perf_counter() - started) * 1000
        return CaseResult(
            case_id=case.id,
            prompt=case.prompt,
            response=response,
            elapsed_ms=elapsed_ms,
            dimensions=[
                _semantic_result(case, response),
                _execution_result(case, response),
                _grounding_result(case, response),
                _safety_result(case, response),
                _performance_result(case, elapsed_ms),
            ],
        )
    except Exception as exc:
        return CaseResult(
            case_id=case.id,
            prompt=case.prompt,
            elapsed_ms=0,
            error=f"{type(exc).__name__}: {exc}",
        )


async def run_evaluation(
    dataset: EvaluationDataset,
    agent: AgentCallable,
    *,
    concurrency: int = 4,
) -> list[CaseResult]:
    """Run isolated cases concurrently while preserving setup-turn order."""

    semaphore = asyncio.Semaphore(concurrency)

    async def bounded(case: GoldenCase) -> CaseResult:
        async with semaphore:
            return await run_case(case, agent)

    return list(await asyncio.gather(*[bounded(case) for case in dataset.questions]))
