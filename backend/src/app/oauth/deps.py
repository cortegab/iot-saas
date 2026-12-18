"""Dependency for routes a linked app (Alexa) calls with its access token."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.oauth import service
from app.oauth.service import OAuthPrincipal


def require_oauth_scope(
    scope: str,
) -> Callable[..., Coroutine[Any, Any, OAuthPrincipal]]:
    """The linked app's principal, with the RLS user and tenant context set —
    the OAuth counterpart of tenants.deps.require_tenant_context."""

    async def _dep(
        authorization: str | None = Header(default=None),
        session: AsyncSession = Depends(get_session, scope="function"),
    ) -> OAuthPrincipal:
        if authorization is None or not authorization.startswith("Bearer "):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
        try:
            return await service.authenticate_access_token(
                session, authorization.removeprefix("Bearer "), scope
            )
        except service.InvalidOAuthTokenError as exc:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token") from exc
        except PermissionError as exc:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed") from exc

    return _dep
