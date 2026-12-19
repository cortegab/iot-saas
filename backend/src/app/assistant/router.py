"""Assistant routes for the web app (docs/plans/alexa-voice-ai.md, PR 4).
Thin: validation, role, delegation. Any member can ask; only owners and
admins get commands proposed and confirmed."""

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import service
from app.assistant.schemas import (
    AskRequest,
    AskResponse,
    AssistantStatusResponse,
    ConfirmRequest,
    ConfirmResponse,
    PendingActionResponse,
)
from app.config import settings
from app.db import get_session
from app.i18n import locale_from_header
from app.tenants.deps import TenantContext, require_role
from app.tenants.models import TenantRole

router = APIRouter(prefix="/assistant", tags=["assistant"])

_CONTROL_ROLES = (TenantRole.OWNER, TenantRole.ADMIN)


@router.get("/status", response_model=AssistantStatusResponse)
async def assistant_status(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> AssistantStatusResponse:
    return AssistantStatusResponse(
        enabled=service.enabled(),
        used_this_month=await service.used_this_month(session, ctx.tenant_id),
        monthly_limit=settings.assistant_monthly_limit,
    )


@router.post("/ask", response_model=AskResponse)
async def ask(
    body: AskRequest,
    accept_language: str | None = Header(default=None),
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> AskResponse:
    assert ctx.user_id is not None
    try:
        result = await service.ask(
            session,
            ctx.tenant_id,
            ctx.user_id,
            question=body.question,
            conversation_id=body.conversation_id,
            channel="web",
            locale=locale_from_header(accept_language),
            can_control=ctx.role in _CONTROL_ROLES,
        )
    except service.AssistantOffError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The assistant is off") from exc
    except service.AssistantQuotaError as exc:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "This workspace used its assistant questions for the month",
        ) from exc
    except service.AssistantUnavailableError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The assistant isn't available right now"
        ) from exc
    pending = result.pending_action
    return AskResponse(
        conversation_id=result.conversation_id,
        answer=result.answer,
        pending_action=PendingActionResponse(id=pending.id, summary=pending.summary)
        if pending
        else None,
        rule_link=result.rule_link,
    )


@router.post("/actions/{action_id}/confirm", response_model=ConfirmResponse)
async def confirm(
    action_id: str,
    body: ConfirmRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> ConfirmResponse:
    assert ctx.user_id is not None
    result = await service.confirm_action(
        session, ctx.tenant_id, ctx.user_id, action_id, conversation_id=body.conversation_id
    )
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This action expired or was already used")
    return ConfirmResponse(outcome=result.outcome, summary=result.summary)
