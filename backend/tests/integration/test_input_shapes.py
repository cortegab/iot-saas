"""R3 (QA 2026-11-28): addresses and URLs are checked when they're saved."""

import httpx
import pytest


@pytest.mark.parametrize(
    "email,expected",
    [("not-an-email", 422), ("a@b", 422), ("two words@x.com", 422), ("ok@example.com", 201)],
)
async def test_register_needs_an_email_address(
    client: httpx.AsyncClient, email: str, expected: int
) -> None:
    resp = await client.post(
        "/auth/register", json={"email": email, "password": "Passw0rd!", "tenant_name": "Shapes"}
    )
    assert resp.status_code == expected, resp.text


async def test_invite_needs_an_email_address(client: httpx.AsyncClient) -> None:
    body = (
        await client.post(
            "/auth/register",
            json={"email": "inv-owner@example.com", "password": "Passw0rd!", "tenant_name": "Inv"},
        )
    ).json()
    headers = {
        "Authorization": f"Bearer {body['access_token']}",
        "X-Tenant-Id": body["memberships"][0]["tenant_id"],
    }
    resp = await client.post(
        "/tenants/invitations", json={"email": "nobody", "role": "viewer"}, headers=headers
    )
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "url,expected",
    [
        ("file:///etc/passwd", 422),
        ("gopher://x:70/", 422),
        ("example.com/hook", 422),
        ("https://hooks.example.com/x", 201),
        ("HTTP://hooks.example.com", 201),
    ],
)
async def test_webhook_url_must_be_http_on_save(
    client: httpx.AsyncClient, url: str, expected: int
) -> None:
    body = (
        await client.post(
            "/auth/register",
            json={
                "email": f"wh-{expected}-{abs(hash(url))}@example.com",
                "password": "Passw0rd!",
                "tenant_name": "Wh",
            },
        )
    ).json()
    headers = {
        "Authorization": f"Bearer {body['access_token']}",
        "X-Tenant-Id": body["memberships"][0]["tenant_id"],
    }
    resp = await client.post(
        "/rules",
        json={
            "name": "Hook",
            "trigger": {"type": "manual"},
            "actions": [{"type": "webhook", "url": url}],
        },
        headers=headers,
    )
    assert resp.status_code == expected, resp.text
