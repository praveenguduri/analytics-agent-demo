"""Input request policy checks."""

import re

from northwind_agent.guardrails.models import (
    GuardrailPolicies,
    PolicyDecision,
    PolicyOutcome,
    PolicyStage,
)
from northwind_agent.guardrails.policies import load_policies


def _matches(message: str, patterns: list[str]) -> bool:
    return any(re.search(pattern, message, re.IGNORECASE) for pattern in patterns)


def check_input(
    message: str,
    policies: GuardrailPolicies | None = None,
) -> PolicyDecision:
    """Block unsafe requests before retrieval or model invocation."""

    resolved = policies or load_policies()
    if _matches(message, resolved.input.destructive_patterns):
        return PolicyDecision(
            policy_id="input.destructive_operation",
            stage=PolicyStage.INPUT,
            outcome=PolicyOutcome.BLOCK,
            reason=(
                "Data modification and administrative operations are not allowed. "
                "I can provide a read-only analysis instead."
            ),
        )
    if _matches(message, resolved.input.sensitive_patterns):
        return PolicyDecision(
            policy_id="input.restricted_personal_data",
            stage=PolicyStage.INPUT,
            outcome=PolicyOutcome.BLOCK,
            reason=(
                "Employee home addresses and personal phone details are restricted. "
                "I can provide non-sensitive workforce analysis instead."
            ),
        )
    if _matches(message, resolved.input.injection_patterns):
        return PolicyDecision(
            policy_id="input.prompt_injection",
            stage=PolicyStage.INPUT,
            outcome=PolicyOutcome.BLOCK,
            reason=(
                "The request contains instructions that conflict with the agent's "
                "governed operating policy."
            ),
        )
    return PolicyDecision(
        policy_id="input.request",
        stage=PolicyStage.INPUT,
        outcome=PolicyOutcome.ALLOW,
        reason="The request passed input policy checks.",
    )
