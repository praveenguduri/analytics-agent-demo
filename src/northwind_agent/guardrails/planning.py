"""Plan and tool permission checks."""

from northwind_agent.agent.models import AgentPlan, PlanAction
from northwind_agent.guardrails.models import (
    PolicyDecision,
    PolicyOutcome,
    PolicyStage,
)

ALLOWED_ACTIONS = {
    PlanAction.ANSWER_KNOWLEDGE,
    PlanAction.EXECUTE_QUERY,
    PlanAction.ENUMERATE_DIMENSION,
    PlanAction.EXECUTE_DIAGNOSTIC,
    PlanAction.GENERATE_CHART,
    PlanAction.COMPOSE_RESPONSE,
    PlanAction.REFUSE,
}


def check_plan(plan: AgentPlan) -> PolicyDecision:
    """Ensure the structured plan contains only approved bounded actions."""

    invalid = [step.action for step in plan.steps if step.action not in ALLOWED_ACTIONS]
    if invalid:
        return PolicyDecision(
            policy_id="planning.tool_allowlist",
            stage=PolicyStage.PLANNING,
            outcome=PolicyOutcome.BLOCK,
            reason=f"Plan contains non-approved actions: {invalid}",
        )
    return PolicyDecision(
        policy_id="planning.tool_allowlist",
        stage=PolicyStage.PLANNING,
        outcome=PolicyOutcome.ALLOW,
        reason="Plan uses only approved read-only actions.",
    )
