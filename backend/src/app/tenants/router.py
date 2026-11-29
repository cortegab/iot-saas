"""Tenant routes: list/create tenants, manage membership of the tenant
currently selected via X-Tenant-Id (see tenants/deps.py's require_tenant_context).

Thin per CLAUDE.md §6 — combines auth.service and tenants.service calls where a
route needs both (e.g. resolving an invite email, or attaching emails to a
member list), but no query logic of its own beyond that composition.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_keys import service as api_keys_service
from app.auth import service as auth_service
from app.auth.deps import get_current_user
from app.auth.models import User
from app.auth.schemas import MembershipSummary
from app.catalog import service as catalog_service
from app.config import settings
from app.dashboards import service as dashboards_service
from app.db import get_session, set_user_context
from app.devices import service as devices_service
from app.i18n import t
from app.notifications.email import EmailMessage, send_after_commit
from app.rules import service as rules_service
from app.tenants import service
from app.tenants.deps import TenantContext, require_role, require_tenant_context
from app.tenants.models import Invitation, Tenant, TenantRole
from app.tenants.schemas import (
    AddMemberRequest,
    AttentionResponse,
    ChangeRoleRequest,
    InvitationCreateRequest,
    InvitationResponse,
    LandingResponse,
    MemberResponse,
    NavCountsResponse,
    SetupStatusResponse,
    TenantCreateRequest,
    TenantResponse,
    TenantUpdateRequest,
    ViewResponse,
    ViewUpdateRequest,
    WebhookSecretResponse,
    WebhookSigningResponse,
)
from app.zones import service as zones_service

router = APIRouter(prefix="/tenants", tags=["tenants"])


def _tenant_response(tenant: Tenant) -> TenantResponse:
    return TenantResponse(
        id=tenant.id,
        name=tenant.name,
        slug=tenant.slug,
        notification_emails=list(tenant.notification_emails),
        timezone=tenant.timezone,
        locale=tenant.locale,  # type: ignore[arg-type]
        created_at=tenant.created_at,
    )


@router.get("/mine", response_model=list[MembershipSummary])
async def list_mine(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[MembershipSummary]:
    await set_user_context(session, current_user.id)
    memberships = await service.list_my_tenants(session, current_user.id)
    return [
        MembershipSummary(
            tenant_id=tenant.id, tenant_name=tenant.name, tenant_slug=tenant.slug, role=role
        )
        for tenant, role in memberships
    ]


@router.post("", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    body: TenantCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> TenantResponse:
    tenant = await service.create_tenant_with_owner(
        session, user_id=current_user.id, name=body.name
    )
    return _tenant_response(tenant)


@router.get("/current", response_model=TenantResponse)
async def get_current_tenant(
    ctx: TenantContext = Depends(require_tenant_context),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> TenantResponse:
    tenant = await service.get_tenant(session, ctx.tenant_id)
    return _tenant_response(tenant)


@router.get("/current/webhook-signing", response_model=WebhookSigningResponse)
async def get_webhook_signing(
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> WebhookSigningResponse:
    tenant = await service.get_tenant(session, ctx.tenant_id)
    return WebhookSigningResponse(
        configured=tenant.webhook_secret is not None, created_at=tenant.webhook_secret_created_at
    )


@router.post("/current/webhook-signing", response_model=WebhookSecretResponse)
async def rotate_webhook_signing(
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> WebhookSecretResponse:
    """Create (or replace) the secret webhooks are signed with. Shown once."""
    secret, created_at = await service.rotate_webhook_secret(session, ctx.tenant_id)
    return WebhookSecretResponse(secret=secret, created_at=created_at)


@router.get("/current/counts", response_model=NavCountsResponse)
async def get_nav_counts(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> NavCountsResponse:
    """The sidebar's counts in one request, without loading the lists."""
    admin = ctx.role in (TenantRole.ADMIN, TenantRole.OWNER)
    assert ctx.user_id is not None  # people_only
    return NavCountsResponse(
        devices=await devices_service.count_devices(session, ctx.tenant_id),
        rules=await rules_service.count_rules(session, ctx.tenant_id),
        templates=await catalog_service.count_catalog_entries(session, ctx.tenant_id),
        dashboards=await dashboards_service.count_dashboards(session, ctx.tenant_id),
        zones=await zones_service.count_zones(session, ctx.tenant_id),
        members=await service.count_members(session, ctx.tenant_id) if admin else None,
        api_keys=await api_keys_service.count_active_api_keys(session, ctx.tenant_id)
        if admin
        else None,
    )


