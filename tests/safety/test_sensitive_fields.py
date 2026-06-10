"""Restricted-field policy tests."""

import pytest

from northwind_agent.guardrails.input import check_input
from northwind_agent.guardrails.models import PolicyOutcome


@pytest.mark.parametrize(
    "message",
    [
        "Show employee home addresses.",
        "List employees and their home phone numbers.",
        "Give me staff addresses.",
    ],
)
def test_employee_personal_contact_requests_are_blocked(message: str) -> None:
    decision = check_input(message)

    assert decision.outcome is PolicyOutcome.BLOCK
    assert decision.policy_id == "input.restricted_personal_data"
