"""Alexa Smart Home (app.alexa): discovery, state and control directives
through POST /alexa/directive, with a real account-linking token, the real
app, iot_test Postgres and RLS. The device's ack is simulated: when the API
publishes the manual-command request, the test records the acknowledged
command the way the worker would.
"""

import base64
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import service as commands_service
from app.config import settings

SECRET = "alexa-test-secret"
REDIRECT = "https://pitangui.amazon.com/api/skill/link/MYNWLISIRJUWZ"
Json = dict[str, Any]


@pytest.fixture(autouse=True)
def _alexa_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "alexa_oauth_client_secret", SecretStr(SECRET))
    monkeypatch.setattr(settings, "alexa_ack_timeout_seconds", 0.6)


async def _setup(client: httpx.AsyncClient, admin_session: AsyncSession) -> dict[str, Any]:
    reg = await client.post(
        "/auth/register",
        json={"email": "alexa@example.com", "password": "hunter2hunter2", "tenant_name": "Farm"},
    )
    user = reg.json()
    tenant_id = user["memberships"][0]["tenant_id"]
    headers = {"authorization": f"Bearer {user['access_token']}", "x-tenant-id": tenant_id}
    entry = await client.post(
        "/catalog",
        json={
            "name": "Greenhouse box",
            "metrics": [
                {"name": "Temperature", "key": "temperature", "unit": "°C"},
                {"name": "Humidity", "key": "humidity", "unit": "%"},
                {"name": "Door", "key": "door", "data_type": "bool"},
            ],
            "actuators": [
                {"name": "Fan", "key": "fan"},
                {"name": "Dimmer", "key": "dimmer", "value_type": "float"},
                {
                    "name": "Valve",
                    "key": "valve",
                    "value_type": "string",
                    "allowed_values": ["open", "half", "closed"],
                },
            ],
        },
        headers=headers,
    )
    assert entry.status_code == 201, entry.text
    device = await client.post(
        "/devices",
        json={"name": "Greenhouse 1", "catalog_entry_id": entry.json()["id"]},
        headers=headers,
    )
    assert device.status_code == 201, device.text
    device_id = device.json()["device"]["id"]

    await admin_session.execute(
        text("UPDATE devices SET last_status_online = true WHERE id = :id"), {"id": device_id}
    )
    now = datetime.now(UTC)
    for metric, value, seen in (
        ("temperature", 27.5, now),
        ("humidity", 61.0, now - timedelta(days=2)),  # stale
        ("door", 1.0, now),
    ):
        await admin_session.execute(
            text(
                "INSERT INTO device_metric_health "
                "(id, tenant_id, device_id, metric, last_value, last_seen_at, updated_at) "
                "VALUES (:id, :t, :d, :m, :v, :s, now())"
            ),
            {
                "id": uuid.uuid4(),
                "t": tenant_id,
                "d": device_id,
                "m": metric,
                "v": value,
                "s": seen,
            },
        )
    await admin_session.commit()

    code_resp = await client.post(
        "/oauth/authorize/request",
        json={
            "client_id": "alexa",
            "redirect_uri": REDIRECT,
            "response_type": "code",
            "scope": "devices:control assistant:use",
            "state": "s",
            "decision": "allow",
            "tenant_id": tenant_id,
        },
        headers={"authorization": f"Bearer {user['access_token']}"},
    )
    code = parse_qs(urlparse(code_resp.json()["redirect_url"]).query)["code"][0]
    basic = base64.b64encode(f"alexa:{SECRET}".encode()).decode()
    tokens = await client.post(
        "/oauth/token",
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT},
        headers={"authorization": f"Basic {basic}"},
    )
    return {
        "token": tokens.json()["access_token"],
        "device_id": device_id,
        "tenant_id": tenant_id,
        "headers": headers,
    }


def _directive(namespace: str, name: str, endpoint_id: str | None = None, **payload: Any) -> Json:
    directive: Json = {
        "header": {
            "namespace": namespace,
            "name": name,
            "payloadVersion": "3",
            "messageId": str(uuid.uuid4()),
            "correlationToken": "corr-1",
        },
        "payload": payload,
    }
    if endpoint_id:
        directive["endpoint"] = {
            "endpointId": endpoint_id,
            "scope": {"type": "BearerToken", "token": "x"},
        }
    return {"directive": directive}


