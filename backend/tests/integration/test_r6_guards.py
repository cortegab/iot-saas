"""R6 (QA 2026-11-28): dashboards keep to their workspace and a sane size,
the device list can page, a template can't silently orphan rules, and a
stale rule editor can't overwrite a newer save."""

from typing import Any

import httpx


async def _owner(client: httpx.AsyncClient, email: str) -> dict[str, str]:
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


async def _device(
    client: httpx.AsyncClient, h: dict[str, str], name: str = "Bay"
) -> tuple[str, str]:
    entry = await client.post(
        "/catalog",
        json={
            "name": f"{name} box",
            "metrics": [{"name": "Temperature", "key": "temperature"}],
            "actuators": [{"name": "Fan", "key": "fan"}],
        },
        headers=h,
    )
    dev = await client.post(
        "/devices", json={"name": name, "catalog_entry_id": entry.json()["id"]}, headers=h
    )
    return dev.json()["device"]["id"], entry.json()["id"]


def _widget(i: int, device_id: str, **kw: Any) -> dict[str, Any]:
    return {
        "id": f"w{i}",
        "type": "value_card",
        "x": 0,
        "y": i,
        "w": 3,
        "h": 2,
        "device_id": device_id,
        "metric": "temperature",
        **kw,
    }


async def test_dashboard_layout_is_bounded_and_stays_in_the_workspace(
    client: httpx.AsyncClient,
) -> None:
    a = await _owner(client, "r6-dash-a@example.com")
    b = await _owner(client, "r6-dash-b@example.com")
    mine, _ = await _device(client, a)
    theirs, _ = await _device(client, b)
    dash = (await client.post("/dashboards", json={"name": "Main"}, headers=a)).json()
    url = f"/dashboards/{dash['id']}"
    assert (
        await client.patch(url, json={"layout": [_widget(1, mine)]}, headers=a)
    ).status_code == 200
    assert (
        await client.patch(url, json={"layout": [_widget(1, theirs)]}, headers=a)
    ).status_code == 422
    assert (
        await client.patch(url, json={"layout": [_widget(1, mine), _widget(1, mine)]}, headers=a)
    ).status_code == 422
    assert (
        await client.patch(url, json={"layout": [_widget(i, mine) for i in range(61)]}, headers=a)
    ).status_code == 422
    assert (
        await client.patch(url, json={"layout": [_widget(1, mine, w=10000)]}, headers=a)
    ).status_code == 422


async def test_device_list_pages_when_asked(client: httpx.AsyncClient) -> None:
    h = await _owner(client, "r6-page@example.com")
    for name in ("Charlie", "Alpha", "Bravo"):
        await _device(client, h, name)
    everything = await client.get("/devices", headers=h)
    assert len(everything.json()) == 3
    page = await client.get("/devices", params={"limit": 2, "offset": 1}, headers=h)
    assert [d["name"] for d in page.json()] == ["Bravo", "Charlie"]
    assert page.headers.get("x-total-count") == "3"


async def test_renaming_a_key_a_rule_uses_needs_force(client: httpx.AsyncClient) -> None:
    h = await _owner(client, "r6-rename@example.com")
    device_id, entry_id = await _device(client, h)
    rule = await client.post(
        "/rules",
        json={
            "name": "Hot",
            "trigger": {"type": "metric"},
            "condition": {
                "kind": "leaf",
                "device_id": device_id,
                "metric": "temperature",
                "operator": ">",
                "rhs": {"source": "static", "value": 30},
            },
            "actions": [{"type": "notification", "message": "hot", "channels": ["platform"]}],
        },
        headers=h,
    )
    assert rule.status_code == 201, rule.text
    renamed = {"metrics": [{"name": "Temperature", "key": "temp_c"}]}
    refused = await client.patch(f"/catalog/{entry_id}", json=renamed, headers=h)
    assert refused.status_code == 409 and "temperature" in refused.text
    forced = await client.patch(f"/catalog/{entry_id}", json={**renamed, "force": True}, headers=h)
    assert forced.status_code == 200
    unused = await client.patch(
        f"/catalog/{entry_id}", json={"actuators": [{"name": "Pump", "key": "pump"}]}, headers=h
    )
    assert unused.status_code == 200  # nothing used "fan"


async def test_a_stale_rule_save_is_refused(client: httpx.AsyncClient) -> None:
    h = await _owner(client, "r6-stale@example.com")
    created = (
        await client.post(
            "/rules",
            json={
                "name": "Scene",
                "trigger": {"type": "manual"},
                "actions": [{"type": "notification", "message": "x", "channels": ["platform"]}],
            },
            headers=h,
        )
    ).json()
    opened_at = created["updated_at"]
    first = await client.patch(
        f"/rules/{created['id']}",
        json={"name": "Scene A", "expected_updated_at": opened_at},
        headers=h,
    )
    assert first.status_code == 200
    assert first.json()["updated_at"] != opened_at
    stale = await client.patch(
        f"/rules/{created['id']}",
        json={"name": "Scene B", "expected_updated_at": opened_at},
        headers=h,
    )
    assert stale.status_code == 409
    fresh = await client.patch(
        f"/rules/{created['id']}",
        json={"name": "Scene B", "expected_updated_at": first.json()["updated_at"]},
        headers=h,
    )
    assert fresh.status_code == 200
    no_check = await client.patch(f"/rules/{created['id']}", json={"enabled": False}, headers=h)
    assert no_check.status_code == 200
