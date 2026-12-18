"""Account linking: an OAuth 2.0 authorization-code server (RFC 6749) for
Alexa now and other voice platforms later (docs/plans/alexa-voice-ai.md).

- The consent page (a signed-in user) asks for a code; the code lives in Redis
  for 5 minutes and works once (GETDEL).
- The token endpoint trades the code for a grant row, an access token and a
  refresh token. The refresh token doesn't rotate: it works until the grant is
  revoked, so a lost response can never lock a voice platform out.
- Access tokens are JWTs with their own `type` and `aud`, so a normal app
  login never accepts one and they never accept each other's.
- Every use re-checks that the person is still a member with a role that can
  control devices; a removed member's link stops working at once.
"""

import hashlib
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import jwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service as auth_service
from app.config import settings
from app.db import set_tenant_context, set_user_context
from app.oauth import clients
from app.oauth.clients import OAuthClient
from app.oauth.models import OAuthGrant
from app.redis import redis_client
from app.tenants import service as tenants_service
from app.tenants.models import TenantRole

CODE_TTL_SECONDS = 300
ACCESS_TOKEN_TTL_SECONDS = 3600
ACCESS_TOKEN_TYPE = "oauth_access"
REFRESH_PREFIX = "iodr"
# Roles that may control actuators, and so may link (decision 2026-12-16).
LINKING_ROLES = frozenset({TenantRole.OWNER.value, TenantRole.ADMIN.value})


class InvalidAuthorizeRequestError(Exception):
    """Unknown client or redirect URI: never redirect back (RFC 6749 §4.1.2.1)."""


class OAuthError(Exception):
    """An RFC 6749 error code (`invalid_grant`, `invalid_scope`, …)."""

    def __init__(self, error: str, description: str = "") -> None:
        super().__init__(description or error)
        self.error = error
        self.description = description


@dataclass(frozen=True)
class ValidAuthorize:
    client: OAuthClient
    redirect_uri: str
    scopes: list[str]
    state: str


@dataclass(frozen=True)
class TokenSet:
    access_token: str
    refresh_token: str
    expires_in: int
    scopes: list[str]


@dataclass(frozen=True)
class OAuthPrincipal:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    grant_id: uuid.UUID
    client_id: str
    scopes: frozenset[str]
    role: TenantRole


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _code_key(code: str) -> str:
    return f"oauth:code:{_sha256(code)}"


def validate_authorize(
    client_id: str, redirect_uri: str, response_type: str, scope: str, state: str
) -> ValidAuthorize:
    """Check an authorize request. Raises InvalidAuthorizeRequestError when the
    error can't be sent back to the client, OAuthError when it can."""
    client = clients.get_client(client_id)
    if client is None:
        raise InvalidAuthorizeRequestError("This app isn't set up to link.")
    if redirect_uri not in client.redirect_uris:
        raise InvalidAuthorizeRequestError("This link came from an address we don't recognise.")
    if response_type != "code":
        raise OAuthError("unsupported_response_type")
    requested = scope.split() if scope.strip() else sorted(client.scopes)
    if not requested or any(s not in client.scopes for s in requested):
        raise OAuthError("invalid_scope")
    return ValidAuthorize(client, redirect_uri, sorted(set(requested)), state)


def redirect_with(redirect_uri: str, params: dict[str, str]) -> str:
    separator = "&" if "?" in redirect_uri else "?"
    return f"{redirect_uri}{separator}{urlencode({k: v for k, v in params.items() if v})}"


async def issue_code(
    session: AsyncSession, request: ValidAuthorize, user_id: uuid.UUID, tenant_id: uuid.UUID
) -> str:
    """The redirect URL carrying a fresh code. The caller's user context must be
    set (auth.deps did it), so the membership lookup sees their rows."""
    role = await tenants_service.verify_membership(session, user_id, tenant_id)
    if role not in LINKING_ROLES:
        raise OAuthError("access_denied", "Only owners and admins can link this workspace.")
    code = secrets.token_urlsafe(32)
    payload = {
        "user_id": str(user_id),
        "tenant_id": str(tenant_id),
        "client_id": request.client.client_id,
        "redirect_uri": request.redirect_uri,
        "scopes": request.scopes,
    }
    await redis_client.set(_code_key(code), json.dumps(payload), ex=CODE_TTL_SECONDS)
    return redirect_with(request.redirect_uri, {"code": code, "state": request.state})


def authenticate_client(client_id: str, client_secret: str) -> OAuthClient:
    client = clients.get_client(client_id)
    if client is None or not client.secret_matches(client_secret):
        raise OAuthError("invalid_client")
    return client


