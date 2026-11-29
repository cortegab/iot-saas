"""Pydantic request/response models for the tenant routes.

Register/login's membership list reuses app.auth.schemas.MembershipSummary
(same tenant_id/tenant_name/role shape) rather than duplicating it here.
"""

import re
import uuid
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator

from app.tenants.models import TenantRole

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


class TenantCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class TenantUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    # Recipient list for rule notification email alerts. Bare `str` — the repo
    # has no `pydantic[email]` dependency (see auth/schemas.py). At most 50, so
    # a fat-fingered paste can't blow up every alert.
    notification_emails: list[str] | None = Field(default=None, max_length=50)
    timezone: str | None = Field(default=None, max_length=64)
    locale: Literal["en", "es"] | None = None

    @field_validator("notification_emails")
    @classmethod
    def _emails(cls, emails: list[str] | None) -> list[str] | None:
        if emails is None:
            return None
        cleaned = [e.strip().lower() for e in emails if e.strip()]
        bad = [e for e in cleaned if not _EMAIL.fullmatch(e)]
        if bad:
            raise ValueError(f"Not an email address: {bad[0]}")
        return list(dict.fromkeys(cleaned))

    @field_validator("timezone")
    @classmethod
    def _zone(cls, zone: str | None) -> str | None:
        if zone is None:
            return None
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown time zone: {zone}") from exc
        return zone


LandingTarget = Literal["setup", "welcome", "dashboard", "devices"]


class SetupStatusResponse(BaseModel):
    """Get started (DESIGN.md §10.x), each step read from data, never ticked."""

    template: bool
    device: bool
    rule: bool
    dashboard: bool
    # Optional: someone else joined or was invited.
    invite: bool
    complete: bool
    dismissed: bool
    # The device heard from most recently, for the page's live first reading.
    first_device_id: uuid.UUID | None = None
    first_device_name: str | None = None


InterfaceMode = Literal["simple", "full"]


class ViewResponse(BaseModel):
    """This person's view of the workspace (DESIGN.md §15a Simple view)."""

    interface_mode: InterfaceMode
    # False while it's the role's default (Viewer: simple; Owner, Admin: full).
    chosen: bool


class ViewUpdateRequest(BaseModel):
    # null goes back to the role's default.
    interface_mode: InterfaceMode | None


class LandingResponse(BaseModel):
    """Where this person goes after signing in (/home). `dashboard_id` is their
    default; without one the page picks the dashboard opened last on this
    browser from `dashboard_ids` (most recently changed first)."""

    target: LandingTarget
    dashboard_id: uuid.UUID | None
    dashboard_ids: list[uuid.UUID]
    setup_complete: bool
    role: str


class AttentionResponse(BaseModel):
    """What needs someone now, for the strip above dashboards (DESIGN.md §8).
    Alerts count rows of repeats, as the notifications page does."""

    critical_alerts: int
    offline_devices: int
    latched_rules: int
    unhealthy_rules: int


class NavCountsResponse(BaseModel):
    """The sidebar's counts in one request, instead of every list (DESIGN.md §4).
    Members and API keys are null for roles that can't manage them."""

    devices: int
    rules: int
    templates: int
    dashboards: int
    zones: int
    members: int | None
    api_keys: int | None


class TenantResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    notification_emails: list[str]
    timezone: str
    # Language of emails to the listed alert addresses (DESIGN.md §11a).
    locale: Literal["en", "es"] = "en"
    created_at: datetime


class MemberResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    role: str
    name: str | None = None
    joined_at: datetime | None = None


class InvitationCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: TenantRole = TenantRole.VIEWER


class InvitationResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    created_at: datetime
    expires_at: datetime


class AddMemberRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: TenantRole = TenantRole.VIEWER


class ChangeRoleRequest(BaseModel):
    role: TenantRole


class WebhookSigningResponse(BaseModel):
    """Whether the workspace signs its webhooks, and since when. The secret
    itself is shown only once, by the rotate call."""

    configured: bool
    created_at: datetime | None = None


class WebhookSecretResponse(BaseModel):
    secret: str
    created_at: datetime
