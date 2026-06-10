"""Trace and audit payload redaction."""

import re

SECRET_PATTERN = re.compile(
    r"(?i)\b(api[_ -]?key|password|secret|authorization|token)\b"
    r"(\s*[:=]\s*)([^\s,;]+)"
)


def redact_text(value: str, max_length: int = 4_000) -> str:
    """Remove common inline credentials and bound persisted text."""

    redacted = SECRET_PATTERN.sub(r"\1\2[REDACTED]", value)
    return redacted[:max_length]


def redact_payload(payload: object) -> object:
    """Recursively redact trace metadata without changing its structure."""

    if isinstance(payload, str):
        return redact_text(payload)
    if isinstance(payload, dict):
        return {
            str(key): (
                "[REDACTED]"
                if str(key).casefold()
                in {"api_key", "password", "secret", "authorization", "token"}
                else redact_payload(value)
            )
            for key, value in payload.items()
        }
    if isinstance(payload, list):
        return [redact_payload(value) for value in payload]
    if isinstance(payload, tuple):
        return [redact_payload(value) for value in payload]
    return payload
