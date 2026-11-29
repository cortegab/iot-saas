"""R5: the workspace's webhook signing secret — admins create and rotate it;
it's shown once; viewers can't see or change it."""

import httpx


async def _member(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    body = (
        await client.post(
            "/auth/register",
            json={"email": email, "password": "Passw0rd!", "tenant_name": email.split("@")[0]},
        )
    ).json()
    return {
        "Authorization": f"Bearer {body['access_token']}",
        "X-Tenant-Id": body["memberships"][0]["tenant_id"],
    }


async def test_create_and_rotate_the_signing_secret(client: httpx.AsyncClient) -> None:
    headers = await _member(client, "whsign@example.com")
    assert (await client.get("/tenants/current/webhook-signing", headers=headers)).json() == {
        "configured": False,
        "created_at": None,
    }
    first = (await client.post("/tenants/current/webhook-signing", headers=headers)).json()
    assert first["secret"].startswith("whsec_")
    status = (await client.get("/tenants/current/webhook-signing", headers=headers)).json()
    assert status["configured"] is True and "secret" not in status
    second = (await client.post("/tenants/current/webhook-signing", headers=headers)).json()
    assert second["secret"] != first["secret"]


async def test_viewer_cannot_touch_the_signing_secret(client: httpx.AsyncClient) -> None:
    owner = await _member(client, "whsign-owner@example.com")
    resp = await client.post("/api-keys", json={"name": "viewer", "role": "viewer"}, headers=owner)
    key = resp.json()["key"]
    viewer = {"Authorization": f"Bearer {key}"}
    assert (await client.get("/tenants/current/webhook-signing", headers=viewer)).status_code == 403
    assert (
        await client.post("/tenants/current/webhook-signing", headers=viewer)
    ).status_code == 403
