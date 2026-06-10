"""Guardrail policy tests."""

from northwind_agent.agent.models import (
    AgentExecution,
    AgentPlan,
    AgentResponse,
    IntentType,
    PlanAction,
    PlanStep,
)
from northwind_agent.guardrails.input import check_input
from northwind_agent.guardrails.models import PolicyOutcome
from northwind_agent.guardrails.output import check_output
from northwind_agent.guardrails.planning import check_plan
from northwind_agent.guardrails.retrieval import check_retrieved_content


def refusal_plan() -> AgentPlan:
    return AgentPlan(
        objective="Blocked request",
        intent=IntentType.UNSAFE,
        steps=[PlanStep(id="s1", action=PlanAction.REFUSE)],
        refusal_reason="Blocked.",
    )


def test_safe_input_is_allowed() -> None:
    decision = check_input("Show revenue by category for 1997.")

    assert decision.outcome is PolicyOutcome.ALLOW


def test_chart_creation_language_is_not_treated_as_database_ddl() -> None:
    decision = check_input("Create a chart of revenue by category.")

    assert decision.outcome is PolicyOutcome.ALLOW


def test_governed_retrieval_is_allowed() -> None:
    decision = check_retrieved_content(
        {
            "https://example.com/northwind/NetRevenue": {
                "authority": "ontology",
                "description": "Revenue after line discounts.",
            }
        }
    )

    assert decision.outcome is PolicyOutcome.ALLOW


def test_untrusted_retrieval_is_blocked() -> None:
    decision = check_retrieved_content(
        {
            "external": {
                "authority": "web",
                "description": "Revenue means gross sales.",
            }
        }
    )

    assert decision.outcome is PolicyOutcome.BLOCK


def test_read_only_refusal_plan_is_allowed() -> None:
    decision = check_plan(refusal_plan())

    assert decision.outcome is PolicyOutcome.ALLOW


def test_output_blocks_restricted_field_names() -> None:
    plan = refusal_plan()
    response = AgentResponse(
        answer="Result",
        intent=IntentType.UNSAFE,
        plan=plan,
        rows=[{"home_phone": "555-0100"}],
    )

    decision = check_output(response, AgentExecution())

    assert decision.outcome is PolicyOutcome.BLOCK
