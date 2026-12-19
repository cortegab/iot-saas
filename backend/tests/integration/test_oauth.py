"""Account linking (app.oauth): the consent request, the token endpoint and
access-token checks, against the real app, iot_test Postgres and real RLS.
"""

import base64
import uuid
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.oauth import service as oauth_service

SECRET = "alexa-test-secret"
REDIRECT = "https://pitangui.amazon.com/api/skill/link/MYNWLISIRJUWZ"
SCOPE = "devices:control assistant:use"


@pytest.fixture(autouse=True)
def _alexa_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "alexa_oauth_client_secret", SecretStr(SECRET))


async def _register(client: httpx.AsyncClient, email: str, tenant: str) -> dict[str, Any]:
    resp = await client.post(
        "/auth/register",
        json={"email": email, "password": "hunter2hunter2", "tenant_name": tenant},
    )
    assert resp.status_code == 201
    body: dict[str, Any] = resp.json()
    return body


async def _user_id(client: httpx.AsyncClient, body: dict[str, Any]) -> str:
    resp = await client.get("/auth/me", headers=_bearer(body))
    return str(resp.json()["id"])


def _bearer(body: dict[str, Any]) -> dict[str, str]:
    return {"authorization": f"Bearer {body['access_token']}"}


def _basic(secret: str = SECRET) -> dict[str, str]:
    raw = base64.b64encode(f"alexa:{secret}".encode()).decode()
    return {"authorization": f"Basic {raw}"}


def _params(**overrides: str) -> dict[str, str]:
    return {
        "client_id": "alexa",
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": SCOPE,
        "state": "xyz",
        **overrides,
    }


