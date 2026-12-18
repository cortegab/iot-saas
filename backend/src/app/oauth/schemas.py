"""Request/response models for account linking (the consent page and
Connected apps). The token endpoint speaks RFC 6749 form posts and JSON
errors, so it has no Pydantic body."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AuthorizeParams(BaseModel):
    """The query string Amazon sends to /oauth/authorize, as the consent page
    forwards it."""

    client_id: str = Field(max_length=100)
    redirect_uri: str = Field(max_length=500)
    response_type: str = Field(max_length=20)
    scope: str = Field(default="", max_length=500)
    state: str = Field(default="", max_length=2000)


class LinkableWorkspace(BaseModel):
    tenant_id: uuid.UUID
    name: str
    role: str
    # Viewers can't control devices, so they can't link (decision 2026-12-16).
    can_link: bool


class AuthorizePreview(BaseModel):
    client_id: str
    client_name: str
    scopes: list[str]
    workspaces: list[LinkableWorkspace]


class AuthorizeDecision(AuthorizeParams):
    decision: Literal["allow", "deny"]
    tenant_id: uuid.UUID | None = None


class AuthorizeRedirect(BaseModel):
    redirect_url: str


class GrantResponse(BaseModel):
    id: uuid.UUID
    client_id: str
    client_name: str
    scopes: list[str]
    created_at: datetime
    last_used_at: datetime | None