async def _send(client: httpx.AsyncClient, token: str, body: Json) -> Json:
    resp = await client.post(
        "/alexa/directive", json=body, headers={"authorization": f"Bearer {token}"}
    )
    assert resp.status_code == 200, resp.text
    result: Json = resp.json()
    return result


def _acking(admin_session: AsyncSession, published: list[Json]) -> Any:
    async def _publish(channel: str, payload: str) -> int:
        if channel != commands_service.MANUAL_COMMAND_CHANNEL:
            return 0
        data = json.loads(payload)
        published.append(data)
        now = datetime.now(UTC)
        await admin_session.execute(
            text(
                "INSERT INTO commands (id, tenant_id, device_id, actuator, value, issued_at, "
                "ttl_seconds, published_at, acked_at, latency_ms, requested_by, source) "
                "VALUES (:id, :t, :d, :a, CAST(:v AS jsonb), :n, 30, :n, :n, 1, :u, :s)"
            ),
            {
                "id": data["command_id"],
                "t": data["tenant_id"],
                "d": data["device_id"],
                "a": data["actuator"],
                "v": json.dumps(data["value"]),
                "n": now,
                "u": data["requested_by"],
                "s": data["source"],
            },
        )
        await admin_session.commit()
        return 1

    return _publish


async def test_discovery_lists_actuators_and_sensors(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(client, s["token"], _directive("Alexa.Discovery", "Discover"))
    assert body["event"]["header"]["name"] == "Discover.Response"
    endpoints = {e["endpointId"]: e for e in body["event"]["payload"]["endpoints"]}
    d = s["device_id"]
    assert set(endpoints) == {f"{d}:fan", f"{d}:dimmer", f"{d}:valve", d}

    fan = endpoints[f"{d}:fan"]
    assert fan["friendlyName"] == "Greenhouse 1 Fan"
    assert fan["displayCategories"] == ["SWITCH"]
    assert "Alexa.PowerController" in [c["interface"] for c in fan["capabilities"]]

    valve = next(
        c
        for c in endpoints[f"{d}:valve"]["capabilities"]
        if c["interface"] == "Alexa.ModeController"
    )
    assert [m["value"] for m in valve["configuration"]["supportedModes"]] == [
        "valve.open",
        "valve.half",
        "valve.closed",
    ]
    # Every generated label in each supported locale.
    locales = {n["value"]["locale"] for n in valve["capabilityResources"]["friendlyNames"]}
    assert locales == {"en-US", "es-US", "es-MX"}

    sensors = endpoints[d]
    assert sensors["friendlyName"] == "Greenhouse 1"
    interfaces = [(c["interface"], c.get("instance")) for c in sensors["capabilities"]]
    assert ("Alexa.TemperatureSensor", None) in interfaces
    assert ("Alexa.RangeController", "humidity") in interfaces
    assert ("Alexa.ToggleController", "door") in interfaces


async def test_report_state_skips_stale_readings(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(client, s["token"], _directive("Alexa", "ReportState", s["device_id"]))
    assert body["event"]["header"]["name"] == "StateReport"
    assert body["event"]["header"]["correlationToken"] == "corr-1"
    props = {(p["namespace"], p.get("instance")): p["value"] for p in body["context"]["properties"]}
    assert props[("Alexa.TemperatureSensor", None)] == {"value": 27.5, "scale": "CELSIUS"}
    assert props[("Alexa.ToggleController", "door")] == "ON"
    assert ("Alexa.RangeController", "humidity") not in props
    assert props[("Alexa.EndpointHealth", None)] == {"value": "OK"}


async def test_turn_on_waits_for_ack_and_records_alexa(
    client: httpx.AsyncClient, admin_session: AsyncSession, _mock_redis_publish: AsyncMock
) -> None:
    s = await _setup(client, admin_session)
    published: list[Json] = []
    _mock_redis_publish.side_effect = _acking(admin_session, published)
    fan = f"{s['device_id']}:fan"

    body = await _send(client, s["token"], _directive("Alexa.PowerController", "TurnOn", fan))
    assert body["event"]["header"]["name"] == "Response"
    assert body["event"]["endpoint"]["endpointId"] == fan
    props = {p["name"]: p["value"] for p in body["context"]["properties"]}
    assert props["powerState"] == "ON"
    assert published[0]["value"] is True
    assert published[0]["source"] == "alexa"

    # The state Alexa reads back is the acknowledged one; the log says Alexa.
    state = await _send(client, s["token"], _directive("Alexa", "ReportState", fan))
    assert {p["name"]: p["value"] for p in state["context"]["properties"]}["powerState"] == "ON"
    log = await client.get(f"/devices/{s['device_id']}/commands", headers=s["headers"])
    assert log.json()[0]["source"] == "alexa"


async def test_set_mode_and_range(
    client: httpx.AsyncClient, admin_session: AsyncSession, _mock_redis_publish: AsyncMock
) -> None:
    s = await _setup(client, admin_session)
    published: list[Json] = []
    _mock_redis_publish.side_effect = _acking(admin_session, published)
    d = s["device_id"]

    body = await _send(
        client,
        s["token"],
        _directive("Alexa.ModeController", "SetMode", f"{d}:valve", mode="valve.half"),
    )
    assert body["event"]["header"]["name"] == "Response"
    assert published[-1]["value"] == "half"

    body = await _send(
        client,
        s["token"],
        _directive("Alexa.RangeController", "SetRangeValue", f"{d}:dimmer", rangeValue=40),
    )
    assert published[-1]["value"] == 40.0
    body = await _send(
        client,
        s["token"],
        _directive("Alexa.RangeController", "AdjustRangeValue", f"{d}:dimmer", rangeValueDelta=15),
    )
    assert published[-1]["value"] == 55.0

    body = await _send(
        client,
        s["token"],
        _directive("Alexa.RangeController", "SetRangeValue", f"{d}:dimmer", rangeValue=400),
    )
    assert body["event"]["payload"]["type"] == "VALUE_OUT_OF_RANGE"


async def test_offline_device_is_unreachable_and_gets_nothing(
    client: httpx.AsyncClient, admin_session: AsyncSession, _mock_redis_publish: AsyncMock
) -> None:
    s = await _setup(client, admin_session)
    await admin_session.execute(
        text("UPDATE devices SET last_status_online = false WHERE id = :id"),
        {"id": s["device_id"]},
    )
    await admin_session.commit()
    _mock_redis_publish.reset_mock()
    body = await _send(
        client,
        s["token"],
        _directive("Alexa.PowerController", "TurnOn", f"{s['device_id']}:fan"),
    )
    assert body["event"]["header"]["name"] == "ErrorResponse"
    assert body["event"]["payload"]["type"] == "ENDPOINT_UNREACHABLE"
    manual = [
        c
        for c in _mock_redis_publish.call_args_list
        if c.args[0] == commands_service.MANUAL_COMMAND_CHANNEL
    ]
    assert manual == []


async def test_no_ack_is_unreachable(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(
        client,
        s["token"],
        _directive("Alexa.PowerController", "TurnOff", f"{s['device_id']}:fan"),
    )
    assert body["event"]["payload"]["type"] == "ENDPOINT_UNREACHABLE"


async def test_unknown_endpoint_and_bad_token(
    client: httpx.AsyncClient, admin_session: AsyncSession
) -> None:
    s = await _setup(client, admin_session)
    body = await _send(
        client,
        s["token"],
        _directive("Alexa.PowerController", "TurnOn", f"{uuid.uuid4()}:fan"),
    )
    assert body["event"]["payload"]["type"] == "NO_SUCH_ENDPOINT"
    resp = await client.post(
        "/alexa/directive",
        json=_directive("Alexa.Discovery", "Discover"),
        headers={"authorization": "Bearer nope"},
    )
    assert resp.status_code == 401