async def _code(client: httpx.AsyncClient, user: dict[str, Any], tenant_id: str) -> str:
    resp = await client.post(
        "/oauth/authorize/request",
        json={**_params(), "decision": "allow", "tenant_id": tenant_id},
        headers=_bearer(user),
    )
    assert resp.status_code == 200, resp.text
    url = urlparse(resp.json()["redirect_url"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == REDIRECT
    query = parse_qs(url.query)
    assert query["state"] == ["xyz"]
    return query["code"][0]


async def _exchange(client: httpx.AsyncClient, code: str) -> httpx.Response:
    return await client.post(
        "/oauth/token",
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT},
        headers=_basic(),
    )


async def _link(client: httpx.AsyncClient, email: str = "owner@example.com") -> dict[str, Any]:
    user = await _register(client, email, f"Acme {email}")
    tenant_id = user["memberships"][0]["tenant_id"]
    resp = await _exchange(client, await _code(client, user, tenant_id))
    assert resp.status_code == 200, resp.text
    return {"user": user, "tenant_id": tenant_id, "tokens": resp.json()}


async def _check(
    factory: async_sessionmaker[AsyncSession], token: str, scope: str = "devices:control"
) -> oauth_service.OAuthPrincipal:
    async with factory() as session, session.begin():
        return await oauth_service.authenticate_access_token(session, token, scope)


async def test_preview_lists_workspaces_and_scopes(client: httpx.AsyncClient) -> None:
    user = await _register(client, "p@example.com", "Greenhouse")
    resp = await client.get("/oauth/authorize/request", params=_params(), headers=_bearer(user))
    assert resp.status_code == 200
    body = resp.json()
    assert body["client_name"] == "Amazon Alexa"
    assert body["scopes"] == ["assistant:use", "devices:control"]
    assert body["workspaces"][0]["name"] == "Greenhouse"
    assert body["workspaces"][0]["can_link"] is True


async def test_unknown_redirect_or_client_is_refused(client: httpx.AsyncClient) -> None:
    user = await _register(client, "r@example.com", "R")
    bad_redirect = _params(redirect_uri="https://evil.example.com/cb")
    resp = await client.get("/oauth/authorize/request", params=bad_redirect, headers=_bearer(user))
    assert resp.status_code == 400
    resp = await client.get(
        "/oauth/authorize/request", params=_params(client_id="nope"), headers=_bearer(user)
    )
    assert resp.status_code == 400
    resp = await client.get(
        "/oauth/authorize/request", params=_params(scope="admin:all"), headers=_bearer(user)
    )
    assert resp.status_code == 400


async def test_client_off_without_secret(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _register(client, "off@example.com", "Off")
    monkeypatch.setattr(settings, "alexa_oauth_client_secret", SecretStr(""))
    resp = await client.get("/oauth/authorize/request", params=_params(), headers=_bearer(user))
    assert resp.status_code == 400


async def test_deny_redirects_with_access_denied(client: httpx.AsyncClient) -> None:
    user = await _register(client, "d@example.com", "D")
    resp = await client.post(
        "/oauth/authorize/request", json={**_params(), "decision": "deny"}, headers=_bearer(user)
    )
    assert resp.status_code == 200
    query = parse_qs(urlparse(resp.json()["redirect_url"]).query)
    assert query == {"error": ["access_denied"], "state": ["xyz"]}


async def test_full_link_and_token_use(
    client: httpx.AsyncClient, app_session_factory: async_sessionmaker[AsyncSession]
) -> None:
    linked = await _link(client)
    tokens = linked["tokens"]
    assert tokens["token_type"] == "Bearer"
    assert tokens["expires_in"] == 3600
    assert tokens["scope"] == "assistant:use devices:control"

    principal = await _check(app_session_factory, tokens["access_token"])
    assert str(principal.tenant_id) == linked["tenant_id"]
    assert principal.role.value == "owner"
    assert principal.client_id == "alexa"

    # Not a normal app login.
    me = await client.get("/auth/me", headers={"authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 401
    # And a normal app login is not a linked-app token.
    with pytest.raises(oauth_service.InvalidOAuthTokenError):
        await _check(app_session_factory, linked["user"]["access_token"])


async def test_code_works_once(client: httpx.AsyncClient) -> None:
    user = await _register(client, "once@example.com", "Once")
    code = await _code(client, user, user["memberships"][0]["tenant_id"])
    assert (await _exchange(client, code)).status_code == 200
    again = await _exchange(client, code)
    assert again.status_code == 400
    assert again.json()["error"] == "invalid_grant"


async def test_code_bound_to_redirect_uri(client: httpx.AsyncClient) -> None:
    user = await _register(client, "bound@example.com", "Bound")
    code = await _code(client, user, user["memberships"][0]["tenant_id"])
    resp = await client.post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": "https://layla.amazon.com/api/skill/link/MYNWLISIRJUWZ",
        },
        headers=_basic(),
    )
    assert resp.json()["error"] == "invalid_grant"


async def test_wrong_client_secret_is_401(client: httpx.AsyncClient) -> None:
    user = await _register(client, "sec@example.com", "Sec")
    code = await _code(client, user, user["memberships"][0]["tenant_id"])
    resp = await client.post(
        "/oauth/token",
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT},
        headers=_basic("wrong"),
    )
    assert resp.status_code == 401
    assert resp.json()["error"] == "invalid_client"
    assert resp.headers["cache-control"] == "no-store"


async def test_refresh_gives_new_access_token(
    client: httpx.AsyncClient, app_session_factory: async_sessionmaker[AsyncSession]
) -> None:
    linked = await _link(client)
    refresh = linked["tokens"]["refresh_token"]
    resp = await client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": refresh},
        headers=_basic(),
    )
    assert resp.status_code == 200
    assert resp.json()["refresh_token"] == refresh
    await _check(app_session_factory, resp.json()["access_token"])

    tampered = refresh[:-4] + "AAAA"
    resp = await client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": tampered},
        headers=_basic(),
    )
    assert resp.json()["error"] == "invalid_grant"


async def test_revoking_a_grant_stops_both_tokens(
    client: httpx.AsyncClient, app_session_factory: async_sessionmaker[AsyncSession]
) -> None:
    linked = await _link(client)
    headers = {**_bearer(linked["user"]), "x-tenant-id": linked["tenant_id"]}
    grants = (await client.get("/oauth/grants", headers=headers)).json()
    assert [g["client_name"] for g in grants] == ["Amazon Alexa"]

    assert (
        await client.delete(f"/oauth/grants/{grants[0]['id']}", headers=headers)
    ).status_code == 204
    assert (await client.get("/oauth/grants", headers=headers)).json() == []
    with pytest.raises(oauth_service.InvalidOAuthTokenError):
        await _check(app_session_factory, linked["tokens"]["access_token"])
    resp = await client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": linked["tokens"]["refresh_token"]},
        headers=_basic(),
    )
    assert resp.json()["error"] == "invalid_grant"