def _access_token(grant: OAuthGrant, role: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(grant.user_id),
        "tid": str(grant.tenant_id),
        "gid": str(grant.id),
        "scope": " ".join(grant.scopes),
        "role": role,
        "type": ACCESS_TOKEN_TYPE,
        "aud": grant.client_id,
        "iat": now,
        "exp": now + timedelta(seconds=ACCESS_TOKEN_TTL_SECONDS),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(
        payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )


async def _linking_role(session: AsyncSession, user_id: uuid.UUID, tenant_id: uuid.UUID) -> str:
    await set_user_context(session, user_id)
    role = await tenants_service.verify_membership(session, user_id, tenant_id)
    if role not in LINKING_ROLES:
        raise OAuthError("invalid_grant", "No longer allowed to control this workspace.")
    return role


async def exchange_code(
    session: AsyncSession, client: OAuthClient, code: str, redirect_uri: str
) -> TokenSet:
    raw = await redis_client.getdel(_code_key(code))
    if raw is None:
        raise OAuthError("invalid_grant", "The code is unknown, used or expired.")
    data = json.loads(raw)
    if data["client_id"] != client.client_id or data["redirect_uri"] != redirect_uri:
        raise OAuthError("invalid_grant", "The code was issued to another client or address.")
    user_id = uuid.UUID(data["user_id"])
    tenant_id = uuid.UUID(data["tenant_id"])
    role = await _linking_role(session, user_id, tenant_id)
    await set_tenant_context(session, tenant_id)

    # Linking again replaces the earlier link from the same person to the same app.
    now = datetime.now(UTC)
    await session.execute(
        update(OAuthGrant)
        .where(
            OAuthGrant.tenant_id == tenant_id,
            OAuthGrant.user_id == user_id,
            OAuthGrant.client_id == client.client_id,
            OAuthGrant.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    secret = secrets.token_urlsafe(32)
    grant = OAuthGrant(
        tenant_id=tenant_id,
        user_id=user_id,
        client_id=client.client_id,
        scopes=list(data["scopes"]),
        refresh_hash=auth_service.hash_secret(secret),
        last_used_at=now,
    )
    session.add(grant)
    await session.flush()
    return TokenSet(
        access_token=_access_token(grant, role),
        refresh_token=f"{REFRESH_PREFIX}.{tenant_id}.{grant.id}.{secret}",
        expires_in=ACCESS_TOKEN_TTL_SECONDS,
        scopes=grant.scopes,
    )


async def refresh(session: AsyncSession, client: OAuthClient, refresh_token: str) -> TokenSet:
    parts = refresh_token.split(".")
    if len(parts) != 4 or parts[0] != REFRESH_PREFIX:
        raise OAuthError("invalid_grant")
    try:
        tenant_id, grant_id = uuid.UUID(parts[1]), uuid.UUID(parts[2])
    except ValueError as exc:
        raise OAuthError("invalid_grant") from exc
    secret = parts[3]
    # The ids only choose which row to look at; the secret is what proves it.
    await set_tenant_context(session, tenant_id)
    grant = (
        await session.execute(select(OAuthGrant).where(OAuthGrant.id == grant_id))
    ).scalar_one_or_none()
    if (
        grant is None
        or grant.revoked_at is not None
        or grant.client_id != client.client_id
        or not await auth_service.verify_secret_off_loop(secret, grant.refresh_hash)
    ):
        raise OAuthError("invalid_grant")
    try:
        role = await _linking_role(session, grant.user_id, tenant_id)
    except OAuthError:
        grant.revoked_at = datetime.now(UTC)
        await session.flush()
        raise
    grant.last_used_at = datetime.now(UTC)
    await session.flush()
    return TokenSet(
        access_token=_access_token(grant, role),
        refresh_token=refresh_token,
        expires_in=ACCESS_TOKEN_TTL_SECONDS,
        scopes=grant.scopes,
    )


class InvalidOAuthTokenError(Exception):
    pass


async def authenticate_access_token(
    session: AsyncSession, token: str, required_scope: str
) -> OAuthPrincipal:
    """A linked app's access token → who and where, with the user and tenant
    context set for RLS. Raises InvalidOAuthTokenError (401) for a bad, expired
    or revoked token, PermissionError (403) for a missing scope or role."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            audience=clients.client_ids(),
        )
        if payload.get("type") != ACCESS_TOKEN_TYPE:
            raise InvalidOAuthTokenError
        user_id = uuid.UUID(payload["sub"])
        tenant_id = uuid.UUID(payload["tid"])
        grant_id = uuid.UUID(payload["gid"])
        scopes = frozenset(str(payload.get("scope", "")).split())
        client_id = str(payload["aud"])
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise InvalidOAuthTokenError from exc

    await set_user_context(session, user_id)
    await set_tenant_context(session, tenant_id)
    grant = (
        await session.execute(
            select(OAuthGrant.id).where(OAuthGrant.id == grant_id, OAuthGrant.revoked_at.is_(None))
        )
    ).scalar_one_or_none()
    if grant is None:
        raise InvalidOAuthTokenError
    role = await tenants_service.verify_membership(session, user_id, tenant_id)
    if role is None:
        raise InvalidOAuthTokenError
    if required_scope not in scopes or role not in LINKING_ROLES:
        raise PermissionError
    return OAuthPrincipal(user_id, tenant_id, grant_id, client_id, scopes, TenantRole(role))


async def list_grants(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> list[OAuthGrant]:
    result = await session.execute(
        select(OAuthGrant)
        .where(
            OAuthGrant.tenant_id == tenant_id,
            OAuthGrant.user_id == user_id,
            OAuthGrant.revoked_at.is_(None),
        )
        .order_by(OAuthGrant.created_at.desc())
    )
    return list(result.scalars().all())


class GrantNotFoundError(Exception):
    pass


async def revoke_grant(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, grant_id: uuid.UUID
) -> None:
    result = await session.execute(
        update(OAuthGrant)
        .where(
            OAuthGrant.id == grant_id,
            OAuthGrant.tenant_id == tenant_id,
            OAuthGrant.user_id == user_id,
            OAuthGrant.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    if not getattr(result, "rowcount", 0):
        raise GrantNotFoundError


def client_name(client_id: str) -> str:
    client = clients.get_client(client_id)
    return client.name if client else client_id


async def active_grant_ids(
    session: AsyncSession, tenant_id: uuid.UUID, client_id: str
) -> set[uuid.UUID]:
    """The workspace's live links to one client (revoked ones left out)."""
    result = await session.execute(
        select(OAuthGrant.id).where(
            OAuthGrant.tenant_id == tenant_id,
            OAuthGrant.client_id == client_id,
            OAuthGrant.revoked_at.is_(None),
        )
    )
    return set(result.scalars().all())
