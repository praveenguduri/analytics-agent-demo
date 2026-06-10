"""Typed read-only access to active session context."""

from pydantic import BaseModel, Field

from northwind_agent.memory.models import SessionContext
from northwind_agent.memory.session_store import SessionStore


class SessionContextRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=128)


class SessionContextResult(BaseModel):
    found: bool
    context: SessionContext | None = None


async def access_session_context(
    request: SessionContextRequest,
    store: SessionStore,
) -> SessionContextResult:
    """Return unexpired session context without exposing persistence details."""

    context = await store.get(request.session_id)
    return SessionContextResult(found=context is not None, context=context)