async def test_linking_again_replaces_the_old_link(client: httpx.AsyncClient) -> None:
    linked = await _link(client)
    tenant_id = linked["tenant_id"]
    await _exchange(client, await _code(client, linked["user"], tenant_id))
    headers = {**_bearer(linked["user"]), "x-tenant-id": tenant_id}
    assert len((await client.get("/oauth/grants", headers=headers)).json()) == 1


async def _add_member(admin_session: AsyncSession, tenant_id: str, user_id: str, role: str) -> None:
    await admin_session.execute(
        text(
            "INSERT INTO tenant_memberships (id, tenant_id, user_id, role) "
            "VALUES (:id, :tenant_id, :user_id, :role)"
        ),
        {"id": uuid.uuid4(), "tenant_id": tenant_id, "user_id": user_id, "role": role},
    )
    await admin_session.commit()


async def test_viewer_cannot_link(client: httpx.AsyncClient, admin_session: AsyncSession) -> None:
    owner = await _register(client, "vo@example.com", "Shared")
    tenant_id = owner["memberships"][0]["tenant_id"]
    viewer = await _register(client, "viewer@example.com", "Viewer own")
    await _add_member(admin_session, tenant_id, await _user_id(client, viewer), "viewer")

    preview = await client.get(
        "/oauth/authorize/request", params=_params(), headers=_bearer(viewer)
    )
    shared = next(w for w in preview.json()["workspaces"] if w["tenant_id"] == tenant_id)
    assert shared["can_link"] is False
    resp = await client.post(
        "/oauth/authorize/request",
        json={**_params(), "decision": "allow", "tenant_id": tenant_id},
        headers=_bearer(viewer),
    )
    assert resp.status_code == 403


async def test_removed_member_loses_the_link(
    client: httpx.AsyncClient,
    admin_session: AsyncSession,
    app_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    owner = await _register(client, "ro@example.com", "Team")
    tenant_id = owner["memberships"][0]["tenant_id"]
    admin = await _register(client, "admin@example.com", "Admin own")
    await _add_member(admin_session, tenant_id, await _user_id(client, admin), "admin")
    code = await _code(client, admin, tenant_id)
    tokens = (await _exchange(client, code)).json()
    await _check(app_session_factory, tokens["access_token"])

    await admin_session.execute(
        text("DELETE FROM tenant_memberships WHERE tenant_id = :t AND user_id = :u"),
        {"t": tenant_id, "u": await _user_id(client, admin)},
    )
    await admin_session.commit()
    with pytest.raises(oauth_service.InvalidOAuthTokenError):
        await _check(app_session_factory, tokens["access_token"])
    resp = await client.post(
        "/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": tokens["refresh_token"]},
        headers=_basic(),
    )
    assert resp.json()["error"] == "invalid_grant"


async def test_scope_is_enforced(
    client: httpx.AsyncClient, app_session_factory: async_sessionmaker[AsyncSession]
) -> None:
    user = await _register(client, "scope@example.com", "Scope")
    tenant_id = user["memberships"][0]["tenant_id"]
    resp = await client.post(
        "/oauth/authorize/request",
        json={**_params(scope="devices:control"), "decision": "allow", "tenant_id": tenant_id},
        headers=_bearer(user),
    )
    code = parse_qs(urlparse(resp.json()["redirect_url"]).query)["code"][0]
    tokens = (await _exchange(client, code)).json()
    await _check(app_session_factory, tokens["access_token"], "devices:control")
    with pytest.raises(PermissionError):
        await _check(app_session_factory, tokens["access_token"], "assistant:use")


async def test_grants_are_tenant_isolated(
    client: httpx.AsyncClient, app_session_factory: async_sessionmaker[AsyncSession]
) -> None:
    """RLS: tenant B's context can't see tenant A's grant rows."""
    a = await _link(client, "a@example.com")
    b = await _register(client, "b@example.com", "B")
    async with app_session_factory() as session, session.begin():
        await session.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"),
            {"t": b["memberships"][0]["tenant_id"]},
        )
        rows = (await session.execute(text("SELECT tenant_id FROM oauth_grants"))).all()
    assert rows == []
    assert a["tenant_id"]
