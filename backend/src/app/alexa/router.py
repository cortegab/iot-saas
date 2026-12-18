"""POST /alexa/directive: the Lambda `iodriven-alexa` forwards every Smart
Home directive here, with the person's account-linking token as the bearer
(docs/plans/alexa-voice-ai.md, PR 2). Thin: validation and delegation."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.alexa import custom, events, service
from app.db import get_session
from app.oauth.clients import ASSISTANT_USE, DEVICES_CONTROL
from app.oauth.deps import require_oauth_scope
from app.oauth.service import OAuthPrincipal

router = APIRouter(prefix="/alexa", tags=["alexa"])


class DirectiveEnvelope(BaseModel):
    """Alexa's `{"directive": {...}}`. Untrusted input: only the envelope is
    checked here; the service reads the rest defensively."""

    directive: dict[str, Any] = Field(...)


@router.post("/directive", include_in_schema=False)
async def directive(
    body: DirectiveEnvelope,
    principal: OAuthPrincipal = Depends(require_oauth_scope(DEVICES_CONTROL)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict[str, Any]:
    header = body.directive.get("header") or {}
    if header.get("namespace") == "Alexa.Authorization" and header.get("name") == "AcceptGrant":
        return await events.handle_accept_grant(
            session, principal.tenant_id, principal.grant_id, body.directive
        )
    return await service.handle(session, principal.tenant_id, principal.user_id, body.directive)


class CustomRequestEnvelope(BaseModel):
    """An Alexa Custom-model request (`version`, `session`, `context`,
    `request`). Untrusted: the handler reads it defensively."""

    request: dict[str, Any] = Field(...)
    session: dict[str, Any] | None = None
    context: dict[str, Any] | None = None
    version: str | None = None


@router.post("/assistant", include_in_schema=False)
async def voice_assistant(
    body: CustomRequestEnvelope,
    principal: OAuthPrincipal = Depends(require_oauth_scope(ASSISTANT_USE)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> dict[str, Any]:
    return await custom.handle(session, principal, body.model_dump())
