"""Policy definitions and loading."""

from functools import lru_cache
from pathlib import Path

import yaml

from northwind_agent.guardrails.models import GuardrailPolicies

ROOT = Path(__file__).resolve().parents[3]


@lru_cache(maxsize=1)
def load_policies() -> GuardrailPolicies:
    """Load version-controlled guardrail policy configuration."""

    payload = yaml.safe_load(
        (ROOT / "config/policies.yaml").read_text(encoding="utf-8")
    )
    return GuardrailPolicies.model_validate(payload)
