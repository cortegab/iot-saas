"""R1 (QA 2026-11-28): a command value must suit its actuator — manual
commands and rule actions (which scenes run) are checked against the
template's value_type and allowed_values."""

from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest

from app.commands import service as commands_service


async def _setup(client: httpx.AsyncClient, email: str) -> tuple[dict[str, str], str]:
    resp = await client.post(
        "/auth/register",
        json={"email": email, "password": "Passw0rd!", "tenant_name": email.split("@")[0]},
    )
    body = resp.json()
    headers = {
        "Authorization": f"Bearer {body['access_token']}",
        "X-Tenant-Id": body["memberships"][0]["tenant_id"],
    }
    entry = await client.post(
        "/catalog",
        json={
            "name": "Climate box",
            "metrics": [{"name": "Temperature", "key": "temperature"}],
            "actuators": [
                {"name": "Fan", "key": "fan", "value_type": "bool"},
                {"name": "Valve", "key": "valve", "value_type": "float"},
                {
                    "name": "Mode",
                    "key": "mode",
                    "value_type": "string",
                    "allowed_values": ["auto", "manual", "off"],
                },
            ],
        },
        headers=headers,
    )
    assert entry.status_code == 201, entry.text
    dev = await client.post(
        "/devices", json={"name": "Bay", "catalog_entry_id": entry.json()["id"]}, headers=headers
    )
    assert dev.status_code == 201
    return headers, dev.json()["device"]["id"]


@pytest.mark.parametrize(
    "actuator,value,expected",
    [
        ("fan", True, 202),
        ("valve", 55.5, 202),
        ("mode", "auto", 202),
        ("mode", "bogus", 422),
        ("valve", "abc", 422),
        ("fan", "yes", 422),
    ],
)
async def test_manual_command_value_must_suit_the_actuator(
    client: httpx.AsyncClient,
    _mock_redis_publish: AsyncMock,
    actuator: str,
    value: Any,
    expected: int,
) -> None:
    headers, device_id = await _setup(
        client, f"vals-{actuator}-{expected}-{str(value)[:4]}@example.com"
    )
    _mock_redis_publish.reset_mock()
    resp = await client.post(
        f"/devices/{device_id}/commands",
        json={"actuator": actuator, "value": value},
        headers=headers,
    )
    assert resp.status_code == expected, resp.text
    published = [
        c
        for c in _mock_redis_publish.call_args_list
        if c.args[0] == commands_service.MANUAL_COMMAND_CHANNEL
    ]
    assert bool(published) is (expected == 202)


async def test_rule_action_value_is_checked_on_save(client: httpx.AsyncClient) -> None:
    headers, device_id = await _setup(client, "vals-rule@example.com")

    def rule(value: Any) -> dict[str, Any]:
        return {
            "name": "Mode on schedule",
            "trigger": {"type": "manual"},
            "actions": [
                {
                    "type": "actuator_command",
                    "device_id": device_id,
                    "actuator": "mode",
                    "value": value,
                }
            ],
        }

    bad = await client.post("/rules", json=rule("bogus"), headers=headers)
    assert bad.status_code == 422, bad.text
    assert "Mode" in bad.text
    good = await client.post("/rules", json=rule("manual"), headers=headers)
    assert good.status_code == 201, good.text
    patched = await client.patch(
        f"/rules/{good.json()['id']}", json={"actions": rule("nope")["actions"]}, headers=headers
    )
    assert patched.status_code == 422
