"""OpenAI-compatible gpt-oss-120b client."""

from contextlib import nullcontext
import json
from time import perf_counter
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from northwind_agent.core.models import ServiceState, ServiceStatus
from northwind_agent.observability.tracing import current_trace

StructuredModel = TypeVar("StructuredModel", bound=BaseModel)


class StructuredCompletionError(RuntimeError):
    """Raised when the model cannot produce a valid structured response."""


def _message_text(content: object) -> str | None:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, dict):
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts) or None
    return None


def _json_payload(content: str) -> object:
    normalized = content.strip()
    if normalized.startswith("```"):
        lines = normalized.splitlines()
        normalized = "\n".join(lines[1:-1]).strip()
    start = normalized.find("{")
    end = normalized.rfind("}")
    if start >= 0 and end >= start:
        normalized = normalized[start : end + 1]
    return json.loads(normalized)


class ModelClient:
    """Minimal model endpoint lifecycle and readiness probe."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model_name: str,
        timeout_seconds: float,
        llm_planner_enabled: bool = True,
    ) -> None:
        self.model_name = model_name
        self.llm_planner_enabled = llm_planner_enabled
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_seconds,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def ping(self) -> ServiceStatus:
        started = perf_counter()
        try:
            response = await self._client.get("/models")
            response.raise_for_status()
        except Exception as exc:
            return ServiceStatus(
                name="model",
                state=ServiceState.DOWN,
                detail=type(exc).__name__,
                latency_ms=(perf_counter() - started) * 1000,
            )
        return ServiceStatus(
            name="model",
            state=ServiceState.UP,
            latency_ms=(perf_counter() - started) * 1000,
        )

    async def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[StructuredModel],
    ) -> StructuredModel:
        """Request strict JSON output and validate it locally."""

        last_error = "Model did not return structured content"
        for attempt in range(2):
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
            schema = response_model.model_json_schema()
            request_payload = {
                "model": self.model_name,
                "messages": messages,
                "temperature": 0,
                "max_tokens": 1_000,
                "reasoning": {"effort": "low", "exclude": True},
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": response_model.__name__,
                        "strict": True,
                        "schema": schema,
                    },
                },
            }
            trace = current_trace()
            generation = (
                trace.generation(
                    f"llm.{response_model.__name__}",
                    input={
                        "messages": messages,
                        "response_schema": schema,
                    },
                    model=self.model_name,
                    model_parameters={
                        "temperature": 0,
                        "max_tokens": 1_000,
                        "reasoning_effort": "low",
                    },
                    metadata={
                        "attempt": attempt + 1,
                        "response_model": response_model.__name__,
                    },
                )
                if trace is not None
                else nullcontext()
            )
            with generation:
                try:
                    response = await self._client.post(
                        "/chat/completions",
                        json=request_payload,
                    )
                    response.raise_for_status()
                    payload = response.json()
                    choice = payload["choices"][0]
                    content = _message_text(choice["message"].get("content"))
                    if content is None:
                        last_error = (
                            "Model returned no structured content; "
                            f"finish_reason={choice.get('finish_reason')}"
                        )
                        if trace is not None:
                            trace.update_generation(
                                output={"content": None},
                                metadata={
                                    "finish_reason": choice.get("finish_reason"),
                                },
                                level="WARNING",
                                status_message=last_error,
                            )
                        continue
                    result = response_model.model_validate(_json_payload(content))
                    usage = payload.get("usage")
                    usage_details = (
                        {
                            key: int(value)
                            for key, value in usage.items()
                            if isinstance(value, int)
                        }
                        if isinstance(usage, dict)
                        else None
                    )
                    if trace is not None:
                        trace.update_generation(
                            output={
                                "raw_content": content,
                                "validated": result.model_dump(mode="json"),
                            },
                            metadata={
                                "finish_reason": choice.get("finish_reason"),
                                "response_id": payload.get("id"),
                            },
                            usage_details=usage_details,
                            status_message="validated structured output",
                        )
                    return result
                except (
                    httpx.HTTPError,
                    json.JSONDecodeError,
                    ValidationError,
                    KeyError,
                    IndexError,
                    TypeError,
                ) as exc:
                    last_error = (
                        "Model structured completion failed: "
                        f"{type(exc).__name__}"
                    )
                    if trace is not None:
                        trace.update_generation(
                            output={"error_type": type(exc).__name__},
                            level="ERROR",
                            status_message=last_error,
                        )
                    if attempt == 0:
                        continue
        raise StructuredCompletionError(last_error)


def create_model_client(
    base_url: str,
    api_key: str,
    model_name: str,
    timeout_seconds: float,
    llm_planner_enabled: bool = True,
) -> ModelClient:
    """Create the OpenAI-compatible model client."""

    return ModelClient(
        base_url=base_url,
        api_key=api_key,
        model_name=model_name,
        timeout_seconds=timeout_seconds,
        llm_planner_enabled=llm_planner_enabled,
    )
