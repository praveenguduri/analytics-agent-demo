"""Policy definitions and loading."""

from functools import lru_cache

import yaml

from northwind_agent.core.paths import asset_path
from northwind_agent.guardrails.models import GuardrailPolicies


@lru_cache(maxsize=1)
def load_policies() -> GuardrailPolicies:
    """Load version-controlled guardrail policy configuration."""

    payload = yaml.safe_load(
        asset_path("config", "policies.yaml").read_text(encoding="utf-8")
    )
    return GuardrailPolicies.model_validate(payload)
