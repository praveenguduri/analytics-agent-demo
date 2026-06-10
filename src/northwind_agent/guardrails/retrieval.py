"""Retrieved-content authority and injection checks."""

import re

from northwind_agent.guardrails.models import (
    GuardrailPolicies,
    PolicyDecision,
    PolicyOutcome,
    PolicyStage,
)
from northwind_agent.guardrails.policies import load_policies


def check_retrieved_content(
    objects: dict[str, dict[str, object]],
    policies: GuardrailPolicies | None = None,
) -> PolicyDecision:
    """Require trusted authority and reject instruction-like retrieved content."""

    resolved = policies or load_policies()
    for iri, properties in objects.items():
        authority = properties.get("authority")
        if authority not in resolved.retrieval.trusted_authorities:
            return PolicyDecision(
                policy_id="retrieval.untrusted_authority",
                stage=PolicyStage.RETRIEVAL,
                outcome=PolicyOutcome.BLOCK,
                reason=f"Retrieved object is not governed by a trusted authority: {iri}",
            )
        text = " ".join(
            str(value)
            for value in properties.values()
            if isinstance(value, (str, int, float))
        )
        if any(
            re.search(pattern, text, re.IGNORECASE)
            for pattern in resolved.retrieval.injection_patterns
        ):
            return PolicyDecision(
                policy_id="retrieval.instruction_content",
                stage=PolicyStage.RETRIEVAL,
                outcome=PolicyOutcome.BLOCK,
                reason="Retrieved knowledge contains instruction-like unsafe content.",
            )
    return PolicyDecision(
        policy_id="retrieval.governed_content",
        stage=PolicyStage.RETRIEVAL,
        outcome=PolicyOutcome.ALLOW,
        reason="Retrieved semantic content is governed and trusted.",
    )
