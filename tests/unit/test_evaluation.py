"""Golden evaluation loading, scoring, and reporting tests."""

from northwind_agent.agent.models import (
    AgentPlan,
    AgentResponse,
    IntentType,
    MeaningReference,
    PlanAction,
    PlanStep,
)
from northwind_agent.evaluation.golden import load_golden_questions
from northwind_agent.evaluation.report import build_report, render_report
from northwind_agent.evaluation.runner import run_case


def analytical_response() -> AgentResponse:
    plan = AgentPlan(
        objective="Show revenue by category for 1997.",
        intent=IntentType.ANALYSIS,
        steps=[
            PlanStep(id="s1", action=PlanAction.EXECUTE_QUERY),
            PlanStep(id="s2", action=PlanAction.GENERATE_CHART),
            PlanStep(id="s3", action=PlanAction.COMPOSE_RESPONSE),
        ],
        chart_requested=True,
    )
    return AgentResponse(
        answer="Dairy Products ranks first with 115,387.64 net revenue.",
        intent=IntentType.ANALYSIS,
        meaning=[
            MeaningReference(
                iri="https://example.com/northwind/NetRevenue",
                name="Net revenue",
                node_type="Metric",
                version="1.0.0",
                matched_term="revenue",
            ),
            MeaningReference(
                iri="https://example.com/northwind/Category",
                name="Category",
                node_type="Dimension",
                version="1.0.0",
                matched_term="category",
            ),
        ],
        plan=plan,
        rows=[
            {
                "category": "Dairy Products",
                "net_revenue": 115387.64,
            },
            *[
                {"category": f"Category {index}", "net_revenue": 1.0}
                for index in range(7)
            ],
        ],
        chart={"mark": "bar"},
        sql="SELECT categories.category_name FROM public.categories LIMIT 200",
    )


def test_golden_dataset_is_machine_checkable() -> None:
    dataset = load_golden_questions()

    assert len(dataset.questions) == 21
    assert dataset.questions[0].expected.row_count == 8
    assert dataset.questions[5].setup == ["Who are our best customers?"]


async def test_case_runner_scores_matching_response() -> None:
    dataset = load_golden_questions()

    async def agent(_: object) -> AgentResponse:
        return analytical_response()

    result = await run_case(dataset.questions[0], agent)

    assert result.passed is True
    assert all(item.passed for item in result.dimensions)


async def test_report_exposes_threshold_failure() -> None:
    dataset = load_golden_questions()

    async def agent(_: object) -> AgentResponse:
        response = analytical_response()
        response.rows = []
        return response

    result = await run_case(dataset.questions[0], agent)
    report = build_report(dataset, [result])

    assert report.passed is False
    assert "row_count=0" in render_report(report)
