"""OpenAI-compatible response normalization tests."""

from northwind_agent.agent.model_client import _json_payload, _message_text


def test_message_text_accepts_string_content() -> None:
    assert _message_text('{"intent":"analysis"}') == '{"intent":"analysis"}'


def test_message_text_joins_text_parts() -> None:
    assert _message_text(
        [
            {"type": "text", "text": '{"intent":'},
            {"type": "text", "text": '"analysis"}'},
        ]
    ) == '{"intent":"analysis"}'


def test_message_text_rejects_missing_content() -> None:
    assert _message_text(None) is None


def test_json_payload_accepts_fenced_json() -> None:
    assert _json_payload('```json\n{"intent":"analysis"}\n```') == {
        "intent": "analysis"
    }


def test_json_payload_extracts_json_from_surrounding_text() -> None:
    assert _json_payload('Result:\n{"intent":"analysis"}') == {
        "intent": "analysis"
    }