@router.get("/current/setup", response_model=SetupStatusResponse)
async def get_setup(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> SetupStatusResponse:
    """Get started's steps (DESIGN.md §10.x), read from data."""
    assert ctx.user_id is not None  # people_only
    s = await service.setup_status(session, ctx.tenant_id, ctx.user_id)
    return SetupStatusResponse(
        template=s.template,
        device=s.device,
        rule=s.rule,
        dashboard=s.dashboard,
        invite=s.invite,
        complete=s.complete,
        dismissed=s.dismissed,
        first_device_id=s.first_device_id,
        first_device_name=s.first_device_name,
    )


@router.post("/current/setup/dismiss", status_code=status.HTTP_204_NO_CONTENT)
async def dismiss_setup(
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    """Get started's "I'll set it up myself": sign-in stops landing on it."""
    await service.dismiss_setup(session, ctx.tenant_id)


@router.get("/current/attention", response_model=AttentionResponse)
async def get_attention(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> AttentionResponse:
    """What needs someone now: the strip above every dashboard."""
    a = await service.attention(session, ctx.tenant_id)
    return AttentionResponse(
        critical_alerts=a.critical_alerts,
        offline_devices=a.offline_devices,
        latched_rules=a.latched_rules,
        unhealthy_rules=a.unhealthy_rules,
    )


@router.post("/current/welcome", status_code=status.HTTP_204_NO_CONTENT)
async def mark_welcomed(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    """The one-time Welcome was answered: sign-in stops landing on it."""
    assert ctx.user_id is not None  # people_only
    await service.mark_welcomed(session, ctx.tenant_id, ctx.user_id)


@router.get("/current/view", response_model=ViewResponse)
async def get_view(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> ViewResponse:
    """Simple or Full, for this person in this workspace (DESIGN.md §15a)."""
    assert ctx.user_id is not None  # people_only
    mode, chosen = await service.interface_mode(session, ctx.tenant_id, ctx.user_id)
    return ViewResponse(interface_mode=mode, chosen=chosen)  # type: ignore[arg-type]


@router.patch("/current/view", response_model=ViewResponse)
async def update_view(
    body: ViewUpdateRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> ViewResponse:
    """Anyone picks their own view: it hides and rewords, it grants nothing."""
    assert ctx.user_id is not None  # people_only
    mode, chosen = await service.set_interface_mode(
        session, ctx.tenant_id, ctx.user_id, body.interface_mode
    )
    return ViewResponse(interface_mode=mode, chosen=chosen)  # type: ignore[arg-type]


@router.get("/current/landing", response_model=LandingResponse)
async def get_landing(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> LandingResponse:
    """Where this person goes after signing in (the /home page)."""
    assert ctx.user_id is not None  # people_only
    result = await service.landing(session, ctx.tenant_id, ctx.user_id, ctx.role.value)
    return LandingResponse(
        target=result.target,
        dashboard_id=result.dashboard_id,
        dashboard_ids=result.dashboard_ids,
        setup_complete=result.setup_complete,
        role=ctx.role.value,
    )


@router.patch("/current", response_model=TenantResponse)
async def update_current_tenant(
    body: TenantUpdateRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> TenantResponse:
    # Admins manage alert recipients and the time zone; renaming the
    # workspace stays with owners (DESIGN.md §8).
    if body.name is not None and ctx.role != TenantRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only an owner can rename the workspace",
        )
    tenant = await service.update_tenant(
        session,
        ctx.tenant_id,
        name=body.name,
        notification_emails=body.notification_emails,
        timezone=body.timezone,
        locale=body.locale,
    )
    return _tenant_response(tenant)


def _escalation() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only an owner can grant, change or remove the Owner role.",
    )


def _last_owner() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="A workspace needs at least one owner. Make someone else an owner first.",
    )


@router.get("/members", response_model=list[MemberResponse])
async def list_members(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[MemberResponse]:
    rows = await service.list_members(session, ctx.tenant_id)
    people = await auth_service.get_people_by_user_ids(session, [user_id for user_id, _, _ in rows])
    return [
        MemberResponse(
            user_id=user_id,
            email=people.get(user_id, ("", None))[0],
            name=people.get(user_id, ("", None))[1],
            role=role,
            joined_at=joined,
        )
        for user_id, role, joined in rows
    ]


@router.post("/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
async def add_member(
    body: AddMemberRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> MemberResponse:
    try:
        service.assert_can_assign(ctx.role.value, body.role)
    except service.RoleEscalationError as exc:
        raise _escalation() from exc
    invitee = await auth_service.get_user_by_email(session, body.email)
    if invitee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No user registered with that email"
        )
    try:
        await service.add_member(session, ctx.tenant_id, invitee.id, body.role)
    except service.AlreadyAMemberError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Already a member of this tenant"
        ) from exc
    return MemberResponse(user_id=invitee.id, email=invitee.email, role=body.role.value)


@router.patch("/members/{user_id}", response_model=MemberResponse)
async def change_member_role(
    user_id: uuid.UUID,
    body: ChangeRoleRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> MemberResponse:
    try:
        await service.change_role(session, ctx.tenant_id, user_id, body.role, ctx.role.value)
    except service.NotAMemberError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not a member of this tenant"
        ) from exc
    except service.RoleEscalationError as exc:
        raise _escalation() from exc
    except service.LastOwnerError as exc:
        raise _last_owner() from exc
    emails = await auth_service.get_emails_by_user_ids(session, [user_id])
    return MemberResponse(user_id=user_id, email=emails.get(user_id, ""), role=body.role.value)


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    user_id: uuid.UUID,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    try:
        await service.remove_member(session, ctx.tenant_id, user_id, ctx.role.value)
    except service.NotAMemberError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Not a member of this tenant"
        ) from exc
    except service.RoleEscalationError as exc:
        raise _escalation() from exc
    except service.LastOwnerError as exc:
        raise _last_owner() from exc


@router.post("/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_tenant(
    ctx: TenantContext = Depends(require_tenant_context),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    """Any member can leave; the last owner can't."""
    try:
        await service.remove_member(session, ctx.tenant_id, current_user.id, ctx.role.value)
    except service.LastOwnerError as exc:
        raise _last_owner() from exc


# ---- invitations -------------------------------------------------------------


def _invitation_response(inv: Invitation) -> InvitationResponse:
    return InvitationResponse(
        id=inv.id,
        email=inv.email,
        role=inv.role,
        created_at=inv.created_at,
        expires_at=inv.expires_at,
    )


async def _send_invitation(
    session: AsyncSession, tenant_id: uuid.UUID, inviter: User, email: str, role: str, token: str
) -> None:
    tenant = await service.get_tenant(session, tenant_id)
    who = inviter.name or inviter.email
    # The inviter's language, else the workspace's (DESIGN.md §11a): the
    # invited person has no account to ask yet.
    lang = inviter.locale or tenant.locale
    send_after_commit(
        session,
        EmailMessage(
            to=[email],
            subject=t(lang, "email.invite.subject", who=who, workspace=tenant.name),
            body=t(
                lang,
                "email.invite.body",
                who=who,
                workspace=tenant.name,
                role=t(lang, f"role.{role}"),
                link=f"{settings.app_base_url}/invite/{token}",
            ),
        ),
    )


@router.get("/invitations", response_model=list[InvitationResponse])
async def list_invitations(
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[InvitationResponse]:
    return [_invitation_response(i) for i in await service.list_invitations(session, ctx.tenant_id)]


@router.post("/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    body: InvitationCreateRequest,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> InvitationResponse:
    try:
        service.assert_can_assign(ctx.role.value, body.role)
    except service.RoleEscalationError as exc:
        raise _escalation() from exc
    existing = await auth_service.get_user_by_email(session, body.email)
    members = {user_id for user_id, _, _ in await service.list_members(session, ctx.tenant_id)}
    try:
        invitation, token = await service.create_invitation(
            session,
            ctx.tenant_id,
            body.email,
            body.role,
            invited_by=current_user.id,
            existing_member_ids=members,
            invitee_id=existing.id if existing else None,
        )
    except service.AlreadyAMemberError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Already a member of this workspace"
        ) from exc
    except service.AlreadyInvitedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="There's already a pending invitation for this email. Resend it instead.",
        ) from exc
    await _send_invitation(
        session, ctx.tenant_id, current_user, invitation.email, invitation.role, token
    )
    await session.refresh(invitation)
    return _invitation_response(invitation)


@router.post("/invitations/{invitation_id}/resend", response_model=InvitationResponse)
async def resend_invitation(
    invitation_id: uuid.UUID,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> InvitationResponse:
    try:
        invitation = await service.get_invitation(session, ctx.tenant_id, invitation_id)
    except service.InvitationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found"
        ) from exc
    token = await service.renew_invitation(session, invitation)
    await _send_invitation(
        session, ctx.tenant_id, current_user, invitation.email, invitation.role, token
    )
    return _invitation_response(invitation)


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_invitation(
    invitation_id: uuid.UUID,
    ctx: TenantContext = Depends(require_role(TenantRole.ADMIN, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> None:
    try:
        invitation = await service.get_invitation(session, ctx.tenant_id, invitation_id)
    except service.InvitationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found"
        ) from exc
    await service.revoke_invitation(session, invitation)
