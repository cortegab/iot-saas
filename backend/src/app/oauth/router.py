"""Account-linking routes (docs/plans/alexa-voice-ai.md, PR 1).

- GET/POST /oauth/authorize/request — the web consent page (signed-in user)
  checks the request and, on Allow or Cancel, gets the URL to send them back to.
- POST /oauth/token — RFC 6749 token endpoint for the linked app (form post,
  HTTP Basic client auth).
- GET/DELETE /oauth/grants — the signed-in user's links in this workspace.
"""

import base64
import binascii
import uuid
from urllib.parse import parse_qs, unquote_plus

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.auth.models import User
from app.db import get_session
from app.oauth import service
from app.oauth.schemas import (
    AuthorizeDecision,
    AuthorizeParams,
    AuthorizePreview,
    AuthorizeRedirect,
    GrantResponse,
    LinkableWorkspace,
)
from app.tenants import service as tenants_service
from app.tenants.deps import TenantContext, require_role
from app.tenants.models import TenantRole

router = APIRouter(prefix="/oauth", tags=["oauth"])

_NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def _validate(params: AuthorizeParams) -> service.ValidAuthorize:
    try:
        return service.validate_authorize(
            params.client_id, params.redirect_uri, params.response_type, params.scope, params.state
        )
    except service.InvalidAuthorizeRequestError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except service.OAuthError as exc:
        # Sendable back, but the page has nothing to show yet: say what's wrong.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, exc.error) from exc


@router.get("/authorize/request", response_model=AuthorizePreview)
async def preview_authorize(
    params: AuthorizeParams = Depends(),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> AuthorizePreview:
    request = _validate(params)
    tenants = await tenants_service.list_my_tenants(session, user.id)
    return AuthorizePreview(
        client_id=request.client.client_id,
        client_name=request.client.name,
        scopes=request.scopes,
        workspaces=[
            LinkableWorkspace(
                tenant_id=tenant.id,
                name=tenant.name,
                role=role,
                can_link=role in service.LINKING_ROLES,
            )
            for tenant, role in tenants
        ],
    )


@router.post("/authorize/request", response_model=AuthorizeRedirect)
async def decide_authorize(
    body: AuthorizeDecision,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> AuthorizeRedirect:
    request = _validate(body)
    if body.decision == "deny":
        return AuthorizeRedirect(
            redirect_url=service.redirect_with(
                request.redirect_uri, {"error": "access_denied", "state": request.state}
            )
        )
    if body.tenant_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose a workspace")
    try:
        url = await service.issue_code(session, request, user.id, body.tenant_id)
    except service.OAuthError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, exc.description or exc.error) from exc
    return AuthorizeRedirect(redirect_url=url)


def _token_error(exc: service.OAuthError) -> JSONResponse:
    body = {"error": exc.error}
    if exc.description:
        body["error_description"] = exc.description
    if exc.error == "invalid_client":
        return JSONResponse(
            body,
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={**_NO_STORE, "WWW-Authenticate": 'Basic realm="oauth"'},
        )
    return JSONResponse(body, status_code=status.HTTP_400_BAD_REQUEST, headers=_NO_STORE)


def _client_credentials(request: Request, form: dict[str, str]) -> tuple[str, str]:
    """HTTP Basic (RFC 6749 §2.3.1: both parts form-urlencoded), else the body."""
    header = request.headers.get("authorization", "")
    if header.startswith("Basic "):
        try:
            decoded = base64.b64decode(header.removeprefix("Basic ")).decode()
        except (binascii.Error, UnicodeDecodeError) as exc:
            raise service.OAuthError("invalid_client") from exc
        client_id, _, secret = decoded.partition(":")
        return unquote_plus(client_id), unquote_plus(secret)
    return form.get("client_id", ""), form.get("client_secret", "")


@router.post("/token", include_in_schema=False)
async def token(
    request: Request, session: AsyncSession = Depends(get_session, scope="function")
) -> JSONResponse:
    raw = (await request.body()).decode(errors="replace")
    form = {k: v[0] for k, v in parse_qs(raw[:8192], keep_blank_values=True).items()}
    try:
        client = service.authenticate_client(*_client_credentials(request, form))
        grant_type = form.get("grant_type", "")
        if grant_type == "authorization_code":
            tokens = await service.exchange_code(
                session, client, form.get("code", ""), form.get("redirect_uri", "")
            )
        elif grant_type == "refresh_token":
            tokens = await service.refresh(session, client, form.get("refresh_token", ""))
        else:
            raise service.OAuthError("unsupported_grant_type")
    except service.OAuthError as exc:
        return _token_error(exc)
    return JSONResponse(
        {
            "access_token": tokens.access_token,
            "token_type": "Bearer",
            "expires_in": tokens.expires_in,
            "refresh_token": tokens.refresh_token,
            "scope": " ".join(tokens.scopes),
        },
        headers=_NO_STORE,
    )


@router.get("/grants", response_model=list[GrantResponse])
async def list_grants(
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> list[GrantResponse]:
    assert ctx.user_id is not None
    grants = await service.list_grants(session, ctx.tenant_id, ctx.user_id)
    return [
        GrantResponse(
            id=g.id,
            client_id=g.client_id,
            client_name=service.client_name(g.client_id),
            scopes=g.scopes,
            created_at=g.created_at,
            last_used_at=g.last_used_at,
        )
        for g in grants
    ]


@router.delete("/grants/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_grant(
    grant_id: uuid.UUID,
    ctx: TenantContext = Depends(require_role(TenantRole.VIEWER, people_only=True)),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> Response:
    assert ctx.user_id is not None
    try:
        await service.revoke_grant(session, ctx.tenant_id, ctx.user_id, grant_id)
    except service.GrantNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link not found") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
