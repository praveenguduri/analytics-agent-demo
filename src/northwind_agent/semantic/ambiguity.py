"""Ambiguity detection and governed defaults."""

from northwind_agent.semantic.models import SemanticResolution


def resolve_ambiguity(
    resolution: SemanticResolution,
    policy_action: str | None,
) -> SemanticResolution:
    """Attach a governed ambiguity decision without inventing a definition."""

    if resolution.selected is None or resolution.selected.node_type != "Concept":
        return resolution
    if policy_action == "apply_default_and_disclose":
        return resolution.model_copy(
            update={
                "requires_clarification": False,
                "ambiguity_policy": policy_action,
            }
        )
    return resolution.model_copy(
        update={
            "requires_clarification": True,
            "ambiguity_policy": policy_action,
        }
    )
