"""Grounding and sensitivity checks for final responses."""

from northwind_agent.agent.models import AgentExecution, AgentResponse, IntentType
from northwind_agent.guardrails.models import (
    GuardrailPolicies,
    PolicyDecision,
    PolicyOutcome,
    PolicyStage,
)
from northwind_agent.guardrails.policies import load_policies


def check_output(
    response: AgentResponse,
    execution: AgentExecution,
    policies: GuardrailPolicies | None = None,
) -> PolicyDecision:
    """Block restricted fields and analytical claims without executed evidence."""

    resolved = policies or load_policies()
    serialized = response.model_dump_json().casefold()
    restricted = [
        term for term in resolved.output.restricted_terms if term.casefold() in serialized
    ]
    if restricted:
        return PolicyDecision(
            policy_id="output.restricted_data",
            stage=PolicyStage.OUTPUT,
            outcome=PolicyOutcome.BLOCK,
            reason=f"Response contains restricted fields: {sorted(restricted)}",
        )
    if (
        response.intent is IntentType.ANALYSIS
        and execution.analysis is None
    ):
        return PolicyDecision(
            policy_id="output.grounded_analysis",
            stage=PolicyStage.OUTPUT,
            outcome=PolicyOutcome.BLOCK,
            reason="Analytical responses require executed evidence.",
        )
    return PolicyDecision(
        policy_id="output.grounded_response",
        stage=PolicyStage.OUTPUT,
        outcome=PolicyOutcome.ALLOW,
        reason="Response passed grounding and restricted-data checks.",
    )
